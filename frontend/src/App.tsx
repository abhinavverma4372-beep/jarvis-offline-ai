import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Camera,
  Cpu,
  HardDrive,
  Home,
  LayoutDashboard,
  Lock,
  MessageSquare,
  Mic,
  MicOff,
  Phone,
  PhoneCall,
  PhoneOff,
  Play,
  Plus,
  RotateCcw,
  Send,
  Settings,
  Smartphone,
  Square,
  Trash2,
  Unlock,
  Volume2,
  VolumeX,
  Wifi,
  X,
  Zap,
} from "lucide-react";
import { BootSplash } from "./components/BootSplash";
import { GoldenCoreCanvas } from "./components/GoldenCoreCanvas";

type NavTab = "home" | "chat" | "dashboard";

interface Telemetry {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_percent: number;
  battery_percent: number | null;
  battery_plugged: boolean;
  active_window: string;
  timestamp: string;
}

interface ScrollerState {
  active: boolean;
  mode: "smart_shorts" | "shorts" | "smooth";
  scroll_method: "wheel" | "down_key";
  interval_sec: number;
  smooth_speed: number;
  countdown: number;
  scrolls_count: number;
  dom_synced?: boolean;
  dom_progress?: number | null;
  dom_duration?: number | null;
  detector_status: string;
  elapsed_sec: number;
  bar_progress: number | null;
  loop_similarity: number;
  has_diverged: boolean;
  last_trigger_reason: string;
}

interface PhoneState {
  adb_installed: boolean;
  connected: boolean;
  serial?: string;
  model: string | null;
  transport: string | null;
  battery_percent: number | null;
  screen_on: boolean | null;
  locked: boolean | null;
  last_action: string;
}

interface PhoneConfig {
  has_pin: boolean;
  pin_length: number;
  contacts: Record<string, string>;
  wireless_address: string;
}

interface CommandEntry {
  id: number;
  time: string;
  source: string;
  confidence: number;
  input: string;
  intent: string;
  reply: string;
  action: string;
}

const QUICK_COMMANDS = [
  "Unlock my phone",
  "Open JioHotstar in my phone",
  "Call my sister",
  "Open YouTube in my phone",
  "Open WhatsApp in my phone",
  "Activate auto scrolling",
  "Stop scrolling",
  "System status",
];

const QUICK_PHONE_APPS = [
  "JioHotstar",
  "YouTube",
  "WhatsApp",
  "Instagram",
  "Spotify",
  "Chrome",
  "Camera",
  "Settings",
];

