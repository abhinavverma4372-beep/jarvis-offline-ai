import { FormEvent, useEffect, useState } from "react";
import {
  Activity,
  ArrowDown,
  ArrowUp,
  Camera,
  Cpu,
  HardDrive,
  Mic,
  MicOff,
  Play,
  Send,
  Shield,
  Square,
  Terminal,
  Volume2,
  VolumeX,
  Youtube,
  Zap,
} from "lucide-react";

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

const QUICK_VOICE_PHRASES = [
  "Activate auto scrolling",
  "Stop scrolling",
  "Next short",
  "Open YouTube Shorts",
  "System status",
  "Take screenshot",
  "Volume up",
  "Read clipboard",
];

export function App() {
  const [connected, setConnected] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("off");
  const [speaker, setSpeaker] = useState({ speaking: false, muted: false });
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
  const [history, setHistory] = useState<CommandEntry[]>([]);
  const [screenshots, setScreenshots] = useState<string[]>([]);
  const [cmdText, setCmdText] = useState("");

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
          setVoiceStatus(msg.voice_status);
          setSpeaker(msg.speaker);
          setHistory(msg.history || []);
          setScreenshots(msg.screenshots || []);
        } else if (msg.type === "telemetry") {
          setTelemetry(msg.telemetry);
          setScroller(msg.scroller);
          setVoiceStatus(msg.voice_status);
          setSpeaker(msg.speaker);
        } else if (msg.type === "scroller") {
          setScroller(msg.scroller);
        } else if (msg.type === "voice_status") {
          setVoiceStatus(msg.status);
        } else if (msg.type === "speaker") {
          setSpeaker({ speaking: msg.speaking, muted: msg.muted });
        } else if (msg.type === "command_event") {
          setHistory((prev) => [msg.entry, ...prev].slice(0, 40));
          setScroller(msg.scroller);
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

  async function sendCommand(text: string) {
    if (!text.trim()) return;
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text.trim() }),
    });
    setCmdText("");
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

  const reactorState = scroller.active || speaker.speaking ? "active" : voiceStatus === "listening" ? "listening" : "";
  const coreLabel = scroller.active
    ? "AUTO-SCROLL"
    : speaker.speaking
    ? "SPEAKING"
    : voiceStatus === "listening"
    ? "LISTENING"
    : "ONLINE";

  const countdownPct =
    scroller.mode === "shorts"
      ? Math.max(0, Math.min(100, ((scroller.interval_sec - scroller.countdown) / Math.max(1, scroller.interval_sec)) * 100))
      : 100;

  return (
    <>
      <div className="hud-bg" />
      <div className="jarvis-shell">
        <header className="hud-header">
          <div>
            <div className="brand-title">J.A.R.V.I.S.</div>
            <div className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
              100% OFFLINE NEURAL ASSISTANT // {connected ? "CORE LINKED" : "CONNECTING..."} // {telemetry.timestamp}
            </div>
          </div>

          <div className="hud-controls">
            <button
              className={`pill-btn ${voiceStatus === "listening" ? "listening" : ""}`}
              onClick={toggleMic}
            >
              {voiceStatus === "listening" ? <Mic size={15} /> : <MicOff size={15} />}
              {voiceStatus === "listening"
                ? "Offline Mic: Listening"
                : voiceStatus === "no_mic"
                ? "No Mic Detected"
                : "Enable Offline Voice"}
            </button>

            <button className={`pill-btn ${!speaker.muted ? "active" : ""}`} onClick={toggleMute}>
              {speaker.muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
              {speaker.muted ? "Voice Muted" : "Voice Output On"}
            </button>
          </div>
        </header>

        <div className="main-grid">
          <div>
            {/* Arc Reactor + Voice Command Bar */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Shield size={16} color="#00f0ff" /> Neural Voice &amp; Command Core
                </span>
                <span className="mono" style={{ fontSize: 11.5, color: "#67e8f9" }}>
                  WINDOWS SAPI5 + SYSTEM.SPEECH
                </span>
              </div>

              <div className="reactor-stage">
                <div className={`reactor-wrap ${reactorState}`}>
                  <div className="reactor-ring" />
                  <div className="reactor-ring-inner" />
                  <div className="reactor-core mono">{coreLabel}</div>
                </div>

                <div className={`wave-bars ${voiceStatus === "listening" || speaker.speaking || scroller.active ? "animate" : ""}`}>
                  {[0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
                    <span
                      key={i}
                      className="wave-bar"
                      style={{ animationDelay: `${i * 0.08}s` }}
                    />
                  ))}
                </div>
              </div>

              <form className="cmd-row" onSubmit={handleSubmit}>
                <input
                  className="hud-input"
                  value={cmdText}
                  onChange={(e) => setCmdText(e.target.value)}
                  placeholder='Say or type a command (e.g. "Activate auto scrolling", "Open YouTube Shorts")...'
                />
                <button type="submit" className="btn-cyber">
                  <Send size={14} /> Execute
                </button>
              </form>

              <div className="chip-grid">
                {QUICK_VOICE_PHRASES.map((phrase) => (
                  <button key={phrase} className="btn-ghost" onClick={() => sendCommand(phrase)}>
                    <Zap size={12} color="#00f0ff" /> {phrase}
                  </button>
                ))}
              </div>
            </section>

            {/* Universal Auto-Scroller Module */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Youtube size={17} color="#10b981" /> Universal Auto-Scroller (Shorts / Reels / Reading)
                </span>
                <span className="mono" style={{ fontSize: 12, color: scroller.active ? "#6ee7b7" : "#94a3b8" }}>
                  {scroller.active ? `ACTIVE · ${scroller.scrolls_count} SCROLLS` : "STANDBY"}
                </span>
              </div>

              <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 14 }}>
                <button
                  className={`btn-cyber ${scroller.active ? "stop" : ""}`}
                  onClick={() => updateScroller({ active: !scroller.active })}
                >
                  {scroller.active ? <Square size={14} /> : <Play size={14} />}
                  {scroller.active ? "Stop Auto-Scrolling" : "Activate Auto-Scrolling"}
                </button>

                <button
                  className={`pill-btn ${scroller.mode === "smart_shorts" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "smart_shorts" })}
                >
                  Auto-End Vision (Smart)
                </button>
                <button
                  className={`pill-btn ${scroller.mode === "shorts" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "shorts" })}
                >
                  Fixed Timer
                </button>
                <button
                  className={`pill-btn ${scroller.mode === "smooth" ? "active" : ""}`}
                  onClick={() => updateScroller({ mode: "smooth" })}
                >
                  Smooth Reading
                </button>

                <button className="btn-ghost" onClick={() => fetch("/api/scroller/prev", { method: "POST" })}>
                  <ArrowUp size={14} /> Prev
                </button>
                <button className="btn-ghost" onClick={() => fetch("/api/scroller/next", { method: "POST" })}>
                  <ArrowDown size={14} /> Next
                </button>
              </div>

              {scroller.mode === "smart_shorts" ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, flexWrap: "wrap", gap: 8 }}>
                    <span>
                      {scroller.active && scroller.detector_status === "waiting_for_video_tab" ? (
                        <b style={{ color: "#fcd34d" }}>Switch to YouTube Shorts / Instagram Reels tab — scanning starts automatically!</b>
                      ) : (
                        <>Vision Trigger: <b>Scans your screen &amp; scrolls as soon as the video ends</b></>
                      )}
                    </span>
                    <span className="mono" style={{ color: "#67e8f9" }}>
                      {scroller.active ? scroller.detector_status.toUpperCase() : "IDLE"} · {scroller.elapsed_sec}s
                    </span>
                  </div>
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <span style={{ fontSize: 12, color: "#94a3b8" }}>Scroll Method:</span>
                    <button
                      className={`btn-ghost ${scroller.scroll_method === "wheel" ? "active" : ""}`}
                      style={{ borderColor: scroller.scroll_method === "wheel" ? "#10b981" : undefined }}
                      onClick={() => updateScroller({ scroll_method: "wheel" })}
                    >
                      Mouse Wheel (Universal)
                    </button>
                    <button
                      className={`btn-ghost ${scroller.scroll_method === "down_key" ? "active" : ""}`}
                      style={{ borderColor: scroller.scroll_method === "down_key" ? "#10b981" : undefined }}
                      onClick={() => updateScroller({ scroll_method: "down_key" })}
                    >
                      Down Arrow Key
                    </button>
                  </div>
                  <div className="metric-grid">
                    <div className="metric-box">
                      <div className="metric-label">Red Seek Bar</div>
                      <div className="metric-val" style={{ fontSize: 18 }}>
                        {scroller.bar_progress !== null ? `${scroller.bar_progress}%` : "Auto-Loop"}
                      </div>
                    </div>
                    <div className="metric-box">
                      <div className="metric-label">Opening Frame Match</div>
                      <div className="metric-val" style={{ fontSize: 18 }}>
                        {scroller.loop_similarity}%
                      </div>
                    </div>
                  </div>
                  {scroller.last_trigger_reason && (
                    <div className="mono" style={{ fontSize: 11.5, color: "#6ee7b7" }}>
                      Last trigger: {scroller.last_trigger_reason}
                    </div>
                  )}
                  <div
                    style={{
                      padding: "9px 12px",
                      borderRadius: 10,
                      background: "rgba(4, 9, 22, 0.85)",
                      border: `1px solid ${scroller.dom_synced ? "rgba(16,185,129,0.5)" : "rgba(0,240,255,0.2)"}`,
                      fontSize: 12,
                      color: "#cbd5e1",
                    }}
                  >
                    {scroller.dom_synced ? (
                      <span style={{ color: "#6ee7b7" }}>
                        <b>● Chrome Exact DOM Sync Connected</b> — reading live video timestamp (50ms precision
                        {scroller.dom_duration ? ` · ${scroller.dom_duration}s clip` : ""}).
                      </span>
                    ) : (
                      <span>
                        <b>Screen Vision Active (12.5Hz)</b> — For <b>0.05s frame-exact precision</b> on YouTube Shorts &amp; Reels, load{" "}
                        <code className="mono" style={{ color: "#67e8f9" }}>jarvis-offline-ai\extension</code> in{" "}
                        <code className="mono" style={{ color: "#67e8f9" }}>chrome://extensions</code> (Developer Mode → Load unpacked).
                      </span>
                    )}
                  </div>
                </div>
              ) : scroller.mode === "shorts" ? (
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 6 }}>
                    <span>Auto-advance every <b>{scroller.interval_sec}s</b></span>
                    <span className="mono" style={{ color: "#67e8f9" }}>
                      Next scroll in {scroller.countdown.toFixed(1)}s
                    </span>
                  </div>
                  <input
                    type="range"
                    min="3"
                    max="60"
                    step="1"
                    value={scroller.interval_sec}
                    onChange={(e) => updateScroller({ interval_sec: Number(e.target.value) })}
                    style={{ width: "100%" }}
                  />
                  <div className="progress-bar">
                    <div className="progress-fill" style={{ width: `${countdownPct}%` }} />
                  </div>
                </div>
              ) : (
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 6 }}>
                    <span>Smooth Scroll Speed: <b>Level {scroller.smooth_speed}/10</b></span>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="10"
                    step="1"
                    value={scroller.smooth_speed}
                    onChange={(e) => updateScroller({ smooth_speed: Number(e.target.value) })}
                    style={{ width: "100%" }}
                  />
                </div>
              )}
            </section>
          </div>

          <div>
            {/* Real-Time System Diagnostics */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Activity size={16} color="#00f0ff" /> System Telemetry
                </span>
                <span className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                  LIVE PSUTIL
                </span>
              </div>

              <div className="metric-grid">
                <div className="metric-box">
                  <div className="metric-label"><Cpu size={11} /> CPU Load</div>
                  <div className="metric-val">{telemetry.cpu_percent}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">Memory</div>
                  <div className="metric-val">{telemetry.ram_percent}%</div>
                  <div style={{ fontSize: 11, color: "#94a3b8" }}>{telemetry.ram_used_gb} / {telemetry.ram_total_gb} GB</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label"><HardDrive size={11} /> Disk Usage</div>
                  <div className="metric-val">{telemetry.disk_percent}%</div>
                </div>
                <div className="metric-box">
                  <div className="metric-label">Power / Battery</div>
                  <div className="metric-val">
                    {telemetry.battery_percent !== null ? `${telemetry.battery_percent}%` : "AC"}
                  </div>
                </div>
              </div>

              <div style={{ marginTop: 12, fontSize: 12, color: "#94a3b8" }}>
                Active Window: <b style={{ color: "#67e8f9" }}>{telemetry.active_window}</b>
              </div>
            </section>

            {/* Quick Automation Macros */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Terminal size={16} color="#00f0ff" /> Desktop Automation Deck
                </span>
              </div>
              <div className="chip-grid" style={{ marginTop: 0 }}>
                <button className="btn-ghost" onClick={() => sendCommand("Open YouTube Shorts")}><Youtube size={13} /> YouTube Shorts</button>
                <button className="btn-ghost" onClick={() => sendCommand("Open Instagram")}><Play size={13} /> Reels</button>
                <button className="btn-ghost" onClick={() => sendCommand("Take screenshot")}><Camera size={13} /> Screenshot</button>
                <button className="btn-ghost" onClick={() => sendCommand("Volume up")}>Vol +</button>
                <button className="btn-ghost" onClick={() => sendCommand("Volume down")}>Vol -</button>
                <button className="btn-ghost" onClick={() => sendCommand("Play pause")}>Play/Pause</button>
                <button className="btn-ghost" onClick={() => sendCommand("Open Notepad")}>Notepad</button>
                <button className="btn-ghost" onClick={() => sendCommand("Open Calculator")}>Calculator</button>
                <button className="btn-ghost" onClick={() => sendCommand("Minimize windows")}>Show Desktop</button>
              </div>
            </section>

            {/* Command & Voice Feed */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">Command &amp; Voice Log</span>
                <span className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>{history.length} EVENTS</span>
              </div>
              <div className="log-feed">
                {history.length === 0 ? (
                  <div style={{ fontSize: 12.5, color: "#64748b" }}>
                    Enable Offline Mic or click a command above (e.g. &ldquo;Activate auto scrolling&rdquo;) to start.
                  </div>
                ) : (
                  history.map((item) => (
                    <div className="log-item" key={item.id}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                        <b style={{ color: "#67e8f9" }}>
                          [{item.source.toUpperCase()}] {item.input}
                        </b>
                        <span className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>{item.time}</span>
                      </div>
                      <div style={{ color: "#e2e8f0" }}>{item.reply}</div>
                    </div>
                  ))
                )}
              </div>

              {screenshots.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>Recent Screenshots</div>
                  <div style={{ display: "flex", gap: 8, overflowX: "auto" }}>
                    {screenshots.map((s) => (
                      <a key={s} href={`/api/screenshots/${s}`} target="_blank" rel="noreferrer">
                        <img
                          src={`/api/screenshots/${s}`}
                          alt={s}
                          style={{ height: 54, borderRadius: 6, border: "1px solid rgba(0,240,255,0.3)" }}
                        />
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </div>
        </div>
      </div>
    </>
  );
}

export default App;
