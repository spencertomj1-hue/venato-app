"""
Network page: a web of the people the user knows (network_component.js/.css),
as a tree: You -> groups -> sub-groups -> people, with lines across it between
people who know each other.

Most people get added by telling Claude about them. Here, "Add someone" /
"Add group" add things by hand, and the Edit buttons on the cards in the web
open a dialog to change or remove a person or a group.
"""

from pathlib import Path

import streamlit as st

from venato import regional
from venato import store
from venato import undo
from venato.blocks import network as net

HERE = Path(__file__).parent
PAGE = "Network"

_network_component = st.components.v2.component(
    "venato_network",
    html='<div class="nw-root"></div>',
    css=(HERE / "components" / "network_component.css").read_text(encoding="utf-8"),
    js=(HERE / "components" / "network_component.js").read_text(encoding="utf-8"),
)


def _on_edit():
    """A card's Edit / Add button: remember which dialog to open on this run."""
    st.session_state["net_edit"] = st.session_state["network"]["edit"]


def _group_picker(label, key, current=None, exclude=None, none_label="No group"):
    """Selectbox of groups shown as "Northfield › Physics Society"; returns a group id or None."""
    groups = net.net_groups()
    if exclude:
        groups = [g for g in groups if g["id"] not in exclude]
    options = [None] + [g["id"] for g in groups]
    names = {g["id"]: net.group_path(g["id"], net.net_groups()) for g in groups}
    return st.selectbox(label, options, index=options.index(current) if current in options else 0,
                        format_func=lambda gid: names.get(gid, none_label), key=key)


def _below(group_id):
    """A group and all its sub-groups (it can't be moved inside any of them)."""
    groups = net.net_groups()
    out, todo = {group_id}, [group_id]
    while todo:
        kids = [g["id"] for g in groups if g["parent_id"] in todo]
        todo = [k for k in kids if k not in out]
        out.update(todo)
    return out


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

def _person_form(key, p=None, group=None):
    """Name, works for, role, email, LinkedIn, group, description. Returns ((name, description, works_for,
    group), contact details), or None until a name is given."""
    a, b = st.columns(2)
    name = a.text_input("Name", p["name"] if p else "", key=f"{key}_name")
    works_for = b.text_input("Works for", (p["works_for"] or "") if p else "", key=f"{key}_works",
                             placeholder="Company, university, team…")
    a, b, c = st.columns(3)
    contact = {
        "role": a.text_input("Role", (p.get("role") or "") if p else "", key=f"{key}_role", placeholder="e.g. Analyst"),
        "email": b.text_input("Email", (p.get("email") or "") if p else "", key=f"{key}_email"),
        "linkedin": c.text_input("LinkedIn", (p.get("linkedin") or "") if p else "", key=f"{key}_li",
                                 placeholder="linkedin.com/in/…"),
    }
    gid = _group_picker("Group", f"{key}_group", p["group_id"] if p else group)
    description = st.text_area("Description", (p["description"] or "") if p else "", key=f"{key}_desc",
                               placeholder="Who they are, how you know them…", height=80)
    return ((name, description, works_for, gid), contact) if name.strip() else None


@st.dialog("Add someone")
def _new_person_dialog(group=None):
    values = _person_form("net_new", group=group)
    if st.button("Add", type="primary"):
        if not values:
            st.error("Give them a name.")
        else:
            net.add_person(*values[0], **values[1])
            st.rerun()


IMPORT_HELP = """**Where to get the file**
- **LinkedIn:** linkedin.com → Me → Settings & Privacy → Data privacy → *Get a copy of your data* → tick
  **Connections** → Request archive. LinkedIn emails you a link (usually within minutes); upload the
  **Connections.csv** inside. LinkedIn only includes a connection's email if they allow it.
- **Gmail:** contacts.google.com → Export → *Google CSV*.
- **Outlook:** outlook.com → People → Manage contacts → *Export contacts* (CSV).
- **iPhone / Mac:** Contacts → select all → File → Export → *Export vCard* (.vcf).
- **Everyone you've emailed:** takeout.google.com → only **Mail** → the **.mbox** file (big inboxes take a while)."""


