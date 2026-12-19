"""100% Offline Continuous Microphone Listener (faster-whisper + VAD primary, Windows System.Speech fallback)."""

from collections import deque
import json
import subprocess
import threading
import time
from typing import Callable, Optional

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
}


class OfflineVoiceListener:
    """Streams offline microphone transcripts using cached faster-whisper (+ VAD) or fixed Windows System.Speech."""

    def __init__(
        self,
        on_transcript: Callable[[str, float], None],
        on_status: Callable[[str], None],
        is_speaking: Optional[Callable[[], bool]] = None,
    ) -> None:
        self._on_transcript = on_transcript
        self._on_status = on_status
        self._is_speaking = is_speaking or (lambda: False)
        self.status = "off"  # "off" | "starting" | "listening" | "no_mic" | "error"
        self.engine_name = "none"
        self._proc: Optional[subprocess.Popen[str]] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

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
        self.status = "off"
        self._on_status("off")
        return self.status

    @staticmethod
    def _load_whisper_model():
        from faster_whisper import WhisperModel

        for size in ("base", "small", "small.en", "tiny", "tiny.en"):
            try:
                return WhisperModel(size, device="cpu", compute_type="int8", local_files_only=True), size
            except Exception:
                continue
        return None, ""

    @staticmethod
    def _resample_16k(chunk, src_rate: int):
        import numpy as np

        if src_rate == 16000 or len(chunk) == 0:
            return chunk
        n_out = max(1, int(round(len(chunk) * 16000.0 / src_rate)))
        x_old = np.linspace(0.0, 1.0, len(chunk), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        return np.interp(x_new, x_old, chunk).astype(np.float32)

    def _run_whisper_vad(self) -> bool:
        """Listen continuously via sounddevice + RMS VAD and transcribe offline with local faster-whisper."""
        try:
            import numpy as np
            import sounddevice as sd

            wm, size = self._load_whisper_model()
            if wm is None:
                return False
        except Exception:
            return False

        # Pick working input device & sample rate
        try:
            dev_info = sd.query_devices(kind="input")
            default_sr = int(float(dev_info.get("default_samplerate") or 16000))
        except Exception:
            self.status = "no_mic"
            self._on_status("no_mic")
            return True

        sample_rate = 16000
        try:
            sd.check_input_settings(samplerate=16000, channels=1, dtype="float32")
        except Exception:
            sample_rate = default_sr

        blocksize = max(512, int(sample_rate * 0.032))  # ~32ms blocks
        self.engine_name = f"faster_whisper:{size}"
        self.status = "listening"
        self._on_status("listening")

        pre_roll: deque[np.ndarray] = deque(maxlen=10)
        speech_frames: list[np.ndarray] = []
        speaking_active = False
        silence_blocks = 0
        noise_rms = 0.008
        warmup_blocks = 16
        echo_cooldown_until = 0.0
        peak_rms = 0.0

        def _transcribe_buffer(frames: list[np.ndarray]) -> None:
            audio = np.concatenate(frames)
            audio = self._resample_16k(audio, sample_rate)
            if len(audio) < 6400:  # < 0.40s click/noise
                return
            segs, _ = wm.transcribe(
                audio,
                language="en",
                beam_size=1,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 380, "speech_pad_ms": 200},
                condition_on_previous_text=False,
                initial_prompt="Hey Jarvis, Jarvis, open YouTube, open WhatsApp, unlock my phone, call my sister, alarm lagao.",
            )
            txt = " ".join(s.text.strip() for s in segs).strip()
            low = txt.lower().strip()
            if not txt or len(low) < 2 or low in _HALLUCINATIONS:
                return
            self._on_transcript(txt, 0.92)

        try:
            with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32", blocksize=blocksize) as stream:
                while not self._stop_event.is_set():
                    data, _ = stream.read(blocksize)
                    chunk = data[:, 0].copy()

                    if self._is_speaking():
                        echo_cooldown_until = time.monotonic() + 0.75
                        speech_frames.clear()
                        speaking_active = False
                        pre_roll.clear()
                        continue
                    if time.monotonic() < echo_cooldown_until:
                        pre_roll.clear()
                        continue

                    rms = float(np.sqrt(np.mean(chunk * chunk) + 1e-10))
                    if warmup_blocks > 0:
                        noise_rms = 0.7 * noise_rms + 0.3 * rms
                        warmup_blocks -= 1
                        pre_roll.append(chunk)
                        continue

                    thresh = max(0.015, noise_rms * 2.8)
                    if not speaking_active:
                        pre_roll.append(chunk)
                        if rms >= thresh:
                            speaking_active = True
                            silence_blocks = 0
                            peak_rms = rms
                            speech_frames = list(pre_roll)
                        else:
                            noise_rms = 0.96 * noise_rms + 0.04 * rms
                    else:
                        speech_frames.append(chunk)
                        if rms > peak_rms:
                            peak_rms = rms
                        if rms < thresh * 0.75:
                            silence_blocks += 1
                        else:
                            silence_blocks = 0

                        # Stop phrase after ~0.70s trailing silence or 10s max clip
                        if silence_blocks >= 22 or len(speech_frames) >= 312:
                            frames_copy = speech_frames
                            speech_frames = []
                            speaking_active = False
                            silence_blocks = 0
                            pre_roll.clear()
                            if peak_rms >= max(0.018, noise_rms * 3.0):
                                _transcribe_buffer(frames_copy)
        except Exception:
            if not self._stop_event.is_set():
                return False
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
