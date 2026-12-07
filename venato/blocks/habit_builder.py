"""
Habit builder: turns a goal into small daily habits that are easy to start, and gentle when one slips.

Venato's goals already count a habit's ticks (goals.habit_id). This block adds a plan to each habit:
  who      "I'm someone who..." (the kind of person each tick is evidence for)
  cue      when it happens: "after <something I already do>", or a time and a place
  tiny     a version that takes two minutes or less, for days when the full one won't happen
  setup    one change to the room or the phone that makes it easier
and reads the ticks it already has to give:
  reps       how many times it's been done (what builds a habit is repetition, not the calendar)
  comebacks  times it was picked up again after a miss (for a weekly habit: after a short week)
  one nudge  at most one kind line per habit, in this order of importance:
             start       added but never done yet
             restart     back after a week or more away (a fresh start, not a telling-off)
             second_miss one miss is normal; today keeps it going (for a weekly habit: last week was short)
             small_week  the user chose a small-version week: the small version counts as done
             shrink      missed often lately: try only the small version for a week
             grow        four steady weeks: offer a slightly bigger step
             goal_ended  the goal it moved has ended: set the next one?
  shrink and grow can be snoozed ("Not now", two weeks). The weekly check acts: shrink starts a small-version
  week, grow renames the habit to its next step (history kept), drop archives it here (undoable; the habit and
  its ticks stay on the Daily Log). An accountability partner code (no server) rounds it off.

The ideas are well known from habit research and popular books; the wording here is Venato's own.
"""

import re
import uuid
from datetime import date, timedelta

from venato import store
from venato.blocks import Block, Widget

SCHEMA = """
CREATE TABLE IF NOT EXISTS hb_plan (
    habit_id     INTEGER PRIMARY KEY REFERENCES habits(id) ON DELETE CASCADE,
    who          TEXT,              -- "I'm someone who ..." (without the start)
    after        TEXT,              -- something the user already does; the habit comes after it
    at_time      TEXT,              -- "07:30", or free text ("after lunch")
    place        TEXT,
    tiny         TEXT,              -- the two-minute version
    setup        TEXT,              -- one change that makes it easier
    updated_at   TEXT NOT NULL,
    created_on   TEXT,              -- the day it was added here (NULL: added on the Daily Log)
    small_until  TEXT,              -- a small-version week runs to this day (inclusive)
    snooze_until TEXT,              -- "Not now": no shrink / grow suggestion before this day
    grown_on     TEXT,              -- the day it last grew (steady weeks count from here)
    archived     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS hb_check (
    habit_id   INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    week_start TEXT NOT NULL,
    choice     TEXT NOT NULL CHECK (choice IN ('keep', 'shrink', 'grow', 'drop')),
    PRIMARY KEY (habit_id, week_start)
);
CREATE TABLE IF NOT EXISTS hb_pause (          -- "Taking a break": nothing counts as missed on these days
    first TEXT NOT NULL,
    last  TEXT NOT NULL,
    PRIMARY KEY (first)
);
CREATE TABLE IF NOT EXISTS hb_partner (
    id       TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    code     TEXT NOT NULL,
    added_at TEXT NOT NULL
);
"""

FIELDS = ("who", "after", "at_time", "place", "tiny", "setup")
STATE = ("created_on", "small_until", "snooze_until", "grown_on", "archived")
LIMIT = 120                      # characters per field
CHOICES = {"keep": "Keep it", "shrink": "Make it smaller", "grow": "Make it a bit bigger", "drop": "Drop it"}
SNOOZE_DAYS = 14
RESTART_AFTER = 7                # days missed in a row that count as a break, not a slip
GOAL_ENDED_DAYS = 14             # how long "set the next goal?" stays up after a goal's deadline
STALE_START_DAYS = 14            # never started after this long: ask "still want it?" instead of "ready?"
MANY_HABITS = 4                  # adding this many or more: a gentle "each one gets harder" check
SETTING = "habit_reminders_in_needs"   # settings.json: show habit lines in Home's Needs you (default on)


# --- Pauses (exams, illness, holidays) ---

def pauses():
    """[(first, last)] dates, oldest first."""
    with store.db() as conn:
        return [(_d(a), _d(b)) for a, b in conn.execute("SELECT first, last FROM hb_pause ORDER BY first")]


