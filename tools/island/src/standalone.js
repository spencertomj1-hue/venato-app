// The standalone demo: the island on its own, with buttons that stand in for doing things in Venato.
// Saved in this browser (localStorage).

import { Island } from "./scene.js";
import { Panels, CSS } from "./ui.js";
import { animalSays } from "./economy.js";
import { apply, credits } from "./game.js";

const KEY = "venato-sky-island-demo-v1";
const START = () => ({
  stats: { confirmedDays: 4, habitTicks: 6, focusMinutes: 60, studyHours: 5, todosDone: 3, weeksReviewed: 0,
           week: { confirmed: 2, missed: 2, distractedHours: 1, followedPct: 62 } },
  theme: "mountain", animal: { species: "sloth", colour: "#C9A27E", wear: "none", name: "Mossy" },
  items: {}, owned: [], spent: 0, gifts: [],
});

let game;
try { game = JSON.parse(localStorage.getItem(KEY)) || START(); } catch (e) { game = START(); }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(game)); } catch (e) {} };

document.head.insertAdjacentHTML("beforeend", `<style>${CSS}
  html, body { margin: 0; height: 100%; background: #F6F1E8; }
  .si-page { display: grid; grid-template-columns: 1fr 250px; gap: 14px; height: 100vh; padding: 14px; box-sizing: border-box;
    font-family: ui-rounded, "SF Pro Rounded", "Nunito", system-ui, sans-serif; color: #4A3428; }
  .si-demo { background: #FFF8EE; border: 2px solid #6B4A35; border-radius: 18px; padding: 14px; overflow-y: auto; }
  .si-demo h2 { margin: 0 0 4px; font-size: 18px; } .si-demo p { font-size: 13px; margin: 0 0 10px; opacity: .8; }
  .si-demo button { display: block; width: 100%; margin: 6px 0; text-align: left; }
  .si-demo .si-bad { background: #E9E4F0; } .si-demo .si-reset { background: #fff; font-weight: 600; margin-top: 16px; }
  @media (max-width: 760px) { .si-page { grid-template-columns: 1fr; grid-template-rows: 62vh auto; height: auto; } }
</style>`);
document.body.innerHTML = `<div class="si-page"><div class="si-root"></div><aside class="si-demo">
  <h2>Try your week</h2><p>In Venato these happen when you use the app. Here, press them and watch the island.</p>
  <button class="si-btn" data-do="confirm">Confirm today on the timetable</button>
  <button class="si-btn" data-do="habit">Tick a habit</button>
  <button class="si-btn" data-do="focus">Focus for 25 minutes</button>
  <button class="si-btn" data-do="study">Study for 2 hours</button>
  <button class="si-btn" data-do="todo">Finish a to-do</button>
  <button class="si-btn" data-do="review">Do the weekly review</button>
  <button class="si-btn si-bad" data-do="miss">Miss a planned block</button>
  <button class="si-btn si-bad" data-do="distract">An hour distracted</button>
  <button class="si-btn si-reset" data-do="reset">Start again</button>
  <p style="margin-top:12px">A Venato prototype · made-up data.</p></aside></div>`;

const root = document.querySelector(".si-root");
const view = () => ({ ...game, credits: credits(game), hello: animalSays(game.stats, game.animal.name) });
let panels;
const island = new Island(root, (a) => act(a));
panels = new Panels(root, island, (a) => act(a));
window.skyIsland = island;               // for tests

function act(a) {
  if (a.type === "inspect") return panels.inspect(a.slot, a.item);
  const r = apply(game, a);
  game = r.game; save(); draw();
  if (a.type === "buy") panels.hint("");
  if (r.message) panels.toast(r.message);
}

function draw() { const v = view(); island.update(v); panels.update(v); }

const DO = {
  confirm: (s) => { s.confirmedDays++; s.week.confirmed++; s.week.missed = Math.max(0, s.week.missed - 2); s.week.distractedHours = Math.max(0, s.week.distractedHours - 1); s.week.followedPct = Math.min(100, s.week.followedPct + 8); return "Day confirmed: +10 credits, the land grew and the fog lifted."; },
  habit: (s) => { s.habitTicks++; return "Habit ticked: +3 credits and a wild flower."; },
  focus: (s) => { s.focusMinutes += 25; return "25 minutes of focus: +1 credit" + (s.focusMinutes >= 25 ? " (and the waterfall flows)." : "."); },
  study: (s) => { s.studyHours += 2; return "2 hours of study: +4 credits. Every 4 hours adds a tower floor."; },
  todo: (s) => { s.todosDone++; return "To-do done: +2 credits."; },
  review: (s) => { s.weeksReviewed++; s.week = { confirmed: 0, missed: 0, distractedHours: 0, followedPct: 50 }; return "Weekly review done: +15 credits. A fresh week begins."; },
  miss: (s) => { s.week.missed++; s.week.followedPct = Math.max(0, s.week.followedPct - 10); return "A missed block: weeds and a little fog. Confirm a day to clear them."; },
  distract: (s) => { s.week.distractedHours++; return "An hour distracted: the sky clouds over a bit."; },
};
document.querySelectorAll("[data-do]").forEach((b) => (b.onclick = () => {
  if (b.dataset.do === "reset") { game = START(); save(); draw(); return panels.toast("Fresh island."); }
  const msg = DO[b.dataset.do](game.stats);
  const r = apply(game, { type: "none" });            // checks for milestone gifts
  game = r.game; save(); draw();
  panels.toast(r.message || msg);
  island.say(animalSays(game.stats, game.animal.name));
}));
draw();
