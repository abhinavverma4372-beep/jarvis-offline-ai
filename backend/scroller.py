"""Universal Auto-Scroller for YouTube Shorts, Reels, TikTok, and Smooth Reading."""

import threading
import time
from typing import Any, Callable, Optional

import pyautogui

pyautogui.FAILSAFE = False


class UniversalScroller:
    """Hands-free desktop scroller controlled by voice or HUD."""

    def __init__(self, on_tick: Optional[Callable[[dict[str, Any]], None]] = None) -> None:
        self.active = False
        self.mode = "shorts"  # "shorts" | "smooth"
        self.interval_sec = 12.0
        self.smooth_speed = 4  # 1..10
        self.countdown = 12.0
        self.scrolls_count = 0
        self._on_tick = on_tick
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self.active,
                "mode": self.mode,
                "interval_sec": self.interval_sec,
                "smooth_speed": self.smooth_speed,
                "countdown": round(self.countdown, 1),
                "scrolls_count": self.scrolls_count,
            }

    def start(self, mode: Optional[str] = None, interval_sec: Optional[float] = None) -> dict[str, Any]:
        with self._lock:
            if mode in ("shorts", "smooth"):
                self.mode = mode
            if interval_sec is not None:
                self.interval_sec = max(3.0, min(120.0, float(interval_sec)))
            self.active = True
            self.countdown = self.interval_sec
        self._notify()
        return self.state()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self.active = False
            self.countdown = self.interval_sec
        self._notify()
        return self.state()

    def configure(self, mode: Optional[str] = None, interval_sec: Optional[float] = None, smooth_speed: Optional[int] = None) -> dict[str, Any]:
        with self._lock:
            if mode in ("shorts", "smooth"):
                self.mode = mode
            if interval_sec is not None:
                self.interval_sec = max(3.0, min(120.0, float(interval_sec)))
                self.countdown = min(self.countdown, self.interval_sec)
            if smooth_speed is not None:
                self.smooth_speed = max(1, min(10, int(smooth_speed)))
        self._notify()
        return self.state()

    def next_short(self) -> None:
        pyautogui.press("down")
        with self._lock:
            self.scrolls_count += 1
            self.countdown = self.interval_sec
        self._notify()

    def prev_short(self) -> None:
        pyautogui.press("up")
        with self._lock:
            self.countdown = self.interval_sec
        self._notify()

    def _notify(self) -> None:
        if self._on_tick:
            try:
                self._on_tick(self.state())
            except Exception:
                pass

    def _loop(self) -> None:
        tick = 0.25
        while not self._stop_event.is_set():
            time.sleep(tick)
            with self._lock:
                if not self.active:
                    continue
                current_mode = self.mode
                speed = self.smooth_speed
                if current_mode == "shorts":
                    self.countdown -= tick
                    should_advance = self.countdown <= 0
                    if should_advance:
                        self.countdown = self.interval_sec
                        self.scrolls_count += 1
                else:
                    should_advance = False
                    self.scrolls_count += 1

            if current_mode == "shorts":
                if should_advance:
                    try:
                        pyautogui.press("down")
                    except Exception:
                        pass
                self._notify()
            else:
                try:
                    pyautogui.scroll(-int(speed * 22))
                except Exception:
                    pass
                self._notify()
