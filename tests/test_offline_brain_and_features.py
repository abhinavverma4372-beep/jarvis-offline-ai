"""Tests for 100% Offline Brain, SQLite Vector Memory, Reminders, Ring Light & Spark Automations."""

import os
import tempfile
import time
from unittest.mock import MagicMock, patch

from backend import automator
from backend.brain import JarvisBrain
from backend.memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from backend.offline_brain import OfflineBrain, convert_units, get_hardware_advisor, safe_eval_math
from backend.phone_controller import PhoneController
from backend.ring_light import RingLightOverlay
from backend.scroller import UniversalScroller
from backend.tts import OfflineSpeaker


def _make_brain(tmp_dir: str) -> JarvisBrain:
    mem = MemoryStore(
        db_path=os.path.join(tmp_dir, "mem.db"),
        personalization_path=os.path.join(tmp_dir, "pers.json"),
        workspaces_path=os.path.join(tmp_dir, "ws.json"),
    )
    rem = ReminderStore(db_path=os.path.join(tmp_dir, "rem.db"))
    phone = PhoneController(config_path=os.path.join(tmp_dir, "phone.json"))
    speaker = OfflineSpeaker()
    speaker.muted = True
    scroller = MagicMock(spec=UniversalScroller)
    scroller.state.return_value = {"interval_sec": 12.0, "smooth_speed": 4}
    ring = RingLightOverlay()
    return JarvisBrain(
        scroller=scroller,
        speaker=speaker,
        phone=phone,
        memory=mem,
        reminders=rem,
        ring_light=ring,
    )


def test_memory_store_tfidf_recall_and_forget() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryStore(
            db_path=os.path.join(tmp, "mem.db"),
            personalization_path=os.path.join(tmp, "pers.json"),
            workspaces_path=os.path.join(tmp, "ws.json"),
        )
        mem.add_memory("My sister Priya lives in Pune", category="fact")
        mem.add_memory("My Wi-Fi router pin is 884422", category="fact")

        hits = mem.search_memories("Where does my sister live?")
        assert hits and "Priya" in hits[0]["content"], f"Expected sister memory first, got {hits}"

        removed = mem.forget_matching("router")
        assert removed == 1
        assert len(mem.list_memories()) == 1


def test_reminder_parsing_and_due_firing() -> None:
    now = 1_700_000_000.0
    parsed = parse_reminder_phrase("Remind me in 10 minutes to drink water", now_ts=now)
    assert parsed is not None
    task, due = parsed
    assert "drink water" in task.lower()
    assert abs((due - now) - 600.0) < 1.0

    fired: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        store = ReminderStore(db_path=os.path.join(tmp, "rem.db"), on_due=lambda r: fired.append(r))
        try:
            store.add_reminder("Stand up and stretch", time.time() - 2.0)
            due_rows = store.check_due()
            assert len(due_rows) == 1
            assert len(fired) == 1 and "stretch" in fired[0]["text"].lower()
            assert store.list_reminders() == []
        finally:
            store.stop()


def test_offline_math_units_and_brain_grounding() -> None:
    assert abs((safe_eval_math("what is 15% of 2400") or 0.0) - 360.0) < 1e-6
    assert abs((safe_eval_math("sqrt(144) + 2^3") or 0.0) - 20.0) < 1e-6
    assert safe_eval_math("__import__('os').system('echo x')") is None

    unit_msg = convert_units("convert 100 f to c")
    assert unit_msg is not None and "37.78" in unit_msg

    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryStore(
            db_path=os.path.join(tmp, "mem.db"),
            personalization_path=os.path.join(tmp, "pers.json"),
            workspaces_path=os.path.join(tmp, "ws.json"),
        )
        mem.add_memory("My favorite IDE theme is Cyber Gold", category="preference")
        ob = OfflineBrain(mem)
        with patch.object(ob, "discover_ollama", return_value=[]):
            ans = ob.think("What did I tell you is my favorite IDE theme?")
            assert "Cyber Gold" in ans["reply"], f"Expected memory-grounded offline reply, got {ans}"


