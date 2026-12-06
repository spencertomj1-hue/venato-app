// The island inside Venato (a Streamlit v2 component). Python sends {game, hello, message}; actions go back
// as the "act" trigger ({type, ...}) and Python checks and saves them (venato/blocks/island.py).

import { Island } from "./scene.js";
import { Panels, CSS } from "./ui.js";

const instances = new WeakMap();
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2);

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector(".si-root");
  let inst = instances.get(root);
  if (!inst) {
    // Styles go next to the island (Venato draws components in their own shadow DOM, so the page's <head> doesn't reach).
    root.insertAdjacentHTML("beforebegin", `<style>${CSS}</style>`);
    root.style.height = (data.height || 620) + "px";
    inst = {};
    const act = (a) => (a.type === "inspect" ? inst.panels.inspect(a.slot, a.item) : inst.send(a));
    inst.island = new Island(root, act);
    inst.panels = new Panels(root, inst.island, act);
    instances.set(root, inst);
    root.skyIsland = inst.island;           // for tests
  }
  inst.send = (a) => setTriggerValue("act", { ...a, nonce: uid() });
  inst.island.start();
  inst.island.update(data.game);
  inst.panels.update(data.game);
  inst.panels.hint("");
  if (data.message && data.message !== inst.lastMessage) inst.panels.toast(data.message);
  inst.lastMessage = data.message;
  return () => inst.island.stop();
}
