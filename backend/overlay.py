"""Always-on-top draggable J.A.R.V.I.S. Mini Floating HUD pill."""

import tkinter as tk
import webbrowser

from .scroller import UniversalScroller
from .tts import OfflineSpeaker
from .voice_listener import OfflineVoiceListener


class JarvisMiniOverlay:
    """Compact always-on-top floating bar so you can control Auto-Scroll over any app."""

    def __init__(
        self,
        scroller: UniversalScroller,
        speaker: OfflineSpeaker,
        voice: OfflineVoiceListener,
    ) -> None:
        self.scroller = scroller
        self.speaker = speaker
        self.voice = voice
        self._drag_x = 0
        self._drag_y = 0

        self.root = tk.Tk()
        self.root.title("JARVIS Mini HUD")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.92)
        self.root.configure(bg="#061024")

        screen_w = self.root.winfo_screenwidth()
        w, h = 340, 74
        self.root.geometry(f"{w}x{h}+{screen_w - w - 22}+22")

        border = tk.Frame(self.root, bg="#00f0ff", padx=1, pady=1)
        border.pack(fill="both", expand=True)

        inner = tk.Frame(border, bg="#061024", padx=10, pady=8)
        inner.pack(fill="both", expand=True)

        top = tk.Frame(inner, bg="#061024")
        top.pack(fill="x")

        self.title_lbl = tk.Label(
            top,
            text="⚡ J.A.R.V.I.S.",
            fg="#00f0ff",
            bg="#061024",
            font=("Segoe UI", 9, "bold"),
            cursor="fleur",
        )
        self.title_lbl.pack(side="left")

        self.status_lbl = tk.Label(
            top,
            text="STANDBY",
            fg="#94a3b8",
            bg="#061024",
            font=("Consolas", 8),
        )
        self.status_lbl.pack(side="right")

        btn_row = tk.Frame(inner, bg="#061024")
        btn_row.pack(fill="x", pady=(6, 0))

        self.scroll_btn = tk.Button(
            btn_row,
            text="▶ Auto-Scroll",
            command=self._toggle_scroll,
            bg="#0f766e",
            fg="#ffffff",
            activebackground="#14b8a6",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        self.scroll_btn.pack(side="left")

        self.next_btn = tk.Button(
            btn_row,
            text="Next ↓",
            command=self.scroller.next_short,
            bg="#0f172a",
            fg="#67e8f9",
            relief="flat",
            font=("Segoe UI", 8),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        self.next_btn.pack(side="left", padx=(6, 0))

        self.mic_btn = tk.Button(
            btn_row,
            text="Mic",
            command=self._toggle_mic,
            bg="#0f172a",
            fg="#cbd5e1",
            relief="flat",
            font=("Segoe UI", 8),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        self.mic_btn.pack(side="left", padx=(6, 0))

        hud_btn = tk.Button(
            btn_row,
            text="HUD",
            command=lambda: webbrowser.open("http://127.0.0.1:8765"),
            bg="#0f172a",
            fg="#cbd5e1",
            relief="flat",
            font=("Segoe UI", 8),
            padx=7,
            pady=2,
            cursor="hand2",
        )
        hud_btn.pack(side="left", padx=(6, 0))

        close_btn = tk.Button(
            btn_row,
            text="✕",
            command=self.root.destroy,
            bg="#061024",
            fg="#94a3b8",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=4,
            cursor="hand2",
        )
        close_btn.pack(side="right")

        for widget in (inner, top, self.title_lbl, self.status_lbl):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        self._refresh()

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag(self, event: tk.Event) -> None:
        x = self.root.winfo_x() + (event.x - self._drag_x)
        y = self.root.winfo_y() + (event.y - self._drag_y)
        self.root.geometry(f"+{x}+{y}")

    def _toggle_scroll(self) -> None:
        st = self.scroller.state()
        if st["active"]:
            self.scroller.stop()
            self.speaker.speak("Universal scroller deactivated.")
        else:
            self.scroller.start(mode="smart_shorts")
            self.speaker.speak("Universal scroller is now active. Enjoy watching!")

    def _toggle_mic(self) -> None:
        if self.voice.status in ("listening", "starting"):
            self.voice.stop()
        else:
            self.voice.start()

    def _refresh(self) -> None:
        st = self.scroller.state()
        if st["active"]:
            self.scroll_btn.config(text="■ Stop Scroll", bg="#be123c")
            extra = (
                f"{int(st['bar_progress'])}%"
                if st.get("bar_progress") is not None
                else (f"{st['loop_similarity']}%" if st["mode"] == "smart_shorts" else f"{st['countdown']}s")
            )
            self.status_lbl.config(text=f"{st['detector_status'].upper()} · {extra}", fg="#6ee7b7")
        else:
            self.scroll_btn.config(text="▶ Auto-Scroll", bg="#0f766e")
            self.status_lbl.config(text=f"STANDBY · {st['scrolls_count']} done", fg="#94a3b8")

        if self.voice.status == "listening":
            self.mic_btn.config(text="Mic ON", fg="#fcd34d")
        else:
            self.mic_btn.config(text="Mic", fg="#cbd5e1")

        self.root.after(400, self._refresh)

    def run(self) -> None:
        self.root.mainloop()
