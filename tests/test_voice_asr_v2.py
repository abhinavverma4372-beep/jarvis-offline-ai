"""Verification suite for Acoustic Neural ASR V2.0 (Silero VAD v6, CUDA/CPU Whisper, Phonetic Corrector, Barge-In)."""

import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from backend.brain import JarvisBrain
from backend.memory_store import MemoryStore, ReminderStore
from backend.phone_controller import PhoneController
from backend.scroller import UniversalScroller
from backend.speech_corrector import (
    build_whisper_context,
    correct_transcript,
    matches_wake_word,
    normalize_wake_words,
    resolve_contact_mentions,
)
from backend.tts import OfflineSpeaker
from backend.voice_listener import OfflineVoiceListener, _StreamingSileroVAD


class _SilentSpeaker(OfflineSpeaker):
    def speak(self, text: str) -> None:
        self.speaking = False


def test_phonetic_wake_and_lexicon_corrections() -> None:
    assert normalize_wake_words("hey service open youtube") == "hey Jarvis open youtube"
    assert normalize_wake_words("uh jervis, what time is it") == "Jarvis, what time is it"
    assert normalize_wake_words("service status") == "service status"

    assert matches_wake_word("Hey service unlock my phone")
    assert matches_wake_word("Jervis, show dashboard")
    assert not matches_wake_word("check service status")

    contacts = ["aman verma", "sister", "mom"]
    c1 = correct_transcript("hey service open jio hot star in my phone", contacts=contacts)
    assert "Jarvis" in c1 and "jiohotstar" in c1.lower(), c1

    c2 = correct_transcript("send what's app to aman varma saying i am here", contacts=contacts)
    assert "whatsapp" in c2.lower() and "aman verma" in c2.lower(), c2

    c3 = resolve_contact_mentions("call aman varma", contacts)
    assert "aman verma" in c3.lower(), c3

    c4 = correct_transcript("jar vis engage suit hood and repulser", contacts=contacts)
    assert "Jarvis" in c4 and "suit hud" in c4.lower() and "repulsor" in c4.lower(), c4


def test_dynamic_whisper_prompt_and_brain_voice_routing() -> None:
    prompt, hotwords = build_whisper_context(
        assistant_name="Jarvis",
        user_name="Amandeep",
        contacts=["aman verma", "sister"],
        workspaces=["test"],
    )
    assert "Amandeep" in prompt and "aman verma" in hotwords and "JioHotstar" in hotwords

    with tempfile.TemporaryDirectory() as td:
        mem = MemoryStore(
            db_path=os.path.join(td, "m.db"),
            personalization_path=os.path.join(td, "p.json"),
            workspaces_path=os.path.join(td, "w.json"),
        )
        mem.update_personalization({"wake_word_only": True})
        rem = ReminderStore(db_path=os.path.join(td, "r.db"))
        phone = PhoneController(config_path=os.path.join(td, "ph.json"))
        phone.update_config(contacts={"aman verma": "+911234567890", "sister": "+910000000001"})
        br = JarvisBrain(
            scroller=UniversalScroller(),
            speaker=_SilentSpeaker(),
            phone=phone,
            memory=mem,
            reminders=rem,
        )

        # Even if ASR hears "hey service" + "bear hands", wake guard passes & opens AR Hands!
        res = br.handle_command("hey service open bear hands mode", source="voice")
        assert res["intent"] == "nav_air" and res["ui_command"] == "nav:air", res

        # Fuzzy contact mention + WhatsApp normalization on voice input
        with patch.object(phone, "send_whatsapp", return_value="Sent") as m_wa:
            res_wa = br.handle_command("send what's app to aman varma saying hello", source="voice")
            assert res_wa["intent"] == "phone_whatsapp"
            assert m_wa.call_args[0][0].lower() == "aman verma", m_wa.call_args


def test_streaming_silero_vad_and_audio_conditioning() -> None:
    vad = _StreamingSileroVAD()
    silence = np.zeros(512, dtype=np.float32)
    s_prob = vad.step(silence)
    assert 0.0 <= s_prob < 0.2, f"Expected low prob for silence, got {s_prob}"

    t = np.arange(512, dtype=np.float32) / 16000.0
    speech_like = (0.09 * np.sin(2 * np.pi * 190 * t) + 0.05 * np.sin(2 * np.pi * 640 * t)).astype(np.float32)
    probs = [vad.step(speech_like) for _ in range(5)]
    assert max(probs) > s_prob, f"Expected harmonic speech wave prob to exceed silence prob: {probs}"

    quiet_speech = (speech_like * 0.12) + 0.02
    conditioned = OfflineVoiceListener._condition_audio_for_whisper(np.tile(quiet_speech, 6))
    # 160ms padding on both ends (2560 * 2) + quiet gain boost applied
    assert len(conditioned) == 512 * 6 + 5120
    assert abs(float(np.mean(conditioned[:2500]))) < 1e-5


