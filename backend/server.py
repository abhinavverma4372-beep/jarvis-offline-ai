"""FastAPI + WebSocket server powering J.A.R.V.I.S. V6.5 Offline AI OS."""

import asyncio
import datetime
import os
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import automator
from .brain import JarvisBrain
from .clap_detector import ClapWakeDetector
from .memory_store import MemoryStore, ReminderStore, parse_reminder_phrase
from .phone_controller import PhoneController
from .ring_light import RingLightOverlay
from .scroller import UniversalScroller
from .tts import OfflineSpeaker
from .voice_listener import OfflineVoiceListener

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIST = os.path.join(BASE_DIR, "frontend", "dist")
SCREENSHOT_DIR = os.path.join(BASE_DIR, "screenshots")
GENERATED_DIR = os.path.join(BASE_DIR, "generated")

app = FastAPI(title="J.A.R.V.I.S. V6.5 Offline AI Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConnectionManager:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    def broadcast_threadsafe(self, payload: dict[str, Any]) -> None:
        if not self.loop or not self.clients:
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(payload), self.loop)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for d in dead:
            self.clients.discard(d)


manager = ConnectionManager()
command_history: list[dict[str, Any]] = []


def on_speaker_state(speaking: bool) -> None:
    manager.broadcast_threadsafe({"type": "speaker", "speaking": speaking, "muted": speaker.muted})


def on_scroller_tick(st: dict[str, Any]) -> None:
    manager.broadcast_threadsafe({"type": "scroller", "scroller": st})


def on_reminder_due(item: dict[str, Any]) -> None:
    msg = f"Reminder: {item['text']}"
    speaker.speak(msg)
    manager.broadcast_threadsafe(
        {
            "type": "reminder_alert",
            "reminder": item,
            "reminders": reminders.list_reminders(),
            "subtitle": msg,
        }
    )


def on_clap_status(status: str) -> None:
    manager.broadcast_threadsafe({"type": "clap_status", "status": status})


def on_double_clap() -> None:
    if voice.status not in ("listening", "starting"):
        voice.start()
    speaker.speak("Yes, I am listening.")
    manager.broadcast_threadsafe({"type": "subtitle", "text": "double clap detected — listening"})


speaker = OfflineSpeaker(on_state=on_speaker_state)
scroller = UniversalScroller(on_tick=on_scroller_tick)
phone = PhoneController()
memory = MemoryStore()
reminders = ReminderStore(on_due=on_reminder_due)
ring_light = RingLightOverlay()
clap = ClapWakeDetector(on_double_clap=on_double_clap, on_status=on_clap_status)
brain = JarvisBrain(
    scroller=scroller,
    speaker=speaker,
    phone=phone,
    memory=memory,
    reminders=reminders,
    ring_light=ring_light,
    clap=clap,
)


def _hydrate_history() -> None:
    """Restore previous persisted conversations from SQLite memory on startup."""
    try:
        turns = memory.recent_turns(limit=40)
        for idx, t in enumerate(reversed(turns), start=1):
            ts = str(t.get("created_at", ""))[-8:] or "--:--:--"
            command_history.append(
                {
                    "id": t.get("id", idx),
                    "time": ts,
                    "source": t.get("source") or "restored",
                    "confidence": 1.0,
                    "input": t["user_text"],
                    "intent": t["intent"],
                    "reply": t["assistant_text"],
                    "action": t.get("action") or f"restored:{t['intent']}",
                    "artifact": None,
                }
            )
    except Exception:
        pass


_hydrate_history()


def record_and_broadcast_command(source: str, user_text: str, result: dict[str, Any], confidence: float = 1.0) -> dict[str, Any]:
    entry = {
        "id": len(command_history) + 1,
        "time": datetime.datetime.now().strftime("%H:%M:%S"),
        "source": source,
        "confidence": confidence,
        "input": user_text,
        "intent": result["intent"],
        "reply": result["reply"],
        "action": result["action"],
        "artifact": result.get("artifact"),
    }
    command_history.insert(0, entry)
    del command_history[40:]
    manager.broadcast_threadsafe(
        {
            "type": "command_event",
            "entry": entry,
            "ui_command": result.get("ui_command"),
            "scroller": scroller.state(),
            "phone": phone.status(detailed=False),
            "ring_light": ring_light.status(),
            "memories": memory.list_memories(limit=30),
            "reminders": reminders.list_reminders(),
            "brain": brain.offline_brain.status(),
        }
    )
    return entry


