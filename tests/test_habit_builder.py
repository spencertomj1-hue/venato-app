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


BANNED = ("fail", "broke", "lost", "lazy", "should have", "streak", "behind", "catch up on")


def test_nudges_are_kind_and_read_right(hb):
    plan = {"tiny": "read one page"}
    kinds = ["start", "stale_start", "restart", "second_miss", "small_week", "shrink", "grow", "goal_ended"]
    lines = [hb.nudge("Read", plan, {"kind": k}, [{"title": "Read on 20 days", "value": 12, "target": 20}])
             for k in kinds]
    lines.append(hb.nudge("Gym", plan, {"kind": "second_miss", "per_week": 3}))
    assert all(lines)
    for line in lines:
        for word in BANNED:
            assert word not in line.lower(), (word, line)
        assert "?." not in line and "with even just" not in line
    assert lines[1].startswith("Still want Read?")
    assert "Welcome back" in lines[2] and "Small version: read one page." in lines[2]
    assert "Yesterday didn't happen" in lines[3]
    assert "just read one page counts as done" in lines[4]
    assert "'Read on 20 days' has ended: 12 of 20" in lines[7]
    assert "light one" in lines[8]
    assert hb.nudge("Read", plan, {"kind": ""}) == ""
    assert "Any small part" in hb.nudge("Read", {}, {"kind": "second_miss"})


def test_shrink_and_grow_never_together(hb):
    hid = hb.add_habit("Meditate", tiny="three breaths")
    four_good_weeks_then_a_bad_one = {(TODAY - timedelta(days=n)).isoformat() for n in range(9, 40)} | days(5)
    s = hb.status(hid, TODAY, four_good_weeks_then_a_bad_one)
    assert not (s["shrink"] and s["grow"])


def test_long_break_is_a_restart_not_a_few_days(hb):
    hid = hb.add_habit("Read", tiny="one page")
    s = hb.status(hid, TODAY, days(30, 29, 28, 10))
    assert s["missed"] == 9 and s["kind"] == "restart"
    assert "few days" not in hb.nudge("Read", hb.get_plan(hid), s)


def test_not_started_gets_a_start_then_a_still_want_it(hb, store):
    from venato.store import dates
    hid = hb.add_habit("Stretch", tiny="one stretch")
    assert hb.status(hid, store.local_today(), set())["kind"] == ""          # added today: nothing yet
    assert hb.status(hid, store.local_today() + timedelta(days=2), set())["kind"] == "start"
    assert hb.status(hid, store.local_today() + timedelta(days=hb.STALE_START_DAYS), set())["kind"] == "stale_start"


def test_weekly_comebacks_count_weeks_not_gaps(hb, store):
    mon = store.week_start_of(TODAY) - timedelta(weeks=4)
    on = lambda w, n: {(mon + timedelta(weeks=w, days=2 * k)).isoformat() for k in range(n)}
    ds = on(0, 3) | on(1, 1) | on(2, 3) | on(3, 3)               # on, short, back on, on
    assert hb.comebacks(ds, per_week=3) == 1
    assert hb.comebacks(ds) > 1                                   # the daily count would call the gaps misses


def test_needs_you_one_line_then_and_more(hb, store):
    from venato.blocks import habit_builder as mod
    for k in range(4):
        hid = hb.add_habit(f"Habit {k}", tiny=f"tiny {k}")
        hb.tick(hid, store.local_today() - timedelta(days=3))
    items = mod._needs()
    assert len(items) == 2 and items[1]["text"] == "And 3 more habits on Habit builder"
    assert "?." not in items[0]["text"] and "Small version: tiny" in items[0]["text"]
    hb.set_reminders(False)
    assert mod._needs() == []
    hb.set_reminders(True)


def test_partner_code_skips_habits_not_started(hb, store):
    hb.add_habit("Never begun")
    s = hb.week_summary()
    assert s["planned"] == 0 and s["done"] == 0


def test_weekly_check_acts(hb, store):
    today = store.local_today()
    hid = hb.add_habit("Floss", tiny="one tooth")
    w = store.week_start_of(today) - timedelta(weeks=1)
    msg = hb.set_check(hid, w, "shrink", today)
    assert "just one tooth" in msg and hb.status(hid, today, set(), plan=hb.get_plan(hid))["small_week"] is True
    assert hb.get_plan(hid)["small_until"] == (today + timedelta(days=6)).isoformat()
    assert "bigger" in hb.set_check(hid, w, "grow", today)
    hb.grow_habit(hid, "Floss every tooth", today)
    assert store.find_habit("Floss every tooth")[0] == hid and hb.get_plan(hid)["grown_on"] == today.isoformat()
    assert "Archived" in hb.set_check(hid, w, "drop", today)
    assert hb.overview() == [] and [r["id"] for r in hb.overview(archived=True)] == [hid]
    hb.archive(hid, False)
    assert [r["id"] for r in hb.overview()] == [hid]
    assert store.find_habit("Floss every tooth")                  # never deleted
    assert hb.checks(w) == {hid: "drop"}
    with pytest.raises(ValueError):
        hb.set_check(hid, w, "maybe")


