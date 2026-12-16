"""Screen-Edge Click-Through Ring Light Overlay for J.A.R.V.I.S. V6.5."""

from __future__ import annotations

import ctypes
import queue
import threading
import tkinter as tk
from typing import Any

TONE_COLORS = {
    "daylight": "#ffffff",
    "warm": "#ffe4b5",
    "cool": "#e0f2fe",
    "cyber": "#67e8f9",
}


class RingLightOverlay:
    """Draws a glowing click-through border ring around the edges of the primary monitor."""

    def __init__(self) -> None:
        self.active = False
        self.brightness = 0.85  # 0.15 .. 1.0
        self.tone = "daylight"
        self.thickness = 28
        self._lock = threading.RLock()
        self._cmd_q: queue.Queue[str] = queue.Queue()
        self._thread_started = False

    def _ensure_thread(self) -> None:
        with self._lock:
            if not self._thread_started:
                self._thread_started = True
                threading.Thread(target=self._run_tk, daemon=True).start()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self.active,
                "brightness": round(self.brightness, 2),
                "tone": self.tone,
                "thickness": self.thickness,
            }

    def turn_on(self, tone: str | None = None, brightness: float | None = None) -> dict[str, Any]:
        self._ensure_thread()
        with self._lock:
            self.active = True
            if tone in TONE_COLORS:
                self.tone = tone
            if brightness is not None:
                self.brightness = max(0.15, min(1.0, float(brightness)))
        self._cmd_q.put("update")
        return self.status()

    def turn_off(self) -> dict[str, Any]:
        with self._lock:
            self.active = False
        if self._thread_started:
            self._cmd_q.put("update")
        return self.status()

    def adjust(self, delta: float = 0.0, tone: str | None = None) -> dict[str, Any]:
        with self._lock:
            if delta:
                self.brightness = max(0.15, min(1.0, self.brightness + delta))
            if tone in TONE_COLORS:
                self.tone = tone
        if self.active:
            self._ensure_thread()
            self._cmd_q.put("update")
        return self.status()

    def _make_click_through(self, hwnd: int) -> None:
        try:
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x80000
            WS_EX_TRANSPARENT = 0x20
            WS_EX_TOOLWINDOW = 0x80
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW)
        except Exception:
            pass

    def _run_tk(self) -> None:
        try:
            root = tk.Tk()
            root.title("JARVIS Ring Light")
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            trans_key = "#010101"
            root.configure(bg=trans_key)
            root.attributes("-transparentcolor", trans_key)

            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            root.geometry(f"{sw}x{sh}+0+0")

            canvas = tk.Canvas(root, width=sw, height=sh, bg=trans_key, highlightthickness=0)
            canvas.pack(fill="both", expand=True)

            root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            self._make_click_through(hwnd)

            def apply_state() -> None:
                st = self.status()
                canvas.delete("all")
                if not st["active"]:
                    root.withdraw()
                    return
                root.deiconify()
                root.attributes("-topmost", True)
                root.attributes("-alpha", st["brightness"])
                color = TONE_COLORS.get(st["tone"], "#ffffff")
                t = st["thickness"]
                # Four bright edge strips forming a crisp studio ring light
                canvas.create_rectangle(0, 0, sw, t, fill=color, outline="")
                canvas.create_rectangle(0, sh - t, sw, sh, fill=color, outline="")
                canvas.create_rectangle(0, t, t, sh - t, fill=color, outline="")
                canvas.create_rectangle(sw - t, t, sw, sh - t, fill=color, outline="")

            def poll_queue() -> None:
                changed = False
                while not self._cmd_q.empty():
                    try:
                        self._cmd_q.get_nowait()
                        changed = True
                    except queue.Empty:
                        break
                if changed:
                    apply_state()
                root.after(80, poll_queue)

            apply_state()
            poll_queue()
            root.mainloop()
        except Exception:
            with self._lock:
                self.active = False
