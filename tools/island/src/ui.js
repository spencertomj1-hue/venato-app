// The panels over the island: credits, the shop, "My animal" (build your own), the theme, and a status line.
// The same panels work in Venato and in the standalone demo; what an action does is up to `act`.

import { CATALOGUE, world } from "./economy.js";
import { THEMES } from "./scene.js";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SPECIES_NAMES = { cat: "Cat", fox: "Fox", bunny: "Bunny", bear: "Bear", sloth: "Sloth", frog: "Frog", owl: "Owl", panda: "Panda" };
const SPECIES_FEEL = { cat: "independent", fox: "clever", bunny: "quick", bear: "steady", sloth: "unhurried", frog: "adaptable", owl: "thoughtful", panda: "gentle" };

export class Panels {
  constructor(root, island, act) {
    this.root = root; this.island = island; this.act = act;
    this.el = document.createElement("div");
    this.el.className = "si-ui";
    this.el.innerHTML = `
      <div class="si-top">
        <div class="si-chip si-name"></div>
        <div class="si-chip si-credits" title="Credits come from what you do in Venato"></div>
        <div class="si-buttons">
          <button data-open="shop">Shop</button><button data-open="animal">My animal</button><button data-open="theme">Island</button><button data-open="help">?</button>
        </div>
      </div>
      <div class="si-status"></div>
      <div class="si-hint"></div>
      <div class="si-sheet" hidden><button class="si-close" aria-label="Close">×</button><div class="si-body"></div></div>
      <div class="si-toast"></div>`;
    root.appendChild(this.el);
    this.el.querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => this.open(b.dataset.open)));
    this.el.querySelector(".si-close").onclick = () => this.close();
    this.sheet = this.el.querySelector(".si-sheet");
    this.body = this.el.querySelector(".si-body");
  }

  update(state) {
    this.state = state;
    const w = world(state.stats);
    this.el.querySelector(".si-name").textContent = `${state.animal.name ? state.animal.name + "'s island" : "My island"} · ${THEMES[state.theme]?.name || ""}`;
    this.el.querySelector(".si-credits").innerHTML = `<i></i>${state.credits} credit${state.credits === 1 ? "" : "s"}`;
    const weather = w.fog > 0.35 ? "Foggy" : w.fog > 0.05 ? "Misty" : "Clear skies";
    const s = state.stats;
    this.el.querySelector(".si-status").textContent =
      `${weather} · ${s.confirmedDays || 0} days confirmed · knowledge tower ${w.towerFloors} floor${w.towerFloors === 1 ? "" : "s"} · ${w.wildFlowers} wild flowers`;
    if (!this.sheet.hidden && this.which !== "help") this.open(this.which, true);
  }

  toast(text) {
    const t = this.el.querySelector(".si-toast");
    t.textContent = text;
    t.classList.add("on");
    clearTimeout(this._tt);
    this._tt = setTimeout(() => t.classList.remove("on"), 4200);
  }

  hint(text) {
    const h = this.el.querySelector(".si-hint");
    h.textContent = text || "";
    h.classList.toggle("on", !!text);
  }

  close() { this.sheet.hidden = true; this.which = null; }

  open(which, keep) {
    this.which = which;
    this.sheet.hidden = false;
    const s = this.state;
    if (which === "shop") this._shop(s);
    else if (which === "animal") this._animal(s);
    else if (which === "theme") this._theme(s);
    else this._help();
    if (!keep) this.body.scrollTop = 0;
  }

  _shop(s) {
    const free = Object.keys(s.items).length < 8;
    this.body.innerHTML = `<h3>Shop</h3><p class="si-sub">Buy something, then tap a glowing spot on the island to put it there. ${free ? "" : "<b>Every spot is full: tap something on the island to remove it first.</b>"}</p>
      <div class="si-grid">${CATALOGUE.items.map((it) => `
        <button class="si-card" data-buy="${it.key}" ${s.credits < it.cost || !free ? "disabled" : ""}>
          <b>${esc(it.name)}</b><span>${esc(it.blurb)}</span><em>${it.cost} credits</em></button>`).join("")}</div>
      <h4>How you earn</h4>
      <ul class="si-earn">
        <li>Confirm a day on the timetable: <b>${CATALOGUE.earn.confirm_day}</b></li>
        <li>Tick a habit: <b>${CATALOGUE.earn.habit_tick}</b></li>
        <li>Every 15 minutes of focus: <b>${CATALOGUE.earn.focus_15min}</b></li>
        <li>Finish a to-do: <b>${CATALOGUE.earn.todo_done}</b> · each hour of study: <b>${CATALOGUE.earn.study_hour}</b></li>
        <li>Do your weekly review: <b>${CATALOGUE.earn.week_reviewed}</b></li>
      </ul>`;
    this.body.querySelectorAll("[data-buy]").forEach((b) => (b.onclick = () => {
      this.close();
      this.island.setPlacing(b.dataset.buy);
      this.hint("Tap a glowing spot to place it · tap here to cancel");
      this.el.querySelector(".si-hint").onclick = () => { this.island.setPlacing(null); this.hint(""); };
    }));
  }

  _animal(s) {
    const a = s.animal, owned = new Set(s.owned || []);
    const tip = s.suggested ? `<p class="si-tip">Your planner type (${esc(s.suggested.type)}) suggests a <b>${esc(SPECIES_NAMES[s.suggested.species])}</b>, but pick whoever feels like you.</p>` : "";
    this.body.innerHTML = `<h3>My animal</h3><p class="si-sub">Which animal feels most like you this term? You can change any time.</p>${tip}
      <div class="si-grid si-small">${CATALOGUE.species.map((sp) => `
        <button class="si-card ${a.species === sp ? "on" : ""}" data-sp="${sp}"><b>${SPECIES_NAMES[sp]}${s.suggested?.species === sp ? " ✦" : ""}</b><span>${SPECIES_FEEL[sp]}</span></button>`).join("")}</div>
      <h4>Colour</h4><div class="si-swatches">${CATALOGUE.colours.map((c) => `<button class="si-sw ${a.colour === c ? "on" : ""}" style="background:${c}" data-col="${c}" aria-label="${c}"></button>`).join("")}</div>
      <h4>Something to wear</h4><div class="si-grid si-small">${CATALOGUE.wear.map((w) => {
        const have = w.cost === 0 || owned.has(w.key);
        return `<button class="si-card ${a.wear === w.key ? "on" : ""}" data-wear="${w.key}" ${!have && s.credits < w.cost ? "disabled" : ""}>
          <b>${esc(w.name)}</b><em>${have ? (a.wear === w.key ? "Wearing" : "Yours") : w.cost + " credits"}</em></button>`;
      }).join("")}</div>
      <h4>Name</h4><div class="si-row"><input class="si-input" maxlength="20" value="${esc(a.name || "")}" placeholder="Give them a name"><button class="si-btn" data-name>Save</button></div>`;
    const send = (patch) => this.act({ type: "animal", animal: { ...this.state.animal, ...patch } });
    this.body.querySelectorAll("[data-sp]").forEach((b) => (b.onclick = () => send({ species: b.dataset.sp })));
    this.body.querySelectorAll("[data-col]").forEach((b) => (b.onclick = () => send({ colour: b.dataset.col })));
    this.body.querySelectorAll("[data-wear]").forEach((b) => (b.onclick = () => {
      const k = b.dataset.wear, it = CATALOGUE.wear.find((w) => w.key === k);
      if (it.cost && !owned.has(k)) this.act({ type: "buy_wear", item: k });
      else send({ wear: k });
    }));
    const input = this.body.querySelector(".si-input");
    // Typing a new name replaces the old one. After the tap, so Safari doesn't move the cursor back (iOS needs setSelectionRange).
    input.onfocus = () => setTimeout(() => input.setSelectionRange(0, input.value.length), 0);
    const save = () => send({ name: input.value.trim().slice(0, 20) });
    this.body.querySelector("[data-name]").onclick = save;
    input.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); input.blur(); save(); } };   // the phone keyboard's Done/Go
  }

  _theme(s) {
    this.body.innerHTML = `<h3>Your island</h3><p class="si-sub">Mountains or the seaside?</p>
      <div class="si-grid si-two">
        <button class="si-card ${s.theme === "mountain" ? "on" : ""}" data-theme="mountain"><b>Mountain</b><span>Peak District: gritstone tors, heather and dry-stone walls.</span></button>
        <button class="si-card ${s.theme === "beach" ? "on" : ""}" data-theme="beach"><b>Beach</b><span>Cornwall: a sandy cove, a lighthouse, rock pools and sea pinks.</span></button>
      </div>
      <h4>What grows by itself</h4>
      <ul class="si-earn">
        <li><b>Land</b> spreads a little with every day you confirm.</li>
        <li><b>The knowledge tower</b> gains a floor for every 4 hours of study.</li>
        <li><b>Wild flowers</b> bloom for every habit you tick.</li>
        <li><b>A waterfall</b> starts once you've focused for 25 minutes.</li>
        <li><b>Fog and weeds</b> come with missed blocks and distracted time. Nothing is ever lost: confirm a day and they clear.</li>
      </ul>`;
    this.body.querySelectorAll("[data-theme]").forEach((b) => (b.onclick = () => this.act({ type: "theme", theme: b.dataset.theme })));
  }

  _help() {
    this.body.innerHTML = `<h3>Sky Island</h3>
      <p>Your island grows from your real week in Venato. Drag to turn it, pinch or scroll to zoom, and tap things: your animal, the tower, the weeds.</p>
      <p>Credits buy decorations and clothes; they come from confirming days, ticking habits, focusing and studying. Some milestones bring a surprise gift.</p>
      <p class="si-sub">Bad days bring weather, not damage: nothing you've built is ever taken away.</p>`;
  }

  inspect(slot, item) {
    const it = CATALOGUE.items.find((i) => i.key === item);
    this.which = "inspect";
    this.sheet.hidden = false;
    this.body.innerHTML = `<h3>${esc(it?.name || item)}</h3><p class="si-sub">${esc(it?.blurb || "")}</p>
      <button class="si-btn si-danger" data-rm>Put it away</button><p class="si-sub">Putting it away frees the spot. Credits aren't refunded.</p>`;
    this.body.querySelector("[data-rm]").onclick = () => { this.act({ type: "remove", slot }); this.close(); };
  }
}

