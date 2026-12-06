"""Planner type: scoring, types, share codes, the team mix, the reality check, and the page (AppTest)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from nav_helpers import goto

APP = str(Path(__file__).resolve().parents[1] / "app.py")

# Answers in QUESTIONS order: plan (+, +, -), follow (+, +, -), pace (+, +, -), people (+, +, -).
ARCHITECT = [5, 5, 1, 5, 5, 1, 1, 1, 5, 1, 1, 5]        # plans, follows through, steady, alone
DREAMER = [5, 5, 1, 1, 1, 5, 5, 5, 1, 5, 5, 1]          # plans, doesn't follow, sprints, with others


@pytest.fixture
def pt(store):
    from venato import blocks
    from venato.blocks import planner_type
    blocks.save([*blocks.chosen_keys(), "ptype"])
    return planner_type


def test_scores_reverse_items_and_range(pt):
    assert pt.score(ARCHITECT) == {"plan": 100, "follow": 100, "pace": 0, "people": 0}
    assert pt.score(DREAMER) == {"plan": 100, "follow": 0, "pace": 100, "people": 100}
    assert pt.score([3] * 12) == {s: 50 for s in pt.SCALES}
    assert pt.score([5] * 12) == {s: 67 for s in pt.SCALES}          # agreeing with everything: not the top
    with pytest.raises(ValueError):
        pt.score([3] * 11)
    with pytest.raises(ValueError):
        pt.score([3] * 11 + [6])


def test_every_scale_has_three_items_one_reversed(pt):
    for s in pt.SCALES:
        items = [q for q in pt.QUESTIONS if q[1] == s]
        assert len(items) == 3 and sum(rev for _, _, rev in items) == 1


def test_types_tips_and_blocks(pt):
    assert pt.type_of(pt.score(ARCHITECT)) == "A"
    assert pt.type_of(pt.score(DREAMER)) == "D"
    assert pt.type_of({"plan": 20, "follow": 80, "pace": 0, "people": 0}) == "I"
    assert pt.type_of({"plan": 20, "follow": 20, "pace": 0, "people": 0}) == "E"
    tips = pt.tips(pt.score(DREAMER))
    assert tips[0].startswith("Plan less") and "sprints" in tips[1] and "Others" in tips[2]
    assert pt.suggested_blocks(pt.score(DREAMER)) == ["timetable", "stats", "focus", "network"]
    assert "network" not in pt.suggested_blocks(pt.score(ARCHITECT))


def test_share_codes_round_trip_and_reject_junk(pt):
    s = pt.score(DREAMER)
    code = pt.share_code(s)
    assert code == "VT1-D-100-0-100-100"
    assert pt.parse_code(code.lower()) == {"type": "D", "scores": s}
    assert pt.parse_code("VT1-A-10-10-50-50")["type"] == "E"       # the letter is worked out again from the scores
    for bad in ("", "hello", "VT1-X-1-2-3-4", "VT1-D-101-0-0-0", "VT2-D-1-2-3-4"):
        with pytest.raises(ValueError):
            pt.parse_code(bad)


def test_results_and_team_are_saved(pt):
    assert pt.latest() is None and pt._needs()
    pt.save_result(DREAMER)
    r = pt.save_result(ARCHITECT)
    assert pt.latest()["id"] == r["id"] and len(pt.results()) == 2 and not pt._needs()
    assert pt._status() == "Follow-through 100" and "Architect" in pt._context()
    m = pt.add_member("Sam", "VT1-D-90-20-70-80")
    assert m["type"] == "D" and [x["name"] for x in pt.team()] == ["Sam"]
    with pytest.raises(ValueError):
        pt.add_member("", "VT1-D-90-20-70-80")
    with pytest.raises(ValueError):
        pt.add_member("Alex", "nope")
    pt.remove_member(pt.team()[0]["id"])
    assert pt.team() == []


def test_team_mix_notes(pt):
    team = [{"name": "A", "type": "D", "scores": {"plan": 80, "follow": 20, "pace": 70, "people": 80}},
            {"name": "B", "type": "E", "scores": {"plan": 30, "follow": 30, "pace": 40, "people": 60}}]
    mix = pt.team_mix(team)
    assert mix["count"] == {"A": 0, "D": 1, "I": 0, "E": 1}
    assert mix["avg"] == {"plan": 55, "follow": 25, "pace": 55, "people": 70}
    assert any("Follow-through" in n for n in mix["notes"]) and any("No Architect" in n for n in mix["notes"])
    assert pt.team_mix([])["notes"] == []


def test_reality_check_uses_done_marks(pt, store):
    s = pt.score(ARCHITECT)                                       # says follow-through 100
    assert pt.reality()["followed_pct"] is None and pt.reality_line(s, pt.reality()) == ""
    day = store.local_today().isoformat()
    for i, status in enumerate(["done", "missed", "missed", "missed"]):
        store.set_block_status(f"b{i}", status, day, "09:00", "10:00", "Revision", "study")
    real = pt.reality()
    assert real["marks"] == 4 and real["done_pct"] == 25
    line = pt.reality_line(s, real)
    assert "100/100" in line and "25% of 4 blocks" in line and "Plan a little less" in line
    assert "about what you thought" in pt.reality_line({**s, "follow": 30}, real)
    assert "more than you give yourself credit" in pt.reality_line({**s, "follow": 0}, {**real, "done_pct": 60})


def test_page_quiz_then_result(pt):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Planner type")
    assert not at.exception, at.exception
    assert len(at.button_group) >= 12                              # the 12 statements
    at.button(key="FormSubmitter:pt_quiz-See my type").click().run()
    assert any("Answer every statement" in w.value for w in at.warning)
    assert pt.latest() is None
    pt.save_result(DREAMER)                                       # what a complete form saves
    goto(at, "Planner type")
    assert not at.exception, at.exception
    assert any("VT1-D-100-0-100-100" in c.value for c in at.code)
    assert any("Reality check" in m.value for m in at.markdown)
