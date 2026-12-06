// The 3D sky island: a floating island in a pastel sky, seen from above at an angle (isometric), that you
// can turn, zoom and tap. It draws whatever state it's given (see `update`) and reports what the user
// does through `onAction` ({type: "buy" | "remove" | "animal" | "theme" | "name", ...}).

import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { makeAnimal } from "./animal.js";
import { at, box, cone, cyl, group, part, rng, sphere, toon } from "./look.js";
import { world } from "./economy.js";

const SLOTS = 8;
// Build spots, in the half of the island that faces the camera: [angle (radians), distance (x radius)].
const SLOT_AT = [[-0.35, 0.68], [0.2, 0.7], [0.75, 0.7], [1.3, 0.7], [1.85, 0.66], [0.0, 0.3], [0.8, 0.34], [1.6, 0.3]];
const THEMES = {
  mountain: { grass: "#A9C98A", grassDark: "#8FB574", cliff: ["#C9A27E", "#B38A68", "#9C7A63"], accent: "#B99BD1",
              sky: ["#CFE6F2", "#F3E6D8"], name: "Peak District" },
  beach:    { grass: "#B6D98E", grassDark: "#9CCB7A", cliff: ["#EED9B0", "#D9B98C", "#BFA084"], accent: "#F2A6B8",
              sky: ["#BFE7EE", "#FBEAD6"], name: "Cornwall" },
};

export class Island {
  constructor(root, onAction) {
    this.root = root;
    this.onAction = onAction || (() => {});
    this.state = null;
    this.placing = null;
    this.clock = new THREE.Clock();
    this.spinners = [];

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.domElement.className = "si-canvas";
    root.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 200);
    this.camera.position.set(14, 12, 14);
    this.camera.zoom = 1;
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    Object.assign(this.controls, { enablePan: false, enableDamping: true, dampingFactor: 0.08,
      minPolarAngle: 0.55, maxPolarAngle: 1.25, minZoom: 0.45, maxZoom: 3, autoRotate: true, autoRotateSpeed: 0.35 });
    this.controls.target.set(0, 0.2, 0);
    this.controls.addEventListener("start", () => (this.controls.autoRotate = false));

