"""J.A.R.V.I.S. V6.5 Offline Intent Router, Memory, Reminders, Phone & Cognitive Brain."""

import datetime
import os
import re
import subprocess
from typing import Any, Optional

from . import automator
from .clap_detector import ClapWakeDetector
from .memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from .offline_brain import OfflineBrain
from .phone_controller import PhoneController
from .ring_light import RingLightOverlay
from .scroller import UniversalScroller
from .tts import OfflineSpeaker


class JarvisBrain:
    """Processes voice or text commands offline and executes desktop, phone & cognitive actions."""

    def __init__(
        self,
        scroller: UniversalScroller,
        speaker: OfflineSpeaker,
        phone: Optional[PhoneController] = None,
        memory: Optional[MemoryStore] = None,
        reminders: Optional[ReminderStore] = None,
        ring_light: Optional[RingLightOverlay] = None,
        clap: Optional[ClapWakeDetector] = None,
    ) -> None:
        self.scroller = scroller
        self.speaker = speaker
        self.phone = phone or PhoneController()
        self.memory = memory or MemoryStore()
        self.reminders = reminders or ReminderStore()
        self.ring_light = ring_light or RingLightOverlay()
        self.clap = clap
        self.offline_brain = OfflineBrain(self.memory)

    def _finish(self, user_text: str, intent: str, reply: str, action: str, speak: bool = True) -> dict[str, Any]:
        if speak:
            self.speaker.speak(reply)
        self.memory.log_turn(user_text, reply, intent)
        return {"intent": intent, "reply": reply, "action": action}

    def handle_command(self, raw_text: str, source: str = "hud") -> dict[str, Any]:
        text = raw_text.strip()
        if (
            source == "voice"
            and self.memory.personalization.get("wake_word_only")
            and "jarvis" not in text.lower()
        ):
            return {"intent": "ignored_no_wake", "reply": "", "action": "wake:ignored"}

        lower = re.sub(r"^(?:hey\s+)?jarvis[\s,:-]*", "", text.lower()).strip()
        if not lower:
            name = self.memory.personalization.get("user_name", "Sir")
            return self._finish(text, "wake", f"Yes {name}, I am listening.", "wake")

        # 1. Universal Auto-Scroller controls
        if any(
            p in lower
            for p in (
                "activate auto scroll",
                "activate auto-scroll",
                "start auto scroll",
                "enable auto scroll",
                "auto scrolling",
                "scroll shorts for me",
            )
        ):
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
            return self._finish(text, "scroller_start", reply, f"scroller:{mode}")

        if any(p in lower for p in ("stop scroll", "deactivate auto", "pause scroll", "disable scroll", "stop auto")):
            self.scroller.stop()
            return self._finish(text, "scroller_stop", "Universal scroller deactivated.", "scroller:stop")

        if any(p in lower for p in ("next short", "next reel", "scroll down", "next video")) and "phone" not in lower:
            self.scroller.next_short()
            return self._finish(text, "scroller_next", "Advancing to the next item.", "scroller:next")

        if any(p in lower for p in ("previous short", "prev short", "scroll up", "last video")) and "phone" not in lower:
            self.scroller.prev_short()
            return self._finish(text, "scroller_prev", "Returning to the previous item.", "scroller:prev")

        if "scroll faster" in lower or ("faster" in lower and "scroll" in lower):
            st = self.scroller.state()
            new_int = max(4.0, st["interval_sec"] - 3.0)
            new_spd = min(10, st["smooth_speed"] + 2)
            self.scroller.configure(interval_sec=new_int, smooth_speed=new_spd)
            return self._finish(text, "scroller_faster", f"Scroll pace increased. Interval set to {int(new_int)} seconds.", "scroller:faster")

        if "scroll slower" in lower or ("slower" in lower and "scroll" in lower):
            st = self.scroller.state()
            new_int = min(60.0, st["interval_sec"] + 4.0)
            new_spd = max(1, st["smooth_speed"] - 2)
            self.scroller.configure(interval_sec=new_int, smooth_speed=new_spd)
            return self._finish(text, "scroller_slower", f"Scroll pace reduced. Interval set to {int(new_int)} seconds.", "scroller:slower")

        if "smooth scroll" in lower:
            self.scroller.start(mode="smooth")
            return self._finish(text, "scroller_smooth", "Smooth reading scroll mode is now active.", "scroller:smooth")

        if "shorts mode" in lower or "smart mode" in lower:
            self.scroller.start(mode="smart_shorts")
            return self._finish(text, "scroller_shorts", "Smart end-of-short vision mode is now active.", "scroller:smart_shorts")

        # 2. Persistent Memory & Personalization
        m_name = re.match(r"^(?:my name is|call me)\s+(.+)$", lower)
        if m_name:
            user_name = m_name.group(1).strip().title()
            self.memory.update_personalization({"user_name": user_name})
            self.memory.add_memory(f"User's name is {user_name}", category="profile")
            return self._finish(text, "set_name", f"Understood. I will address you as {user_name}.", f"memory:name:{user_name}")

        m_rem = re.match(r"^(?:remember(?:\s+that)?|save\s+to\s+memory|note\s+that)\s+(.+)$", text, flags=re.IGNORECASE)
        if m_rem:
            fact = re.sub(r"^(?:hey\s+)?jarvis[\s,:-]*", "", m_rem.group(1).strip(), flags=re.IGNORECASE)
            fact = re.sub(r"^(?:remember(?:\s+that)?|save\s+to\s+memory|note\s+that)\s+", "", fact, flags=re.IGNORECASE).strip()
            item = self.memory.add_memory(fact, category="fact")
            return self._finish(text, "memory_add", f"Saved to long-term memory: {item['content']}", f"memory:add:{item['id']}")

        m_forget = re.match(r"^forget\s+(?:about\s+)?(.+)$", lower)
        if m_forget:
            cnt = self.memory.forget_matching(m_forget.group(1))
            reply = f"Removed {cnt} matching memory entry(s)." if cnt else "No matching memory entry found."
            return self._finish(text, "memory_forget", reply, "memory:forget")

        if any(p in lower for p in ("list memories", "show memory", "what do you remember", "show memories")):
            mems = self.memory.list_memories(limit=5)
            if not mems:
                return self._finish(text, "memory_list", "Your local memory bank is currently empty.", "memory:list")
            summary = "; ".join(m["content"] for m in mems[:4])
            return self._finish(text, "memory_list", f"Recent stored memories: {summary}", "memory:list")

        # 3. Reminders & Alarms (reminders.db)
        if any(p in lower for p in ("list reminders", "show reminders", "my reminders", "upcoming reminders")):
            rems = self.reminders.list_reminders()
            if not rems:
                return self._finish(text, "reminder_list", "You have no active reminders.", "reminder:list")
            msg = "; ".join(f"#{r['id']} {r['text']} at {r['due_display']}" for r in rems[:4])
            return self._finish(text, "reminder_list", f"Active reminders: {msg}", "reminder:list")

        m_del_rem = re.match(r"^(?:delete|cancel|remove)\s+reminder\s+(\d+)$", lower)
        if m_del_rem:
            rid = int(m_del_rem.group(1))
            ok = self.reminders.delete_reminder(rid)
            return self._finish(text, "reminder_delete", f"Reminder {rid} cancelled." if ok else f"Reminder {rid} not found.", f"reminder:delete:{rid}")

        if any(k in lower for k in ("remind me", "set reminder", "set a reminder", "set alarm", "set an alarm")):
            parsed = parse_reminder_phrase(text)
            if parsed:
                task, due_ts = parsed
                item = self.reminders.add_reminder(task, due_ts)
                return self._finish(
                    text,
                    "reminder_add",
                    f"Reminder scheduled: '{item['text']}' for {item['due_display']}.",
                    f"reminder:add:{item['id']}",
                )
            return self._finish(text, "reminder_parse_error", "Please specify a time, like 'Remind me in 10 minutes to take a break'.", "reminder:invalid")

        # 4. Ring Light & Clap Sensor Controls
        if "ring light" in lower:
            if any(w in lower for w in ("off", "stop", "disable", "close")):
                self.ring_light.turn_off()
                return self._finish(text, "ring_light_off", "Ring light deactivated.", "ring_light:off")
            if "brighter" in lower or "up" in lower:
                st = self.ring_light.adjust(delta=0.15)
                return self._finish(text, "ring_light_adjust", f"Ring light brightness at {int(st['brightness']*100)} percent.", "ring_light:brighter")
            if "dimmer" in lower or "down" in lower:
                st = self.ring_light.adjust(delta=-0.15)
                return self._finish(text, "ring_light_adjust", f"Ring light brightness at {int(st['brightness']*100)} percent.", "ring_light:dimmer")
            tone = next((t for t in ("warm", "cool", "cyber", "daylight") if t in lower), None)
            self.ring_light.turn_on(tone=tone)
            return self._finish(text, "ring_light_on", "Studio ring light activated.", f"ring_light:on:{tone or 'daylight'}")

        if "clap wake" in lower or "clap sensor" in lower or "clap detection" in lower:
            if self.clap is None:
                return self._finish(text, "clap_unavailable", "Clap wake sensor is unavailable.", "clap:unavailable")
            if any(w in lower for w in ("off", "stop", "disable")):
                self.clap.stop()
                self.memory.update_personalization({"clap_wake": False})
                return self._finish(text, "clap_off", "Clap wake sensor disabled.", "clap:off")
            st = self.clap.start()
            self.memory.update_personalization({"clap_wake": True})
            return self._finish(text, "clap_on", f"Clap wake sensor status: {st}. Double-clap anytime to wake.", f"clap:{st}")

        # 5. Android Phone Control via ADB (including WhatsApp & SMS)
        m_wa = re.match(
            r"^(?:send\s+)?whatsapp\s+(?:message\s+)?(?:to\s+)?(.+?)\s+(?:saying|that|message|:)\s+(.+)$",
            lower,
        )
        if m_wa:
            reply = self.phone.send_whatsapp(m_wa.group(1), m_wa.group(2))
            return self._finish(text, "phone_whatsapp", reply, f"phone:whatsapp:{m_wa.group(1).strip()}")

        m_sms = re.match(
            r"^(?:send\s+)?(?:sms|text(?:\s+message)?)\s+(?:to\s+)?(.+?)\s+(?:saying|that|:)\s+(.+)$",
            lower,
        )
        if m_sms:
            reply = self.phone.send_sms(m_sms.group(1), m_sms.group(2))
            return self._finish(text, "phone_sms", reply, f"phone:sms:{m_sms.group(1).strip()}")

        if re.search(r"\bunlock\b.*\b(phone|mobile|device)\b", lower) or lower in ("unlock", "unlock phone", "unlock my phone"):
            reply = self.phone.unlock()
            return self._finish(text, "phone_unlock", reply, "phone:unlock")

        if re.search(r"\block\b.*\b(phone|mobile|device)\b", lower) or lower in ("lock phone", "lock my phone"):
            reply = self.phone.lock()
            return self._finish(text, "phone_lock", reply, "phone:lock")

        m_phone_open = re.match(
            r"^(?:open|launch|start)\s+(.+?)\s+(?:in|on)\s+(?:my\s+|the\s+)?(?:phone|mobile|android|device)$",
            lower,
        )
        if m_phone_open or any(k in lower for k in ("jiohotstar", "jio hotstar", "geo word star", "geo hotstar", "hotstar")):
            target = m_phone_open.group(1).strip() if m_phone_open else re.sub(r"^(?:open|launch|start)\s+", "", lower)
            reply = self.phone.open_app(target)
            return self._finish(text, "phone_open_app", reply, f"phone:open:{target}")

        m_call = re.match(r"^(?:call|dial|ring)\s+(.+)$", lower)
        if m_call:
            target = m_call.group(1).strip()
            reply = self.phone.call_contact(target)
            return self._finish(text, "phone_call", reply, f"phone:call:{target}")

        if any(p in lower for p in ("answer call", "pick up call", "accept call")):
            return self._finish(text, "phone_answer", self.phone.key_action("answer_call"), "phone:answer_call")

        if any(p in lower for p in ("end call", "hang up", "cut call", "disconnect call")):
            return self._finish(text, "phone_end_call", self.phone.key_action("end_call"), "phone:end_call")

        if any(p in lower for p in ("phone screenshot", "screenshot my phone", "capture phone screen")):
            fname, reply = self.phone.take_screenshot()
            action = f"screenshot:{fname}" if fname else "phone:screenshot_error"
            return self._finish(text, "phone_screenshot", reply, action)

        if any(p in lower for p in ("phone status", "phone battery", "check phone", "check my phone")):
            ps = self.phone.status(detailed=True)
            if ps["connected"]:
                bat = f"Battery is {ps['battery_percent']} percent." if ps["battery_percent"] is not None else ""
                lock_str = "locked" if ps["locked"] else "unlocked"
                reply = f"Phone {ps['model']} is connected over {ps['transport']} and currently {lock_str}. {bat}".strip()
            else:
                reply = "No Android phone is currently connected via ADB."
            return self._finish(text, "phone_status", reply, "phone:status")

        if any(p in lower for p in ("next short on phone", "scroll phone", "swipe phone")):
            return self._finish(text, "phone_swipe", self.phone.key_action("swipe_next"), "phone:swipe_next")

        if "phone home" in lower or "home on phone" in lower:
            return self._finish(text, "phone_home", self.phone.key_action("home"), "phone:home")

        if "phone back" in lower or "back on phone" in lower:
            return self._finish(text, "phone_back", self.phone.key_action("back"), "phone:back")

        if "phone volume up" in lower:
            return self._finish(text, "phone_vol_up", self.phone.key_action("volume_up"), "phone:volume_up")

        if "phone volume down" in lower:
            return self._finish(text, "phone_vol_down", self.phone.key_action("volume_down"), "phone:volume_down")

        # 6. Window Tiling, Brightness, File Organizer & Workspaces
        if any(p in lower for p in ("snap window left", "tile window left", "split left", "window left")):
            return self._finish(text, "window_tile", automator.tile_window("left"), "window:left")

        if any(p in lower for p in ("snap window right", "tile window right", "split right", "window right")):
            return self._finish(text, "window_tile", automator.tile_window("right"), "window:right")

        if any(p in lower for p in ("maximize window", "full screen window")):
            return self._finish(text, "window_tile", automator.tile_window("maximize"), "window:maximize")

        if any(p in lower for p in ("switch window", "next window", "alt tab")):
            return self._finish(text, "window_tile", automator.tile_window("switch"), "window:switch")

        if any(p in lower for p in ("next desktop", "virtual desktop right")):
            return self._finish(text, "window_tile", automator.tile_window("desktop_right"), "window:desktop_right")

        if any(p in lower for p in ("previous desktop", "virtual desktop left")):
            return self._finish(text, "window_tile", automator.tile_window("desktop_left"), "window:desktop_left")

        m_bright = re.search(r"(?:set\s+)?brightness\s+(?:to\s+)?(\d{1,3})", lower)
        if m_bright:
            return self._finish(text, "brightness", automator.set_brightness(level=int(m_bright.group(1))), "display:brightness")
        if "brightness up" in lower or "increase brightness" in lower:
            return self._finish(text, "brightness", automator.set_brightness(delta=15), "display:brightness_up")
        if "brightness down" in lower or "decrease brightness" in lower:
            return self._finish(text, "brightness", automator.set_brightness(delta=-15), "display:brightness_down")

        if "organize downloads" in lower or "clean downloads" in lower:
            return self._finish(text, "organize_files", automator.organize_folder("downloads"), "files:organize_downloads")
        if "organize desktop" in lower:
            return self._finish(text, "organize_files", automator.organize_folder("desktop"), "files:organize_desktop")

        m_find = re.match(r"^find\s+file\s+(.+)$", lower)
        if m_find:
            return self._finish(text, "find_file", automator.find_files(m_find.group(1)), "files:search")

        m_ws = re.match(r"^(?:open|launch)\s+(?:my\s+)?(.+?)\s+workspace$", lower)
        if m_ws:
            ws = self.memory.get_workspace(m_ws.group(1))
            if ws:
                try:
                    subprocess.Popen([ws.get("app", "code"), ws["path"]], shell=True)
                    reply = f"Opening workspace '{m_ws.group(1)}' at {ws['path']}."
                except Exception as exc:
                    reply = f"Could not open workspace: {exc}"
            else:
                reply = f"Workspace '{m_ws.group(1)}' not found in my_workspaces.json."
            return self._finish(text, "open_workspace", reply, f"workspace:{m_ws.group(1)}")

        # 7. Desktop App & URL launching
        m_open = re.match(r"^(?:open|launch|start)\s+(.+)$", lower)
        if m_open:
            target = m_open.group(1).strip()
            reply = automator.open_target(target)
            return self._finish(text, "open_app", reply, f"open:{target}")

        # 8. Media & System controls
        if "volume up" in lower or "increase volume" in lower:
            return self._finish(text, "volume_up", automator.media_action("volume_up"), "media:volume_up")

        if "volume down" in lower or "decrease volume" in lower:
            return self._finish(text, "volume_down", automator.media_action("volume_down"), "media:volume_down")

        if "mute" in lower:
            return self._finish(text, "mute", automator.media_action("mute"), "media:mute", speak=False)

        if "play pause" in lower or "pause media" in lower or "resume media" in lower:
            return self._finish(text, "play_pause", automator.media_action("play_pause"), "media:play_pause")

        if "screenshot" in lower or "capture screen" in lower:
            path = automator.take_screenshot()
            fname = os.path.basename(path)
            return self._finish(text, "screenshot", f"Screenshot captured and saved as {fname}.", f"screenshot:{fname}")

        if "minimize" in lower:
            return self._finish(text, "minimize", automator.minimize_all(), "window:minimize")

        if "clipboard" in lower:
            clip = automator.read_clipboard()
            if "save clipboard" in lower and clip:
                item = self.memory.add_memory(f"Clipboard note: {clip[:280]}", category="clipboard")
                return self._finish(text, "clipboard_save", f"Saved clipboard snippet to memory (#{item['id']}).", "clipboard:saved")
            reply = f"Clipboard contains: {clip[:160]}" if clip else "Your clipboard is currently empty."
            return self._finish(text, "clipboard", reply, "clipboard:read")

        # 9. System diagnostics & time
        if any(p in lower for p in ("system status", "diagnostics", "cpu", "ram", "battery")):
            t = automator.get_telemetry()
            bat_str = f"Battery is at {int(t['battery_percent'])} percent." if t["battery_percent"] is not None else "Running on AC power."
            reply = f"All systems nominal. CPU load is {t['cpu_percent']} percent, memory usage is {t['ram_percent']} percent. {bat_str}"
            return self._finish(text, "system_status", reply, "telemetry:status")

        if "time" in lower or "date" in lower:
            now = datetime.datetime.now()
            reply = f"It is {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."
            return self._finish(text, "time", reply, "clock")

        if "help" in lower or "what can you do" in lower:
            reply = (
                "I run 100% offline with persistent memory, reminders, Android phone ADB control, "
                "ring light, window tiling, clap wake, and exact-timing Shorts auto-scroll."
            )
            return self._finish(text, "help", reply, "help")

        # 10. True 100% Offline Cognitive Brain (Vector Memory + Math/Units/Tools + Local Ollama)
        res = self.offline_brain.think(text)
        return self._finish(text, res["intent"], res["reply"], res["action"])
