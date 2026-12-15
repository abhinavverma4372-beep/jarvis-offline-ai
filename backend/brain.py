"""Offline Intent Router and Optional Local Ollama Brain for J.A.R.V.I.S."""

import datetime
import json
import os
import re
import urllib.request
from typing import Any

from . import automator
from .scroller import UniversalScroller
from .tts import OfflineSpeaker


def query_local_ollama(prompt: str, model: str = "llama3.2") -> str | None:
    """Queries a locally running Ollama daemon completely offline (if installed)."""
    try:
        payload = json.dumps(
            {
                "model": model,
                "prompt": f"You are J.A.R.V.I.S., a concise, intelligent offline desktop assistant. Reply in 1-3 crisp sentences.\n\nUser: {prompt}",
                "stream": False,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            txt = str(data.get("response", "")).strip()
            return txt or None
    except Exception:
        return None


class JarvisBrain:
    """Processes voice or text commands offline and executes desktop automations."""

    def __init__(self, scroller: UniversalScroller, speaker: OfflineSpeaker) -> None:
        self.scroller = scroller
        self.speaker = speaker
        self.ollama_model = "llama3.2"

    def handle_command(self, raw_text: str) -> dict[str, Any]:
        text = raw_text.strip()
        lower = re.sub(r"^jarvis[\s,:-]*", "", text.lower()).strip()
        if not lower:
            reply = "Yes, I am listening."
            self.speaker.speak(reply)
            return {"intent": "wake", "reply": reply, "action": "wake"}

        # 1. Universal Auto-Scroller controls (signature feature from video)
        if any(p in lower for p in ("activate auto scroll", "activate auto-scroll", "start auto scroll", "enable auto scroll", "auto scrolling", "scroll shorts for me")):
            m = re.search(r"every\s+(\d+)\s*s", lower)
            if "smooth" in lower or "read" in lower:
                mode = "smooth"
                interval = None
                reply = "Universal scroller is now active in smooth reading mode."
            elif m:
                mode = "shorts"
                interval = float(m.group(1))
                reply = f"Universal scroller is now active every {int(interval)} seconds."
            else:
                mode = "smart_shorts"
                interval = None
                reply = "Universal scroller is now active. I will scroll automatically as soon as each Short ends."
            self.scroller.start(mode=mode, interval_sec=interval)
            self.speaker.speak(reply)
            return {"intent": "scroller_start", "reply": reply, "action": f"scroller:{mode}"}

        if any(p in lower for p in ("stop scroll", "deactivate auto", "pause scroll", "disable scroll", "stop auto")):
            self.scroller.stop()
            reply = "Universal scroller deactivated."
            self.speaker.speak(reply)
            return {"intent": "scroller_stop", "reply": reply, "action": "scroller:stop"}

        if any(p in lower for p in ("next short", "next reel", "scroll down", "next video")):
            self.scroller.next_short()
            reply = "Advancing to the next item."
            self.speaker.speak(reply)
            return {"intent": "scroller_next", "reply": reply, "action": "scroller:next"}

        if any(p in lower for p in ("previous short", "prev short", "scroll up", "last video")):
            self.scroller.prev_short()
            reply = "Returning to the previous item."
            self.speaker.speak(reply)
            return {"intent": "scroller_prev", "reply": reply, "action": "scroller:prev"}

        if "scroll faster" in lower or "faster" in lower and "scroll" in lower:
            st = self.scroller.state()
            new_int = max(4.0, st["interval_sec"] - 3.0)
            new_spd = min(10, st["smooth_speed"] + 2)
            self.scroller.configure(interval_sec=new_int, smooth_speed=new_spd)
            reply = f"Scroll pace increased. Interval set to {int(new_int)} seconds."
            self.speaker.speak(reply)
            return {"intent": "scroller_faster", "reply": reply, "action": "scroller:faster"}

        if "scroll slower" in lower or "slower" in lower and "scroll" in lower:
            st = self.scroller.state()
            new_int = min(60.0, st["interval_sec"] + 4.0)
            new_spd = max(1, st["smooth_speed"] - 2)
            self.scroller.configure(interval_sec=new_int, smooth_speed=new_spd)
            reply = f"Scroll pace reduced. Interval set to {int(new_int)} seconds."
            self.speaker.speak(reply)
            return {"intent": "scroller_slower", "reply": reply, "action": "scroller:slower"}

        if "smooth scroll" in lower:
            self.scroller.start(mode="smooth")
            reply = "Smooth reading scroll mode is now active."
            self.speaker.speak(reply)
            return {"intent": "scroller_smooth", "reply": reply, "action": "scroller:smooth"}

        if "shorts mode" in lower or "smart mode" in lower:
            self.scroller.start(mode="smart_shorts")
            reply = "Smart end-of-short vision mode is now active."
            self.speaker.speak(reply)
            return {"intent": "scroller_shorts", "reply": reply, "action": "scroller:smart_shorts"}

        # 2. App & URL launching
        m_open = re.match(r"^(?:open|launch|start)\s+(.+)$", lower)
        if m_open:
            target = m_open.group(1).strip()
            reply = automator.open_target(target)
            self.speaker.speak(reply)
            return {"intent": "open_app", "reply": reply, "action": f"open:{target}"}

        # 3. Media & System controls
        if "volume up" in lower or "increase volume" in lower:
            reply = automator.media_action("volume_up")
            self.speaker.speak(reply)
            return {"intent": "volume_up", "reply": reply, "action": "media:volume_up"}

        if "volume down" in lower or "decrease volume" in lower:
            reply = automator.media_action("volume_down")
            self.speaker.speak(reply)
            return {"intent": "volume_down", "reply": reply, "action": "media:volume_down"}

        if "mute" in lower:
            reply = automator.media_action("mute")
            return {"intent": "mute", "reply": reply, "action": "media:mute"}

        if "play pause" in lower or "pause media" in lower or "resume media" in lower:
            reply = automator.media_action("play_pause")
            self.speaker.speak(reply)
            return {"intent": "play_pause", "reply": reply, "action": "media:play_pause"}

        if "screenshot" in lower or "capture screen" in lower:
            path = automator.take_screenshot()
            fname = os.path.basename(path)
            reply = f"Screenshot captured and saved as {fname}."
            self.speaker.speak(reply)
            return {"intent": "screenshot", "reply": reply, "action": f"screenshot:{fname}"}

        if "minimize" in lower:
            reply = automator.minimize_all()
            self.speaker.speak(reply)
            return {"intent": "minimize", "reply": reply, "action": "window:minimize"}

        if "clipboard" in lower:
            clip = automator.read_clipboard()
            reply = f"Clipboard contains: {clip[:160]}" if clip else "Your clipboard is currently empty."
            self.speaker.speak(reply)
            return {"intent": "clipboard", "reply": reply, "action": "clipboard:read"}

        # 4. System diagnostics & time
        if any(p in lower for p in ("system status", "diagnostics", "cpu", "ram", "battery")):
            t = automator.get_telemetry()
            bat_str = f"Battery is at {int(t['battery_percent'])} percent." if t["battery_percent"] is not None else "Running on AC power."
            reply = f"All systems nominal. CPU load is {t['cpu_percent']} percent, memory usage is {t['ram_percent']} percent. {bat_str}"
            self.speaker.speak(reply)
            return {"intent": "system_status", "reply": reply, "action": "telemetry:status"}

        if "time" in lower or "date" in lower:
            now = datetime.datetime.now()
            reply = f"It is {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."
            self.speaker.speak(reply)
            return {"intent": "time", "reply": reply, "action": "clock"}

        if "help" in lower or "what can you do" in lower:
            reply = (
                "I run completely offline. Say 'Activate auto scrolling' for hands-free Shorts or reading, "
                "'Next short', 'Open YouTube Shorts', 'Take screenshot', 'System status', or chat via local Ollama."
            )
            self.speaker.speak(reply)
            return {"intent": "help", "reply": reply, "action": "help"}

        # 5. Optional local Ollama offline LLM chat
        ollama_reply = query_local_ollama(text, model=self.ollama_model)
        if ollama_reply:
            self.speaker.speak(ollama_reply)
            return {"intent": "ollama_chat", "reply": ollama_reply, "action": f"ollama:{self.ollama_model}"}

        reply = (
            f"Command noted: '{text}'. I work 100% offline—try 'Activate auto scrolling', "
            "'Open YouTube Shorts', 'System status', 'Take screenshot', or start Ollama locally for open-ended LLM chat."
        )
        self.speaker.speak(reply)
        return {"intent": "fallback", "reply": reply, "action": "offline_fallback"}
