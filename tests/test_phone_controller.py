"""Tests for Android ADB PhoneController and JarvisBrain phone voice intents."""

import os
import tempfile
from unittest.mock import MagicMock, patch

from backend import automator
from backend.brain import JarvisBrain
from backend.phone_controller import PhoneController, find_adb
from backend.scroller import UniversalScroller
from backend.tts import OfflineSpeaker


def _make_controller(tmp_dir: str) -> PhoneController:
    cfg_path = os.path.join(tmp_dir, "phone_config.json")
    return PhoneController(config_path=cfg_path)


def test_adb_binary_detected() -> None:
    adb = find_adb()
    assert adb is not None and os.path.isfile(adb), f"Expected adb.exe to be installed, got {adb}"


def test_phone_unlock_with_pin() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pc = _make_controller(tmp)
        pc.update_config(pin="1234")
        calls: list[list[str]] = []

        def fake_run(args, serial=None, timeout=5.0):
            calls.append(args)
            if args == ["devices", "-l"]:
                return True, "List of devices attached\nRZ8N12345 device model:Pixel_7", ""
            if args == ["shell", "wm", "size"]:
                return True, "Physical size: 1080x2400", ""
            if args == ["shell", "dumpsys", "power"]:
                return True, "Display Power: state=OFF", ""
            if args == ["shell", "dumpsys", "window"]:
                # Locked first, unlocked after PIN entry
                locked_calls = [c for c in calls if c == ["shell", "dumpsys", "window"]]
                val = "true" if len(locked_calls) == 1 else "false"
                return True, f"mDreamingLockscreen={val}", ""
            return True, "", ""

        with patch.object(pc, "_run_adb", side_effect=fake_run), patch("backend.phone_controller.time.sleep"):
            msg = pc.unlock()
            assert msg == "Phone unlocked.", f"Unexpected unlock reply: {msg}"
            assert ["shell", "input", "text", "1234"] in calls
            assert ["shell", "input", "keyevent", "66"] in calls


def test_open_jiohotstar_variants() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pc = _make_controller(tmp)
        launched: list[list[str]] = []

        def fake_run(args, serial=None, timeout=5.0):
            if args == ["devices", "-l"]:
                return True, "List of devices attached\nABC123 device model:OnePlus", ""
            if args == ["shell", "dumpsys", "power"]:
                return True, "Display Power: state=ON", ""
            if args == ["shell", "pm", "list", "packages"]:
                return True, "package:in.startv.hotstar\npackage:com.google.android.youtube", ""
            if args[:2] == ["shell", "monkey"]:
                launched.append(args)
                return True, "Events injected: 1", ""
            return True, "", ""

        with patch.object(pc, "_run_adb", side_effect=fake_run):
            res1 = pc.open_app("JioHotstar in my phone")
            res2 = pc.open_app("Geo Word Star in my phone")
            assert "Opening" in res1 and "Opening" in res2
            assert len(launched) == 2
            assert all("in.startv.hotstar" in cmd for cmd in launched)


def test_call_my_sister_alias_and_brain_routing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pc = _make_controller(tmp)
        pc.update_config(contacts={"sister": "+919876543210"})
        called_cmds: list[list[str]] = []

        def fake_run(args, serial=None, timeout=5.0):
            if args == ["devices", "-l"]:
                return True, "List of devices attached\nABC123 device model:Galaxy_S24", ""
            if args == ["shell", "dumpsys", "power"]:
                return True, "Display Power: state=ON", ""
            if args[:3] == ["shell", "am", "start"]:
                called_cmds.append(args)
                return True, "Starting: Intent { act=android.intent.action.CALL }", ""
            return True, "", ""

        speaker = OfflineSpeaker()
        speaker.muted = True
        scroller = MagicMock(spec=UniversalScroller)
        brain = JarvisBrain(scroller=scroller, speaker=speaker, phone=pc)

        with patch.object(pc, "_run_adb", side_effect=fake_run):
            out_call = brain.handle_command("Call my sister")
            assert out_call["intent"] == "phone_call"
            assert "Sister" in out_call["reply"]
            assert any("tel:+919876543210" in c for c in called_cmds)

            out_unlock = brain.handle_command("Unlock my phone")
            assert out_unlock["intent"] == "phone_unlock"

            out_hotstar = brain.handle_command("Open JioHotstar in my phone")
            assert out_hotstar["intent"] == "phone_open_app"


def test_whatsapp_opens_installed_desktop_app_instead_of_chrome() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pc = _make_controller(tmp)
        pc.update_config(contacts={"sister": "+919876543210"})
        speaker = OfflineSpeaker()
        speaker.muted = True
        scroller = MagicMock(spec=UniversalScroller)
        brain = JarvisBrain(scroller=scroller, speaker=speaker, phone=pc)

        with patch.object(pc, "_active_serial", return_value=(None, "No device")), patch(
            "backend.automator.has_whatsapp_desktop", return_value=True
        ), patch("backend.automator.os.startfile") as m_start, patch("webbrowser.open") as m_web:
            # 1. Generic "send msg on whatsapp" opens WhatsApp Desktop app (not Chrome)
            res_msg = brain.handle_command("send msg on whatsapp")
            assert res_msg["intent"] == "phone_whatsapp"
            assert "WhatsApp Desktop" in res_msg["reply"]
            m_start.assert_called_with("whatsapp:")
            assert not m_web.called

            # 2. "send a message on whatsapp to sister saying hello" pre-fills desktop URI
            res_prefill = brain.handle_command("send message on whatsapp to sister saying hello there")
            assert res_prefill["intent"] == "phone_whatsapp"
            assert "WhatsApp Desktop" in res_prefill["reply"]
            assert m_start.call_args.args[0] == "whatsapp://send?phone=919876543210&text=hello%20there"
            assert not m_web.called

            # 3. "open whatsapp" opens WhatsApp Desktop (not web.whatsapp.com in Chrome)
            res_open = automator.open_target("whatsapp")
            assert "WhatsApp Desktop" in res_open
            m_start.assert_called_with("whatsapp:")
            assert not m_web.called

            # 4. Explicit "on my laptop" forces desktop even if a phone is connected
            with patch.object(pc, "_active_serial", return_value=("ABC123", None)):
                res_laptop = brain.handle_command("send hi to sister on whatsapp on my laptop")
                assert res_laptop["intent"] == "phone_whatsapp"
                assert "WhatsApp Desktop" in res_laptop["reply"]
                assert m_start.call_args.args[0] == "whatsapp://send?phone=919876543210&text=hi"


if __name__ == "__main__":
    test_adb_binary_detected()
    test_phone_unlock_with_pin()
    test_open_jiohotstar_variants()
    test_call_my_sister_alias_and_brain_routing()
    test_whatsapp_opens_installed_desktop_app_instead_of_chrome()
    print("All 5 Phone Controller & WhatsApp Desktop tests PASSED.")
