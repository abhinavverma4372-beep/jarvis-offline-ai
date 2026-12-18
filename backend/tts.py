"""Thread-safe offline Windows SAPI5 text-to-speech engine with voice & rate personalization."""

import queue
import threading
from typing import Any, Callable, Optional


class OfflineSpeaker:
    """Queued background TTS speaker so voice output never blocks the event loop."""

    def __init__(self, on_state: Optional[Callable[[bool], None]] = None) -> None:
        self._queue: queue.Queue[Optional[tuple[str, Any]]] = queue.Queue()
        self._on_state = on_state
        self.muted = False
        self.speaking = False
        self.rate = 178
        self.voice_name = ""
        self.available_voices: list[str] = []
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def speak(self, text: str) -> None:
        if self.muted or not text.strip():
            return
        self._queue.put(("say", text.strip()))

    def configure(self, voice_name: Optional[str] = None, rate: Optional[int] = None) -> None:
        if voice_name is not None:
            self.voice_name = voice_name.strip()
        if rate is not None:
            self.rate = max(120, min(240, int(rate)))
        self._queue.put(("config", (self.voice_name, self.rate)))

    def _set_speaking(self, state: bool) -> None:
        self.speaking = state
        if self._on_state:
            try:
                self._on_state(state)
            except Exception:
                pass

    def _worker(self) -> None:
        voices: list[Any] = []
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", 0.95)
            voices = engine.getProperty("voices") or []
            self.available_voices = [str(v.name) for v in voices]
            for v in voices:
                if "david" in v.name.lower() or "hazel" in v.name.lower() or "george" in v.name.lower():
                    engine.setProperty("voice", v.id)
                    self.voice_name = str(v.name)
                    break
        except Exception:
            engine = None

        while True:
            item = self._queue.get()
            if item is None:
                break
            kind, payload = item
            if kind == "config" and engine is not None:
                v_hint, r_val = payload
                try:
                    engine.setProperty("rate", r_val)
                    if v_hint:
                        for v in voices:
                            if v_hint.lower() in v.name.lower():
                                engine.setProperty("voice", v.id)
                                break
                except Exception:
                    pass
                continue
            if self.muted or engine is None or kind != "say":
                continue
            self._set_speaking(True)
            try:
                engine.say(payload)
                engine.runAndWait()
            except Exception:
                pass
            finally:
                self._set_speaking(False)