def test_small_week_quietens_shrink_and_counts(hb):
    hid = hb.add_habit("Meditate", tiny="three breaths")
    hb.start_small_week(hid, TODAY)
    s = hb.status(hid, TODAY, days(20, 15, 6, 3))
    assert not s["shrink"] and s["kind"] in ("second_miss", "small_week")


def test_not_now_snoozes_suggestions_for_two_weeks(hb):
    hid = hb.add_habit("Meditate", tiny="three breaths")
    ds = days(20, 15, 6, 2, 1)
    assert hb.status(hid, TODAY, ds)["shrink"]
    assert "2 weeks" in hb.snooze(hid, TODAY)
    assert not hb.status(hid, TODAY + timedelta(days=13), ds)["shrink"]
    assert hb.status(hid, TODAY, ds)["snoozed"]


def test_goal_ended_suggests_the_next(hb, store):
    hid = hb.add_habit("Run")
    today = store.local_today()
    g = store.add_goal("Run 8 times", "monthly", today - timedelta(days=20), 8, due=today - timedelta(days=2))
    hb.link_goal(g["id"], hid)
    hb.tick(hid, today - timedelta(days=5))
    hb.tick(hid, today)
    [r] = hb.overview(today)
    assert r["goals"] == [] and r["goals_ended"][0]["title"] == "Run 8 times"
    assert r["status"]["kind"] == "goal_ended" and "Set the next one?" in r["nudge"]
    [r] = hb.overview(today + timedelta(days=hb.GOAL_ENDED_DAYS + 1))
    assert r["status"]["kind"] != "goal_ended"


def test_pause_means_no_nudges_and_no_misses(hb, store):
    today = store.local_today()
    hid = hb.add_habit("Read", tiny="one page")
    for n in range(10, 30):
        hb.tick(hid, today - timedelta(days=n))
    hb.pause(today + timedelta(days=5), today)
    [r] = hb.overview(today)
    assert r["status"]["paused"] and r["nudge"] == ""
    assert hb.current_pause(today)[1] == today + timedelta(days=5)
    hb.end_pause(today + timedelta(days=6))
    with pytest.raises(ValueError):
        hb.pause(today - timedelta(days=1), today)


def test_paused_days_never_count_as_missed(hb, store):
    from datetime import date as d
    hid = hb.add_habit("Read")
    with store.db() as conn:
        conn.execute("INSERT INTO hb_pause VALUES (?, ?)", ((TODAY - timedelta(days=9)).isoformat(),
                                                             (TODAY - timedelta(days=1)).isoformat()))
    s = hb.status(hid, TODAY, days(20, 15, 12, 11, 10))
    assert s["missed"] == 0 and s["kind"] == ""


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
    from venato import store
    assert mod._status() == "Add a habit"
    assert "no habits" in mod._context()
    hid = hb.add_habit("Read", tiny="one page")
    store_day = store.local_today() - timedelta(days=3)
    hb.tick(hid, store_day)
    assert "Read" in mod._context() and "one page" in mod._context()
    assert mod._needs() and "one page" in mod._needs()[0]["text"]
    assert mod._status() == "0 of 1 today"
    rev = mod._review(store_day - timedelta(days=1), store_day + timedelta(days=1))
    assert rev["lines"] == ["Read: 1 of 7"]
    assert "overwhelmed" in mod.PROMPT


def test_page_add_and_show(hb):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Habit builder")
    assert not at.exception, at.exception
    assert any("No habits yet" in i.value for i in at.info)
    assert any("Missed a day? That's normal" in c.value for c in at.caption)
    hid = hb.add_habit("Read 10 pages", who="reads every day", after="my morning coffee", tiny="read one page")
    goto(at, "Habit builder")
    assert not at.exception, at.exception
    text = html.unescape(" ".join(m.value for m in at.markdown))
    assert "After my morning coffee: Read 10 pages." in text and "read one page" in text
    at.button(key=f"hb_tick_{hid}").click().run()   # "Mark as done"
    assert not at.exception, at.exception
    assert hb.overview()[0]["status"]["done_today"]
    assert any(c.value.startswith("HB1-") for c in at.code)
