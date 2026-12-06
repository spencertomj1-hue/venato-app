"""
The Buddy page: "How's today?" (a feeling and, if they like, a few words), the buddy's reply in their tone, a button to
talk it through with Claude, how the buddy talks to them (tone, what helps, reminders, quiet hours, friends), and
the last few check-ins. Home's tile asks "How's today?".
"""

from datetime import time
from html import escape

import streamlit as st

from venato.blocks import buddy as bd
from venato.ui import chat

CARD = ("background:#FFF8EE;border:2px solid #6B4A35;border-radius:18px;padding:14px 18px;margin:6px 0 10px;"
        "font-size:1rem;line-height:1.5;color:#3B2A22")
SAMPLE_FACTS = {"name": "Mossy", "species": "sloth", "next_bit": "Next up: Gym at 18:00. Just that one.",
                "smallest": "Maybe: reply to Sam.", "win": "3 habit ticks this week",
                "friend": "Maybe send Priya a quick message?"}
HELP_LINE = ("Buddy is an app, not a therapist. If you're struggling: Samaritans 116 123 (free, any time) · "
             "text SHOUT to 85258 · NHS 111, mental health option · 999 in an emergency.")


def _card(text):
    body = "<br>".join(escape(line) for line in text.splitlines())
    st.html(f'<div style="{CARD}">{body}</div>')


def _check_in(name):
    st.subheader(f"Hi, it's {name}. How's today?", anchor=False)
    with st.form("buddy_form", border=False, clear_on_submit=True):
        feeling = st.pills("Today", list(bd.FEELINGS), format_func=bd.FEELINGS.get, key="buddy_feeling", label_visibility="collapsed")
        note = st.text_area("Want to say more? (optional, stays on this computer)", key="buddy_note", height=80)
        sent = st.form_submit_button("Check in", type="primary")
    if sent:
        if not feeling:
            st.warning("Pick how today feels first.")
        else:
            st.session_state["buddy_reply"] = (feeling, note, bd.check_in(feeling, note))
    if st.session_state.get("buddy_reply"):
        feeling, note, text = st.session_state["buddy_reply"]
        _card(text)
        talk = f"Check-in: {bd.FEELINGS[feeling].lower()}." + (f" {note.strip()}" if note.strip() else "") + " Can we talk it through?"
        a, b = st.columns(2)
        a.button(f"Talk it through with {name}", icon=":material/chat:", on_click=chat.ask, args=(talk,),
                 use_container_width=True, help="Opens a chat with the assistant, in your buddy's tone. Needs Claude set up.")
        b.button("Done for now", on_click=lambda: st.session_state.pop("buddy_reply", None), use_container_width=True)


def _settings():
    p = bd.prefs()
    with st.expander("How I talk to you", icon=":material/tune:"):
        st.caption("Your choice, and you can change it any time. Here's how a bad day at work would sound.")
        with st.form("buddy_prefs"):
            tone = st.radio("Tone", list(bd.TONES), format_func=bd.TONES.get, horizontal=True,
                            index=list(bd.TONES).index(p["tone"]))
            needs = st.multiselect("What helps you (optional, private)", list(bd.NEEDS), default=p["needs"],
                                   format_func=bd.NEEDS.get)
            nudges = st.radio("Reminders", list(bd.NUDGES), format_func=bd.NUDGES.get, horizontal=True,
                              index=list(bd.NUDGES).index(p["nudges"]),
                              help="Kind ones only: never about what you missed. Never in quiet hours.")
            c1, c2 = st.columns(2)
            q_from = c1.time_input("Quiet from", time.fromisoformat(p["quiet_from"]), step=1800)
            q_to = c2.time_input("Quiet until", time.fromisoformat(p["quiet_to"]), step=1800)
            friends = st.text_input("Friends you'd like to keep up with (commas; just first names is fine)",
                                    ", ".join(p["friends"]))
            if st.form_submit_button("Save"):
                bd.save_prefs(tone=tone, needs=needs, nudges=nudges, quiet_from=q_from.strftime("%H:%M"),
                              quiet_to=q_to.strftime("%H:%M"), friends=friends.split(","))
                st.toast("Saved.")
                p = bd.prefs()
        _card(bd.reply("work", "", p, SAMPLE_FACTS))


def _history():
    rows = bd.recent(7)
    if not rows:
        return
    with st.expander("Recent check-ins", icon=":material/history:"):
        for r in rows:
            st.markdown(f"**{r['at'].replace('T', ' ')}**: {bd.FEELINGS.get(r['feeling'], r['feeling'])}"
                        + (f". {escape(r['note'])}" if r["note"] else ""))


def render_page():
    st.header("Buddy", anchor=False)
    name = bd._facts()["name"]
    _check_in(name.removeprefix("your ").capitalize() if name.startswith("your ") else name)
    _settings()
    _history()
    st.caption(HELP_LINE)


def render_home():
    last = bd.latest()
    today = bd.store.local_today().isoformat()
    if last and last["at"][:10] == today:
        text = f"Checked in: {bd.FEELINGS.get(last['feeling'], '').lower()}. Want to talk it through?"
    else:
        text = "How's today? Ten seconds to check in."
    st.html(f'<p style="margin:0;font-size:.9rem;line-height:1.45">{escape(text)}</p>')
