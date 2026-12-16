"""Offline Double-Clap Acoustic Wake Sensor via sounddevice."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional


class ClapWakeDetector:
    """Listens offline for a crisp double-clap to wake J.A.R.V.I.S. hands-free."""

    def __init__(self, on_double_clap: Callable[[], None], on_status: Optional[Callable[[str], None]] = None) -> None:
        self._on_double_clap = on_double_clap
        self._on_status = on_status
        self.status = "off"  # "off" | "active" | "no_mic" | "error"
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_clap_ts = 0.0
        self._last_trigger_ts = 0.0

    def start(self) -> str:
        if self._thread and self._thread.is_alive():
            return self.status
        self._stop.clear()
        self.status = "active"
        if self._on_status:
            self._on_status("active")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self.status

    def stop(self) -> str:
        self._stop.set()
        self.status = "off"
        if self._on_status:
            self._on_status("off")
        return self.status

    def _run(self) -> None:
        try:
            import numpy as np
            import sounddevice as sd

            samplerate = 16000
            blocksize = 1024

            def callback(indata: Any, frames: int, time_info: Any, status_flags: Any) -> None:
                if self._stop.is_set():
                    return
                peak = float(np.max(np.abs(indata)))
                now = time.monotonic()
                if peak >= 0.42 and (now - self._last_trigger_ts) > 2.2:
                    dt = now - self._last_clap_ts
                    if 0.14 <= dt <= 0.65:
                        self._last_trigger_ts = now
                        self._last_clap_ts = 0.0
                        threading.Thread(target=self._on_double_clap, daemon=True).start()
                    elif dt > 0.12:
                        self._last_clap_ts = now

            with sd.InputStream(samplerate=samplerate, channels=1, blocksize=blocksize, callback=callback):
                while not self._stop.is_set():
                    time.sleep(0.15)
        except Exception as exc:
            err_txt = str(exc).lower()
            self.status = "no_mic" if ("device" in err_txt or "input" in err_txt or "portaudio" in err_txt) else "error"
            if self._on_status:
                self._on_status(self.status)