    this.scene.add(new THREE.HemisphereLight("#FFF6E8", "#C9B8A8", 1.7));
    const sun = new THREE.DirectionalLight("#FFF0DA", 1.7);
    sun.position.set(6, 12, 4);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    Object.assign(sun.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 1, far: 40 });
    sun.shadow.radius = 4;
    this.scene.add(sun);

    this.world = new THREE.Group();
    this.scene.add(this.world);
    this.clouds = this._clouds();
    this.scene.add(this.clouds);

    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    let down = null;
    this.renderer.domElement.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
    this.renderer.domElement.addEventListener("pointerup", (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 6) this._tap(e);
      down = null;
    });

    this.bubble = document.createElement("div");
    this.bubble.className = "si-bubble";
    root.appendChild(this.bubble);

    this.resize = this.resize.bind(this);
    this.observer = new ResizeObserver(this.resize);
    this.observer.observe(root);
    this.resize();
    this.running = true;
    this._loop = this._loop.bind(this);
    requestAnimationFrame(this._loop);
  }

  resize() {
    const w = this.root.clientWidth || 600, h = this.root.clientHeight || 500;
    this.renderer.setSize(w, h, false);
    const aspect = w / h, r = this.radius || 3;
    const view = Math.max(4.6, r * 1.2, (r * 1.45) / aspect);       // narrow screens (phones): fit the width
    Object.assign(this.camera, { left: -view * aspect, right: view * aspect, top: view, bottom: -view });
    this.camera.updateProjectionMatrix();
  }

  // Where build spot i is on screen (CSS pixels in the root), for tests and guided demos.
  slotScreen(i) {
    const p = this.slotPos[i].clone();
    p.y += this.world.position.y;
    p.project(this.camera);
    return [(p.x * 0.5 + 0.5) * this.root.clientWidth, (-p.y * 0.5 + 0.5) * this.root.clientHeight];
  }

  stop() { this.running = false; }
  start() { if (!this.running) { this.running = true; requestAnimationFrame(this._loop); } }

  // state: {stats, theme, animal: {species, colour, wear, name}, items: {slot: key}, sayHello?}
  update(state) {
    const prev = this.state;
    this.state = state;
    const w = world(state.stats);
    const sig = JSON.stringify([state.theme, w.radius.toFixed(2), w.towerFloors, w.wildFlowers, w.waterfall, w.weeds, state.items]);
    if (sig !== this._sig) { this._sig = sig; this._build(w); }
    const asig = JSON.stringify(state.animal);
    if (asig !== this._asig) { this._asig = asig; this._buildAnimal(w); }
    this.fog = w.fog;
    this.windSpeed = w.windSpeed;
    const t = THEMES[state.theme] || THEMES.mountain;
    const grey = (c) => "#" + new THREE.Color(c).lerp(new THREE.Color("#A7ADB5"), w.fog).getHexString();
    this.root.style.background = `linear-gradient(180deg, ${grey(t.sky[0])} 0%, ${grey(t.sky[1])} 100%)`;
    this.scene.fog = w.fog > 0.05 ? new THREE.Fog("#B9BEC4", 14, 34 - w.fog * 14) : null;
    if (!prev) this.say(state.hello || "", 4500);
  }

  setPlacing(key) {
    this.placing = key;
    this.slotMarkers?.forEach((m) => (m.visible = !!key && !this.state.items[m.userData.slot]));
  }

  focusAnimal() {
    this.controls.autoRotate = false;
    if (this.animal) this.say(`Hi, I'm ${this.state.animal.name || "your buddy"}!`, 2500);
  }

  say(text, ms = 3500) {
    if (!text) return;
    this.bubble.textContent = text;
    this.bubble.classList.add("on");
    clearTimeout(this._bt);
    this._bt = setTimeout(() => this.bubble.classList.remove("on"), ms);
  }

  // --- Building the world ---

  _build(w) {
    this.world.clear();
    this.spinners = [];
    const t = THEMES[this.state.theme] || THEMES.mountain;
    const r = w.radius, rand = rng(7);
    this.radius = r;
    this.resize();

    // Grass top: a lumpy disc. Cliff: three stacked, narrowing layers. Rocks hang underneath.
    const top = new THREE.CylinderGeometry(r, r * 0.97, 0.5, 40, 1);
    const pos = top.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), z = pos.getZ(i), a = Math.atan2(z, x), d = Math.hypot(x, z);
      if (d > 0.01) {
        const k = 1 + 0.06 * Math.sin(a * 5 + 1) + 0.04 * Math.sin(a * 9);
        pos.setX(i, x * k); pos.setZ(i, z * k);
      }
    }
    top.computeVertexNormals();
    const grass = part(top, t.grass, { line: 0.05 });
    grass.userData.ground = true;
    this.world.add(grass);
    if (this.state.theme === "beach") {
      const sand = cyl(r * 1.07, r * 1.02, 0.36, "#F6E3BC", { line: 0.04 }, 40);
      this.world.add(at(sand, 0, -0.1, 0));
    }
    let y = -0.25, rr = r * 0.98;
    t.cliff.forEach((c, i) => {
      const h = 0.9 + i * 0.35;
      const g = new THREE.CylinderGeometry(rr, rr * 0.62, h, 11, 2);
      const p = g.attributes.position;
      for (let j = 0; j < p.count; j++) {
        const f = 0.9 + rand() * 0.18;
        p.setX(j, p.getX(j) * f); p.setZ(j, p.getZ(j) * f);
      }
      g.computeVertexNormals();
      this.world.add(at(part(g, c, { line: 0.05 }), 0, y - h / 2, 0));
      y -= h * 0.9; rr *= 0.62;
    });
    this.world.add(at(cone(rr * 1.1, 1.4, t.cliff[2], { line: 0.05 }, 7), 0, y - 0.55, 0, Math.PI));
    for (let i = 0; i < 5; i++) {
      const a = rand() * Math.PI * 2, d = r * (0.6 + rand() * 0.5);
      const rock = cone(0.18 + rand() * 0.18, 0.5 + rand() * 0.5, t.cliff[1], { line: 0.04 }, 6);
      this.world.add(at(rock, Math.cos(a) * d, -1.8 - rand() * 1.6, Math.sin(a) * d, Math.PI));
    }

    // Theme features: Peak District (a gritstone tor, a dry-stone wall, heather) or Cornwall (a lighthouse,
    // a rock pool and sea pinks).
    if (this.state.theme === "beach") {
      const lh = group(cyl(0.22, 0.3, 1.4, "#FFFFFF"), at(cyl(0.23, 0.27, 0.25, "#E86A6A", { line: 0.02 }), 0, 0.15, 0),
        at(cyl(0.16, 0.16, 0.25, "#FFE9A8", { line: 0.02, opts: { emissive: "#FFD66B", emissiveIntensity: 0.6 } }), 0, 0.82, 0),
        at(cone(0.24, 0.3, "#E86A6A"), 0, 1.1, 0));
      this.world.add(at(lh, r * 0.12, 0.95, -r * 0.7));
      this.world.add(at(cyl(0.7, 0.7, 0.06, "#9ED8DB", { line: 0.03, opts: { transparent: true, opacity: 0.9 } }, 24), -r * 0.7, 0.27, r * 0.05));
      for (let i = 0; i < 12; i++) {
        const a = rand() * Math.PI * 2, d = r * (0.75 + rand() * 0.2);
        this.world.add(at(sphere(0.07, "#F2A6B8", { line: 0.015 }), Math.cos(a) * d, 0.3, Math.sin(a) * d));
      }
    } else {
      const tor = group();
      [[0, 0.25, 0, 0.9, 0.5, 0.7], [0.1, 0.7, 0.05, 0.7, 0.4, 0.55], [-0.05, 1.05, 0, 0.5, 0.3, 0.45]].forEach(([x, yy, z, a, b, c]) =>
        tor.add(at(part(new THREE.DodecahedronGeometry(0.5, 0), "#A89A8A", { line: 0.04 }), x, yy, z, 0, rand(), 0, [a, b, c])));
      this.world.add(at(tor, r * 0.12, 0.2, -r * 0.7));
      for (let i = 0; i < 6; i++) {
        const a = 2.3 + i * 0.16;
        this.world.add(at(box(0.36, 0.22, 0.2, i % 2 ? "#B7AA9B" : "#A6998A", { line: 0.02 }), Math.cos(a) * r * 0.86, 0.36, Math.sin(a) * r * 0.86, 0, -a));
      }
      for (let i = 0; i < 10; i++) {
        const a = Math.PI + rand() * 1.4, d = r * (0.55 + rand() * 0.35);
        const h = group(at(sphere(0.12, t.accent, { line: 0.02 }), 0, 0, 0, 0, 0, 0, [1, 0.7, 1]),
          at(sphere(0.08, "#C9B0DE", { line: 0.015 }), 0.1, 0.05, 0.04));
        this.world.add(at(h, Math.cos(a) * d, 0.3, Math.sin(a) * d));
      }
    }

    // Grows from what you do: wild flowers (habit ticks), the knowledge tower (study), a waterfall (focus).
    const fr = rng(11);
    for (let i = 0; i < w.wildFlowers; i++) {
      const a = fr() * Math.PI * 2, d = 0.8 + fr() * (r - 1.2);
      const f = group(at(cyl(0.012, 0.012, 0.16, "#6E9B5A", { line: 0 }), 0, 0.08, 0),
        at(sphere(0.05, ["#FFFFFF", "#FFE08A", "#F7B2C4", "#C9B6F2"][i % 4], { line: 0.012 }), 0, 0.17, 0));
      this.world.add(at(f, Math.cos(a) * d, 0.25, Math.sin(a) * d));
    }
    this.world.add(at(this._tower(w.towerFloors), -r * 0.42, 0.25, -r * 0.42));
    if (w.waterfall) {
      const fall = group(at(cyl(0.22, 0.32, 2.4, "#DDF3F8", { line: 0.02, opts: { transparent: true, opacity: 0.75, emissive: "#BFE6F0", emissiveIntensity: 0.4 } }, 12), 0, -1.1, 0),
        at(sphere(0.4, "#FFFFFF", { line: 0.02 }), 0, -2.3, 0, 0, 0, 0, [1, 0.5, 1]),
        at(cyl(0.4, 0.4, 0.08, "#9ED8DB", { line: 0.02 }, 16), 0, 0.12, 0));
      fall.userData.fall = true;
      this.world.add(at(fall, -r * 0.78, 0.2, r * 0.42));
    }
    // Weather: weeds you can tap (they clear when you confirm a day).
    const wr = rng(23);
    for (let i = 0; i < w.weeds; i++) {
      const a = wr() * Math.PI * 2, d = 1 + wr() * (r - 1.6);
      const weed = group(...[0, 1, 2].map((k) => at(cone(0.06, 0.35, "#5E7A4A", { line: 0.015 }, 5), (k - 1) * 0.06, 0.15, 0, 0, 0, (k - 1) * 0.4)));
      weed.userData.weed = true;
      this.world.add(at(weed, Math.cos(a) * d, 0.25, Math.sin(a) * d));
    }

    // Build spots and what's on them.
    this.slotMarkers = [];
    this.slotPos = [];
    for (let i = 0; i < SLOTS; i++) {
      const [a, d] = SLOT_AT[i].map((v, k) => (k ? v * r : v));
      const p = new THREE.Vector3(Math.cos(a) * d, 0.25, Math.sin(a) * d);
      this.slotPos.push(p);
      const key = this.state.items[i];
      if (key) {
        const m = this._item(key);
        m.userData = { ...m.userData, slot: i, item: key };
        m.traverse((c) => (c.userData.slot = i));
        this.world.add(at(m, p.x, p.y, p.z, 0, -a + Math.PI / 2));
      }
      const marker = cyl(0.42, 0.42, 0.05, "#FFF4D6", { line: 0.03, opts: { transparent: true, opacity: 0.85 } }, 24);
      marker.userData.slot = i;
      marker.userData.marker = true;
      marker.visible = !!this.placing && !key;
      this.slotMarkers.push(marker);
      this.world.add(at(marker, p.x, p.y + 0.02, p.z));
    }
  }

  _tower(floors) {
    const g = group(cyl(0.55, 0.6, 0.18, "#B38A68"));
    const cols = ["#C7B9E0", "#F5C6CF", "#B8D8C8", "#F7DDA0", "#B9D3EE"];
    for (let i = 0; i < floors; i++) {
      const fl = group(cyl(0.45, 0.47, 0.38, cols[i % cols.length], { line: 0.03 }),
        at(box(0.14, 0.18, 0.04, "#FFF4D6", { line: 0.015, opts: { emissive: "#FFE7A3", emissiveIntensity: 0.35 } }), 0, 0.02, 0.45));
      g.add(at(fl, 0, 0.28 + i * 0.4, 0));
    }
    g.add(at(cone(0.6, 0.6, "#8C6D9E", {}, 8), 0, 0.42 + floors * 0.4, 0));
    g.add(at(sphere(0.07, "#FFE08A", { opts: { emissive: "#FFD66B", emissiveIntensity: 0.5 } }), 0, 0.78 + floors * 0.4, 0));
    g.userData.tower = floors;
    g.traverse((c) => (c.userData.tower = floors));
    return g;
  }

  _item(key) {
    switch (key) {
      case "flowers": return group(...[0, 1, 2, 3, 4].map((i) => at(sphere(0.1, ["#F7B2C4", "#FFE08A", "#C9B6F2", "#FFFFFF", "#F2A541"][i]), Math.cos(i * 1.3) * 0.22, 0.12, Math.sin(i * 1.3) * 0.22)),
        at(cyl(0.34, 0.36, 0.08, "#8FB574", { line: 0.02 }), 0, 0.02, 0));
      case "lantern": return group(at(cyl(0.04, 0.05, 0.9, "#6B4A35"), 0, 0.45, 0),
        at(box(0.2, 0.24, 0.2, "#FFE9A8", { opts: { emissive: "#FFD66B", emissiveIntensity: 0.8 } }), 0, 0.98, 0), at(cone(0.17, 0.12, "#6B4A35", {}, 4), 0, 1.16, 0, 0, Math.PI / 4));
      case "bench": return group(at(box(0.8, 0.07, 0.28, "#C9A27E"), 0, 0.3, 0), at(box(0.8, 0.22, 0.05, "#C9A27E"), 0, 0.45, -0.12),
        ...[-0.32, 0.32].map((x) => at(box(0.06, 0.3, 0.24, "#9C7A63"), x, 0.15, 0)));
      case "tree": return group(at(cyl(0.1, 0.14, 0.8, "#9C7A63"), 0, 0.4, 0),
        ...[[0, 1.05, 0, 0.45], [0.28, 0.9, 0.1, 0.32], [-0.25, 0.92, -0.08, 0.33], [0.05, 1.3, -0.05, 0.3]].map(([x, y, z, s]) => at(sphere(s, "#F7C6D4"), x, y, z)));
      case "mushroom": return group(at(cyl(0.3, 0.36, 0.55, "#FFF4E2"), 0, 0.28, 0),
        at(part(new THREE.SphereGeometry(0.55, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), "#EE8A7A"), 0, 0.52, 0),
        ...[[0.2, 0.85, 0.3], [-0.3, 0.75, 0.2], [0.05, 0.95, -0.25], [0.35, 0.7, -0.2]].map(([x, y, z]) => at(sphere(0.07, "#FFFFFF", { line: 0.015 }), x, y, z)),
        at(box(0.16, 0.24, 0.04, "#9C7A63", { line: 0.015 }), 0, 0.14, 0.33));
      case "pond": return group(at(cyl(0.6, 0.6, 0.06, "#9ED8DB", { line: 0.03, opts: { transparent: true, opacity: 0.92 } }, 24), 0, 0.03, 0),
        ...[0, 1, 2, 3, 4, 5, 6].map((i) => at(sphere(0.1, "#B7AA9B", { line: 0.015 }), Math.cos(i * 0.9) * 0.66, 0.05, Math.sin(i * 0.9) * 0.66, 0, 0, 0, [1, 0.6, 1])),
        at(cyl(0.012, 0.012, 0.9, "#6B4A35", { line: 0 }), 0.45, 0.4, 0.2, 0, 0, -0.6));
      case "cottage": return group(at(box(0.9, 0.6, 0.75, "#FFF4E2"), 0, 0.3, 0),
        at(cone(0.75, 0.55, "#E58F6B", {}, 4), 0, 0.88, 0, 0, Math.PI / 4, 0, [1, 1, 0.9]),
        at(box(0.18, 0.3, 0.04, "#9C7A63", { line: 0.015 }), 0, 0.15, 0.38),
        ...[-0.25, 0.25].map((x) => at(box(0.16, 0.14, 0.04, "#BFE6F0", { line: 0.015 }), x, 0.38, 0.38)),
        at(box(0.12, 0.3, 0.12, "#B38A68"), 0.25, 1.0, -0.12));
      case "windmill": {
        const blades = group(...[0, 1, 2, 3].map((i) => at(box(0.12, 0.7, 0.03, "#FFF4E2", { line: 0.015 }), 0, 0, 0, 0, 0, (i * Math.PI) / 2)));
        blades.children.forEach((b, i) => { const a = (i * Math.PI) / 2; b.position.set(-Math.sin(a) * 0.38, Math.cos(a) * 0.38, 0); });
        this.spinners.push(blades);
        return group(at(cyl(0.25, 0.4, 1.3, "#F3E6D8"), 0, 0.65, 0), at(cone(0.32, 0.4, "#8C6D9E", {}, 8), 0, 1.5, 0), at(blades, 0, 1.25, 0.33));
      }
      default: return group();
    }
  }

  _buildAnimal(w) {
    if (this.animal) this.world.parent.remove(this.animal);
    this.animal = makeAnimal(this.state.animal);
    this.animal.traverse((c) => (c.userData.animal = true));
    this.animal.position.set(0.6, 0.25, 0.8);
    this.walk = { to: this.animal.position.clone(), wait: 1 };
    this.scene.add(this.animal);
  }

  _clouds() {
    const g = new THREE.Group(), rand = rng(3);
    for (let i = 0; i < 9; i++) {
      const c = group(...[0, 1, 2, 3].map((k) => at(sphere(0.5 + rand() * 0.4, "#FFFFFF", { line: 0.03, shadow: false }), k * 0.6 - 0.9, rand() * 0.3, rand() * 0.4)));
      const a = (i / 9) * Math.PI * 2;
      c.position.set(Math.cos(a) * (9 + rand() * 3), -2 + rand() * 4 - (i % 3), Math.sin(a) * (9 + rand() * 3));
      c.scale.setScalar(0.7 + rand() * 0.5);
      g.add(c);
    }
    return g;
  }

  // --- Taps ---

  _tap(e) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    this.raycaster.setFromCamera(this.pointer, this.camera);
    const hits = this.raycaster.intersectObjects([this.world, this.animal].filter(Boolean), true).filter((h) => h.object.visible);
    const u = hits.length ? hits[0].object.userData : {};
    if (u.animal) {
      this.hop = 1;
      this.say(this.state.hello || "Hi!");
    } else if (this.placing && u.slot !== undefined && !this.state.items[u.slot]) {
      this.onAction({ type: "buy", item: this.placing, slot: u.slot });
      this.setPlacing(null);
    } else if (u.slot !== undefined && this.state.items[u.slot]) {
      this.onAction({ type: "inspect", slot: u.slot, item: this.state.items[u.slot] });
    } else if (u.tower !== undefined) {
      this.say(u.tower ? `Knowledge tower: ${u.tower} floor${u.tower === 1 ? "" : "s"}. Every 4 hours of study adds one.` :
        "This is where your knowledge tower grows. Log 4 hours of study for its first floor.");
    } else if (hits.some((h) => h.object.parent?.userData.weed)) {
      this.say("Weeds grow when planned blocks get missed. Confirm a day on the timetable to clear them.");
    } else if (hits.some((h) => h.object.parent?.userData.fall || h.object.parent?.parent?.userData.fall)) {
      this.say("The waterfall started when you focused. Keep it flowing!");
    }
  }

  // --- Each frame ---

  _loop() {
    if (!this.running) return;
    requestAnimationFrame(this._loop);
    const dt = Math.min(this.clock.getDelta(), 0.05), t = this.clock.elapsedTime;
    this.world.position.y = Math.sin(t * 0.8) * 0.08;
    this.clouds.rotation.y += dt * 0.02;
    this.spinners.forEach((s) => (s.rotation.z += dt * (this.windSpeed || 0.5)));
    if (this.animal) this._walk(dt, t);
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
    if (this.bubble.classList.contains("on") && this.animal) {
      const p = this.animal.position.clone().add(new THREE.Vector3(0, 1.7 + this.world.position.y, 0)).project(this.camera);
      this.bubble.style.left = `${(p.x * 0.5 + 0.5) * this.root.clientWidth}px`;
      this.bubble.style.top = `${(-p.y * 0.5 + 0.5) * this.root.clientHeight}px`;
    }
  }

  _walk(dt, t) {
    const a = this.animal, w = this.walk, r = this.radius || 3;
    const by = 0.25 + this.world.position.y;
    if (w.wait > 0) {
      w.wait -= dt;
      a.position.y = by;
      if (w.wait <= 0) {
        const ang = Math.random() * Math.PI * 2, d = 0.5 + Math.random() * (r - 1.4);
        w.to.set(Math.cos(ang) * d, 0, Math.sin(ang) * d);
      }
    } else {
      const dx = w.to.x - a.position.x, dz = w.to.z - a.position.z, dist = Math.hypot(dx, dz);
      if (dist < 0.05) w.wait = 1.5 + Math.random() * 3;
      else {
        const sp = Math.min(dist, dt * 0.9);
        a.position.x += (dx / dist) * sp; a.position.z += (dz / dist) * sp;
        a.rotation.y = Math.atan2(dx, dz);
      }
      a.position.y = by + Math.abs(Math.sin(t * 9)) * 0.08;
    }
    if (this.hop) {
      this.hop = Math.max(0, this.hop - dt * 1.6);
      a.position.y = by + Math.sin((1 - this.hop) * Math.PI) * 0.6;
    }
    a.userData.head.rotation.z = Math.sin(t * 1.7) * 0.06;
  }
}

export { THEMES };
