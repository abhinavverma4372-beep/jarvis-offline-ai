"""100% Offline Windows System.Speech Recognition listener."""

import json
import subprocess
import threading
from typing import Callable, Optional


PS_SPEECH_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$ErrorActionPreference = 'Stop'
try {
    $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
    $rec.SetInputToDefaultAudioDevice()
} catch {
    Write-Output '{"event":"no_mic","error":"No default microphone detected"}'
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

Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -Action {
    $res = $Event.SourceEventArgs.Result
    if ($res.Confidence -ge 0.40) {
        $obj = @{
            event = "speech"
            text = $res.Text
            confidence = [Math]::Round($res.Confidence, 2)
            grammar = $res.Grammar.Name
        } | ConvertTo-Json -Compress
        Write-Output $obj
    }
} | Out-Null

Write-Output '{"event":"ready"}'
$rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)

while ($true) {
    Start-Sleep -Milliseconds 300
}
"""


class OfflineVoiceListener:
    """Streams offline Windows speech recognition events via PowerShell System.Speech."""

    def __init__(
        self,
        on_transcript: Callable[[str, float], None],
        on_status: Callable[[str], None],
    ) -> None:
        self._on_transcript = on_transcript
        self._on_status = on_status
        self.status = "off"  # "off" | "listening" | "no_mic" | "error"
        self._proc: Optional[subprocess.Popen[str]] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> str:
        if self._proc and self._proc.poll() is None:
            return self.status
        self.status = "starting"
        self._on_status("starting")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self.status

    def stop(self) -> str:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None
        self.status = "off"
        self._on_status("off")
        return self.status

    def _run(self) -> None:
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
                    if text:
                        self._on_transcript(text, conf)
        except Exception:
            self.status = "error"
            self._on_status("error")
        finally:
            if self.status == "listening":
                self.status = "off"
                self._on_status("off")
