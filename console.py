"""Local test console: streamlit run console.py"""
from __future__ import annotations

import streamlit as st

from app.debug import estimate_tokens, make_registry, prompt_for

st.set_page_config(page_title="Shop bot console", page_icon="💬")
offline = st.sidebar.toggle("Offline fake LLM (no API calls)", value=False)


@st.cache_resource
def registry(offline: bool):
    return make_registry(offline)


reg = registry(offline)
names = {sid: s.name for sid, s in reg.sellers.items()}
seller = st.sidebar.selectbox("Shop", list(names), format_func=names.get)
if st.sidebar.button("Clear chat"):
    st.session_state.pop(f"chat_{seller}", None)

st.title(names[seller])
history = st.session_state.setdefault(f"chat_{seller}", [])
for turn in history:
    with st.chat_message("user"):
        st.write(turn["msg"])
    with st.chat_message("assistant"):
        st.write(turn["reply"])
        with st.expander(f"route: {turn['route']} · ~{turn['tokens']} tokens"):
            if turn["user"]:
                st.caption("System prompt")
                st.code(turn["system"], language=None)
                st.caption("User prompt (exact LLM context)")
                st.code(turn["user"], language=None)
            else:
                st.write("No LLM call for this route.")

if msg := st.chat_input("Message the shop"):
    reply = reg.answer(seller, msg)
    system, user = prompt_for(reg, seller, msg, reply)
    history.append({"msg": msg, "reply": reply.text, "route": reply.route, "system": system, "user": user,
                    "tokens": estimate_tokens(system, user)})
    st.rerun()
