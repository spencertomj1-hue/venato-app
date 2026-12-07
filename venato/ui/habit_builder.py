"""
The Habit builder page: "Add a habit" and "Taking a break?" first (so they come first for keyboards and on
phones), then each habit with who it makes you, its cue, its small version and the goal it moves; one kind
nudge with what to do about it; a "Mark as done" button. Then the weekly check (it acts), archived habits and
an optional partner code. Home's tile lists today's habits with a done button each.
"""

from datetime import timedelta

import streamlit as st

from venato import store
from venato.blocks import habit_builder as hb
from venato.ui import kit

HOW_OFTEN = {7: "Every day", 5: "5 times a week", 3: "3 times a week", 1: "Once a week"}
CAPTION = ("Keep each habit small and tie it to something you already do. "
           "Missed a day? That's normal. Today is a fresh go.")


def _flash(text):
    st.session_state["hb_flash"] = text


def _show_flash():
    text = st.session_state.pop("hb_flash", None)
    if text:
        st.success(text, icon=":material/check:")


def _done_button(r, key, label=None):
    """Done today: a calm button that says what it does, and how to undo (not colour alone)."""
    done = r["status"]["done_today"]
    text = label or ("Done today (tap to undo)" if done else "Mark as done")
    if st.button(text, key=key, type="secondary" if done else "primary",
                 icon=":material/undo:" if done else ":material/check:",
                 help=f"{r['name']}: " + ("undo today's tick" if done else "mark today as done")):
        hb.tick(r["id"], done=not done)
        st.rerun()


def _suggestion_buttons(r):
    s, hid = r["status"], r["id"]
    kind = s["kind"]
    cols = st.columns(2) if kind in ("shrink", "grow", "goal_ended", "stale_start") else None
    if kind == "shrink":
        if cols[0].button("Try it for a week", key=f"hb_small_{hid}"):
            hb.start_small_week(hid)
            _flash("Small-version week started. For the next 7 days, the small version counts as done.")
            st.rerun()
    elif kind == "grow":
        with cols[0].popover("Set a bigger step"):
            _grow_form(r, "hb_grow_pop")
    elif kind == "goal_ended":
        if cols[0].button("Set the next goal", key=f"hb_goal_next_{hid}"):
            st.session_state["page"] = "Goals"
            st.rerun()
    elif kind == "stale_start":
        if cols[0].button("Let it go", key=f"hb_letgo_{hid}"):
            hb.archive(hid)
            _flash(f"{r['name']} archived. You can bring it back from Archived habits.")
            st.rerun()
    if cols and kind != "stale_start":
        if cols[1].button("Not now", key=f"hb_snooze_{hid}", type="tertiary"):
            _flash(hb.snooze(hid))
            st.rerun()


def _grow_form(r, prefix):
    with st.form(f"{prefix}_{r['id']}", border=False):
        name = st.text_input("What's a slightly bigger version?", r["name"], max_chars=60,
                             help="Its history and goal links stay. For example: Read 10 pages → Read 15 pages")
        if st.form_submit_button("Save", type="primary"):
            try:
                hb.grow_habit(r["id"], name)
                _flash(f"Next step set: {name.strip()}.")
                st.rerun()
            except ValueError as e:
                st.warning(str(e))


def _when(plan):
    """The cue without the habit's own name (the card's title already says it): 'after my morning coffee
    (07:30, kitchen table)' or '18:00, uni gym'."""
    where = ", ".join(x for x in ((plan.get("at_time") or "").strip(), (plan.get("place") or "").strip()) if x)
    after = (plan.get("after") or "").strip().rstrip(".")
    if after:
        return f"after {after}" + (f" ({where})" if where else "")
    return where


def _habit_card(r):
    s = r["status"]
    with kit.card(r["name"], stretch=False):
        if r["who"]:
            st.markdown(f"*{kit.md(r['who'])}*")
        when = _when(r["plan"])
        if when:
            st.markdown(f":material/schedule: When: {kit.md(when)}")
        if r["plan"]["tiny"]:
            st.markdown(f":material/bolt: Small version: {kit.md(r['plan']['tiny'])}")
        if r["plan"]["setup"]:
            st.markdown(f":material/home: Make it easy: {kit.md(r['plan']['setup'])}")
        for g in r["goals"]:
            unit = f" {g['unit']}" if g["unit"] else ""
            life = f" ({g['life_goal']})" if g["life_goal"] else ""
            st.markdown(f":material/flag: Moves **{kit.md(g['title'])}**{kit.md(life)}: "
                        f"{g['value']:g} of {g['target']:g}{kit.md(unit)}")
        bits = [f"Done {s['reps']} time{'s' if s['reps'] != 1 else ''}"]
        if s["comebacks"]:
            bits.append(f"picked back up {s['comebacks']} time{'s' if s['comebacks'] != 1 else ''}")
        bits.append(HOW_OFTEN.get(r["per_week"] or 7, f"{r['per_week']} times a week").lower())
        bits.append("done today" if s["done_today"] else "not yet today")
        st.caption(" · ".join(bits))
        if r["nudge"]:
            st.info(r["nudge"], icon=":material/favorite:")
            _suggestion_buttons(r)
        _done_button(r, f"hb_tick_{r['id']}")
        with st.expander("Edit the plan"):
            _plan_form(r)


