"""Acoustic Neural ASR V2.0 (CUDA faster-whisper + Streaming Silero VAD v6 + Phonetic Normalizer + SAPI Fallback)."""

from __future__ import annotations

from collections import deque
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
from typing import Any, Callable, Optional

PS_SPEECH_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
    $rec.SetInputToDefaultAudioDevice()
} catch {
    [Console]::Out.WriteLine('{"event":"no_mic"}')
    [Console]::Out.Flush()
    exit 0
}

$choices = New-Object System.Speech.Recognition.Choices
$phrases = @(
    "jarvis",
    "hey jarvis",
    "hi jarvis",
    "activate auto scrolling",
    "start auto scrolling",
    "enable auto scroll",
    "stop scrolling",
    "deactivate auto scrolling",
    "pause scrolling",
    "next short",
    "scroll down",
    "previous short",
    "scroll up",
    "scroll faster",
    "scroll slower",
    "smooth scroll mode",
    "shorts mode",
    "open youtube shorts",
    "open youtube",
    "open google",
    "open gmail",
    "open github",
    "open instagram",
    "open whatsapp",
    "send message on whatsapp",
    "send msg on whatsapp",
    "send a message on whatsapp",
    "open whatsapp on my laptop",
    "open spotify",
    "open chatgpt",
    "open netflix",
    "open chrome",
    "open edge",
    "open discord",
    "open file explorer",
    "open settings",
    "open terminal",
    "open paint",
    "open word",
    "open excel",
    "open powerpoint",
    "open blender",
    "open calculator",
    "open notepad",
    "open vs code",
    "take screenshot",
    "system status",
    "battery status",
    "what time is it",
    "volume up",
    "volume down",
    "mute audio",
    "play pause",
    "read clipboard",
    "minimize windows",
    "unlock my phone",
    "lock my phone",
    "open jiohotstar in my phone",
    "open hotstar in my phone",
    "open youtube in my phone",
    "open whatsapp in my phone",
    "open instagram in my phone",
    "open spotify in my phone",
    "open chrome in my phone",
    "open camera in my phone",
    "open settings in my phone",
    "call my sister",
    "call my brother",
    "call my mom",
    "call my dad",
    "end call",
    "answer call",
    "phone status",
    "take phone screenshot",
    "next short on phone",
    "phone home",
    "phone back",
    "turn on ring light",
    "turn off ring light",
    "ring light brighter",
    "ring light dimmer",
    "snap window left",
    "snap window right",
    "maximize window",
    "switch window",
    "brightness up",
    "brightness down",
    "organize downloads",
    "list reminders",
    "list memories",
    "enable clap wake",
    "disable clap wake",
    "open 3d viewport",
    "generate 3d model of iron man mark 85",
    "show 3d hologram of hulkbuster",
    "show 3d hologram of quantum core",
    "explode model",
    "assemble model",
    "switch hologram to cyan",
    "switch hologram to gold",
    "open barehands camera",
    "engage suit hud",
    "house party protocol",
    "what is on my screen",
    "scan my screen",
    "generate pdf",
    "generate presentation",
    "generate image of iron man",
    "open test workspace",
    "undo",
    "full brightness",
    "lock laptop",
    "check battery",
    "check my youtube stats",
    "play music",
    "panic stop",
    "stop everything",
    "open chat",
    "open dashboard",
    "open settings",
    "go home"
)
$choices.Add($phrases)
$gb = New-Object System.Speech.Recognition.GrammarBuilder
$gb.Append($choices)
$cmdGrammar = New-Object System.Speech.Recognition.Grammar($gb)
$cmdGrammar.Name = "JarvisCommands"
$rec.LoadGrammar($cmdGrammar)

$dictation = New-Object System.Speech.Recognition.DictationGrammar
$dictation.Name = "Dictation"
$rec.LoadGrammar($dictation)

$rec.InitialSilenceTimeout = [TimeSpan]::FromSeconds(0)
$rec.BabbleTimeout = [TimeSpan]::FromSeconds(0)

Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -SourceIdentifier "JarvisSpeech" | Out-Null

[Console]::Out.WriteLine('{"event":"ready"}')
[Console]::Out.Flush()
$rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)

