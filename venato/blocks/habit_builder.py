"""
Habit builder: turns a goal into small daily habits that are easy to start, and gentle when one slips.

Venato's goals already count a habit's ticks (goals.habit_id). This block adds a plan to each habit:
  who      "I'm someone who..." (the kind of person each tick is evidence for)
  cue      when it happens: "after <something I already do>", or a time and a place
  tiny     a version that takes two minutes or less, for days when the full one won't happen
  setup    one change to the room or the phone that makes it easier
and reads the ticks it already has to give:
  reps       how many times it's been done (what builds a habit is repetition, not the calendar)
  comebacks  times it was picked up again after a miss
  flags      a second miss in a row ("never miss twice"); missed often lately -> try the tiny version;
             four steady weeks -> offer a slightly bigger step
A weekly check (keep / shrink / grow / drop) and an accountability partner code (no server: a
friend pastes it into their own Venato) round it off.

The ideas are well known from habit research and popular books; the wording here is Venato's own.
"""

import re
import sqlite3
import uuid
from datetime import date, timedelta

from venato import store
from venato.blocks import Block, Widget

SCHEMA = """
CREATE TABLE IF NOT EXISTS hb_plan (
    habit_id   INTEGER PRIMARY KEY REFERENCES habits(id) ON DELETE CASCADE,
    who        TEXT,              -- "I'm someone who ..." (without the start)
    after      TEXT,              -- "after <this>, I'll do it": something the user already does
    at_time    TEXT,              -- "07:30", or free text ("after lunch")
    place      TEXT,
    tiny       TEXT,              -- the two-minute version
    setup      TEXT,              -- one change that makes it easier
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hb_check (
    habit_id   INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    week_start TEXT NOT NULL,
    choice     TEXT NOT NULL CHECK (choice IN ('keep', 'shrink', 'grow', 'drop')),
    PRIMARY KEY (habit_id, week_start)
);
CREATE TABLE IF NOT EXISTS hb_partner (
    id       TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    code     TEXT NOT NULL,
    added_at TEXT NOT NULL
);
"""

FIELDS = ("who", "after", "at_time", "place", "tiny", "setup")
LIMIT = 120                      # characters per field
CHOICES = {"keep": "Keep it", "shrink": "Make it smaller", "grow": "Make it a bit bigger", "drop": "Drop it"}


# --- The plan for each habit ---

def get_plan(habit_id):
    """The habit's plan: {field: text or ""} (all empty when it has none yet)."""
    with store.db() as conn:
        row = conn.execute(f"SELECT {', '.join(FIELDS)} FROM hb_plan WHERE habit_id = ?", (habit_id,)).fetchone()
    return {f: (row[i] or "") if row else "" for i, f in enumerate(FIELDS)}


def save_plan(habit_id, **fields):
    """Save some of a habit's plan fields (the others stay). ValueError on an unknown field or habit."""
    bad = set(fields) - set(FIELDS)
    if bad:
        raise ValueError(f"Unknown field: {', '.join(sorted(bad))}")
    plan = get_plan(habit_id)
    plan.update({k: str(v or "").strip()[:LIMIT] for k, v in fields.items()})
    with store.db() as conn:
        if not conn.execute("SELECT 1 FROM habits WHERE id = ?", (habit_id,)).fetchone():
            raise ValueError("That habit doesn't exist.")
        conn.execute(f"INSERT OR REPLACE INTO hb_plan (habit_id, {', '.join(FIELDS)}, updated_at) "
                     f"VALUES (?, {', '.join('?' * len(FIELDS))}, ?)",
                     (habit_id, *(plan[f] for f in FIELDS), store.stamp()))
    return plan


