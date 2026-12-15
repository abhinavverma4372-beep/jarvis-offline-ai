"""Unit tests for Smart Vision End-of-Short detection (no fixed timer)."""

from PIL import Image, ImageDraw
from backend.scroller import ShortEndDetector


def make_frame(bg_color: tuple[int, int, int], pattern_x: int, red_bar_ratio: float | None = None) -> Image.Image:
    img = Image.new("RGB", (600, 600), (15, 15, 20))
    draw = ImageDraw.Draw(img)
    # Center vertical Shorts player box (x=210..390, y=50..550)
    draw.rectangle((210, 50, 390, 550), fill=bg_color)
    draw.rectangle((220 + pattern_x, 120, 270 + pattern_x, 260), fill=(240, 240, 240))
    if red_bar_ratio is not None and red_bar_ratio > 0:
        bar_w = int(144 * red_bar_ratio)
        if bar_w > 0:
            draw.rectangle((228, 530, 228 + bar_w, 534), fill=(255, 20, 20))
    return img


def test_red_bar_completion() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0  # simulate 1s elapsed
    det.step(make_frame((30, 60, 120), 0, 0.15))
    det.started_at -= 2.5  # total 3.5s elapsed
    ended, info = det.step(make_frame((80, 30, 120), 40, 0.96))
    assert ended, f"Expected red bar >=95% to trigger end, got {info}"
    assert "Progress bar" in info["last_trigger_reason"]


def test_red_bar_loop_reset() -> None:
    det = ShortEndDetector()
    det.started_at -= 1.0
    det.step(make_frame((30, 60, 120), 0, 0.2))
    det.started_at -= 2.0  # 3.0s
    ended1, _ = det.step(make_frame((60, 120, 40), 30, 0.85))
    assert not ended1
    det.started_at -= 1.0  # 4.0s
    ended2, info = det.step(make_frame((30, 60, 120), 50, 0.08))
    assert ended2, f"Expected bar reset 0.85->0.08 to trigger end, got {info}"


def test_universal_frame_loop_without_red_bar() -> None:
    det = ShortEndDetector()
    opening = make_frame((25, 110, 170), 0, None)
    middle = make_frame((210, 80, 40), 90, None)

    det.started_at -= 1.0  # 1.0s (opening signature capture)
    ended0, _ = det.step(opening)
    assert not ended0

    det.started_at -= 2.0  # 3.0s (middle of Short, diverged)
    ended1, info1 = det.step(middle)
    assert not ended1 and info1["has_diverged"]

    det.started_at -= 1.5  # 4.5s (loops back to opening frame)
    ended2, info2 = det.step(opening)
    assert ended2, f"Expected frame loop to trigger end, got {info2}"
    assert "looped back" in info2["last_trigger_reason"]


if __name__ == "__main__":
    test_red_bar_completion()
    test_red_bar_loop_reset()
    test_universal_frame_loop_without_red_bar()
    print("All Smart Vision End-of-Short tests PASSED.")