while ($true) {
    $ev = Wait-Event -SourceIdentifier "JarvisSpeech" -Timeout 1
    if ($ev) {
        $res = $ev.SourceEventArgs.Result
        if ($res -and $res.Confidence -ge 0.30) {
            $obj = @{
                event = "speech"
                text = $res.Text
                confidence = [Math]::Round($res.Confidence, 2)
                grammar = $res.Grammar.Name
            } | ConvertTo-Json -Compress
            [Console]::Out.WriteLine($obj)
            [Console]::Out.Flush()
        }
        Remove-Event -EventIdentifier $ev.EventIdentifier
    }
}
"""

_HALLUCINATIONS = {
    "",
    ".",
    "..",
    "...",
    "you",
    "you.",
    "thank you",
    "thank you.",
    "thanks for watching",
    "thanks for watching.",
    "thank you for watching",
    "thank you for watching.",
    "bye",
    "bye.",
    "subtitles by the amara.org community",
    "thank you very much",
    "thank you very much.",
    "please subscribe",
    "music",
    "[music]",
    "(music)",
}

_MODEL_REPO_MAP = {
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "small": "small",
    "small.en": "small.en",
    "base": "base",
    "base.en": "base.en",
    "tiny": "tiny",
    "tiny.en": "tiny.en",
}

_SENSITIVITY_THRESHOLDS = {
    "high": 0.30,
    "balanced": 0.42,
    "strict": 0.56,
}

_CUDA_DLL_INITIALIZED = False


def _ensure_cuda_dll_dirs() -> bool:
    """Register local NVIDIA CUDA DLL folders (e.g. Ollama's cublas64_12) before loading CTranslate2 CUDA."""
    global _CUDA_DLL_INITIALIZED
    if _CUDA_DLL_INITIALIZED:
        return True
    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "lib", "ollama", "cuda_v12"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "lib", "ollama"),
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4\bin",
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.6\bin",
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.1\bin",
    ]
    found_any = False
    path_entries = os.environ.get("PATH", "").split(os.pathsep)
    for d in candidates:
        if d and os.path.isdir(d):
            found_any = True
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(d)
                except OSError:
                    pass
            if d not in path_entries:
                path_entries.insert(0, d)
    if found_any:
        os.environ["PATH"] = os.pathsep.join(path_entries)
    _CUDA_DLL_INITIALIZED = True
    return found_any


def list_input_devices() -> list[dict[str, Any]]:
    """Return available audio input devices cleanly for UI microphone selection."""
    try:
        import sounddevice as sd

        devs = sd.query_devices()
        default_in = None
        try:
            default_pair = sd.default.device
            if isinstance(default_pair, (list, tuple)) and len(default_pair) >= 1:
                default_in = default_pair[0]
        except Exception:
            pass

        items: list[dict[str, Any]] = []
        if isinstance(devs, dict):
            return [
                {
                    "index": 0,
                    "name": str(devs.get("name", "Default Microphone")),
                    "samplerate": int(float(devs.get("default_samplerate") or 16000)),
                    "channels": int(devs.get("max_input_channels") or 1),
                    "is_default": True,
                }
            ]
        seen_names: set[str] = set()
        for idx, d in enumerate(devs):
            ch = int(d.get("max_input_channels") or 0)
            name = str(d.get("name") or "").strip()
            if ch <= 0 or not name:
                continue
            low = name.lower()
            # Filter noisy non-mic loopback endpoints
            if "pc speaker" in low or "stereo mix" in low:
                continue
            if name in seen_names and idx != default_in:
                continue
            seen_names.add(name)
            items.append(
                {
                    "index": idx,
                    "name": name,
                    "samplerate": int(float(d.get("default_samplerate") or 16000)),
                    "channels": ch,
                    "is_default": idx == default_in,
                }
            )
        return items
    except Exception:
        return []


