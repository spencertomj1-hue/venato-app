"""
The Planner type page: the quiz (12 statements, 1 to 5), then your type, your four scores, tips, blocks that
suit you, the reality check against your timetable, your share code and your team. Home's tile shows the type.
"""

from html import escape

import streamlit as st

from venato import blocks
from venato.blocks import planner_type as pt
from venato.ui import kit

COLOURS = {"A": "#0F766E", "D": "#B45309", "I": "#4F46E5", "E": "#BE185D"}
SCALE_COLOUR = "#B45309"
ANSWERS = {1: "Not me", 2: "", 3: "Sometimes", 4: "", 5: "Very me"}
DISCLAIMER = ("A quick guide to how you plan, written for Venato. It isn't a validated personality test, "
              "so treat it as a starting point and see what your timetable says.")


def _quiz():
    """The quiz as a form; saves a result and returns True when it's sent complete."""
    st.caption("How much does each sound like you? 1 = not me, 5 = very me. About 2 minutes.")
    with st.form("pt_quiz", border=True):
        answers = []
        for i, (text, _, _) in enumerate(pt.QUESTIONS):
            answers.append(st.segmented_control(f"{i + 1}. {text}", [1, 2, 3, 4, 5], key=f"pt_q{i}",
                                                format_func=lambda v: f"{v} {ANSWERS[v]}".strip()))
        sent = st.form_submit_button("See my type", type="primary")
    if not sent:
        return False
    missing = [i + 1 for i, a in enumerate(answers) if a is None]
    if missing:
        st.warning(f"Answer every statement first (missing: {', '.join(map(str, missing))}).")
        return False
    pt.save_result(answers)
    st.session_state["pt_retake"] = False
    return True


def _result(r):
    s, t = r["scores"], pt.TYPES[r["type"]]
    colour = COLOURS[r["type"]]
    left, right = st.columns([3, 2], gap="medium")
    with left:
        with kit.card(stretch=False):
            st.html(f'<div style="font-size:.8rem;text-transform:uppercase;letter-spacing:.07em;opacity:.7">'
                    f'Your planner type</div><div style="font-family:var(--venato-serif);font-size:2.2rem;'
                    f'font-weight:600;color:{colour};line-height:1.15">{escape(t["name"])}</div>'
                    f'<p style="margin:.2rem 0 0">{escape(t["line"])}</p>')
            kit.bars([{"label": pt.SCALE_NAMES[k], "frac": s[k] / 100, "colour": SCALE_COLOUR, "value": f"{s[k]}"}
                      for k in pt.SCALES])
        with kit.card("What to try", stretch=False):
            for tip in pt.tips(s):
                st.markdown(f"- {kit.md(tip)}")
            off = [k for k in pt.suggested_blocks(s) if not blocks.is_on(k)]
            if off:
                names = ", ".join(blocks.get(k).name for k in off)
                if st.button(f"Switch on {names}", key="pt_blocks", icon=":material/add_circle:"):
                    blocks.save([*blocks.chosen_keys(), *off])
                    st.rerun()
    with right:
        with kit.card("Reality check", stretch=False):
            line = pt.reality_line(s, pt.reality())
            st.markdown(kit.md(line) if line else
                        "Confirm a few days on the Timetable (or mark blocks done) and this compares "
                        "what you said with what you did.")
        with kit.card("Your share code", "Teammates paste it into their own Venato to see the team's mix.",
                      stretch=False):
            st.code(pt.share_code(s), language=None)
        if st.button("Take the quiz again", key="pt_again", icon=":material/refresh:"):
            st.session_state["pt_retake"] = True
            st.rerun()
    _team(r)


def _team(r):
    kit.section("Your team", "Add teammates from their share codes. Nothing is sent anywhere; codes stay on this computer.")
    members = pt.team()
    everyone = [{"name": "You", "type": r["type"], "scores": r["scores"]}] + members
    with st.form("pt_add", border=False, clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 3, 1], vertical_alignment="bottom")
        name = c1.text_input("Name", key="pt_name")
        code = c2.text_input("Share code", key="pt_code", placeholder="VT1-D-80-35-70-60")
        if c3.form_submit_button("Add", width="stretch"):
            try:
                pt.add_member(name, code)
                st.rerun()
            except ValueError as e:
                st.warning(str(e))
    if not members:
        return
    for m in members:
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        sc = m["scores"]
        c1.markdown(f"**{kit.md(m['name'])}**: {pt.TYPES[m['type']]['name']} · plan {sc['plan']}, "
                    f"follow-through {sc['follow']}, sprints {sc['pace']}, with others {sc['people']}")
        if c2.button("Remove", key=f"pt_rm_{m['id']}", type="tertiary"):
            pt.remove_member(m["id"])
            st.rerun()
    mix = pt.team_mix(everyone)
    kit.pills([(f"{pt.TYPES[k]['name']} × {n}", COLOURS[k]) for k, n in mix["count"].items() if n])
    kit.bars([{"label": f"Team {pt.SCALE_NAMES[k].lower()}", "frac": mix["avg"][k] / 100, "colour": SCALE_COLOUR,
               "value": f"{mix['avg'][k]}"} for k in pt.SCALES])
    for note in mix["notes"]:
        st.markdown(f"- {kit.md(note)}")


def render_page():
    st.header("Planner type", anchor=False)
    st.caption(DISCLAIMER)
    r = pt.latest()
    if r is None or st.session_state.get("pt_retake"):
        if _quiz():
            st.rerun()
        return
    _result(r)


def render_home():
    r = pt.latest()
    if not r:
        st.html('<p style="margin:0;font-size:.9rem">What kind of planner are you? Twelve quick questions, '
                'then tips that fit.</p>')
        return
    t = pt.TYPES[r["type"]]
    st.html(f'<div style="font-family:var(--venato-serif);font-size:1.5rem;font-weight:600;'
            f'color:{COLOURS[r["type"]]}">{escape(t["name"])}</div>'
            f'<p style="margin:0;font-size:.85rem">{escape(t["line"])}</p>')
