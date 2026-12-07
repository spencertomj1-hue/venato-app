"""Habit builder: plans, cue sentences, reps and comebacks, never-miss-twice, shrink / grow nudges, goal links,
the weekly check, partner codes, and the page (AppTest)."""

import html
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from nav_helpers import goto

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TODAY = date(2026, 12, 9)                       # a Wednesday


def days(*offsets):
    """ISO dates `offsets` days before TODAY."""
    return {(TODAY - timedelta(days=n)).isoformat() for n in offsets}


@pytest.fixture
def hb(store):
    from venato import blocks
    from venato.blocks import habit_builder
    blocks.save([*blocks.chosen_keys(), "hbuild"])
    return habit_builder


def test_off_by_default(store):
    from venato import blocks
    assert not blocks.get("hbuild").default and not blocks.get("hbuild").core
    assert not blocks.is_on("hbuild")


def test_add_habit_with_plan_and_sentences(hb, store):
    hid = hb.add_habit("Read 10 pages", who="I'm someone who reads every day", after="my morning coffee",
                       at_time="07:30", place="kitchen table", tiny="read one page")
    assert store.find_habit("Read 10 pages")[0] == hid           # it's a normal Venato habit too
    p = hb.get_plan(hid)
    assert p["tiny"] == "read one page" and p["setup"] == ""
    assert hb.cue_line("Read 10 pages", p) == "After my morning coffee: Read 10 pages (07:30, kitchen table)."
    assert hb.who_line(p) == "I'm someone who reads every day."  # the start isn't doubled
    assert hb.cue_line("Gym", {"at_time": "18:00", "place": "the park"}) == "Gym: 18:00, the park."
    assert hb.cue_line("Run", {}) == ""
    with pytest.raises(ValueError):
        hb.add_habit("read 10 pages")                             # same name, any case
    with pytest.raises(ValueError):
        hb.add_habit("  ")
    with pytest.raises(ValueError):
        hb.save_plan(hid, colour="red")
    with pytest.raises(ValueError):
        hb.save_plan(9999, tiny="x")


def test_save_plan_keeps_other_fields_and_trims(hb):
    hid = hb.add_habit("Stretch", tiny="one stretch")
    hb.save_plan(hid, who="x" * 500)
    p = hb.get_plan(hid)
    assert p["tiny"] == "one stretch" and len(p["who"]) == hb.LIMIT


def test_reps_comebacks_and_misses():
    from venato.blocks import habit_builder as hb
    ds = days(10, 9, 7, 6, 3)                                    # gaps after 9 and 6 -> 2 comebacks
    assert hb.comebacks(ds) == 2
    assert hb.missed_in_a_row(ds, TODAY) == 2                    # yesterday and the day before
    assert hb.missed_in_a_row(days(1), TODAY) == 0
    assert hb.missed_in_a_row(set(), TODAY) == 0                 # never started: nothing missed
    assert hb.done_in_last(days(1, 2, 8), TODAY) == 2


def test_status_never_miss_twice_daily(hb):
    hid = hb.add_habit("Walk")
    s = hb.status(hid, TODAY, days(5, 4, 3, 2))                  # missed yesterday only
    assert s["missed"] == 1 and s["second_miss"] and not s["done_today"]
    s = hb.status(hid, TODAY, days(2, 1, 0))
    assert s["done_today"] and not s["second_miss"] and s["missed"] == 0 and s["reps"] == 3


def test_shrink_after_a_hard_week_and_grow_after_steady_weeks(hb):
    hid = hb.add_habit("Meditate", tiny="three breaths")
    s = hb.status(hid, TODAY, days(20, 15, 6, 3))                # 2 of the last 7 days
    assert s["shrink"]
    assert "three breaths" in hb.nudge("Meditate", hb.get_plan(hid), {**s, "second_miss": False})
    steady = {(TODAY - timedelta(days=n)).isoformat() for n in range(1, 40)}
    s = hb.status(hid, TODAY, steady)
    assert s["grow"] and not s["shrink"] and not s["second_miss"]
    assert hb.status(hid, TODAY, days(1, 2, 3))["grow"] is False  # too new to offer more


