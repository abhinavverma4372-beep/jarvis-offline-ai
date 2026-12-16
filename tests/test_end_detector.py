"""Comprehensive unit tests for Screen-Scanning Auto-Scroller (Shorts, Reels, TikTok)."""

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
    if red_bar_ratio is not None and red_bar_ratio > 0:
        bar_w = int((right - left - 10) * red_bar_ratio)
        if bar_w > 0:
            draw.rectangle((left + 5, 514, left + 5 + bar_w, 518), fill=(255, 20, 20))
    return img


def test_red_bar_completion() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.15))
    det.started_at -= 2.5
    ended, info = det.step(make_frame((80, 30, 120), 40, 0.96))
    assert ended, f"Expected red bar completion to trigger end, got {info}"


def test_red_bar_loop_reset() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.2))
    det.started_at -= 2.0
    ended1, _ = det.step(make_frame((60, 120, 40), 30, 0.85))
    assert not ended1
    det.started_at -= 1.0
    ended2, info = det.step(make_frame((30, 60, 120), 50, 0.08))
    assert ended2, f"Expected red bar reset to trigger end, got {info}"


def test_shifted_reels_frame_loop() -> None:
    """Video shifted right by +90px (like YouTube Studio / left sidebar) with no red bar."""
    det = ShortEndDetector()
    f0 = make_frame((25, 110, 170), 0, None, x_offset=90)
    f1 = make_frame((35, 130, 190), 35, None, x_offset=90)
    f2 = make_frame((210, 80, 40), 80, None, x_offset=90)

    det.started_at -= 0.7
    assert not det.step(f0)[0]
    det.started_at -= 0.7  # 1.4s -> locks onto right-shifted box
    assert not det.step(f1)[0]
    assert det.active_box == det.CANDIDATE_BOXES[1], f"Expected right-shifted box, got {det.active_box}"

    det.started_at -= 1.8  # 3.2s mid-video
    assert not det.step(f2)[0]

    det.started_at -= 1.5  # 4.7s loops back to f0
    ended, info = det.step(f0)
    assert ended, f"Expected shifted Reels frame loop to trigger end, got {info}"
    assert "looped" in info["last_trigger_reason"].lower()


def test_static_endcard_detection() -> None:
    det = ShortEndDetector()
    f0 = make_frame((25, 110, 170), 0, None)
    f1 = make_frame((200, 70, 50), 75, None)
    f2 = make_frame((55, 165, 95), 115, None)
    det.started_at -= 0.7
    det.step(f0)
    det.started_at -= 0.8
    det.step(f1)
    det.started_at -= 3.8  # > 5.0s elapsed
    for _ in range(13):  # static on distinct endcard f2 for >= 2.8s
        ended, info = det.step(f2, dt=0.25)
        if ended:
            assert "end frame" in info["last_trigger_reason"].lower(), info
            return
    raise AssertionError("Expected static endcard to trigger scroll")


if __name__ == "__main__":
    test_red_bar_completion()
    test_red_bar_loop_reset()
    test_shifted_reels_frame_loop()
    test_static_endcard_detection()
    print("All 4 Screen-Scanning Auto-Scroll tests PASSED.")
