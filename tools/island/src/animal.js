// Your animal: chibi proportions (a big head on a small body), kawaii face (dot eyes with a highlight,
// blush), in eight species, any of the pastel coats, with something to wear.

import * as THREE from "three";
import { at, capsule, cone, cyl, group, sphere, part } from "./look.js";

const DARK = "#3B2A22";
const PINK = "#F4A6B5";
const CREAM = "#FFF4E2";

function shade(hex, f) {
  const c = new THREE.Color(hex);
  c.offsetHSL(0, 0, f);
  return "#" + c.getHexString();
}

function eye(x, big = false) {
  const r = big ? 0.075 : 0.05;
  const e = group(sphere(r, DARK, { line: 0 }), at(sphere(r * 0.38, "#FFFFFF", { line: 0, shadow: false }), r * 0.35, r * 0.4, r * 0.75));
  return at(e, x, 0.02, 0.36);
}

function face(head, species, coat) {
  const owl = species === "owl", frog = species === "frog";
  if (owl) {
    for (const x of [-0.15, 0.15]) {
      head.add(at(cyl(0.13, 0.13, 0.03, CREAM, { line: 0.02 }), x, 0.04, 0.37, Math.PI / 2));
      head.add(at(eye(x, true), x, 0.04, 0.4));
    }
    head.add(at(cone(0.05, 0.1, "#F2A541", { line: 0.02 }), 0, -0.08, 0.42, Math.PI / 2));
  } else if (frog) {
    for (const x of [-0.17, 0.17]) {
      head.add(at(sphere(0.13, coat), x, 0.3, 0.12));
      head.add(at(eye(0, true), x, 0.32, 0.2));
    }
  } else {
    head.add(eye(-0.14), eye(0.14));
  }
  if (species === "sloth") {
    head.add(at(sphere(0.3, CREAM, { line: 0.02 }), 0, -0.02, 0.17, 0, 0, 0, [1, 0.7, 0.55]));
    for (const s of [-1, 1]) head.add(at(sphere(0.09, shade(coat, -0.35), { line: 0 }), 0.14 * s, 0.0, 0.33, 0, 0, s * 0.5, [1.4, 0.6, 0.4]));
    head.children.filter((c) => c.userData.eye).forEach((c) => (c.position.z += 0.02));
  }
  if (species === "panda") {
    for (const s of [-1, 1]) head.add(at(sphere(0.085, DARK, { line: 0 }), 0.14 * s, 0.01, 0.32, 0, 0, s * -0.4, [1.2, 0.9, 0.5]));
  }
  if (["fox", "bear", "panda", "cat"].includes(species)) {
    const muzzle = species === "fox" || species === "bear" ? CREAM : shade(coat, 0.06);
    head.add(at(sphere(0.12, muzzle, { line: 0.02 }), 0, -0.13, 0.32, 0, 0, 0, [1.3, 0.85, 0.8]));
    head.add(at(sphere(0.035, DARK, { line: 0 }), 0, -0.09, 0.42));
  }
  if (!owl) for (const s of [-1, 1]) head.add(at(sphere(0.06, PINK, { line: 0, shadow: false }), 0.24 * s, -0.1, 0.3, 0, 0, 0, [1.3, 0.7, 0.4]));
}

function ears(head, species, coat) {
  const inner = PINK;
  if (species === "cat" || species === "fox") {
    const big = species === "fox" ? 1.3 : 1;
    for (const s of [-1, 1]) {
      head.add(at(cone(0.12 * big, 0.24 * big, coat, {}, 4), 0.25 * s, 0.38, 0, 0, Math.PI / 4, s * -0.35));
      head.add(at(cone(0.07 * big, 0.15 * big, inner, { line: 0 }, 4), 0.25 * s, 0.37, 0.05, 0.1, Math.PI / 4, s * -0.35));
    }
  } else if (species === "bunny") {
    for (const s of [-1, 1]) {
      head.add(at(capsule(0.08, 0.38, coat), 0.13 * s, 0.6, -0.02, 0, 0, s * -0.12));
      head.add(at(capsule(0.04, 0.3, inner, { line: 0 }), 0.13 * s, 0.6, 0.05, 0, 0, s * -0.12));
    }
  } else if (species === "bear" || species === "panda") {
    for (const s of [-1, 1]) head.add(at(sphere(0.11, species === "panda" ? DARK : coat), 0.29 * s, 0.32, -0.02));
  } else if (species === "owl") {
    for (const s of [-1, 1]) head.add(at(cone(0.07, 0.18, coat, {}, 5), 0.24 * s, 0.4, 0, 0, 0, s * -0.4));
  }
}

