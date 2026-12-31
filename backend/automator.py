"""Real Windows desktop automation and live system telemetry."""

import ctypes
import datetime
import json
import os
import re
import subprocess
import tkinter as tk
import urllib.parse
import urllib.request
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


_GPU_CACHE: dict[str, Any] = {"ts": 0.0, "data": {}}


def get_gpu_telemetry() -> dict[str, Any]:
    """Query local NVIDIA GPU telemetry via nvidia-smi with a 4s cache."""
    import time

    now = time.monotonic()
    if now - float(_GPU_CACHE["ts"]) < 4.0 and _GPU_CACHE["data"]:
        return dict(_GPU_CACHE["data"])
    out: dict[str, Any] = {"gpu_name": "", "gpu_percent": None, "gpu_mem_used_mb": None, "gpu_mem_total_mb": None, "gpu_temp_c": None}
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2.0,
            creationflags=flags,
        )
        line = (res.stdout or "").strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5:
            out = {
                "gpu_name": parts[0],
                "gpu_percent": float(parts[1]),
                "gpu_mem_used_mb": float(parts[2]),
                "gpu_mem_total_mb": float(parts[3]),
                "gpu_temp_c": float(parts[4]),
            }
    except Exception:
        pass
    _GPU_CACHE["ts"] = now
    _GPU_CACHE["data"] = out
    return out