export const CSS = `
.si-root { position: relative; width: 100%; height: 100%; min-height: 420px; overflow: hidden; border-radius: 18px;
  font-family: ui-rounded, "SF Pro Rounded", "Nunito", "Quicksand", system-ui, sans-serif; color: #4A3428; transition: background .8s; }
.si-canvas { position: absolute; inset: 0; width: 100% !important; height: 100% !important; touch-action: none; cursor: grab; }
.si-ui { position: absolute; inset: 0; pointer-events: none; }
.si-ui > * { pointer-events: auto; }
.si-top { position: absolute; top: 12px; left: 12px; right: 12px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; pointer-events: none; }
.si-top > * { pointer-events: auto; }
.si-chip { background: #FFF8EE; border: 2px solid #6B4A35; border-radius: 999px; padding: 5px 12px; font-weight: 700; font-size: 14px; box-shadow: 0 3px 0 #6B4A3533; }
.si-credits i { display: inline-block; width: 12px; height: 12px; border-radius: 50%; background: #F7C948; border: 2px solid #B7862A; margin-right: 6px; vertical-align: -1px; }
.si-buttons { margin-left: auto; display: flex; gap: 6px; }
.si-buttons button, .si-btn { font: inherit; font-weight: 700; font-size: 14px; color: #4A3428; background: #FFE9C7; border: 2px solid #6B4A35;
  border-radius: 14px; padding: 6px 12px; cursor: pointer; box-shadow: 0 3px 0 #6B4A35; transition: transform .08s; }
.si-buttons button:active, .si-btn:active { transform: translateY(2px); box-shadow: 0 1px 0 #6B4A35; }
.si-status { position: absolute; left: 12px; bottom: 12px; background: #FFF8EEE6; border: 2px solid #6B4A35; border-radius: 12px; padding: 5px 10px; font-size: 13px; font-weight: 600; }
.si-hint { position: absolute; left: 50%; top: 64px; transform: translateX(-50%); background: #6B4A35; color: #FFF8EE; border-radius: 999px; padding: 6px 14px; font-weight: 700; font-size: 13px; display: none; cursor: pointer; }
.si-hint.on { display: block; animation: si-pulse 1.4s infinite; }
@keyframes si-pulse { 50% { opacity: .75; } }
.si-sheet { position: absolute; right: 12px; top: 58px; bottom: 54px; width: min(360px, calc(100% - 24px)); background: #FFF8EE; border: 2px solid #6B4A35; border-radius: 18px;
  box-shadow: 0 6px 0 #6B4A3540; overflow: hidden; display: flex; }
.si-sheet[hidden] { display: none; }
.si-body { overflow-y: auto; padding: 14px 16px 18px; width: 100%; }
.si-body h3 { margin: 0 0 4px; font-size: 20px; } .si-body h4 { margin: 14px 0 6px; font-size: 14px; }
.si-sub { font-size: 13px; opacity: .8; margin: 0 0 8px; }
.si-close { position: absolute; top: 6px; right: 6px; width: 36px; height: 36px; border-radius: 50%; border: 2px solid #6B4A35;
  background: #FFF8EE; font-size: 20px; line-height: 1; color: #6B4A35; cursor: pointer; z-index: 2; box-shadow: 0 2px 0 #6B4A3540; }
.si-body { padding-right: 48px !important; }        /* the close button has its own lane: nothing scrolls under it */
.si-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; } .si-small { grid-template-columns: repeat(3, 1fr); } .si-two { grid-template-columns: 1fr 1fr; }
.si-card { font: inherit; text-align: left; background: #FFFFFF; border: 2px solid #D9C3AC; border-radius: 14px; padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 2px; color: #4A3428; }
.si-card b { font-size: 14px; } .si-card span { font-size: 12px; opacity: .75; } .si-card em { font-style: normal; font-size: 12px; font-weight: 700; color: #B7862A; }
.si-card.on { border-color: #6B4A35; background: #FFE9C7; } .si-card:disabled { opacity: .45; cursor: not-allowed; }
.si-swatches { display: flex; gap: 8px; flex-wrap: wrap; } .si-sw { width: 30px; height: 30px; border-radius: 50%; border: 2px solid #D9C3AC; cursor: pointer; }
.si-sw.on { border-color: #6B4A35; box-shadow: 0 0 0 3px #FFE9C7; }
.si-row { display: flex; gap: 8px; } .si-input { flex: 1; font: inherit; border: 2px solid #D9C3AC; border-radius: 12px; padding: 6px 10px; color: #4A3428; background: #fff; }
.si-earn { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.6; }
.si-danger { background: #FFD9D2; }
.si-tip { font-size: 13px; background: #FFE9C7; border-radius: 10px; padding: 6px 10px; margin: 0 0 8px; }
.si-bubble { position: absolute; transform: translate(-50%, -100%); background: #FFF8EE; border: 2px solid #6B4A35; border-radius: 14px; padding: 7px 11px;
  font-size: 13px; font-weight: 600; max-width: 230px; text-align: center; opacity: 0; transition: opacity .25s; pointer-events: none; }
.si-bubble.on { opacity: 1; }
.si-bubble::after { content: ""; position: absolute; left: 50%; bottom: -8px; transform: translateX(-50%) rotate(45deg); width: 10px; height: 10px; background: #FFF8EE; border-right: 2px solid #6B4A35; border-bottom: 2px solid #6B4A35; }
.si-toast { position: absolute; left: 50%; bottom: 56px; transform: translate(-50%, 20px); background: #FFE9C7; border: 2px solid #6B4A35; border-radius: 14px; padding: 8px 14px; font-weight: 700; font-size: 14px; opacity: 0; transition: all .3s; pointer-events: none; max-width: 80%; text-align: center; }
.si-toast.on { opacity: 1; transform: translate(-50%, 0); }
@media (max-width: 560px) { .si-top { gap: 5px; } .si-chip { font-size: 12px; padding: 3px 9px; } .si-buttons { margin-left: 0; gap: 4px; }
  .si-buttons button { font-size: 12px; padding: 4px 9px; } .si-status { font-size: 11px; right: 12px; } .si-small { grid-template-columns: 1fr 1fr; }
  .si-sheet { top: 96px; } }
`;
