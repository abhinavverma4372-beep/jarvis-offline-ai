"""Thread-safe offline Windows SAPI5 text-to-speech engine."""

import queue
import threading
from typing import Callable, Optional


class OfflineSpeaker:
    """Queued background TTS speaker so voice output never blocks the event loop."""

    def __init__(self, on_state: Optional[Callable[[bool], None]] = None) -> None:
        self._queue: queue.Queue[Optional[str]] = queue.Queue()
        self._on_state = on_state
        self.muted = False
        self.speaking = False
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def speak(self, text: str) -> None:
        if self.muted or not text.strip():
            return
        self._queue.put(text.strip())

    def _set_speaking(self, state: bool) -> None:
        self.speaking = state
        if self._on_state:
            try:
                self._on_state(state)
            except Exception:
                pass

    def _worker(self) -> None:
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", 178)
            engine.setProperty("volume", 0.95)
            # Prefer Hazel / David / Zira cleanly if present
            voices = engine.getProperty("voices") or []
            for v in voices:
                if "david" in v.name.lower() or "hazel" in v.name.lower():
                    engine.setProperty("voice", v.id)
                    break
        except Exception:
            engine = None

        while True:
            text = self._queue.get()
            if text is None:
                break
            if self.muted or engine is None:
                continue
            self._set_speaking(True)
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception:
                pass
            finally:
                self._set_speaking(False)