def get_telemetry() -> dict[str, Any]:
    cpu = psutil.cpu_percent(interval=None)
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.splitdrive(BASE_DIR)[0] + "\\")
    bat = psutil.sensors_battery()
    gpu = get_gpu_telemetry()
    secs_left = None
    time_str = ""
    if bat and bat.secsleft not in (None, psutil.POWER_TIME_UNKNOWN, psutil.POWER_TIME_UNLIMITED) and bat.secsleft > 0:
        secs_left = int(bat.secsleft)
        hrs, rem = divmod(secs_left // 60, 60)
        time_str = f"{hrs} hours and {rem} minutes" if hrs else f"{rem} minutes"
    return {
        "cpu_percent": round(cpu, 1),
        "ram_percent": round(vm.percent, 1),
        "ram_used_gb": round(vm.used / (1024**3), 1),
        "ram_total_gb": round(vm.total / (1024**3), 1),
        "disk_percent": round(disk.percent, 1),
        "battery_percent": round(bat.percent, 0) if bat else None,
        "battery_plugged": bool(bat.power_plugged) if bat else True,
        "battery_secs_left": secs_left,
        "battery_time_str": time_str,
        "active_window": get_active_window_title(),
        **gpu,
        "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
    }


def _scan_start_menu_apps() -> dict[str, str]:
    """Discover installed Windows Start Menu shortcuts (.lnk) for voice launching."""
    found: dict[str, str] = {}
    roots = [
        os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
    ]
    for root in roots:
        if not os.path.isdir(root):
            continue
        for cur, _, files in os.walk(root):
            for fn in files:
                if fn.lower().endswith(".lnk"):
                    name = os.path.splitext(fn)[0].lower().strip()
                    if name and name not in found:
                        found[name] = os.path.join(cur, fn)
    return found


def has_whatsapp_desktop() -> bool:
    """Return True when the native Windows WhatsApp Desktop app / protocol is installed."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"):
            return True
    except OSError:
        pass
    pkgs_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages")
    if os.path.isdir(pkgs_dir):
        try:
            for entry in os.listdir(pkgs_dir):
                if "whatsappdesktop" in entry.lower():
                    return True
        except OSError:
            pass
    return False


def open_whatsapp_desktop(phone: str = "", message: str = "") -> bool:
    """Launch the installed WhatsApp Desktop Windows app (optionally pre-filling chat & message)."""
    if not has_whatsapp_desktop():
        return False
    wa_num = re.sub(r"[^\d]", "", phone or "")
    msg = (message or "").strip()
    if wa_num:
        query = f"phone={wa_num}"
        if msg:
            query += f"&text={urllib.parse.quote(msg)}"
        uri = f"whatsapp://send?{query}"
    else:
        uri = "whatsapp:"
    try:
        os.startfile(uri)
        return True
    except Exception:
        return False


def open_target(target: str) -> str:
    clean_raw = target.strip(" \t\r\n.,!?;:")
    t = re.sub(r"\b(?:please|the|app|website|site)\b", " ", clean_raw.lower()).strip(" \t\r\n.,!?;:")
    t = re.sub(r"\s+", " ", t)
    wa_target = re.sub(r"\s+(?:on|in)\s+(?:my\s+)?(?:laptop|pc|computer|desktop)$", "", t).strip()
    if wa_target in ("whatsapp", "whats app", "whatsapp desktop") and open_whatsapp_desktop():
        return "Launching WhatsApp Desktop app."
    urls = {
        "youtube shorts": "https://www.youtube.com/shorts",
        "shorts": "https://www.youtube.com/shorts",
        "youtube music": "https://music.youtube.com",
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "google drive": "https://drive.google.com",
        "drive": "https://drive.google.com",
        "google calendar": "https://calendar.google.com",
        "calendar": "https://calendar.google.com",
        "github": "https://github.com",
        "chatgpt": "https://chatgpt.com",
        "claude": "https://claude.ai",
        "instagram": "https://www.instagram.com/reels/",
        "reels": "https://www.instagram.com/reels/",
        "whatsapp": "https://web.whatsapp.com",
        "facebook": "https://www.facebook.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "reddit": "https://www.reddit.com",
        "linkedin": "https://www.linkedin.com",
        "netflix": "https://www.netflix.com",
        "prime video": "https://www.primevideo.com",
        "jiohotstar": "https://www.hotstar.com",
        "hotstar": "https://www.hotstar.com",
        "amazon": "https://www.amazon.in",
        "flipkart": "https://www.flipkart.com",
        "spotify": "https://open.spotify.com",
        "wikipedia": "https://www.wikipedia.org",
    }
    if t in urls:
        webbrowser.open(urls[t])
        return f"Opening {t.title()}."

    if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", t):
        webbrowser.open(f"https://{t}")
        return f"Opening {t}."

    apps = {
        "notepad": ["notepad.exe"],
        "calculator": ["calc.exe"],
        "calc": ["calc.exe"],
        "paint": ["mspaint.exe"],
        "explorer": ["explorer.exe"],
        "file explorer": ["explorer.exe"],
        "files": ["explorer.exe"],
        "terminal": ["wt.exe"],
        "cmd": ["cmd.exe"],
        "powershell": ["powershell.exe"],
        "task manager": ["taskmgr.exe"],
        "settings": ["ms-settings:"],
        "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
        "edge": ["msedge.exe"],
        "microsoft edge": ["msedge.exe"],
        "vs code": ["code"],
        "vscode": ["code"],
        "word": ["winword.exe"],
        "excel": ["excel.exe"],
        "powerpoint": ["powerpnt.exe"],
        "blender": ["blender"],
        "vlc": ["vlc"],
    }
    if t in apps:
        try:
            if apps[t][0].endswith(":"):
                os.startfile(apps[t][0])
            else:
                subprocess.Popen(apps[t], shell=True)
            return f"Launching {t.title()}."
        except Exception as exc:
            return f"Unable to launch {t}: {exc}"

    # Fuzzy match Start Menu installed shortcuts (.lnk)
    import difflib
    shortcuts = _scan_start_menu_apps()
    if t in shortcuts:
        os.startfile(shortcuts[t])
        return f"Launching {t.title()}."
    for s_name, s_path in shortcuts.items():
        if t in s_name:
            os.startfile(s_path)
            return f"Launching {s_name.title()}."
    close = difflib.get_close_matches(t, list(shortcuts.keys()), n=1, cutoff=0.68)
    if close:
        os.startfile(shortcuts[close[0]])
        return f"Launching {close[0].title()}."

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


def organize_folder_with_undo(folder_name: str = "downloads") -> tuple[str, list[tuple[str, str]]]:
    """Safely organize files in Downloads or Desktop and return (summary, [(new_path, old_path), ...])."""
    home = os.path.expanduser("~")
    target = os.path.join(home, "Desktop" if "desk" in folder_name.lower() else "Downloads")
    if not os.path.isdir(target):
        return f"Folder '{target}' not found.", []

    categories = {
        "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
        "Documents": {".pdf", ".docx", ".doc", ".txt", ".xlsx", ".csv", ".pptx", ".md"},
        "Videos": {".mp4", ".mov", ".mkv", ".avi", ".webm"},
        "Audio": {".mp3", ".wav", ".m4a", ".flac"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Installers": {".exe", ".msi"},
    }
    moves: list[tuple[str, str]] = []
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
            moves.append((dest_path, entry.path))
        except Exception:
            pass
    label = os.path.basename(target)
    msg = f"Organized {len(moves)} files into category folders inside {label}." if moves else f"Your {label} folder is already clean."
    return msg, moves


def organize_folder(folder_name: str = "downloads") -> str:
    msg, _ = organize_folder_with_undo(folder_name)
    return msg


def undo_file_moves(moves: list[tuple[str, str]]) -> int:
    restored = 0
    for new_path, old_path in reversed(moves):
        try:
            if os.path.exists(new_path) and not os.path.exists(old_path):
                os.replace(new_path, old_path)
                restored += 1
        except Exception:
            pass
    return restored


def open_route(destination: str, origin: str = "") -> str:
    dest_q = urllib.parse.quote(destination.strip())
    if origin.strip():
        orig_q = urllib.parse.quote(origin.strip())
        url = f"https://www.google.com/maps/dir/{orig_q}/{dest_q}"
        webbrowser.open(url)
        return f"Opening Maps route from {origin.strip().title()} to {destination.strip().title()}."
    url = f"https://www.google.com/maps/dir/?api=1&destination={dest_q}"
    webbrowser.open(url)
    return f"Opening Maps directions to {destination.strip().title()}."


def web_search(query: str, engine: str = "google") -> str:
    q = urllib.parse.quote(query.strip())
    if engine == "amazon":
        webbrowser.open(f"https://www.amazon.in/s?k={q}")
        return f"Searching Amazon for {query.strip()}."
    if engine == "books":
        webbrowser.open(f"https://www.google.com/search?tbm=bks&q={q}")
        return f"Searching Google Books for {query.strip()}."
    if engine == "youtube":
        webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
        return f"Searching YouTube for {query.strip()}."
    webbrowser.open(f"https://www.google.com/search?q={q}")
    return f"Searching Google for {query.strip()}."


def play_music(query: str = "") -> str:
    clean = query.strip()
    if clean:
        webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(clean)}")
        return f"Opening YouTube to play {clean}."
    webbrowser.open("https://music.youtube.com")
    return "Opening YouTube Music."


def fetch_youtube_stats(handle: str = "@jarvis_ai_spark") -> dict[str, Any]:
    h = handle.strip()
    if not h.startswith("@") and not h.startswith("http"):
        h = "@" + h
    url = h if h.startswith("http") else f"https://www.youtube.com/{h}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        subs_m = re.search(r'"subscriberCountText":\{"simpleText":"([^"]+)"\}', raw) or re.search(r'([\d.,]+[KMB]?\s+subscribers)', raw, re.I)
        vids_m = re.search(r'"videosCountText":\{"runs":\[\{"text":"([^"]+)"\}', raw) or re.search(r'([\d,]+\s+videos)', raw, re.I)
        name_m = re.search(r'<title>([^<]+)</title>', raw)
        subs = subs_m.group(1) if subs_m else "unavailable"
        vids = vids_m.group(1) if vids_m else "unavailable"
        title = name_m.group(1).replace(" - YouTube", "").strip() if name_m else h
        return {"ok": True, "channel": title, "subscribers": subs, "videos": vids}
    except Exception as exc:
        return {"ok": False, "channel": h, "error": str(exc)}


def lock_workstation() -> str:
    try:
        ctypes.windll.user32.LockWorkStation()
        return "Workstation locked."
    except Exception as exc:
        return f"Unable to lock workstation: {exc}"


def schedule_power(action: str = "shutdown", delay_sec: int = 15) -> str:
    flag = "/r" if action == "restart" else "/s"
    try:
        subprocess.run(["shutdown", flag, "/t", str(max(5, delay_sec))], capture_output=True)
        return f"PC {action} scheduled in {delay_sec} seconds. Say 'Cancel shutdown' or 'Undo' to abort."
    except Exception as exc:
        return f"Could not schedule {action}: {exc}"


def abort_power() -> str:
    try:
        subprocess.run(["shutdown", "/a"], capture_output=True)
        return "Cancelled scheduled PC shutdown or restart."
    except Exception:
        return "No active shutdown timer to cancel."


def open_workspace_bundle(ws: dict[str, Any]) -> tuple[str, list[int]]:
    pids: list[int] = []
    launched = 0
    for app in ws.get("apps", []):
        try:
            p = subprocess.Popen([app], shell=False)
            pids.append(p.pid)
            launched += 1
        except Exception:
            try:
                subprocess.Popen([app], shell=True)
                launched += 1
            except Exception:
                pass
    for path in ws.get("paths", []):
        try:
            subprocess.Popen(["code", path], shell=True)
            launched += 1
        except Exception:
            pass
    if ws.get("path"):
        try:
            subprocess.Popen([ws.get("app", "code"), ws["path"]], shell=True)
            launched += 1
        except Exception:
            pass
    for url in ws.get("urls", []):
        try:
            webbrowser.open(url)
            launched += 1
        except Exception:
            pass
    return f"Launched workspace ({launched} items opened). Say 'Undo' to close launched apps.", pids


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
