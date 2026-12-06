"""Sky Island: the numbers it grows from, credits, buying and placing, gifts, the animal, and the page."""

from datetime import timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from nav_helpers import goto

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def isl(store):
    from venato import blocks
    from venato.blocks import island
    blocks.save([*blocks.chosen_keys(), "island"])
    return island


def test_a_new_island_starts_empty(isl):
    g = isl.game()
    assert g["credits"] == 0 and g["items"] == {} and g["theme"] == "mountain"
    assert g["animal"]["species"] == "cat" and g["stats"]["confirmedDays"] == 0


def test_credits_follow_the_catalogue(isl):
    s = {"confirmedDays": 2, "habitTicks": 3, "focusMinutes": 50, "todosDone": 1, "studyHours": 4.5, "weeksReviewed": 1}
    e = isl.CATALOGUE["earn"]
    assert isl.earned(s) == 2 * e["confirm_day"] + 3 * e["habit_tick"] + 3 * e["focus_15min"] + e["todo_done"] \
        + 4 * e["study_hour"] + e["week_reviewed"]


def test_habits_todos_and_focus_count(isl, store):
    store.add_habit("Read")
    hid = store.find_habit("Read")[0]                       # (id, name)
    with store.db() as conn:
        store.set_habit_done(conn, hid, store.local_today().isoformat(), True)
    todo = store.add_todo("Essay plan", "daily", store.local_today())
    store.set_todo_done(todo["id"], True)
    s = isl.stats()
    assert s["habitTicks"] == 1 and s["todosDone"] == 1
    e = isl.CATALOGUE["earn"]
    assert isl.game()["credits"] == e["habit_tick"] + e["todo_done"]


def test_buying_placing_and_limits(isl, monkeypatch):
    monkeypatch.setattr(isl, "earned", lambda s: 100)
    assert isl.act({"type": "buy", "item": "cottage", "slot": 2}) == ""
    g = isl.game()
    assert g["items"] == {"2": "cottage"} and g["credits"] == 20
    assert isl.act({"type": "buy", "item": "tree", "slot": 2}) == "That spot isn't free."
    assert isl.act({"type": "buy", "item": "windmill", "slot": 3}) == "Not enough credits yet."
    assert isl.act({"type": "buy", "item": "castle", "slot": 3}) == "That spot isn't free."      # unknown item
    assert isl.act({"type": "buy", "item": "tree", "slot": 9}) == "That spot isn't free."        # no such spot
    isl.act({"type": "remove", "slot": 2})
    assert isl.game()["items"] == {} and isl.game()["credits"] == 20                          # no refund


def test_the_animal_and_its_clothes(isl, monkeypatch):
    monkeypatch.setattr(isl, "earned", lambda s: 30)
    isl.act({"type": "animal", "animal": {"species": "sloth", "colour": "#C9A27E", "name": "  Mossy the very long-named sloth "}})
    a = isl.game()["animal"]
    assert a["species"] == "sloth" and a["colour"] == "#C9A27E" and a["name"] == "Mossy the very long-"
    isl.act({"type": "animal", "animal": {"species": "dragon", "colour": "red", "wear": "crown"}})   # all ignored
    assert isl.game()["animal"]["species"] == "sloth" and isl.game()["animal"]["wear"] == "none"
    isl.act({"type": "buy_wear", "item": "crown"})                                             # 20 credits
    assert isl.game()["animal"]["wear"] == "crown" and isl.game()["credits"] == 10
    isl.act({"type": "animal", "animal": {"wear": "none"}})
    isl.act({"type": "animal", "animal": {"wear": "crown"}})                                   # owned: free to wear again
    assert isl.game()["animal"]["wear"] == "crown" and isl.game()["credits"] == 10
    assert isl.act({"type": "buy_wear", "item": "straw"}) == "Not enough credits yet."


def test_theme(isl):
    isl.act({"type": "theme", "theme": "beach"})
    assert isl.game()["theme"] == "beach"
    isl.act({"type": "theme", "theme": "moon"})
    assert isl.game()["theme"] == "beach"


def test_milestone_gifts_are_given_once(isl, monkeypatch):
    real = isl.stats
    monkeypatch.setattr(isl, "stats", lambda today=None: {**real(today), "confirmedDays": 7})
    g = isl.game()
    assert "blossom tree" in g["message"] and sorted(g["items"].values()) == ["flowers", "tree"]
    again = isl.game()
    assert again["message"] == "" and len(again["items"]) == 2


def test_stats_read_the_timetable(isl, store):
    from venato import tools
    day = store.local_today() - timedelta(days=1)
    tools.add_block(day.isoformat(), "actual", "09:00", "11:00", "Revision", category="Study", confirmed=True)
    with store.db() as conn:
        conn.execute("INSERT OR REPLACE INTO tt_day_status (date, confirmed_at, upto) VALUES (?, ?, ?)",
                     (day.isoformat(), store.stamp(), "23:30"))
    store.set_block_status("x1", "missed", store.local_today(), "14:00", "15:00", "Gym", "exercise")
    s = isl.stats()
    assert s["confirmedDays"] == 1 and s["studyHours"] == 2.0 and s["week"]["missed"] == 1


def test_the_page_draws(isl):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Sky Island")
    assert not at.exception, at.exception
    assert any("Sky Island" in h.value for h in at.header)


def test_planner_type_suggests_an_animal(isl):
    from venato.blocks import planner_type as pt
    assert isl.game()["suggested"] is None
    pt.save_result([5, 5, 1, 1, 1, 5, 5, 5, 1, 5, 5, 1])                     # a Dreamer
    assert isl.game()["suggested"] == {"type": "Dreamer", "species": "owl"}
    assert isl.game()["animal"]["species"] == "cat"                          # only a suggestion