def add_habit(name, per_week=None, **plan):
    """A new habit (in Venato's own habits list, so the Daily Log and goals see it) with its plan.
    Returns its id. ValueError if the name is empty or taken."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("The habit needs a name.")
    if store.find_habit(name):
        raise ValueError(f"There's already a habit called '{name}'.")
    store.add_habit(name[:60], per_week)
    hid = store.find_habit(name[:60])[0]
    if plan:
        save_plan(hid, **plan)
    return hid


def _clean_name(text):
    return re.sub(r"\s+", " ", text.strip().rstrip(".")) if text else ""


def cue_line(name, plan):
    """When the habit happens, as one line that works for any habit name: 'After my morning coffee: Read 10
    pages (07:30, kitchen table).' or 'Gym: 18:00, uni gym.' or "" with no cue."""
    what = _clean_name(name) or "It"
    where = ", ".join(x for x in (plan.get("at_time", "").strip(), plan.get("place", "").strip()) if x)
    after = _clean_name(plan.get("after", ""))
    if after:
        return f"After {after}: {what}" + (f" ({where})." if where else ".")
    if where:
        return f"{what}: {where}."
    return ""


def who_line(plan):
    who = _clean_name(plan.get("who", ""))
    if not who:
        return ""
    who = re.sub(r"^(i'?m|i am)\s+(someone|a person)\s+who\s+", "", who, flags=re.I)
    return f"I'm someone who {who}."


# --- Reading the ticks ---

def _dates(done_dates):
    return sorted(date.fromisoformat(d) if isinstance(d, str) else d for d in done_dates)


def comebacks(done_dates):
    """Times the habit was done again after at least one missed day (the first tick ever doesn't count)."""
    ds = _dates(done_dates)
    return sum(1 for a, b in zip(ds, ds[1:]) if (b - a).days > 1)


def missed_in_a_row(done_dates, today, started=None):
    """Whole days missed in a row before today (today itself is still open). Counts no further back
    than the day the habit started (its first tick, or `started`)."""
    ds = set(_dates(done_dates))
    first = min(ds) if ds else started
    if first is None:
        return 0
    n, day = 0, today - timedelta(days=1)
    while day >= first and day not in ds:
        n, day = n + 1, day - timedelta(days=1)
    return n


def missed_weeks_in_a_row(done_dates, per_week, today):
    """Weeks before this one in a row that fell short of `per_week` (since the first tick)."""
    ds = _dates(done_dates)
    if not ds:
        return 0
    first_week = store.week_start_of(ds[0])
    n, week = 0, store.week_start_of(today) - timedelta(weeks=1)
    while week >= first_week and sum(week <= d < week + timedelta(days=7) for d in ds) < per_week:
        n, week = n + 1, week - timedelta(weeks=1)
    return n


def done_in_last(done_dates, today, days=7):
    """Ticks in the `days` days before today (today not included: it isn't over)."""
    start = today - timedelta(days=days)
    return sum(start <= d < today for d in _dates(done_dates))


def steady_weeks(done_dates, today, per_week=None, weeks=4):
    """Were each of the last `weeks` whole weeks on target? (per_week, or 6 of 7 days for a daily habit)"""
    need = per_week or 6
    ds = _dates(done_dates)
    if not ds:
        return False
    this_week = store.week_start_of(today)
    if store.week_start_of(ds[0]) > this_week - timedelta(weeks=weeks):
        return False                                        # not that old yet
    for k in range(1, weeks + 1):
        w = this_week - timedelta(weeks=k)
        if sum(w <= d < w + timedelta(days=7) for d in ds) < need:
            return False
    return True


def status(habit_id, today=None, done_dates=None):
    """What Venato says about a habit today: {"reps", "comebacks", "done_today", "second_miss" (a second
    miss in a row is coming, or for a weekly habit a second short week), "shrink" (missed often lately: try
    the tiny version), "grow" (four steady weeks: offer a bigger step), "missed" (days or weeks in a row)}."""
    today = today or store.local_today()
    dates = done_dates if done_dates is not None else store.get_habit_dates(habit_id)
    per_week = store.habit_targets().get(habit_id)
    ds = _dates(dates)
    done_today = today in ds
    if per_week:
        missed = missed_weeks_in_a_row(dates, per_week, today)
        second = missed >= 1 and _week_ticks(ds, today) < per_week
        shrink = missed >= 2
    else:
        missed = 0 if done_today else missed_in_a_row(dates, today)
        second = missed >= 1 and not done_today
        shrink = len(ds) > 0 and (today - ds[0]).days >= 7 and done_in_last(dates, today) <= 4
    return {"reps": len(ds), "comebacks": comebacks(dates), "done_today": done_today, "missed": missed,
            "per_week": per_week,
            "second_miss": bool(second), "shrink": bool(shrink and not done_today),
            "grow": steady_weeks(dates, today, per_week)}