@st.dialog("Import people", width="large")
def _import_dialog():
    """LinkedIn connections and email contacts into the network (network_import.py)."""
    from venato.blocks import network_import as imp
    st.caption("Bring in the people you're connected with on LinkedIn and the people in your email, with their "
               "email address, company, role and LinkedIn link. Someone already in your network is matched (same "
               "email, LinkedIn link or name) and only gets what's missing filled in; nothing is overwritten.")
    with st.expander("Where to get the file", icon=":material/help:"):
        st.markdown(IMPORT_HELP)
    files = st.file_uploader("LinkedIn Connections.csv, a contacts .csv / .vcf, or a mail .mbox",
                             type=["csv", "vcf", "mbox"], accept_multiple_files=True, key="net_imp_files")
    if not files:
        return
    rows, problems = [], []
    for f in files:
        try:
            rows += imp.parse_file(f.name, f.getvalue())
        except imp.ImportError_ as e:
            problems.append(f"{f.name}: {e}")
    for p in problems:
        st.error(p, icon=":material/error:")
    if not rows:
        return
    plan = imp.plan_import(rows)
    st.markdown(f"**{len(plan['new'])} new**, {len(plan['update'])} to fill in, {plan['same']} already up to date.")
    if plan["new"]:
        st.dataframe([{"Name": r["name"], "Email": r["email"] or "", "Company": r["company"] or "",
                       "Role": r["role"] or ""} for r in plan["new"]],
                     hide_index=True, width="stretch", height=min(300, 38 + 35 * len(plan["new"])))
    if plan["update"]:
        with st.expander(f"Filled in for {len(plan['update'])} already in your network"):
            for person, fills in plan["update"]:
                st.markdown(f"- **{person['name']}**: " + ", ".join(f"{k.replace('works_for', 'works for')} "
                                                                    f"{v}" for k, v in fills.items()))
    if not plan["new"] and not plan["update"]:
        st.caption("Nothing to add.")
        return
    gid = _group_picker("Put the new people in", "net_imp_group",
                        net.find_net_group("Work") if any(r["source"] == "linkedin" for r in plan["new"]) else None)
    if st.button("Import", type="primary", icon=":material/download:", key="net_imp_go"):
        undo.checkpoint("Imported people into the network")
        added, updated = imp.import_people(rows, gid)
        st.session_state.pop("net_imp_files", None)
        st.toast(f"Added {added} and filled in {updated}.", icon=":material/check_circle:")
        st.rerun()


@st.dialog("Edit person", width="medium")
def _person_dialog(person_id):
    p = net.get_person(person_id)
    if not p:
        st.caption("This person has been removed.")
        return
    values = _person_form(f"net_edit_{person_id}", p)
    if st.button("Save", type="primary"):
        if not values:
            st.error("They need a name.")
        else:
            net.update_person(person_id, *values[0], **values[1])
            st.rerun()

    st.markdown("**Connections**")
    links = net.connections_of(person_id)
    if not links:
        st.caption("None yet.")
    for other, reason in links:
        left, right = st.columns([6, 1], vertical_alignment="center")
        left.markdown(other["name"] + (f" · :gray[{reason}]" if reason else ""))
        if right.button("", icon=":material/link_off:", key=f"net_unlink_{other['id']}", help="Remove this connection"):
            undo.checkpoint(f"Disconnected {p['name']} and {other['name']}")
            net.unlink_people(person_id, other["id"])
            st.rerun(scope="fragment")
    others = [o for o in net.net_people() if o["id"] != person_id and o["id"] not in {x["id"] for x, _ in links}]
    if others:
        a, b, c = st.columns([3, 4, 2], vertical_alignment="bottom")
        names = {o["id"]: o["name"] for o in others}
        other = a.selectbox("Connect to", list(names), format_func=names.get, key=f"net_link_to_{person_id}")
        reason = b.text_input("How they know each other", key=f"net_link_why_{person_id}", placeholder="e.g. Work together")
        if c.button("Connect", icon=":material/link:", key=f"net_link_{person_id}"):
            net.link_people(person_id, other, reason)
            st.rerun(scope="fragment")

    st.markdown("**Times you've met or spoken**")
    with st.form(f"net_meet_{person_id}", clear_on_submit=True, border=False):
        a, b, c = st.columns([2, 5, 2], vertical_alignment="bottom")
        when = a.date_input("When", value=store.local_today(), format=regional.input_format())
        note = b.text_input("What happened", placeholder="e.g. Coffee; talked about her thesis")
        if c.form_submit_button("Add", icon=":material/add:") and note.strip():
            net.add_interaction(person_id, note, when)
            st.rerun(scope="fragment")
    history = net.interactions_of(person_id)
    if not history:
        st.caption("Nothing logged yet." + (" You can also tell Venato, e.g. \"had coffee with them today\"."
                                            if store.ai_enabled() else ""))
    for item in history:
        left, right = st.columns([6, 1], vertical_alignment="center")
        d = store._as_date(item["date"])
        left.markdown(f"**{regional.day_month(d, year=True)}** · {item['note']}")
        if right.button("", icon=":material/delete:", key=f"net_meet_del_{item['id']}", help="Remove this"):
            undo.checkpoint(f"Removed '{item['note']}' from {p['name']}'s history")
            net.delete_interaction(item["id"])
            st.rerun(scope="fragment")

    st.divider()
    if st.button(f"Remove {p['name']} from the network", icon=":material/delete:", key=f"net_del_go_{person_id}"):
        undo.checkpoint(f"Removed {p['name']} from the network")
        net.delete_person(person_id)
        st.rerun()


