import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bell,
  Box,
  Brain,
  Camera,
  Columns2,
  Command,
  Cpu,
  Download,
  FileText,
  FolderKanban,
  Hand,
  HardDrive,
  Home,
  Image as ImageIcon,
  LayoutDashboard,
  Lightbulb,
  Lock,
  MapPin,
  Maximize2,
  MessageSquare,
  Mic,
  MicOff,
  Music,
  OctagonAlert,
  Phone,
  PhoneCall,
  PhoneOff,
  Play,
  Plus,
  Presentation,
  RotateCcw,
  Send,
  Settings,
  Smartphone,
  Square,
  Trash2,
  Undo2,
  Unlock,
  Volume2,
  VolumeX,
  Wifi,
  X,
  Youtube,
  Zap,
} from "lucide-react";
import { AirStageView } from "./components/AirStageView";
import { BootSplash } from "./components/BootSplash";
import { GoldenCoreCanvas, HoloTheme } from "./components/GoldenCoreCanvas";
import { PowerSpotlight } from "./components/PowerSpotlight";
import { RenderMode, Viewport3DModal } from "./components/Viewport3DModal";

type NavTab = "home" | "chat" | "air" | "dashboard";

interface Telemetry {
  cpu_percent: number;
  ram_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  disk_percent: number;
  battery_percent: number | null;
  battery_plugged: boolean;
  battery_time_str?: string;
  gpu_name?: string;
  gpu_percent?: number | null;
  gpu_temp_c?: number | null;
  gpu_mem_used_mb?: number | null;
  gpu_mem_total_mb?: number | null;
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

interface HardwareAdvisor {
  ram_gb: number;
  gpu_name: string;
  vram_gb: number;
  c_free_gb: number;
  d_free_gb: number;
  recommended_everyday: string[];
  recommended_heavy: string[];
}

interface BrainState {
  brain_mode: "auto" | "offline_only" | "ollama";
  engine: string;
  ollama_installed?: boolean;
  ollama_available: boolean;
  ollama_models: string[];
  ollama_url?: string;
  active_model: string | null;
  everyday_model?: string | null;
  heavy_model?: string | null;
  memory_count: number;
  user_name: string;
  assistant_name?: string;
  hardware?: HardwareAdvisor;
}

interface RingLightState {
  active: boolean;
  brightness: number;
  tone: "daylight" | "warm" | "cool" | "cyber";
  thickness: number;
}

interface MemoryItem {
  id: number;
  content: string;
  category: string;
  created_at: string;
}

interface ReminderItem {
  id: number;
  text: string;
  due_ts: number;
  due_display: string;
  triggered: number;
}

interface InputDeviceInfo {
  index: number;
  name: string;
  samplerate: number;
  channels: number;
  is_default: boolean;
}

interface CachedModelInfo {
  id: string;
  label: string;
  cached: boolean;
}

interface VoiceActivityState {
  state: "idle" | "listening" | "hearing" | "transcribing";
  level: number;
  vad_prob: number;
  engine: string;
  compute_device: string;
  last_latency_ms: number;
  last_confidence: number;
}

interface VoiceInfoState {
  status: string;
  speech_state: string;
  engine: string;
  compute_device: string;
  cuda_available: boolean;
  model_pref: string;
  language_pref: string;
  sensitivity: string;
  device_pref: string;
  barge_in_enabled: boolean;
  last_latency_ms: number;
  last_confidence: number;
  input_devices: InputDeviceInfo[];
  cached_models: CachedModelInfo[];
}

interface CommandArtifact {
  type: "pdf" | "pptx" | "image" | "code" | "model3d";
  name: string;
  url: string;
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
  artifact?: CommandArtifact | null;
}

const QUICK_COMMANDS = [
  "Unlock my phone",
  "Open JioHotstar in my phone",
  "Call my sister",
  "Generate 3D model of Iron Man Mark 85",
  "Generate PDF on World War",
  "Generate PPT on Artificial Intelligence",
  "Generate an image of Iron Man",
  "Open test workspace",
  "Undo",
  "Activate auto scrolling",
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
  const [spotlightOpen, setSpotlightOpen] = useState(false);
  const [holoTheme, setHoloTheme] = useState<HoloTheme>("gold");

  useEffect(() => {
    document.documentElement.dataset.spectrum = holoTheme;
  }, [holoTheme]);
  const [viewport3DModel, setViewport3DModel] = useState<string | null>(null);
  const [viewport3DMode, setViewport3DMode] = useState<RenderMode>("armor");
  const [viewport3DExplode, setViewport3DExplode] = useState(0);

  const [connected, setConnected] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("off");
  const [voiceActivity, setVoiceActivity] = useState<VoiceActivityState>({
    state: "idle",
    level: 0,
    vad_prob: 0,
    engine: "faster_whisper",
    compute_device: "cuda",
    last_latency_ms: 0,
    last_confidence: 0,
  });
  const [voiceInfo, setVoiceInfo] = useState<VoiceInfoState | null>(null);
  const [clapStatus, setClapStatus] = useState("off");
  const [speaker, setSpeaker] = useState<{
    speaking: boolean;
    muted: boolean;
    voice_name?: string;
    rate?: number;
    available_voices?: string[];
  }>({ speaking: false, muted: false });
  const [subtitle, setSubtitle] = useState("welcome back");
  const [lastReply, setLastReply] = useState("");
  const [islandBanner, setIslandBanner] = useState("");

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

  const [brain, setBrain] = useState<BrainState>({
    brain_mode: "auto",
    engine: "offline_neural_core",
    ollama_available: false,
    ollama_models: [],
    active_model: null,
    memory_count: 0,
    user_name: "Sir",
  });

  const [ringLight, setRingLight] = useState<RingLightState>({
    active: false,
    brightness: 0.85,
    tone: "daylight",
    thickness: 28,
  });

  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [wakeWordOnly, setWakeWordOnly] = useState(false);

  const [history, setHistory] = useState<CommandEntry[]>([]);
  const [screenshots, setScreenshots] = useState<string[]>([]);
  const [cmdText, setCmdText] = useState("");

  // Inputs for Phone, WhatsApp, Memory, Reminders, Creators, Settings
  const [phoneAppInput, setPhoneAppInput] = useState("");
  const [phoneCallInput, setPhoneCallInput] = useState("");
  const [waRecipient, setWaRecipient] = useState("sister");
  const [waMessage, setWaMessage] = useState("");
  const [wirelessAddr, setWirelessAddr] = useState("");
  const [pairingCode, setPairingCode] = useState("");
  const [wirelessMsg, setWirelessMsg] = useState("");
  const [memoryInput, setMemoryInput] = useState("");
  const [reminderInput, setReminderInput] = useState("");
  const [userNameInput, setUserNameInput] = useState("Sir");
  const [assistantNameInput, setAssistantNameInput] = useState("Jarvis");
  const [autoListenOnStart, setAutoListenOnStart] = useState(true);
  const [everydayModelInput, setEverydayModelInput] = useState("");
  const [heavyModelInput, setHeavyModelInput] = useState("");
  const [ollamaUrlInput, setOllamaUrlInput] = useState("http://127.0.0.1:11434");
  const [ttsVoiceInput, setTtsVoiceInput] = useState("");
  const [ttsRateInput, setTtsRateInput] = useState(178);
  const [sttModelInput, setSttModelInput] = useState("auto");
  const [sttLanguageInput, setSttLanguageInput] = useState("auto");
  const [sttSensitivityInput, setSttSensitivityInput] = useState("balanced");
  const [sttDeviceInput, setSttDeviceInput] = useState("");
  const [sttBargeInInput, setSttBargeInInput] = useState(false);
  const [ollamaStartMsg, setOllamaStartMsg] = useState("");
  const [ytHandle, setYtHandle] = useState("@jarvis_ai_spark");
  const [pinInput, setPinInput] = useState("");
  const [contactRows, setContactRows] = useState<[string, string][]>([
    ["sister", ""],
    ["mom", ""],
    ["dad", ""],
  ]);
  const [newContactName, setNewContactName] = useState("");
  const [newContactNum, setNewContactNum] = useState("");
  const [configSavedMsg, setConfigSavedMsg] = useState("");

  const syncPersonalization = useCallback((p?: Record<string, unknown>) => {
    if (!p) return;
    if (typeof p.user_name === "string") setUserNameInput(p.user_name || "Sir");
    if (typeof p.assistant_name === "string") setAssistantNameInput(p.assistant_name || "Jarvis");
    if (p.wake_word_only !== undefined) setWakeWordOnly(Boolean(p.wake_word_only));
    if (p.auto_listen_on_start !== undefined) setAutoListenOnStart(Boolean(p.auto_listen_on_start));
    if (typeof p.everyday_model === "string") setEverydayModelInput(p.everyday_model);
    if (typeof p.heavy_model === "string") setHeavyModelInput(p.heavy_model);
    if (typeof p.ollama_url === "string") setOllamaUrlInput(p.ollama_url || "http://127.0.0.1:11434");
    if (typeof p.tts_voice === "string") setTtsVoiceInput(p.tts_voice);
    if (typeof p.tts_rate === "number") setTtsRateInput(p.tts_rate);
    if (typeof p.youtube_handle === "string") setYtHandle(p.youtube_handle);
    if (typeof p.stt_model === "string") setSttModelInput(p.stt_model || "auto");
    if (typeof p.stt_language === "string") setSttLanguageInput(p.stt_language || "auto");
    if (typeof p.stt_sensitivity === "string") setSttSensitivityInput(p.stt_sensitivity || "balanced");
    if (typeof p.stt_device === "string") setSttDeviceInput(p.stt_device || "");
    if (p.stt_barge_in !== undefined) setSttBargeInInput(Boolean(p.stt_barge_in));
  }, []);

  const flashIsland = useCallback((text: string) => {
    setIslandBanner(text);
    window.setTimeout(() => {
      setIslandBanner((cur) => (cur === text ? "" : cur));
    }, 5500);
  }, []);

  const triggerPanic = useCallback(async () => {
    const r = await fetch("/api/panic", { method: "POST" });
    const d = await r.json();
    flashIsland(d.reply || "Emergency Stop Executed");
  }, [flashIsland]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.code === "Space") {
        e.preventDefault();
        setSpotlightOpen((v) => !v);
      } else if (e.ctrlKey && e.altKey && e.code === "Escape") {
        e.preventDefault();
        triggerPanic();
      } else if (e.code === "Escape") {
        setSpotlightOpen(false);
        setViewport3DModel(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [triggerPanic]);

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
          if (msg.ring_light) setRingLight(msg.ring_light);
          if (msg.clap_status) setClapStatus(msg.clap_status);
          if (msg.brain) setBrain(msg.brain);
          if (msg.personalization) syncPersonalization(msg.personalization);
          if (msg.memories) setMemories(msg.memories);
          if (msg.reminders) setReminders(msg.reminders);
          setVoiceStatus(msg.voice_status);
          if (msg.voice) setVoiceInfo(msg.voice);
          if (msg.speaker) setSpeaker(msg.speaker);
          setHistory(msg.history || []);
          setScreenshots(msg.screenshots || []);
        } else if (msg.type === "telemetry") {
          setTelemetry(msg.telemetry);
          setScroller(msg.scroller);
          if (msg.phone) setPhone(msg.phone);
          if (msg.ring_light) setRingLight(msg.ring_light);
          if (msg.clap_status) setClapStatus(msg.clap_status);
          if (msg.brain) setBrain(msg.brain);
          if (msg.personalization) syncPersonalization(msg.personalization);
          setVoiceStatus(msg.voice_status);
          if (msg.voice) setVoiceInfo(msg.voice);
          if (msg.speaker) setSpeaker(msg.speaker);
        } else if (msg.type === "scroller") {
          setScroller(msg.scroller);
        } else if (msg.type === "phone") {
          setPhone(msg.phone);
        } else if (msg.type === "ring_light") {
          setRingLight(msg.ring_light);
        } else if (msg.type === "clap_status") {
          setClapStatus(msg.status);
        } else if (msg.type === "voice_status") {
          setVoiceStatus(msg.status);
          if (msg.voice) setVoiceInfo(msg.voice);
        } else if (msg.type === "voice_activity" && msg.activity) {
          setVoiceActivity(msg.activity);
        } else if (msg.type === "speaker") {
          setSpeaker((prev) => ({ ...prev, speaking: msg.speaking, muted: msg.muted }));
        } else if (msg.type === "subtitle") {
          setSubtitle(msg.text);
        } else if (msg.type === "panic") {
          setScroller(msg.scroller);
          setRingLight(msg.ring_light);
          setVoiceStatus(msg.voice_status);
          setClapStatus(msg.clap_status);
          flashIsland("Emergency Kill Switch Activated");
        } else if (msg.type === "reminder_alert") {
          if (msg.reminders) setReminders(msg.reminders);
          setSubtitle(msg.subtitle);
          setLastReply(msg.subtitle);
          flashIsland(msg.subtitle);
        } else if (msg.type === "command_event") {
          setHistory((prev) => [msg.entry, ...prev].slice(0, 40));
          setScroller(msg.scroller);
          if (msg.phone) setPhone(msg.phone);
          if (msg.ring_light) setRingLight(msg.ring_light);
          if (msg.memories) setMemories(msg.memories);
          if (msg.reminders) setReminders(msg.reminders);
          if (msg.brain) setBrain(msg.brain);
          setSubtitle(msg.entry.input);
          setLastReply(msg.entry.reply);
          if (msg.ui_command) {
            const cmd: string = msg.ui_command;
            if (cmd === "nav:chat") setTab("chat");
            else if (cmd === "nav:air") setTab("air");
            else if (cmd === "nav:dashboard") setTab("dashboard");
            else if (cmd === "nav:home") setTab("home");
            else if (cmd === "nav:settings") setSettingsOpen(true);
            else if (cmd === "viewport3d:explode") {
              setViewport3DModel((prev) => prev || "Iron Man Mark 85");
              setViewport3DExplode(1);
            } else if (cmd === "viewport3d:assemble") {
              setViewport3DExplode(0);
            } else if (cmd === "holo:cyan") {
              setHoloTheme("cyan");
              setViewport3DMode("cyan_holo");
            } else if (cmd === "holo:gold") {
              setHoloTheme("gold");
              setViewport3DMode("gold_holo");
            } else if (cmd === "holo:crimson") {
              setHoloTheme("crimson");
              setViewport3DMode("crimson_holo");
            } else if (cmd === "holo:armor") {
              setViewport3DMode("armor");
            } else if (cmd.startsWith("viewport3d:")) {
              setViewport3DExplode(0);
              setViewport3DModel(cmd.slice("viewport3d:".length));
            }
          }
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
  }, [flashIsland]);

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

