"""
Sky Island: a small 3D floating island that grows from what you do in Venato, with an animal you build
yourself and credits to spend on decorations and clothes.

Two kinds of growth, on purpose:
  - The island itself grows from real actions: land from confirmed days, the knowledge tower from study
    hours, wild flowers from habit ticks, a waterfall once you've focused. Nobody buys these.
  - Credits (earned from the same actions) buy decorations and things for your animal; milestone gifts
    arrive as surprises.
Missed blocks and distracted time bring weather (fog and weeds), never damage: confirming a day clears it.

The numbers here are worked out from the database every time (nothing to keep in step); only what the user
chose and bought is stored. The rules match tools/island/src/game.js (the standalone demo); the shop and the
earning rates are in venato/ui/components/island_catalogue.json, read by both. The 3D page itself is built
from tools/island (see its README) into venato/ui/components/island_component.js.
"""

import json
from datetime import timedelta
from pathlib import Path

from venato import cache, store
from venato.blocks import Block, Widget

CATALOGUE = json.loads((Path(__file__).resolve().parents[1] / "ui" / "components" / "island_catalogue.json")
                       .read_text(encoding="utf-8"))
ITEMS = {i["key"]: i for i in CATALOGUE["items"]}
WEAR = {w["key"]: w for w in CATALOGUE["wear"]}
SLOTS = 8
STUDY_WORDS = ("study", "revision", "revise", "lecture", "class", "module", "seminar", "lab")
DEFAULT_ANIMAL = {"species": "cat", "colour": "#F4E3C9", "wear": "none", "name": ""}

SCHEMA = """
CREATE TABLE IF NOT EXISTS island_game (
    one     INTEGER PRIMARY KEY CHECK (one = 1),
    theme   TEXT NOT NULL DEFAULT 'mountain',      -- mountain (Peak District) / beach (Cornwall)
    animal  TEXT NOT NULL,                         -- JSON {species, colour, wear, name}
    owned   TEXT NOT NULL DEFAULT '[]',            -- JSON: clothes bought
    gifts   TEXT NOT NULL DEFAULT '[]',            -- JSON: milestone gifts given (their at_days)
    spent   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS island_items (
    slot    INTEGER PRIMARY KEY CHECK (slot BETWEEN 0 AND 7),
    item    TEXT NOT NULL,
    at      TEXT NOT NULL
);
"""


# --- What you did (read from the rest of Venato) ---

def stats(today=None):
    """Remembered until the data changes (Home's tile and every chat message ask for it); see _stats."""
    return _stats_cached((today or store.local_today()).isoformat())


def _stats(today_iso):
    """The numbers the island grows from: {confirmedDays, habitTicks, focusMinutes, todosDone, studyHours,
    weeksReviewed, week: {confirmed, missed, distractedHours, followedPct}} (all time, and this week)."""
    from datetime import date
    from venato import pace, review
    today = date.fromisoformat(today_iso)
    first_ever = "2000-01-01"
    confirmed = set(store.confirmed_days(first_ever, today))
    with store.db() as conn:
        habit_ticks = conn.execute("SELECT COUNT(*) FROM habit_log WHERE date <= ?", (today.isoformat(),)).fetchone()[0]
        todos_done = conn.execute("SELECT COUNT(*) FROM todos WHERE done = 1").fetchone()[0]
        focus = conn.execute("SELECT COALESCE(SUM(minutes), 0) FROM focus_sessions WHERE kind IN ('focus', 'track')").fetchone()[0]
        reviewed = conn.execute("SELECT COUNT(*) FROM weekly_reviews WHERE seen_at IS NOT NULL").fetchone()[0]
    cats = store.load_categories()
    names = {cid: str(n).lower() for cid, n in zip(cats["id"], cats["name"])}

    def hours(blocks, words):
        return sum((store.slot_of(b["end"]) - store.slot_of(b["start"])) / 2 for b in blocks
                   if any(w in names.get(b["category_id"], "") or w in str(b["category_id"] or "").lower() for w in words))

    actual = [b for b in store.blocks_between(first_ever, today.isoformat(), "actual") if b["date"] in confirmed]
    week_first = pace.week_days(today)[0]
    this_week = [b for b in actual if b["date"] >= week_first.isoformat()]
    missed = sum(1 for m in store.status_log(week_first, today) if m["status"] == "missed")
    return {
        "confirmedDays": len(confirmed), "habitTicks": habit_ticks, "focusMinutes": round(focus),
        "todosDone": todos_done, "studyHours": round(hours(actual, STUDY_WORDS), 1), "weeksReviewed": reviewed,
        "week": {"confirmed": sum(1 for d in confirmed if d >= week_first.isoformat()), "missed": missed,
                 "distractedHours": hours(this_week, ("distract",)),
                 "followedPct": review.summary(week_first)["followed_pct"]},
    }


_stats_cached = cache.cached(_stats)


