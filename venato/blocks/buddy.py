"""
Buddy: a kind check-in friend (your Sky Island animal, if you have one) for busy days and busy brains.

What it does
  - "How's today?" check-ins (great, okay, tired, bad day at work, overwhelmed, anxious, lonely), answered
    straight away by a reply built here from the user's own week. Works offline; Claude is optional, for
    "talk it through", and gets the same voice through PROMPT.
  - Light reminders (at most what the user picked, never in quiet hours, never about what they missed).
  - A nudge towards real people: a friend to catch up with.

How it talks is the user's choice: a tone (gentle, cheerleader, soft "awww", calm and brief) and what helps
them (ADHD: one tiny step, no guilt; autism: literal and predictable, no emoji; anxiety: name it, then
ground; busy: two lines at most).

Lines it never crosses, on purpose:
  - Never guilt: no "you missed", "failed", "should", "lazy", "streak lost". Checked by a test.
  - Not a therapist and not a partner: warm like a close friend, and it points to people as well as to itself.
  - Anything that sounds like a crisis gets UK help numbers first, before any other reply (also in the chat).
"""

import json
import random
import re
from datetime import datetime, timedelta

from venato import store
from venato.blocks import Block, Widget
from venato.tools.common import Result

TONES = {
    "gentle": "Gentle and kind",
    "cheer": "Cheerleader",
    "soft": "Soft (\"awww\")",
    "calm": "Calm and brief",
}
NEEDS = {
    "adhd": "ADHD: one tiny step at a time, no guilt",
    "autism": "Autism: say it plainly and the same way each time, no emoji",
    "anxiety": "Anxiety: reassure first, then something grounding",
    "busy": "Busy life: keep it to two lines",
}
NUDGES = {"off": "No reminders", "light": "One a day at most", "normal": "Up to three a day"}
FEELINGS = {
    "great": "Great", "okay": "Okay", "tired": "Tired", "work": "Bad day at work",
    "overwhelmed": "Overwhelmed", "anxious": "Anxious", "lonely": "Lonely",
}
LOW = {"tired", "work", "overwhelmed", "anxious", "lonely"}

DEFAULT_PREFS = {"tone": "gentle", "needs": [], "nudges": "light", "quiet_from": "22:00", "quiet_to": "08:00",
                 "friends": []}

SCHEMA = """
CREATE TABLE IF NOT EXISTS buddy_prefs (
    one     INTEGER PRIMARY KEY CHECK (one = 1),
    prefs   TEXT NOT NULL                       -- JSON: tone, needs, nudges, quiet_from/to, friends
);
CREATE TABLE IF NOT EXISTS buddy_checkins (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,                      -- local time, ISO
    feeling    TEXT NOT NULL,
    note    TEXT NOT NULL DEFAULT '',
    crisis  INTEGER NOT NULL DEFAULT 0          -- help numbers were shown
);
"""

# --- Safety: words that mean "show help now". Deliberately broad; a false alarm costs one kind message. ---

CRISIS_WORDS = [
    r"kill (my ?self|me)", r"suicid", r"end (it all|my life|things)", r"don'?t want to (be here|live|wake up)",
    r"self[- ]?harm", r"hurt(ing)? my ?self", r"cut(ting)? my ?self", r"no (point|reason) (in )?(living|being alive)",
    r"better off (dead|without me)", r"want to die", r"take my (own )?life", r"overdose",
]
CRISIS_TEXT = (
    "I'm really glad you told me. I'm an app, so I can't keep you safe, but people can, right now:\n"
    "- Samaritans: call 116 123 (free, any time)\n"
    "- Shout: text SHOUT to 85258\n"
    "- NHS 111, and choose the mental health option\n"
    "- If you might act on it or you're in danger: 999, or go to A&E\n"
    "If you can, tell someone near you too. I'm still here when you want to talk."
)