def on_voice_transcript(text: str, confidence: float) -> None:
    p = memory.personalization
    wake_phrase = str(p.get("assistant_name", "jarvis")).strip() or "jarvis"
    contacts = list((phone.get_config().get("contacts") or {}).keys())
    from .speech_corrector import correct_transcript

    cleaned_text = correct_transcript(text, assistant_name=wake_phrase, contacts=contacts)
    manager.broadcast_threadsafe({"type": "subtitle", "text": cleaned_text or text})
    result = brain.handle_command(cleaned_text or text, source="voice")
    if result["intent"] == "ignored_no_wake":
        return
    record_and_broadcast_command("voice", cleaned_text or text, result, confidence=confidence)


def on_voice_status(status: str) -> None:
    manager.broadcast_threadsafe({"type": "voice_status", "status": status, "voice": voice.info()})


def on_voice_activity(activity: dict[str, Any]) -> None:
    manager.broadcast_threadsafe({"type": "voice_activity", "activity": activity})


voice = OfflineVoiceListener(
    on_transcript=on_voice_transcript,
    on_status=on_voice_status,
    is_speaking=lambda: speaker.speaking,
    on_activity=on_voice_activity,
    prompt_provider=brain.get_whisper_context,
    on_barge_in=speaker.stop_speaking,
)


def _apply_voice_prefs(restart_if_needed: bool = False) -> None:
    p = memory.personalization
    needs_restart = voice.configure(
        model_pref=str(p.get("stt_model", "auto") or "auto"),
        language_pref=str(p.get("stt_language", "auto") or "auto"),
        sensitivity=str(p.get("stt_sensitivity", "balanced") or "balanced"),
        device_pref=str(p.get("stt_device", "") or ""),
        barge_in_enabled=bool(p.get("stt_barge_in", False)),
    )
    if restart_if_needed and needs_restart:
        voice.restart()


@app.on_event("startup")
async def on_startup() -> None:
    manager.set_loop(asyncio.get_running_loop())
    speaker.configure(
        voice_name=str(memory.personalization.get("tts_voice", "")),
        rate=int(memory.personalization.get("tts_rate", 178) or 178),
    )
    _apply_voice_prefs(restart_if_needed=False)
    if memory.personalization.get("auto_listen_on_start", True):
        voice.start()
    if memory.personalization.get("clap_wake"):
        clap.start()

    async def telemetry_loop() -> None:
        tick_idx = 0
        while True:
            await asyncio.sleep(1.5)
            tick_idx += 1
            if manager.clients:
                p_state = await asyncio.to_thread(phone.status, tick_idx % 2 == 1)
                t_state = await asyncio.to_thread(automator.get_telemetry)
                await manager.broadcast(
                    {
                        "type": "telemetry",
                        "telemetry": t_state,
                        "scroller": scroller.state(),
                        "phone": p_state,
                        "ring_light": ring_light.status(),
                        "clap_status": clap.status,
                        "voice_status": voice.status,
                        "voice": voice.info(),
                        "speaker": {"speaking": speaker.speaking, "muted": speaker.muted},
                        "brain": brain.offline_brain.status(),
                    }
                )

    asyncio.create_task(telemetry_loop())


class CommandBody(BaseModel):
    text: str


class ScrollerBody(BaseModel):
    active: bool | None = None
    mode: str | None = None
    interval_sec: float | None = None
    smooth_speed: int | None = None
    scroll_method: str | None = None


class HeartbeatBody(BaseModel):
    current_time: float = 0.0
    duration: float = 0.0
    center_x: float | None = None
    center_y: float | None = None


class VideoEndedBody(BaseModel):
    reason: str = "Exact DOM video end"


class VoiceToggleBody(BaseModel):
    enabled: bool


class TtsBody(BaseModel):
    muted: bool


class PhoneActionBody(BaseModel):
    action: str
    target: str = ""
    message: str = ""


class PhoneConnectBody(BaseModel):
    address: str
    pairing_code: str = ""


class PhoneConfigBody(BaseModel):
    pin: str | None = None
    contacts: dict[str, str] | None = None
    wireless_address: str | None = None


