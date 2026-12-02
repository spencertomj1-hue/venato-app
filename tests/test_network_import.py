"""Network import: LinkedIn connections, contacts exports (Google / Outlook CSV, vCard) and a mailbox,
matched against the network. Fake people only (example.com)."""

import mailbox
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from nav_helpers import goto

APP = str(Path(__file__).resolve().parents[1] / "app.py")

LINKEDIN = """Notes:
"When exporting your connection data, you may notice that some of the email addresses are missing."

First Name,Last Name,URL,Email Address,Company,Position,Connected On
Nina,Example,https://www.linkedin.com/in/nina-example,nina@example.com,Acme Ltd,Analyst,05 Mar 2024
Sam,Test,https://www.linkedin.com/in/sam-test/,,Globex,Engineer,12 Jan 2025
"""
GOOGLE = '''First Name,Middle Name,Last Name,E-mail 1 - Label,E-mail 1 - Value,Organization Name,Organization Title
Sam,,Test,* Work,sam@example.com,,
Alex,,Sample,* Home,alex@example.com,Initech,Designer
'''
OUTLOOK = '''"First Name","Last Name","E-mail Address","Company","Job Title"
"Priya","Demo","priya@example.com","Umbrella","Lead"
'''
VCARD = """BEGIN:VCARD
VERSION:3.0
FN:Jo Placeholder
N:Placeholder;Jo;;;
EMAIL;TYPE=INTERNET:jo@example.com
ORG:Hooli;
TITLE:PM
item1.URL:https://www.linkedin.com/in/jo-placeholder
END:VCARD
"""


@pytest.fixture
def imp(store):
    from venato import blocks
    blocks.save([*blocks.chosen_keys(), "network"])
    from venato.blocks import network_import
    return network_import


def test_parses_each_export(imp):
    li = imp.parse_csv(LINKEDIN)
    assert [(r["name"], r["email"], r["company"], r["role"], r["source"]) for r in li] == [
        ("Nina Example", "nina@example.com", "Acme Ltd", "Analyst", "linkedin"),
        ("Sam Test", None, "Globex", "Engineer", "linkedin")]
    assert li[0]["connected"] == date(2024, 3, 5) and li[1]["linkedin"] == "https://www.linkedin.com/in/sam-test"
    g = imp.parse_csv(GOOGLE)
    assert [(r["name"], r["email"], r["company"]) for r in g] == [("Sam Test", "sam@example.com", None),
                                                                 ("Alex Sample", "alex@example.com", "Initech")]
    assert [(r["name"], r["email"], r["role"]) for r in imp.parse_csv(OUTLOOK)] == [("Priya Demo", "priya@example.com", "Lead")]
    v = imp.parse_vcard(VCARD)[0]
    assert (v["name"], v["email"], v["company"], v["role"], v["linkedin"]) == (
        "Jo Placeholder", "jo@example.com", "Hooli", "PM", "https://www.linkedin.com/in/jo-placeholder")
    with pytest.raises(imp.ImportError_):
        imp.parse_csv("a,b\n1,2\n")


def test_mbox_finds_who_you_emailed(imp, tmp_path):
    box = mailbox.mbox(str(tmp_path / "m.mbox"))
    for frm, to, day in [("Me <me@example.com>", "Nina Example <nina@example.com>", "Mon, 3 Nov 2026 10:00:00 +0000"),
                         ("Nina Example <nina@example.com>", "me@example.com", "Wed, 5 Nov 2026 10:00:00 +0000"),
                         ("Me <me@example.com>", "Bo <bo@example.com>, noreply@example.com", "Thu, 6 Nov 2026 10:00:00 +0000")]:
        msg = mailbox.mboxMessage()
        msg["From"], msg["To"], msg["Date"], msg["Subject"] = frm, to, day, "Hi"
        msg.set_payload("hello")
        box.add(msg)
    box.flush()
    rows = imp.parse_file("mail.mbox", (tmp_path / "m.mbox").read_bytes())
    assert [(r["name"], r["email"], r["emails"], r["last_email"]) for r in rows] == [
        ("Nina Example", "nina@example.com", 2, date(2026, 11, 5)), ("Bo", "bo@example.com", 1, date(2026, 11, 6))]


def test_import_matches_and_only_fills_blanks(imp):
    from venato.blocks import network as net
    sam = net.add_person("Sam Test", works_for="Old Co")                 # already there, no email
    nina = net.add_person("Nina", email="NINA@example.com")             # matched by email, not name
    rows = imp.parse_csv(LINKEDIN) + imp.parse_csv(GOOGLE)
    plan = imp.plan_import(rows)
    assert [r["name"] for r in plan["new"]] == ["Alex Sample"]
    assert {p["name"]: f for p, f in plan["update"]} == {
        "Nina": {"linkedin": "https://www.linkedin.com/in/nina-example", "role": "Analyst", "works_for": "Acme Ltd"},
        "Sam Test": {"linkedin": "https://www.linkedin.com/in/sam-test", "role": "Engineer"}}
    added, updated = imp.import_people(rows, net.find_net_group("Work"))
    assert (added, updated) == (1, 2)
    s = net.get_person(sam["id"])
    assert (s["works_for"], s["role"]) == ("Old Co", "Engineer")        # not overwritten; blanks filled
    assert net.get_person(nina["id"])["name"] == "Nina"
    alex = next(p for p in net.net_people() if p["name"] == "Alex Sample")
    assert (alex["email"], alex["works_for"], alex["role"]) == ("alex@example.com", "Initech", "Designer")
    assert imp.plan_import(rows) == {"new": [], "update": [], "same": 3}  # importing again changes nothing


def test_linkedin_connection_date_is_logged(imp):
    from venato.blocks import network as net
    imp.import_people(imp.parse_csv(LINKEDIN))
    nina = next(p for p in net.net_people() if p["name"] == "Nina Example")
    assert [(i["date"], i["note"]) for i in net.interactions_of(nina["id"])] == [("2024-03-05", "Connected on LinkedIn")]


def test_page_import_button(imp, store):
    at = AppTest.from_file(APP, default_timeout=60).run()
    goto(at, "Network")
    assert not at.exception, at.exception
    at.button(key="net_import").click().run()
    assert not at.exception, at.exception
    assert any("LinkedIn" in m.value for m in [*at.markdown, *at.caption])