def is_crisis(text):
    t = (text or "").lower()
    return any(re.search(p, t) for p in CRISIS_WORDS)


# --- Words it never uses (tests check every line below against these) ---

NEVER = ["you missed", "failed", "failure", "should have", "you should", "lazy", "streak lost", "broke your streak",
         "disappointed", "behind again", "no excuses"]


# --- What it says. {name} = the animal's name; {step} etc. filled from the user's own week. ---

OPEN = {
    "gentle": {
        "great": "That's lovely to hear.", "okay": "Okay is allowed. Thanks for checking in.",
        "tired": "Tired is real. Let's go easy.", "work": "Ugh, sorry work was rough today.",
        "overwhelmed": "That sounds like a lot at once.", "anxious": "That's an uncomfortable feeling. You're not alone with it.",
        "lonely": "I'm glad you said so. Lonely days are hard.",
    },
    "cheer": {
        "great": "Yes! Love this for you!", "okay": "Okay still counts. You showed up!",
        "tired": "You kept going while tired. That's strength.", "work": "Rough day, but you got through it. That counts.",
        "overwhelmed": "Big pile, but you only need the next small bit.", "anxious": "You noticed it and named it. That's a real skill.",
        "lonely": "Thanks for telling me. You matter here.",
    },
    "soft": {
        "great": "Awww, yay! {name} is doing a happy wiggle.", "okay": "Awww, thanks for checking in. {name} is right here.",
        "tired": "Awww, sleepy one. {name} brought you a blanket.", "work": "Awww, no. Come here. {name} is giving you a little hug.",
        "overwhelmed": "Awww, that's a lot. {name} is holding your hand for this bit.",
        "anxious": "Awww. Breathe with {name} for a second.", "lonely": "Awww. {name} is sitting right next to you.",
    },
    "calm": {
        "great": "Good day. Noted.", "okay": "Okay day. Noted.", "tired": "Tired. Noted.", "work": "Hard day at work. Noted.",
        "overwhelmed": "Too much at once. Noted.", "anxious": "Anxious. Noted.", "lonely": "Lonely. Noted.",
    },
}
# Plain versions for "autism" (literal, no metaphors or emoji; the same shape every time).
PLAIN_OPEN = {
    "great": "You said today is great. Good.", "okay": "You said today is okay. Thank you for checking in.",
    "tired": "You said you are tired.", "work": "You said work was bad today. I am sorry.",
    "overwhelmed": "You said there is too much to do.", "anxious": "You said you feel anxious.",
    "lonely": "You said you feel lonely.",
}

STEP = {
    "great": "Want to keep it? Confirm today on the timetable, it takes ten seconds.",
    "okay": "{next_bit}",
    "tired": "One small thing only: water, or ten minutes lying down. The rest can wait.",
    "work": "Leave work at work for a bit. Something you enjoy for 20 minutes, then decide on the evening.",
    "overwhelmed": "Pick just one thing, the smallest one. {smallest}",
    "anxious": "Try this: name 5 things you can see, then breathe out slowly, longer than in.",
    "lonely": "{friend}",
}
WIN = "And look: {win}."