function tail(body, species, coat) {
  if (species === "fox") {
    const t = group(at(sphere(0.18, coat), 0, 0, 0, 0, 0, 0, [0.8, 0.8, 1.6]), at(sphere(0.1, CREAM, { line: 0.02 }), 0, 0.02, -0.22));
    body.add(at(t, 0, 0.12, -0.32, -0.6));
  } else if (species === "cat") {
    body.add(at(capsule(0.05, 0.35, coat), 0.05, 0.25, -0.28, -0.5, 0, 0.3));
  } else if (species === "bunny" || species === "bear" || species === "panda") {
    body.add(at(sphere(0.08, species === "panda" ? DARK : species === "bunny" ? CREAM : coat), 0, 0.05, -0.27));
  } else if (species === "owl") {
    for (const s of [-1, 1]) body.add(at(sphere(0.14, shade(coat, -0.12)), 0.26 * s, 0.12, 0, 0, 0, 0, [0.45, 1, 0.8]));
  }
}

function wear(head, body, item) {
  if (item === "scarf") {
    body.add(at(part(new THREE.TorusGeometry(0.2, 0.055, 8, 20), "#E86A6A", { line: 0.03 }), 0, 0.28, 0, Math.PI / 2));
    body.add(at(cyl(0.05, 0.05, 0.2, "#E86A6A", { line: 0.02 }), 0.12, 0.17, 0.17, 0.3));
  } else if (item === "beanie") {
    head.add(at(part(new THREE.SphereGeometry(0.43, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), "#7FA7D9"), 0, 0.1, 0, -0.1));
    head.add(at(sphere(0.09, "#FFFFFF"), 0, 0.55, -0.04));
  } else if (item === "crown") {
    const ring = group();
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * Math.PI * 2;
      ring.add(at(sphere(0.06, ["#F7B2C4", "#FFE08A", "#C9B6F2"][i % 3]), Math.cos(a) * 0.3, 0, Math.sin(a) * 0.3));
    }
    head.add(at(ring, 0, 0.33, 0, -0.15));
  } else if (item === "straw") {
    head.add(at(cyl(0.55, 0.55, 0.03, "#EFCF8A", { line: 0.02 }, 24), 0, 0.34, 0, -0.12));
    head.add(at(cyl(0.26, 0.3, 0.2, "#EFCF8A", { line: 0.02 }), 0, 0.44, -0.02, -0.12));
    head.add(at(cyl(0.305, 0.305, 0.05, "#E86A6A", { line: 0 }), 0, 0.37, -0.01, -0.12));
  } else if (item === "specs") {
    for (const s of [-1, 1]) head.add(at(part(new THREE.TorusGeometry(0.075, 0.015, 6, 18), DARK, { line: 0 }), 0.14 * s, 0.02, 0.41));
    head.add(at(cyl(0.01, 0.01, 0.12, DARK, { line: 0 }), 0, 0.03, 0.42, 0, 0, Math.PI / 2));
  }
}

// {species, colour, wear} -> a Group standing on y = 0, facing +z, about 1.3 tall.
export function makeAnimal({ species = "cat", colour = "#F4E3C9", wear: item = "none" } = {}) {
  const coat = species === "panda" ? "#FAFAF7" : species === "frog" && colour === "#F4E3C9" ? "#B8C9A3" : colour;
  const body = group(at(capsule(0.25, 0.18, coat), 0, 0.3, 0));
  const belly = species === "owl" || species === "panda" || species === "sloth" ? CREAM : shade(coat, 0.07);
  body.add(at(sphere(0.18, belly, { line: 0.02 }), 0, 0.27, 0.12, 0, 0, 0, [1, 1.1, 0.6]));
  const limb = species === "panda" ? DARK : shade(coat, -0.06);
  for (const s of [-1, 1]) {
    body.add(at(sphere(0.09, limb), 0.13 * s, 0.05, 0.05, 0, 0, 0, [1, 0.7, 1.3]));                 // feet
    const arm = species === "sloth" ? capsule(0.06, 0.22, limb) : sphere(0.08, limb);
    body.add(at(arm, 0.27 * s, 0.32, 0.05, 0, 0, s * (species === "sloth" ? 0.5 : 0.3)));             // arms
  }
  const head = group(sphere(0.42, coat));
  head.userData.head = true;
  face(head, species, coat);
  ears(head, species, coat);
  tail(body, species, coat);
  wear(head, body, item);
  at(head, 0, 0.82, 0);
  const a = group(body, head);
  a.userData = { head, body };
  return a;
}
