// The look: soft toon shading in 3 bands and warm brown outlines (an "inverted hull": a slightly bigger
// back-facing copy of each mesh), pastel colours. Every model in the island is built from these helpers.

import * as THREE from "three";

export const OUTLINE = "#6B4A35";

let gradient;
function gradientMap() {
  if (!gradient) {
    gradient = new THREE.DataTexture(new Uint8Array([120, 200, 255]), 3, 1, THREE.RedFormat);
    gradient.minFilter = gradient.magFilter = THREE.NearestFilter;
    gradient.needsUpdate = true;
  }
  return gradient;
}

const mats = new Map();
export function toon(colour, opts = {}) {
  const key = colour + JSON.stringify(opts);
  if (!mats.has(key)) mats.set(key, new THREE.MeshToonMaterial({ color: colour, gradientMap: gradientMap(), ...opts }));
  return mats.get(key);
}

const outlineMat = new THREE.MeshBasicMaterial({ color: OUTLINE, side: THREE.BackSide });

// A mesh with an outline. `line` is how thick (relative); 0 = none.
export function part(geometry, colour, { line = 0.06, shadow = true, opts } = {}) {
  geometry.computeBoundingSphere();
  const m = new THREE.Mesh(geometry, toon(colour, opts));
  m.castShadow = shadow;
  m.receiveShadow = true;
  if (line) {
    const r = geometry.boundingSphere.radius || 1;
    const o = new THREE.Mesh(geometry, outlineMat);
    o.scale.setScalar(1 + line / Math.max(r, 0.15));
    o.position.copy(geometry.boundingSphere.center).multiplyScalar(-(o.scale.x - 1));
    o.raycast = () => {};
    m.add(o);
  }
  return m;
}

export const sphere = (r, c, o) => part(new THREE.SphereGeometry(r, 20, 14), c, o);
export const box = (x, y, z, c, o) => part(new THREE.BoxGeometry(x, y, z), c, o);
export const cyl = (rt, rb, h, c, o, seg = 16) => part(new THREE.CylinderGeometry(rt, rb, h, seg), c, o);
export const cone = (r, h, c, o, seg = 16) => part(new THREE.ConeGeometry(r, h, seg), c, o);
export const capsule = (r, l, c, o) => part(new THREE.CapsuleGeometry(r, l, 6, 14), c, o);

export function at(obj, x, y, z, rx = 0, ry = 0, rz = 0, s) {
  obj.position.set(x, y, z);
  obj.rotation.set(rx, ry, rz);
  if (s !== undefined) Array.isArray(s) ? obj.scale.set(...s) : obj.scale.setScalar(s);
  return obj;
}

export function group(...children) {
  const g = new THREE.Group();
  children.forEach((c) => c && g.add(c));
  return g;
}

// A tiny seeded random, so an island looks the same every time it's drawn.
export function rng(seed = 1) {
  let s = seed >>> 0 || 1;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}
