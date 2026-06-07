"""chat_app.py - Ask London: voice chat + text chat side by side.

Two columns: Voice Chat (left) and Text Chat (right), both powered by the same
Nemotron agent brain.
"""
import streamlit as st

import config
import voice
from agent import PERSONAS, ask

st.set_page_config(page_title="Ask London", page_icon="🏙️", layout="wide")

st.markdown(
    """<style>
      .block-container {max-width: 72rem; padding-top: 1.5rem; padding-bottom: 4rem;}
      header, footer, #MainMenu {visibility: hidden;}
      [data-testid="stChatInput"] {border-radius: 1.2rem; background: #2f2f2f;}
      [data-testid="stChatMessage"] {background: transparent; border: none; padding: .2rem 0;}
      .voice-turn {border-radius: 10px; padding: 0.8rem 1rem; margin: 0.4rem 0; font-size: 0.95rem;}
      .voice-user {background: #2f2f2f;}
      .voice-bot {background: #1a3a2a;}
      .col-header {text-align: center; padding: 0.5rem 0; border-bottom: 1px solid #333; margin-bottom: 1rem;}
    </style>""",
    unsafe_allow_html=True,
)

# ── sidebar (minimal) ────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🏙️ Ask London")
    persona_labels = {
        "citizen": "🗣️ Citizen (Charlie)",
        "analyst": "📊 Analyst (Daniel)",
        "cfo": "💼 CFO (James)",
        "health": "🏥 Health (Thomas)",
    }
    persona = st.selectbox("Lens", list(PERSONAS),
                           format_func=lambda k: persona_labels.get(k, k.title()))
    st.divider()
    st.caption(config.banner())
    if voice.ENABLED:
        voice_names = {"citizen": "🗣️ Charlie", "analyst": "📊 Daniel",
                       "cfo": "💼 James", "health": "🏥 Thomas"}
        st.markdown(f"✅ Voice: **{voice_names.get(persona, 'Charlie')}**")
    else:
        st.markdown("❌ Voice OFF")

# ── state ────────────────────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []
if "voice_history" not in st.session_state:
    st.session_state.voice_history = []


def _sources_expander(srcs, key_prefix=""):
    with st.expander(f"Sources ({len(srcs)})", expanded=False):
        for s in srcs:
            st.markdown(f"**[{s['sid']}]** {s['content']}")


# ── two columns ──────────────────────────────────────────────────────────────
col_voice, col_text = st.columns(2, gap="large")

# ══════════════════════════════════════════════════════════════════════════════
# LEFT: VOICE CHAT
# ══════════════════════════════════════════════════════════════════════════════
with col_voice:
    st.markdown('<div class="col-header"><h3>🎤 Voice Chat</h3></div>',
                unsafe_allow_html=True)

    if not voice.ENABLED:
        st.info("Set ELEVENLABS_API_KEY to enable voice.")
    else:
        # conversation history
        for turn in st.session_state.voice_history:
            st.markdown(f'<div class="voice-turn voice-user">🗣️ {turn["question"]}</div>',
                        unsafe_allow_html=True)
            st.markdown(f'<div class="voice-turn voice-bot">🏙️ {turn["answer"]}</div>',
                        unsafe_allow_html=True)

        # mic
        try:
            from audio_recorder_streamlit import audio_recorder
            c1, c2, c3 = st.columns([1, 2, 1])
            with c2:
                audio_bytes = audio_recorder(
                    text="Speak",
                    recording_color="#e74c3c",
                    neutral_color="#10a37f",
                    icon_size="3x",
                    pause_threshold=2.5,
                    sample_rate=16000,
                    key="voice_main",
                )
        except ImportError:
            audio_bytes = None
            st.error("pip install audio-recorder-streamlit")

        if audio_bytes:
            with st.spinner("🎧 Listening..."):
                question = voice.stt(audio_bytes)

            if question:
                st.markdown(f'<div class="voice-turn voice-user">🗣️ {question}</div>',
                            unsafe_allow_html=True)

                with st.spinner("🧠 Thinking..."):
                    out = ask(question, persona)

                answer = out["answer"]
                st.markdown(f'<div class="voice-turn voice-bot">🏙️ {answer}</div>',
                            unsafe_allow_html=True)

                if out.get("sources"):
                    _sources_expander(out["sources"], "v")

                with st.spinner("🔊 Speaking..."):
                    clip = voice.tts(answer, persona)
                if clip:
                    st.audio(clip, format="audio/mp3", autoplay=True)

                st.session_state.voice_history.append({
                    "question": question, "answer": answer,
                })
            else:
                st.warning("Couldn't catch that - try again")

        if st.session_state.voice_history:
            if st.button("Clear voice history", key="clear_v", use_container_width=True):
                st.session_state.voice_history = []
                st.rerun()

# ══════════════════════════════════════════════════════════════════════════════
# RIGHT: TEXT CHAT
# ══════════════════════════════════════════════════════════════════════════════
with col_text:
    st.markdown('<div class="col-header"><h3>💬 Text Chat</h3></div>',
                unsafe_allow_html=True)

    if not st.session_state.messages:
        st.markdown("<p style='text-align:center;color:#9a9a9a'>Ask about income, housing, "
                    "deprivation and health across London's 33 boroughs.</p>",
                    unsafe_allow_html=True)

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("sources"):
                _sources_expander(m["sources"], "t")

    q = st.chat_input("Type your question…")
    if q:
        st.session_state.messages.append({"role": "user", "content": q})
        with st.chat_message("user"):
            st.markdown(q)
        with st.chat_message("assistant"):
            with st.spinner("Thinking…"):
                out = ask(q, persona)
            st.markdown(out["answer"])
            if out.get("sources"):
                _sources_expander(out["sources"], "t2")
        st.session_state.messages.append(
            {"role": "assistant", "content": out["answer"], "sources": out.get("sources", [])})

    if st.session_state.messages:
        if st.button("Clear text history", key="clear_t", use_container_width=True):
            st.session_state.messages = []
            st.rerun()