class MemoryBody(BaseModel):
    content: str
    category: str = "fact"


class ReminderBody(BaseModel):
    text: str
    minutes: float | None = None


class RingLightBody(BaseModel):
    active: bool | None = None
    brightness: float | None = None
    tone: str | None = None


class BrainConfigBody(BaseModel):
    user_name: str | None = None
    assistant_name: str | None = None
    brain_mode: str | None = None
    ollama_model: str | None = None
    everyday_model: str | None = None
    heavy_model: str | None = None
    ollama_url: str | None = None
    wake_word_only: bool | None = None
    auto_listen_on_start: bool | None = None
    tts_voice: str | None = None
    tts_rate: int | None = None
    youtube_handle: str | None = None
    stt_model: str | None = None
    stt_language: str | None = None
    stt_sensitivity: str | None = None
    stt_device: str | None = None
    stt_barge_in: bool | None = None


class WindowTileBody(BaseModel):
    direction: str


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    shots = sorted(
        [f for f in os.listdir(SCREENSHOT_DIR) if f.lower().endswith(".png")],
        reverse=True,
    )[:8]
    return {
        "telemetry": automator.get_telemetry(),
        "scroller": scroller.state(),
        "phone": phone.status(detailed=True),
        "phone_config": phone.get_config(),
        "ring_light": ring_light.status(),
        "clap_status": clap.status,
        "brain": brain.offline_brain.status(),
        "personalization": dict(memory.personalization),
        "memories": memory.list_memories(limit=30),
        "reminders": reminders.list_reminders(),
        "voice_status": voice.status,
        "voice": voice.info(),
        "speaker": {
            "speaking": speaker.speaking,
            "muted": speaker.muted,
            "voice_name": speaker.voice_name,
            "rate": speaker.rate,
            "available_voices": speaker.available_voices,
        },
        "history": command_history,
        "screenshots": shots,
    }


@app.post("/api/welcome")
def post_welcome() -> dict[str, Any]:
    name = str(memory.personalization.get("user_name", "Sir")).strip()
    t = automator.get_telemetry()
    rems = reminders.list_reminders()
    bat_part = f" Battery is at {int(t['battery_percent'])} percent." if t.get("battery_percent") is not None else ""
    rem_part = f" You have {len(rems)} active reminder{'s' if len(rems) != 1 else ''}." if rems else ""
    who = "Welcome back, sir." if name.lower() in ("sir", "") else f"Welcome back, {name}."
    reply = f"{who} I've synced your tasks and system health.{bat_part}{rem_part}"
    speaker.speak(reply)
    manager.broadcast_threadsafe({"type": "subtitle", "text": "welcome back"})
    return {"ok": True, "reply": reply}


@app.post("/api/panic")
def post_panic() -> dict[str, Any]:
    msg = brain.panic_stop()
    voice.stop()
    manager.broadcast_threadsafe(
        {
            "type": "panic",
            "scroller": scroller.state(),
            "ring_light": ring_light.status(),
            "voice_status": voice.status,
            "clap_status": clap.status,
            "subtitle": "emergency stop executed",
        }
    )
    return {"ok": True, "reply": msg}


@app.post("/api/undo")
def post_undo() -> dict[str, Any]:
    msg = brain.undo_last()
    speaker.speak(msg)
    return {"ok": True, "reply": msg, "scroller": scroller.state(), "ring_light": ring_light.status()}


@app.get("/api/youtube/stats")
def get_youtube_stats(handle: str = "@jarvis_ai_spark") -> dict[str, Any]:
    return automator.fetch_youtube_stats(handle)


@app.post("/api/command")
def post_command(body: CommandBody) -> dict[str, Any]:
    result = brain.handle_command(body.text, source="hud")
    entry = record_and_broadcast_command("hud", body.text, result)
    return {"ok": True, "entry": entry, "scroller": scroller.state()}


@app.post("/api/scroller")
def update_scroller(body: ScrollerBody) -> dict[str, Any]:
    if body.active is True:
        st = scroller.start(mode=body.mode, interval_sec=body.interval_sec)
        speaker.speak("Universal scroller is now active. Enjoy watching!")
    elif body.active is False:
        st = scroller.stop()
        speaker.speak("Universal scroller deactivated.")
    else:
        st = scroller.configure(
            mode=body.mode,
            interval_sec=body.interval_sec,
            smooth_speed=body.smooth_speed,
            scroll_method=body.scroll_method,
        )
    return {"ok": True, "scroller": st}


