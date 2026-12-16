"""Offline Intent Router and Optional Local Ollama Brain for J.A.R.V.I.S."""

import datetime
import json
import os
import re
import urllib.request
from typing import Any

from . import automator
from .phone_controller import PhoneController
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

    def __init__(
        self,
        scroller: UniversalScroller,
        speaker: OfflineSpeaker,
        phone: PhoneController | None = None,
    ) -> None:
        self.scroller = scroller
        self.speaker = speaker
        self.phone = phone or PhoneController()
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

        # 1.5. Android Phone Control via ADB (matches J.A.R.V.I.S. V6.5 video features)
        if re.search(r"\bunlock\b.*\b(phone|mobile|device)\b", lower) or lower in ("unlock", "unlock phone", "unlock my phone"):
            reply = self.phone.unlock()
            self.speaker.speak(reply)
            return {"intent": "phone_unlock", "reply": reply, "action": "phone:unlock"}

        if re.search(r"\block\b.*\b(phone|mobile|device)\b", lower) or lower in ("lock phone", "lock my phone"):
            reply = self.phone.lock()
            self.speaker.speak(reply)
            return {"intent": "phone_lock", "reply": reply, "action": "phone:lock"}

        m_phone_open = re.match(
            r"^(?:open|launch|start)\s+(.+?)\s+(?:in|on)\s+(?:my\s+|the\s+)?(?:phone|mobile|android|device)$",
            lower,
        )
        if m_phone_open or any(k in lower for k in ("jiohotstar", "jio hotstar", "geo word star", "geo hotstar", "hotstar")):
            target = m_phone_open.group(1).strip() if m_phone_open else re.sub(r"^(?:open|launch|start)\s+", "", lower)
            reply = self.phone.open_app(target)
            self.speaker.speak(reply)
            return {"intent": "phone_open_app", "reply": reply, "action": f"phone:open:{target}"}

        m_call = re.match(r"^(?:call|dial|ring)\s+(.+)$", lower)
        if m_call:
            target = m_call.group(1).strip()
            reply = self.phone.call_contact(target)
            self.speaker.speak(reply)
            return {"intent": "phone_call", "reply": reply, "action": f"phone:call:{target}"}

        if any(p in lower for p in ("answer call", "pick up call", "accept call")):
            reply = self.phone.key_action("answer_call")
            self.speaker.speak(reply)
            return {"intent": "phone_answer", "reply": reply, "action": "phone:answer_call"}

        if any(p in lower for p in ("end call", "hang up", "cut call", "disconnect call")):
            reply = self.phone.key_action("end_call")
            self.speaker.speak(reply)
            return {"intent": "phone_end_call", "reply": reply, "action": "phone:end_call"}

        if any(p in lower for p in ("phone screenshot", "screenshot my phone", "capture phone screen")):
            fname, reply = self.phone.take_screenshot()
            self.speaker.speak(reply)
            action = f"screenshot:{fname}" if fname else "phone:screenshot_error"
            return {"intent": "phone_screenshot", "reply": reply, "action": action}

        if any(p in lower for p in ("phone status", "phone battery", "check phone", "check my phone")):
            ps = self.phone.status(detailed=True)
            if ps["connected"]:
                bat = f"Battery is {ps['battery_percent']} percent." if ps["battery_percent"] is not None else ""
                lock_str = "locked" if ps["locked"] else "unlocked"
                reply = f"Phone {ps['model']} is connected over {ps['transport']} and currently {lock_str}. {bat}".strip()
            else:
                reply = "No Android phone is currently connected via ADB."
            self.speaker.speak(reply)
            return {"intent": "phone_status", "reply": reply, "action": "phone:status"}

        if any(p in lower for p in ("next short on phone", "scroll phone", "swipe phone")):
            reply = self.phone.key_action("swipe_next")
            self.speaker.speak(reply)
            return {"intent": "phone_swipe", "reply": reply, "action": "phone:swipe_next"}

        if "phone home" in lower or "home on phone" in lower:
            reply = self.phone.key_action("home")
            self.speaker.speak(reply)
            return {"intent": "phone_home", "reply": reply, "action": "phone:home"}

        if "phone back" in lower or "back on phone" in lower:
            reply = self.phone.key_action("back")
            self.speaker.speak(reply)
            return {"intent": "phone_back", "reply": reply, "action": "phone:back"}

        if "phone volume up" in lower:
            reply = self.phone.key_action("volume_up")
            self.speaker.speak(reply)
            return {"intent": "phone_vol_up", "reply": reply, "action": "phone:volume_up"}

        if "phone volume down" in lower:
            reply = self.phone.key_action("volume_down")
            self.speaker.speak(reply)
            return {"intent": "phone_vol_down", "reply": reply, "action": "phone:volume_down"}

        # 2. App & URL launching (Desktop)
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
