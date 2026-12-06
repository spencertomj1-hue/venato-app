"""Planner type, Sky Island and Buddy are extras: off unless the user turns them on, and turning one off stops it."""

from datetime import datetime


def test_off_by_default(store):
    from venato import blocks
    for key in ("ptype", "island", "buddy"):
        b = blocks.get(key)
        assert b and not b.default and not b.core, key
        assert not blocks.is_on(key), key


def test_switching_buddy_off_stops_its_reminders(store):
    from venato import blocks, notify
    from venato.blocks import buddy
    blocks.save([*blocks.chosen_keys(), "buddy"])
    buddy.save_prefs(nudges="light")
    evening = datetime(2026, 12, 7, 20, 0)
    assert notify.buddy_nudges(evening, set())
    blocks.save([k for k in blocks.chosen_keys() if k != "buddy"])
    assert notify.buddy_nudges(evening, set()) == []
