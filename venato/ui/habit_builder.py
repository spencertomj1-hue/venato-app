"""
The Habit builder page: each habit with who it makes you, its cue, its two-minute version and the goal it
moves; a tick for today; a kind nudge when it slips. Then a new habit, the weekly check and a partner code.
Home's tile lists today's habits with a tick each.
"""

from datetime import timedelta

import streamlit as st

from venato import store
from venato.blocks import habit_builder as hb
from venato.ui import kit

GREEN = "#15803D"


def _tick_button(r, key):
    done = r["status"]["done_today"]
    if st.button("Done today" if done else "Tick today", key=key, type="secondary" if done else "primary",
                 icon=":material/check_circle:" if done else ":material/radio_button_unchecked:"):
        hb.tick(r["id"], done=not done)
        st.rerun()


def _habit_card(r):
    s = r["status"]
    with kit.card(r["name"], stretch=False):
        if r["who"]:
            st.markdown(f"*{kit.md(r['who'])}*")
        if r["cue"]:
            st.markdown(f":material/schedule: {kit.md(r['cue'])}")
        if r["plan"]["tiny"]:
            st.markdown(f":material/bolt: Small version: {kit.md(r['plan']['tiny'])}")
        if r["plan"]["setup"]:
            st.markdown(f":material/home: Make it easy: {kit.md(r['plan']['setup'])}")
        for g in r["goals"]:
            unit = f" {g['unit']}" if g["unit"] else ""
            life = f" ({g['life_goal']})" if g["life_goal"] else ""
            st.markdown(f":material/flag: Moves **{kit.md(g['title'])}**{kit.md(life)}: "
                        f"{g['value']:g} of {g['target']:g}{kit.md(unit)}")
        st.caption(f"Done {s['reps']} time{'s' if s['reps'] != 1 else ''}"
                   + (f" · {s['comebacks']} comeback{'s' if s['comebacks'] != 1 else ''}" if s["comebacks"] else "")
                   + (f" · {r['per_week']} a week" if r["per_week"] else " · every day"))
        if r["nudge"]:
            st.info(r["nudge"], icon=":material/favorite:")
        _tick_button(r, f"hb_tick_{r['id']}")
        with st.expander("Edit the plan"):
            _plan_form(r)


def _plan_form(r):
    p = r["plan"]
    others = [n for _, n in store.get_habits() if n != r["name"]]
    with st.form(f"hb_plan_{r['id']}", border=False):
        who = st.text_input("I'm someone who…", p["who"], max_chars=hb.LIMIT, placeholder="reads every day")
        after = st.text_input("After… (something you already do)", p["after"], max_chars=hb.LIMIT,
                              placeholder=others[0].lower() if others else "my morning coffee")
        a, b = st.columns(2)
        at_time = a.text_input("When", p["at_time"], max_chars=hb.LIMIT, placeholder="07:30")
        place = b.text_input("Where", p["place"], max_chars=hb.LIMIT, placeholder="kitchen table")
        tiny = st.text_input("Two-minute version", p["tiny"], max_chars=hb.LIMIT, placeholder="read one page")
        setup = st.text_input("One change that makes it easier", p["setup"], max_chars=hb.LIMIT,
                              placeholder="book on the pillow")
        if st.form_submit_button("Save", type="primary"):
            hb.save_plan(r["id"], who=who, after=after, at_time=at_time, place=place, tiny=tiny, setup=setup)
            st.rerun()
    goals = [g for g in store.goals_open() if g.get("habit_id") in (None, r["id"])
             and not g.get("category_id") and not g.get("milestone")]
    free = [g for g in goals if g.get("habit_id") is None]
    if free:
        pick = st.selectbox("Count its ticks toward a goal", [None] + [g["id"] for g in free],
                            format_func=lambda i: "Choose a goal" if i is None else next(g["title"] for g in free if g["id"] == i),
                            key=f"hb_goal_{r['id']}")
        if pick and st.button("Link", key=f"hb_link_{r['id']}"):
            hb.link_goal(pick, r["id"])
            st.rerun()