@app.post("/api/scroller/next")
def scroller_next() -> dict[str, Any]:
    scroller.next_short()
    return {"ok": True, "scroller": scroller.state()}


@app.post("/api/scroller/prev")
def scroller_prev() -> dict[str, Any]:
    scroller.prev_short()
    return {"ok": True, "scroller": scroller.state()}


@app.post("/api/scroller/heartbeat")
def scroller_heartbeat(body: HeartbeatBody) -> dict[str, Any]:
    st = scroller.record_dom_heartbeat(
        body.current_time,
        body.duration,
        center_x=body.center_x,
        center_y=body.center_y,
    )
    return {"ok": True, "scroller": st}


@app.post("/api/scroller/video_ended")
def scroller_video_ended(body: VideoEndedBody) -> dict[str, Any]:
    scrolled, st = scroller.trigger_from_dom(body.reason)
    return {"ok": True, "scrolled": scrolled, "scroller": st}


@app.post("/api/voice")
def toggle_voice(body: VoiceToggleBody) -> dict[str, Any]:
    status = voice.start() if body.enabled else voice.stop()
    return {"ok": True, "status": status, "voice": voice.info()}


@app.get("/api/voice/info")
def get_voice_info() -> dict[str, Any]:
    return {"ok": True, "voice": voice.info()}


@app.post("/api/tts")
def toggle_tts(body: TtsBody) -> dict[str, Any]:
    speaker.muted = body.muted
    manager.broadcast_threadsafe({"type": "speaker", "speaking": speaker.speaking, "muted": speaker.muted})
    return {"ok": True, "muted": speaker.muted}


@app.post("/api/clap")
def toggle_clap(body: VoiceToggleBody) -> dict[str, Any]:
    status = clap.start() if body.enabled else clap.stop()
    memory.update_personalization({"clap_wake": bool(body.enabled)})
    return {"ok": True, "status": status}


@app.get("/api/ring_light")
def get_ring_light() -> dict[str, Any]:
    return {"ok": True, "ring_light": ring_light.status()}


@app.post("/api/ring_light")
def update_ring_light(body: RingLightBody) -> dict[str, Any]:
    if body.active is True:
        st = ring_light.turn_on(tone=body.tone, brightness=body.brightness)
    elif body.active is False:
        st = ring_light.turn_off()
    else:
        if body.brightness is not None:
            with ring_light._lock:
                ring_light.brightness = max(0.15, min(1.0, float(body.brightness)))
        st = ring_light.adjust(tone=body.tone)
    manager.broadcast_threadsafe({"type": "ring_light", "ring_light": st})
    return {"ok": True, "ring_light": st}


@app.get("/api/brain")
def get_brain_status() -> dict[str, Any]:
    return {
        "ok": True,
        "brain": brain.offline_brain.status(),
        "personalization": dict(memory.personalization),
        "available_voices": speaker.available_voices,
    }


@app.post("/api/brain/start_ollama")
def start_local_ollama() -> dict[str, Any]:
    ok, msg = brain.offline_brain.start_ollama_daemon()
    return {"ok": ok, "message": msg, "brain": brain.offline_brain.status()}


@app.post("/api/brain")
def update_brain_config(body: BrainConfigBody) -> dict[str, Any]:
    p = memory.update_personalization(
        {
            "user_name": body.user_name,
            "assistant_name": body.assistant_name,
            "brain_mode": body.brain_mode,
            "ollama_model": body.ollama_model,
            "everyday_model": body.everyday_model,
            "heavy_model": body.heavy_model,
            "ollama_url": body.ollama_url,
            "wake_word_only": body.wake_word_only,
            "auto_listen_on_start": body.auto_listen_on_start,
            "tts_voice": body.tts_voice,
            "tts_rate": body.tts_rate,
            "youtube_handle": body.youtube_handle,
            "stt_model": body.stt_model,
            "stt_language": body.stt_language,
            "stt_sensitivity": body.stt_sensitivity,
            "stt_device": body.stt_device,
            "stt_barge_in": body.stt_barge_in,
        }
    )
    if body.tts_voice is not None or body.tts_rate is not None:
        speaker.configure(voice_name=body.tts_voice, rate=body.tts_rate)
    _apply_voice_prefs(restart_if_needed=True)
    st = brain.offline_brain.status()
    return {
        "ok": True,
        "brain": st,
        "personalization": p,
        "available_voices": speaker.available_voices,
        "voice": voice.info(),
    }