def _plan_form(r):
    p = r["plan"]
    with st.form(f"hb_plan_{r['id']}", border=False):
        who = st.text_input("I'm someone who…", p["who"], max_chars=hb.LIMIT, help="For example: reads every day")
        after = st.text_input("After… (something you already do)", p["after"], max_chars=hb.LIMIT,
                              help="For example: my morning coffee")
        a, b = st.columns(2)
        at_time = a.text_input("When", p["at_time"], max_chars=hb.LIMIT, help="For example: 07:30 or after lunch")
        place = b.text_input("Where", p["place"], max_chars=hb.LIMIT, help="For example: kitchen table")
        tiny = st.text_input("Small version (2 minutes or less)", p["tiny"], max_chars=hb.LIMIT,
                             help="For example: read one page")
        setup = st.text_input("One change that makes it easier", p["setup"], max_chars=hb.LIMIT,
                              help="For example: book on the pillow")
        if st.form_submit_button("Save", type="primary"):
            hb.save_plan(r["id"], who=who, after=after, at_time=at_time, place=place, tiny=tiny, setup=setup)
            _flash("Saved.")
            st.rerun()
    free = [g for g in store.goals_open() if g.get("habit_id") is None
            and not g.get("category_id") and not g.get("milestone")]
    if free:
        pick = st.selectbox("Count its ticks toward a goal", [None] + [g["id"] for g in free],
                            format_func=lambda i: "Choose a goal" if i is None else next(g["title"] for g in free if g["id"] == i),
                            key=f"hb_goal_{r['id']}")
        if pick and st.button("Link", key=f"hb_link_{r['id']}"):
            hb.link_goal(pick, r["id"])
            st.rerun()
    if st.button("Archive this habit", key=f"hb_archive_{r['id']}", type="tertiary", icon=":material/archive:"):
        hb.archive(r["id"])
        _flash(f"{r['name']} archived. It stays on your Daily Log; bring it back from Archived habits.")
        st.rerun()


def _new_habit(count):
    with st.expander("Add a habit", icon=":material/add:", expanded=count == 0):
        st.caption("Start smaller than feels necessary. You can grow it once it's easy.")
        if count + 1 >= hb.MANY_HABITS:
            st.warning(f"You have {count} habits. Lots at once makes each one harder. Add anyway, or make one "
                       "of them smaller first.", icon=":material/info:")
        with st.form("hb_new", border=False, clear_on_submit=True):
            name = st.text_input("Habit", max_chars=60, help="For example: Read 10 pages")
            tiny = st.text_input("Small version (2 minutes or less)", max_chars=hb.LIMIT,
                                 help="For example: read one page")
            per_week = st.radio("How often", list(HOW_OFTEN), index=2, format_func=HOW_OFTEN.get)
            st.markdown("**Make it stick** (optional)")
            who = st.text_input("I'm someone who…", max_chars=hb.LIMIT, help="For example: reads every day")
            after = st.text_input("After… (something you already do)", max_chars=hb.LIMIT,
                                  help="For example: my morning coffee")
            if st.form_submit_button("Add habit", type="primary", icon=":material/add:"):
                try:
                    hb.add_habit(name, None if per_week == 7 else per_week, who=who, after=after, tiny=tiny)
                    _flash(f"Added {name.strip()}. Start tiny.")
                    st.rerun()
                except ValueError as e:
                    st.warning(str(e))


def _pause_box():
    today = store.local_today()
    now = hb.current_pause(today)
    if now:
        st.info(f"Paused until {store.fmt_day(now[1])}. Nothing counts as missed while paused.",
                icon=":material/pause_circle:")
        if st.button("End the pause now", key="hb_unpause"):
            hb.end_pause(today)
            _flash("Welcome back. Habits are on again.")
            st.rerun()
        return
    with st.expander("Taking a break? Pause habits", icon=":material/pause_circle:"):
        st.caption("For exams, illness or a holiday. No nudges, and those days never count as missed.")
        until = st.date_input("Pause until", today + timedelta(days=7), min_value=today, format="DD/MM/YYYY",
                              key="hb_pause_until")
        if st.button("Pause", key="hb_pause"):
            hb.pause(until, today)
            _flash(f"Paused until {store.fmt_day(until)}. Nothing counts as missed while paused.")
            st.rerun()


