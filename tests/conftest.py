"""
Every test gets its own empty database: VENATO_DB points store.py at a temp
file, so the real life.db is never touched.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from venato.tools.common import _now as _REAL_NOW       # the real clock, kept before any test fakes it


@pytest.fixture(autouse=True)
def real_clock_after_each_test():
    """Many tests fake the time with `tools._now = lambda: <a date in 2026>` and never put it back, so the tests
    after them ran in the past. That only showed once the real date moved on past those dates (Dec 2026:
    test_timetable_confirm_all_button). Put the real clock back after every test."""
    yield
    tools = sys.modules.get("venato.tools")
    if tools is not None and getattr(tools, "_now", _REAL_NOW) is not _REAL_NOW:
        tools._now = _REAL_NOW                                # the facade puts it back in every submodule too


@pytest.fixture
def blank_store(tmp_path, monkeypatch):
    """A brand-new install: no categories, no activity defaults (what a new database starts with)."""
    data = tmp_path / "data"
    monkeypatch.setenv("VENATO_DATA_DIR", str(data))
    monkeypatch.setenv("VENATO_DB", str(data / "test.db"))
    from venato import store as store_module
    store_module = importlib.reload(store_module)
    store_module.init_db()
    # Most tests want the app itself, not the first-run wizard.
    (data / "settings.json").write_text('{"wizard_done": true, "timezone": "Europe/London"}')   # the tests' dates assume London
    yield store_module


@pytest.fixture
def store(blank_store):
    """A new install that has made the usual categories and activity defaults (the examples a person
    would pick when adding their first ones). Tests of the blank slate itself use `blank_store`."""
    from venato.store import categories
    for cid, name, colour, text, grp in categories.EXAMPLE_CATEGORIES:
        blank_store.save_category(cid, name, colour, grp, text)
    for label, cid in categories.EXAMPLE_LABEL_MAP.items():
        blank_store.set_label_default(label, cid)
    yield blank_store


@pytest.fixture(autouse=True)
def no_real_outlook(tmp_path, monkeypatch):
    """Tests never use the real Keychain, calendar link or cache (and never hit the network)."""
    from venato import outlook
    monkeypatch.setattr(outlook, "CACHE", tmp_path / "outlook-cache.ics")
    monkeypatch.setattr(outlook, "keyring", MemoryKeyring())
    from venato import assistant                  # nor a real Anthropic API key
    monkeypatch.setattr(assistant, "keyring", MemoryKeyring())
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("VENATO_NO_REMINDERS", "1")     # no reminder thread popping up real notifications
    from venato.blocks import grades                # each test parses its own calendars
    grades._parsed.clear()


class MemoryKeyring:
    """Stands in for the macOS Keychain in tests."""

    def __init__(self):
        self.items = {}

    def get_password(self, service, account):
        return self.items.get((service, account))

    def set_password(self, service, account, value):
        self.items[(service, account)] = value

    def delete_password(self, service, account):
        self.items.pop((service, account), None)
