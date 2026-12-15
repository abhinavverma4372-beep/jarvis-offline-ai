"""Universal Auto-Scroller with Smart Vision End-of-Short Detection.

Detects when a YouTube Short / Instagram Reel / TikTok ends using live screen
analysis (red seek-bar completion/reset + opening-frame loop matching),
without relying on a fixed timer.
"""

import ctypes
import threading
import time
from typing import Any, Callable, Optional

import pyautogui
from PIL import Image, ImageGrab

pyautogui.FAILSAFE = False


def get_foreground_bbox() -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) of the foreground window, or full screen."""
    screen_w, screen_h = pyautogui.size()
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        rect = ctypes.wintypes.RECT()
        if hwnd and ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            l = max(0, rect.left)
            t = max(0, rect.top)
            r = min(screen_w, rect.right)
            b = min(screen_h, rect.bottom)
            if r - l >= 300 and b - t >= 300:
                return (l, t, r, b)
    except Exception:
        pass
    return (0, 0, screen_w, screen_h)


def detect_red_bar_progress(img: Image.Image) -> Optional[float]:
    """Detect a thin horizontal red YouTube Shorts progress bar near the bottom edge.

    Requires a thin line (<= 8px tall) of saturated red so red/orange video content
    does not false-trigger as a progress bar.
    """
    w, h = img.size
    x_start = int(w * 0.25)
    x_end = int(w * 0.75)
    y_start = int(h * 0.86)
    y_end = int(h * 0.98)

    crop = img.crop((x_start, y_start, x_end, y_end)).convert("RGB")
    cw, ch = crop.size
    px = crop.load()

    row_counts: list[int] = []
    row_spans: list[tuple[int, int]] = []
    best_y = -1
    best_row_count = 0

    for y in range(ch):
        row_red = 0
        row_left = cw
        row_right = -1
        for x in range(0, cw, 2):
            r, g, b = px[x, y]
            if r >= 200 and (r - g) >= 110 and (r - b) >= 110:
                row_red += 2
                if x < row_left:
                    row_left = x
                if x > row_right:
                    row_right = x
        row_counts.append(row_red)
        row_spans.append((row_left, row_right))
        if row_red > best_row_count:
            best_row_count = row_red
            best_y = y

    if best_row_count < 10 or best_y < 0:
        return None

    # Verify this is a thin horizontal seek bar (not a tall red/orange video region)
    thick = sum(1 for c in row_counts if c >= max(10, int(best_row_count * 0.5)))
    if thick > 8:
        return None

    best_left_x, best_right_x = row_spans[best_y]
    if best_right_x <= best_left_x:
        return None

    estimated_player_w = max(140.0, cw * 0.48)
    span = best_right_x - best_left_x
    ratio = min(1.0, max(0.0, span / estimated_player_w))
    return round(ratio, 3)


def to_thumb_bytes(img: Image.Image) -> bytes:
    """Extract center vertical video thumbnail as 32x48 RGB bytes."""
    w, h = img.size
    crop = img.crop((int(w * 0.34), int(h * 0.16), int(w * 0.66), int(h * 0.84)))
    return crop.resize((32, 48), Image.Resampling.BILINEAR).convert("RGB").tobytes()


def frame_mad(a: bytes, b: bytes) -> float:
    """Mean absolute pixel difference (0..255) between two thumbnail byte arrays."""
    if len(a) != len(b) or not a:
        return 255.0
    total = sum(abs(x - y) for x, y in zip(a, b))
    return total / len(a)


class ShortEndDetector:
    """Tracks visual signals for a single Short and fires when the Short finishes."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.started_at = time.monotonic()
        self.opening_frames: list[bytes] = []
        self.prev_frame: Optional[bytes] = None
        self.has_diverged = False
        self.max_bar_progress = 0.0
        self.last_bar_progress: Optional[float] = None
        self.last_similarity = 0.0
        self.static_streak_sec = 0.0
        self.status = "calibrating"
        self.last_trigger_reason = ""

    def step(self, img: Image.Image, dt: float = 0.25) -> tuple[bool, dict[str, Any]]:
        elapsed = time.monotonic() - self.started_at
        thumb = to_thumb_bytes(img)
        bar = detect_red_bar_progress(img)

        if bar is not None:
            self.last_bar_progress = bar
            if bar > self.max_bar_progress:
                self.max_bar_progress = bar

        # Capture opening signature between 0.5s and 1.8s (skip transition animation)
        if 0.5 <= elapsed <= 1.8 and len(self.opening_frames) < 4:
            self.opening_frames.append(thumb)
            self.status = "calibrating"

        # Compute similarity to opening frames and motion vs previous frame
        best_sim = 0.0
        min_open_mad = 255.0
        if self.opening_frames:
            min_open_mad = min(frame_mad(thumb, ref) for ref in self.opening_frames)
            best_sim = max(0.0, min(100.0, (1.0 - min_open_mad / 64.0) * 100.0))
            if min_open_mad >= 12.0 and elapsed >= 1.8:
                self.has_diverged = True

        self.last_similarity = round(best_sim, 1)

        if self.prev_frame is not None:
            inter_mad = frame_mad(thumb, self.prev_frame)
            if inter_mad < 0.75 and self.has_diverged:
                self.static_streak_sec += dt
            else:
                self.static_streak_sec = 0.0
        self.prev_frame = thumb

        if elapsed > 1.8 and self.status == "calibrating":
            self.status = "watching"

        # Trigger 1: Red progress bar reached >= 95% after playing >= 3s
        if elapsed >= 3.0 and bar is not None and bar >= 0.95:
            self.status = "bar_end_detected"
            self.last_trigger_reason = "Progress bar reached end (95%+)"
            return True, self.metrics(elapsed)

        # Trigger 2: Red progress bar filled >= 78% then looped back <= 20%
        if elapsed >= 3.5 and bar is not None and self.max_bar_progress >= 0.78 and bar <= 0.20:
            self.status = "bar_loop_detected"
            self.last_trigger_reason = "Progress bar reset to start"
            return True, self.metrics(elapsed)

        # Trigger 3: Universal visual loop back to opening frame after playing >= 4s
        if elapsed >= 4.0 and self.has_diverged and min_open_mad <= 6.0:
            self.status = "loop_detected"
            self.last_trigger_reason = "Video looped back to opening frame"
            return True, self.metrics(elapsed)

        # Trigger 4: Video paused/ended on static end-card for >= 3.0s after playing
        if elapsed >= 5.0 and self.has_diverged and self.static_streak_sec >= 3.0:
            self.status = "endcard_detected"
            self.last_trigger_reason = "Playback ended on static frame"
            return True, self.metrics(elapsed)

        return False, self.metrics(elapsed)

    def metrics(self, elapsed: Optional[float] = None) -> dict[str, Any]:
        if elapsed is None:
            elapsed = time.monotonic() - self.started_at
        return {
            "detector_status": self.status,
            "elapsed_sec": round(elapsed, 1),
            "bar_progress": round((self.last_bar_progress or 0.0) * 100.0, 0) if self.last_bar_progress is not None else None,
            "loop_similarity": self.last_similarity,
            "has_diverged": self.has_diverged,
            "last_trigger_reason": self.last_trigger_reason,
        }


