"""J.A.R.V.I.S. V6.5 Offline Intent Router, Memory, Reminders, Generators, Phone & Cognitive Brain."""

import datetime
import os
import re
import subprocess
import time
from typing import Any, Optional

from . import automator, content_generator, model3d_generator, vision_ocr
from .clap_detector import ClapWakeDetector
from .memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from .offline_brain import OfflineBrain
from .phone_controller import PhoneController
from .ring_light import RingLightOverlay
from .scroller import UniversalScroller
from .speech_corrector import build_whisper_context, correct_transcript, matches_wake_word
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
        self.undo_stack: list[dict[str, Any]] = []
        self.wake_until = 0.0

    def _finish(
        self,
        user_text: str,
        intent: str,
        reply: str,
        action: str,
        speak: bool = True,
        artifact: Optional[dict[str, Any]] = None,
        ui_command: Optional[str] = None,
        source: str = "hud",
    ) -> dict[str, Any]:
        if speak and reply:
            self.speaker.speak(reply)
        self.memory.log_turn(user_text, reply, intent, action=action, source=source)
        out: dict[str, Any] = {"intent": intent, "reply": reply, "action": action}
        if artifact:
            out["artifact"] = artifact
        if ui_command:
            out["ui_command"] = ui_command
        return out

    def panic_stop(self) -> str:
        """Global Kill Switch: stops speech, scroller, ring light, clap wake & pending shutdown."""
        self.speaker.stop_speaking()
        self.scroller.stop()
        self.ring_light.turn_off()
        if self.clap:
            self.clap.stop()
        automator.abort_power()
        return "Emergency stop executed. All active automations halted."

    def undo_last(self) -> str:
        """Reverses the most recent reversible command (workspace, file organization, ring light, scroller, power)."""
        if not self.undo_stack:
            return "There is no recent action to undo."
        item = self.undo_stack.pop()
        kind = item.get("kind")
        if kind == "workspace":
            closed = 0
            for pid in item.get("pids", []):
                try:
                    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
                    closed += 1
                except Exception:
                    pass
            return f"Successfully reversed the last workspace command ({closed} app process(es) closed)."
        if kind == "files":
            restored = automator.undo_file_moves(item.get("moves", []))
            return f"Successfully restored {restored} moved file(s) back to their original folder."
        if kind == "ring_light":
            if item.get("prev_active"):
                self.ring_light.turn_on()
            else:
                self.ring_light.turn_off()
            return "Restored ring light to its previous state."
        if kind == "scroller":
            if item.get("prev_active"):
                self.scroller.start()
            else:
                self.scroller.stop()
            return "Restored auto-scroller state."
        if kind == "power":
            return automator.abort_power()
        return "Successfully reversed the last command."

    @staticmethod
    def _parse_whatsapp_command(lower: str) -> Optional[tuple[str, str, bool]]:
        """Parse desktop/phone WhatsApp message intents -> (recipient, message, force_desktop) or None."""
        norm = lower.replace("whats app", "whatsapp").strip()
        if re.match(r"^(?:open|launch|start)\s+whatsapp(?:\s+(?:in|on)\s+(?:my\s+|the\s+)?(?:phone|mobile|android|device|laptop|pc|computer|desktop))?$", norm):
            return None

        force_desktop = bool(re.search(r"\b(?:laptop|pc|computer|desktop)\b", norm))
        cleaned = re.sub(
            r"\b(?:on|in)\s+(?:my\s+|the\s+)?(?:laptop|pc|computer|desktop|phone|mobile|android|device)\b",
            "",
            norm,
        ).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)

        m_msg_to = re.match(r"^send\s+(?:a\s+)?(.+?)\s+to\s+(?:my\s+)?(.+?)\s+(?:on|in)\s+whatsapp$", cleaned)
        if m_msg_to:
            body = m_msg_to.group(1).strip()
            recip = m_msg_to.group(2).strip()
            if body in ("msg", "message", "text"):
                body = ""
            return recip, body, force_desktop

        m_std = re.match(
            r"^(?:send\s+)?(?:a\s+)?(?:whatsapp(?:\s+(?:msg|message))?|(?:msg|message)\s+(?:on|in)\s+whatsapp)\s+(?:to\s+)?(?:my\s+)?(.+?)\s+(?:saying|that|message|msg|:)\s+(.+)$",
            cleaned,
        )
        if m_std:
            return m_std.group(1).strip(), m_std.group(2).strip(), force_desktop

        m_direct = re.match(
            r"^(?:message|msg|text)\s+(?:my\s+)?(.+?)\s+(?:on|in)\s+whatsapp(?:\s+(?:saying|that|:)\s+(.+))?$",
            cleaned,
        )
        if m_direct:
            return m_direct.group(1).strip(), (m_direct.group(2) or "").strip(), force_desktop

        m_to_only = re.match(
            r"^(?:send\s+)?(?:a\s+)?(?:whatsapp(?:\s+(?:msg|message))?|(?:msg|message)\s+(?:on|in)\s+whatsapp)\s+to\s+(?:my\s+)?(.+)$",
            cleaned,
        )
        if m_to_only:
            return m_to_only.group(1).strip(), "", force_desktop

        m_msg_on_wa_to = re.match(r"^send\s+(?:a\s+)?(.+?)\s+(?:on|in)\s+whatsapp\s+to\s+(?:my\s+)?(.+)$", cleaned)
        if m_msg_on_wa_to:
            body = m_msg_on_wa_to.group(1).strip()
            recip = m_msg_on_wa_to.group(2).strip()
            if body not in ("msg", "message", "text"):
                return recip, body, force_desktop

        if re.match(
            r"^(?:send\s+(?:a\s+)?(?:msg|message)\s+(?:on|in)\s+whatsapp|send\s+(?:a\s+)?whatsapp\s+(?:msg|message)|(?:msg|message)\s+(?:on|in)\s+whatsapp|whatsapp\s+(?:msg|message))$",
            cleaned,
        ):
            return "", "", True

        return None

    def get_whisper_context(self) -> tuple[str, str]:
        """Return personalized (initial_prompt, hotwords) grounded in user contacts & workspaces."""
        p = self.memory.personalization
        assistant = str(p.get("assistant_name", "Jarvis")).strip() or "Jarvis"
        user_name = str(p.get("user_name", "Sir")).strip() or "Sir"
        contacts = list((self.phone.get_config().get("contacts") or {}).keys())
        workspaces = list(self.memory.workspaces.keys())
        return build_whisper_context(
            assistant_name=assistant,
            user_name=user_name,
            contacts=contacts,
            workspaces=workspaces,
        )

    def handle_command(self, raw_text: str, source: str = "hud") -> dict[str, Any]:
        wake_phrase = str(self.memory.personalization.get("assistant_name", "jarvis")).lower().strip(".")
        if source == "voice":
            contacts = list((self.phone.get_config().get("contacts") or {}).keys())
            text = correct_transcript(raw_text, assistant_name=wake_phrase or "jarvis", contacts=contacts)
        else:
            text = raw_text.strip()

        has_wake = matches_wake_word(text, assistant_name=wake_phrase or "jarvis")
        if source == "voice" and self.memory.personalization.get("wake_word_only"):
            if not has_wake and time.monotonic() > self.wake_until:
                return {"intent": "ignored_no_wake", "reply": "", "action": "wake:ignored"}
            if has_wake:
                self.wake_until = time.monotonic() + 22.0

        wake_alt = "|".join(
            [r"j\.?a\.?r\.?v\.?i\.?s\.?", "jervis", "javis", "jarves", re.escape(wake_phrase or "jarvis")]
        )
        # Strip REPEATED wake prefixes (e.g. "Hey Jarvis, hey Jarvis.") and trailing punctuation (from Qwen3-ASR)
        lower = text.lower().strip()
        while True:
            next_lower = re.sub(rf"^(?:hey\s+|hi\s+|hello\s+|ok\s+)?(?:{wake_alt})[,\s:.\-!?]*", "", lower).strip()
            if next_lower == lower:
                break
            lower = next_lower
        lower = lower.strip(" \t\r\n.,!?;:")
        if not lower:
            self.wake_until = time.monotonic() + 22.0
            name = self.memory.personalization.get("user_name", "Sir")
            return self._finish(text, "wake", f"Yes {name}, I am listening.", "wake", source=source)

        # Quick verbal voice-interrupt / standby
        if lower in ("stop talking", "stop speaking", "be quiet", "shut up", "silence"):
            self.speaker.stop_speaking()
            return self._finish(text, "stop_speaking", "Standing by.", "tts:stop", speak=False, source=source)
        if lower in ("stop listening", "go to sleep", "standby mode"):
            self.wake_until = 0.0
            return self._finish(text, "standby", "Standing by, Sir.", "wake:standby", source=source)

        # Split chained "X and then Y" voice commands (e.g. "Open Chrome and then in Chrome, open YouTube.")
        if re.search(r"\band\s+then\b", lower) and len(lower) < 120:
            parts = [p.strip(" \t\r\n.,!?;:") for p in re.split(r"\band\s+then\b", lower, maxsplit=1)]
            if len(parts) == 2 and parts[0] and parts[1]:
                part2 = re.sub(r"^(?:in|on)\s+[a-z0-9 ]+,\s*", "", parts[1]).strip()
                r1 = self.handle_command(parts[0], source="chain")
                r2 = self.handle_command(part2, source="chain")
                if r1.get("intent") != "offline_fallback" and r2.get("intent") != "offline_fallback":
                    return self._finish(
                        text,
                        "chained_command",
                        f"{r1['reply']} {r2['reply']}".strip(),
                        f"chain:{r1['action']}+{r2['action']}",
                        speak=False,
                        source=source,
                    )

        # Passively capture personal facts stated naturally (restored across sessions)
        self.memory.maybe_capture_personal_fact(text)

        # 0. Emergency Kill Switch / Panic Stop / Undo
        if any(p in lower for p in ("panic stop", "emergency stop", "stop everything", "kill switch")):
            msg = self.panic_stop()
            return self._finish(text, "panic_stop", msg, "system:panic_stop", speak=False, ui_command="panic")

        if lower in ("undo", "undo last", "undo that", "reverse last command", "undo last command"):
            msg = self.undo_last()
            return self._finish(text, "undo", msg, "system:undo")

        if any(p in lower for p in ("cancel shutdown", "abort shutdown", "stop shutdown", "cancel restart")):
            return self._finish(text, "abort_power", automator.abort_power(), "power:abort")

        # 0.5 UI Tab Voice Navigation & 3D Viewport Canvas
        if lower in ("open chat", "go to chat", "show chat", "chat tab"):
            return self._finish(text, "nav_chat", "Opening Chat.", "nav:chat", ui_command="nav:chat")
        if lower in ("open dashboard", "go to dashboard", "show dashboard", "dashboard tab"):
            return self._finish(text, "nav_dashboard", "Opening Dashboard.", "nav:dashboard", ui_command="nav:dashboard")
        if lower in ("open settings", "show settings"):
            return self._finish(text, "nav_settings", "Opening Settings.", "nav:settings", ui_command="nav:settings")
        if lower in ("go home", "open home", "show sphere"):
            return self._finish(text, "nav_home", "Returning to Home core.", "nav:home", ui_command="nav:home")
        if any(p in lower for p in ("open camera", "air hands", "air mode", "barehands", "bare hands", "hand tracking", "gesture mode", "engage suit hud", "suit hud", "helmet hud")):
            return self._finish(
                text,
                "nav_air",
                "Mark 85 visor telemetry online, Sir. Barehands AR and facial lock active.",
                "nav:air",
                ui_command="nav:air",
                source=source,
            )

        if any(p in lower for p in ("house party protocol", "suit diagnostics", "repulsor test", "activate mark 85", "arm mark 85")):
            return self._finish(
                text,
                "house_party_protocol",
                "Initiating House Party Protocol, Sir. Mark 85 schematic exploded and power routing to arc core.",
                "viewport3d:explode",
                ui_command="viewport3d:explode",
                source=source,
            )

        if any(p in lower for p in ("explode model", "explode hologram", "exploded view", "explode suit", "blow it apart", "disassemble")):
            return self._finish(
                text,
                "holo_explode",
                "Expanding holographic assembly into exploded schematic view.",
                "viewport3d:explode",
                ui_command="viewport3d:explode",
                source=source,
            )
        if any(p in lower for p in ("assemble model", "reassemble", "put back together", "collapse model")):
            return self._finish(
                text,
                "holo_assemble",
                "Reassembling holographic components back into unified armor.",
                "viewport3d:assemble",
                ui_command="viewport3d:assemble",
                source=source,
            )
        if any(p in lower for p in ("cyan hologram", "blue hologram", "switch hologram to cyan")):
            return self._finish(text, "holo_mode", "Switching hologram spectrum to Stark cyan.", "holo:cyan", ui_command="holo:cyan", source=source)
        if any(p in lower for p in ("crimson hologram", "red hologram", "switch hologram to crimson")):
            return self._finish(text, "holo_mode", "Switching hologram spectrum to Stark crimson.", "holo:crimson", ui_command="holo:crimson", source=source)
        if any(p in lower for p in ("gold hologram", "amber hologram", "switch hologram to gold")):
            return self._finish(text, "holo_mode", "Switching hologram spectrum to Stark amber-gold.", "holo:gold", ui_command="holo:gold", source=source)
        if any(p in lower for p in ("armor mode", "armor pbr", "metallic armor")):
            return self._finish(text, "holo_mode", "Engaging full metallic PBR armor rendering.", "holo:armor", ui_command="holo:armor", source=source)

        if any(k in lower for k in ("3d model", "3d viewport", "hologram", "mark 85", "mark85", "iron man 3d", "hulkbuster", "quantum core")):
            if "hulkbuster" in lower or "mark 44" in lower:
                model_name = "Hulkbuster Mk 44"
                return self._finish(
                    text,
                    "open_3d_viewport",
                    f"Sir, projecting the heavy {model_name} exo-armor now.",
                    f"viewport3d:{model_name}",
                    ui_command=f"viewport3d:{model_name}",
                    source=source,
                )
            if "quantum" in lower or "mobius" in lower:
                model_name = "Quantum Core"
                return self._finish(
                    text,
                    "open_3d_viewport",
                    f"Sir, projecting the {model_name} gyroscope matrix.",
                    f"viewport3d:{model_name}",
                    ui_command=f"viewport3d:{model_name}",
                    source=source,
                )
            if "reactor" in lower or "arc" in lower:
                model_name = "Arc Reactor Mk VII"
                return self._finish(
                    text,
                    "open_3d_viewport",
                    f"Sir, projecting the holographic {model_name} now.",
                    f"viewport3d:{model_name}",
                    ui_command=f"viewport3d:{model_name}",
                    source=source,
                )
            if "iron man" in lower and "helmet" in lower:
                model_name = "Iron Man Helmet"
                return self._finish(
                    text,
                    "open_3d_viewport",
                    f"Sir, projecting the holographic {model_name} now.",
                    f"viewport3d:{model_name}",
                    ui_command=f"viewport3d:{model_name}",
                    source=source,
                )
            custom_subject = re.sub(
                r"\b(?:generate|create|make|build|show|project|display|open|start|launch|a|an|the|my|3d|model|viewport|hologram|holographic|of|for|in)\b",
                " ",
                lower,
            )
            custom_subject = re.sub(r"\s+", " ", custom_subject).strip()
            if not custom_subject or any(k in lower for k in ("mark 85", "mark85", "iron man")):
                model_name = "Iron Man Mark 85"
                return self._finish(
                    text,
                    "open_3d_viewport",
                    f"Sir, I found the holographic model for {model_name} in our database. Projecting it now.",
                    f"viewport3d:{model_name}",
                    ui_command=f"viewport3d:{model_name}",
                    source=source,
                )

            ollama_model, _ = self.offline_brain.select_model_for_prompt(custom_subject, force_heavy=True)
            fname, _, display_title = model3d_generator.generate_3d_model(custom_subject, ollama_model=ollama_model)
            art = {"type": "model3d", "name": fname, "url": f"/api/generated/models/{fname}"}
            return self._finish(
                text,
                "generate_3d_model",
                f"Synthesized 3D hologram for {display_title} ({fname}). Projecting it now.",
                f"viewport3d:{fname}",
                artifact=art,
                ui_command=f"viewport3d:/api/generated/models/{fname}|{display_title}",
                source=source,
            )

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
            prev_active = self.scroller.state()["active"]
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
            self.undo_stack.append({"kind": "scroller", "prev_active": prev_active})
            return self._finish(text, "scroller_start", reply, f"scroller:{mode}")

        if any(p in lower for p in ("stop scroll", "deactivate auto", "pause scroll", "disable scroll", "stop auto")):
            prev_active = self.scroller.state()["active"]
            self.scroller.stop()
            self.undo_stack.append({"kind": "scroller", "prev_active": prev_active})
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

        # 2. Persistent Memory & Personalization (including Hinglish friend recall)
        if any(p in lower for p in ("mere dost ka naam", "my friend's name", "who is my friend")):
            hits = self.memory.search_memories("friend dost", top_k=2)
            if hits:
                return self._finish(text, "memory_recall", f"From local memory: {hits[0]['content']}", f"memory:recall:{hits[0]['id']}")
            return self._finish(text, "memory_recall", "I don't have your friend's name saved yet. Say 'Remember my friend's name is ...'", "memory:miss")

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

        # 3. Reminders & Alarms (English + Hinglish "4 second ke baad alarm lagao")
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

        if any(k in lower for k in ("remind me", "set reminder", "set a reminder", "set alarm", "set an alarm", "alarm lagao", "alarm")):
            parsed = parse_reminder_phrase(text)
            if parsed:
                task, due_ts = parsed
                item = self.reminders.add_reminder(task, due_ts)
                return self._finish(
                    text,
                    "reminder_add",
                    f"Alarm set. I will remind you for '{item['text']}' at {item['due_display']}.",
                    f"reminder:add:{item['id']}",
                )
            return self._finish(text, "reminder_parse_error", "Please specify a time, like 'Remind me in 10 minutes to take a break'.", "reminder:invalid")

        # 4. Offline Document, Presentation, Code & Image Generators (Shorts #8, #11, #13, #18)
        if "pdf" in lower and any(k in lower for k in ("generate", "create", "make", "banao", "karo")):
            topic = re.sub(r"\b(?:generate|create|make|a|an|ek|pdf|on|about|ke|upar|pe|karo|banao|jarvis)\b", " ", lower)
            topic = re.sub(r"\s+", " ", topic).strip() or "JARVIS Briefing"
            ollama_model, _ = self.offline_brain.select_model_for_prompt(topic, force_heavy=True)
            fname, _ = content_generator.generate_pdf(topic, ollama_model=ollama_model)
            art = {"type": "pdf", "name": fname, "url": f"/api/generated/pdfs/{fname}"}
            return self._finish(text, "generate_pdf", f"Generated PDF report on {topic.title()} ({fname}).", f"gen:pdf:{fname}", artifact=art, source=source)

        if any(k in lower for k in ("ppt", "powerpoint", "presentation", "slides")) and any(w in lower for w in ("generate", "create", "make", "build")):
            topic = re.sub(r"\b(?:generate|create|make|build|a|an|ppt|powerpoint|presentation|slides|on|about|the|topic|of)\b", " ", lower)
            topic = re.sub(r"\s+", " ", topic).strip() or "Artificial Intelligence"
            ollama_model, _ = self.offline_brain.select_model_for_prompt(topic, force_heavy=True)
            fname, _ = content_generator.generate_pptx(topic, ollama_model=ollama_model)
            art = {"type": "pptx", "name": fname, "url": f"/api/generated/ppts/{fname}"}
            return self._finish(text, "generate_pptx", f"Presentation on {topic.title()} generated successfully ({fname}).", f"gen:pptx:{fname}", artifact=art, source=source)

        if any(k in lower for k in ("generate image", "generate an image", "generate the image", "create image", "draw ")) and "3d" not in lower:
            topic = re.sub(r"^(?:generate|create|make|draw)\s+(?:an?\s+|the\s+)?image\s+(?:of\s+)?", "", lower).strip() or "Iron Man"
            fname, _ = content_generator.generate_image(topic)
            art = {"type": "image", "name": fname, "url": f"/api/generated/images/{fname}"}
            return self._finish(text, "generate_image", f"Consider it done. Generated visual for {topic}.", f"gen:image:{fname}", artifact=art, source=source)

        if any(k in lower for k in ("calculator", "code", "script", "program", "html")) and any(w in lower for w in ("make", "build", "create", "write", "banao", "generate")):
            open_vs = "vs code" in lower or "vscode" in lower or "open" in lower or "kholo" in lower
            ollama_model, _ = self.offline_brain.select_model_for_prompt(text, force_heavy=True)
            fname, _ = content_generator.generate_code_project(text, ollama_model=ollama_model, open_in_vscode=open_vs)
            art = {"type": "code", "name": fname, "url": f"/api/generated/code/{fname}"}
            msg = f"Created {fname} and opened it in VS Code." if open_vs else f"Created {fname} in generated/code/."
            return self._finish(text, "generate_code", msg, f"gen:code:{fname}", artifact=art, source=source)

        # 5. Ring Light & Clap Sensor Controls
        if "ring light" in lower or ("lights" in lower and any(w in lower for w in ("turn on", "turn off"))):
            prev_active = self.ring_light.status()["active"]
            if any(w in lower for w in ("off", "stop", "disable", "close")):
                self.ring_light.turn_off()
                self.undo_stack.append({"kind": "ring_light", "prev_active": prev_active})
                return self._finish(text, "ring_light_off", "Ring light deactivated.", "ring_light:off")
            if "brighter" in lower or "up" in lower:
                st = self.ring_light.adjust(delta=0.15)
                return self._finish(text, "ring_light_adjust", f"Ring light brightness at {int(st['brightness']*100)} percent.", "ring_light:brighter")
            if "dimmer" in lower or "down" in lower:
                st = self.ring_light.adjust(delta=-0.15)
                return self._finish(text, "ring_light_adjust", f"Ring light brightness at {int(st['brightness']*100)} percent.", "ring_light:dimmer")
            tone = next((t for t in ("warm", "cool", "cyber", "daylight") if t in lower), None)
            self.ring_light.turn_on(tone=tone)
            self.undo_stack.append({"kind": "ring_light", "prev_active": prev_active})
            return self._finish(text, "ring_light_on", "Turning on the lights, sir.", f"ring_light:on:{tone or 'daylight'}")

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

        # 6. Android Phone Control via ADB (WhatsApp, SMS, Unlock, Apps, Calls)
        if "whatsapp" in lower or "whats app" in lower:
            wa_parsed = self._parse_whatsapp_command(lower)
            if wa_parsed is not None:
                recipient, msg_body, force_desktop = wa_parsed
                try:
                    reply = self.phone.send_whatsapp(recipient, msg_body, force_desktop=force_desktop)
                except TypeError:
                    reply = self.phone.send_whatsapp(recipient, msg_body)
                return self._finish(
                    text,
                    "phone_whatsapp",
                    reply,
                    f"phone:whatsapp:{recipient or 'desktop'}",
                    source=source,
                )

        m_sms = re.match(
            r"^(?:send\s+)?(?:sms|text(?:\s+message)?)\s+(?:to\s+)?(.+?)\s+(?:saying|that|:)\s+(.+)$",
            lower,
        )
        if m_sms:
            reply = self.phone.send_sms(m_sms.group(1), m_sms.group(2))
            return self._finish(text, "phone_sms", reply, f"phone:sms:{m_sms.group(1).strip()}")

        if re.search(r"\bunlock\b.*\b(phone|mobile|device)\b", lower) or lower in ("unlock", "unlock phone", "unlock my phone"):
            return self._finish(text, "phone_unlock", self.phone.unlock(), "phone:unlock")

        if re.search(r"\block\b.*\b(phone|mobile|device)\b", lower) or lower in ("lock phone", "lock my phone"):
            return self._finish(text, "phone_lock", self.phone.lock(), "phone:lock")

        m_phone_open = re.match(
            r"^(?:open|launch|start)\s+(.+?)\s+(?:in|on)\s+(?:my\s+|the\s+)?(?:phone|mobile|android|device)$",
            lower,
        )
        if m_phone_open or any(k in lower for k in ("jiohotstar", "jio hotstar", "geo word star", "geo hotstar", "hotstar")):
            target = m_phone_open.group(1).strip() if m_phone_open else re.sub(r"^(?:open|launch|start)\s+", "", lower)
            return self._finish(text, "phone_open_app", self.phone.open_app(target), f"phone:open:{target}")

        if "mere dost ko call karo" in lower or "call my friend" in lower:
            hits = self.memory.search_memories("friend dost", top_k=1)
            target = "friend"
            if hits:
                content = hits[0]["content"]
                m_fn = (
                    re.search(r"(?:naam|name)\s+(?:is\s+)?([a-zA-Z]+)", content, re.I)
                    or re.search(r"\bis\s+([a-zA-Z]+)", content, re.I)
                    or re.search(r"\b([a-zA-Z]+)\s+hai\b", content, re.I)
                )
                if m_fn:
                    target = m_fn.group(1)
            return self._finish(text, "phone_call", self.phone.call_contact(target), f"phone:call:{target}")

        m_call = re.match(r"^(?:call|dial|ring)\s+(.+)$", lower)
        if m_call:
            target = m_call.group(1).strip()
            return self._finish(text, "phone_call", self.phone.call_contact(target), f"phone:call:{target}")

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

        # 7. Maps Route, Amazon/Books/Google/YouTube Search, Play Music, YouTube Stats
        m_route_from = re.search(r"(?:route|directions?|navigate)\s+from\s+(.+?)\s+to\s+(.+)$", lower)
        if m_route_from:
            return self._finish(text, "maps_route", automator.open_route(m_route_from.group(2), m_route_from.group(1)), "maps:route")
        m_route_to = re.search(r"(?:route|directions?|navigate|open\s+maps?)\s+(?:to|for)\s+(.+)$", lower)
        if m_route_to:
            return self._finish(text, "maps_route", automator.open_route(m_route_to.group(1)), "maps:route")

        if "amazon" in lower and any(w in lower for w in ("find", "search", "buy", "look for")):
            q = re.sub(r"\b(?:find|me|a|good|search|buy|look|for|on|in|amazon)\b", " ", lower)
            q = re.sub(r"\s+", " ", q).strip()
            return self._finish(text, "search_amazon", automator.web_search(q, engine="amazon"), f"search:amazon:{q}")

        if "book" in lower and any(w in lower for w in ("find", "search", "google")):
            q = re.sub(r"\b(?:find|search|in|on|google|book|books|of|for)\b", " ", lower)
            q = re.sub(r"\s+", " ", q).strip() or "python for beginners"
            return self._finish(text, "search_books", automator.web_search(q, engine="books"), f"search:books:{q}")

        if "youtube stats" in lower or ("youtube" in lower and any(w in lower for w in ("subscribers", "views", "stats", "channel"))):
            m_h = re.search(r"@[\w-]+", text)
            handle = m_h.group(0) if m_h else str(self.memory.personalization.get("youtube_handle", "@jarvis_ai_spark"))
            res = automator.fetch_youtube_stats(handle)
            if res["ok"]:
                reply = f"Your YouTube channel {res['channel']} has {res['subscribers']} across {res['videos']}."
            else:
                reply = f"Could not reach YouTube right now for {handle} (offline)."
            return self._finish(text, "youtube_stats", reply, f"youtube:stats:{handle}")

        m_yt_search = re.match(r"^(?:search\s+youtube\s+for|youtube\s+search)\s+(.+)$", lower)
        if m_yt_search:
            return self._finish(text, "search_youtube", automator.web_search(m_yt_search.group(1), engine="youtube"), "search:youtube")

        m_g_search = re.match(r"^(?:search\s+(?:on\s+)?google(?:\s+for)?|google)\s+(.+)$", lower)
        if m_g_search:
            return self._finish(text, "search_google", automator.web_search(m_g_search.group(1), engine="google"), "search:google")

        if lower.startswith("play ") and "pause" not in lower:
            song = lower[5:].strip()
            song = "" if song in ("music", "some music", "song", "songs") else song
            return self._finish(text, "play_music", automator.play_music(song), f"media:play:{song or 'music'}")

        # 8. Window Tiling, Brightness, File Organizer, Workspaces & PC Power
        if any(p in lower for p in ("lock laptop", "lock my laptop", "lock pc", "lock my pc", "lock computer", "lock screen")):
            return self._finish(text, "pc_lock", automator.lock_workstation(), "power:lock")

        if any(p in lower for p in ("shut down", "shutdown my pc", "shutdown pc", "shutdown laptop", "power off")):
            self.undo_stack.append({"kind": "power"})
            return self._finish(text, "pc_shutdown", automator.schedule_power("shutdown", 15), "power:shutdown")

        if any(p in lower for p in ("restart my pc", "reboot my pc", "restart laptop")):
            self.undo_stack.append({"kind": "power"})
            return self._finish(text, "pc_restart", automator.schedule_power("restart", 15), "power:restart")

        if any(p in lower for p in ("snap window left", "tile window left", "split left", "window left")):
            return self._finish(text, "window_tile", automator.tile_window("left"), "window:left")

        if any(p in lower for p in ("snap window right", "tile window right", "split right", "window right")):
            return self._finish(text, "window_tile", automator.tile_window("right"), "window:right")

        if any(p in lower for p in ("maximize window", "full screen window")):
            return self._finish(text, "window_tile", automator.tile_window("maximize"), "window:maximize")

        if any(p in lower for p in ("switch window", "switch app", "next window", "alt tab")):
            return self._finish(text, "window_tile", automator.tile_window("switch"), "window:switch")

        if any(p in lower for p in ("next desktop", "virtual desktop right")):
            return self._finish(text, "window_tile", automator.tile_window("desktop_right"), "window:desktop_right")

        if any(p in lower for p in ("previous desktop", "virtual desktop left")):
            return self._finish(text, "window_tile", automator.tile_window("desktop_left"), "window:desktop_left")

        if any(p in lower for p in ("full brightness", "max brightness", "maximum brightness", "100% brightness")):
            return self._finish(text, "brightness", automator.set_brightness(level=100), "display:brightness:100")
        if any(p in lower for p in ("low brightness", "min brightness", "minimum brightness")):
            return self._finish(text, "brightness", automator.set_brightness(level=15), "display:brightness:15")
        m_bright = re.search(r"(?:set\s+)?brightness\s+(?:to\s+)?(\d{1,3})", lower)
        if m_bright:
            return self._finish(text, "brightness", automator.set_brightness(level=int(m_bright.group(1))), "display:brightness")
        if "brightness up" in lower or "increase brightness" in lower:
            return self._finish(text, "brightness", automator.set_brightness(delta=15), "display:brightness_up")
        if "brightness down" in lower or "decrease brightness" in lower:
            return self._finish(text, "brightness", automator.set_brightness(delta=-15), "display:brightness_down")

        if any(p in lower for p in ("organize downloads", "clean downloads", "organize this folder", "organize folder")):
            msg, moves = automator.organize_folder_with_undo("downloads")
            if moves:
                self.undo_stack.append({"kind": "files", "moves": moves})
            return self._finish(text, "organize_files", msg, "files:organize_downloads")
        if "organize desktop" in lower:
            msg, moves = automator.organize_folder_with_undo("desktop")
            if moves:
                self.undo_stack.append({"kind": "files", "moves": moves})
            return self._finish(text, "organize_files", msg, "files:organize_desktop")

        m_find = re.match(r"^find\s+file\s+(.+)$", lower)
        if m_find:
            return self._finish(text, "find_file", automator.find_files(m_find.group(1)), "files:search")

        m_ws = re.match(r"^(?:open|launch|load)\s+(?:my\s+)?(.+?)\s+workspace$", lower)
        if m_ws:
            ws_name = m_ws.group(1).strip()
            ws = self.memory.get_workspace(ws_name)
            if ws:
                msg, pids = automator.open_workspace_bundle(ws)
                self.undo_stack.append({"kind": "workspace", "pids": pids, "name": ws_name})
                reply = f"Loading workspace '{ws_name}'. {msg}"
            else:
                reply = f"Workspace '{ws_name}' not found in my_workspaces.json."
            return self._finish(text, "open_workspace", reply, f"workspace:{ws_name}")

        if "focus timer" in lower or "pomodoro" in lower:
            mins = 25
            mm = re.search(r"(\d+)\s*(?:min|minute|minutes)", lower)
            if mm:
                mins = max(1, min(180, int(mm.group(1))))
            self.reminders.add_reminder(f"Focus session ({mins}m) complete", mins * 60)
            return self._finish(text, "focus_timer", f"Started a {mins}-minute focus session, Sir. I will notify you when complete.", f"focus:{mins}m", source=source)

        if any(p in lower for p in ("what's on my screen", "whats on my screen", "what is on my screen", "read my screen", "analyze my screen", "scan my screen", "explain error on screen", "explain this screen")):
            fname, ocr_txt, win_title = vision_ocr.capture_and_read_screen()
            if ocr_txt:
                snippet = re.sub(r"\s+", " ", ocr_txt)[:1400]
                ans = self.offline_brain.think(
                    f"Active window is '{win_title}'. Screen OCR extracted:\n{snippet}\n\n"
                    f"Answer the user's screen question briefly in 2-3 clear sentences: {text}"
                )
                reply = str(ans["reply"])
                art = {"type": "image", "name": fname, "url": f"/api/screenshots/{fname}"} if fname else None
                return self._finish(text, "screen_vision", reply, f"vision:ocr:{ans['action']}", artifact=art, source=source)
            return self._finish(text, "screen_vision", f"Captured '{win_title}', but no readable text was detected on screen.", "vision:empty", source=source)

        # 9. Desktop App & URL launching
        m_open = re.match(r"^(?:open|launch|start)\s+(.+)$", lower)
        if m_open:
            target = m_open.group(1).strip()
            return self._finish(text, "open_app", automator.open_target(target), f"open:{target}")

        # 10. Media & System controls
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

        # 11. System diagnostics & time
        if any(p in lower for p in ("system status", "diagnostics", "cpu", "ram", "battery", "gpu")):
            t = automator.get_telemetry()
            if t["battery_percent"] is not None:
                rem = f" You have about {t['battery_time_str']} remaining." if t.get("battery_time_str") else ""
                bat_str = f"Battery is at {int(t['battery_percent'])} percent.{rem}"
            else:
                bat_str = "Running on AC power."
            gpu_str = (
                f" GPU load is {int(t['gpu_percent'])} percent at {int(t['gpu_temp_c'])} degrees Celsius."
                if t.get("gpu_percent") is not None and t.get("gpu_temp_c") is not None
                else ""
            )
            if "gpu" in lower and "cpu" not in lower and "system" not in lower and gpu_str:
                reply = f"Sir, {t.get('gpu_name') or 'GPU'} telemetry:{gpu_str}"
            elif "battery" in lower and "cpu" not in lower and "system" not in lower:
                reply = f"Sir, the {bat_str[0].lower()}{bat_str[1:]}"
            else:
                reply = f"All systems nominal. CPU load is {t['cpu_percent']} percent, memory usage is {t['ram_percent']} percent.{gpu_str} {bat_str}"
            return self._finish(text, "system_status", reply, "telemetry:status")

        if "time" in lower or "date" in lower:
            now = datetime.datetime.now()
            reply = f"It is {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."
            return self._finish(text, "time", reply, "clock")

        if "help" in lower or "what can you do" in lower:
            reply = (
                "I run 100% offline: Phone control, Shorts Auto-Scroll, PDF & PowerPoint generators, "
                "3D Hologram Viewport, Ring Light, Reminders, Vector Memory, Maps, VS Code generator, and Undo."
            )
            return self._finish(text, "help", reply, "help")

        # 12. True 100% Offline Cognitive Brain (Vector Memory + Math/Units/Tools + Dual-Model Ollama)
        res = self.offline_brain.think(text)
        return self._finish(text, res["intent"], res["reply"], res["action"], source=source)