def _group_form(key, g=None, parent=None):
    a, b = st.columns([3, 1])
    name = a.text_input("Group name", g["name"] if g else "", key=f"{key}_name", placeholder="e.g. Northfield, Physics Society")
    start = g["colour"] if g else next((x["colour"] for x in net.net_groups() if x["id"] == parent), "#8B8D98")
    colour = b.color_picker("Colour", start, key=f"{key}_colour")
    inside = _group_picker("Inside", f"{key}_parent", g["parent_id"] if g else parent,
                           exclude=_below(g["id"]) if g else None, none_label="Nothing (a top-level group)")
    return name.strip(), colour, inside


@st.dialog("Add group")
def _new_group_dialog(parent=None):
    name, colour, inside = _group_form("net_newg", parent=parent)
    if st.button("Add", type="primary"):
        if not name:
            st.error("Give the group a name.")
        elif net.find_net_group(name):
            st.error(f"There's already a group called {name}.")
        else:
            net.add_net_group(name, colour, inside)
            st.rerun()


@st.dialog("Edit group")
def _group_dialog(group_id):
    g = next((x for x in net.net_groups() if x["id"] == group_id), None)
    if not g:
        st.caption("This group has been removed.")
        return
    name, colour, inside = _group_form(f"net_editg_{group_id}", g)
    if st.button("Save", type="primary"):
        clash = net.find_net_group(name)
        if not name:
            st.error("The group needs a name.")
        elif clash and clash != group_id:
            st.error(f"There's already a group called {name}.")
        else:
            net.update_net_group(group_id, name, colour, inside)
            st.rerun()
    st.divider()
    up = net.group_path(g["parent_id"]) if g["parent_id"] else "no group"
    if st.button(f"Delete {g['name']}", icon=":material/delete:", key=f"net_delg_go_{group_id}",
                 help=f"Its people and sub-groups move to {up}."):
        undo.checkpoint(f"Deleted the group {g['name']}")
        net.delete_net_group(group_id)
        st.rerun()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def render_page():
    head, add_person, add_group, import_ = st.columns([4, 1, 1, 1], vertical_alignment="bottom")
    head.header("Network", anchor=False)
    if add_person.button("Add someone", icon=":material/person_add:", width="stretch"):
        _new_person_dialog()
    if add_group.button("Add group", icon=":material/workspaces:", width="stretch"):
        _new_group_dialog()
    if import_.button("Import", icon=":material/download:", width="stretch", key="net_import",
                      help="From LinkedIn or your email"):
        _import_dialog()
    st.caption("Add people and groups with the buttons above"
               + (", or tell Venato (\"add Physics Society inside Northfield\", \"Sam is in Physics Society and knows Alex\")"
                  if store.ai_enabled() else "")
               + ". Click a circle for its details and an Edit button; drag to move around, scroll to zoom.")

    data = {
        "people": [{"id": p["id"], "name": p["name"], "description": p["description"],
                    "worksFor": p["works_for"], "groupId": p["group_id"], "role": p["role"],
                    "email": p["email"], "linkedin": p["linkedin"],
                    "recent": net.interactions_of(p["id"], limit=3)} for p in net.net_people()],
        "today": store.local_today().isoformat(),
        "ai": store.ai_enabled(),
        "links": net.net_links(),
        "groups": net.net_groups(),
    }
    _network_component(data=data, key="network", on_edit_change=_on_edit)

    # A card button was pressed: open its dialog (once; the dialog's own reruns keep it open).
    edit = st.session_state.pop("net_edit", None)
    if edit:
        kind = edit.get("kind")
        if kind == "person":
            _person_dialog(edit["id"])
        elif kind == "group":
            _group_dialog(edit["id"])
        elif kind == "new_person":
            _new_person_dialog(edit.get("group"))
        elif kind == "new_group":
            _new_group_dialog(edit.get("parent"))


@st.dialog("Who was the meeting with?")
def meeting_dialog(meeting):
    """A Meetings block or event marked done whose title names nobody in the network: pick who it was
    with (or add them), and it's logged on their Network card."""
    people = net.net_people()
    names = {p["id"]: p["name"] for p in people}
    st.markdown(f"**{meeting.get('label') or 'Meeting'}**")
    k = f"mw_{meeting['id']}"
    picked = st.multiselect("People", list(names), key=f"{k}_p", format_func=names.get,
                            placeholder="Pick from your network")
    new = st.text_input("Someone new", key=f"{k}_n", placeholder="Their name (add more with commas)")
    save, skip = st.columns(2)
    if save.button("Log it", type="primary", icon=":material/check:", key=f"{k}_s", width="stretch"):
        ids = list(picked) + [net.add_person(n)["id"] for n in new.split(",") if n.strip()]
        if not ids:
            st.error("Pick someone, or add them.")
            return
        net.log_meeting(meeting["id"], meeting["date"], meeting.get("label"), ids)
        st.rerun()
    if skip.button("Don't log it", key=f"{k}_x", width="stretch"):
        st.rerun()


