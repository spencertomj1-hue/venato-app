"""
Desktop reminders: a notification a few minutes before each block in the Plan
(and each visible Outlook event) starts. The same background thread also makes
the daily automatic backup (setup_checks.auto_backup_if_due).

A background thread, started once per app process from app.py, checks every 30
seconds. Settings (settings.json): "reminders" (on/off, default on) and
"reminder_minutes" (how long before, default 5). Each block is announced once.
"""

import logging
import os
import threading
import time
from datetime import datetime, timedelta

from venato import regional, store, system

log = logging.getLogger(__name__)

CHECK_EVERY = 30          # seconds
DEFAULT_MINUTES = 5


def settings():
    s = store.load_settings()
    return bool(s.get("reminders", True)), int(s.get("reminder_minutes", DEFAULT_MINUTES))


def starts_at(day, hhmm):
    """When a block on a timetable day really starts (times before the day's start are after midnight)."""
    t = datetime.combine(store._as_date(day), datetime.strptime(hhmm, "%H:%M").time())
    return t + timedelta(days=1) if t.hour * 60 + t.minute < store.FIRST_MIN else t


def upcoming(now):
    """[(starts, block)] around now: a started day's Actual (its Plan as locked, with the user's changes),
    else the Plan blocks and timed Outlook events."""
    items = []
    for day in ((now.date() - timedelta(days=1)).isoformat(), now.date().isoformat()):   # after midnight: yesterday's day
        if store.day_started(day, now):
            store.lock_day(day, now=now)
            items += [(starts_at(b["date"], b["start"]), b) for b in store.blocks_between(day, day, "actual")]
            continue
        items += [(starts_at(b["date"], b["start"]), b) for b in store.blocks_between(day, day, "plan")]
        items += [(starts_at(e["date"], e["start"]), {"date": e["date"], "start": e["start"], "end": e["end"],
                                                      "label": e["title"], "details": e.get("location")})
                  for e in store.outlook_between(day, day) if not e["all_day"] and e["start"]]
    return sorted(items, key=lambda x: x[0])


def due(now, minutes, sent):
    """[(key, title, body)] to announce now: blocks starting within `minutes`, not yet announced."""
    out = []
    for starts, b in upcoming(now):
        key = f"{b['date']}|{b['start']}|{b['label']}"
        if key in sent or not starts - timedelta(minutes=minutes) <= now < starts + timedelta(minutes=1):
            continue
        left = round((starts - now).total_seconds() / 60)
        when = "now" if left <= 0 else f"in {left} min"
        body = f"{regional.time_range(b['start'], b['end'])}, {when}"
        if b.get("details"):
            body += f"\n{str(b['details']).splitlines()[0][:100]}"
        out.append((key, b["label"] or "Next block", body))
    return out


DEADLINE_HOUR = 9        # deadlines due today or tomorrow are announced once, from 9 am


DEADLINE_EARLY = timedelta(hours=3)   # one due before 9 am + this is announced this long before its time


def due_deadlines(now, sent):
    """[(key, title, body)] for deadlines due today or tomorrow, once each per day, from 9 am (or 3 hours
    before a due time that's earlier than that). One already past its due time isn't "due" any more."""
    out = []
    for d in store.deadlines():
        days = (store._as_date(d["due"]) - now.date()).days
        key = f"{now.date().isoformat()}|deadline|{d['id']}"
        if not 0 <= days <= 1 or key in sent or store.deadline_overdue(d, now):
            continue
        start = now.replace(hour=DEADLINE_HOUR, minute=0, second=0, microsecond=0)
        if days == 0 and d.get("due_time"):
            h, m = map(int, d["due_time"].split(":"))
            start = min(start, now.replace(hour=h, minute=m, second=0, microsecond=0) - DEADLINE_EARLY)
        if now < start:
            continue
        at = f" at {regional.time(d['due_time'])}" if d.get("due_time") else ""
        out.append((key, f"Due {'today' if days == 0 else 'tomorrow'}{at}: {d['title']}", d["notes"] or ""))
    return out


def goal_nudges(now, sent):
    """[(key, title, body)]: one mid-week nudge per hours goal that can't be hit this week with what's
    planned (pace.nudges; remembered in settings.json so it's once a week even across restarts)."""
    try:
        from venato import pace
        out = []
        for goal_id, week, title, body in pace.nudges(now):
            key = f"{now.date().isoformat()}|goal|{goal_id}"
            if key not in sent:
                pace.mark_nudged(goal_id, week)
                out.append((key, title, body))
        return out
    except Exception:                          # a goal problem must never stop the other reminders
        log.exception("Goal nudge check failed")
        return []


def buddy_nudges(now, sent):
    """[(key, title, body)]: the Buddy block's kind reminders (its own daily limit and quiet hours)."""
    try:
        from venato import blocks
        if not blocks.is_on("buddy"):
            return []
        from venato.blocks import buddy
        return buddy.nudges(now, sent)
    except Exception:                          # never stops the other reminders
        log.exception("Buddy nudge check failed")
        return []


def check(sent, now=None):
    """Announce whatever is due; returns what was sent."""
    on, minutes = settings()
    if not on:
        return []
    now = now or store.local_now()
    out = due(now, minutes, sent) + due_deadlines(now, sent) + goal_nudges(now, sent) + buddy_nudges(now, sent)
    for key, title, body in out:
        sent.add(key)
        system.notify(title, body)
    # Forget announcements from before yesterday.
    cutoff = (now.date() - timedelta(days=2)).isoformat()
    for key in [k for k in sent if k < cutoff]:
        sent.discard(key)
    return out


_lock = threading.Lock()
_thread = None


def start():
    """Start the reminder thread (once per process). VENATO_NO_REMINDERS=1 turns it off (tests)."""
    global _thread
    if os.environ.get("VENATO_NO_REMINDERS") or os.environ.get("ARETE_NO_REMINDERS"):
        return
    with _lock:
        if _thread and _thread.is_alive():
            return
        _thread = threading.Thread(target=_loop, name="venato-reminders", daemon=True)
        _thread.start()


def _loop():
    sent = set()
    while True:
        try:
            check(sent)
        except Exception:                      # a bad check must never kill the thread
            log.exception("Reminder check failed")
        try:
            from venato import blocks           # a Focus timer that has run out: log it and say so
            if blocks.is_on("focus"):
                from venato.blocks import focus
                msg = focus.finish_if_due()
                if msg:
                    system.notify("Venato · Focus", msg)
        except Exception:
            log.exception("Focus check failed")
        try:
            from venato import setup_checks     # the daily automatic backup rides on the same thread
            setup_checks.auto_backup_if_due()
        except Exception:
            log.exception("Automatic backup failed")
        try:
            from venato import updates          # ...and the daily "is there a new version?" check
            if updates.current_version() not in ("dev", "0.0.0") and updates.enabled():
                updates.check()
        except Exception:
            log.exception("Update check failed")
        time.sleep(CHECK_EVERY)