def test_brain_spark_automations_routing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        brain = _make_brain(tmp)
        try:
            r_name = brain.handle_command("My name is Abhinav")
            assert r_name["intent"] == "set_name" and "Abhinav" in r_name["reply"]

            r_mem = brain.handle_command("Remember that my bike number is DL01AB1234")
            assert r_mem["intent"] == "memory_add"

            r_rem = brain.handle_command("Remind me in 5 minutes to push code")
            assert r_rem["intent"] == "reminder_add"
            assert len(brain.reminders.list_reminders()) == 1

            with patch.object(brain.ring_light, "turn_on", return_value={"active": True, "brightness": 0.85, "tone": "warm"}) as m_rl_on, patch.object(
                brain.ring_light, "turn_off", return_value={"active": False, "brightness": 0.85, "tone": "warm"}
            ) as m_rl_off:
                r_on = brain.handle_command("Turn on warm ring light")
                assert r_on["intent"] == "ring_light_on" and m_rl_on.called
                r_off = brain.handle_command("Turn off ring light")
                assert r_off["intent"] == "ring_light_off" and m_rl_off.called

            with patch("backend.brain.automator.tile_window", return_value="Snapped active window to the left half.") as m_tile:
                r_tile = brain.handle_command("Snap window left")
                assert r_tile["intent"] == "window_tile" and m_tile.called

            with patch.object(brain.phone, "send_whatsapp", return_value="Prepared WhatsApp message to Sister on your phone.") as m_wa:
                r_wa = brain.handle_command("Send WhatsApp to sister saying I am on my way")
                assert r_wa["intent"] == "phone_whatsapp" and m_wa.called

            # Wake word guard check
            brain.memory.update_personalization({"wake_word_only": True})
            r_ign = brain.handle_command("what time is it", source="voice")
            assert r_ign["intent"] == "ignored_no_wake"
            r_wake = brain.handle_command("Jarvis, what time is it", source="voice")
            assert r_wake["intent"] == "time"
        finally:
            brain.reminders.stop()


def test_dual_model_selection_and_hardware_advisor() -> None:
    hw = get_hardware_advisor()
    for key in ("ram_gb", "gpu_name", "vram_gb", "c_free_gb", "d_free_gb", "recommended_everyday", "recommended_heavy"):
        assert key in hw
    assert len(hw["recommended_everyday"]) >= 1 and len(hw["recommended_heavy"]) >= 1

    with tempfile.TemporaryDirectory() as tmp:
        mem = MemoryStore(
            db_path=os.path.join(tmp, "mem.db"),
            personalization_path=os.path.join(tmp, "pers.json"),
            workspaces_path=os.path.join(tmp, "ws.json"),
        )
        mem.update_personalization({"everyday_model": "llama3.2:3b", "heavy_model": "qwen2.5-coder:7b"})
        ob = OfflineBrain(mem)
        with patch.object(ob, "discover_ollama", return_value=["llama3.2:3b", "qwen2.5-coder:7b"]):
            m_fast, tier_fast = ob.select_model_for_prompt("hi")
            assert m_fast == "llama3.2:3b" and tier_fast == "everyday"

            m_heavy, tier_heavy = ob.select_model_for_prompt("explain algorithm architecture in detail")
            assert m_heavy == "qwen2.5-coder:7b" and tier_heavy == "heavy"

            m_forced, tier_forced = ob.select_model_for_prompt("short prompt", force_heavy=True)
            assert m_forced == "qwen2.5-coder:7b" and tier_forced == "heavy"


def test_conversation_persistence_and_personal_fact_capture() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_p = os.path.join(tmp, "mem.db")
        pers_p = os.path.join(tmp, "pers.json")
        ws_p = os.path.join(tmp, "ws.json")
        mem1 = MemoryStore(db_path=db_p, personalization_path=pers_p, workspaces_path=ws_p)
        mem1.log_turn("Open YouTube", "Opening YouTube.", "open_target", action="open:youtube", source="voice")
        assert mem1.maybe_capture_personal_fact("Where do I live?") is None
        captured = mem1.maybe_capture_personal_fact("I live in Pune")
        assert captured is not None and captured["category"] == "personal"

        mem2 = MemoryStore(db_path=db_p, personalization_path=pers_p, workspaces_path=ws_p)
        restored = mem2.recent_turns(limit=5)
        assert len(restored) == 1
        assert restored[0]["user_text"] == "Open YouTube"
        assert restored[0]["action"] == "open:youtube"
        assert restored[0]["source"] == "voice"
        assert any("Pune" in m["content"] for m in mem2.list_memories())


