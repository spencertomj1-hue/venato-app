"""
The Sky Island page: the 3D island (island_component.js, built from tools/island; three.js is bundled in,
so it works offline), fed from the database. Its actions come back as the "act" trigger and are checked
and saved by venato/blocks/island.py. Home's tile is a short summary in words.
"""

from html import escape
from pathlib import Path

import streamlit as st

from venato.blocks import island as isl

HERE = Path(__file__).parent

_island_component = st.components.v2.component(
    "venato_island",
    html='<div class="si-root"></div>',
    js=(HERE / "components" / "island_component.js").read_text(encoding="utf-8"),
)


def _on_act():
    """An action on the island (buy, place, remove, dress the animal, change theme): check and save it."""
    action = st.session_state["island"]["act"]
    st.session_state["island_message"] = isl.act(action)


def render_page():
    head, tip = st.columns([3, 2], vertical_alignment="bottom")
    head.header("Sky Island", anchor=False)
    tip.caption("Drag to turn, scroll to zoom, tap things. It grows from your confirmed days, habits, focus and study.")
    g = isl.game()
    message = st.session_state.pop("island_message", "") or g["message"]
    hello = (f"Hi, I'm {g['animal']['name']}!" if g["animal"]["name"] else "Hi! Give me a name in My animal.")
    _island_component(data={"game": {**g, "hello": hello}, "message": message, "height": 560},
                      key="island", on_act_change=_on_act)


def render_home():
    g = isl.game()
    s, w = g["stats"], g["stats"]["week"]
    weather = "foggy" if w["missed"] >= 3 else "clear"
    who = escape(g["animal"]["name"] or f"your {g['animal']['species']}")
    st.html(f'<p style="margin:0;font-size:.9rem;line-height:1.45"><b>{g["credits"]}</b> credits to spend. '
            f'{s["confirmedDays"]} days confirmed; the sky is {weather}. Visit {who}.</p>')
