"""Voice picker - compare British voices across models."""
import os
import streamlit as st

st.set_page_config(page_title="Pick a Voice", page_icon="🎤", layout="wide")
st.markdown("## 🎤 British Voice Comparison")
st.markdown("Same line, different voices and models. Pick the most British!")
st.markdown("---")

VOICES = [
    ("Charlie", "IKne3meq5aSn9XLyUdCD", "Casual, natural"),
    ("Daniel", "onwK4e9ZLuTAKqWW03F9", "Deep, authoritative"),
    ("James", "ZQe5CZNOzWyzPSCn5a3c", "Commanding, business"),
    ("Thomas", "GBv7mTt0atIp3Br8iCZE", "Calm, measured"),
    ("George", "JBFqnCBsd6RMkjVDRZzb", "Warm, friendly"),
    ("Fin", "D38z5RcWu1voky8WS1ja", "Sassy, witty"),
]

sample_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "voice_samples", "british_test")

for name, vid, desc in VOICES:
    st.markdown(f"### {name} - {desc}")
    col1, col2 = st.columns(2)
    with col1:
        st.caption("Monolingual v1 (preserves native accent)")
        path = os.path.join(sample_dir, f"{name.lower()}_monolingualv1.mp3")
        if os.path.exists(path):
            st.audio(path, format="audio/mp3")
    with col2:
        st.caption("Turbo v2.5 (fast, natural)")
        path = os.path.join(sample_dir, f"{name.lower()}_turbov25.mp3")
        if os.path.exists(path):
            st.audio(path, format="audio/mp3")
    st.markdown("---")
