"""
Network import: people from a LinkedIn connections export and from email (a contacts export, or a
mailbox file of the emails themselves), with their email address, company, role and LinkedIn link.

LinkedIn and the email services don't let an app read your connections or inbox directly, so this
reads the files they let you download:
  - LinkedIn: Settings → Data privacy → Get a copy of your data → Connections → Connections.csv
  - Gmail / Google Contacts: contacts.google.com → Export → Google CSV (or vCard)
  - Outlook: People → Manage contacts → Export contacts (CSV)
  - iPhone / Mac Contacts: select all → Export vCard (.vcf)
  - The emails themselves: Google Takeout → Mail (.mbox): everyone you've emailed or who emailed you

parse_file() turns any of these into rows; plan_import() matches them against the network (same email,
then same LinkedIn link, then same name) and import_people() adds the new people and fills in what the
ones already there are missing (it never overwrites what's there). LinkedIn's "Connected On" date is
logged once as a time you connected.

Pure parsing and the store only: the dialog is in venato/ui/network.py.
"""

import csv
import io
import mailbox
import re
from collections import Counter
from datetime import datetime
from email.header import decode_header, make_header
from email.utils import getaddresses, parsedate_to_datetime

from venato import store
from venato.blocks import network as net

# CSV headers (any case, extra spaces ignored) and what they mean. LinkedIn, Google, Outlook and most
# other exports use one of these.
HEADERS = {
    "name": ("name", "full name", "display name", "contact name"),
    "first": ("first name", "given name", "firstname"),
    "last": ("last name", "family name", "surname", "lastname"),
    "email": ("email address", "e-mail address", "email", "e-mail", "email 1", "e-mail 1 - value",
              "email 1 - value", "primary email", "email address 1"),
    "company": ("company", "organization name", "organization 1 - name", "organisation", "organization",
                "employer"),
    "role": ("position", "job title", "organization title", "organization 1 - title", "title", "role"),
    "linkedin": ("url", "linkedin", "linkedin url", "profile url", "linkedin profile"),
    "connected": ("connected on",),
}
JUNK_EMAIL = re.compile(r"(no-?reply|do-?not-?reply|notifications?|mailer-daemon|bounce|newsletter|"
                        r"support|info|hello|team|news|updates?)@", re.I)


class ImportError_(ValueError):
    pass