@app.get("/api/memory")
def list_memories() -> dict[str, Any]:
    return {"ok": True, "memories": memory.list_memories(limit=50)}


@app.post("/api/memory")
def create_memory(body: MemoryBody) -> dict[str, Any]:
    item = memory.add_memory(body.content, category=body.category)
    return {"ok": True, "item": item, "memories": memory.list_memories(limit=50)}


@app.delete("/api/memory/{memory_id}")
def remove_memory(memory_id: int) -> dict[str, Any]:
    ok = memory.delete_memory(memory_id)
    return {"ok": ok, "memories": memory.list_memories(limit=50)}


@app.get("/api/reminders")
def get_reminders() -> dict[str, Any]:
    return {"ok": True, "reminders": reminders.list_reminders()}


@app.post("/api/reminders")
def create_reminder(body: ReminderBody) -> dict[str, Any]:
    import time

    if body.minutes is not None:
        due_ts = time.time() + max(5.0, float(body.minutes) * 60.0)
        item = reminders.add_reminder(body.text, due_ts)
    else:
        parsed = parse_reminder_phrase(body.text)
        if parsed:
            task, due_ts = parsed
            item = reminders.add_reminder(task, due_ts)
        else:
            item = reminders.add_reminder(body.text, time.time() + 300.0)
    return {"ok": True, "item": item, "reminders": reminders.list_reminders()}


@app.delete("/api/reminders/{reminder_id}")
def remove_reminder(reminder_id: int) -> dict[str, Any]:
    ok = reminders.delete_reminder(reminder_id)
    return {"ok": ok, "reminders": reminders.list_reminders()}


@app.post("/api/window")
def window_tile(body: WindowTileBody) -> dict[str, Any]:
    reply = automator.tile_window(body.direction)
    return {"ok": True, "reply": reply}


@app.post("/api/files/organize")
def organize_files_api(folder: str = "downloads") -> dict[str, Any]:
    reply = automator.organize_folder(folder)
    speaker.speak(reply)
    return {"ok": True, "reply": reply}


@app.get("/api/phone/status")
def get_phone_status() -> dict[str, Any]:
    return {"ok": True, "phone": phone.status(detailed=True), "config": phone.get_config()}


@app.get("/api/phone/apps")
def get_phone_apps() -> dict[str, Any]:
    return {"ok": True, "apps": phone.list_user_apps()}


@app.get("/api/phone/config")
def get_phone_config() -> dict[str, Any]:
    return {"ok": True, "config": phone.get_config()}


@app.post("/api/phone/config")
def update_phone_config(body: PhoneConfigBody) -> dict[str, Any]:
    cfg = phone.update_config(
        pin=body.pin,
        contacts=body.contacts,
        wireless_address=body.wireless_address,
    )
    return {"ok": True, "config": cfg}


@app.post("/api/phone/connect")
def connect_phone(body: PhoneConnectBody) -> dict[str, Any]:
    ok, msg = phone.connect_wireless(body.address, pairing_code=body.pairing_code or None)
    st = phone.status(detailed=True)
    manager.broadcast_threadsafe({"type": "phone", "phone": st})
    return {"ok": ok, "message": msg, "phone": st}


