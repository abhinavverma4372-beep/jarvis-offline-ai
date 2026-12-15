"""Real Windows desktop automation and live system telemetry."""

import ctypes
import datetime
import os
import subprocess
import tkinter as tk
import webbrowser
from typing import Any

import psutil
import pyautogui

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCREENSHOT_DIR = os.path.join(BASE_DIR, "screenshots")


def get_active_window_title() -> str:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return "Desktop"
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or "Desktop"
    except Exception:
        return "Windows Desktop"


def get_telemetry() -> dict[str, Any]:
    cpu = psutil.cpu_percent(interval=None)
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.splitdrive(BASE_DIR)[0] + "\\")
    bat = psutil.sensors_battery()
    return {
        "cpu_percent": round(cpu, 1),
        "ram_percent": round(vm.percent, 1),
        "ram_used_gb": round(vm.used / (1024**3), 1),
        "ram_total_gb": round(vm.total / (1024**3), 1),
        "disk_percent": round(disk.percent, 1),
        "battery_percent": round(bat.percent, 0) if bat else None,
        "battery_plugged": bool(bat.power_plugged) if bat else True,
        "active_window": get_active_window_title(),
        "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
    }


def open_target(target: str) -> str:
    t = target.lower().strip()
    urls = {
        "youtube shorts": "https://www.youtube.com/shorts",
        "shorts": "https://www.youtube.com/shorts",
        "youtube": "https://www.youtube.com",
        "github": "https://github.com",
        "instagram": "https://www.instagram.com/reels/",
        "reels": "https://www.instagram.com/reels/",
    }
    if t in urls:
        webbrowser.open(urls[t])
        return f"Opening {t.title()} in your browser."

    apps = {
        "notepad": ["notepad.exe"],
        "calculator": ["calc.exe"],
        "calc": ["calc.exe"],
        "explorer": ["explorer.exe"],
        "files": ["explorer.exe"],
        "terminal": ["cmd.exe"],
        "cmd": ["cmd.exe"],
        "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
        "vs code": ["code"],
        "vscode": ["code"],
    }
    if t in apps:
        try:
            subprocess.Popen(apps[t], shell=True)
            return f"Launching {t.title()}."
        except Exception as exc:
            return f"Unable to launch {t}: {exc}"

    return f"Unknown application target '{target}'."


def take_screenshot() -> str:
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    name = f"jarvis_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
    path = os.path.join(SCREENSHOT_DIR, name)
    img = pyautogui.screenshot()
    img.save(path)
    return path


def media_action(action: str) -> str:
    mapping = {
        "volume_up": ("volumeup", "Increasing system volume."),
        "volume_down": ("volumedown", "Decreasing system volume."),
        "mute": ("volumemute", "Toggling audio mute."),
        "play_pause": ("playpause", "Toggling media playback."),
        "next_track": ("nexttrack", "Skipping to next track."),
        "prev_track": ("prevtrack", "Returning to previous track."),
    }
    key, msg = mapping.get(action, ("", "Unknown media key."))
    if key:
        pyautogui.press(key)
    return msg


def minimize_all() -> str:
    pyautogui.hotkey("win", "d")
    return "Minimized all open windows to desktop."


def read_clipboard() -> str:
    try:
        root = tk.Tk()
        root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return text.strip()
    except Exception:
        return ""