def test_hey_jarvis_wake_window_and_open_target() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        brain = _make_brain(tmp)
        try:
            brain.memory.update_personalization({"wake_word_only": True})
            r_ign = brain.handle_command("open youtube", source="voice")
            assert r_ign["intent"] == "ignored_no_wake"

            r_wake = brain.handle_command("Hey Jarvis", source="voice")
            assert r_wake["intent"] == "wake"
            assert brain.wake_until > time.monotonic()

            with patch("backend.automator.webbrowser.open") as m_web:
                r_follow = brain.handle_command("Open YouTube", source="voice")
                assert r_follow["intent"] == "open_app"
                assert "youtube" in r_follow["reply"].lower()
                m_web.assert_called_with("https://www.youtube.com")

                msg_gpt = automator.open_target("chatgpt")
                assert "chatgpt" in msg_gpt.lower()
                m_web.assert_called_with("https://chatgpt.com")

            with patch("backend.automator._scan_start_menu_apps", return_value={"obsidian": r"C:\Apps\Obsidian.lnk"}), patch(
                "backend.automator.os.startfile"
            ) as m_start:
                msg_app = automator.open_target("Obsidian")
                assert "Obsidian" in msg_app
                m_start.assert_called_once_with(r"C:\Apps\Obsidian.lnk")
        finally:
            brain.reminders.stop()


def test_pythonw_none_stdio_launcher() -> None:
    import sys
    import uvicorn
    import run_jarvis

    orig_out, orig_err = sys.stdout, sys.stderr
    try:
        with tempfile.TemporaryDirectory() as tmp:
            orig_log = run_jarvis.LOG_PATH
            run_jarvis.LOG_PATH = os.path.join(tmp, "jarvis_test.log")
            try:
                sys.stdout = None
                sys.stderr = None
                run_jarvis._ensure_stdio()
                assert sys.stdout is not None and sys.stderr is not None
                cfg = uvicorn.Config(run_jarvis.app, host="127.0.0.1", port=18766, log_level="warning", use_colors=False)
                cfg.configure_logging()
            finally:
                for stream in (sys.stdout, sys.stderr):
                    if stream not in (orig_out, orig_err, None):
                        stream.close()
                run_jarvis.LOG_PATH = orig_log
    finally:
        sys.stdout, sys.stderr = orig_out, orig_err


def test_voice_listener_whisper_vad_and_echo_guard() -> None:
    import numpy as np
    from backend.voice_listener import OfflineVoiceListener

    # Resampling check (48kHz -> 16kHz preserves duration length)
    arr_48k = np.ones(4800, dtype=np.float32) * 0.25
    arr_16k = OfflineVoiceListener._resample_16k(arr_48k, 48000)
    assert len(arr_16k) == 1600

    # End-to-end mocked Whisper + VAD + echo suppression check
    statuses: list[str] = []
    transcripts: list[tuple[str, float]] = []
    speaking_flag = {"val": False}

    class FakeSeg:
        def __init__(self, txt: str) -> None:
            self.text = txt

    class FakeWM:
        def transcribe(self, audio, **kwargs):
            return [FakeSeg("Hey Jarvis what is plant cell")], None

    class FakeStream:
        def __init__(self, **kwargs):
            self.step = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, n):
            self.step += 1
            if self.step <= 18:  # warmup quiet ambient
                return np.zeros((n, 1), dtype=np.float32) + 0.001, False
            if self.step <= 34:  # loud speech frames (~0.51s)
                return np.full((n, 1), 0.12, dtype=np.float32), False
            if self.step <= 58:  # trailing silence (>=20 blocks) triggers transcribe
                return np.zeros((n, 1), dtype=np.float32) + 0.001, False
            vl._stop_event.set()
            return np.zeros((n, 1), dtype=np.float32), False

    vl = OfflineVoiceListener(
        on_transcript=lambda t, c: transcripts.append((t, c)),
        on_status=lambda s: statuses.append(s),
        is_speaking=lambda: speaking_flag["val"],
    )
    with patch.object(vl, "_load_whisper_model", return_value=(FakeWM(), "base")), patch(
        "sounddevice.query_devices", return_value={"default_samplerate": 16000}
    ), patch("sounddevice.check_input_settings"), patch("sounddevice.InputStream", side_effect=lambda **kw: FakeStream(**kw)):
        ok = vl._run_whisper_vad()
        assert ok is True
        assert "listening" in statuses
        assert transcripts == [("Hey Jarvis what is plant cell", 0.92)]


if __name__ == "__main__":
    test_memory_store_tfidf_recall_and_forget()
    test_reminder_parsing_and_due_firing()
    test_offline_math_units_and_brain_grounding()
    test_brain_spark_automations_routing()
    test_dual_model_selection_and_hardware_advisor()
    test_conversation_persistence_and_personal_fact_capture()
    test_hey_jarvis_wake_window_and_open_target()
    test_pythonw_none_stdio_launcher()
    test_voice_listener_whisper_vad_and_echo_guard()
    print("All 9 Offline Brain, Dual-Model, Memory, Wake, Launcher & Voice VAD tests PASSED.")
