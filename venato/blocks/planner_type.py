"""
Planner type: a 2-minute quiz on how you plan, and what Venato suggests because of it.

Twelve statements, each answered 1 (not me) to 5 (very me), score four scales from 0 to 100:
  plan    how far ahead you plan
  follow  how much of a plan you say you carry out
  pace    sprints (high) or steady blocks (low)
  people  working with others (high) or alone (low)
Plan and follow give one of four types; pace and people add tips. It's a guide written for Venato,
not a validated psychometric test, and the page says so.

What makes it Venato's: the reality check. The quiz asks how much of a plan you follow; the timetable knows.
`reality()` puts the two side by side (confirmed days' % of Plan followed, and the done / not-done marks).

Teams without a server: each member's result is a short share code ("VT1-D-80-35-70-60") that teammates
paste into their own copy; the team view shows everyone's type and the team's mix.
"""

import json
import re
import uuid
from datetime import timedelta

from venato import store
from venato.blocks import Block, Widget

SCALES = ("plan", "follow", "pace", "people")
SCALE_NAMES = {"plan": "Planning ahead", "follow": "Follow-through", "pace": "Sprints over steady blocks",
               "people": "Working with others"}

# (statement, scale, reversed). Reversed items score 6 - answer. Each scale has three, at least one reversed,
# so someone who agrees with everything lands near the middle rather than at the top.
QUESTIONS = [
    ("I know what I'm doing tomorrow before I go to bed.", "plan", False),
    ("I like to have my whole week mapped out.", "plan", False),
    ("I decide what to do when the moment comes.", "plan", True),
    ("When I plan something, it usually happens.", "follow", False),
    ("I finish what I start, even when it gets boring.", "follow", False),
    ("By midweek my plan has usually fallen apart.", "follow", True),
    ("I work best in short, intense bursts.", "pace", False),
    ("I leave things until a deadline is close, then go hard.", "pace", False),
    ("I prefer the same steady hours every day.", "pace", True),
    ("I get more done when someone else is working with me.", "people", False),
    ("Telling a friend my goal makes me more likely to do it.", "people", False),
    ("I'd rather nobody saw my plans.", "people", True),
]

HIGH = 50          # a scale at or above this counts as high

TYPES = {
    "A": {"name": "Architect", "line": "You plan ahead and carry it out.",
          "tip": "Protect what works: lock the plan each morning and confirm the day each evening, so a slip shows early.",
          "blocks": ["timetable", "goals", "stats"]},
    "D": {"name": "Dreamer", "line": "You plan a lot; less of it happens than you'd like.",
          "tip": "Plan less, finish more: put only three blocks a day in the Plan for a week and watch your % in Review.",
          "blocks": ["timetable", "stats", "focus"]},
    "I": {"name": "Improviser", "line": "You get things done without much of a plan.",
          "tip": "Plan just the top three things each week as goals, and let the rest stay loose.",
          "blocks": ["goals", "focus"]},
    "E": {"name": "Explorer", "line": "You go with the flow, and plans rarely stick yet.",
          "tip": "Start with one block a day you'd be proud to finish, and confirm it that evening. Build from there.",
          "blocks": ["timetable", "focus"]},
}

# The animal each type suggests for Sky Island (a suggestion only: the user picks whoever feels like them).
TYPE_ANIMAL = {"A": "bear", "D": "owl", "I": "fox", "E": "sloth"}

PACE_TIPS = {True: "You work in sprints: try 50-minute Focus sessions with long breaks, and plan sprints before deadlines.",
             False: "You like steady blocks: keep the same study hours each day, and let Focus fill a daily aim."}
PEOPLE_TIPS = {True: "Others keep you going: share your type with your team, and book work sessions with people in the Network.",
               False: "You work best alone: keep goals private, and use Review as your own weekly check-in."}

SCHEMA = """
CREATE TABLE IF NOT EXISTS ptype_results (
    id        TEXT PRIMARY KEY,
    taken_at  TEXT NOT NULL,              -- local timestamp
    answers   TEXT NOT NULL,              -- JSON list of 12 answers, 1..5
    scores    TEXT NOT NULL,              -- JSON {scale: 0..100}
    type      TEXT NOT NULL               -- A / D / I / E
);
CREATE TABLE IF NOT EXISTS ptype_team (
    id        TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    code      TEXT NOT NULL,
    added_at  TEXT NOT NULL
);
"""


# --- Scoring (pure) ---

