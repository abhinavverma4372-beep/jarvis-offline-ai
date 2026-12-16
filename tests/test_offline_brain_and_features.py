"""Tests for 100% Offline Brain, SQLite Vector Memory, Reminders, Ring Light & Spark Automations."""

import os
import tempfile
import time
from unittest.mock import MagicMock, patch

from backend.brain import JarvisBrain
from backend.memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from backend.offline_brain import OfflineBrain, convert_units, safe_eval_math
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


if __name__ == "__main__":
    test_memory_store_tfidf_recall_and_forget()
    test_reminder_parsing_and_due_firing()
    test_offline_math_units_and_brain_grounding()
    test_brain_spark_automations_routing()
    print("All 4 Offline Brain, Memory, Reminders & Spark Automation tests PASSED.")
