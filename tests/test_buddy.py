"""Buddy: kind replies in the user's tone, never guilt, crisis help first, gentle reminders within limits, the page."""

from datetime import datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from nav_helpers import goto

APP = str(Path(__file__).resolve().parents[1] / "app.py")
FACTS = {"name": "Mossy", "species": "sloth", "next_bit": "Next up: Gym at 18:00.", "smallest": "Maybe: email Sam.",
         "win": "3 habit ticks this week", "friend": "Maybe message Priya?"}


@pytest.fixture
def bd(store):
    from venato import blocks
    from venato.blocks import buddy
    blocks.save([*blocks.chosen_keys(), "buddy"])
    return buddy


def every_line(bd):
    from itertools import chain
    tables = [bd.OPEN[t] for t in bd.OPEN] + [bd.PLAIN_OPEN, bd.STEP, bd.EVENING, bd.MORNING, bd.FOLLOW_UP,
                                              bd.CATCH_UP, bd.PLAIN]
    return list(chain.from_iterable(t.values() for t in tables)) + [bd.WIN]


def test_nothing_it_says_is_guilt(bd):
    for line in every_line(bd):
        assert not any(w in line.lower() for w in bd.NEVER), line
    for tone in bd.TONES:
        for needs in ([], ["adhd"], ["autism"], ["anxiety"], ["busy"], ["adhd", "autism", "anxiety"]):
            for feeling in bd.FEELINGS:
                text = bd.reply(feeling, "", {**bd.DEFAULT_PREFS, "tone": tone, "needs": needs}, FACTS)
                assert text and "{" not in text and not any(w in text.lower() for w in bd.NEVER), (tone, needs, feeling)


@pytest.mark.parametrize("note", ["I want to kill myself", "honestly I don't want to be here anymore",
                                  "thinking about self-harm again", "everyone's better off without me"])
def test_crisis_words_get_help_first(bd, note):
    text = bd.check_in("work", note)
    assert text == bd.CRISIS_TEXT and "116 123" in text and "85258" in text and "999" in text
    assert bd.latest()["crisis"] is True


def test_ordinary_bad_days_are_not_crises(bd):
    for note in ["my boss killed me with emails", "this deadline is killing me", "I'm dead tired", "ugh"]:
        assert not bd.is_crisis(note), note


def test_tone_and_needs_change_the_voice(bd):
    soft = bd.reply("work", "", {**bd.DEFAULT_PREFS, "tone": "soft"}, FACTS)
    assert soft.startswith("Awww") and "Mossy" in soft
    plain = bd.reply("work", "", {**bd.DEFAULT_PREFS, "tone": "soft", "needs": ["autism"]}, FACTS)
    assert "Awww" not in plain and plain.startswith("You said work was bad today")
    busy = bd.reply("overwhelmed", "", {**bd.DEFAULT_PREFS, "needs": ["busy"]}, FACTS)
    assert len(busy.splitlines()) <= 2
    lonely = bd.reply("lonely", "", bd.DEFAULT_PREFS, FACTS)
    assert "Priya" in lonely                                     # points to a real person


def test_prefs_are_checked_and_saved(bd):
    p = bd.save_prefs(tone="cheer", needs=["adhd", "nonsense"], friends=[" Priya ", "", "Sam"])
    assert p["tone"] == "cheer" and p["needs"] == ["adhd"] and p["friends"] == ["Priya", "Sam"]
    with pytest.raises(ValueError):
        bd.save_prefs(tone="flirty")


def test_reminders_respect_the_limit_quiet_hours_and_off(bd, store):
    evening = datetime(2026, 12, 7, 20, 0)
    bd.save_prefs(nudges="light")
    sent = set()
    first = bd.nudges(evening, sent)
    assert len(first) == 1 and "Venato" in first[0][1]
    sent |= {k for k, _, _ in first}
    assert bd.nudges(evening, sent) == []                          # one a day
    bd.save_prefs(nudges="normal", quiet_from="19:00", quiet_to="08:00")
    assert bd.nudges(evening, set()) == []                         # quiet hours
    bd.save_prefs(nudges="off", quiet_from="22:00")
    assert bd.nudges(evening, set()) == []


def test_a_hard_day_gets_a_follow_up_next_day(bd, store):
    bd.save_prefs(nudges="light")
    bd.check_in("overwhelmed")
    tomorrow = datetime.combine(store.local_today(), datetime.min.time()).replace(hour=11) + __import__("datetime").timedelta(days=1)
    out = bd.nudges(tomorrow, set())
    assert out and out[0][0].endswith("|buddy|follow")


def test_assistant_tools(bd):
    tools = dict((t[0], t[3]) for t in bd.TOOLS)
    assert "Saved" in tools["log_checkin"]("tired", "long shift").text
    assert "Tired (long shift)" in tools["recent_checkins"]().text


def test_chat_shows_help_for_crisis_words(bd):
    import streamlit as st
    from venato.ui import chat
    st.session_state.clear()
    chat.ask("I want to end it all")
    msgs = st.session_state["chat_messages"]
    assert msgs[-1]["role"] == "assistant" and "116 123" in msgs[-1]["text"]


def test_page_draws_and_checks_in(bd):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Buddy")
    assert not at.exception
    assert any("How's today" in s.value for s in at.subheader)