def _facts(today=None, now=None):
    """Personal bits for the reply: the animal's name, the next plan block, a small win, a friend, the smallest to-do."""
    now = now or store.local_now()
    today = today or now.date()
    name, species = "your buddy", "cat"
    try:
        from venato.blocks import island
        a = island._row()["animal"]
        name, species = (a["name"] or f"your {a['species']}"), a["species"]
    except Exception:
        pass
    iso = today.isoformat()
    later = [b for b in store.blocks_between(iso, iso, "plan") if b["start"] >= now.strftime("%H:%M")]
    week_first = (today - timedelta(days=today.weekday())).isoformat()
    with store.db() as conn:
        ticks = conn.execute("SELECT COUNT(*) FROM habit_log WHERE date BETWEEN ? AND ?", (week_first, iso)).fetchone()[0]
        todo = conn.execute("SELECT title FROM todos WHERE done = 0 ORDER BY LENGTH(title) LIMIT 1").fetchone()
    confirmed = len(store.confirmed_days(week_first, iso))
    wins = ([f"{ticks} habit tick{'s' if ticks != 1 else ''} this week"] if ticks else []) + \
           ([f"{confirmed} day{'s' if confirmed != 1 else ''} confirmed this week"] if confirmed else [])
    friends = prefs()["friends"]
    return {
        "name": name, "species": species,
        "next_bit": (f"Next up: {later[0]['label']} at {later[0]['start']}. Just that one." if later
                     else "Nothing else is planned today. Rest counts."),
        "smallest": (f"Maybe: {todo[0]}." if todo else "Or just tidy one small corner."),
        "win": " and ".join(wins),
        "friend": (f"Maybe send {random.choice(friends)} a quick message? Even just \"thinking of you\"." if friends
                   else "Is there one person you could message? Even just \"hey, how are you?\""),
    }


def reply(feeling, note="", p=None, facts=None):
    """The buddy's answer to a check-in, in the user's tone and shaped by what helps them. Crisis words come first."""
    p = p or prefs()
    if is_crisis(note):
        return CRISIS_TEXT
    f = facts or _facts()
    needs = set(p["needs"])
    opening = PLAIN_OPEN[feeling] if "autism" in needs else OPEN[p["tone"]][feeling]
    step = STEP[feeling]
    if feeling == "okay" and "adhd" not in needs and "busy" in needs:
        step = ""
    lines = [opening, step]
    if f.get("win") and feeling in LOW and "busy" not in needs:
        lines.append(WIN)
    if feeling in LOW and "busy" not in needs:
        lines.append("Want to talk it through? I'm listening, no fixing unless you ask."
                     if "autism" not in needs else "If you want to talk about it, press \"Talk it through\".")
    if "adhd" in needs and feeling in {"work", "overwhelmed", "tired"} and "busy" not in needs:
        lines.insert(2, "If starting is the hard bit: a 10-minute timer, nothing more. Stopping after is fine.")
    if "anxiety" in needs and feeling == "anxious":
        lines.insert(1, "This feeling will pass. It always has before.")
    if "busy" in needs:
        lines = lines[:2]
    text = "\n".join(l for l in lines if l).format(**f)
    return text


# --- Light reminders (notify.py calls nudges) ---

EVENING = {
    "gentle": "{name}: how did today go? Confirming it takes ten seconds, whenever you're ready.",
    "cheer": "{name}: you did stuff today! Confirm it and watch your island grow.",
    "soft": "Awww, {name} saved you a seat. Come tell it about today?",
    "calm": "Today isn't confirmed yet. Ten seconds, when you like.",
}
MORNING = {
    "gentle": "Morning. First thing today: {first}. One thing at a time.",
    "cheer": "Morning! First up: {first}. Let's go!",
    "soft": "Good morning! {name} is stretching. First thing today: {first}.",
    "calm": "First today: {first}.",
}
FOLLOW_UP = {
    "gentle": "{name}: yesterday was hard. How's today feeling?",
    "cheer": "{name}: new day! How's it going so far?",
    "soft": "Awww, {name} was thinking about you. How's today?",
    "calm": "Yesterday was hard. How is today?",
}
CATCH_UP = {
    "gentle": "Who would be nice to catch up with this week? Maybe {friend}?",
    "cheer": "Friend time! How about a catch-up with {friend} this week?",
    "soft": "Awww, {name} thinks {friend} would love to hear from you.",
    "calm": "A catch-up this week? {friend}, maybe.",
}
PLAIN = {"evening": "Today is not confirmed yet. It takes ten seconds.", "morning": "Your first plan today: {first}.",
         "follow": "Yesterday you said it was hard. How is today?", "catch": "This week you could message {friend}."}