def _week_ticks(ds, day):
    w = store.week_start_of(day)
    return sum(w <= d < w + timedelta(days=7) for d in ds)


def nudge(name, plan, st):
    """One kind line for a habit's state, or "". Never guilt: no 'failed', 'broke', 'lost'."""
    tiny = _clean_name(plan.get("tiny", ""))
    small = f"even just {tiny[0].lower() + tiny[1:]}" if tiny else "even a small part of it"
    if st["second_miss"]:
        if st.get("per_week"):
            return f"Last week was a short one, which happens. This week, {small} keeps it going."
        if st.get("missed", 1) >= 2:
            return f"A few days off happens. Pick it up today with {small}."
        return f"One miss is normal. Today is the one that matters: {small} keeps it going."
    if st["shrink"]:
        return (f"It's been a hard few days for this one. Try only the small version for a week: {tiny}."
                if tiny else "It's been a hard few days for this one. Give it a two-minute version and do just that for a week.")
    if st["grow"]:
        return "Four steady weeks. Ready for a slightly bigger step? Only if it still feels easy."
    return ""


def goals_for(habit_id, day=None):
    """The goals this habit's ticks count toward, with their long-term goal: [{"title", "value", "target",
    "unit", "life_goal"}]."""
    out = []
    for g in store.goals_open(day):
        if g.get("habit_id") == habit_id:
            lg = store.get_life_goal(g["life_goal_id"]) if g.get("life_goal_id") else None
            out.append({"id": g["id"], "title": g["title"], "value": g["value"], "target": g["target"],
                        "unit": g.get("unit"), "life_goal": lg["title"] if lg else None})
    return out


def link_goal(goal_id, habit_id):
    """Make a goal count this habit's ticks (Venato's own link; Goals shows it too)."""
    store.update_goal(goal_id, habit_id=habit_id)


def overview(today=None):
    """Every habit with its plan, sentences, status, nudge and goals, in name order."""
    today = today or store.local_today()
    out = []
    for hid, name in store.get_habits():
        plan = get_plan(hid)
        st = status(hid, today)
        out.append({"id": hid, "name": name, "plan": plan, "cue": cue_line(name, plan), "who": who_line(plan),
                    "status": st, "nudge": nudge(name, plan, st), "goals": goals_for(hid, today),
                    "per_week": store.habit_targets().get(hid)})
    return out


def tick(habit_id, day=None, done=True):
    with store.db() as conn:
        store.set_habit_done(conn, habit_id, (day or store.local_today()).isoformat(), done)


# --- Weekly check ---

def set_check(habit_id, week_start, choice):
    if choice not in CHOICES:
        raise ValueError(f"Choose one of: {', '.join(CHOICES)}")
    with store.db() as conn:
        conn.execute("INSERT OR REPLACE INTO hb_check VALUES (?, ?, ?)", (habit_id, week_start.isoformat(), choice))


def checks(week_start):
    with store.db() as conn:
        return dict(conn.execute("SELECT habit_id, choice FROM hb_check WHERE week_start = ?",
                                 (week_start.isoformat(),)).fetchall())


# --- Accountability partner (no server: codes) ---

CODE = re.compile(r"^HB1-(\d{8})-(\d{1,3})-(\d{1,3})$")


def week_summary(today=None):
    """Last whole week, all habits: {"week_start", "done", "planned"} (planned: 7 a day, or each weekly target)."""
    today = today or store.local_today()
    w = store.week_start_of(today) - timedelta(weeks=1)
    targets = store.habit_targets()
    done = planned = 0
    for hid, _ in store.get_habits():
        ds = _dates(store.get_habit_dates(hid))
        done += min(sum(w <= d < w + timedelta(days=7) for d in ds), targets.get(hid, 7))
        planned += targets.get(hid, 7)
    return {"week_start": w, "done": done, "planned": planned}


