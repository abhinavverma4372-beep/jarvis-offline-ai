"""Universal Screen-Scanning Auto-Scroller for YouTube Shorts, Reels, TikTok & Feeds.

Automatically locates the active playing video region anywhere in the foreground
window, tracks both seek-bar progress/resets and rolling Pearson-correlated
video loop frames, and scrolls cleanly via mouse wheel over the video player.
"""

import ctypes
import ctypes.wintypes
import math
import threading
import time
from typing import Any, Callable, Optional

import pyautogui
from PIL import Image, ImageGrab

pyautogui.FAILSAFE = False


def enable_dpi_awareness() -> None:
    """Ensure GetWindowRect, pyautogui, and ImageGrab use identical physical pixels."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


enable_dpi_awareness()


def get_foreground_info() -> tuple[tuple[int, int, int, int], str]:
    """Return ((left, top, right, bottom), window_title) of foreground window."""
    screen_w, screen_h = pyautogui.size()
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        rect = ctypes.wintypes.RECT()
        title = ""
        if hwnd:
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
            if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                l = max(0, rect.left)
                t = max(0, rect.top)
                r = min(screen_w, rect.right)
                b = min(screen_h, rect.bottom)
                if r - l >= 300 and b - t >= 300:
                    return (l, t, r, b), title
    except Exception:
        pass
    return (0, 0, screen_w, screen_h), ""


def get_foreground_bbox() -> tuple[int, int, int, int]:
    bbox, _ = get_foreground_info()
    return bbox


def to_grid_bytes(img: Image.Image, box: tuple[float, float, float, float]) -> bytes:
    """Extract normalized crop (x0, y0, x1, y1 in 0..1) as 32x48 RGB bytes."""
    w, h = img.size
    crop = img.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))
    return crop.resize((32, 48), Image.Resampling.BILINEAR).convert("RGB").tobytes()


def to_thumb_bytes(img: Image.Image) -> bytes:
    return to_grid_bytes(img, (0.30, 0.14, 0.70, 0.86))


def frame_mad(a: bytes, b: bytes) -> float:
    if len(a) != len(b) or not a:
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def frame_correlation(a: bytes, b: bytes) -> float:
    """Zero-mean normalized cross-correlation in [-1.0, 1.0]. Robust to brightness/overlay shifts."""
    n = len(a)
    if n != len(b) or n == 0:
        return 0.0
    mean_a = sum(a) / n
    mean_b = sum(b) / n
    num = 0.0
    den_a = 0.0
    den_b = 0.0
    for x, y in zip(a, b):
        da = x - mean_a
        db = y - mean_b
        num += da * db
        den_a += da * da
        den_b += db * db
    denom = math.sqrt(den_a * den_b)
    if denom < 1e-6:
        return 1.0 if frame_mad(a, b) < 2.0 else 0.0
    return num / denom


def detect_seek_bar(img: Image.Image, box: tuple[float, float, float, float]) -> Optional[tuple[int, int, int]]:
    """Detect a thin horizontal progress bar along the bottom 16% of `box`.

    Supports both YouTube Shorts bright red bar and Instagram/TikTok bright white bar
    over a dark player bottom edge. Returns (span_px, min_x, max_x) or None.
    """
    w, h = img.size
    x0 = int(w * max(0.0, box[0] - 0.05))
    x1 = int(w * min(1.0, box[2] + 0.05))
    y0 = int(h * max(0.0, box[3] - 0.14))
    y1 = int(h * min(1.0, box[3] + 0.04))
    if x1 - x0 < 80 or y1 - y0 < 12:
        return None

    crop = img.crop((x0, y0, x1, y1)).convert("RGB")
    cw, ch = crop.size
    px = crop.load()

    row_counts: list[int] = []
    row_spans: list[tuple[int, int]] = []
    best_y = -1
    best_count = 0

    for y in range(ch):
        cnt = 0
        lx = cw
        rx = -1
        for x in range(0, cw, 2):
            r, g, b = px[x, y]
            if r >= 190 and (r - g) >= 100 and (r - b) >= 100:
                cnt += 2
                if x < lx:
                    lx = x
                if x > rx:
                    rx = x
        row_counts.append(cnt)
        row_spans.append((lx, rx))
        if cnt > best_count:
            best_count = cnt
            best_y = y

    if best_count < 12 or best_y < 0:
        return None

    # Require a thin bar (<= 10px thick) so red artwork doesn't false-trigger
    thick = sum(1 for c in row_counts if c >= max(10, int(best_count * 0.5)))
    if thick > 10:
        return None

    lx, rx = row_spans[best_y]
    span = rx - lx
    if span <= 8:
        return None
    return (span, x0 + lx, x0 + rx)


def detect_red_bar_progress(img: Image.Image) -> Optional[float]:
    """Compatibility helper returning normalized 0..1 progress across center band."""
    res = detect_seek_bar(img, (0.28, 0.14, 0.72, 0.90))
    if not res:
        return None
    span, _, _ = res
    est_w = max(140.0, img.size[0] * 0.24)
    return round(min(1.0, span / est_w), 3)


class ShortEndDetector:
    """Scans the screen, locks onto the playing video region, and fires on video end."""

    # Candidate vertical/center video regions (handles centered, left-sidebar, right-shifted layouts)
    CANDIDATE_BOXES: list[tuple[float, float, float, float]] = [
        (0.32, 0.12, 0.68, 0.88),  # Standard centered Shorts / Reels
        (0.42, 0.12, 0.78, 0.88),  # Shifted right (YouTube Studio / Scorecard / left sidebar)
        (0.20, 0.12, 0.56, 0.88),  # Shifted left
        (0.10, 0.12, 0.90, 0.88),  # Wide / split-screen fallback
    ]

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.started_at = time.monotonic()
        self.active_box: tuple[float, float, float, float] = self.CANDIDATE_BOXES[0]
        self.box_locked = False
        self.box_motion: list[float] = [0.0] * len(self.CANDIDATE_BOXES)
        self.prev_candidates: list[Optional[bytes]] = [None] * len(self.CANDIDATE_BOXES)
        self.pre_lock_history: list[list[tuple[float, bytes]]] = [[] for _ in self.CANDIDATE_BOXES]

        self.history: list[tuple[float, bytes]] = []  # (elapsed, rgb_thumb)
        self.prev_thumb: Optional[bytes] = None
        self.max_inter_mad = 0.0
        self.has_motion = False

        self.max_bar_span = 0
        self.last_bar_span: Optional[int] = None
        self.bar_disappear_streak = 0
        self.last_similarity = 0.0
        self.static_streak_sec = 0.0
        self.status = "calibrating"
        self.last_trigger_reason = ""

    def _update_video_region(self, img: Image.Image, elapsed: float) -> None:
        if self.box_locked:
            return
        for idx, box in enumerate(self.CANDIDATE_BOXES):
            th = to_grid_bytes(img, box)
            prev = self.prev_candidates[idx]
            if prev is not None:
                self.box_motion[idx] += frame_mad(th, prev)
            self.prev_candidates[idx] = th
            if elapsed >= 0.4:
                self.pre_lock_history[idx].append((elapsed, th))

        if elapsed >= 1.25:
            # Prefer the specific vertical slice (0..2) unless wide box is dramatically higher
            best_idx = max(range(3), key=lambda i: self.box_motion[i])
            if self.box_motion[best_idx] < 4.0 and self.box_motion[3] > 8.0:
                best_idx = 3
            self.active_box = self.CANDIDATE_BOXES[best_idx]
            self.history = list(self.pre_lock_history[best_idx])
            self.pre_lock_history = []
            self.box_locked = True
            self.status = "watching"

    def step(self, img: Image.Image, dt: float = 0.25) -> tuple[bool, dict[str, Any]]:
        elapsed = time.monotonic() - self.started_at
        self._update_video_region(img, elapsed)

        thumb = to_grid_bytes(img, self.active_box)
        bar_info = detect_seek_bar(img, self.active_box)

        if bar_info is not None:
            span, _, _ = bar_info
            self.last_bar_span = span
            self.bar_disappear_streak = 0
            if span > self.max_bar_span:
                self.max_bar_span = span
        elif self.last_bar_span is not None:
            self.bar_disappear_streak += 1

        if self.prev_thumb is not None:
            inter_mad = frame_mad(thumb, self.prev_thumb)
            if inter_mad > 3.5:
                self.has_motion = True
            if inter_mad < 0.9 and self.has_motion:
                self.static_streak_sec += dt
            else:
                self.static_streak_sec = 0.0
        self.prev_thumb = thumb

        # Record rolling history once locked (keep up to ~75s at 4Hz)
        if self.box_locked and elapsed >= 0.4:
            self.history.append((elapsed, thumb))
            if len(self.history) > 300:
                self.history.pop(0)

        # Check rolling loop similarity against frames from >= 3.8s ago
        best_corr = 0.0
        best_past_mad = 255.0
        diverged_from_past = False

        if len(self.history) >= 3:
            # Measure max divergence across the current video so far
            first_ref = self.history[0][1]
            for past_t, past_thumb in self.history:
                d_first = frame_mad(past_thumb, first_ref)
                if d_first >= 12.0:
                    diverged_from_past = True
                if elapsed - past_t >= 3.8:
                    corr = frame_correlation(thumb, past_thumb)
                    mad = frame_mad(thumb, past_thumb)
                    if corr > best_corr:
                        best_corr = corr
                    if mad < best_past_mad:
                        best_past_mad = mad

        self.last_similarity = round(max(0.0, best_corr * 100.0), 1)
        if elapsed > 1.5 and self.status == "calibrating":
            self.status = "watching"

        # Trigger 1: Seek bar filled >= 140px and suddenly reset <= 28% of its peak width
        if elapsed >= 3.0 and self.max_bar_span >= 120:
            if bar_info is not None and bar_info[0] <= self.max_bar_span * 0.28:
                self.status = "bar_loop_detected"
                self.last_trigger_reason = f"Seek bar reset ({self.max_bar_span}px -> {bar_info[0]}px)"
                return True, self.metrics(elapsed)

        # Trigger 2: Seek bar reached full estimated player width (>= 94% of active box width)
        player_est_px = max(160.0, img.size[0] * (self.active_box[2] - self.active_box[0]) * 0.72)
        if elapsed >= 3.2 and bar_info is not None and bar_info[0] >= player_est_px * 0.94:
            self.status = "bar_end_detected"
            self.last_trigger_reason = "Progress bar reached end"
            return True, self.metrics(elapsed)

        # Trigger 3: Universal visual loop back to earlier frame (YouTube Shorts / Reels / TikTok)
        if elapsed >= 4.2 and diverged_from_past and (best_corr >= 0.90 or best_past_mad <= 9.5):
            self.status = "loop_detected"
            self.last_trigger_reason = f"Video looped ({self.last_similarity}% match)"
            return True, self.metrics(elapsed)

        # Trigger 4: Video ended & paused on static end-card for >= 2.8s
        if elapsed >= 5.0 and diverged_from_past and self.static_streak_sec >= 2.8:
            self.status = "endcard_detected"
            self.last_trigger_reason = "Playback stopped on end frame"
            return True, self.metrics(elapsed)

        return False, self.metrics(elapsed)

    def metrics(self, elapsed: Optional[float] = None) -> dict[str, Any]:
        if elapsed is None:
            elapsed = time.monotonic() - self.started_at
        bar_pct = None
        if self.last_bar_span is not None and self.max_bar_span > 0:
            bar_pct = round(min(100.0, (self.last_bar_span / max(180, self.max_bar_span)) * 100.0), 0)
        return {
            "detector_status": self.status,
            "elapsed_sec": round(elapsed, 1),
            "bar_progress": bar_pct,
            "loop_similarity": self.last_similarity,
            "has_diverged": self.has_motion,
            "active_box": [round(v, 2) for v in self.active_box],
            "last_trigger_reason": self.last_trigger_reason,
        }


class UniversalScroller:
    """Hands-free desktop scroller with Smart Screen-Scanning End-of-Short detection."""

    def __init__(self, on_tick: Optional[Callable[[dict[str, Any]], None]] = None) -> None:
        self.active = False
        self.mode = "smart_shorts"  # "smart_shorts" | "shorts" | "smooth"
        self.scroll_method = "wheel"  # "wheel" | "down_key"
        self.interval_sec = 12.0
        self.smooth_speed = 4
        self.countdown = 12.0
        self.scrolls_count = 0
        self.detector = ShortEndDetector()
        self.last_trigger_reason = ""
        self.cooldown_until = 0.0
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
                "scroll_method": self.scroll_method,
                "interval_sec": self.interval_sec,
                "smooth_speed": self.smooth_speed,
                "countdown": round(self.countdown, 1),
                "scrolls_count": self.scrolls_count,
                "detector_status": vision["detector_status"],
                "elapsed_sec": vision["elapsed_sec"],
                "bar_progress": vision["bar_progress"],
                "loop_similarity": vision["loop_similarity"],
                "has_diverged": vision["has_diverged"],
                "active_box": vision["active_box"],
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
            self.cooldown_until = time.monotonic() + 0.8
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
        scroll_method: Optional[str] = None,
    ) -> dict[str, Any]:
        with self._lock:
            if mode in ("smart_shorts", "shorts", "smooth"):
                self.mode = mode
                if mode == "smart_shorts":
                    self.detector.reset()
            if scroll_method in ("wheel", "down_key"):
                self.scroll_method = scroll_method
            if interval_sec is not None:
                self.interval_sec = max(3.0, min(120.0, float(interval_sec)))
                self.countdown = min(self.countdown, self.interval_sec)
            if smooth_speed is not None:
                self.smooth_speed = max(1, min(10, int(smooth_speed)))
        self._notify()
        return self.state()

    def _perform_advance(self, bbox: tuple[int, int, int, int], active_box: tuple[float, float, float, float], direction: int = -1) -> None:
        """Scroll reliably on YouTube Shorts, Instagram Reels, TikTok, or any browser feed."""
        if self.scroll_method == "down_key":
            pyautogui.press("down" if direction < 0 else "up")
            return

        # Move cursor over the active video player center (without clicking) and scroll wheel
        bw = bbox[2] - bbox[0]
        bh = bbox[3] - bbox[1]
        cx = int(bbox[0] + bw * ((active_box[0] + active_box[2]) * 0.5))
        cy = int(bbox[1] + bh * 0.5)
        try:
            pyautogui.moveTo(cx, cy)
            pyautogui.scroll(600 * direction)
        except Exception:
            pyautogui.press("down" if direction < 0 else "up")

    def next_short(self) -> None:
        bbox, _ = get_foreground_info()
        with self._lock:
            box = self.detector.active_box
            self.scrolls_count += 1
            self.countdown = self.interval_sec
            self.cooldown_until = time.monotonic() + 1.5
            self.detector.reset()
        self._perform_advance(bbox, box, direction=-1)
        self._notify()

    def prev_short(self) -> None:
        bbox, _ = get_foreground_info()
        with self._lock:
            box = self.detector.active_box
            self.countdown = self.interval_sec
            self.cooldown_until = time.monotonic() + 1.5
            self.detector.reset()
        self._perform_advance(bbox, box, direction=1)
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
                in_cooldown = time.monotonic() < self.cooldown_until

            if current_mode == "smart_shorts":
                if in_cooldown:
                    continue
                try:
                    bbox, win_title = get_foreground_info()
                    # Do not hijack or scroll inside the J.A.R.V.I.S. HUD tab itself
                    if "J.A.R.V.I.S." in win_title:
                        with self._lock:
                            self.detector.status = "waiting_for_video_tab"
                        self._notify()
                        continue

                    img = ImageGrab.grab(bbox=bbox)
                    ended = False
                    box_to_scroll = self.detector.active_box
                    with self._lock:
                        if not self.active or self.mode != "smart_shorts":
                            continue
                        ended, _ = self.detector.step(img, dt=tick)
                        if ended:
                            self.last_trigger_reason = self.detector.last_trigger_reason
                            self.scrolls_count += 1
                            box_to_scroll = self.detector.active_box
                            self.cooldown_until = time.monotonic() + 1.6
                            self.detector.reset()
                    if ended:
                        self._perform_advance(bbox, box_to_scroll, direction=-1)
                except Exception:
                    pass
                self._notify()

            elif current_mode == "shorts":
                should_advance = False
                bbox = (0, 0, 1920, 1080)
                with self._lock:
                    self.countdown -= tick
                    if self.countdown <= 0:
                        self.countdown = self.interval_sec
                        self.scrolls_count += 1
                        should_advance = True
                        box_to_scroll = self.detector.active_box
                if should_advance:
                    try:
                        bbox, win_title = get_foreground_info()
                        if "J.A.R.V.I.S." not in win_title:
                            self._perform_advance(bbox, box_to_scroll, direction=-1)
                    except Exception:
                        pass
                self._notify()

            else:
                try:
                    _, win_title = get_foreground_info()
                    if "J.A.R.V.I.S." not in win_title:
                        pyautogui.scroll(-int(speed * 22))
                        with self._lock:
                            self.scrolls_count += 1
                except Exception:
                    pass
                self._notify()
