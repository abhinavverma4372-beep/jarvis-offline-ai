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


def tile_window(direction: str) -> str:
    """Split-screen / tile active window or switch virtual desktops."""
    d = direction.lower().strip()
    if d == "left":
        pyautogui.hotkey("win", "left")
        return "Snapped active window to the left half."
    if d == "right":
        pyautogui.hotkey("win", "right")
        return "Snapped active window to the right half."
    if d == "maximize":
        pyautogui.hotkey("win", "up")
        return "Maximized the active window."
    if d == "minimize":
        pyautogui.hotkey("win", "down")
        return "Restored or minimized the active window."
    if d == "desktop_left":
        pyautogui.hotkey("ctrl", "win", "left")
        return "Switched to previous virtual desktop."
    if d == "desktop_right":
        pyautogui.hotkey("ctrl", "win", "right")
        return "Switched to next virtual desktop."
    if d == "switch":
        pyautogui.hotkey("alt", "tab")
        return "Switched to the next open window."
    if d == "close":
        pyautogui.hotkey("alt", "f4")
        return "Closed the active window."
    return f"Unknown window command '{direction}'."


def set_brightness(level: int | None = None, delta: int = 0) -> str:
    """Adjust Windows display brightness via WMI (works offline on laptops/supported displays)."""
    lvl = max(5, min(100, level)) if level is not None else None
    ps = (
        f"$cur = (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness; "
        f"$target = if ({'true' if lvl is not None else 'false'}) {{ {lvl or 50} }} else {{ [Math]::Max(5, [Math]::Min(100, $cur + ({delta}))) }}; "
        f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, $target); "
        f"Write-Output $target"
    )
    try:
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=creation_flags,
        )
        out = proc.stdout.strip().splitlines()
        if proc.returncode == 0 and out:
            return f"Display brightness set to {out[-1]} percent."
    except Exception:
        pass
    return "Could not change display brightness on this monitor."


def organize_folder(folder_name: str = "downloads") -> str:
    """Safely organize files in Downloads or Desktop into clean category subfolders."""
    home = os.path.expanduser("~")
    target = os.path.join(home, "Desktop" if "desk" in folder_name.lower() else "Downloads")
    if not os.path.isdir(target):
        return f"Folder '{target}' not found."

    categories = {
        "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
        "Documents": {".pdf", ".docx", ".doc", ".txt", ".xlsx", ".csv", ".pptx", ".md"},
        "Videos": {".mp4", ".mov", ".mkv", ".avi", ".webm"},
        "Audio": {".mp3", ".wav", ".m4a", ".flac"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Installers": {".exe", ".msi"},
    }
    moved = 0
    for entry in os.scandir(target):
        if not entry.is_file():
            continue
        ext = os.path.splitext(entry.name)[1].lower()
        dest_cat = next((cat for cat, exts in categories.items() if ext in exts), None)
        if not dest_cat:
            continue
        dest_dir = os.path.join(target, dest_cat)
        os.makedirs(dest_dir, exist_ok=True)
        dest_path = os.path.join(dest_dir, entry.name)
        if os.path.exists(dest_path):
            stem, suffix = os.path.splitext(entry.name)
            dest_path = os.path.join(dest_dir, f"{stem}_{datetime.datetime.now().strftime('%H%M%S')}{suffix}")
        try:
            os.replace(entry.path, dest_path)
            moved += 1
        except Exception:
            pass
    label = os.path.basename(target)
    return f"Organized {moved} files into category folders inside {label}." if moved else f"Your {label} folder is already clean."


def find_files(query: str, max_results: int = 5) -> str:
    """Quickly search local Desktop, Documents, and Downloads for files matching query."""
    q = query.strip().lower()
    if not q:
        return "Specify a filename to search for."
    home = os.path.expanduser("~")
    roots = [os.path.join(home, d) for d in ("Desktop", "Documents", "Downloads")]
    hits: list[str] = []
    for root_dir in roots:
        if not os.path.isdir(root_dir):
            continue
        for cur, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
            for fn in files:
                if q in fn.lower():
                    hits.append(os.path.join(cur, fn))
                    if len(hits) >= max_results:
                        break
            if len(hits) >= max_results:
                break
        if len(hits) >= max_results:
            break
    if not hits:
        return f"No local files matching '{query}' found in Desktop, Documents, or Downloads."
    return f"Found {len(hits)} match(es): " + "; ".join(os.path.basename(h) for h in hits)


def read_clipboard() -> str:
    try:
        root = tk.Tk()
        root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return text.strip()
    except Exception:
        return ""