@app.post("/api/phone/action")
def run_phone_action(body: PhoneActionBody) -> dict[str, Any]:
    act = body.action.strip().lower()
    tgt = body.target.strip()
    msg_txt = body.message.strip()
    reply = ""
    action_tag = f"phone:{act}"
    if act == "unlock":
        reply = phone.unlock(tgt or None)
    elif act == "lock":
        reply = phone.lock()
    elif act == "open_app":
        reply = phone.open_app(tgt)
        action_tag = f"phone:open:{tgt}"
    elif act == "call":
        reply = phone.call_contact(tgt)
        action_tag = f"phone:call:{tgt}"
    elif act == "whatsapp":
        reply = phone.send_whatsapp(tgt, msg_txt or "Hi!")
        action_tag = f"phone:whatsapp:{tgt}"
    elif act == "sms":
        reply = phone.send_sms(tgt, msg_txt or "Hi!")
        action_tag = f"phone:sms:{tgt}"
    elif act == "screenshot":
        fname, reply = phone.take_screenshot()
        action_tag = f"screenshot:{fname}" if fname else "phone:screenshot_error"
    else:
        reply = phone.key_action(act)

    speaker.speak(reply)
    entry = record_and_broadcast_command(
        "hud",
        f"{act} {tgt}".strip(),
        {"intent": f"phone_{act}", "reply": reply, "action": action_tag},
    )
    st = phone.status(detailed=True)
    manager.broadcast_threadsafe({"type": "phone", "phone": st})
    return {"ok": True, "reply": reply, "entry": entry, "phone": st}


@app.get("/api/screenshots/{filename}")
def get_screenshot(filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    path = os.path.join(SCREENSHOT_DIR, safe_name)
    return FileResponse(path)


@app.get("/api/generated/{kind}/{filename}")
def get_generated_file(kind: str, filename: str) -> FileResponse:
    safe_kind = kind if kind in ("pdfs", "ppts", "images", "code", "models") else "images"
    safe_name = os.path.basename(filename)
    path = os.path.join(GENERATED_DIR, safe_kind, safe_name)
    media = "model/gltf-binary" if safe_kind == "models" and safe_name.lower().endswith(".glb") else None
    return FileResponse(path, media_type=media)


@app.get("/api/models")
def list_generated_models() -> dict[str, Any]:
    from . import model3d_generator

    os.makedirs(model3d_generator.MODEL_DIR, exist_ok=True)
    files = sorted(
        [f for f in os.listdir(model3d_generator.MODEL_DIR) if f.lower().endswith((".glb", ".gltf"))],
        key=lambda fn: os.path.getmtime(os.path.join(model3d_generator.MODEL_DIR, fn)),
        reverse=True,
    )
    return {
        "blender_installed": bool(model3d_generator.find_blender_bin()),
        "blender_path": model3d_generator.find_blender_bin(),
        "models_dir": model3d_generator.MODEL_DIR,
        "models": [{"name": f, "url": f"/api/generated/models/{f}"} for f in files[:24]],
    }


@app.post("/api/models/generate")
async def generate_custom_3d_model(body: dict[str, str]) -> dict[str, Any]:
    from . import model3d_generator

    prompt = str(body.get("prompt", "")).strip() or "Sci-Fi Cube"
    ollama_model, _ = brain.offline_brain.select_model_for_prompt(prompt, force_heavy=True)
    fname, fpath, display_title = await asyncio.to_thread(
        model3d_generator.generate_3d_model, prompt, ollama_model=ollama_model
    )
    return {
        "ok": True,
        "name": fname,
        "title": display_title,
        "url": f"/api/generated/models/{fname}",
        "size_kb": round(os.path.getsize(fpath) / 1024, 1),
    }


@app.post("/api/models/open_blender")
def open_model_in_blender(body: dict[str, str]) -> dict[str, Any]:
    from . import model3d_generator

    fname = os.path.basename(str(body.get("filename", "")).strip())
    if fname:
        fpath = os.path.join(model3d_generator.MODEL_DIR, fname)
    else:
        _, fpath, _ = model3d_generator.generate_3d_model("Iron Man Helmet")
    if not os.path.isfile(fpath):
        blender = model3d_generator.find_blender_bin()
        if blender:
            subprocess.Popen([blender])
            return {"ok": True, "message": "Launched Blender 3D."}
        return {"ok": False, "message": "Blender executable not found yet."}
    ok, msg = model3d_generator.open_in_blender(fpath)
    return {"ok": ok, "message": msg}


@app.post("/api/models/open_folder")
def open_models_folder() -> dict[str, Any]:
    from . import model3d_generator

    os.makedirs(model3d_generator.MODEL_DIR, exist_ok=True)
    try:
        os.startfile(model3d_generator.MODEL_DIR)
        return {"ok": True, "path": model3d_generator.MODEL_DIR}
    except Exception as exc:
        return {"ok": False, "message": str(exc)}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await manager.connect(ws)
    await ws.send_json({"type": "init", **get_state()})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