def pause(until, today=None):
    """Pause every habit from today to `until` (inclusive): no nudges, and those days never count as missed."""
    today = today or store.local_today()
    if until < today:
        raise ValueError("Pick a day from today on.")
    with store.db() as conn:
        conn.execute("DELETE FROM hb_pause WHERE first >= ?", (today.isoformat(),))
        conn.execute("UPDATE hb_pause SET last = ? WHERE first < ? AND last >= ?",
                     ((today - timedelta(days=1)).isoformat(), today.isoformat(), today.isoformat()))
        conn.execute("INSERT INTO hb_pause VALUES (?, ?)", (today.isoformat(), until.isoformat()))


def end_pause(today=None):
    """Stop the current pause (yesterday becomes its last day; one starting today is removed)."""
    today = today or store.local_today()
    with store.db() as conn:
        conn.execute("DELETE FROM hb_pause WHERE first >= ?", (today.isoformat(),))
        conn.execute("UPDATE hb_pause SET last = ? WHERE last >= ?",
                     ((today - timedelta(days=1)).isoformat(), today.isoformat()))


def paused_on(day, spans):
    return any(a <= day <= b for a, b in spans)


def current_pause(today=None, spans=None):
    today = today or store.local_today()
    return next(((a, b) for a, b in (spans if spans is not None else pauses()) if a <= today <= b), None)


def _paused_days(spans, first, last):
    out = set()
    for a, b in spans:
        d = max(a, first)
        while d <= min(b, last):
            out.add(d)
            d += timedelta(days=1)
    return out