def test_whisper_confidence_hallucination_and_config() -> None:
    assert OfflineVoiceListener._is_hallucination("thanks for watching.")
    assert OfflineVoiceListener._is_hallucination("you you you you you you")
    assert not OfflineVoiceListener._is_hallucination("Open JioHotstar in my phone")

    good_segs = [SimpleNamespace(text="Open YouTube", avg_logprob=-0.12, no_speech_prob=0.05)]
    poor_segs = [SimpleNamespace(text="noise", avg_logprob=-2.1, no_speech_prob=0.90)]
    assert OfflineVoiceListener._compute_confidence(good_segs) > 0.80
    assert OfflineVoiceListener._compute_confidence(poor_segs) < 0.30

    vl = OfflineVoiceListener(on_transcript=lambda t, c: None, on_status=lambda s: None)
    assert vl.configure(model_pref="small.en", sensitivity="strict", barge_in_enabled=True) is True
    assert vl.configure(sensitivity="high") is False  # live change without stream restart
    info = vl.info()
    assert "cached_models" in info and "input_devices" in info and "cuda_available" in info


def test_handy_gguf_models_linked() -> None:
    from backend.transcribe_gguf import list_handy_gguf_models
    from backend.voice_listener import list_cached_whisper_models

    gguf = {m["id"]: m for m in list_handy_gguf_models()}
    assert "handy-qwen3-asr-1.7b" in gguf and gguf["handy-qwen3-asr-1.7b"]["cached"] is True, gguf
    assert "handy-nemotron-0.6b" in gguf and gguf["handy-nemotron-0.6b"]["cached"] is True, gguf

    all_ids = {m["id"] for m in list_cached_whisper_models()}
    assert "handy-qwen3-asr-1.7b" in all_ids and "handy-nemotron-0.6b" in all_ids

    fixed = correct_transcript("Hey Jarvis, OpenGO hot star in my phone")
    assert "jiohotstar" in fixed.lower(), fixed

    vl = OfflineVoiceListener(on_transcript=lambda t, c: None, on_status=lambda s: None)
    assert vl.configure(model_pref="handy-qwen3-asr-1.7b") is True

    # Verify punctuated Qwen3-ASR outputs & repeated wake words route cleanly without stalling Ollama
    with tempfile.TemporaryDirectory() as td:
        mem = MemoryStore(
            db_path=os.path.join(td, "m.db"),
            personalization_path=os.path.join(td, "p.json"),
            workspaces_path=os.path.join(td, "w.json"),
        )
        rem = ReminderStore(db_path=os.path.join(td, "r.db"))
        br = JarvisBrain(scroller=UniversalScroller(), speaker=_SilentSpeaker(), memory=mem, reminders=rem)

        r_dup = br.handle_command("Hey Jarvis, hey Jarvis.", source="voice")
        assert r_dup["intent"] == "wake", r_dup

        r_std = br.handle_command("stop listening", source="voice")
        assert r_std["intent"] == "standby", r_std

        with patch("backend.automator.webbrowser.open") as m_web:
            r_yt = br.handle_command("Open YouTube.", source="voice")
            assert r_yt["intent"] == "open_app" and "Unknown" not in r_yt["reply"], r_yt
            m_web.assert_called_with("https://www.youtube.com")

            r_chain = br.handle_command("Open Chrome and then in Chrome, open YouTube.", source="voice")
            assert r_chain["intent"] == "chained_command", r_chain


if __name__ == "__main__":
    test_phonetic_wake_and_lexicon_corrections()
    test_dynamic_whisper_prompt_and_brain_voice_routing()
    test_streaming_silero_vad_and_audio_conditioning()
    test_whisper_confidence_hallucination_and_config()
    test_handy_gguf_models_linked()
    print("All 5 Acoustic Neural ASR V2.0 + Handy GGUF tests PASSED.")