def score(answers):
    """{scale: 0..100} from 12 answers of 1..5. Each scale's three items (reversed where marked) are
    averaged and put on 0..100 (all 1s = 0, all 5s = 100)."""
    answers = list(answers)
    if len(answers) != len(QUESTIONS):
        raise ValueError(f"Expected {len(QUESTIONS)} answers, got {len(answers)}.")
    if any(not isinstance(a, int) or not 1 <= a <= 5 for a in answers):
        raise ValueError("Each answer must be a whole number from 1 to 5.")
    sums = {s: [] for s in SCALES}
    for a, (_, scale, rev) in zip(answers, QUESTIONS):
        sums[scale].append(6 - a if rev else a)
    return {s: round((sum(v) / len(v) - 1) * 25) for s, v in sums.items()}


def type_of(scores):
    """The type key from plan and follow: A (both high), D (plan high), I (follow high), E (neither)."""
    plan, follow = scores["plan"] >= HIGH, scores["follow"] >= HIGH
    return "A" if plan and follow else "D" if plan else "I" if follow else "E"


def tips(scores):
    """The type's tip, then the pace and people tips."""
    t = TYPES[type_of(scores)]
    return [t["tip"], PACE_TIPS[scores["pace"] >= HIGH], PEOPLE_TIPS[scores["people"] >= HIGH]]


def suggested_blocks(scores):
    """Blocks that suit this result: the type's, plus Focus for sprinters and Network for people who
    work with others. Only keys that exist."""
    from venato import blocks
    keys = list(TYPES[type_of(scores)]["blocks"])
    if scores["pace"] >= HIGH:
        keys.append("focus")
    if scores["people"] >= HIGH:
        keys.append("network")
    return [k for k in dict.fromkeys(keys) if blocks.get(k)]


# --- Share codes (pure) ---

_CODE = re.compile(r"^VT1-([ADIE])-(\d{1,3})-(\d{1,3})-(\d{1,3})-(\d{1,3})$")


def share_code(scores):
    """'VT1-D-80-35-70-60': version, type, then plan, follow, pace, people."""
    return "VT1-" + type_of(scores) + "".join(f"-{scores[s]}" for s in SCALES)


def parse_code(code):
    """{"type", "scores"} from a share code, or ValueError. The type is worked out again from the scores,
    so an edited letter can't disagree with them."""
    m = _CODE.match((code or "").strip().upper())
    if not m:
        raise ValueError("That isn't a planner-type code. They look like VT1-D-80-35-70-60.")
    scores = dict(zip(SCALES, (int(x) for x in m.groups()[1:])))
    if any(v > 100 for v in scores.values()):
        raise ValueError("Each number in a code is 0 to 100.")
    return {"type": type_of(scores), "scores": scores}


def team_mix(members):
    """The team's mix from [{"name", "type", "scores"}]: {"count": {type: n}, "avg": {scale: 0..100},
    "notes": [str]} — what the team as a whole has too much or too little of."""
    count = {k: 0 for k in TYPES}
    for m in members:
        count[m["type"]] += 1
    avg = ({s: round(sum(m["scores"][s] for m in members) / len(members)) for s in SCALES}
           if members else {s: None for s in SCALES})
    notes = []
    if members:
        if avg["follow"] < HIGH:
            notes.append("Follow-through is the team's weak spot: agree weekly hours and compare committed vs done each Sunday.")
        if avg["plan"] < HIGH:
            notes.append("Few planners: one person should own the weekly plan.")
        if count["A"] == 0 and len(members) > 1:
            notes.append("No Architect: pair the Dreamers with whoever finishes things.")
        if avg["people"] >= HIGH:
            notes.append("The team likes working together: book shared work sessions, not just calls.")
    return {"count": count, "avg": avg, "notes": notes}


# --- Storage ---

def save_result(answers):
    """Score and save one go at the quiz; returns the result."""
    scores = score(answers)
    t = type_of(scores)
    rid = uuid.uuid4().hex
    with store.db() as conn:
        conn.execute("INSERT INTO ptype_results (id, taken_at, answers, scores, type) VALUES (?, ?, ?, ?, ?)",
                     (rid, store.stamp(), json.dumps(list(answers)), json.dumps(scores), t))
    return {"id": rid, "scores": scores, "type": t}


def results():
    """Every go at the quiz, newest first: [{id, taken_at, answers, scores, type}]."""
    with store.db() as conn:
        rows = conn.execute("SELECT id, taken_at, answers, scores, type FROM ptype_results "
                            "ORDER BY taken_at DESC, rowid DESC").fetchall()
    return [{"id": r[0], "taken_at": r[1], "answers": json.loads(r[2]), "scores": json.loads(r[3]), "type": r[4]}
            for r in rows]


