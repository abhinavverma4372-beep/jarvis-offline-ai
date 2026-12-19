"""Thread-safe offline Windows SAPI5 / OneCore text-to-speech engine (British Male George primary)."""

import queue
import re
import threading
import winreg
from typing import Any, Callable, Optional


def _enumerate_windows_voice_tokens() -> list[tuple[str, str]]:
    """Return (display_name, full_registry_path) from OneCore and classic SAPI5 hives."""
    found: list[tuple[str, str]] = []
    seen_names: set[str] = set()
    for sub_path in (
        r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens",
        r"SOFTWARE\Microsoft\Speech\Voices\Tokens",
    ):
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub_path)
        except OSError:
            continue
        idx = 0
        while True:
            try:
                token_name = winreg.EnumKey(key, idx)
                idx += 1
                sub_key = winreg.OpenKey(key, token_name)
                try:
                    desc = str(winreg.QueryValueEx(sub_key, "")[0]).strip()
                except OSError:
                    desc = token_name
                finally:
                    winreg.CloseKey(sub_key)
                if desc and desc.lower() not in seen_names:
                    seen_names.add(desc.lower())
                    found.append((desc, f"HKEY_LOCAL_MACHINE\\{sub_path}\\{token_name}"))
            except OSError:
                break
        winreg.CloseKey(key)
    return found


def _clean_for_speech(text: str) -> str:
    """Strip markdown formatting and code blocks so spoken replies sound natural."""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"[*`#_~>]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class OfflineSpeaker:
    """Queued COM SAPI.SpVoice speaker (speaks reliably on every utterance without pyttsx3 hangs)."""

    def __init__(self, on_state: Optional[Callable[[bool], None]] = None) -> None:
        self._queue: queue.Queue[Optional[tuple[str, Any]]] = queue.Queue()
        self._on_state = on_state
        self._abort_event = threading.Event()
        self.muted = False
        self.speaking = False
        self.rate = 178
        self.voice_name = ""
        self.available_voices: list[str] = []
        self._tokens = _enumerate_windows_voice_tokens()
        self.available_voices = [desc for desc, _ in self._tokens]
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def speak(self, text: str) -> None:
        clean = _clean_for_speech(text)
        if self.muted or not clean:
            return
        self._abort_event.clear()
        self._queue.put(("say", clean))

    def stop_speaking(self) -> None:
        """Immediately purge queued utterances and interrupt active speech."""
        self._abort_event.set()
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    def configure(self, voice_name: Optional[str] = None, rate: Optional[int] = None) -> None:
        if voice_name is not None:
            self.voice_name = voice_name.strip()
        if rate is not None:
            self.rate = max(120, min(240, int(rate)))
        self._queue.put(("config", (self.voice_name, self.rate)))

    def _set_speaking(self, state: bool) -> None:
        self.speaking = state
        if self._on_state:
            try:
                self._on_state(state)
            except Exception:
                pass

    @staticmethod
    def _wpm_to_sapi_rate(wpm: int) -> int:
        # SAPI.SpVoice Rate ranges -10..10 (0 is ~175 wpm)
        return max(-4, min(6, int(round((wpm - 175) / 16.0))))

    def _pick_token_path(self, hint: str) -> Optional[str]:
        if hint:
            low = hint.lower()
            for desc, path in self._tokens:
                if low in desc.lower():
                    return path
        for pref in ("george", "ryan", "david", "daniel", "hazel", "zira"):
            for desc, path in self._tokens:
                if pref in desc.lower():
                    return path
        return self._tokens[0][1] if self._tokens else None

    def _apply_voice(self, sp_voice: Any, win32_client: Any, hint: str, wpm: int) -> None:
        sp_voice.Rate = self._wpm_to_sapi_rate(wpm)
        sp_voice.Volume = 98
        reg_path = self._pick_token_path(hint)
        if reg_path:
            try:
                tok = win32_client.Dispatch("SAPI.SpObjectToken")
                tok.SetId(reg_path)
                sp_voice.Voice = tok
                self.voice_name = str(tok.GetDescription())
                return
            except Exception:
                pass
        try:
            self.voice_name = str(sp_voice.Voice.GetDescription())
        except Exception:
            pass

    def _worker(self) -> None:
        sp_voice = None
        win32_client = None
        pythoncom = None
        try:
            import pythoncom as _pythoncom  # type: ignore
            import win32com.client as _win32_client  # type: ignore

            pythoncom = _pythoncom
            win32_client = _win32_client
            pythoncom.CoInitialize()
            sp_voice = win32_client.Dispatch("SAPI.SpVoice")
            self._apply_voice(sp_voice, win32_client, self.voice_name, self.rate)
        except Exception:
            sp_voice = None

        try:
            while True:
                item = self._queue.get()
                if item is None:
                    break
                kind, payload = item
                if kind == "config" and sp_voice is not None and win32_client is not None:
                    v_hint, r_val = payload
                    self._apply_voice(sp_voice, win32_client, v_hint, r_val)
                    continue
                if self.muted or sp_voice is None or kind != "say":
                    continue
                self._abort_event.clear()
                self._set_speaking(True)
                try:
                    # SVSFlagsAsync = 1; WaitUntilDone(120ms) allows clean panic stop without hanging
                    sp_voice.Speak(payload, 1)
                    while not sp_voice.WaitUntilDone(120):
                        if self._abort_event.is_set() or self.muted:
                            try:
                                sp_voice.Speak("", 3)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
                            except Exception:
                                pass
                            break
                except Exception:
                    try:
                        sp_voice = win32_client.Dispatch("SAPI.SpVoice")
                        self._apply_voice(sp_voice, win32_client, self.voice_name, self.rate)
                        sp_voice.Speak(payload, 0)
                    except Exception:
                        pass
                finally:
                    self._set_speaking(False)
        finally:
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
