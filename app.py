"""app.py - Streamlit shell for Ask London (NVIDIA-native rebuild).

  .venv/bin/python -m streamlit run app.py     # (after: ./bootstrap.sh)

Text in -> ask() -> cited answer + sources. Voice widget is wired but stub-safe:
when the ElevenLabs key is absent it falls back to the text box and skips playback.
"""
import streamlit as st

import config
import voice
from agent import PERSONAS, ask

st.set_page_config(page_title="Ask London", page_icon="🏙️", layout="centered")
st.title("Ask London")
st.caption(config.banner())

persona = st.selectbox("Who is asking?", list(PERSONAS),
                       format_func=lambda p: p.title())

audio = st.audio_input("Ask by voice") if hasattr(st, "audio_input") else None
typed = st.text_input("…or type your question",
                      "Is life expectancy higher for women than men in Camden?")
question = voice.stt(audio.getvalue()) if (audio and voice.ENABLED) else typed

if st.button("Ask", type="primary") and question:
    with st.spinner("Reasoning over London open data…"):
        out = ask(question, persona)
    st.markdown(f"**Q:** {question}")
    if out.get("trace"):
        st.caption("Agent searched: " + " · ".join(t["query"] for t in out["trace"]))
    st.markdown(out["answer"])
    clip = voice.tts(out["answer"], persona)
    if clip:
        st.audio(clip, autoplay=True)
    with st.expander(f"Sources ({len(out['sources'])})", expanded=True):
        for s in out["sources"]:
            st.markdown(f"**[{s['sid']}]** _{s['via']}_ · {s['content']}")
    if not voice.ENABLED:
        st.info("Voice is stubbed until the ElevenLabs key lands. Text is fully live.")