def share_code(summary):
    return f"HB1-{summary['week_start']:%Y%m%d}-{summary['done']}-{summary['planned']}"


def parse_code(code):
    m = CODE.match(str(code or "").strip().upper())
    if not m:
        raise ValueError("That isn't a habit code (it looks like HB1-20261130-12-14).")
    w, done, planned = m.groups()
    done, planned = int(done), int(planned)
    if planned == 0 or done > planned:
        raise ValueError("That code doesn't add up.")
    return {"week_start": date(int(w[:4]), int(w[4:6]), int(w[6:])), "done": done, "planned": planned}


def add_partner(name, code):
    name = str(name or "").strip()[:60]
    if not name:
        raise ValueError("Give your partner a name.")
    parsed = parse_code(code)
    with store.db() as conn:
        conn.execute("INSERT INTO hb_partner VALUES (?, ?, ?, ?)",
                     (uuid.uuid4().hex, name, share_code(parsed), store.stamp()))
    return {"name": name, **parsed}


def partners():
    with store.db() as conn:
        rows = conn.execute("SELECT id, name, code FROM hb_partner ORDER BY added_at, rowid").fetchall()
    return [{"id": i, "name": n, **parse_code(c)} for i, n, c in rows]


def remove_partner(pid):
    with store.db() as conn:
        conn.execute("DELETE FROM hb_partner WHERE id = ?", (pid,))


# --- Hooks into the app ---

def _page():
    from venato.ui import habit_builder as ui
    ui.render_page()


def _home():
    from venato.ui import habit_builder as ui
    ui.render_home()


def _status():
    rows = overview()
    if not rows:
        return "Add a habit"
    return f"{sum(r['status']['done_today'] for r in rows)} of {len(rows)} today"


def _needs():
    out = []
    for r in overview():
        if r["status"]["second_miss"] and not r["status"]["done_today"]:
            tiny = r["plan"]["tiny"]
            out.append({"text": f"{r['name']}: today keeps it going" + (f" (even just {tiny})" if tiny else ""),
                        "page": "Habit builder"})
    return out[:3]


def _context():
    rows = overview()
    if not rows:
        return "Habit builder: no habits yet."
    parts = []
    for r in rows:
        s = r["status"]
        bits = [f"{s['reps']} reps", "done today" if s["done_today"] else "not yet today"]
        if s["second_miss"]:
            bits.append("second miss coming")
        if r["plan"]["tiny"]:
            bits.append(f"small version: {r['plan']['tiny']}")
        parts.append(f"{r['name']} ({', '.join(bits)})")
    return "Habit builder: " + "; ".join(parts) + "."


def _review(first, last):
    lines = []
    for r in overview(last):
        ds = [d for d in _dates(store.get_habit_dates(r["id"])) if first <= d <= last]
        lines.append(f"{r['name']}: {len(ds)} of {r['per_week'] or 7}")
    return {"title": "Habits", "lines": lines}


PROMPT = ("Habit builder: each habit may have a plan: who the user wants to be, a cue (after something they already "
          "do, or a time and place), a two-minute small version, and one change that makes it easier. When a habit "
          "slips, suggest the small version rather than pushing harder; one miss is normal, help them avoid a second "
          "in a row. Talk about reps and comebacks, not broken streaks. Never shame.")


BLOCK = Block("hbuild", "Habit builder", ":material/self_improvement:",
              "Turn a goal into small daily habits: a cue, a two-minute version, and help when one slips.",
              group="Plan", page=_page, schema=SCHEMA, order=56, prompt=PROMPT, context=_context, needs=_needs,
              review=_review,
              widgets=[Widget("hbuild", "Habit builder", _home, "wide", ("small", "wide", "large"), status=_status,
                              colour="#15803D")])