def earned(s):
    e = CATALOGUE["earn"]
    return int(s["confirmedDays"] * e["confirm_day"] + s["habitTicks"] * e["habit_tick"]
               + (s["focusMinutes"] // 15) * e["focus_15min"] + s["todosDone"] * e["todo_done"]
               + int(s["studyHours"]) * e["study_hour"] + s["weeksReviewed"] * e["week_reviewed"])


# --- What you chose and bought ---

def _row():
    with store.db() as conn:
        r = conn.execute("SELECT theme, animal, owned, gifts, spent FROM island_game WHERE one = 1").fetchone()
        if not r:
            conn.execute("INSERT INTO island_game (one, animal) VALUES (1, ?)", (json.dumps(DEFAULT_ANIMAL),))
            r = ("mountain", json.dumps(DEFAULT_ANIMAL), "[]", "[]", 0)
        items = dict(conn.execute("SELECT slot, item FROM island_items").fetchall())
    return {"theme": r[0], "animal": {**DEFAULT_ANIMAL, **json.loads(r[1])}, "owned": json.loads(r[2]),
            "gifts": json.loads(r[3]), "spent": r[4], "items": items}


def _save(g):
    with store.db() as conn:
        conn.execute("UPDATE island_game SET theme = ?, animal = ?, owned = ?, gifts = ?, spent = ? WHERE one = 1",
                     (g["theme"], json.dumps(g["animal"]), json.dumps(g["owned"]), json.dumps(g["gifts"]), g["spent"]))
        conn.execute("DELETE FROM island_items")
        conn.executemany("INSERT INTO island_items (slot, item, at) VALUES (?, ?, ?)",
                         [(s, i, store.stamp()) for s, i in g["items"].items()])


def _give_gifts(g, s):
    """Milestone gifts not given yet: placed on the first free spot. Returns the last gift's text, or ""."""
    text = ""
    for gift in CATALOGUE["gifts"]:
        if s["confirmedDays"] >= gift["at_days"] and gift["at_days"] not in g["gifts"]:
            g["gifts"].append(gift["at_days"])
            free = next((i for i in range(SLOTS) if i not in g["items"]), None)
            if free is not None:
                g["items"][free] = gift["item"]
            text = gift["text"]
    return text


def game(today=None):
    """Everything the island page draws, with milestone gifts handed out: {stats, credits, theme, animal,
    items: {slot: item}, owned, message}."""
    s = stats(today)
    g = _row()
    message = _give_gifts(g, s)
    if message:
        _save(g)
    return {"stats": s, "credits": earned(s) - g["spent"], "theme": g["theme"], "animal": g["animal"],
            "items": {str(k): v for k, v in g["items"].items()}, "owned": g["owned"], "message": message,
            "suggested": suggested_animal()}


def suggested_animal():
    """{"type", "species"} from the Planner type quiz when it's been taken (a suggestion for My animal), or None."""
    from venato.blocks import planner_type as pt
    r = pt.latest()
    return {"type": pt.TYPES[r["type"]]["name"], "species": pt.TYPE_ANIMAL[r["type"]]} if r else None


def act(action, today=None):
    """Apply one action from the island page; returns a message for it ("" when nothing to say). Actions:
    {type: "buy", item, slot} | {type: "buy_wear", item} | {type: "remove", slot} |
    {type: "animal", animal: {species, colour, wear, name}} | {type: "theme", theme}."""
    s = stats(today)
    g = _row()
    credits = earned(s) - g["spent"]
    kind = (action or {}).get("type")
    if kind == "buy":
        item, slot = action.get("item"), action.get("slot")
        if item not in ITEMS or not isinstance(slot, int) or not 0 <= slot < SLOTS or slot in g["items"]:
            return "That spot isn't free."
        if credits < ITEMS[item]["cost"]:
            return "Not enough credits yet."
        g["items"][slot] = item
        g["spent"] += ITEMS[item]["cost"]
    elif kind == "buy_wear":
        item = action.get("item")
        if item not in WEAR or credits < WEAR[item]["cost"]:
            return "Not enough credits yet."
        if item not in g["owned"]:
            g["owned"].append(item)
            g["spent"] += WEAR[item]["cost"]
        g["animal"]["wear"] = item
    elif kind == "remove":
        g["items"].pop(action.get("slot"), None)
    elif kind == "animal":
        a = action.get("animal") or {}
        if a.get("species") in CATALOGUE["species"]:
            g["animal"]["species"] = a["species"]
        if a.get("colour") in CATALOGUE["colours"]:
            g["animal"]["colour"] = a["colour"]
        if a.get("wear") in WEAR and (WEAR[a["wear"]]["cost"] == 0 or a["wear"] in g["owned"]):
            g["animal"]["wear"] = a["wear"]
        if isinstance(a.get("name"), str):
            g["animal"]["name"] = a["name"].strip()[:20]
    elif kind == "theme":
        if action.get("theme") in ("mountain", "beach"):
            g["theme"] = action["theme"]
    else:
        return ""
    _save(g)
    return ""


# --- Hooks into the app ---

def _page():
    from venato.ui import island as ui
    ui.render_page()


def _home():
    from venato.ui import island as ui
    ui.render_home()


def _status():
    g = game()
    return f"{g['credits']} credit{'' if g['credits'] == 1 else 's'}"


def _context():
    g = game()
    s = g["stats"]
    return (f"Sky Island: {g['credits']} credits; {s['confirmedDays']} days confirmed; knowledge tower from "
            f"{s['studyHours']} h of study; their animal is a {g['animal']['species']}"
            + (f" called {g['animal']['name']}." if g["animal"]["name"] else "."))


PROMPT = ("Sky Island: the user has a small island that grows from what they do (confirmed days, habits, focus, "
          "study) and credits to decorate it. You may mention it as encouragement (\"that's another floor on your "
          "knowledge tower\"), but never as pressure or guilt.")

BLOCK = Block("island", "Sky Island", ":material/landscape:",
              "A little 3D island that grows from your week, with an animal you build yourself and credits to spend.",
              group="People & life", page=_page, schema=SCHEMA, order=58, prompt=PROMPT, context=_context,
              widgets=[Widget("island", "Sky Island", _home, "small", ("small", "wide"), status=_status, colour="#6FA36B")])