# ---------------------------------------------------------------------------------------------- Home tile

SEEN_DAYS = 60      # a person not seen for this long is drawn hollow


def spider_svg(data, t, today):
    """Home's Network tile: a spider diagram of biggest_network()'s data. The group sits in the middle with a
    spoke to each person; dashed lines join people who know each other; a hollow dot is someone not seen in
    SEEN_DAYS days. `t` is appearance.tokens(). It scales to whatever box it's put in."""
    from datetime import date
    from html import escape
    import math

    W, H = 320, 200
    cx, cy = W / 2, H / 2
    colour = (data["group"] or {}).get("colour") or t["accent"]
    people = data["people"]
    n = len(people)
    rx, ry = W / 2 - 62, H / 2 - 26
    spot = {}
    for i, p in enumerate(people):
        a = -math.pi / 2 + 2 * math.pi * i / n
        spot[p["id"]] = (cx + rx * math.cos(a), cy + ry * math.sin(a), math.cos(a), math.sin(a))
    parts = []
    for a, b in data["links"]:
        (x1, y1, *_), (x2, y2, *_) = spot[a], spot[b]
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{t["muted"]}" '
                     f'stroke-opacity="0.45" stroke-width="1" stroke-dasharray="3 3"/>')
    for p in people:
        x, y, *_ = spot[p["id"]]
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="{colour}" '
                     f'stroke-opacity="0.55" stroke-width="1.5"/>')
    for p in people:
        x, y, c, s = spot[p["id"]]
        days = (today - date.fromisoformat(p["last"])).days if p["last"] else None
        fresh = days is not None and days <= SEEN_DAYS
        when = ("seen today" if days == 0 else f"last seen {days} day{'s' if days != 1 else ''} ago") \
            if days is not None else "not seen yet"
        name = p["name"] if len(p["name"]) <= 14 else p["name"][:13] + "…"
        anchor = "middle" if abs(c) < 0.3 else ("start" if c > 0 else "end")
        lx, ly = x + 9 * c, y + 9 * s + (4 if abs(c) >= 0.3 else (12 if s > 0 else -6))
        parts.append(
            f'<g><title>{escape(p["name"])}: {when}</title>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{colour if fresh else t["card"]}" '
            f'stroke="{colour}" stroke-width="2"/>'
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="11" fill="{t["ink"]}">'
            f'{escape(name)}</text></g>')
    label = data["group"]["name"] if data["group"] else "You"
    label = label if len(label) <= 12 else label[:11] + "…"
    more = data["total"] - n
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="17" fill="{colour}"/>'
                 f'<text x="{cx}" y="{cy + 31}" text-anchor="middle" font-size="11.5" font-weight="600" '
                 f'fill="{t["ink"]}">{escape(label)}</text>')
    if more > 0:
        parts.append(f'<text x="{W - 4}" y="{H - 4}" text-anchor="end" font-size="10.5" fill="{t["muted"]}">'
                     f'+{more} more</text>')
    who = ", ".join(p["name"] for p in people)
    return (f'<svg class="vn-spider-svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet" role="img" '
            f'aria-label="{escape(label)}: {escape(who)}" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>')


def render_home():
    """Home's Network widget: the spider diagram of the biggest group (see spider_svg)."""
    from venato.ui import appearance, kit
    kit.subhead("Network")
    data = net.biggest_network()
    if not data:
        st.caption("No one here yet. Tell Claude about someone, or add them on the Network page.")
        return
    st.html(f"""<style>
      .st-key-hwc_network [data-testid="stElementContainer"]:has(.vn-spider) {{ flex: 1 1 0; min-height: 96px; }}
      .st-key-hwc_network [data-testid="stHtml"]:has(.vn-spider), .vn-spider {{ height: 100%; }}
      .vn-spider {{ min-height: 96px; container-type: size; }}
      .vn-spider-svg {{ display: block; width: 100%; height: 100%; }}
      /* a Small tile: names would be unreadably tiny, so the dots alone (point at one for its name) */
      @container (max-height: 150px) {{ .vn-spider-svg text {{ display: none; }} }}
      @media (max-width: 1000px) {{ .vn-spider {{ height: 200px; }} }}
    </style><div class="vn-spider">{spider_svg(data, appearance.tokens(), store.local_today())}</div>""")