def _migrate(conn):
    """Columns added after the first version of hb_plan."""
    have = {r[1] for r in conn.execute("PRAGMA table_info(hb_plan)")}
    for col, decl in (("created_on", "TEXT"), ("small_until", "TEXT"), ("snooze_until", "TEXT"),
                      ("grown_on", "TEXT"), ("archived", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            conn.execute(f"ALTER TABLE hb_plan ADD COLUMN {col} {decl}")


# --- The plan for each habit ---

def _plan_rows(conn):
    cols = (*FIELDS, *STATE)
    rows = conn.execute(f"SELECT habit_id, {', '.join(cols)} FROM hb_plan").fetchall()
    return {r[0]: dict(zip(cols, r[1:])) for r in rows}


def _blank():
    return {**{f: "" for f in FIELDS}, "created_on": None, "small_until": None, "snooze_until": None,
            "grown_on": None, "archived": 0}


def get_plan(habit_id):
    """The habit's plan and state: {field: text or ""} plus created_on / small_until / snooze_until / grown_on
    (ISO dates or None) and archived (0 / 1)."""
    with store.db() as conn:
        row = _plan_rows(conn).get(habit_id)
    plan = _blank()
    if row:
        plan.update({k: (v or "") if k in FIELDS else v for k, v in row.items()})
    return plan


def _write(habit_id, plan):
    with store.db() as conn:
        if not conn.execute("SELECT 1 FROM habits WHERE id = ?", (habit_id,)).fetchone():
            raise ValueError("That habit doesn't exist.")
        cols = (*FIELDS, *STATE)
        conn.execute(f"INSERT OR REPLACE INTO hb_plan (habit_id, {', '.join(cols)}, updated_at) "
                     f"VALUES (?, {', '.join('?' * len(cols))}, ?)",
                     (habit_id, *(plan[c] for c in cols), store.stamp()))


def save_plan(habit_id, **fields):
    """Save some of a habit's plan fields (the others stay). ValueError on an unknown field or habit."""
    bad = set(fields) - set(FIELDS)
    if bad:
        raise ValueError(f"Unknown field: {', '.join(sorted(bad))}")
    plan = get_plan(habit_id)
    plan.update({k: str(v or "").strip()[:LIMIT] for k, v in fields.items()})
    _write(habit_id, plan)
    return plan


def _set_state(habit_id, **state):
    plan = get_plan(habit_id)
    plan.update(state)
    _write(habit_id, plan)


def add_habit(name, per_week=None, **plan):
    """A new habit (in Venato's own habits list, so the Daily Log and goals see it) with its plan.
    Returns its id. ValueError if the name is empty or taken."""
    name = str(name or "").strip()[:60]
    if not name:
        raise ValueError("The habit needs a name.")
    if store.find_habit(name):
        raise ValueError(f"There's already a habit called '{name}'.")
    store.add_habit(name, per_week)
    hid = store.find_habit(name)[0]
    save_plan(hid, **plan)
    _set_state(hid, created_on=store.local_today().isoformat())
    return hid


def _clean_name(text):
    return re.sub(r"\s+", " ", text.strip().rstrip(".")) if text else ""


def cue_line(name, plan):
    """When the habit happens, as one line that works for any habit name: 'After my morning coffee: Read 10
    pages (07:30, kitchen table).' or 'Gym: 18:00, uni gym.' or "" with no cue."""
    what = _clean_name(name) or "It"
    where = ", ".join(x for x in ((plan.get("at_time") or "").strip(), (plan.get("place") or "").strip()) if x)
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


def _week_ticks(ds, week):
    return sum(week <= d < week + timedelta(days=7) for d in ds)


def comebacks(done_dates, per_week=None):
    """Times the habit was picked up again after a miss. Daily: a tick after at least one missed day (the first
    tick ever doesn't count). Weekly: a week on target after a short week (gaps between planned days aren't misses)."""
    ds = _dates(done_dates)
    if not per_week:
        return sum(1 for a, b in zip(ds, ds[1:]) if (b - a).days > 1)
    if not ds:
        return 0
    weeks, w = [], store.week_start_of(ds[0])
    last = store.week_start_of(ds[-1])
    while w <= last:
        weeks.append(_week_ticks(ds, w) >= per_week)
        w += timedelta(weeks=1)
    return sum(1 for a, b in zip(weeks, weeks[1:]) if b and not a)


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
    while week >= first_week and _week_ticks(ds, week) < per_week:
        n, week = n + 1, week - timedelta(weeks=1)
    return n


def done_in_last(done_dates, today, days=7):
    """Ticks in the `days` days before today (today not included: it isn't over)."""
    start = today - timedelta(days=days)
    return sum(start <= d < today for d in _dates(done_dates))


def steady_weeks(done_dates, today, per_week=None, weeks=4, since=None):
    """Were each of the last `weeks` whole weeks on target (per_week, or 6 of 7 days for a daily habit), all of
    them after `since` (the last time it grew)?"""
    need = per_week or 6
    ds = _dates(done_dates)
    if not ds:
        return False
    this_week = store.week_start_of(today)
    oldest = this_week - timedelta(weeks=weeks)
    if store.week_start_of(ds[0]) > oldest or (since and since > oldest):
        return False                                        # not that old yet, or grew too recently
    return all(_week_ticks(ds, this_week - timedelta(weeks=k)) >= need for k in range(1, weeks + 1))


def _d(iso):
    return date.fromisoformat(iso) if iso else None


def status(habit_id, today=None, done_dates=None, per_week=None, plan=None, goals_ended=None, spans=None):
    """What Venato makes of a habit today: {"reps", "comebacks", "done_today", "missed" (days, or weeks for a
    weekly habit), "per_week", "kind" (the one nudge that applies, or ""), and the flags behind it:
    "start", "restart", "second_miss", "small_week", "shrink", "grow", "goal_ended", "snoozed"}."""
    today = today or store.local_today()
    dates = done_dates if done_dates is not None else store.get_habit_dates(habit_id)
    if per_week is None:
        per_week = store.habit_targets().get(habit_id)
    plan = plan or get_plan(habit_id)
    ds = _dates(dates)
    done_today = today in ds
    spans = pauses() if spans is None else spans
    paused = paused_on(today, spans)
    # Paused days count as "fine" when looking for misses, never as reps.
    if spans and ds:
        filler = _paused_days(spans, ds[0], today - timedelta(days=1)) - set(ds)
        if per_week:
            filler = {w + timedelta(days=k) for w in {store.week_start_of(d) for d in filler} for k in range(per_week)}
        dates_for_misses = sorted(set(ds) | filler)
    else:
        dates_for_misses = ds
    created = _d(plan.get("created_on"))
    small_until, snooze_until, grown_on = (_d(plan.get(k)) for k in ("small_until", "snooze_until", "grown_on"))
    snoozed = bool(snooze_until and today < snooze_until)
    small_week = bool(small_until and today <= small_until)

    start = not ds and created is not None and (today - created).days >= 1
    stale_start = start and (today - created).days >= STALE_START_DAYS
    if per_week:
        missed = missed_weeks_in_a_row(dates_for_misses, per_week, today)
        restart = missed >= 2 and _week_ticks(ds, store.week_start_of(today)) == 0
        second = missed >= 1 and not restart and _week_ticks(ds, store.week_start_of(today)) < per_week
        shrink = missed >= 2
    else:
        missed = 0 if done_today else missed_in_a_row(dates_for_misses, today)
        restart = missed >= RESTART_AFTER
        second = 1 <= missed < RESTART_AFTER
        shrink = (bool(ds) and (today - ds[0]).days >= 7 and missed < RESTART_AFTER
                  and done_in_last(dates_for_misses, today) <= 4)
    shrink = shrink and not done_today and not small_week and not snoozed
    grow = (not shrink and not small_week and not snoozed and missed == 0
            and steady_weeks(dates, today, per_week, since=grown_on))
    goal_ended = bool(goals_ended)
    flags = {"start": start and not stale_start, "stale_start": stale_start, "restart": restart and not done_today, "second_miss": second and not done_today,
             "small_week": small_week and not done_today, "shrink": shrink, "grow": grow,
             "goal_ended": goal_ended}
    if paused:
        flags = {k: False for k in flags}
    kind = next((k for k in ORDER if flags[k]), "")
    return {"reps": len(ds), "comebacks": comebacks(dates, per_week), "done_today": done_today, "missed": missed,
            "per_week": per_week, "kind": kind, "snoozed": snoozed, "paused": paused, **flags}


ORDER = ("start", "stale_start", "restart", "second_miss", "small_week", "shrink", "grow", "goal_ended")


def _small(plan):
    tiny = _clean_name(plan.get("tiny", ""))
    return f"Small version: {tiny}." if tiny else "Any small part of it counts."


def nudge(name, plan, st, goals_ended=()):
    """One kind line for the habit's most important state, or "". Never guilt: no 'failed', 'broke', 'lost', no
    streak talk, never a count of missed days. The small version goes in its own sentence, so any wording reads right."""
    kind = st.get("kind") or next((k for k in ORDER if st.get(k)), "")
    small = _small(plan)
    what = _clean_name(name) or "this habit"
    if kind == "start":
        return f"Ready to try {what}? Start tiny. {small}"
    if kind == "stale_start":
        return f"Still want {what}? Keep it, change it or let it go. All three are fine."
    if kind == "restart":
        return f"Welcome back. It's been a while, and that's fine. Start fresh with the small version. {small}"
    if kind == "second_miss":
        if st.get("per_week"):
            return f"Last week was a light one. One small go this week counts. {small}"
        return f"Yesterday didn't happen, and that's fine. Fancy a small go today? {small}"
    if kind == "small_week":
        tiny = _clean_name(plan.get("tiny", ""))
        return (f"Small-version week: just {tiny[0].lower() + tiny[1:]} counts as done." if tiny
                else "Small-version week: any small part of it counts as done.")
    if kind == "shrink":
        return f"This one's been tricky lately. Want to do just the small version for a week? {small}"
    if kind == "grow":
        return "Four steady weeks. Ready for a slightly bigger step? Only if it still feels easy."
    if kind == "goal_ended":
        g = goals_ended[0] if goals_ended else {}
        got = f": {g['value']:g} of {g['target']:g}" if g.get("target") is not None and g.get("value") is not None else ""
        return f"'{g.get('title', 'Its goal')}' has ended{got}. Set the next one?"
    return ""


def goals_for(habit_id, day=None, open_goals=None):
    """The goals this habit's ticks count toward, with their long-term goal: [{"id", "title", "value", "target",
    "unit", "life_goal"}]."""
    out = []
    for g in (open_goals if open_goals is not None else store.goals_open(day)):
        if g.get("habit_id") == habit_id:
            lg = store.get_life_goal(g["life_goal_id"]) if g.get("life_goal_id") else None
            out.append({"id": g["id"], "title": g["title"], "value": g["value"], "target": g["target"],
                        "unit": g.get("unit"), "life_goal": lg["title"] if lg else None})
    return out


def goals_ended_for(habit_id, day, past_goals):
    """Goals this habit counted toward that ended in the last GOAL_ENDED_DAYS days (newest first)."""
    return [{"id": g["id"], "title": g["title"], "value": g.get("value"), "target": g.get("target")}
            for g in past_goals
            if g.get("habit_id") == habit_id and (day - _d(g["due"])).days <= GOAL_ENDED_DAYS]


def link_goal(goal_id, habit_id):
    """Make a goal count this habit's ticks (Venato's own link; Goals shows it too)."""
    store.update_goal(goal_id, habit_id=habit_id)


def overview(today=None, archived=False):
    """Every habit (archived ones only with archived=True) with its plan, sentences, status, nudge and goals,
    in name order. Reads the database a handful of times however many habits there are."""
    today = today or store.local_today()
    targets = store.habit_targets()
    with store.db() as conn:
        plans = _plan_rows(conn)
        ticks = {}
        for hid, d in conn.execute("SELECT habit_id, date FROM habit_log"):
            ticks.setdefault(hid, set()).add(d)
    spans = pauses()
    open_goals = store.goals_open(today)
    past = [g for g in store.goals_past(today) if g.get("habit_id") is not None]
    out = []
    for hid, name in store.get_habits():
        plan = _blank()
        if hid in plans:
            plan.update({k: (v or "") if k in FIELDS else v for k, v in plans[hid].items()})
        if bool(plan["archived"]) != archived:
            continue
        goals = goals_for(hid, today, open_goals)
        ended = [] if goals else goals_ended_for(hid, today, past)
        st = status(hid, today, ticks.get(hid, set()), targets.get(hid), plan, ended, spans)
        out.append({"id": hid, "name": name, "plan": plan, "cue": cue_line(name, plan), "who": who_line(plan),
                    "status": st, "nudge": nudge(name, plan, st, ended), "goals": goals, "goals_ended": ended,
                    "per_week": targets.get(hid)})
    return out


def tick(habit_id, day=None, done=True):
    with store.db() as conn:
        store.set_habit_done(conn, habit_id, (day or store.local_today()).isoformat(), done)


# --- Acting on a suggestion ---

def snooze(habit_id, today=None, days=SNOOZE_DAYS):
    """'Not now': no shrink or grow suggestion for this habit for `days` days. Returns what to tell the user."""
    _set_state(habit_id, snooze_until=((today or store.local_today()) + timedelta(days=days)).isoformat())
    return "Okay. I'll ask again in 2 weeks."


def start_small_week(habit_id, today=None):
    """For the next 7 days (today included), the small version counts as done and 'try smaller' is quiet."""
    _set_state(habit_id, small_until=((today or store.local_today()) + timedelta(days=6)).isoformat())


def grow_habit(habit_id, new_name, today=None):
    """The habit's next step: a new name (its ticks and goal links stay). Steady weeks count again from today."""
    store.rename_habit(habit_id, str(new_name or "").strip()[:60])
    _set_state(habit_id, grown_on=(today or store.local_today()).isoformat(), small_until=None)


def archive(habit_id, archived=True):
    """Hide a habit from Habit builder (undoable). It and its ticks stay on the Daily Log."""
    _set_state(habit_id, archived=1 if archived else 0)


# --- Weekly check ---

def set_check(habit_id, week_start, choice, today=None):
    """Record the weekly choice and act on it: shrink starts a small-version week, drop archives it here,
    keep and grow change nothing yet (grow needs the next step's name: grow_habit). Returns what happened."""
    if choice not in CHOICES:
        raise ValueError(f"Choose one of: {', '.join(CHOICES)}")
    with store.db() as conn:
        conn.execute("INSERT OR REPLACE INTO hb_check VALUES (?, ?, ?)", (habit_id, week_start.isoformat(), choice))
    if choice == "shrink":
        start_small_week(habit_id, today)
        tiny = _clean_name(get_plan(habit_id)["tiny"])
        return (f"For the next week, just {tiny[0].lower() + tiny[1:]}. That counts as done." if tiny
                else "For the next week, any small part of it counts as done.")
    if choice == "drop":
        archive(habit_id)
        return "Archived. It stays on your Daily Log, and you can bring it back from Archived habits."
    if choice == "grow":
        return "What's a slightly bigger version? Give it a new name below."
    return "Kept as it is."


def checks(week_start):
    with store.db() as conn:
        return dict(conn.execute("SELECT habit_id, choice FROM hb_check WHERE week_start = ?",
                                 (week_start.isoformat(),)).fetchall())


# --- Accountability partner (no server: codes) ---

CODE = re.compile(r"^HB1-(\d{8})-(\d{1,3})-(\d{1,3})$")


def week_summary(today=None):
    """Last whole week, over the habits that had started by its end (a first tick, or added here, on or before
    it): {"week_start", "done", "planned"} (planned: 7 a day, or each weekly target)."""
    today = today or store.local_today()
    w = store.week_start_of(today) - timedelta(weeks=1)
    end = w + timedelta(days=6)
    targets = store.habit_targets()
    done = planned = 0
    if all(paused_on(w + timedelta(days=k), pauses()) for k in range(7)):
        return {"week_start": w, "done": 0, "planned": 0, "paused": True}
    for r in overview(today):
        ds = _dates(store.get_habit_dates(r["id"]))
        if not ds or ds[0] > end:
            continue                                              # not started by then
        done += min(_week_ticks(ds, w), targets.get(r["id"], 7))
        planned += targets.get(r["id"], 7)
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

NEEDS_SHOWN = 1                  # one habit line at most next to deadlines: a nudge, not a pile of alarms
NEEDS_KINDS = ("start", "restart", "second_miss", "goal_ended")     # what's worth a line on Home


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


def needs_items(rows):
    """Home's Needs-you lines: up to NEEDS_SHOWN habits, then one 'and N more' line so none is hidden."""
    want = [r for r in rows if r["status"]["kind"] in NEEDS_KINDS]
    out = []
    for r in want[:NEEDS_SHOWN]:
        tiny = _clean_name(r["plan"]["tiny"])
        kind = r["status"]["kind"]
        text = {"start": f"{r['name']}: ready to try it? Start tiny.",
                "restart": f"{r['name']}: welcome back. Start fresh today.",
                "second_miss": f"{r['name']}: fancy a small go today?",
                "goal_ended": f"{r['name']}: its goal has ended. Set the next one?"}[kind]
        if tiny and kind != "goal_ended":
            text += f" Small version: {tiny}."
        out.append({"text": text, "page": "Habit builder"})
    if len(want) > NEEDS_SHOWN:
        more = len(want) - NEEDS_SHOWN
        out.append({"text": f"And {more} more habit{'s' if more != 1 else ''} on Habit builder", "page": "Habit builder"})
    return out


def reminders_on():
    return store.load_settings().get(SETTING, True) is not False


def set_reminders(on):
    store.save_settings(**{SETTING: bool(on)})


def _needs():
    return needs_items(overview()) if reminders_on() else []


def _context():
    rows = overview()
    if not rows:
        return "Habit builder: no habits yet."
    parts = []
    for r in rows:
        s = r["status"]
        bits = [f"{s['reps']} reps", "done today" if s["done_today"] else "not yet today"]
        if s["kind"]:
            bits.append(s["kind"].replace("_", " "))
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
          "in a row. After a long break, welcome them back with a fresh start, never a catch-up. Talk about reps and "
          "comebacks, not broken streaks. Never shame, never pile on: at most one habit suggestion per reply. If the "
          "user feels overwhelmed, suggest pausing or dropping a habit, not adding one. No medical advice.")


BLOCK = Block("hbuild", "Habit builder", ":material/self_improvement:",
              "Turn a goal into small daily habits: a cue, a two-minute version, and help when one slips.",
              group="Plan", page=_page, schema=SCHEMA, migrate=_migrate, order=56, prompt=PROMPT, context=_context,
              needs=_needs, review=_review,
              widgets=[Widget("hbuild", "Habit builder", _home, "wide", ("small", "wide", "large"), status=_status,
                              colour="#15803D")])
