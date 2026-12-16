"""FastAPI + WebSocket server powering the offline J.A.R.V.I.S. HUD."""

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
from .phone_controller import PhoneController
from .scroller import UniversalScroller
from .tts import OfflineSpeaker
from .voice_listener import OfflineVoiceListener

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIST = os.path.join(BASE_DIR, "frontend", "dist")
SCREENSHOT_DIR = os.path.join(BASE_DIR, "screenshots")

app = FastAPI(title="J.A.R.V.I.S. Offline AI Server")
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


speaker = OfflineSpeaker(on_state=on_speaker_state)
scroller = UniversalScroller(on_tick=on_scroller_tick)
phone = PhoneController()
brain = JarvisBrain(scroller=scroller, speaker=speaker, phone=phone)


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
    }
    command_history.insert(0, entry)
    del command_history[40:]
    manager.broadcast_threadsafe(
        {"type": "command_event", "entry": entry, "scroller": scroller.state(), "phone": phone.status(detailed=False)}
    )
    return entry


def on_voice_transcript(text: str, confidence: float) -> None:
    result = brain.handle_command(text)
    record_and_broadcast_command("voice", text, result, confidence=confidence)


def on_voice_status(status: str) -> None:
    manager.broadcast_threadsafe({"type": "voice_status", "status": status})


voice = OfflineVoiceListener(on_transcript=on_voice_transcript, on_status=on_voice_status)


@app.on_event("startup")
async def on_startup() -> None:
    manager.set_loop(asyncio.get_running_loop())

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
                        "voice_status": voice.status,
                        "speaker": {"speaking": speaker.speaking, "muted": speaker.muted},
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


class PhoneConnectBody(BaseModel):
    address: str
    pairing_code: str = ""


class PhoneConfigBody(BaseModel):
    pin: str | None = None
    contacts: dict[str, str] | None = None
    wireless_address: str | None = None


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
        "voice_status": voice.status,
        "speaker": {"speaking": speaker.speaking, "muted": speaker.muted},
        "history": command_history,
        "screenshots": shots,
    }


@app.post("/api/welcome")
def post_welcome() -> dict[str, Any]:
    reply = "Welcome back."
    speaker.speak(reply)
    manager.broadcast_threadsafe({"type": "subtitle", "text": "welcome back"})
    return {"ok": True, "reply": reply}


@app.post("/api/command")
def post_command(body: CommandBody) -> dict[str, Any]:
    result = brain.handle_command(body.text)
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
    return {"ok": True, "status": status}


@app.post("/api/tts")
def toggle_tts(body: TtsBody) -> dict[str, Any]:
    speaker.muted = body.muted
    manager.broadcast_threadsafe({"type": "speaker", "speaking": speaker.speaking, "muted": speaker.muted})
    return {"ok": True, "muted": speaker.muted}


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