def latest():
    r = results()
    return r[0] if r else None


def add_member(name, code):
    """Add a teammate from their share code (ValueError if the name is empty or the code is wrong)."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the teammate a name.")
    parsed = parse_code(code)
    with store.db() as conn:
        conn.execute("INSERT INTO ptype_team (id, name, code, added_at) VALUES (?, ?, ?, ?)",
                     (uuid.uuid4().hex, name[:60], share_code(parsed["scores"]), store.stamp()))
    return {"name": name[:60], **parsed}


def remove_member(member_id):
    with store.db() as conn:
        conn.execute("DELETE FROM ptype_team WHERE id = ?", (member_id,))


def team():
    """Teammates added from codes, oldest first: [{id, name, code, type, scores}]."""
    with store.db() as conn:
        rows = conn.execute("SELECT id, name, code FROM ptype_team ORDER BY added_at, rowid").fetchall()
    return [{"id": i, "name": n, "code": c, **parse_code(c)} for i, n, c in rows]


# --- The reality check ---

def reality(today=None, weeks=4):
    """What the timetable says about follow-through, to set against the quiz's: {"followed_pct" (the
    average % of Plan followed over the last `weeks` weeks with confirmed days, or None), "weeks" (how many
    had any), "marks" (done / not-done marks in the same span), "done_pct" (share marked done, or None)}."""
    from venato import pace, review
    today = today or store.local_today()
    first = pace.week_days(today)[0]
    pcts = [w["followed_pct"] for w in review.trend(first, weeks) if w["followed_pct"] is not None]
    start = first - timedelta(weeks=weeks - 1)
    marks = store.status_log(start, today)
    done = sum(1 for m in marks if m["status"] == "done")
    return {"followed_pct": round(sum(pcts) / len(pcts)) if pcts else None, "weeks": len(pcts),
            "marks": len(marks), "done_pct": round(100 * done / len(marks)) if marks else None}


def reality_line(scores, real):
    """One sentence comparing what you said with what the timetable shows, or "" with no data yet."""
    actual = real["followed_pct"] if real["followed_pct"] is not None else real["done_pct"]
    if actual is None:
        return ""
    said = scores["follow"]
    what = (f"you followed {actual}% of your plan over {real['weeks']} week{'s' if real['weeks'] != 1 else ''}"
            if real["followed_pct"] is not None else f"you marked {actual}% of {real['marks']} blocks done")
    gap = actual - said
    if abs(gap) < 15:
        return f"You rated your follow-through {said}/100, and {what}: about what you thought."
    if gap < 0:
        return f"You rated your follow-through {said}/100, but {what}. Plan a little less and see if the % climbs."
    return f"You rated your follow-through {said}/100, yet {what}: you do more than you give yourself credit for."


# --- Hooks into the app ---

def _page():
    from venato.ui import planner_type as ui
    ui.render_page()


def _home():
    from venato.ui import planner_type as ui
    ui.render_home()


def _status():
    r = latest()
    return f"Follow-through {r['scores']['follow']}" if r else "Take the quiz"


def _needs():
    return [] if latest() else [{"text": "Take the 2-minute planner quiz to see what kind of planner you are",
                                 "page": "Planner type"}]


def _context():
    r = latest()
    if not r:
        return "Planner type: quiz not taken."
    s = r["scores"]
    return (f"Planner type: {TYPES[r['type']]['name']} (plan {s['plan']}, follow-through {s['follow']}, "
            f"sprints {s['pace']}, with others {s['people']}, out of 100). Fit plans to it.")


PROMPT = ("Planner type: the user may have taken a 12-question quiz giving a type (Architect, Dreamer, Improviser, "
          "Explorer) and four 0-100 scores. When planning for them, fit the plan to it: Dreamers get fewer, smaller "
          "blocks; sprinters get longer focus sessions; people who like working with others get shared sessions. "
          "It's a guide, not a diagnosis: never label the user by it unless they bring it up.")


BLOCK = Block("ptype", "Planner type", ":material/psychology:",
              "A 2-minute quiz on how you plan, tips that fit, and a team view from share codes.",
              group="Plan", page=_page, schema=SCHEMA, order=55, prompt=PROMPT, context=_context, needs=_needs,
              widgets=[Widget("ptype", "Planner type", _home, "small", ("small", "wide"), status=_status,
                              colour="#B45309")])