def test_nudges_are_kind(hb):
    plan = {"tiny": "Read one page"}
    lines = [hb.nudge("Read", plan, {"second_miss": True, "shrink": False, "grow": False}),
             hb.nudge("Read", {}, {"second_miss": True, "shrink": False, "grow": False}),
             hb.nudge("Read", plan, {"second_miss": False, "shrink": True, "grow": False}),
             hb.nudge("Read", {}, {"second_miss": False, "shrink": True, "grow": False}),
             hb.nudge("Read", plan, {"second_miss": False, "shrink": False, "grow": True})]
    assert all(lines)
    for line in lines:
        for word in ("fail", "broke", "lost", "lazy", "should have", "streak"):
            assert word not in line.lower()
    assert "even just read one page" in lines[0]
    assert "few days off" in hb.nudge("Read", plan, {"second_miss": True, "missed": 2, "shrink": False, "grow": False})
    assert "Last week" in hb.nudge("Gym", plan, {"second_miss": True, "per_week": 3, "shrink": False, "grow": False})
    assert hb.nudge("Read", plan, {"second_miss": False, "shrink": False, "grow": False}) == ""


def test_weekly_habit_counts_weeks(hb, store):
    hid = hb.add_habit("Gym", per_week=3)
    mon = store.week_start_of(TODAY)
    last = [(mon - timedelta(days=7 - i)).isoformat() for i in (0,)]          # 1 of 3 last week
    before = [(mon - timedelta(days=14 - i)).isoformat() for i in (0, 2, 4)]  # 3 of 3 the week before
    s = hb.status(hid, TODAY, set(last + before))
    assert s["missed"] == 1 and s["second_miss"]


def test_ticks_move_a_linked_goal(hb, store):
    hid = hb.add_habit("Run")
    g = store.add_goal("Run 12 times", "monthly", store.local_today(), 12, unit="runs")
    hb.link_goal(g["id"], hid)
    hb.tick(hid)
    [r] = hb.overview()
    assert r["goals"] and r["goals"][0]["value"] == 1 and r["goals"][0]["target"] == 12
    assert r["status"]["done_today"]
    hb.tick(hid, done=False)
    assert not hb.overview()[0]["status"]["done_today"]


def test_weekly_check(hb):
    hid = hb.add_habit("Floss")
    w = date(2026, 11, 30)
    hb.set_check(hid, w, "shrink")
    hb.set_check(hid, w, "keep")
    assert hb.checks(w) == {hid: "keep"}
    with pytest.raises(ValueError):
        hb.set_check(hid, w, "maybe")


def test_partner_codes(hb):
    code = hb.share_code({"week_start": date(2026, 11, 30), "done": 12, "planned": 14})
    assert code == "HB1-20261130-12-14"
    assert hb.parse_code(" hb1-20261130-12-14 ")["done"] == 12
    for bad in ("", "HB1-2026-1-2", "HB1-20261130-5-4", "HB1-20261130-0-0", "VT1-D-1-2-3-4"):
        with pytest.raises(ValueError):
            hb.parse_code(bad)
    hb.add_partner("Sam", code)
    [p] = hb.partners()
    assert p["name"] == "Sam" and p["planned"] == 14
    hb.remove_partner(p["id"])
    assert hb.partners() == []
    with pytest.raises(ValueError):
        hb.add_partner("", code)


def test_hooks(hb):
    from venato.blocks import habit_builder as mod
    assert mod._status() == "Add a habit"
    assert "no habits" in mod._context()
    hid = hb.add_habit("Read", tiny="one page")
    from venato import store
    store_day = store.local_today() - timedelta(days=3)
    hb.tick(hid, store_day)
    assert "Read" in mod._context() and "one page" in mod._context()
    assert mod._needs() and "one page" in mod._needs()[0]["text"]
    assert mod._status() == "0 of 1 today"
    rev = mod._review(store_day - timedelta(days=1), store_day + timedelta(days=1))
    assert rev["lines"] == ["Read: 1 of 7"]


def test_page_add_and_show(hb):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Habit builder")
    assert not at.exception, at.exception
    assert any("No habits yet" in i.value for i in at.info)
    hid = hb.add_habit("Read 10 pages", who="reads every day", after="my morning coffee", tiny="read one page")
    goto(at, "Habit builder")
    assert not at.exception, at.exception
    text = html.unescape(" ".join(m.value for m in at.markdown))
    assert "After my morning coffee: Read 10 pages." in text and "read one page" in text
    at.button(key=f"hb_tick_{hid}").click().run()
    assert not at.exception, at.exception
    assert hb.overview()[0]["status"]["done_today"]
    assert any(c.value.startswith("HB1-") for c in at.code)