  async function toggleClap() {
    const enable = clapStatus !== "active";
    const r = await fetch("/api/clap", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: enable }),
    });
    const d = await r.json();
    setClapStatus(d.status);
  }

  async function updateRingLight(patch: Partial<RingLightState>) {
    const r = await fetch("/api/ring_light", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await r.json();
    setRingLight(d.ring_light);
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

  async function runPhoneAction(action: string, target = "", message = "") {
    const r = await fetch("/api/phone/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, target, message }),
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

  async function addMemoryItem(e: FormEvent) {
    e.preventDefault();
    if (!memoryInput.trim()) return;
    const r = await fetch("/api/memory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: memoryInput.trim(), category: "fact" }),
    });
    const d = await r.json();
    setMemories(d.memories || []);
    setBrain((b) => ({ ...b, memory_count: (d.memories || []).length }));
    setMemoryInput("");
  }

  async function deleteMemoryItem(id: number) {
    const r = await fetch(`/api/memory/${id}`, { method: "DELETE" });
    const d = await r.json();
    setMemories(d.memories || []);
    setBrain((b) => ({ ...b, memory_count: (d.memories || []).length }));
  }

  async function addReminderItem(e: FormEvent) {
    e.preventDefault();
    if (!reminderInput.trim()) return;
    const r = await fetch("/api/reminders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: reminderInput.trim() }),
    });
    const d = await r.json();
    setReminders(d.reminders || []);
    setReminderInput("");
  }

  async function deleteReminderItem(id: number) {
    const r = await fetch(`/api/reminders/${id}`, { method: "DELETE" });
    const d = await r.json();
    setReminders(d.reminders || []);
  }

  async function updateBrainConfig(patch: Record<string, unknown>) {
    const r = await fetch("/api/brain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    const d = await r.json();
    if (d.brain) setBrain(d.brain);
    if (d.personalization) syncPersonalization(d.personalization);
    if (d.voice) setVoiceInfo(d.voice);
    if (Array.isArray(d.available_voices)) {
      setSpeaker((prev) => ({ ...prev, available_voices: d.available_voices }));
    }
    setConfigSavedMsg("Updated J.A.R.V.I.S. brain & personalization.");
    window.setTimeout(() => setConfigSavedMsg(""), 2500);
  }

  async function startLocalOllama() {
    setOllamaStartMsg("Starting Ollama daemon...");
    try {
      const r = await fetch("/api/brain/start_ollama", { method: "POST" });
      const d = await r.json();
      if (d.brain) setBrain(d.brain);
      setOllamaStartMsg(d.message || (d.ok ? "Ollama online." : "Ollama could not start."));
      flashIsland(d.message || "Ollama checked");
    } catch {
      setOllamaStartMsg("Failed to contact backend.");
    }
  }

  function copyPullCmd(model: string) {
    const cmd = `ollama pull ${model}`;
    navigator.clipboard?.writeText(cmd).catch(() => {});
    flashIsland(`Copied: ${cmd}`);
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

  const dynamicLiveStatus =
    islandBanner ||
    (scroller.active
      ? `Auto-Scroll Active (${scroller.scrolls_count} scrolled)`
      : ringLight.active
      ? `Ring Light ${Math.round(ringLight.brightness * 100)}%`
      : "");

  return (
    <>
      {showSplash && <BootSplash onComplete={handleSplashDone} />}

      {tab !== "air" && (
        <GoldenCoreCanvas
          speaking={speaker.speaking}
          listening={voiceStatus === "listening"}
          active={scroller.active || phone.connected || ringLight.active}
          dimmed={tab === "dashboard"}
          dockedRight={tab === "chat"}
          showConstellation={tab === "chat"}
          holoTheme={holoTheme}
          voiceLevel={voiceActivity.level}
          voiceHearing={voiceActivity.state === "hearing" || voiceActivity.state === "transcribing"}
        />
      )}

      {/* Dynamic Island Notification Pill (Short #5) */}
      {dynamicLiveStatus && (
        <div className="dynamic-island">
          <Bell size={14} color="#ffb703" />
          <span>Jarvis Assistant · {dynamicLiveStatus}</span>
          <button type="button" className="panic-btn" onClick={triggerPanic} title="Emergency Kill Switch (Ctrl+Alt+Esc)">
            <OctagonAlert size={12} /> PANIC STOP
          </button>
        </div>
      )}

      <div className="app-shell">
        {(tab === "dashboard" || tab === "chat") && <div className="hud-ambient-grid" aria-hidden="true" />}
        {/* Top Bar matching the video: Settings/Spotlight left | Home/Chat/Dashboard center | Voice/Panic right */}
        <header className="top-bar">
          <div className="top-left">
            <button
              type="button"
              className="icon-btn"
              title="J.A.R.V.I.S. V6.5 Settings"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings size={16} />
            </button>
            <button
              type="button"
              className="icon-btn"
              title="Power Jarvis Spotlight (Ctrl+Space)"
              onClick={() => setSpotlightOpen(true)}
            >
              <Command size={15} />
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
              className={`nav-tab ${tab === "air" ? "active" : ""}`}
              onClick={() => setTab("air")}
            >
              <Hand size={14} color="#00f0ff" /> AR Hands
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
              className={`pill-btn ${
                voiceActivity.state === "hearing"
                  ? "hearing"
                  : voiceActivity.state === "transcribing"
                  ? "decoding"
                  : voiceStatus === "listening"
                  ? "listening"
                  : ""
              }`}
              onClick={toggleMic}
              title={voiceInfo?.engine || "Toggle Voice Microphone"}
            >
              {voiceStatus === "listening" ? <Mic size={14} /> : <MicOff size={14} />}
              {voiceActivity.state === "hearing"
                ? "Hearing..."
                : voiceActivity.state === "transcribing"
                ? "Decoding..."
                : voiceStatus === "listening"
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
            <div className="stark-home-corners mono" aria-hidden="true">
              <div className="stark-corner tl" />
              <div className="stark-corner tr" />
              <div className="stark-corner bl" />
              <div className="stark-corner br" />
              <div className="stark-home-tag tl">STARK OS // J.A.R.V.I.S. V10.0</div>
              <div className="stark-home-tag tr">
                {telemetry.gpu_percent !== null && telemetry.gpu_percent !== undefined
                  ? `RTX ${Math.round(telemetry.gpu_percent)}% · ${telemetry.gpu_temp_c}°C`
                  : `CPU ${telemetry.cpu_percent}%`}
              </div>
            </div>
            <div className="home-bottom-dock">
              {subtitle && <div className="subtitle-caption">{subtitle}</div>}
              {lastReply && <div className="reply-caption">{lastReply}</div>}

              <form className="home-cmd-form" onSubmit={handleSubmit}>
                <input
                  className="home-cmd-input"
                  value={cmdText}
                  onChange={(e) => setCmdText(e.target.value)}
                  placeholder='Speak or type: "Unlock my phone", "Open JioHotstar in my phone", "Generate 3D model of Iron Man Mark 85"...'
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
                <button type="button" className="btn-dark" onClick={() => setViewport3DModel("Iron Man Mark 85")}>
                  <Box size={13} color="#00f0ff" /> 3D Hologram
                </button>
                <button type="button" className="btn-dark" onClick={() => setTab("air")}>
                  <Hand size={13} color="#00f0ff" /> AR Hands
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("What is on my screen?")}>
                  <Camera size={13} color="#6ee7b7" /> Scan Screen
                </button>
                <button
                  type="button"
                  className={`btn-dark ${ringLight.active ? "active" : ""}`}
                  onClick={() => updateRingLight({ active: !ringLight.active })}
                >
                  <Lightbulb size={13} color="#ffb703" /> Ring Light
                </button>
                <button
                  type="button"
                  className={`btn-dark ${scroller.active ? "active" : ""}`}
                  onClick={() => updateScroller({ active: !scroller.active, mode: "smart_shorts" })}
                >
                  <Zap size={13} color="#ffb703" /> {scroller.active ? "Stop Auto-Scroll" : "Auto-Scroll Shorts"}
                </button>
              </div>

              {voiceStatus === "listening" && (
                <div className="asr-telemetry-strip mono">
                  <span>
                    {voiceActivity.state === "hearing"
                      ? "● SPEECH LOCK"
                      : voiceActivity.state === "transcribing"
                      ? "◉ NEURAL DECODE"
                      : "◎ SILERO VAD"}
                  </span>
                  <div className="vu-meter-track" aria-hidden="true">
                    <div
                      className="vu-meter-fill"
                      style={{ width: `${Math.min(100, Math.max(4, Math.round(voiceActivity.level * 100)))}%` }}
                    />
                  </div>
                  <span>
                    {voiceActivity.engine !== "none"
                      ? voiceActivity.engine
                          .replace("faster_whisper:", "WHISPER ")
                          .replace("handy_gguf:handy-", "HANDY ")
                      : voiceInfo?.engine || "WHISPER"}
                  </span>
                  {voiceActivity.last_latency_ms > 0 && (
                    <span style={{ color: "#6ee7b7" }}>
                      {voiceActivity.last_latency_ms}ms · {Math.round(voiceActivity.last_confidence * 100)}%
                    </span>
                  )}
                </div>
              )}
            </div>
          </main>
        )}

        {/* ==================== AR CAMERA SPATIAL BAREHANDS VIEW ==================== */}
        {tab === "air" && (
          <AirStageView
            speaking={speaker.speaking}
            listening={voiceStatus === "listening"}
            telemetry={telemetry}
            lastReply={lastReply}
            phoneConnected={phone.connected}
            phoneModel={phone.model || undefined}
            onRunCommand={(txt) => sendCommand(txt)}
            onToggleMic={toggleMic}
            onOpenFull3D={(m) => {
              setViewport3DExplode(0);
              setViewport3DModel(m);
            }}
          />
        )}

        {/* ==================== CHAT VIEW (EXACT SHORTS #11 & #16 LAYOUT) ==================== */}
        {tab === "chat" && (
          <main className="chat-split-stage">
            <div className="chat-left-col">
              <div className="chat-feed-clean">
                {history.length === 0 ? (
                  <div className="chat-msg-block">
                    <div className="chat-speaker-jarvis">
                      Jarvis: Offline Cognitive Core ready ({brain.active_model || "Built-in Neural Engine"}). Try
                      generating PDFs, PowerPoint decks, 3D holograms, or controlling your phone!
                    </div>
                  </div>
                ) : (
                  history.map((item) => (
                    <div key={item.id} className="chat-msg-block">
                      <div className="chat-speaker-user">
                        {brain.user_name}: {item.input}
                      </div>
                      <div className="chat-speaker-jarvis">Jarvis: {item.reply}</div>
                      {item.artifact && (
                        <div className="chat-artifact-card">
                          {item.artifact.type === "image" && (
                            <img src={item.artifact.url} alt={item.artifact.name} className="chat-artifact-img" />
                          )}
                          <a
                            href={item.artifact.url}
                            download={item.artifact.name}
                            target="_blank"
                            rel="noreferrer"
                            className="btn-dark"
                          >
                            <Download size={12} color="#00f0ff" /> Save / Open {item.artifact.name}
                          </a>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>

              <div className="row-gap">
                {QUICK_COMMANDS.slice(0, 6).map((q) => (
                  <button key={q} type="button" className="btn-dark" onClick={() => sendCommand(q)}>
                    <Zap size={11} color="#ffb703" /> {q}
                  </button>
                ))}
              </div>

              <form className="home-cmd-form" onSubmit={handleSubmit}>
                <input
                  className="home-cmd-input"
                  value={cmdText}
                  onChange={(e) => setCmdText(e.target.value)}
                  placeholder="Type your message here..."
                />
                <button type="submit" className="btn-gold">
                  <Send size={13} /> Send
                </button>
              </form>
            </div>

            <div className="chat-right-orb-meta">
              <div className="mono" style={{ fontSize: 12, color: "#ffd166" }}>
                {voiceStatus === "listening" ? `Listening ("Hey ${brain.assistant_name || "Jarvis"}")` : connected ? "Core Online" : "Reconnecting..."}
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#94a3b8", marginTop: 4 }}>
                {brain.ollama_available
                  ? `Ollama: ${brain.active_model || brain.everyday_model || "Ready"}`
                  : "100% Offline Core"}
              </div>
              {(brain.everyday_model || brain.heavy_model) && (
                <div className="mono" style={{ fontSize: 10, color: "#64748b", marginTop: 2 }}>
                  Fast: {brain.everyday_model || "auto"} · Heavy: {brain.heavy_model || "auto"}
                </div>
              )}
            </div>
          </main>
        )}

        {/* ==================== DASHBOARD VIEW ==================== */}
        {tab === "dashboard" && (
          <main className="dashboard-stage">
            {/* 1. Android Phone Control Deck (ADB + WhatsApp) */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Smartphone size={16} color="#ffb703" /> Android Phone Control (ADB)
                </span>
                <span className="tag mono">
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
                    {phone.connected ? `${phone.transport?.toUpperCase()} · ${phone.serial}` : "USB or Wireless ADB"}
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
                <button type="button" className="btn-dark danger" onClick={() => runPhoneAction("end_call")}>
                  <PhoneOff size={13} /> End Call
                </button>
                <button type="button" className="btn-dark" onClick={() => runPhoneAction("screenshot")}>
                  <Camera size={13} /> Phone Shot
                </button>
              </div>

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
                style={{ marginBottom: 10 }}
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
                  placeholder="App name (e.g. JioHotstar, Telegram)..."
                />
                <button type="submit" className="btn-dark">
                  Open
                </button>
              </form>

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
                style={{ marginBottom: 10 }}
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
                  placeholder="Contact name or number..."
                />
                <button type="submit" className="btn-dark">
                  <PhoneCall size={13} /> Call
                </button>
              </form>

              <form
                className="row-gap"
                style={{ marginBottom: 10 }}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (waRecipient.trim() && waMessage.trim()) {
                    runPhoneAction("whatsapp", waRecipient.trim(), waMessage.trim());
                    setWaMessage("");
                  }
                }}
              >
                <input
                  className="hud-input"
                  style={{ width: 105 }}
                  value={waRecipient}
                  onChange={(e) => setWaRecipient(e.target.value)}
                  placeholder="To..."
                />
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={waMessage}
                  onChange={(e) => setWaMessage(e.target.value)}
                  placeholder="WhatsApp message..."
                />
                <button type="submit" className="btn-dark">
                  WhatsApp
                </button>
              </form>

              <form onSubmit={connectWirelessAdb} className="row-gap">
                <Wifi size={14} color="#ffb703" />
                <input
                  className="hud-input"
                  style={{ flex: 1, minWidth: 135 }}
                  value={wirelessAddr}
                  onChange={(e) => setWirelessAddr(e.target.value)}
                  placeholder="Wi-Fi ADB IP:Port"
                />
                <input
                  className="hud-input"
                  style={{ width: 95 }}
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

            {/* 2. Jarvis Generators, 3D Viewport, Workspace & Undo */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Box size={16} color="#00f0ff" /> Spark Generators, 3D &amp; Workspace
                </span>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Undo")}>
                  <Undo2 size={12} /> Undo Last
                </button>
              </div>

              <div className="row-gap" style={{ marginBottom: 12 }}>
                <button type="button" className="btn-gold" onClick={() => setViewport3DModel("Iron Man Mark 85")}>
                  <Box size={13} /> 3D Iron Man Mark 85
                </button>
                <button type="button" className="btn-dark" onClick={() => setTab("air")}>
                  <Hand size={13} color="#00f0ff" /> Barehands AR Camera
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("What is on my screen?")}>
                  <Camera size={13} color="#6ee7b7" /> Screen OCR Vision
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Generate PDF on World War")}>
                  <FileText size={13} color="#ffb703" /> Generate PDF
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Generate PPT on Artificial Intelligence")}>
                  <Presentation size={13} color="#ffb703" /> Generate PPTX
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Generate an image of Iron Man")}>
                  <ImageIcon size={13} color="#ffb703" /> Generate Image
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Make a Java calculator and open in VS Code")}>
                  <Command size={13} color="#ffb703" /> Java Calc -&gt; Code
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Open test workspace")}>
                  <FolderKanban size={13} color="#00f0ff" /> Test Workspace
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Route from Goa to Mumbai")}>
                  <MapPin size={13} color="#ffb703" /> Maps Route
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Play music")}>
                  <Music size={13} color="#ffb703" /> Play Music
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand(`Check YouTube stats for ${ytHandle}`)}>
                  <Youtube size={13} color="#f43f5e" /> YT Stats
                </button>
                <button type="button" className="btn-dark danger" onClick={() => sendCommand("Lock laptop")}>
                  <Lock size={13} /> Lock PC
                </button>
              </div>

              <div className="metric-box">
                <div className="row-gap" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                  <span style={{ fontSize: 12, color: "#94a3b8" }}>YouTube Channel Handle for Stats</span>
                </div>
                <div className="row-gap">
                  <input
                    className="hud-input"
                    style={{ flex: 1 }}
                    value={ytHandle}
                    onChange={(e) => setYtHandle(e.target.value)}
                    placeholder="@jarvis_ai_spark"
                  />
                  <button
                    type="button"
                    className="btn-dark"
                    onClick={() => updateBrainConfig({ youtube_handle: ytHandle })}
                  >
                    Save
                  </button>
                </div>
              </div>
            </section>

            {/* 3. Offline Cognitive Brain & Vector Memory */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Brain size={16} color="#ffb703" /> Offline Brain &amp; Vector Memory
                </span>
                <span className="tag mono">
                  {brain.active_model ? brain.active_model : "OFFLINE CORE"} · {memories.length} MEM
                </span>
              </div>

              <div className="row-gap" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className={`btn-dark ${brain.brain_mode === "auto" ? "active" : ""}`}
                  onClick={() => updateBrainConfig({ brain_mode: "auto" })}
                >
                  Auto (Memory + Ollama)
                </button>
                <button
                  type="button"
                  className={`btn-dark ${brain.brain_mode === "ollama" ? "active" : ""}`}
                  onClick={() => updateBrainConfig({ brain_mode: "ollama" })}
                >
                  Force Ollama
                </button>
                <button
                  type="button"
                  className={`btn-dark ${brain.brain_mode === "offline_only" ? "active" : ""}`}
                  onClick={() => updateBrainConfig({ brain_mode: "offline_only" })}
                >
                  100% Offline Core
                </button>
                <button type="button" className="btn-gold" onClick={startLocalOllama}>
                  <Cpu size={13} /> {brain.ollama_available ? "Refresh Ollama" : "Start Local Ollama"}
                </button>
              </div>

              <div className="metric-box" style={{ marginBottom: 10 }}>
                <div className="mono" style={{ fontSize: 11, color: brain.ollama_available ? "#00f0ff" : "#ffd166", marginBottom: 6 }}>
                  {brain.ollama_available
                    ? `Ollama Connected · ${brain.ollama_models.length} model(s): ${brain.ollama_models.join(", ") || "none pulled"}`
                    : brain.ollama_installed
                    ? "Ollama installed, daemon stopped. Click 'Start Local Ollama'."
                    : "Ollama not detected on PATH yet. Install Ollama & pull the models recommended below:"}
                </div>
                {ollamaStartMsg && (
                  <div className="mono" style={{ fontSize: 11, color: "#94a3b8", marginBottom: 6 }}>
                    {ollamaStartMsg}
                  </div>
                )}

                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <div>
                    <div className="metric-label">Everyday Fast Model</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={everydayModelInput}
                      onChange={(e) => {
                        setEverydayModelInput(e.target.value);
                        updateBrainConfig({ everyday_model: e.target.value });
                      }}
                    >
                      <option value="">Auto-select installed fast model</option>
                      {Array.from(
                        new Set([...(brain.ollama_models || []), ...(brain.hardware?.recommended_everyday || [])])
                      ).map((m) => (
                        <option key={`ev-${m}`} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div className="metric-label">High-Compute Deep Model</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={heavyModelInput}
                      onChange={(e) => {
                        setHeavyModelInput(e.target.value);
                        updateBrainConfig({ heavy_model: e.target.value });
                      }}
                    >
                      <option value="">Auto-select installed heavy model</option>
                      {Array.from(
                        new Set([...(brain.ollama_models || []), ...(brain.hardware?.recommended_heavy || [])])
                      ).map((m) => (
                        <option key={`hv-${m}`} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {brain.hardware && (
                  <div style={{ fontSize: 11, color: "#94a3b8" }}>
                    <div className="mono" style={{ color: "#cbd5e1", marginBottom: 4 }}>
                      Hardware Match: {brain.hardware.gpu_name} ({brain.hardware.vram_gb} GB VRAM) · {brain.hardware.ram_gb} GB RAM · Free C:{brain.hardware.c_free_gb}GB / D:{brain.hardware.d_free_gb}GB
                    </div>
                    <div className="row-gap">
                      <span className="mono" style={{ fontSize: 10 }}>Click to copy pull cmd:</span>
                      {brain.hardware.recommended_everyday.slice(0, 2).map((m) => (
                        <button key={`pull-ev-${m}`} type="button" className="btn-dark" onClick={() => copyPullCmd(m)}>
                          Everyday: {m}
                        </button>
                      ))}
                      {brain.hardware.recommended_heavy.slice(0, 2).map((m) => (
                        <button key={`pull-hv-${m}`} type="button" className="btn-dark" onClick={() => copyPullCmd(m)}>
                          Heavy: {m}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <form onSubmit={addMemoryItem} className="row-gap" style={{ marginBottom: 10 }}>
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={memoryInput}
                  onChange={(e) => setMemoryInput(e.target.value)}
                  placeholder="Store persistent fact (e.g. My friend's name is Naved)..."
                />
                <button type="submit" className="btn-gold">
                  <Plus size={13} /> Save
                </button>
              </form>

              <div className="list-scroll">
                {memories.length === 0 ? (
                  <div style={{ fontSize: 12, color: "#64748b" }}>
                    No stored memories yet. Say "Remember that..." or add one above.
                  </div>
                ) : (
                  memories.map((m) => (
                    <div key={m.id} className="list-row">
                      <span>{m.content}</span>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{ width: 26, height: 26 }}
                        onClick={() => deleteMemoryItem(m.id)}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* 4. Reminders & Alarms (reminders.db) */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Bell size={16} color="#ffb703" /> Offline Reminders &amp; Alarms
                </span>
                <span className="tag mono">{reminders.length} ACTIVE</span>
              </div>

              <form onSubmit={addReminderItem} className="row-gap" style={{ marginBottom: 10 }}>
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={reminderInput}
                  onChange={(e) => setReminderInput(e.target.value)}
                  placeholder='e.g. "Remind me in 10 seconds" or "4 second ke baad alarm lagao"'
                />
                <button type="submit" className="btn-gold">
                  <Plus size={13} /> Set
                </button>
              </form>

              <div className="list-scroll">
                {reminders.length === 0 ? (
                  <div style={{ fontSize: 12, color: "#64748b" }}>No pending reminders.</div>
                ) : (
                  reminders.map((r) => (
                    <div key={r.id} className="list-row">
                      <div>
                        <div style={{ fontWeight: 600 }}>{r.text}</div>
                        <div className="mono" style={{ fontSize: 11, color: "#ffd166" }}>
                          {r.due_display}
                        </div>
                      </div>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{ width: 26, height: 26 }}
                        onClick={() => deleteReminderItem(r.id)}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* 5. Studio Ring Light, Clap Sensor & Window Tiling */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Lightbulb size={16} color="#ffb703" /> Ring Light, Sensors &amp; Windows
                </span>
                <span className="tag mono">{ringLight.active ? "LIGHT ON" : "STANDBY"}</span>
              </div>

              <div className="metric-box" style={{ marginBottom: 10 }}>
                <div className="row-gap" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                  <button
                    type="button"
                    className={ringLight.active ? "btn-gold" : "btn-dark"}
                    onClick={() => updateRingLight({ active: !ringLight.active })}
                  >
                    <Lightbulb size={13} /> {ringLight.active ? "Turn Off Ring Light" : "Turn On Ring Light"}
                  </button>
                  <button
                    type="button"
                    className={`btn-dark ${clapStatus === "active" ? "active" : ""}`}
                    onClick={toggleClap}
                  >
                    Double-Clap Wake: {clapStatus === "active" ? "ON" : clapStatus.toUpperCase()}
                  </button>
                </div>

                <div style={{ fontSize: 11.5, color: "#94a3b8", marginBottom: 4 }}>
                  Ring Light Brightness ({Math.round(ringLight.brightness * 100)}%)
                </div>
                <input
                  type="range"
                  min={0.15}
                  max={1.0}
                  step={0.05}
                  value={ringLight.brightness}
                  className="range-gold"
                  onChange={(e) => updateRingLight({ brightness: Number(e.target.value) })}
                />

                <div className="row-gap" style={{ marginTop: 8 }}>
                  {(["daylight", "warm", "cool", "cyber"] as const).map((tone) => (
                    <button
                      key={tone}
                      type="button"
                      className={`btn-dark ${ringLight.tone === tone ? "active" : ""}`}
                      onClick={() => updateRingLight({ tone })}
                    >
                      {tone.charAt(0).toUpperCase() + tone.slice(1)}
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 6 }}>Window Tiling, Brightness &amp; Files:</div>
              <div className="row-gap">
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => fetch("/api/window", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ direction: "left" }) })}
                >
                  <Columns2 size={12} /> Snap Left
                </button>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => fetch("/api/window", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ direction: "right" }) })}
                >
                  <ArrowRight size={12} /> Snap Right
                </button>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => fetch("/api/window", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ direction: "maximize" }) })}
                >
                  <Maximize2 size={12} /> Maximize
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Full brightness")}>
                  100% Brightness
                </button>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Organize downloads")}>
                  <FolderKanban size={12} /> Organize Downloads
                </button>
              </div>
            </section>

            {/* 6. Universal Auto-Scroller & Host Telemetry */}
            <section className="panel">
              <div className="panel-head">
                <span className="panel-title">
                  <Zap size={16} color="#ffb703" /> Universal Auto-Scroller &amp; Telemetry
                </span>
                <button type="button" className="btn-dark" onClick={() => sendCommand("Take screenshot")}>
                  <Camera size={12} /> PC Shot
                </button>
              </div>

              <div className="row-gap" style={{ marginBottom: 10 }}>
                <button
                  type="button"
                  className={scroller.active ? "btn-dark danger" : "btn-gold"}
                  onClick={() => updateScroller({ active: !scroller.active })}
                >
                  {scroller.active ? <Square size={12} /> : <Play size={12} />}
                  {scroller.active ? "Stop Auto-Scroll" : "Start Auto-Scroll"}
                </button>
                <button type="button" className="btn-dark" onClick={() => fetch("/api/scroller/prev", { method: "POST" })}>
                  <ArrowUp size={13} /> Prev
                </button>
                <button type="button" className="btn-dark" onClick={() => fetch("/api/scroller/next", { method: "POST" })}>
                  <ArrowDown size={13} /> Next
                </button>
              </div>

              <div className="metric-box" style={{ marginBottom: 12 }}>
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
              </div>

              <div className="grid-2" style={{ marginBottom: 10 }}>
                <div className="metric-box">
                  <div className="metric-label"><Cpu size={12} /> CPU / RAM</div>
                  <div className="metric-val" style={{ fontSize: 16 }}>
                    {telemetry.cpu_percent}% · {telemetry.ram_percent}%
                  </div>
                  {telemetry.gpu_percent !== null && telemetry.gpu_percent !== undefined && (
                    <div className="mono" style={{ fontSize: 10.5, color: "#ffd166", marginTop: 2 }}>
                      GPU {Math.round(telemetry.gpu_percent)}% · {telemetry.gpu_temp_c}°C ({Math.round(telemetry.gpu_mem_used_mb || 0)}MB)
                    </div>
                  )}
                </div>
                <div className="metric-box">
                  <div className="metric-label"><HardDrive size={12} /> Battery / Disk</div>
                  <div className="metric-val" style={{ fontSize: 14 }}>
                    {telemetry.battery_percent !== null ? `${telemetry.battery_percent}%` : "AC"} · {telemetry.disk_percent}%
                  </div>
                  {telemetry.battery_time_str && (
                    <div className="mono" style={{ fontSize: 10.5, color: "#6ee7b7" }}>{telemetry.battery_time_str}</div>
                  )}
                </div>
              </div>

              {screenshots.length > 0 && (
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

      {viewport3DModel && (
        <Viewport3DModal
          modelName={viewport3DModel}
          initialMode={viewport3DMode}
          externalExplode={viewport3DExplode}
          speaking={speaker.speaking}
          onClose={() => setViewport3DModel(null)}
        />
      )}

      <PowerSpotlight
        open={spotlightOpen}
        onClose={() => setSpotlightOpen(false)}
        onExecute={(cmd) => sendCommand(cmd)}
      />

      {/* ==================== SETTINGS MODAL ==================== */}
      {settingsOpen && (
        <div className="modal-backdrop" onClick={() => setSettingsOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head">
              <span className="panel-title">
                <Settings size={16} color="var(--accent)" /> J.A.R.V.I.S. OS V10.0 Settings
              </span>
              <button type="button" className="icon-btn" onClick={() => setSettingsOpen(false)}>
                <X size={15} />
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              {/* Stark Quantum Design System Spectrum */}
              <div className="metric-box">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontWeight: 600, fontSize: 13 }}>
                    Stark Quantum Design System Spectrum
                  </span>
                  <div className="row-gap">
                    {(["gold", "cyan", "crimson"] as const).map((sp) => (
                      <button
                        key={sp}
                        type="button"
                        className={`btn-dark ${holoTheme === sp ? "active" : ""}`}
                        onClick={() => setHoloTheme(sp)}
                      >
                        {sp === "gold" ? "Stark Gold" : sp === "cyan" ? "Arc Cyan" : "Mark Crimson"}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              {/* Personalization & Offline Brain */}
              <div className="metric-box">
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>
                  Personalization, Wake Word &amp; Dual-Model Offline Brain
                </div>
                <div className="row-gap" style={{ marginBottom: 8 }}>
                  <input
                    className="hud-input"
                    style={{ flex: 1 }}
                    value={userNameInput}
                    onChange={(e) => setUserNameInput(e.target.value)}
                    placeholder="Your name (e.g. Sir, Amandeep)"
                  />
                  <input
                    className="hud-input"
                    style={{ width: 150 }}
                    value={assistantNameInput}
                    onChange={(e) => setAssistantNameInput(e.target.value)}
                    placeholder="Wake name (Jarvis)"
                  />
                  <button
                    type="button"
                    className="btn-gold"
                    onClick={() =>
                      updateBrainConfig({
                        user_name: userNameInput.trim() || "Sir",
                        assistant_name: assistantNameInput.trim() || "Jarvis",
                      })
                    }
                  >
                    Save Identity
                  </button>
                </div>

                <div className="row-gap" style={{ marginBottom: 8 }}>
                  <button
                    type="button"
                    className={`btn-dark ${autoListenOnStart ? "active" : ""}`}
                    onClick={() => updateBrainConfig({ auto_listen_on_start: !autoListenOnStart })}
                  >
                    Auto-Listen on Launch: {autoListenOnStart ? "ON" : "OFF"}
                  </button>
                  <button
                    type="button"
                    className={`btn-dark ${wakeWordOnly ? "active" : ""}`}
                    onClick={() => updateBrainConfig({ wake_word_only: !wakeWordOnly })}
                  >
                    Wake-Word Guard ("Hey {assistantNameInput || "Jarvis"}"): {wakeWordOnly ? "ON" : "OFF"}
                  </button>
                </div>

                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <div>
                    <div className="metric-label">Everyday Ollama Model</div>
                    <input
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={everydayModelInput}
                      onChange={(e) => setEverydayModelInput(e.target.value)}
                      placeholder="e.g. qwen2.5:3b or llama3.2:3b"
                    />
                  </div>
                  <div>
                    <div className="metric-label">High-Compute Ollama Model</div>
                    <input
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={heavyModelInput}
                      onChange={(e) => setHeavyModelInput(e.target.value)}
                      placeholder="e.g. qwen2.5-coder:7b or deepseek-r1:8b"
                    />
                  </div>
                </div>

                <div className="row-gap" style={{ marginBottom: 8 }}>
                  <input
                    className="hud-input"
                    style={{ flex: 1 }}
                    value={ollamaUrlInput}
                    onChange={(e) => setOllamaUrlInput(e.target.value)}
                    placeholder="Ollama URL (http://127.0.0.1:11434)"
                  />
                  <button
                    type="button"
                    className="btn-gold"
                    onClick={() =>
                      updateBrainConfig({
                        everyday_model: everydayModelInput.trim(),
                        heavy_model: heavyModelInput.trim(),
                        ollama_url: ollamaUrlInput.trim() || "http://127.0.0.1:11434",
                      })
                    }
                  >
                    Save Models
                  </button>
                  <button type="button" className="btn-dark" onClick={startLocalOllama}>
                    Start Ollama
                  </button>
                </div>

                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <div>
                    <div className="metric-label">Windows SAPI5 Voice</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={ttsVoiceInput}
                      onChange={(e) => {
                        setTtsVoiceInput(e.target.value);
                        updateBrainConfig({ tts_voice: e.target.value });
                      }}
                    >
                      <option value="">Default System Voice</option>
                      {(speaker.available_voices || []).map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div className="metric-label">Speech Rate ({ttsRateInput} WPM)</div>
                    <div className="row-gap">
                      <input
                        type="range"
                        min={120}
                        max={240}
                        step={4}
                        value={ttsRateInput}
                        onChange={(e) => setTtsRateInput(Number(e.target.value))}
                        style={{ flex: 1 }}
                      />
                      <button
                        type="button"
                        className="btn-dark"
                        onClick={() => updateBrainConfig({ tts_rate: ttsRateInput })}
                      >
                        Apply
                      </button>
                    </div>
                  </div>
                </div>

                <div className="mono" style={{ fontSize: 11, color: "#94a3b8" }}>
                  Engine: {brain.engine} · Ollama Local:{" "}
                  {brain.ollama_available ? brain.ollama_models.join(", ") : "Not running (using built-in Offline Neural Core)"}
                </div>
              </div>

              {/* Acoustic Neural ASR V2.0 (Voice Recognition) */}
              <div className="metric-box">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <span style={{ fontWeight: 600, fontSize: 13 }}>
                    Acoustic Neural ASR V2.0 (Silero VAD + Whisper GPU)
                  </span>
                  <span className="mono" style={{ fontSize: 10.5, color: voiceInfo?.cuda_available ? "#6ee7b7" : "#fcd34d" }}>
                    {voiceInfo?.cuda_available ? "RTX CUDA ACCELERATED" : "CPU INT8"}
                  </span>
                </div>

                <div className="asr-telemetry-strip mono" style={{ marginBottom: 10 }}>
                  <span>MIC LEVEL</span>
                  <div className="vu-meter-track" style={{ flex: 1 }}>
                    <div
                      className="vu-meter-fill"
                      style={{ width: `${Math.min(100, Math.round(voiceActivity.level * 100))}%` }}
                    />
                  </div>
                  <span>
                    VAD {Math.round(voiceActivity.vad_prob * 100)}%
                    {voiceActivity.last_latency_ms > 0 ? ` · ${voiceActivity.last_latency_ms}ms (${Math.round(voiceActivity.last_confidence * 100)}%)` : ""}
                  </span>
                </div>

                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <div>
                    <div className="metric-label">Speech Model (Whisper + Handy GGUF)</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={sttModelInput}
                      onChange={(e) => {
                        setSttModelInput(e.target.value);
                        updateBrainConfig({ stt_model: e.target.value });
                      }}
                    >
                      <option value="auto">Auto (Whisper Small CUDA)</option>
                      {(voiceInfo?.cached_models || [
                        { id: "handy-qwen3-asr-1.7b", label: "Qwen3-ASR 1.7B (Handy GGUF · Best EN+HI)", cached: true },
                        { id: "handy-nemotron-0.6b", label: "Nemotron 3.5 0.6B (Handy GGUF · Fast)", cached: true },
                        { id: "small", label: "Bilingual EN + Hinglish (Whisper CUDA)", cached: true },
                        { id: "small.en", label: "English Ultra-Fast (Whisper CUDA)", cached: true },
                        { id: "base", label: "Compact Lightweight (Whisper)", cached: true },
                        { id: "large-v3-turbo", label: "Studio Flagship (Whisper)", cached: false },
                      ]).map((m) => (
                        <option key={m.id} value={m.id} disabled={!m.cached}>
                          {m.id} — {m.label} {!m.cached ? "(Not Cached)" : ""}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <div className="metric-label">Language Mode</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={sttLanguageInput}
                      onChange={(e) => {
                        setSttLanguageInput(e.target.value);
                        updateBrainConfig({ stt_language: e.target.value });
                      }}
                    >
                      <option value="auto">Bilingual Auto (English + Hinglish)</option>
                      <option value="en">English Only Lock (Fastest)</option>
                    </select>
                  </div>
                </div>

                <div className="grid-2" style={{ gap: 8, marginBottom: 8 }}>
                  <div>
                    <div className="metric-label">Microphone Input Device</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={sttDeviceInput}
                      onChange={(e) => {
                        setSttDeviceInput(e.target.value);
                        updateBrainConfig({ stt_device: e.target.value });
                      }}
                    >
                      <option value="">Auto (Default System Microphone)</option>
                      {(voiceInfo?.input_devices || []).map((dev) => (
                        <option key={`${dev.index}-${dev.name}`} value={String(dev.index)}>
                          {dev.name} ({dev.samplerate} Hz){dev.is_default ? " [Default]" : ""}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <div className="metric-label">Silero VAD Sensitivity</div>
                    <select
                      className="hud-input"
                      style={{ width: "100%" }}
                      value={sttSensitivityInput}
                      onChange={(e) => {
                        setSttSensitivityInput(e.target.value);
                        updateBrainConfig({ stt_sensitivity: e.target.value });
                      }}
                    >
                      <option value="high">High (Soft / Far Mic)</option>
                      <option value="balanced">Balanced (Recommended)</option>
                      <option value="strict">Strict (Noisy Room Filter)</option>
                    </select>
                  </div>
                </div>

                <div className="row-gap">
                  <button
                    type="button"
                    className={`btn-dark ${sttBargeInInput ? "active" : ""}`}
                    onClick={() => {
                      const next = !sttBargeInInput;
                      setSttBargeInInput(next);
                      updateBrainConfig({ stt_barge_in: next });
                    }}
                  >
                    Voice Barge-In (Headphones Mode): {sttBargeInInput ? "ON" : "OFF"}
                  </button>
                  <span className="mono" style={{ fontSize: 10.5, color: "#94a3b8" }}>
                    Active: {voiceInfo?.engine || voiceActivity.engine || "standby"}
                  </span>
                </div>
              </div>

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
                  Voice Call &amp; WhatsApp Aliases (e.g. "Call my sister")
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

              {/* Auto-Scroller & Chrome Extension */}
              <div className="metric-box">
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                  Auto-Scroller, Shortcuts &amp; Chrome Extension
                </div>
                <div className="row-gap" style={{ marginBottom: 8 }}>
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
                    className={`btn-dark ${scroller.scroll_method === "wheel" ? "active" : ""}`}
                    onClick={() => updateScroller({ scroll_method: "wheel" })}
                  >
                    Wheel
                  </button>
                  <button
                    type="button"
                    className={`btn-dark ${scroller.scroll_method === "down_key" ? "active" : ""}`}
                    onClick={() => updateScroller({ scroll_method: "down_key" })}
                  >
                    Down Key
                  </button>
                </div>
                <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 10 }}>
                  Shortcuts: <code className="mono" style={{ color: "#ffd166" }}>Ctrl+Space</code> Power Spotlight ·{" "}
                  <code className="mono" style={{ color: "#fda4af" }}>Ctrl+Alt+Esc</code> Panic Stop · Load{" "}
                  <code className="mono" style={{ color: "#ffd166" }}>jarvis-offline-ai\extension</code> in{" "}
                  <code className="mono" style={{ color: "#ffd166" }}>chrome://extensions</code>.
                </div>
                <button
                  type="button"
                  className="btn-dark"
                  onClick={() => {
                    setSettingsOpen(false);
                    setShowSplash(true);
                  }}
                >
                  <RotateCcw size={13} /> Replay J.A.R.V.I.S. V10.0 Boot Sequence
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