def _new_habit():
    with kit.card("New habit", "Start smaller than feels necessary. You can grow it once it's automatic.",
                  stretch=False):
        with st.form("hb_new", border=False, clear_on_submit=True):
            name = st.text_input("Habit", max_chars=60, placeholder="Read 10 pages")
            who = st.text_input("I'm someone who…", max_chars=hb.LIMIT, placeholder="reads every day")
            after = st.text_input("After… (something you already do)", max_chars=hb.LIMIT,
                                  placeholder="my morning coffee")
            tiny = st.text_input("Two-minute version", max_chars=hb.LIMIT, placeholder="read one page")
            per_week = st.select_slider("How often", [1, 2, 3, 4, 5, 6, 7], 7,
                                        format_func=lambda n: "Every day" if n == 7 else f"{n} times a week")
            if st.form_submit_button("Add habit", type="primary", icon=":material/add:"):
                try:
                    hb.add_habit(name, None if per_week == 7 else per_week, who=who, after=after, tiny=tiny)
                    st.rerun()
                except ValueError as e:
                    st.warning(str(e))


def _weekly_check(rows):
    week = store.week_start_of(store.local_today()) - timedelta(weeks=1)
    with kit.card("Weekly check", f"Week of {store.fmt_day(week)}: what should each habit do next?",
                  stretch=False):
        done = hb.checks(week)
        for r in rows:
            choice = st.segmented_control(r["name"], list(hb.CHOICES), default=done.get(r["id"]),
                                          format_func=hb.CHOICES.get, key=f"hb_check_{r['id']}")
            if choice and choice != done.get(r["id"]):
                hb.set_check(r["id"], week, choice)


def _partner():
    with kit.card("Accountability partner", "Swap codes with a friend each week. Nothing is sent anywhere.",
                  stretch=False):
        summary = hb.week_summary()
        st.caption(f"Your last week: {summary['done']} of {summary['planned']}")
        st.code(hb.share_code(summary), language=None)
        for p in hb.partners():
            a, b = st.columns([4, 1], vertical_alignment="center")
            a.markdown(f"**{kit.md(p['name'])}**: {p['done']} of {p['planned']} "
                       f"(week of {store.fmt_day(p['week_start'])})")
            if b.button("Remove", key=f"hb_rm_{p['id']}", type="tertiary"):
                hb.remove_partner(p["id"])
                st.rerun()
        with st.form("hb_partner", border=False, clear_on_submit=True):
            a, b = st.columns(2)
            name = a.text_input("Name", max_chars=60)
            code = b.text_input("Their code", placeholder="HB1-20261130-12-14")
            if st.form_submit_button("Add"):
                try:
                    hb.add_partner(name, code)
                    st.rerun()
                except ValueError as e:
                    st.warning(str(e))


def render_page():
    st.title("Habit builder", anchor=False)
    st.caption("Goals say where you're going; habits get you there. Keep each one small, tie it to something "
               "you already do, and if you miss a day, just don't miss two.")
    rows = hb.overview()
    left, right = st.columns([3, 2], gap="medium")
    with left:
        if not rows:
            st.info("No habits yet. Add your first on the right.", icon=":material/lightbulb:")
        for r in rows:
            _habit_card(r)
    with right:
        _new_habit()
        if rows:
            _weekly_check(rows)
        _partner()


def render_home():
    rows = hb.overview()
    if not rows:
        st.caption("No habits yet. Open Habit builder to add one.")
        return
    for r in rows:
        a, b = st.columns([4, 1], vertical_alignment="center")
        line = r["cue"] or r["name"]
        a.markdown(f"{'✓ ' if r['status']['done_today'] else ''}**{kit.md(r['name'])}**  \n"
                   f"<span style='opacity:.7;font-size:.85rem'>{kit.md(r['nudge'] or line)}</span>",
                   unsafe_allow_html=True)
        with b:
            _tick_button(r, f"hb_home_tick_{r['id']}")