def _weekly_check(rows):
    week = store.week_start_of(store.local_today()) - timedelta(weeks=1)
    with kit.card("Weekly check", f"Week of {store.fmt_day(week)}: what should each habit do next?",
                  stretch=False):
        done = hb.checks(week)
        for r in rows:
            prev = done.get(r["id"])
            choice = st.radio(r["name"], list(hb.CHOICES), index=list(hb.CHOICES).index(prev) if prev else None,
                              format_func=hb.CHOICES.get, key=f"hb_check_{r['id']}")
            if choice and choice != prev:
                _flash(hb.set_check(r["id"], week, choice))
                st.rerun()
            if prev == "grow":
                _grow_form(r, "hb_grow_check")


def _archived():
    rows = hb.overview(archived=True)
    if not rows:
        return
    with st.expander(f"Archived habits ({len(rows)})", icon=":material/archive:"):
        for r in rows:
            a, b = st.columns([3, 1], vertical_alignment="center")
            a.markdown(f"**{kit.md(r['name'])}** · done {r['status']['reps']} times")
            if b.button("Bring back", key=f"hb_restore_{r['id']}"):
                hb.archive(r["id"], False)
                _flash(f"{r['name']} is back.")
                st.rerun()


def _partner():
    with st.expander("Accountability partner (optional)", icon=":material/group:"):
        summary = hb.week_summary()
        if summary.get("paused"):
            st.caption("Last week was paused, so there's nothing to share.")
        else:
            st.caption(f"Your friend will see: {summary['done']} of {summary['planned']} habit days last week. "
                       "Nothing else. Codes stay on this computer until you share one.")
            st.code(hb.share_code(summary), language=None)
        for p in hb.partners():
            a, b = st.columns([3, 1], vertical_alignment="center")
            a.markdown(f"**{kit.md(p['name'])}**: {p['done']} of {p['planned']} "
                       f"(week of {store.fmt_day(p['week_start'])})")
            if b.button("Remove", key=f"hb_rm_{p['id']}", help=f"Remove {p['name']}"):
                hb.remove_partner(p["id"])
                st.rerun()
        with st.form("hb_partner", border=False, clear_on_submit=True):
            name = st.text_input("Their name", max_chars=60)
            code = st.text_input("Their code", help="It looks like HB1-20261130-12-14")
            if st.form_submit_button("Add"):
                try:
                    hb.add_partner(name, code)
                    st.rerun()
                except ValueError as e:
                    st.warning(str(e))


def _settings():
    with st.expander("Reminders", icon=":material/notifications:"):
        on = st.toggle("Show habit reminders in Needs you on Home", hb.reminders_on(), key="hb_needs_on",
                       help="At most one habit line, next to deadlines. Turn off if it feels like pressure.")
        if on != hb.reminders_on():
            hb.set_reminders(on)
            st.rerun()


def render_page():
    st.title("Habit builder", anchor=False)
    st.caption(CAPTION)
    _show_flash()
    rows = hb.overview()
    top_a, top_b = st.columns(2, gap="medium")
    with top_a:
        _new_habit(len(rows))
    with top_b:
        _pause_box()
    if not rows:
        st.info("No habits yet. Add your first one above.", icon=":material/lightbulb:")
    left, right = st.columns([3, 2], gap="medium")
    with left:
        for r in rows:
            _habit_card(r)
    with right:
        if rows:
            _weekly_check(rows)
        _archived()
        _partner()
        _settings()


def render_home():
    rows = hb.overview()
    if not rows:
        st.caption("No habits yet. Open Habit builder to add one.")
        return
    for r in rows:
        a, b = st.columns([3, 2], vertical_alignment="center")
        state = "Done today" if r["status"]["done_today"] else (r["nudge"] or r["cue"] or "Not yet today")
        a.markdown(f"**{kit.md(r['name'])}**  \n<span style='opacity:.75;font-size:.85rem'>{kit.md(state)}</span>",
                   unsafe_allow_html=True)
        with b:
            done = r["status"]["done_today"]
            _done_button(r, f"hb_home_tick_{r['id']}", label=f"Undo {r['name']}" if done else f"Mark {r['name']} done")
