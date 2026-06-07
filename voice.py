"""voice.py - ElevenLabs STT/TTS with persona-matched voices.

Each persona gets a distinct British voice that fits its character:
  citizen  -> Charlie  (casual, friendly)
  analyst  -> Daniel   (authoritative, precise)
  cfo      -> James    (commanding, boardroom)
  health   -> Thomas   (calm, reassuring)
"""
from __future__ import annotations

import importlib.util
import os
import re

_key = os.getenv("ELEVENLABS_API_KEY", "")
ENABLED = (bool(_key) and not _key.startswith("REPLACE")
           and importlib.util.find_spec("elevenlabs") is not None)

PERSONA_VOICES = {
    "citizen": "IKne3meq5aSn9XLyUdCD",   # Charlie - casual, natural British
    "analyst": "onwK4e9ZLuTAKqWW03F9",   # Daniel  - deep, authoritative
    "cfo":     "ZQe5CZNOzWyzPSCn5a3c",   # James   - commanding, business
    "health":  "GBv7mTt0atIp3Br8iCZE",   # Thomas  - calm, measured
}
DEFAULT_VOICE = "IKne3meq5aSn9XLyUdCD"    # Charlie


def _clean_for_speech(text: str) -> str:
    text = re.sub(r'\[Source ID:\s*\d+\]', '', text)
    text = re.sub(r'\[Source:\s*[^\]]*\]', '', text)
    text = re.sub(r'\[\d+\]', '', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    text = re.sub(r'#{1,4}\s*', '', text)
    text = re.sub(r'^\s*[-•]\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{2,}', '. ', text)
    text = re.sub(r'\n', '. ', text)
    text = re.sub(r'\s{2,}', ' ', text)
    return text.strip()


def stt(audio_bytes: bytes | None) -> str:
    if not ENABLED or not audio_bytes:
        return ""
    try:
        from elevenlabs.client import ElevenLabs
        el = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
        return el.speech_to_text.convert(model_id="scribe_v2", file=audio_bytes).text
    except Exception as e:  # noqa: BLE001
        print(f"[voice] STT error: {e}")
        return ""


def tts(text: str, persona: str = "citizen") -> bytes | None:
    if not ENABLED or not text:
        return None
    try:
        from elevenlabs.client import ElevenLabs
        el = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
        clean = _clean_for_speech(text)
        vid = PERSONA_VOICES.get(persona, DEFAULT_VOICE)
        audio = el.text_to_speech.convert(
            voice_id=vid,
            model_id="eleven_monolingual_v1",
            text=clean,
        )
        return b"".join(audio) if hasattr(audio, "__iter__") and not isinstance(audio, bytes) else audio
    except Exception as e:  # noqa: BLE001
        print(f"[voice] TTS error: {e}")
        return None
