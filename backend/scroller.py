"""Exact-Timing Universal Auto-Scroller for YouTube Shorts, Reels, TikTok & Feeds.

Combines two layers:
1. Exact DOM Video Sync (via the bundled Chrome MV3 extension): monitors HTML5
   <video> currentTime/duration at 20Hz and scrolls at the exact end of each Short/Reel.
2. Pure-Screen Vision Scanner (12.5Hz fallback with zero browser setup):
   - Auto-locks onto the active playing video region.
   - Tracks YouTube Shorts red seek-bar + remaining grey track width so it fires
     at exact completion/reset without triggering prematurely.
   - Uses a strict 2-frame sequential opening match for no-bar players (Reels/TikTok)
     so talking-head videos never false-trigger mid-video.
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
pyautogui.PAUSE = 0.0


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


enable_dpi_awareness()


def get_foreground_info() -> tuple[tuple[int, int, int, int], str]:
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
    w, h = img.size
    crop = img.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))
    return crop.resize((32, 48), Image.Resampling.BILINEAR).convert("RGB").tobytes()


def frame_mad(a: bytes, b: bytes) -> float:
    if len(a) != len(b) or not a:
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def frame_correlation(a: bytes, b: bytes) -> float:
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


def detect_seek_bar_metrics(
    img: Image.Image,
    box: tuple[float, float, float, float],
) -> Optional[dict[str, float]]:
    """Detect YouTube Shorts thin red bar and estimate remaining grey/white track.

    Returns {"span_px": int, "progress": float (0..1)} or None if no red bar present.
    """
    w, h = img.size
    x0 = int(w * max(0.0, box[0] - 0.04))
    x1 = int(w * min(1.0, box[2] + 0.04))
    y0 = int(h * max(0.0, box[3] - 0.14))
    y1 = int(h * min(1.0, box[3] + 0.06))
    if x1 - x0 < 80 or y1 - y0 < 10:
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

    if best_count < 10 or best_y < 0:
        return None

    # Must be a thin horizontal seek bar (<= 10px thick) and mostly solid red
    thick = sum(1 for c in row_counts if c >= max(8, int(best_count * 0.5)))
    if thick > 10:
        return None

    lx, rx = row_spans[best_y]
    span = rx - lx
    if span <= 6 or best_count < max(10, int(span * 0.65)):
        return None

    # Measure remaining unplayed grey/light track to the right of rx on the same row
    unplayed_end = rx
    for x in range(rx + 2, cw, 2):
        r, g, b = px[x, best_y]
        # Grey/white YouTube track over dark player edge (not pure black #0F0F0F background)
        if abs(r - g) <= 24 and abs(g - b) <= 24 and 50 <= r <= 220:
            unplayed_end = x
        elif x - unplayed_end > 10:
            break

    track_px: Optional[float] = float(unplayed_end - lx) if unplayed_end > rx + 2 else None
    if unplayed_end > rx:
        total_track = max(float(span), float(unplayed_end - lx))
        progress = span / total_track
    else:
        player_w = max(120.0, (box[2] - box[0]) * w * 0.65)
        progress = min(1.0, span / player_w)
    return {
        "span_px": float(span),
        "track_px": track_px,
        "progress": round(min(1.0, max(0.0, progress)), 3),
    }


class ShortEndDetector:
    """High-precision screen-scanning Short/Reel end detector."""

    CANDIDATE_BOXES: list[tuple[float, float, float, float]] = [
        (0.32, 0.12, 0.68, 0.88),
        (0.42, 0.12, 0.78, 0.88),
        (0.20, 0.12, 0.56, 0.88),
        (0.10, 0.12, 0.90, 0.88),
    ]

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.started_at = time.monotonic()
        self.active_box: tuple[float, float, float, float] = self.CANDIDATE_BOXES[0]
        self.box_locked = False
        self.box_motion: list[float] = [0.0] * len(self.CANDIDATE_BOXES)
        self.prev_candidates: list[Optional[bytes]] = [None] * len(self.CANDIDATE_BOXES)

        self.opening_seq: list[bytes] = []  # strictly first 2 frames after start/lock
        self.prev_thumb: Optional[bytes] = None
        self.prev_corr_0 = 0.0
        self.max_divergence_mad = 0.0
        self.has_motion = False

        self.bar_seen = False
        self.max_bar_span = 0.0
        self.known_track_px = 0.0
        self.max_bar_progress = 0.0
        self.bar_reset_streak = 0
        self.last_bar_progress: Optional[float] = None
        self.last_similarity = 0.0
        self.static_streak_sec = 0.0
        self.opening_captured_at = 0.0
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

        if elapsed >= 0.9:
            best_idx = max(range(3), key=lambda i: self.box_motion[i])
            if self.box_motion[best_idx] < 3.0 and self.box_motion[3] > 6.0:
                best_idx = 3
            self.active_box = self.CANDIDATE_BOXES[best_idx]
            self.box_locked = True
            self.status = "watching"

    def step(self, img: Image.Image, dt: float = 0.08) -> tuple[bool, dict[str, Any]]:
        elapsed = time.monotonic() - self.started_at
        self._update_video_region(img, elapsed)

        thumb = to_grid_bytes(img, self.active_box)
        bar = detect_seek_bar_metrics(img, self.active_box)

        if bar is not None:
            self.bar_seen = True
            if bar["track_px"] is not None and bar["track_px"] >= 80.0:
                if bar["track_px"] > self.known_track_px:
                    self.known_track_px = bar["track_px"]
            bar_progress = (
                min(1.0, bar["span_px"] / self.known_track_px)
                if (bar["track_px"] is None and self.known_track_px >= 80.0)
                else bar["progress"]
            )
            self.last_bar_progress = bar_progress
            if bar_progress > self.max_bar_progress:
                self.max_bar_progress = bar_progress
            if bar["span_px"] > self.max_bar_span:
                self.max_bar_span = bar["span_px"]
        else:
            self.bar_reset_streak = 0

        # Capture 2-frame opening signature immediately once locked (spaced >= 0.2s)
        if self.box_locked and len(self.opening_seq) < 2:
            if not self.opening_seq:
                self.opening_seq.append(thumb)
                self.opening_captured_at = elapsed
            elif elapsed - self.opening_captured_at >= 0.18:
                self.opening_seq.append(thumb)

        if self.prev_thumb is not None:
            inter_mad = frame_mad(thumb, self.prev_thumb)
            if inter_mad > 3.0:
                self.has_motion = True
            if inter_mad < 0.8 and self.max_divergence_mad >= 14.0:
                self.static_streak_sec += dt
            else:
                self.static_streak_sec = 0.0

        corr_0 = 0.0
        corr_1 = 0.0
        if len(self.opening_seq) >= 1:
            div_mad = frame_mad(thumb, self.opening_seq[0])
            if div_mad > self.max_divergence_mad:
                self.max_divergence_mad = div_mad
            corr_0 = frame_correlation(thumb, self.opening_seq[0])
            if len(self.opening_seq) >= 2:
                corr_1 = frame_correlation(thumb, self.opening_seq[1])

        self.last_similarity = round(max(0.0, max(corr_0, corr_1) * 100.0), 1)
        if elapsed > 1.2 and self.status == "calibrating":
            self.status = "watching"

        # 1. Exact Red Seek Bar Completion (>= 96% of track) or Confirmed Reset (2 frames)
        if elapsed >= 2.0 and bar is not None:
            bar_prog = self.last_bar_progress if self.last_bar_progress is not None else bar["progress"]
            if bar_prog >= 0.96 and bar["span_px"] >= 80:
                self.status = "bar_end_detected"
                self.last_trigger_reason = f"Seek bar reached {int(bar_prog * 100)}%"
                self.prev_thumb = thumb
                self.prev_corr_0 = corr_0
                return True, self.metrics(elapsed)

            if (
                self.max_bar_span >= 80
                and self.max_bar_progress >= 0.65
                and bar["span_px"] <= self.max_bar_span * 0.30
                and bar_prog <= 0.30
            ):
                self.bar_reset_streak += 1
                if self.bar_reset_streak >= 2:
                    self.status = "bar_loop_detected"
                    self.last_trigger_reason = (
                        f"Seek bar reset ({int(self.max_bar_span)}px -> {int(bar['span_px'])}px)"
                    )
                    self.prev_thumb = thumb
                    self.prev_corr_0 = corr_0
                    return True, self.metrics(elapsed)
            else:
                self.bar_reset_streak = 0

        # 2. If NO seek bar is visible (Reels / TikTok), require strict 2-frame sequential opening loop match
        #    Prevents talking-head Shorts from false-triggering before the video actually ends!
        if not self.bar_seen and elapsed >= 4.0 and self.max_divergence_mad >= 16.0 and len(self.opening_seq) >= 2:
            open_diff = frame_mad(self.opening_seq[0], self.opening_seq[1])
            if open_diff >= 4.0:
                seq_match = (self.prev_corr_0 >= 0.91 and corr_1 >= 0.91) or (self.prev_corr_0 >= 0.93 and corr_0 >= 0.93)
            else:
                seq_match = elapsed >= 5.0 and self.prev_corr_0 >= 0.95 and corr_1 >= 0.95
            if seq_match:
                self.status = "loop_detected"
                self.last_trigger_reason = f"Sequential opening loop ({self.last_similarity}%)"
                self.prev_thumb = thumb
                self.prev_corr_0 = corr_0
                return True, self.metrics(elapsed)

        # 3. Video paused on end-card for >= 2.8s after playing
        if elapsed >= 4.5 and self.max_divergence_mad >= 16.0 and self.static_streak_sec >= 2.8:
            self.status = "endcard_detected"
            self.last_trigger_reason = "Playback stopped on end frame"
            self.prev_thumb = thumb
            self.prev_corr_0 = corr_0
            return True, self.metrics(elapsed)

        self.prev_thumb = thumb
        self.prev_corr_0 = corr_0
        return False, self.metrics(elapsed)

    def metrics(self, elapsed: Optional[float] = None) -> dict[str, Any]:
        if elapsed is None:
            elapsed = time.monotonic() - self.started_at
        return {
            "detector_status": self.status,
            "elapsed_sec": round(elapsed, 1),
            "bar_progress": round((self.last_bar_progress or 0.0) * 100.0, 0) if self.last_bar_progress is not None else None,
            "loop_similarity": self.last_similarity,
            "has_diverged": self.max_divergence_mad >= 14.0,
            "active_box": [round(v, 2) for v in self.active_box],
            "last_trigger_reason": self.last_trigger_reason,
        }


class UniversalScroller:
    """Hands-free desktop scroller with DOM-Exact Sync + 12.5Hz Screen-Vision fallback."""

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
        self.dom_sync_until = 0.0  # Timestamp until which Chrome Extension DOM sync is active
        self.dom_progress: Optional[float] = None
        self.dom_duration: Optional[float] = None
        self.dom_video_center: Optional[tuple[float, float]] = None
        self._on_tick = on_tick
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def is_dom_synced(self) -> bool:
        return time.monotonic() < self.dom_sync_until

    def state(self) -> dict[str, Any]:
        with self._lock:
            vision = self.detector.metrics()
            dom_synced = time.monotonic() < self.dom_sync_until
            return {
                "active": self.active,
                "mode": self.mode,
                "scroll_method": self.scroll_method,
                "interval_sec": self.interval_sec,
                "smooth_speed": self.smooth_speed,
                "countdown": round(self.countdown, 1),
                "scrolls_count": self.scrolls_count,
                "dom_synced": dom_synced,
                "dom_progress": self.dom_progress if dom_synced else None,
                "dom_duration": self.dom_duration if dom_synced else None,
                "detector_status": "dom_exact_sync" if (self.active and dom_synced) else vision["detector_status"],
                "elapsed_sec": vision["elapsed_sec"],
                "bar_progress": self.dom_progress if (dom_synced and self.dom_progress is not None) else vision["bar_progress"],
                "loop_similarity": vision["loop_similarity"],
                "has_diverged": vision["has_diverged"],
                "active_box": vision["active_box"],
                "last_trigger_reason": self.last_trigger_reason or vision["last_trigger_reason"],
            }

    def record_dom_heartbeat(
        self,
        current_time: float,
        duration: float,
        center_x: Optional[float] = None,
        center_y: Optional[float] = None,
    ) -> dict[str, Any]:
        with self._lock:
            self.dom_sync_until = time.monotonic() + 2.5
            self.dom_duration = round(duration, 1) if duration > 0 else None
            self.dom_progress = round(min(100.0, (current_time / duration) * 100.0), 0) if duration > 0 else None
            if center_x is not None and center_y is not None and 0.05 <= center_x <= 0.95 and 0.05 <= center_y <= 0.95:
                self.dom_video_center = (center_x, center_y)
        return self.state()

    def trigger_from_dom(self, reason: str = "Exact DOM video end") -> tuple[bool, dict[str, Any]]:
        with self._lock:
            self.dom_sync_until = time.monotonic() + 2.5
            if not self.active or self.mode != "smart_shorts":
                return False, self.state()
            if time.monotonic() < self.cooldown_until:
                return False, self.state()
            box = self.detector.active_box
            center = self.dom_video_center

        bbox, win_title = get_foreground_info()
        if "J.A.R.V.I.S." in win_title:
            return False, self.state()

        with self._lock:
            if not self.active or self.mode != "smart_shorts" or time.monotonic() < self.cooldown_until:
                return False, self.state()
            self.last_trigger_reason = reason
            self.scrolls_count += 1
            self.cooldown_until = time.monotonic() + 1.4
            self.detector.reset()
        self._perform_advance(bbox, box, direction=-1, center_override=center)
        self._notify()
        return True, self.state()

    def start(self, mode: Optional[str] = None, interval_sec: Optional[float] = None) -> dict[str, Any]:
        with self._lock:
            if mode in ("smart_shorts", "shorts", "smooth"):
                self.mode = mode
            if interval_sec is not None:
                self.interval_sec = max(3.0, min(120.0, float(interval_sec)))
            self.active = True
            self.countdown = self.interval_sec
            self.cooldown_until = time.monotonic() + 0.6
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

    def _perform_advance(
        self,
        bbox: tuple[int, int, int, int],
        active_box: tuple[float, float, float, float],
        direction: int = -1,
        center_override: Optional[tuple[float, float]] = None,
    ) -> None:
        if self.scroll_method == "down_key":
            pyautogui.press("down" if direction < 0 else "up")
            return
        bw = bbox[2] - bbox[0]
        bh = bbox[3] - bbox[1]
        if center_override is not None:
            cx = int(bbox[0] + bw * center_override[0])
            cy = int(bbox[1] + bh * center_override[1])
        else:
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
            self.cooldown_until = time.monotonic() + 1.4
            self.detector.reset()
        self._perform_advance(bbox, box, direction=-1)
        self._notify()

    def prev_short(self) -> None:
        bbox, _ = get_foreground_info()
        with self._lock:
            box = self.detector.active_box
            self.countdown = self.interval_sec
            self.cooldown_until = time.monotonic() + 1.4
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
        last_notify = 0.0
        while not self._stop_event.is_set():
            with self._lock:
                active = self.active
                current_mode = self.mode
                speed = self.smooth_speed
                in_cooldown = time.monotonic() < self.cooldown_until
                dom_synced = time.monotonic() < self.dom_sync_until

            if not active:
                time.sleep(0.25)
                continue

            if current_mode == "smart_shorts":
                tick = 0.08
                time.sleep(tick)
                if in_cooldown or dom_synced:
                    if time.monotonic() - last_notify >= 0.25:
                        self._notify()
                        last_notify = time.monotonic()
                    continue
                try:
                    bbox, win_title = get_foreground_info()
                    if "J.A.R.V.I.S." in win_title:
                        with self._lock:
                            self.detector.status = "waiting_for_video_tab"
                        if time.monotonic() - last_notify >= 0.25:
                            self._notify()
                            last_notify = time.monotonic()
                        continue

                    img = ImageGrab.grab(bbox=bbox)
                    ended = False
                    box_to_scroll = self.detector.active_box
                    with self._lock:
                        if not self.active or self.mode != "smart_shorts" or time.monotonic() < self.dom_sync_until:
                            continue
                        ended, _ = self.detector.step(img, dt=tick)
                        if ended:
                            self.last_trigger_reason = self.detector.last_trigger_reason
                            self.scrolls_count += 1
                            box_to_scroll = self.detector.active_box
                            self.cooldown_until = time.monotonic() + 1.5
                            self.detector.reset()
                    if ended:
                        self._perform_advance(bbox, box_to_scroll, direction=-1)
                        self._notify()
                        last_notify = time.monotonic()
                except Exception:
                    pass
                if time.monotonic() - last_notify >= 0.25:
                    self._notify()
                    last_notify = time.monotonic()

            elif current_mode == "shorts":
                tick = 0.25
                time.sleep(tick)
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
                time.sleep(0.25)
                try:
                    _, win_title = get_foreground_info()
                    if "J.A.R.V.I.S." not in win_title:
                        pyautogui.scroll(-int(speed * 22))
                        with self._lock:
                            self.scrolls_count += 1
                except Exception:
                    pass
                self._notify()