def list_cached_whisper_models() -> list[dict[str, Any]]:
    """Inspect local HuggingFace hub cache + Handy GGUF models (D:\\HandyModels)."""
    hub = os.path.expanduser("~/.cache/huggingface/hub")
    out: list[dict[str, Any]] = []
    # Include both linked Handy GGUF models first (Qwen3-ASR 1.7B & Nemotron 3.5 0.6B)
    try:
        from .transcribe_gguf import list_handy_gguf_models

        out.extend(list_handy_gguf_models())
    except Exception:
        pass

    checks = [
        ("small", "models--Systran--faster-whisper-small", "Bilingual EN + Hinglish (Whisper CUDA)"),
        ("small.en", "models--Systran--faster-whisper-small.en", "English Ultra-Fast (Whisper CUDA)"),
        ("base", "models--Systran--faster-whisper-base", "Compact Lightweight (Whisper)"),
        ("large-v3-turbo", "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo", "Studio Flagship (Whisper)"),
    ]
    for model_id, folder, desc in checks:
        snap_root = os.path.join(hub, folder, "snapshots")
        ready = False
        if os.path.isdir(snap_root):
            for rev in os.listdir(snap_root):
                rev_dir = os.path.join(snap_root, rev)
                if os.path.isfile(os.path.join(rev_dir, "model.bin")):
                    ready = True
                    break
        out.append({"id": model_id, "label": desc, "cached": ready, "runtime": "faster_whisper"})
    return out


def _cuda_available() -> bool:
    try:
        import ctranslate2

        _ensure_cuda_dll_dirs()
        return int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        return False


class _StreamingSileroVAD:
    """Stateful recurrent streaming Silero VAD v6 over exact 512-sample @ 16kHz frames."""

    def __init__(self) -> None:
        import faster_whisper
        import numpy as np
        import onnxruntime

        model_path = os.path.join(os.path.dirname(faster_whisper.__file__), "assets", "silero_vad_v6.onnx")
        if not os.path.isfile(model_path):
            raise FileNotFoundError(model_path)
        opts = onnxruntime.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        opts.log_severity_level = 4
        self._sess = onnxruntime.InferenceSession(model_path, providers=["CPUExecutionProvider"], sess_options=opts)
        self._np = np
        self.reset()

    def reset(self) -> None:
        np = self._np
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._ctx = np.zeros(64, dtype=np.float32)

    def step(self, frame_512) -> float:
        np = self._np
        arr = np.asarray(frame_512, dtype=np.float32).reshape(-1)
        if len(arr) != 512:
            if len(arr) > 512:
                arr = arr[:512]
            else:
                arr = np.pad(arr, (0, 512 - len(arr)), mode="constant")
        inp = np.concatenate([self._ctx, arr]).reshape(1, 576).astype(np.float32)
        out, h_n, c_n = self._sess.run(None, {"input": inp, "h": self._h, "c": self._c})
        self._h = h_n
        self._c = c_n
        self._ctx = arr[-64:].copy()
        return float(np.asarray(out).reshape(-1)[0])