class UniversalScroller:
    """Hands-free desktop scroller with Smart End-of-Short detection."""

    def __init__(self, on_tick: Optional[Callable[[dict[str, Any]], None]] = None) -> None:
        self.active = False
        self.mode = "smart_shorts"  # "smart_shorts" | "shorts" | "smooth"
        self.interval_sec = 12.0
        self.smooth_speed = 4
        self.countdown = 12.0
        self.scrolls_count = 0
        self.detector = ShortEndDetector()
        self.last_trigger_reason = ""
        self._on_tick = on_tick
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def state(self) -> dict[str, Any]:
        with self._lock:
            vision = self.detector.metrics()
            return {
                "active": self.active,
                "mode": self.mode,
                "interval_sec": self.interval_sec,
                "smooth_speed": self.smooth_speed,
                "countdown": round(self.countdown, 1),
                "scrolls_count": self.scrolls_count,
                "detector_status": vision["detector_status"],
                "elapsed_sec": vision["elapsed_sec"],
                "bar_progress": vision["bar_progress"],
                "loop_similarity": vision["loop_similarity"],
                "has_diverged": vision["has_diverged"],
                "last_trigger_reason": self.last_trigger_reason or vision["last_trigger_reason"],
            }

    def start(self, mode: Optional[str] = None, interval_sec: Optional[float] = None) -> dict[str, Any]:
        with self._lock:
            if mode in ("smart_shorts", "shorts", "smooth"):
                self.mode = mode
            if interval_sec is not None:
                self.interval_sec = max(3.0, min(120.0, float(interval_sec)))
            self.active = True
            self.countdown = self.interval_sec
            self.detector.reset()
        self._notify()
        return self.state()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self.active = False
            self.countdown = self.interval_sec
            self.detector.reset()
        self._notify()
        return self.state()

    def configure(
        self,
        mode: Optional[str] = None,
        interval_sec: Optional[float] = None,
        smooth_speed: Optional[int] = None,
    ) -> dict[str, Any]:
        with self._lock:
            if mode in ("smart_shorts", "shorts", "smooth"):
                self.mode = mode
                if mode == "smart_shorts":
                    self.detector.reset()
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
            self.detector.reset()
        self._notify()

    def prev_short(self) -> None:
        pyautogui.press("up")
        with self._lock:
            self.countdown = self.interval_sec
            self.detector.reset()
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

            if current_mode == "smart_shorts":
                try:
                    bbox = get_foreground_bbox()
                    img = ImageGrab.grab(bbox=bbox)
                    with self._lock:
                        if not self.active or self.mode != "smart_shorts":
                            continue
                        ended, _ = self.detector.step(img, dt=tick)
                        if ended:
                            self.last_trigger_reason = self.detector.last_trigger_reason
                            self.scrolls_count += 1
                            self.detector.reset()
                    if ended:
                        pyautogui.press("down")
                except Exception:
                    pass
                self._notify()

            elif current_mode == "shorts":
                should_advance = False
                with self._lock:
                    self.countdown -= tick
                    if self.countdown <= 0:
                        self.countdown = self.interval_sec
                        self.scrolls_count += 1
                        should_advance = True
                if should_advance:
                    try:
                        pyautogui.press("down")
                    except Exception:
                        pass
                self._notify()

            else:
                try:
                    pyautogui.scroll(-int(speed * 22))
                    with self._lock:
                        self.scrolls_count += 1
                except Exception:
                    pass
                self._notify()
