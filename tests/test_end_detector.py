"""Tests for exact-timing Screen-Scanning + DOM-Sync Auto-Scroller."""

from PIL import Image, ImageDraw
from backend.scroller import ShortEndDetector


def make_frame(
    bg_color: tuple[int, int, int],
    pattern_x: int,
    red_bar_ratio: float | None = None,
    x_offset: int = 0,
) -> Image.Image:
    img = Image.new("RGB", (800, 600), (15, 15, 20))
    draw = ImageDraw.Draw(img)
    left = 290 + x_offset
    right = 510 + x_offset
    draw.rectangle((left, 75, right, 525), fill=bg_color)
    draw.rectangle((left + 20 + pattern_x, 140, left + 85 + pattern_x, 280), fill=(240, 240, 240))
    draw.rectangle((left + 15, 340, right - 15, 410), fill=(30, 30, 40))
    if red_bar_ratio is not None:
        # Draw unplayed grey YouTube Shorts track across full player width
        draw.rectangle((left + 5, 514, right - 5, 518), fill=(110, 110, 115))
        bar_w = int((right - left - 10) * red_bar_ratio)
        if bar_w > 0:
            draw.rectangle((left + 5, 514, left + 5 + bar_w, 518), fill=(255, 20, 20))
    return img


def test_no_early_trigger_on_talking_head_with_seekbar() -> None:
    """If red seek bar is at 45%, repeating a similar talking-head frame must NOT scroll early."""
    det = ShortEndDetector()
    head = make_frame((25, 110, 170), 0, 0.10)
    mid = make_frame((180, 60, 40), 70, 0.30)
    head_later = make_frame((25, 110, 170), 0, 0.45)

    det.started_at -= 1.0
    assert not det.step(head)[0]
    det.started_at -= 0.4
    assert not det.step(head)[0]
    det.started_at -= 1.5
    assert not det.step(mid)[0]
    det.started_at -= 2.0  # 4.9s elapsed, bar only at 45%
    ended, info = det.step(head_later)
    assert not ended, f"Should NOT scroll early at 45% seek bar! Got {info}"


def test_red_bar_exact_completion() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.15))
    det.started_at -= 2.0
    ended, info = det.step(make_frame((80, 30, 120), 40, 0.97))
    assert ended, f"Expected 97% red bar to trigger end, got {info}"


def test_red_bar_loop_reset() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.20))
    det.started_at -= 1.6
    assert not det.step(make_frame((60, 120, 40), 30, 0.85))[0]
    det.started_at -= 0.5
    # 1st reset frame confirms not a 1-frame flash; 2nd consecutive frame triggers
    assert not det.step(make_frame((30, 60, 120), 50, 0.08))[0]
    det.started_at -= 0.1
    ended, info = det.step(make_frame((30, 60, 120), 52, 0.10))
    assert ended, f"Expected red bar reset to trigger end, got {info}"


def test_full_red_bar_when_grey_track_disappears() -> None:
    """When red bar reaches 99% and almost no grey track remains, known_track_px keeps progress accurate."""
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.25))
    det.started_at -= 2.0
    ended, info = det.step(make_frame((80, 30, 120), 40, 0.99))
    assert ended, f"Expected 99% red bar with vanished grey track to trigger end, got {info}"


def test_single_frame_red_flash_no_early_scroll() -> None:
    """A brief red artifact at mid-video must NOT trigger an early scroll."""
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.40))
    det.started_at -= 1.2
    # Normal frame at 55%
    assert not det.step(make_frame((50, 90, 140), 20, 0.55))[0]
    det.started_at -= 0.1
    # Single glitchy low-bar frame followed immediately by normal 58% frame
    assert not det.step(make_frame((50, 90, 140), 22, 0.05))[0]
    det.started_at -= 0.1
    ended, info = det.step(make_frame((50, 90, 140), 24, 0.58))
    assert not ended, f"Single glitch frame should not trigger early scroll! Got {info}"


def test_sequential_two_frame_loop_without_bar() -> None:
    det = ShortEndDetector()
    f0 = make_frame((25, 110, 170), 0, None, x_offset=90)
    f1 = make_frame((45, 150, 200), 35, None, x_offset=90)
    f2 = make_frame((210, 80, 40), 85, None, x_offset=90)

    det.started_at -= 0.6
    assert not det.step(f0)[0]
    det.started_at -= 0.5  # 1.1s locks box and captures opening frame 0
    assert not det.step(f0)[0]
    det.started_at -= 0.2  # 1.3s captures opening frame 1
    assert not det.step(f1)[0]
    det.started_at -= 1.5  # 2.8s diverges mid-video
    assert not det.step(f2)[0]
    det.started_at -= 1.5  # 4.3s frame 0 of loop
    assert not det.step(f0)[0]
    det.started_at -= 0.2  # 4.5s frame 1 of loop -> 2-frame sequential match!
    ended, info = det.step(f1)
    assert ended, f"Expected 2-frame sequential opening loop to trigger, got {info}"


if __name__ == "__main__":
    test_no_early_trigger_on_talking_head_with_seekbar()
    test_red_bar_exact_completion()
    test_red_bar_loop_reset()
    test_full_red_bar_when_grey_track_disappears()
    test_single_frame_red_flash_no_early_scroll()
    test_sequential_two_frame_loop_without_bar()
    print("All 6 Exact-Timing Auto-Scroll tests PASSED.")