def _clean(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def linkedin_key(url):
    """A LinkedIn profile link in one form, to compare ('https://www.linkedin.com/in/sam-lee/' ->
    'linkedin.com/in/sam-lee'); None if it isn't one."""
    m = re.search(r"linkedin\.com/(in|pub)/([^/?#\s]+)", str(url or ""), re.I)
    return f"linkedin.com/{m.group(1).lower()}/{m.group(2).lower()}" if m else None


def _row(name=None, first=None, last=None, email=None, company=None, role=None, linkedin=None,
         connected=None, source=""):
    name = _clean(name) or _clean(f"{_clean(first)} {_clean(last)}")
    email = _clean(email).lower() or None
    if email and "@" not in email:
        email = None
    if not name and email:
        name = email.split("@")[0].replace(".", " ").replace("_", " ").title()
    if not name:
        return None
    return {"name": name, "email": email, "company": _clean(company) or None, "role": _clean(role) or None,
            "linkedin": f"https://www.{linkedin_key(linkedin)}" if linkedin_key(linkedin) else None,
            "connected": connected, "source": source}


def _date(text):
    """'05 Mar 2024' (LinkedIn), '2024-03-05' or '3/5/2024' -> a date, else None."""
    for fmt in ("%d %b %Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%d %B %Y"):
        try:
            return datetime.strptime(_clean(text), fmt).date()
        except ValueError:
            pass
    return None


def parse_csv(text):
    """Rows from a LinkedIn / Google / Outlook / other contacts CSV. LinkedIn's starts with a few lines of
    notes before the header: they're skipped."""
    lines = text.lstrip("﻿").splitlines()
    known = {h for hs in HEADERS.values() for h in hs}
    start = next((i for i, line in enumerate(lines[:30])
                  if sum(_clean(c).lower() in known for c in next(csv.reader([line]), [])) >= 2), None)
    if start is None:
        raise ImportError_("That file has no columns Venato knows (like First Name, Last Name, Email Address).")
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    cols = {}
    for field, names in HEADERS.items():
        for h in reader.fieldnames or []:
            if _clean(h).lower() in names and field not in cols:
                cols[field] = h
    linkedin = "connected" in cols or ("linkedin" in cols and "position" in [_clean(h).lower()
                                                                           for h in reader.fieldnames])
    rows = []
    for r in reader:
        got = {f: r.get(h) for f, h in cols.items()}
        got["connected"] = _date(got.get("connected")) if got.get("connected") else None
        row = _row(**got, source="linkedin" if linkedin else "contacts")
        if row:
            rows.append(row)
    return rows


def _vcard_value(line):
    return line.split(":", 1)[1].replace("\\,", ",").replace("\\;", ";").strip() if ":" in line else ""


def parse_vcard(text):
    """Rows from a .vcf file (iPhone, Mac, Google, Outlook contacts)."""
    rows, card = [], None
    # Unfold continued lines (a line starting with a space carries on the one before).
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        key = line.split(":", 1)[0].split(";")[0].upper()
        if key == "BEGIN":
            card = {}
        elif key == "END" and card is not None:
            n = card.get("n", "").split(";")
            row = _row(card.get("fn") or f"{n[1] if len(n) > 1 else ''} {n[0]}", email=card.get("email"),
                       company=card.get("org", "").split(";")[0], role=card.get("title"),
                       linkedin=card.get("linkedin"), source="contacts")
            if row:
                rows.append(row)
            card = None
        elif card is not None:
            value = _vcard_value(line)
            if key == "FN":
                card["fn"] = value
            elif key == "N":
                card["n"] = value
            elif key == "EMAIL" and "email" not in card:
                card["email"] = value
            elif key == "ORG":
                card["org"] = value
            elif key == "TITLE":
                card["title"] = value
            elif (key == "URL" or key.endswith(".URL") or "LINKEDIN" in key) and linkedin_key(value):
                card["linkedin"] = value
    return rows


def _header(msg, name):
    try:
        return str(make_header(decode_header(msg.get(name) or "")))
    except Exception:
        return msg.get(name) or ""


def parse_mbox(path):
    """Rows from a mailbox file (Google Takeout's Mail .mbox): everyone in the From / To / Cc of the emails,
    with how many emails and the last one's date. The address on the most emails is taken to be the user's
    own and left out, as are no-reply and newsletter addresses."""
    seen, names, last = Counter(), {}, {}
    for msg in mailbox.mbox(path):
        try:
            when = parsedate_to_datetime(msg.get("Date")).date() if msg.get("Date") else None
        except (TypeError, ValueError):
            when = None
        people = getaddresses([_header(msg, h) for h in ("From", "To", "Cc")])
        for name, addr in people:
            addr = addr.strip().lower()
            if "@" not in addr:
                continue
            seen[addr] += 1
            if _clean(name) and "@" not in name:
                names.setdefault(addr, _clean(name).strip("'\""))
            if when and (addr not in last or when > last[addr]):
                last[addr] = when
    if not seen:
        raise ImportError_("No emails found in that file.")
    me = seen.most_common(1)[0][0]
    rows = []
    for addr, count in seen.most_common():
        if addr == me or JUNK_EMAIL.search(addr):
            continue
        row = _row(names.get(addr), email=addr, source="email")
        if row:
            row["emails"], row["last_email"] = count, last.get(addr)
            rows.append(row)
    return rows


def parse_file(name, data):
    """Rows from an uploaded file's name and bytes (.csv, .vcf or .mbox)."""
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "mbox":
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "mail.mbox"
            path.write_bytes(data)
            return parse_mbox(str(path))
    text = data.decode("utf-8-sig", errors="replace")
    if ext == "vcf" or text.lstrip().upper().startswith("BEGIN:VCARD"):
        return parse_vcard(text)
    return parse_csv(text)


# ---------------------------------------------------------------------------
# Matching and importing
# ---------------------------------------------------------------------------

def _match(row, people):
    """The person already in the network a row is: same email, then same LinkedIn link, then same name."""
    if row["email"]:
        hit = next((p for p in people if (p.get("email") or "").lower() == row["email"]), None)
        if hit:
            return hit
    key = linkedin_key(row["linkedin"])
    if key:
        hit = next((p for p in people if linkedin_key(p.get("linkedin")) == key), None)
        if hit:
            return hit
    same = [p for p in people if p["name"].strip().lower() == row["name"].lower()]
    return same[0] if len(same) == 1 else None


def _fills(row, p):
    """What a row would fill in on someone already there (only blanks: nothing is overwritten)."""
    out = {}
    for field, col in (("email", "email"), ("linkedin", "linkedin"), ("role", "role"), ("company", "works_for")):
        if row.get(field) and not p.get(col):
            out[col] = row[field]
    return out


def plan_import(rows):
    """What importing would do: {"new": [rows], "update": [(person, {field: value})], "same": count}.
    Rows that are the same person (same email or link) count once."""
    people = net.net_people()
    plan, seen = {"new": [], "update": [], "same": 0}, []
    for row in rows:
        if _match(row, seen):
            continue                                        # a repeat in the file itself
        seen.append({**row, "works_for": row["company"]})
        p = _match(row, people)
        if p is None:
            plan["new"].append(row)
        elif fills := _fills(row, p):
            plan["update"].append((p, fills))
        else:
            plan["same"] += 1
    return plan


def import_people(rows, group_id=None):
    """Add the new people (in `group_id`) and fill in the blanks of the ones already there. LinkedIn's
    "Connected On" and an email file's last email are logged once each as a time you connected.
    Returns (added, updated)."""
    plan = plan_import(rows)
    for row in plan["new"]:
        p = net.add_person(row["name"], works_for=row["company"], group_id=group_id, email=row["email"],
                           linkedin=row["linkedin"], role=row["role"])
        _log_first_contact(p["id"], row)
    for p, fills in plan["update"]:
        works_for = fills.pop("works_for", None)
        net.update_person(p["id"], works_for=works_for, **fills)
    return len(plan["new"]), len(plan["update"])


def _log_first_contact(person_id, row):
    if row.get("connected"):
        net.add_interaction(person_id, "Connected on LinkedIn", row["connected"])
    elif row.get("last_email"):
        n = row.get("emails") or 0
        net.add_interaction(person_id, f"Last email ({n} email{'s' if n != 1 else ''} in all)", row["last_email"])