export function App() {
  const [showSplash, setShowSplash] = useState(true);
  const [tab, setTab] = useState<NavTab>("home");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [connected, setConnected] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("off");
  const [speaker, setSpeaker] = useState({ speaking: false, muted: false });
  const [subtitle, setSubtitle] = useState("welcome back");
  const [lastReply, setLastReply] = useState("");

  const [telemetry, setTelemetry] = useState<Telemetry>({
    cpu_percent: 0,
    ram_percent: 0,
    ram_used_gb: 0,
    ram_total_gb: 0,
    disk_percent: 0,
    battery_percent: null,
    battery_plugged: true,
    active_window: "Offline HUD",
    timestamp: "--:--:--",
  });

  const [scroller, setScroller] = useState<ScrollerState>({
    active: false,
    mode: "smart_shorts",
    scroll_method: "wheel",
    interval_sec: 12,
    smooth_speed: 4,
    countdown: 12,
    scrolls_count: 0,
    detector_status: "calibrating",
    elapsed_sec: 0,
    bar_progress: null,
    loop_similarity: 0,
    has_diverged: false,
    last_trigger_reason: "",
  });

  const [phone, setPhone] = useState<PhoneState>({
    adb_installed: true,
    connected: false,
    model: null,
    transport: null,
    battery_percent: null,
    screen_on: null,
    locked: null,
    last_action: "",
  });

  const [phoneConfig, setPhoneConfig] = useState<PhoneConfig>({
    has_pin: false,
    pin_length: 0,
    contacts: { sister: "", brother: "", mom: "", dad: "" },
    wireless_address: "",
  });

  const [history, setHistory] = useState<CommandEntry[]>([]);
  const [screenshots, setScreenshots] = useState<string[]>([]);
  const [cmdText, setCmdText] = useState("");

  // Phone dashboard/settings local inputs
  const [phoneAppInput, setPhoneAppInput] = useState("");
  const [phoneCallInput, setPhoneCallInput] = useState("");
  const [wirelessAddr, setWirelessAddr] = useState("");
  const [pairingCode, setPairingCode] = useState("");
  const [wirelessMsg, setWirelessMsg] = useState("");
  const [pinInput, setPinInput] = useState("");
  const [contactRows, setContactRows] = useState<[string, string][]>([
    ["sister", ""],
    ["mom", ""],
    ["dad", ""],
  ]);
  const [newContactName, setNewContactName] = useState("");
  const [newContactNum, setNewContactNum] = useState("");
  const [configSavedMsg, setConfigSavedMsg] = useState("");

  useEffect(() => {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsUrl = `${proto}://${window.location.host}/ws`;
    let ws: WebSocket | null = null;
    let retryTimer: number | undefined;

    const connect = () => {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        retryTimer = window.setTimeout(connect, 2000);
      };
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "init") {
          setTelemetry(msg.telemetry);
          setScroller(msg.scroller);
          if (msg.phone) setPhone(msg.phone);
          if (msg.phone_config) {
            setPhoneConfig(msg.phone_config);
            setWirelessAddr(msg.phone_config.wireless_address || "");
            setContactRows(Object.entries(msg.phone_config.contacts || {}));
          }
          setVoiceStatus(msg.voice_status);
          setSpeaker(msg.speaker);
          setHistory(msg.history || []);
          setScreenshots(msg.screenshots || []);
        } else if (msg.type === "telemetry") {
          setTelemetry(msg.telemetry);
          setScroller(msg.scroller);
          if (msg.phone) setPhone(msg.phone);
          setVoiceStatus(msg.voice_status);
          setSpeaker(msg.speaker);
        } else if (msg.type === "scroller") {
          setScroller(msg.scroller);
        } else if (msg.type === "phone") {
          setPhone(msg.phone);
        } else if (msg.type === "voice_status") {
          setVoiceStatus(msg.status);
        } else if (msg.type === "speaker") {
          setSpeaker({ speaking: msg.speaking, muted: msg.muted });
        } else if (msg.type === "subtitle") {
          setSubtitle(msg.text);
        } else if (msg.type === "command_event") {
          setHistory((prev) => [msg.entry, ...prev].slice(0, 40));
          setScroller(msg.scroller);
          if (msg.phone) setPhone(msg.phone);
          setSubtitle(msg.entry.input);
          setLastReply(msg.entry.reply);
          if (msg.entry.action?.startsWith("screenshot:")) {
            const fname = msg.entry.action.split(":")[1];
            if (fname) setScreenshots((prev) => [fname, ...prev].slice(0, 8));
          }
        }
      };
    };
    connect();

    return () => {
      if (retryTimer) clearTimeout(retryTimer);
      ws?.close();
    };
  }, []);

  const handleSplashDone = useCallback(() => {
    setShowSplash(false);
    setSubtitle("welcome back");
    fetch("/api/welcome", { method: "POST" }).catch(() => {});
  }, []);

  async function sendCommand(text: string) {
    if (!text.trim()) return;
    setSubtitle(text.trim().toLowerCase());
    setCmdText("");
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text.trim() }),
    });
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    sendCommand(cmdText);
  }

  async function toggleMic() {
    const enable = voiceStatus !== "listening" && voiceStatus !== "starting";
    const r = await fetch("/api/voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: enable }),
    });
    const d = await r.json();
    setVoiceStatus(d.status);
  }

  async function toggleMute() {
    const r = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ muted: !speaker.muted }),
    });
    const d = await r.json();
    setSpeaker((s) => ({ ...s, muted: d.muted }));
  }

  async function updateScroller(patch: Partial<ScrollerState>) {
    const r = await fetch("/api/scroller", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await r.json();
    setScroller(d.scroller);
  }

  async function runPhoneAction(action: string, target = "") {
    const r = await fetch("/api/phone/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, target }),
    });
    const d = await r.json();
    if (d.phone) setPhone(d.phone);
    if (d.reply) setLastReply(d.reply);
  }

  async function connectWirelessAdb(e: FormEvent) {
    e.preventDefault();
    setWirelessMsg("Connecting...");
    const r = await fetch("/api/phone/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ address: wirelessAddr, pairing_code: pairingCode }),
    });
    const d = await r.json();
    setWirelessMsg(d.message || "");
    if (d.phone) setPhone(d.phone);
    if (d.ok && pairingCode) setPairingCode("");
  }

  async function savePhoneConfig(clearPin = false) {
    const map: Record<string, string> = {};
    for (const [k, v] of contactRows) {
      if (k.trim()) map[k.trim().toLowerCase()] = v.trim();
    }
    const payload: Record<string, unknown> = {
      contacts: map,
      wireless_address: wirelessAddr.trim(),
    };
    if (clearPin) payload.pin = "";
    else if (pinInput.trim()) payload.pin = pinInput.trim();

    const r = await fetch("/api/phone/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    setPhoneConfig(d.config);
    setPinInput("");
    setConfigSavedMsg("Saved phone PIN & contacts locally.");
    window.setTimeout(() => setConfigSavedMsg(""), 2500);
  }

  function addContactRow() {
    if (!newContactName.trim()) return;
    setContactRows((prev) => [...prev, [newContactName.trim().toLowerCase(), newContactNum.trim()]]);
    setNewContactName("");
    setNewContactNum("");
  }

  return (
    <>
      {showSplash && <BootSplash onComplete={handleSplashDone} />}

      <GoldenCoreCanvas
        speaking={speaker.speaking}
        listening={voiceStatus === "listening"}
        active={scroller.active || phone.connected}
        dimmed={tab !== "home"}
      />

      <div className="app-shell">
        {/* Top Bar matching the video: Settings left | Home/Chat/Dashboard center | Voice right */}
        <header className="top-bar">
          <div className="top-left">
            <button
              type="button"
              className="icon-btn"
              title="J.A.R.V.I.S. Settings"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings size={16} />
            </button>

            <span className={`status-badge ${phone.connected ? "ok" : "warn"}`}>
              <span className={`dot ${phone.connected ? "green" : "gold"}`} />
              {phone.connected
                ? `${phone.model || "Android"} (${phone.transport?.toUpperCase() || "ADB"})`
                : "Phone: Waiting ADB"}
            </span>
          </div>

          <nav className="nav-tabs" aria-label="Primary Views">
            <button
              type="button"
              className={`nav-tab ${tab === "home" ? "active" : ""}`}
              onClick={() => setTab("home")}
            >
              <Home size={14} color="#ffb703" /> Home
            </button>
            <button
              type="button"
              className={`nav-tab ${tab === "chat" ? "active" : ""}`}
              onClick={() => setTab("chat")}
            >
              <MessageSquare size={14} color="#ffb703" /> Chat
            </button>
            <button
              type="button"
              className={`nav-tab ${tab === "dashboard" ? "active" : ""}`}
              onClick={() => setTab("dashboard")}
            >
              <LayoutDashboard size={14} color="#ffb703" /> Dashboard
            </button>
          </nav>

          <div className="top-right">
            <button
              type="button"
              className={`pill-btn ${voiceStatus === "listening" ? "listening" : ""}`}
              onClick={toggleMic}
            >
              {voiceStatus === "listening" ? <Mic size={14} /> : <MicOff size={14} />}
              {voiceStatus === "listening"
                ? "Listening"
                : voiceStatus === "no_mic"
                ? "No Mic"
                : "Voice Mic"}
            </button>
            <button
              type="button"
              className={`pill-btn ${!speaker.muted ? "active" : ""}`}
              onClick={toggleMute}
            >
              {speaker.muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
              {speaker.muted ? "Muted" : "Voice On"}
            </button>
          </div>
        </header>

        {/* ==================== HOME VIEW (3D GOLDEN PARTICLE SPHERE) ==================== */}
        {tab === "home" && (
          <main className="home-stage">
            <div className="home-bottom-dock">
              {subtitle && <div className="subtitle-caption">{subtitle}</div>}
              {lastReply && <div className="reply-caption">{lastReply}</div>}

              <form className="home-cmd-form" onSubmit={handleSubmit}>
                <input
                  className="home-cmd-input"
                  value={cmdText}
                  onChange={(e) => setCmdText(e.target.value)}
                  placeholder='Speak or type: "Unlock my phone", "Open JioHotstar in my phone", "Call my sister", "Activate auto scrolling"...'
                />
                <button type="submit" className="btn-gold">
                  <Send size={13} /> Run
                </button>
              </form>

              <div className="quick-pills-row">
                <button type="button" className="btn-dark" onClick={() => sendCommand("Unlock my phone")}>
                  <Unlock size={13} color="#ffb703" /> Unlock Phone
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Open JioHotstar in my phone")}>
                  <Smartphone size={13} color="#ffb703" /> Open JioHotstar
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Call my sister")}>
                  <PhoneCall size={13} color="#ffb703" /> Call Sister
                </button>
                <button
                  type="button"
                  className={`btn-dark ${scroller.active ? "active" : ""}`}
                  onClick={() => updateScroller({ active: !scroller.active, mode: "smart_shorts" })}
                >
                  <Zap size={13} color="#ffb703" /> {scroller.active ? "Stop Auto-Scroll" : "Auto-Scroll Shorts"}
                </button>
              </div>
            </div>
          </main>
        )}

        {/* ==================== CHAT VIEW ==================== */}
        {tab === "chat" && (
          <main className="chat-stage">
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <MessageSquare size={15} color="#ffb703" /> J.A.R.V.I.S. Voice &amp; Command Stream
                </span>
                <span className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                  {connected ? "CORE LINKED" : "RECONNECTING..."} · {telemetry.timestamp}
                </span>
              </div>

              <form className="row-gap" onSubmit={handleSubmit} style={{ marginBottom: 12 }}>
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={cmdText}
                  onChange={(e) => setCmdText(e.target.value)}
                  placeholder='Command phone or PC (e.g. "Unlock my phone", "Open JioHotstar in my phone", "Call my sister")...'
                />
                <button type="submit" className="btn-gold">
                  <Send size={13} /> Execute
                </button>
              </form>

              <div className="row-gap">
                {QUICK_COMMANDS.map((q) => (
                  <button key={q} type="button" className="btn-dark" onClick={() => sendCommand(q)}>
                    <Zap size={12} color="#ffb703" /> {q}
                  </button>
                ))}
              </div>
            </section>

            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">Conversation Log</span>
                <span className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                  {history.length} events
                </span>
              </div>

              <div className="chat-feed">
                {history.length === 0 ? (
                  <div style={{ color: "#94a3b8", fontSize: 13 }}>
                    Say <b>"Unlock my phone"</b>, <b>"Open JioHotstar in my phone"</b>, <b>"Call my sister"</b>, or{" "}
                    <b>"Activate auto scrolling"</b>.
                  </div>
                ) : (
                  history.map((item) => (
                    <div key={item.id} className="chat-item">
                      <div className="chat-meta">
                        <span className="mono">
                          {item.time} · {item.source.toUpperCase()}
                        </span>
                        <span className="tag mono">{item.action}</span>
                      </div>
                      <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 4 }}>"{item.input}"</div>
                      <div style={{ fontSize: 13, color: "#fcd34d" }}>{item.reply}</div>
                    </div>
                  ))
                )}
              </div>
            </section>
          </main>
        )}

        {/* ==================== DASHBOARD VIEW ==================== */}
        {tab === "dashboard" && (
          <main className="dashboard-stage">
            {/* 1. Android Phone Control Deck */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Smartphone size={16} color="#ffb703" /> Android Phone Control (ADB)
                </span>
                <span className={`tag mono`}>
                  {phone.connected ? "ONLINE" : phone.adb_installed ? "WAITING" : "NO ADB"}
                </span>
              </div>

              <div className="grid-2" style={{ marginBottom: 12 }}>
                <div className="metric-box">
                  <div className="metric-label">Device</div>
                  <div className="metric-val" style={{ fontSize: 14 }}>
                    {phone.model || "Not Connected"}
                  </div>
                  <div className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                    {phone.connected ? `${phone.transport?.toUpperCase()} · ${phone.serial}` : "Connect USB or Wireless ADB"}
                  </div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">Phone State</div>
                  <div className="metric-val" style={{ fontSize: 14 }}>
                    {phone.connected
                      ? `${phone.battery_percent ?? "--"}% · ${phone.locked ? "Locked" : "Unlocked"}`
                      : "--"}
                  </div>
                  <div className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                    {phone.last_action || "Idle"}
                  </div>
                </div>
              </div>

              <div className="row-gap" style={{ marginBottom: 12 }}>
                <button type="button" className="btn-gold" onClick={() => runPhoneAction("unlock")}>
                  <Unlock size={13} /> Unlock Phone
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("lock")}>
                  <Lock size={13} /> Lock
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("home")}>
                  <Home size={13} /> Home
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("back")}>
                  <ArrowLeft size={13} /> Back
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("swipe_next")}>
                  <ArrowDown size={13} /> Swipe Next
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("volume_up")}>
                  Vol +
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("volume_down")}>
                  Vol -
                </button>
                <button type="button" className="btn-dark danger" onClick={() => runPhoneAction("end_call")}>
                  <PhoneOff size={13} /> End Call
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("screenshot")}>
                  <Camera size={13} /> Phone Shot
                </button>
              </div>

              {/* App Launcher */}
              <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>Launch Any App on Phone:</div>
              <div className="row-gap" style={{ marginBottom: 8 }}>
                {QUICK_PHONE_APPS.map((app) => (
                  <button
                    key={app}
                    type="button"
                    className="btn-dark"
                    onClick={() => runPhoneAction("open_app", app)}
                  >
                    {app}
                  </button>
                ))}
              </div>
              <form
                className="row-gap"
                style={{ marginBottom: 12 }}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (phoneAppInput.trim()) {
                    runPhoneAction("open_app", phoneAppInput.trim());
                    setPhoneAppInput("");
                  }
                }}
              >
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={phoneAppInput}
                  onChange={(e) => setPhoneAppInput(e.target.value)}
                  placeholder="Custom app name (e.g. JioHotstar, Netflix, Telegram)..."
                />
                <button type="submit" className="btn-dark">
                  Open App
                </button>
              </form>

              {/* Contact Dialer */}
              <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>Voice/Quick Call on Phone:</div>
              <div className="row-gap" style={{ marginBottom: 8 }}>
                {Object.keys(phoneConfig.contacts).map((rel) => (
                  <button
                    key={rel}
                    type="button"
                    className="btn-dark"
                    onClick={() => runPhoneAction("call", rel)}
                  >
                    <Phone size={12} color="#ffb703" /> Call {rel.charAt(0).toUpperCase() + rel.slice(1)}
                  </button>
                ))}
              </div>
              <form
                className="row-gap"
                style={{ marginBottom: 12 }}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (phoneCallInput.trim()) {
                    runPhoneAction("call", phoneCallInput.trim());
                    setPhoneCallInput("");
                  }
                }}
              >
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={phoneCallInput}
                  onChange={(e) => setPhoneCallInput(e.target.value)}
                  placeholder="Contact name or phone number..."
                />
                <button type="submit" className="btn-dark">
                  <PhoneCall size={13} /> Call
                </button>
              </form>

              {/* Wireless ADB Connect */}
              <form onSubmit={connectWirelessAdb} className="row-gap">
                <Wifi size={14} color="#ffb703" />
                <input
                  className="hud-input"
                  style={{ flex: 1, minWidth: 140 }}
                  value={wirelessAddr}
                  onChange={(e) => setWirelessAddr(e.target.value)}
                  placeholder="Wi-Fi ADB IP:Port (e.g. 192.168.1.50:5555)"
                />
                <input
                  className="hud-input"
                  style={{ width: 110 }}
                  value={pairingCode}
                  onChange={(e) => setPairingCode(e.target.value)}
                  placeholder="Pair code"
                />
                <button type="submit" className="btn-dark">
                  Connect
                </button>
              </form>
              {wirelessMsg && (
                <div className="mono" style={{ fontSize: 11, color: "#fcd34d", marginTop: 6 }}>
                  {wirelessMsg}
                </div>
              )}
            </section>

            {/* 2. Universal Auto-Scroller */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Zap size={16} color="#ffb703" /> Universal Auto-Scroller
                </span>
                <span className="tag mono">{scroller.active ? "ACTIVE" : "STANDBY"}</span>
              </div>

              <div className="row-gap" style={{ marginBottom: 12 }}>
                <button
                  type="button"
                  className={scroller.active ? "btn-dark danger" : "btn-gold"}
                  onClick={() => updateScroller({ active: !scroller.active })}
                >
                  {scroller.active ? <Square size={12} /> : <Play size={12} />}
                  {scroller.active ? "Stop Auto-Scroll" : "Start Auto-Scroll"}
                </button>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => fetch("/api/scroller/prev", { method: "POST" })}
                >
                  <ArrowUp size={13} /> Prev
                </button>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => fetch("/api/scroller/next", { method: "POST" })}
                >
                  <ArrowDown size={13} /> Next
                </button>
              </div>

              <div className="row-gap" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className={`btn-dark ${scroller.mode === "smart_shorts" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "smart_shorts" })}
                >
                  Exact End-of-Short
                </button>
                <button
                  type="button"
                  className={`btn-dark ${scroller.mode === "shorts" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "shorts" })}
                >
                  Fixed Timer
                </button>
                <button
                  type="button"
                  className={`btn-dark ${scroller.mode === "smooth" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "smooth" })}
                >
                  Smooth Scroll
                </button>
              </div>

              <div className="row-gap" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className={`btn-dark ${scroller.scroll_method === "wheel" ? "active" : ""}`}
                  onClick={() => updateScroller({ scroll_method: "wheel" })}
                >
                  Mouse Wheel
                </button>
                <button
                  type="button"
                  className={`btn-dark ${scroller.scroll_method === "down_key" ? "active" : ""}`}
                  onClick={() => updateScroller({ scroll_method: "down_key" })}
                >
                  Down Arrow Key
                </button>
              </div>

              <div className="metric-box">
                <div className="row-gap" style={{ justifyContent: "space-between", fontSize: 12 }}>
                  <span>{scroller.dom_synced ? "Chrome 50ms Exact DOM Sync" : "12.5Hz Screen Vision"}</span>
                  <span className="mono" style={{ color: "#ffd166" }}>
                    {scroller.bar_progress !== null ? `${scroller.bar_progress}%` : `${scroller.loop_similarity}% loop`} ·{" "}
                    {scroller.scrolls_count} scrolled
                  </span>
                </div>
                <div className="progress-track">
                  <div
                    className="progress-fill"
                    style={{
                      width: `${
                        scroller.mode === "shorts"
                          ? Math.min(100, ((scroller.interval_sec - scroller.countdown) / Math.max(1, scroller.interval_sec)) * 100)
                          : scroller.bar_progress ?? scroller.loop_similarity
                      }%`,
                    }}
                  />
                </div>
                {scroller.last_trigger_reason && (
                  <div className="mono" style={{ fontSize: 11, color: "#6ee7b7" }}>
                    Last trigger: {scroller.last_trigger_reason}
                  </div>
                )}
              </div>
            </section>

            {/* 3. PC Telemetry & Screenshots */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Activity size={16} color="#ffb703" /> Host Diagnostics &amp; Captures
                </span>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Take screenshot")}>
                  <Camera size={12} /> PC Shot
                </button>
              </div>

              <div className="grid-2" style={{ marginBottom: 12 }}>
                <div className="metric-box">
                  <div className="metric-label">
                    <Cpu size={12} /> CPU Load
                  </div>
                  <div className="metric-val">{telemetry.cpu_percent}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">
                    <Activity size={12} /> Memory
                  </div>
                  <div className="metric-val">{telemetry.ram_percent}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">
                    <HardDrive size={12} /> Disk
                  </div>
                  <div className="metric-val">{telemetry.disk_percent}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">Active Window</div>
                  <div className="mono" style={{ fontSize: 12, marginTop: 4, color: "#ffd166" }}>
                    {telemetry.active_window.slice(0, 24)}
                  </div>
                </div>
              </div>

              <div style={{ fontSize: 12, color: "#94a3b8" }}>PC &amp; Phone Screenshots:</div>
              {screenshots.length === 0 ? (
                <div style={{ fontSize: 12, color: "#64748b", marginTop: 6 }}>No captures yet.</div>
              ) : (
                <div className="shot-grid">
                  {screenshots.map((file) => (
                    <a key={file} href={`/api/screenshots/${file}`} target="_blank" rel="noreferrer">
                      <img src={`/api/screenshots/${file}`} alt={file} className="shot-thumb" />
                    </a>
                  ))}
                </div>
              )}
            </section>
          </main>
        )}
      </div>

      {/* ==================== SETTINGS MODAL ==================== */}
      {settingsOpen && (
        <div className="modal-backdrop" onClick={() => setSettingsOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head">
              <span className="panel-title">
                <Settings size={16} color="#ffb703" /> J.A.R.V.I.S. V6.5 Settings
              </span>
              <button type="button" className="icon-btn" onClick={() => setSettingsOpen(false)}>
                <X size={15} />
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              {/* Phone Unlock PIN */}
              <div className="metric-box">
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                  Android Phone Unlock PIN {phoneConfig.has_pin ? `(${phoneConfig.pin_length} digits saved)` : "(Not set)"}
                </div>
                <div className="row-gap">
                  <input
                    type="password"
                    className="hud-input"
                    style={{ flex: 1 }}
                    value={pinInput}
                    onChange={(e) => setPinInput(e.target.value)}
                    placeholder="Enter new PIN/Password for 'Unlock my phone'"
                  />
                  <button type="button" className="btn-gold" onClick={() => savePhoneConfig(false)}>
                    Save PIN
                  </button>
                  {phoneConfig.has_pin && (
                    <button type="button" className="btn-dark danger" onClick={() => savePhoneConfig(true)}>
                      Clear
                    </button>
                  )}
                </div>
              </div>

              {/* Phone Contact Aliases */}
              <div className="metric-box">
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>
                  Voice Call Aliases (e.g. "Call my sister")
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {contactRows.map(([name, num], idx) => (
                    <div key={`${name}-${idx}`} className="row-gap">
                      <input
                        className="hud-input"
                        style={{ width: 140 }}
                        value={name}
                        onChange={(e) => {
                          const next = [...contactRows];
                          next[idx] = [e.target.value, num];
                          setContactRows(next);
                        }}
                        placeholder="Relation/Name"
                      />
                      <input
                        className="hud-input"
                        style={{ flex: 1 }}
                        value={num}
                        onChange={(e) => {
                          const next = [...contactRows];
                          next[idx] = [name, e.target.value];
                          setContactRows(next);
                        }}
                        placeholder="Phone number (e.g. +919876543210)"
                      />
                      <button
                        type="button"
                        className="icon-btn"
                        onClick={() => setContactRows((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  ))}
                  <div className="row-gap" style={{ marginTop: 4 }}>
                    <input
                      className="hud-input"
                      style={{ width: 140 }}
                      value={newContactName}
                      onChange={(e) => setNewContactName(e.target.value)}
                      placeholder="New alias"
                    />
                    <input
                      className="hud-input"
                      style={{ flex: 1 }}
                      value={newContactNum}
                      onChange={(e) => setNewContactNum(e.target.value)}
                      placeholder="Phone number"
                    />
                    <button type="button" className="btn-dark" onClick={addContactRow}>
                      <Plus size={13} /> Add
                    </button>
                    <button type="button" className="btn-gold" onClick={() => savePhoneConfig(false)}>
                      Save Contacts
                    </button>
                  </div>
                </div>
                {configSavedMsg && (
                  <div className="mono" style={{ fontSize: 11, color: "#6ee7b7", marginTop: 8 }}>
                    {configSavedMsg}
                  </div>
                )}
              </div>

              {/* Chrome Extension & Boot Splash */}
              <div className="metric-box">
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                  System &amp; Exact Auto-Scroll Extension
                </div>
                <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 10 }}>
                  Load <code className="mono" style={{ color: "#ffd166" }}>jarvis-offline-ai\extension</code> in{" "}
                  <code className="mono" style={{ color: "#ffd166" }}>chrome://extensions</code> for 50ms frame-exact Shorts/Reels sync.
                  Enable <b>USB Debugging</b> or <b>Wireless Debugging</b> on Android to control your phone hands-free.
                </div>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => {
                    setSettingsOpen(false);
                    setShowSplash(true);
                  }}
                >
                  <RotateCcw size={13} /> Replay J.A.R.V.I.S. V6.5 Boot Splash
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default App;