def _quiet(now, p):
    t = now.strftime("%H:%M")
    a, b = p["quiet_from"], p["quiet_to"]
    return (a <= t or t < b) if a > b else (a <= t < b)


def nudges(now, sent):
    """[(key, title, body)] reminders due now: at most the user's daily limit, none in quiet hours, none about misses."""
    p = prefs()
    if p["nudges"] == "off" or _quiet(now, p):
        return []
    limit = 1 if p["nudges"] == "light" else 3
    day = now.date().isoformat()
    if sum(1 for k in sent if k.startswith(f"{day}|buddy")) >= limit:
        return []
    f = _facts(now.date(), now)
    plain = "autism" in p["needs"]
    tone = p["tone"]
    t = now.strftime("%H:%M")
    out = []

    def add(kind, text, **extra):
        key = f"{day}|buddy|{kind}"
        if key not in sent:
            out.append((key, f"Venato · {f['name'].removeprefix('your ').capitalize()}", text.format(**f, **extra)))

    last = latest()
    yesterday = (now.date() - timedelta(days=1)).isoformat()
    if last and last["at"][:10] == yesterday and last["feeling"] in LOW and t >= "10:00":
        add("follow", PLAIN["follow"] if plain else FOLLOW_UP[tone])
    if p["nudges"] == "normal" and "08:00" <= t < "10:00":
        plan = store.blocks_between(day, day, "plan")
        if plan:
            first = f"{plan[0]['label']} at {plan[0]['start']}"
            add("morning", PLAIN["morning"] if plain else MORNING[tone], first=first)
    if "19:30" <= t < "21:30" and day not in store.confirmed_days(day, day):
        add("evening", PLAIN["evening"] if plain else EVENING[tone])
    if p["friends"] and now.weekday() == 6 and "11:00" <= t < "13:00":
        add("catch", PLAIN["catch"] if plain else CATCH_UP[tone], friend=p["friends"][now.isocalendar()[1] % len(p["friends"])])
    left = limit - sum(1 for k in sent if k.startswith(f"{day}|buddy"))
    return out[:max(left, 0)]


# --- Stored choices and check-ins ---

def prefs():
    with store.db() as conn:
        r = conn.execute("SELECT prefs FROM buddy_prefs WHERE one = 1").fetchone()
    return {**DEFAULT_PREFS, **(json.loads(r[0]) if r else {})}


def save_prefs(**changes):
    p = prefs()
    if changes.get("tone") is not None and changes["tone"] not in TONES:
        raise ValueError(f"Unknown tone: {changes['tone']}")
    if changes.get("nudges") is not None and changes["nudges"] not in NUDGES:
        raise ValueError(f"Unknown reminder setting: {changes['nudges']}")
    if "needs" in changes:
        changes["needs"] = [n for n in changes["needs"] if n in NEEDS]
    if "friends" in changes:
        changes["friends"] = [str(f).strip()[:40] for f in changes["friends"] if str(f).strip()][:12]
    p.update({k: v for k, v in changes.items() if k in DEFAULT_PREFS and v is not None})
    with store.db() as conn:
        conn.execute("INSERT INTO buddy_prefs (one, prefs) VALUES (1, ?) ON CONFLICT(one) DO UPDATE SET prefs = excluded.prefs",
                     (json.dumps(p),))
    return p


def check_in(feeling, note=""):
    """Save a check-in and return the buddy's reply."""
    if feeling not in FEELINGS:
        raise ValueError(f"Unknown feeling: {feeling}")
    crisis = is_crisis(note)
    with store.db() as conn:
        conn.execute("INSERT INTO buddy_checkins (at, feeling, note, crisis) VALUES (?, ?, ?, ?)",
                     (store.local_now().isoformat(timespec="minutes"), feeling, (note or "").strip()[:1000], int(crisis)))
    return reply(feeling, note)


