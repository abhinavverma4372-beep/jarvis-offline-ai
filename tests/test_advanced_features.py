"""Verification suite for Barehands AR navigation, Explode Holograms, WinRT Screen OCR, GPU telemetry & TTS."""

import os
import tempfile

from PIL import Image, ImageDraw, ImageFont

from backend import automator, vision_ocr
from backend.brain import JarvisBrain
from backend.memory_store import MemoryStore, ReminderStore
from backend.scroller import UniversalScroller
from backend.tts import OfflineSpeaker, _clean_for_speech, _enumerate_windows_voice_tokens


class _SilentSpeaker(OfflineSpeaker):
    def speak(self, text: str) -> None:
        self.speaking = False


def test_tts_tokens_and_clean_text() -> None:
    tokens = _enumerate_windows_voice_tokens()
    assert len(tokens) >= 1, "Expected at least one Windows SAPI/OneCore voice token"
    cleaned = _clean_for_speech("Hello **Sir**! ```python\nx=1\n``` Check `#1`.")
    assert "*" not in cleaned and "`" not in cleaned and "Hello Sir!" in cleaned


def test_gpu_telemetry_shape() -> None:
    t = automator.get_telemetry()
    assert "cpu_percent" in t and "ram_percent" in t
    assert "gpu_percent" in t and "gpu_temp_c" in t


def test_offline_winrt_ocr() -> None:
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tmp_path = tf.name
    try:
        img = Image.new("RGB", (640, 160), "white")
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default(size=36) if hasattr(ImageFont, "load_default") else None
        draw.text((30, 45), "JARVIS ONLINE TEST", fill="black", font=font)
        img.save(tmp_path)
        txt = vision_ocr.extract_text_from_image(tmp_path)
        assert "JARVIS" in txt.upper(), f"Unexpected WinRT OCR output: {txt!r}"
    finally:
        if os.path.isfile(tmp_path):
            os.remove(tmp_path)


def test_advanced_brain_intents() -> None:
    with tempfile.TemporaryDirectory() as td:
        mem = MemoryStore(
            db_path=os.path.join(td, "m.db"),
            personalization_path=os.path.join(td, "p.json"),
            workspaces_path=os.path.join(td, "w.json"),
        )
        rem = ReminderStore(db_path=os.path.join(td, "r.db"))
        br = JarvisBrain(
            scroller=UniversalScroller(),
            speaker=_SilentSpeaker(),
            memory=mem,
            reminders=rem,
        )

        r_air = br.handle_command("open barehands camera")
        assert r_air["ui_command"] == "nav:air", r_air

        r_exp = br.handle_command("explode model")
        assert r_exp["ui_command"] == "viewport3d:explode", r_exp

        r_asm = br.handle_command("assemble model")
        assert r_asm["ui_command"] == "viewport3d:assemble", r_asm

        r_cyan = br.handle_command("switch hologram to cyan")
        assert r_cyan["ui_command"] == "holo:cyan", r_cyan

        r_hb = br.handle_command("show 3d hologram of hulkbuster")
        assert r_hb["ui_command"] == "viewport3d:Hulkbuster Mk 44", r_hb

        r_qc = br.handle_command("show 3d hologram of quantum core")
        assert r_qc["ui_command"] == "viewport3d:Quantum Core", r_qc

        r_foc = br.handle_command("start a 15 minute focus timer")
        assert r_foc["action"] == "focus:15m", r_foc
        assert any("Focus session (15m)" in x["text"] for x in rem.list_reminders())

        r_hp = br.handle_command("house party protocol")
        assert r_hp["ui_command"] == "viewport3d:explode", r_hp

        r_hud = br.handle_command("engage suit hud")
        assert r_hud["ui_command"] == "nav:air", r_hud


if __name__ == "__main__":
    test_tts_tokens_and_clean_text()
    test_gpu_telemetry_shape()
    test_offline_winrt_ocr()
    test_advanced_brain_intents()
    print("All 4 Advanced Barehands, Explode, WinRT OCR, GPU & TTS tests PASSED.")
