"""Tests covering every feature from all 23 @jarvis_ai_spark Shorts."""

import os
import tempfile
import zipfile
from unittest.mock import MagicMock, patch

from backend import automator, content_generator
from backend.brain import JarvisBrain
from backend.memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from backend.phone_controller import PhoneController
from backend.ring_light import RingLightOverlay
from backend.scroller import UniversalScroller
from backend.tts import OfflineSpeaker


def _make_brain(tmp: str) -> JarvisBrain:
    mem = MemoryStore(
        db_path=os.path.join(tmp, "mem.db"),
        personalization_path=os.path.join(tmp, "pers.json"),
        workspaces_path=os.path.join(tmp, "ws.json"),
    )
    rem = ReminderStore(db_path=os.path.join(tmp, "rem.db"))
    phone = PhoneController(config_path=os.path.join(tmp, "phone.json"))
    speaker = OfflineSpeaker()
    speaker.muted = True
    scroller = MagicMock(spec=UniversalScroller)
    scroller.state.return_value = {"active": False, "interval_sec": 12.0, "smooth_speed": 4}
    ring = RingLightOverlay()
    return JarvisBrain(scroller=scroller, speaker=speaker, phone=phone, memory=mem, reminders=rem, ring_light=ring)


def test_offline_generators_pdf_pptx_image_code() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(content_generator, "PDF_DIR", tmp), patch.object(content_generator, "PPT_DIR", tmp), patch.object(
            content_generator, "IMG_DIR", tmp
        ), patch.object(content_generator, "CODE_DIR", tmp):
            pdf_name, pdf_path = content_generator.generate_pdf("World War", open_file=False)
            assert os.path.isfile(pdf_path) and pdf_name.endswith(".pdf")
            with open(pdf_path, "rb") as f:
                assert f.read(4) == b"%PDF"

            ppt_name, ppt_path = content_generator.generate_pptx("Artificial Intelligence", open_file=False)
            assert os.path.isfile(ppt_path) and ppt_name.endswith(".pptx")
            with zipfile.ZipFile(ppt_path, "r") as zf:
                names = zf.namelist()
                assert "[Content_Types].xml" in names and "ppt/slides/slide1.xml" in names and "ppt/slides/slide5.xml" in names

            img_name, img_path = content_generator.generate_image("Iron Man", open_file=False)
            assert os.path.isfile(img_path) and img_name.endswith(".png")
            with open(img_path, "rb") as f:
                assert f.read(4) == b"\x89PNG"

            code_name, code_path = content_generator.generate_code_project("Java calculator", open_in_vscode=False)
            assert os.path.isfile(code_path) and code_name == "Calculator.java"
            assert "class Calculator" in open(code_path, encoding="utf-8").read()


def test_hinglish_alarm_and_friend_call() -> None:
    parsed = parse_reminder_phrase("4 second ke baad alarm lagao", now_ts=1000.0)
    assert parsed is not None and abs((parsed[1] - 1000.0) - 4.0) < 0.1

    with tempfile.TemporaryDirectory() as tmp:
        brain = _make_brain(tmp)
        try:
            brain.memory.add_memory("Mere dost ka naam Naved hai", category="fact")
            r_who = brain.handle_command("Mere dost ka naam kya hai?")
            assert "Naved" in r_who["reply"]

            with patch.object(brain.phone, "call_contact", return_value="Calling Naved on your phone.") as m_call:
                r_call = brain.handle_command("Mere dost ko call karo")
                assert r_call["intent"] == "phone_call"
                m_call.assert_called_with("Naved")
        finally:
            brain.reminders.stop()


def test_workspace_undo_maps_search_power_3d_battery() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        brain = _make_brain(tmp)
        try:
            # 3D Viewport & Custom Any-Object GLB Hologram Generation & Nav
            r3d = brain.handle_command("Generate 3D model of Iron Man Mark 85")
            assert r3d["intent"] == "open_3d_viewport" and r3d["ui_command"] == "viewport3d:Iron Man Mark 85"
            r_jet = brain.handle_command("Generate 3D hologram of a fighter jet")
            assert r_jet["intent"] == "generate_3d_model"
            assert r_jet["artifact"]["type"] == "model3d" and r_jet["artifact"]["name"].endswith(".glb")
            assert r_jet["ui_command"].startswith("viewport3d:/api/generated/models/")
            rnav = brain.handle_command("Open chat")
            assert rnav["ui_command"] == "nav:chat"

            # Workspace + Undo
            with patch("backend.brain.automator.open_workspace_bundle", return_value=("Launched workspace (2 items).", [99999])):
                r_ws = brain.handle_command("Open test workspace")
                assert r_ws["intent"] == "open_workspace"
            with patch("backend.brain.subprocess.run") as m_kill:
                r_undo = brain.handle_command("Undo")
                assert r_undo["intent"] == "undo" and m_kill.called

            # Maps, Amazon, Books, Music
            with patch("backend.automator.webbrowser.open") as m_web:
                brain.handle_command("Route from Goa to Mumbai")
                assert "google.com/maps/dir/goa/mumbai" in m_web.call_args[0][0].lower()
                brain.handle_command("Find a good laptop stand on Amazon")
                assert "amazon.in/s?k=" in m_web.call_args[0][0].lower()
                brain.handle_command("Search in Google book of Python for beginners")
                assert "tbm=bks" in m_web.call_args[0][0].lower()
                brain.handle_command("Play music")
                assert "music.youtube.com" in m_web.call_args[0][0].lower()

            # Full brightness & Battery
            with patch("backend.brain.automator.set_brightness", return_value="Display brightness set to 100 percent.") as m_br:
                r_br = brain.handle_command("Full brightness")
                m_br.assert_called_with(level=100)
                assert "100" in r_br["reply"]

            with patch("backend.brain.automator.get_telemetry", return_value={"cpu_percent": 12.0, "ram_percent": 45.0, "battery_percent": 49.0, "battery_time_str": "1 hours and 35 minutes"}):
                r_bat = brain.handle_command("Check battery")
                assert "49 percent" in r_bat["reply"] and "1 hours and 35 minutes" in r_bat["reply"]

            # Safe shutdown + Undo abort + Panic stop
            with patch("backend.brain.automator.schedule_power", return_value="PC shutdown scheduled in 15 seconds."), patch(
                "backend.brain.automator.abort_power", return_value="Cancelled scheduled PC shutdown or restart."
            ) as m_abort:
                brain.handle_command("Shut down my PC")
                r_ab = brain.handle_command("Undo")
                assert m_abort.called and "Cancelled" in r_ab["reply"]
                r_pan = brain.handle_command("Panic stop")
                assert r_pan["ui_command"] == "panic"
        finally:
            brain.reminders.stop()


if __name__ == "__main__":
    test_offline_generators_pdf_pptx_image_code()
    test_hinglish_alarm_and_friend_call()
    test_workspace_undo_maps_search_power_3d_battery()
    print("All 3 Complete 23-Shorts Feature Suite tests PASSED.")