def recent(n=7):
    with store.db() as conn:
        rows = conn.execute("SELECT at, feeling, note, crisis FROM buddy_checkins ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return [{"at": a, "feeling": m, "note": t, "crisis": bool(c)} for a, m, t, c in rows]


def latest():
    r = recent(1)
    return r[0] if r else None


# --- For the assistant (Claude): the same voice, and two tools ---

PROMPT = """
- Buddy (check-ins and how to talk when the user shares feelings). The [Now] section says the user's chosen tone and
  what helps them. When they share how they feel ("bad day at work", "I'm overwhelmed", "can't focus"):
  - Be a kind close friend in their tone: listen first, reflect what you heard in a sentence, then ask if they want
    ideas before giving any. At most ONE small next step, under five minutes. A few short sentences, no lists.
  - Never guilt: no "you missed", "should", "failed", "lazy", streak talk. Bad days are weather, not damage.
  - ADHD: one tiny step, make starting easy (offer start_focus for 10 minutes). Autism: literal, no idioms or
    emoji, say exactly what you'll do. Anxiety: reassure, then something grounding. Busy: two lines.
  - You're not a therapist or a partner, and don't pretend to be human. Gently bring real people in when it fits
    (a friend from their list, someone to message). Don't diagnose.
  - If anything sounds like risk of harm (suicide, self-harm, being unsafe): first give UK help: Samaritans
    116 123, text SHOUT to 85258, NHS 111 (mental health option), 999 if in danger. Then stay kind and present.
  - log_checkin saves how they're feeling (feeling + their words) when they tell you; recent_checkins reads the last few.
"""


def tool_log_checkin(feeling, note=""):
    if feeling not in FEELINGS:
        return Result(f"Feeling must be one of: {', '.join(FEELINGS)}.")
    check_in(feeling, note)
    return Result(f"Saved a check-in: {FEELINGS[feeling]}.", changed=True)


def tool_recent_checkins():
    rows = recent(7)
    return Result("\n".join(f"{r['at']}: {FEELINGS.get(r['feeling'], r['feeling'])}" + (f" ({r['note']})" if r["note"] else "")
                            for r in rows) or "No check-ins yet.")


TOOLS = [
    ("log_checkin", "Save how the user is feeling today (feeling: " + ", ".join(FEELINGS) + "; note: their words).",
     {"type": "object", "properties": {"feeling": {"type": "string", "enum": list(FEELINGS)}, "note": {"type": "string"}},
      "required": ["feeling"]}, tool_log_checkin),
    ("recent_checkins", "The user's last 7 check-ins (feeling and note).",
     {"type": "object", "properties": {}, "required": []}, tool_recent_checkins),
]


def _context():
    p = prefs()
    last = latest()
    needs = ", ".join(NEEDS[n].split(":")[0] for n in p["needs"]) or "none said"
    text = f"Buddy tone: {TONES[p['tone']]}. What helps them: {needs}."
    if p["friends"]:
        text += f" Friends they'd like to keep up with: {', '.join(p['friends'])}."
    if last:
        text += f" Last check-in {last['at']}: {FEELINGS.get(last['feeling'], last['feeling'])}."
    return text


def _page():
    from venato.ui import buddy as ui
    ui.render_page()


def _home():
    from venato.ui import buddy as ui
    ui.render_home()


def _status():
    last = latest()
    return "How's today?" if not last or last["at"][:10] != store.local_today().isoformat() else FEELINGS.get(last["feeling"], "")


BLOCK = Block("buddy", "Buddy", ":material/favorite:",
              "A kind check-in friend: how's today, gentle reminders in your tone, and someone to talk it through with.",
              group="People & life", page=_page, schema=SCHEMA, order=57, prompt=PROMPT, context=_context, tools=TOOLS,
              widgets=[Widget("buddy", "Buddy", _home, "small", ("small", "wide"), status=_status, colour="#E58FA6")])