class OfflineVoiceListener:
    """Streams offline microphone transcripts using CUDA/CPU faster-whisper + Neural Silero VAD or SAPI fallback."""

    def __init__(
        self,
        on_transcript: Callable[[str, float], None],
        on_status: Callable[[str], None],
        is_speaking: Optional[Callable[[], bool]] = None,
        on_activity: Optional[Callable[[dict[str, Any]], None]] = None,
        prompt_provider: Optional[Callable[[], tuple[str, str]]] = None,
        on_barge_in: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_transcript = on_transcript
        self._on_status = on_status
        self._is_speaking = is_speaking or (lambda: False)
        self._on_activity = on_activity
        self._prompt_provider = prompt_provider
        self._on_barge_in = on_barge_in

        self.status = "off"  # "off" | "starting" | "listening" | "no_mic" | "error"
        self.engine_name = "none"
        self.compute_device = "cpu"
        self.speech_state = "idle"  # "idle" | "listening" | "hearing" | "transcribing"
        self.last_latency_ms = 0
        self.last_confidence = 0.0
        self.mic_level = 0.0
        self.vad_prob = 0.0

        # Configurable acoustic settings (updated live or via Settings)
        self.model_pref = "auto"
        self.language_pref = "auto"  # "auto" (EN + Hinglish) | "en"
        self.sensitivity = "balanced"  # "high" | "balanced" | "strict"
        self.device_pref = ""
        self.barge_in_enabled = False

        self._proc: Optional[subprocess.Popen[str]] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._last_activity_emit = 0.0

    def configure(
        self,
        *,
        model_pref: Optional[str] = None,
        language_pref: Optional[str] = None,
        sensitivity: Optional[str] = None,
        device_pref: Optional[str] = None,
        barge_in_enabled: Optional[bool] = None,
    ) -> bool:
        """Apply voice engine preferences. Returns True if listener restart is required."""
        needs_restart = False
        if model_pref is not None and model_pref != self.model_pref:
            self.model_pref = model_pref
            needs_restart = True
        if language_pref is not None:
            self.language_pref = language_pref
        if sensitivity is not None and sensitivity in _SENSITIVITY_THRESHOLDS:
            self.sensitivity = sensitivity
        if device_pref is not None and device_pref != self.device_pref:
            self.device_pref = device_pref
            needs_restart = True
        if barge_in_enabled is not None:
            self.barge_in_enabled = bool(barge_in_enabled)
        return needs_restart

    def info(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "speech_state": self.speech_state,
            "engine": self.engine_name,
            "compute_device": self.compute_device,
            "cuda_available": _cuda_available(),
            "model_pref": self.model_pref,
            "language_pref": self.language_pref,
            "sensitivity": self.sensitivity,
            "device_pref": self.device_pref,
            "barge_in_enabled": self.barge_in_enabled,
            "last_latency_ms": self.last_latency_ms,
            "last_confidence": self.last_confidence,
            "mic_level": round(self.mic_level, 3),
            "vad_prob": round(self.vad_prob, 3),
            "input_devices": list_input_devices(),
            "cached_models": list_cached_whisper_models(),
        }

    def _emit_activity(self, state: str, level: float, vad_prob: float, force: bool = False) -> None:
        now = time.monotonic()
        self.speech_state = state
        self.mic_level = level
        self.vad_prob = vad_prob
        if not self._on_activity:
            return
        if not force and (now - self._last_activity_emit) < 0.14:
            return
        self._last_activity_emit = now
        try:
            self._on_activity(
                {
                    "state": state,
                    "level": round(min(1.0, max(0.0, level)), 3),
                    "vad_prob": round(min(1.0, max(0.0, vad_prob)), 3),
                    "engine": self.engine_name,
                    "compute_device": self.compute_device,
                    "last_latency_ms": self.last_latency_ms,
                    "last_confidence": self.last_confidence,
                }
            )
        except Exception:
            pass

    def start(self) -> str:
        if self._thread and self._thread.is_alive() and self.status in ("starting", "listening"):
            return self.status
        self._stop_event.clear()
        self.status = "starting"
        self._on_status("starting")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self.status

    def stop(self) -> str:
        self._stop_event.set()
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None
        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=1.5)
        self.status = "off"
        self.speech_state = "idle"
        self._on_status("off")
        self._emit_activity("idle", 0.0, 0.0, force=True)
        return self.status

    def restart(self) -> str:
        was_active = self.status in ("starting", "listening")
        if was_active:
            self.stop()
            return self.start()
        return self.status

    def _load_whisper_model(self):
        pref = (self.model_pref or "auto").strip()

        # Support Handy's linked GGUF models directly via transcribe.dll (RTX Vulkan GPU)
        if pref in ("handy-qwen3-asr-1.7b", "handy-nemotron-0.6b"):
            try:
                from .transcribe_gguf import HandyGGUFModel

                gm = HandyGGUFModel(pref, prefer_gpu=True)
                short_dev = "vulkan:RTX3050" if "rtx" in gm.device_label.lower() else gm.device_label
                self.compute_device = short_dev
                return gm, pref
            except Exception:
                pass  # Fall back cleanly to cached faster-whisper below

        from faster_whisper import WhisperModel

        _ensure_cuda_dll_dirs()
        has_cuda = _cuda_available()

        if pref and pref != "auto" and pref in _MODEL_REPO_MAP:
            ordered = [pref, "small", "small.en", "base", "tiny"]
        else:
            ordered = ["small", "small.en", "base", "tiny"]

        # Preserve order without duplicates
        seen_sizes: set[str] = set()
        candidates = [s for s in ordered if not (s in seen_sizes or seen_sizes.add(s))]

        device_plans = (
            [("cuda", "int8_float16"), ("cuda", "float16"), ("cpu", "int8")]
            if has_cuda
            else [("cpu", "int8")]
        )

        for size in candidates:
            repo_or_size = _MODEL_REPO_MAP.get(size, size)
            for dev, comp in device_plans:
                try:
                    wm = WhisperModel(repo_or_size, device=dev, compute_type=comp, local_files_only=True)
                    self.compute_device = f"{dev}:{comp}"
                    return wm, size
                except Exception:
                    continue
        return None, ""

    @staticmethod
    def _resample_16k(chunk, src_rate: int):
        import numpy as np

        if src_rate == 16000 or len(chunk) == 0:
            return np.asarray(chunk, dtype=np.float32)
        arr = np.asarray(chunk, dtype=np.float32)
        # Anti-aliased polyphase resampling (eliminates consonant aliasing on 48kHz / 44.1kHz Intel mics)
        try:
            from math import gcd
            from scipy import signal

            g = gcd(16000, int(src_rate))
            up, down = 16000 // g, int(src_rate) // g
            if down <= 1000:
                return signal.resample_poly(arr, up, down).astype(np.float32)
        except Exception:
            pass
        n_out = max(1, int(round(len(arr) * 16000.0 / src_rate)))
        x_old = np.linspace(0.0, 1.0, len(arr), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        return np.interp(x_new, x_old, arr).astype(np.float32)

    @staticmethod
    def _condition_audio_for_gguf(audio):
        """Clean Handy-identical PCM for Qwen3-ASR / Nemotron GGUF (no aggressive AGC or phase-shifting HPF)."""
        import numpy as np

        arr = np.asarray(audio, dtype=np.float32).reshape(-1)
        if len(arr) == 0:
            return arr
        if float(np.std(arr)) > 1e-4:
            arr = arr - float(np.mean(arr))
            peak = float(np.max(np.abs(arr)))
            if peak > 0.96:
                arr = (arr * (0.95 / peak)).astype(np.float32)
        pad = np.zeros(2560, dtype=np.float32)
        return np.concatenate([pad, arr, pad])

    @staticmethod
    def _condition_audio_for_whisper(audio):
        """High-pass rumble removal + soft AGC normalization + edge silence padding for higher Whisper accuracy."""
        import numpy as np

        arr = np.asarray(audio, dtype=np.float32).reshape(-1)
        if len(arr) == 0:
            return arr

        # Preserve degenerate synthetic constant test vectors while stripping real-world mic DC + <80Hz hum
        if float(np.std(arr)) > 1e-4:
            arr = arr - float(np.mean(arr))
            try:
                from scipy import signal

                sos = signal.butter(2, 80.0, btype="highpass", fs=16000, output="sos")
                arr = signal.sosfilt(sos, arr).astype(np.float32)
            except Exception:
                pass

            # Soft AGC so quiet microphones reach Whisper's optimal loudness (-18 dBFS) without clipping
            rms = float(np.sqrt(np.mean(arr * arr) + 1e-10))
            if 0.002 < rms < 0.08:
                gain = min(2.8, 0.08 / rms)
                arr = arr * gain
            peak = float(np.max(np.abs(arr)))
            if peak > 0.92:
                arr = np.tanh(arr / max(0.92, peak * 0.95)).astype(np.float32)

        # Pad 160ms silence on both ends (reduces clipped initial/final phonemes in Whisper decoder)
        pad = np.zeros(2560, dtype=np.float32)
        return np.concatenate([pad, arr, pad])

    @staticmethod
    def _compute_confidence(segs: list[Any]) -> float:
        avg_lps = [float(getattr(s, "avg_logprob")) for s in segs if getattr(s, "avg_logprob", None) is not None]
        no_sps = [float(getattr(s, "no_speech_prob")) for s in segs if getattr(s, "no_speech_prob", None) is not None]
        if not avg_lps:
            return 0.92
        mean_lp = sum(avg_lps) / len(avg_lps)
        mean_ns = (sum(no_sps) / len(no_sps)) if no_sps else 0.0
        if mean_ns > 0.80 and mean_lp < -1.15:
            return 0.12
        prob = math.exp(max(-3.0, min(0.0, mean_lp)))
        conf = prob * (1.0 - 0.45 * mean_ns)
        return round(max(0.15, min(0.99, conf)), 2)

    @staticmethod
    def _is_hallucination(txt: str) -> bool:
        low = re.sub(r"\s+", " ", (txt or "").lower()).strip()
        if len(low) < 2 or low in _HALLUCINATIONS:
            return True
        words = re.findall(r"[a-z0-9]+", low)
        if len(words) >= 6 and len(set(words)) <= 2:
            return True
        return False

    def _resolve_stream_settings(self, sd: Any) -> tuple[Optional[int | str], int, int]:
        """Resolve microphone index, native sample rate, and channels — preferring crisp Windows WASAPI 48kHz."""
        dev_pref = (self.device_pref or "").strip()
        selected_dev: Optional[int | str] = None
        default_sr = 16000
        channels = 1

        if dev_pref and dev_pref.lower() != "auto":
            for d in list_input_devices():
                if str(d["index"]) == dev_pref or d["name"].lower() == dev_pref.lower():
                    selected_dev = d["index"]
                    default_sr = d["samplerate"]
                    break
        else:
            # Prefer Windows WASAPI Microphone Array (matches Handy's crisp 48kHz capture instead of MME 44.1kHz)
            try:
                all_devs = sd.query_devices()
                apis = sd.query_hostapis()
                if all_devs is not None and not isinstance(all_devs, dict) and apis is not None and not isinstance(apis, dict):
                    devs_seq = list(all_devs)
                    apis_seq = list(apis)
                    def_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else None
                    def_name = str(devs_seq[def_in]["name"]).lower() if def_in is not None and 0 <= def_in < len(devs_seq) else ""
                    base_match = def_name.split("(")[0].strip() or "microphone array"
                    for idx, d in enumerate(devs_seq):
                        if int(d.get("max_input_channels") or 0) <= 0:
                            continue
                        api_name = str(apis_seq[int(d.get("hostapi", 0))].get("name", "")).lower()
                        dname = str(d.get("name", "")).lower()
                        if "wasapi" in api_name and base_match in dname:
                            selected_dev = idx
                            default_sr = int(float(d.get("default_samplerate") or 48000))
                            channels = min(2, int(d.get("max_input_channels") or 1))
                            return selected_dev, default_sr, channels
            except Exception:
                pass

            dev_info = sd.query_devices(kind="input")
            default_sr = int(float(dev_info.get("default_samplerate") or 16000))

        sample_rate = 16000
        try:
            if selected_dev is not None:
                sd.check_input_settings(device=selected_dev, samplerate=16000, channels=1, dtype="float32")
            else:
                sd.check_input_settings(samplerate=16000, channels=1, dtype="float32")
        except Exception:
            sample_rate = default_sr

        return selected_dev, sample_rate, channels

    def _run_whisper_vad(self) -> bool:
        """Listen continuously via Silero VAD + async CUDA/CPU faster-whisper worker."""
        try:
            import numpy as np
            import sounddevice as sd

            wm, size = self._load_whisper_model()
            if wm is None:
                return False
        except Exception:
            return False

        try:
            selected_dev, sample_rate, stream_channels = self._resolve_stream_settings(sd)
        except Exception:
            self.status = "no_mic"
            self._on_status("no_mic")
            return True

        try:
            vad: Optional[_StreamingSileroVAD] = _StreamingSileroVAD()
        except Exception:
            vad = None

        blocksize = max(512, int(round(sample_rate * 0.032)))  # ~32ms hardware blocks
        has_vad_str = "+SileroVADv6" if vad else "+HybridVAD"
        runtime_tag = "handy_gguf" if size.startswith("handy-") else "faster_whisper"
        self.engine_name = f"{runtime_tag}:{size} ({self.compute_device} {has_vad_str})"
        self.status = "listening"
        self._on_status("listening")
        self._emit_activity("listening", 0.0, 0.0, force=True)

        job_queue: queue.Queue[Optional[list]] = queue.Queue(maxsize=6)

        def _transcribe_buffer(frames: list) -> None:
            raw_audio = np.concatenate(frames)
            if len(raw_audio) < 6080:  # < 0.38s transient click
                return
            is_gguf = size.startswith("handy-")
            conditioned = (
                self._condition_audio_for_gguf(raw_audio)
                if is_gguf
                else self._condition_audio_for_whisper(raw_audio)
            )

            init_prompt = (
                "Hey Jarvis, Jarvis, open YouTube, open WhatsApp, unlock my phone, call my sister, "
                "open JioHotstar, generate 3D model of Iron Man Mark 85, house party protocol, alarm lagao."
            )
            hotwords = "Jarvis, Hey Jarvis, JioHotstar, WhatsApp, Mark 85, Hulkbuster, Repulsor, Barehands, Suit HUD"
            if self._prompt_provider:
                try:
                    p_txt, hw_txt = self._prompt_provider()
                    if p_txt:
                        init_prompt = p_txt
                    if hw_txt:
                        hotwords = hw_txt
                except Exception:
                    pass

            lang: Optional[str] = "en" if (size.endswith(".en") or self.language_pref == "en") else None
            t0 = time.perf_counter()
            self._emit_activity("transcribing", self.mic_level, self.vad_prob, force=True)
            kwargs: dict[str, Any] = {
                "language": lang,
                "beam_size": 4,
                "best_of": 3,
                "temperature": (0.0, 0.2),
                "vad_filter": False,  # Already gated & padded cleanly by streaming Silero VAD v6
                "condition_on_previous_text": False,
                "no_speech_threshold": 0.58,
                "log_prob_threshold": -1.0,
                "compression_ratio_threshold": 2.2,
                "repetition_penalty": 1.08,
                "no_repeat_ngram_size": 3,
                "initial_prompt": init_prompt,
                "hotwords": hotwords,
            }
            try:
                segs_iter, _ = wm.transcribe(conditioned, **kwargs)
            except TypeError:
                # Compatibility with simplified/mock transcribe wrappers
                segs_iter, _ = wm.transcribe(
                    conditioned,
                    language=lang or "en",
                    beam_size=1,
                    vad_filter=True,
                    condition_on_previous_text=False,
                    initial_prompt=init_prompt,
                )

            segs = list(segs_iter)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            txt = " ".join(getattr(s, "text", "").strip() for s in segs).strip()
            if self._is_hallucination(txt):
                return
            conf = self._compute_confidence(segs)
            if conf < 0.34:
                return

            self.last_latency_ms = latency_ms
            self.last_confidence = conf
            try:
                log_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jarvis.log")
                with open(log_p, "a", encoding="utf-8") as lf:
                    lf.write(f"[ASR] {self.engine_name} {latency_ms}ms conf={conf} dur={len(raw_audio)/16000:.2f}s -> {txt!r}\n")
            except Exception:
                pass
            self._on_transcript(txt, conf)

        def _worker_loop() -> None:
            while True:
                item = job_queue.get()
                try:
                    if item is None:
                        break
                    _transcribe_buffer(item)
                except Exception:
                    pass
                finally:
                    job_queue.task_done()
                    if self.status == "listening":
                        self._emit_activity("listening", 0.0, 0.0, force=True)

        worker = threading.Thread(target=_worker_loop, daemon=True)
        worker.start()

        pre_roll: deque[Any] = deque(maxlen=20)  # ~640ms pre-speech lookback
        speech_frames: list[Any] = []
        speaking_active = False
        silence_blocks = 0
        barge_blocks = 0
        noise_rms = 0.008
        warmup_blocks = 14
        echo_cooldown_until = 0.0
        peak_rms = 0.0
        max_vad_prob = 0.0

        stream_kwargs: dict[str, Any] = {
            "samplerate": sample_rate,
            "channels": stream_channels,
            "dtype": "float32",
            "blocksize": blocksize,
        }
        if selected_dev is not None:
            stream_kwargs["device"] = selected_dev

        try:
            with sd.InputStream(**stream_kwargs) as stream:
                while not self._stop_event.is_set():
                    data, _ = stream.read(blocksize)
                    raw_chunk = data.mean(axis=1).astype(np.float32) if data.ndim == 2 and data.shape[1] > 1 else data[:, 0].copy()
                    chunk_16k = self._resample_16k(raw_chunk, sample_rate)

                    rms = float(np.sqrt(np.mean(chunk_16k * chunk_16k) + 1e-10))
                    prob = vad.step(chunk_16k) if vad is not None else 0.0
                    vad_thresh = _SENSITIVITY_THRESHOLDS.get(self.sensitivity, 0.42)

                    if self._is_speaking():
                        if (
                            self.barge_in_enabled
                            and self._on_barge_in
                            and prob >= 0.76
                            and rms >= max(0.055, noise_rms * 5.0)
                        ):
                            barge_blocks += 1
                            if barge_blocks >= 4:
                                barge_blocks = 0
                                try:
                                    self._on_barge_in()
                                except Exception:
                                    pass
                                echo_cooldown_until = 0.0
                                if vad:
                                    vad.reset()
                                continue
                        else:
                            barge_blocks = 0
                        echo_cooldown_until = time.monotonic() + 0.45
                        speech_frames.clear()
                        speaking_active = False
                        pre_roll.clear()
                        self._emit_activity("listening", 0.0, 0.0)
                        continue

                    if time.monotonic() < echo_cooldown_until:
                        pre_roll.clear()
                        continue

                    if warmup_blocks > 0:
                        noise_rms = 0.72 * noise_rms + 0.28 * rms
                        warmup_blocks -= 1
                        pre_roll.append(chunk_16k)
                        continue

                    # Hybrid trigger: Neural Silero VAD + acoustic energy floor OR unmistakable SNR surge
                    neural_speech = vad is not None and prob >= vad_thresh and rms >= max(0.004, noise_rms * 1.35)
                    snr_fallback = rms >= max(0.065, noise_rms * 8.0) or (vad is None and rms >= max(0.015, noise_rms * 2.8))
                    is_speech = neural_speech or snr_fallback

                    vu = min(1.0, rms / 0.14)
                    if not speaking_active:
                        pre_roll.append(chunk_16k)
                        if is_speech:
                            speaking_active = True
                            silence_blocks = 0
                            peak_rms = rms
                            max_vad_prob = prob
                            speech_frames = list(pre_roll)
                            self._emit_activity("hearing", vu, prob, force=True)
                        else:
                            noise_rms = 0.96 * noise_rms + 0.04 * rms
                            self._emit_activity("listening", vu * 0.45, prob)
                    else:
                        speech_frames.append(chunk_16k)
                        if rms > peak_rms:
                            peak_rms = rms
                        if prob > max_vad_prob:
                            max_vad_prob = prob

                        keep_holding = (
                            (vad is not None and prob >= max(0.24, vad_thresh * 0.58) and rms >= max(0.003, noise_rms * 1.15))
                            or rms >= max(0.015, noise_rms * 2.1)
                        )
                        if keep_holding:
                            silence_blocks = 0
                        else:
                            silence_blocks += 1
                        self._emit_activity("hearing", vu, prob)

                        # End phrase after ~768ms quiet tail (24 blocks) or 14s max utterance (keeps natural pauses intact)
                        if silence_blocks >= 24 or len(speech_frames) >= 437:
                            frames_copy = speech_frames
                            speech_frames = []
                            speaking_active = False
                            silence_blocks = 0
                            pre_roll.clear()
                            if vad:
                                vad.reset()
                            if peak_rms >= max(0.007, noise_rms * 1.8) or max_vad_prob >= vad_thresh:
                                try:
                                    job_queue.put_nowait(frames_copy)
                                except queue.Full:
                                    pass
        except Exception:
            job_queue.put(None)
            worker.join(timeout=2.0)
            if hasattr(wm, "close"):
                try:
                    wm.close()
                except Exception:
                    pass
            if not self._stop_event.is_set():
                return False
            return True

        job_queue.put(None)
        worker.join(timeout=4.0)
        if hasattr(wm, "close"):
            try:
                wm.close()
            except Exception:
                pass
        return True

    def _run_sapi_powershell(self) -> None:
        self.engine_name = "windows_sapi"
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self._proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", PS_SPEECH_SCRIPT],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creation_flags,
            )
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                if self._stop_event.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ev = data.get("event")
                if ev == "ready":
                    self.status = "listening"
                    self._on_status("listening")
                elif ev == "no_mic":
                    self.status = "no_mic"
                    self._on_status("no_mic")
                    break
                elif ev == "speech":
                    text = str(data.get("text", "")).strip()
                    conf = float(data.get("confidence", 0.0))
                    if text and not self._is_speaking():
                        self._on_transcript(text, conf)
        except Exception:
            if not self._stop_event.is_set():
                self.status = "error"
                self._on_status("error")

    def _run(self) -> None:
        try:
            if not self._run_whisper_vad() and not self._stop_event.is_set():
                self._run_sapi_powershell()
        except Exception:
            if not self._stop_event.is_set():
                self.status = "error"
                self._on_status("error")
