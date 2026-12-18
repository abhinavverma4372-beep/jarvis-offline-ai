"""100% Offline Android Phone Controller via ADB (USB & Wireless Debugging)."""

from __future__ import annotations

import datetime
import difflib
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
from typing import Any, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "phone_config.json")
SCREENSHOT_DIR = os.path.join(BASE_DIR, "screenshots")

# Popular Android apps & common offline STT / speech variations (e.g. "geo word star" -> JioHotstar)
APP_ALIASES: dict[str, list[str]] = {
    "jiohotstar": ["in.startv.hotstar", "com.jio.media.ondemand"],
    "jio hotstar": ["in.startv.hotstar", "com.jio.media.ondemand"],
    "geo word star": ["in.startv.hotstar", "com.jio.media.ondemand"],
    "geo hotstar": ["in.startv.hotstar", "com.jio.media.ondemand"],
    "jio star": ["in.startv.hotstar", "com.jio.media.ondemand"],
    "hotstar": ["in.startv.hotstar"],
    "disney hotstar": ["in.startv.hotstar"],
    "youtube": ["com.google.android.youtube"],
    "youtube shorts": ["com.google.android.youtube"],
    "youtube music": ["com.google.android.apps.youtube.music"],
    "whatsapp": ["com.whatsapp", "com.whatsapp.w4b"],
    "whats app": ["com.whatsapp"],
    "instagram": ["com.instagram.android"],
    "insta": ["com.instagram.android"],
    "spotify": ["com.spotify.music"],
    "chrome": ["com.android.chrome"],
    "google chrome": ["com.android.chrome"],
    "camera": ["com.android.camera", "com.android.camera2", "com.sec.android.app.camera", "com.oneplus.camera", "com.google.android.GoogleCamera"],
    "settings": ["com.android.settings"],
    "phone": ["com.google.android.dialer", "com.android.dialer", "com.samsung.android.dialer"],
    "dialer": ["com.google.android.dialer", "com.android.dialer", "com.samsung.android.dialer"],
    "messages": ["com.google.android.apps.messaging", "com.android.mms", "com.samsung.android.messaging"],
    "maps": ["com.google.android.apps.maps"],
    "google maps": ["com.google.android.apps.maps"],
    "gmail": ["com.google.android.gm"],
    "telegram": ["org.telegram.messenger"],
    "netflix": ["com.netflix.mediaclient"],
    "prime video": ["com.amazon.avod.thirdpartyclient"],
    "amazon": ["in.amazon.mShop.android.shopping", "com.amazon.mShop.android.shopping"],
    "flipkart": ["com.flipkart.android"],
    "snapchat": ["com.snapchat.android"],
    "facebook": ["com.facebook.katana"],
    "twitter": ["com.twitter.android"],
    "x": ["com.twitter.android"],
    "reddit": ["com.reddit.frontpage"],
    "paytm": ["net.one97.paytm"],
    "phonepe": ["com.phonepe.app"],
    "gpay": ["com.google.android.apps.nbu.paisa.user"],
    "google pay": ["com.google.android.apps.nbu.paisa.user"],
    "calculator": ["com.google.android.calculator", "com.android.calculator2", "com.sec.android.app.popupcalculator"],
    "clock": ["com.google.android.deskclock", "com.android.deskclock"],
    "photos": ["com.google.android.apps.photos"],
    "gallery": ["com.google.android.apps.photos", "com.sec.android.gallery3d", "com.miui.gallery"],
    "play store": ["com.android.vending"],
}


def find_adb() -> Optional[str]:
    """Locate adb.exe across PATH, WinGet PlatformTools, Android SDK, and workspace."""
    found = shutil.which("adb")
    if found:
        return found

    local_app = os.environ.get("LOCALAPPDATA", "")
    user_prof = os.environ.get("USERPROFILE", "")
    candidates = [
        os.path.join(BASE_DIR, "platform-tools", "adb.exe"),
        os.path.join(local_app, "Android", "Sdk", "platform-tools", "adb.exe"),
        os.path.join(local_app, "Microsoft", "WindowsApps", "adb.exe"),
        r"C:\platform-tools\adb.exe",
        os.path.join(user_prof, "platform-tools", "adb.exe"),
    ]
    if local_app:
        winget_glob = os.path.join(
            local_app,
            "Microsoft",
            "WinGet",
            "Packages",
            "Google.PlatformTools*",
            "platform-tools",
            "adb.exe",
        )
        candidates.extend(glob.glob(winget_glob))

    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


class PhoneController:
    """Controls a connected Android phone via ADB completely offline."""

    def __init__(self, config_path: str = CONFIG_PATH) -> None:
        self.config_path = config_path
        self._lock = threading.RLock()
        self._config = self._load_config()
        self._cached_packages: list[str] = []
        self._cached_packages_at = 0.0
        self._last_action = ""

    def _load_config(self) -> dict[str, Any]:
        default_cfg: dict[str, Any] = {
            "pin": "",
            "contacts": {
                "sister": "",
                "brother": "",
                "mom": "",
                "dad": "",
            },
            "wireless_address": "",
        }
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    default_cfg["pin"] = str(loaded.get("pin", "")).strip()
                    default_cfg["wireless_address"] = str(loaded.get("wireless_address", "")).strip()
                    contacts = loaded.get("contacts")
                    if isinstance(contacts, dict):
                        cleaned = {str(k).strip().lower(): str(v).strip() for k, v in contacts.items() if str(k).strip()}
                        default_cfg["contacts"].update(cleaned)
            except Exception:
                pass
        return default_cfg

    def _save_config(self) -> None:
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=2)
        except Exception:
            pass

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            pin = self._config.get("pin", "")
            return {
                "has_pin": bool(pin),
                "pin_length": len(pin),
                "contacts": dict(self._config.get("contacts", {})),
                "wireless_address": self._config.get("wireless_address", ""),
            }

    def update_config(
        self,
        pin: Optional[str] = None,
        contacts: Optional[dict[str, str]] = None,
        wireless_address: Optional[str] = None,
    ) -> dict[str, Any]:
        with self._lock:
            if pin is not None:
                self._config["pin"] = pin.strip()
            if contacts is not None:
                self._config["contacts"] = {
                    str(k).strip().lower(): str(v).strip()
                    for k, v in contacts.items()
                    if str(k).strip()
                }
            if wireless_address is not None:
                self._config["wireless_address"] = wireless_address.strip()
            self._save_config()
            return self.get_config()

    def _run_adb(self, args: list[str], serial: Optional[str] = None, timeout: float = 5.0) -> tuple[bool, str, str]:
        adb = find_adb()
        if not adb:
            return False, "", "ADB binary not found."
        cmd = [adb]
        if serial:
            cmd.extend(["-s", serial])
        cmd.extend(args)
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=creation_flags,
            )
            return proc.returncode == 0, proc.stdout.strip(), proc.stderr.strip()
        except subprocess.TimeoutExpired:
            return False, "", "ADB command timed out."
        except Exception as exc:
            return False, "", str(exc)

    def _list_devices(self) -> list[dict[str, str]]:
        ok, out, _ = self._run_adb(["devices", "-l"], timeout=3.0)
        if not ok or not out:
            return []
        devices: list[dict[str, str]] = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial = parts[0]
            state = parts[1]
            model = ""
            for token in parts[2:]:
                if token.startswith("model:"):
                    model = token.split(":", 1)[1].replace("_", " ")
                    break
            transport = "wifi" if ":" in serial else "usb"
            devices.append(
                {
                    "serial": serial,
                    "state": state,
                    "model": model or serial,
                    "transport": transport,
                }
            )
        return devices

    def _active_serial(self) -> tuple[Optional[str], Optional[str]]:
        if not find_adb():
            return None, "ADB (Android Platform Tools) is not installed on this PC."
        devices = self._list_devices()
        if not devices:
            return None, "No Android phone detected. Connect via USB Debugging or pair Wireless ADB in Settings."
        ready = [d for d in devices if d["state"] == "device"]
        if ready:
            return ready[0]["serial"], None
        first = devices[0]
        if first["state"] == "unauthorized":
            return None, "Phone connected, but USB Debugging authorization popup needs 'Allow' tapped on your phone screen."
        return None, f"Phone is currently '{first['state']}'. Reconnect USB or Wireless ADB."

    def _get_screen_size(self, serial: str) -> tuple[int, int]:
        ok, out, _ = self._run_adb(["shell", "wm", "size"], serial=serial, timeout=3.0)
        if ok and out:
            m = re.findall(r"(\d+)x(\d+)", out)
            if m:
                w, h = int(m[-1][0]), int(m[-1][1])
                if w >= 300 and h >= 400:
                    return w, h
        return 1080, 2400

    def _is_screen_on(self, serial: str) -> Optional[bool]:
        ok, out, _ = self._run_adb(["shell", "dumpsys", "power"], serial=serial, timeout=3.0)
        if not ok:
            return None
        for pattern in (r"Display Power:\s*state=(\w+)", r"mWakefulness=(\w+)"):
            m = re.search(pattern, out)
            if m:
                val = m.group(1).upper()
                return val in ("ON", "AWAKE")
        return None

    def _is_locked(self, serial: str) -> Optional[bool]:
        ok, out, _ = self._run_adb(["shell", "dumpsys", "window"], serial=serial, timeout=3.0)
        if not ok:
            return None
        m = re.search(r"mDreamingLockscreen=(true|false)", out)
        if m:
            return m.group(1) == "true"
        m2 = re.search(r"isStatusBarKeyguard=(true|false)", out)
        if m2:
            return m2.group(1) == "true"
        return None

    def _get_battery(self, serial: str) -> Optional[int]:
        ok, out, _ = self._run_adb(["shell", "dumpsys", "battery"], serial=serial, timeout=3.0)
        if not ok:
            return None
        m = re.search(r"level:\s*(\d+)", out)
        return int(m.group(1)) if m else None

    def status(self, detailed: bool = True) -> dict[str, Any]:
        adb_path = find_adb()
        if not adb_path:
            return {
                "adb_installed": False,
                "connected": False,
                "devices": [],
                "model": None,
                "transport": None,
                "battery_percent": None,
                "screen_on": None,
                "locked": None,
                "last_action": self._last_action,
            }

        devices = self._list_devices()
        ready = [d for d in devices if d["state"] == "device"]
        if not ready:
            return {
                "adb_installed": True,
                "connected": False,
                "devices": devices,
                "model": devices[0]["model"] if devices else None,
                "transport": devices[0]["transport"] if devices else None,
                "battery_percent": None,
                "screen_on": None,
                "locked": None,
                "last_action": self._last_action,
            }

        dev = ready[0]
        serial = dev["serial"]
        battery = self._get_battery(serial) if detailed else None
        screen_on = self._is_screen_on(serial) if detailed else None
        locked = self._is_locked(serial) if detailed else None
        return {
            "adb_installed": True,
            "connected": True,
            "devices": devices,
            "serial": serial,
            "model": dev["model"],
            "transport": dev["transport"],
            "battery_percent": battery,
            "screen_on": screen_on,
            "locked": locked,
            "last_action": self._last_action,
        }

    def connect_wireless(self, address: str, pairing_code: Optional[str] = None) -> tuple[bool, str]:
        addr = address.strip()
        if not addr:
            return False, "Enter a phone IP:port address (e.g. 192.168.1.50:5555)."
        if not find_adb():
            return False, "ADB is not installed on this PC."

        if pairing_code and pairing_code.strip():
            ok_pair, out_p, err_p = self._run_adb(["pair", addr, pairing_code.strip()], timeout=10.0)
            msg_p = (out_p or err_p).strip()
            if not ok_pair and "successfully paired" not in msg_p.lower():
                return False, f"ADB pairing failed: {msg_p or 'Check IP:port and 6-digit pairing code.'}"
            return True, f"Paired with {addr}. Now connect using your main Wireless Debugging port."

        ok, out, err = self._run_adb(["connect", addr], timeout=6.0)
        msg = (out or err).strip()
        if ok and ("connected to" in msg.lower() or "already connected" in msg.lower()):
            self.update_config(wireless_address=addr)
            self._last_action = f"Connected {addr}"
            return True, f"Phone connected wirelessly at {addr}."
        return False, f"Could not connect to {addr}: {msg or 'Verify Wireless Debugging is ON.'}"

    def unlock(self, pin_override: Optional[str] = None) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."

        w, h = self._get_screen_size(serial)
        screen_on = self._is_screen_on(serial)
        if screen_on is False or screen_on is None:
            self._run_adb(["shell", "input", "keyevent", "224"], serial=serial)  # KEYCODE_WAKEUP
            time.sleep(0.35)

        locked = self._is_locked(serial)
        if locked is False:
            self._last_action = "Phone already unlocked"
            return "Your phone is already unlocked."

        # Swipe up to open PIN/pattern prompt or dismiss swipe lock
        sx = w // 2
        self._run_adb(
            ["shell", "input", "swipe", str(sx), str(int(h * 0.80)), str(sx), str(int(h * 0.25)), "250"],
            serial=serial,
        )
        time.sleep(0.45)

        pin = (pin_override if pin_override is not None else self._config.get("pin", "")).strip()
        if pin:
            self._run_adb(["shell", "input", "text", pin], serial=serial)
            time.sleep(0.15)
            self._run_adb(["shell", "input", "keyevent", "66"], serial=serial)  # KEYCODE_ENTER
            time.sleep(0.45)
            still_locked = self._is_locked(serial)
            if still_locked is False or still_locked is None:
                self._last_action = "Unlocked phone"
                return "Phone unlocked."
            self._last_action = "Unlock attempted"
            return "Unlock sequence sent to your phone. Verify your PIN in Settings if it stayed locked."

        still_locked = self._is_locked(serial)
        if still_locked is False:
            self._last_action = "Unlocked phone"
            return "Phone unlocked."
        self._last_action = "Swiped lockscreen"
        return "Woke and swiped your phone lock screen. Add your PIN in J.A.R.V.I.S. Settings for full PIN unlock."

    def lock(self) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."
        self._run_adb(["shell", "input", "keyevent", "223"], serial=serial)  # KEYCODE_SLEEP
        self._last_action = "Locked phone"
        return "Phone screen locked."

    def _get_installed_packages(self, serial: str, force: bool = False) -> list[str]:
        now = time.monotonic()
        if not force and self._cached_packages and (now - self._cached_packages_at) < 45.0:
            return self._cached_packages
        ok, out, _ = self._run_adb(["shell", "pm", "list", "packages"], serial=serial, timeout=6.0)
        if ok and out:
            pkgs = [line.replace("package:", "").strip() for line in out.splitlines() if line.startswith("package:")]
            self._cached_packages = pkgs
            self._cached_packages_at = now
            return pkgs
        return self._cached_packages

    def list_user_apps(self) -> list[str]:
        serial, err = self._active_serial()
        if err or not serial:
            return []
        ok, out, _ = self._run_adb(["shell", "pm", "list", "packages", "-3"], serial=serial, timeout=5.0)
        if not ok or not out:
            return []
        return sorted([line.replace("package:", "").strip() for line in out.splitlines() if line.startswith("package:")])

    def _resolve_package(self, serial: str, spoken_name: str) -> tuple[Optional[str], str]:
        cleaned = re.sub(r"\b(in|on|my|the|phone|mobile|app|please|launch|open|start)\b", " ", spoken_name.lower())
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned:
            return None, ""

        installed = self._get_installed_packages(serial)
        installed_set = set(installed)

        # 1. Exact or fuzzy match against known alias dictionary
        alias_keys = list(APP_ALIASES.keys())
        matched_alias = cleaned if cleaned in APP_ALIASES else None
        if not matched_alias:
            close = difflib.get_close_matches(cleaned, alias_keys, n=1, cutoff=0.68)
            if close:
                matched_alias = close[0]
        if matched_alias:
            for pkg in APP_ALIASES[matched_alias]:
                if not installed_set or pkg in installed_set:
                    return pkg, matched_alias.title()

        # 2. Direct substring & fuzzy match against installed Android packages
        if installed:
            tokens = [t for t in cleaned.split() if len(t) >= 2]
            for pkg in installed:
                low_pkg = pkg.lower()
                if all(t in low_pkg for t in tokens):
                    return pkg, cleaned.title()
            # Match against package tail names
            tail_map = {pkg.split(".")[-1].lower(): pkg for pkg in installed}
            close_pkg = difflib.get_close_matches(cleaned.replace(" ", ""), list(tail_map.keys()), n=1, cutoff=0.62)
            if close_pkg:
                return tail_map[close_pkg[0]], cleaned.title()

        return None, cleaned.title()

    def open_app(self, spoken_name: str) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."

        # Ensure screen is awake before opening an app
        if self._is_screen_on(serial) is False:
            self._run_adb(["shell", "input", "keyevent", "224"], serial=serial)
            time.sleep(0.3)

        pkg, label = self._resolve_package(serial, spoken_name)
        if not pkg:
            return f"Could not find '{spoken_name}' installed on your phone."

        ok, out, err_out = self._run_adb(
            ["shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"],
            serial=serial,
            timeout=6.0,
        )
        if ok and "No activities found" not in out:
            self._last_action = f"Opened {label} on phone"
            return f"Opening {label} on your phone."

        # Fallback: query resolved launcher activity
        ok_res, out_res, _ = self._run_adb(
            ["shell", "cmd", "package", "resolve-activity", "--brief", pkg],
            serial=serial,
            timeout=4.0,
        )
        if ok_res and out_res:
            comp = out_res.splitlines()[-1].strip()
            if "/" in comp:
                ok_am, _, _ = self._run_adb(["shell", "am", "start", "-n", comp], serial=serial, timeout=5.0)
                if ok_am:
                    self._last_action = f"Opened {label} on phone"
                    return f"Opening {label} on your phone."

        return f"Unable to launch {label} ({pkg}): {err_out or out}"

    def _query_phone_contacts(self, serial: str) -> dict[str, str]:
        ok, out, _ = self._run_adb(
            ["shell", "content", "query", "--uri", "content://com.android.contacts/data/phones", "--projection", "display_name:data1"],
            serial=serial,
            timeout=5.0,
        )
        contacts: dict[str, str] = {}
        if not ok or not out:
            return contacts
        for line in out.splitlines():
            m_name = re.search(r"display_name=([^,]+)", line)
            m_num = re.search(r"data1=(.+)$", line)
            if m_name and m_num:
                name = m_name.group(1).strip().lower()
                num = re.sub(r"[^\d+]", "", m_num.group(1).strip())
                if name and len(num) >= 3 and name not in contacts:
                    contacts[name] = num
        return contacts

    def call_contact(self, spoken_target: str) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."

        cleaned = re.sub(r"\b(call|dial|ring|my|on|in|phone|mobile|please)\b", " ", spoken_target.lower())
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned:
            return "Please specify who you would like me to call on your phone."

        # 1. Direct digits
        digits = re.sub(r"[^\d+]", "", cleaned)
        number = digits if len(re.sub(r"\D", "", digits)) >= 3 else ""
        display = cleaned.title()

        # 2. Saved Jarvis phone contacts / relation aliases (sister, mom, dad, etc.)
        if not number:
            with self._lock:
                saved = dict(self._config.get("contacts", {}))
            if cleaned in saved and saved[cleaned]:
                number = re.sub(r"[^\d+]", "", saved[cleaned])
            else:
                close = difflib.get_close_matches(cleaned, [k for k, v in saved.items() if v], n=1, cutoff=0.72)
                if close:
                    number = re.sub(r"[^\d+]", "", saved[close[0]])
                    display = close[0].title()

        # 3. Live Android Contacts Provider lookup
        if not number:
            device_contacts = self._query_phone_contacts(serial)
            if cleaned in device_contacts:
                number = device_contacts[cleaned]
            elif device_contacts:
                for cname, cnum in device_contacts.items():
                    if cleaned in cname:
                        number = cnum
                        display = cname.title()
                        break
                if not number:
                    close_c = difflib.get_close_matches(cleaned, list(device_contacts.keys()), n=1, cutoff=0.62)
                    if close_c:
                        number = device_contacts[close_c[0]]
                        display = close_c[0].title()

        if not number:
            return (
                f"I couldn't find a phone number for '{display}'. "
                f"Add '{cleaned}' in J.A.R.V.I.S. Settings -> Phone Contacts or save them in your phone."
            )

        if self._is_screen_on(serial) is False:
            self._run_adb(["shell", "input", "keyevent", "224"], serial=serial)
            time.sleep(0.25)

        ok, out, err_out = self._run_adb(
            ["shell", "am", "start", "-a", "android.intent.action.CALL", "-d", f"tel:{number}"],
            serial=serial,
            timeout=5.0,
        )
        if not ok or "SecurityException" in (out + err_out):
            # Fallback to dial screen if shell lacks CALL_PHONE permission
            ok_dial, _, _ = self._run_adb(
                ["shell", "am", "start", "-a", "android.intent.action.DIAL", "-d", f"tel:{number}"],
                serial=serial,
                timeout=5.0,
            )
            if ok_dial:
                self._last_action = f"Dialing {display}"
                return f"Opening dialer for {display} on your phone."
            return f"Unable to place call to {display}: {err_out or out}"

        self._last_action = f"Calling {display}"
        return f"Calling {display} on your phone."

    def _resolve_contact_number(self, serial: Optional[str], spoken_target: str) -> tuple[str, str]:
        cleaned = re.sub(r"\b(my|on|in|phone|mobile|whatsapp|message|sms|text|to|please)\b", " ", spoken_target.lower())
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned:
            return "", ""
        digits = re.sub(r"[^\d+]", "", cleaned)
        if len(re.sub(r"\D", "", digits)) >= 5:
            return digits, cleaned.title()
        with self._lock:
            saved = dict(self._config.get("contacts", {}))
        if cleaned in saved and saved[cleaned]:
            return re.sub(r"[^\d+]", "", saved[cleaned]), cleaned.title()
        close = difflib.get_close_matches(cleaned, [k for k, v in saved.items() if v], n=1, cutoff=0.72)
        if close:
            return re.sub(r"[^\d+]", "", saved[close[0]]), close[0].title()
        if serial:
            device_contacts = self._query_phone_contacts(serial)
            if cleaned in device_contacts:
                return device_contacts[cleaned], cleaned.title()
            for cname, cnum in device_contacts.items():
                if cleaned in cname:
                    return cnum, cname.title()
        return "", cleaned.title()

    def send_whatsapp(self, recipient: str = "", message: str = "", force_desktop: bool = False) -> str:
        """Open a pre-filled WhatsApp message via installed Windows WhatsApp Desktop app (or connected Android phone)."""
        from . import automator

        serial, _ = self._active_serial()
        use_phone = bool(serial) and not force_desktop
        clean_recipient = recipient.strip()
        num, display = self._resolve_contact_number(serial if use_phone else None, clean_recipient) if clean_recipient else ("", "")

        # Prefer installed Windows WhatsApp Desktop whenever phone isn't used/connected or laptop is targeted
        if not use_phone and automator.has_whatsapp_desktop():
            if num:
                wa_num = re.sub(r"[^\d]", "", num)
                if automator.open_whatsapp_desktop(phone=wa_num, message=message):
                    self._last_action = f"WhatsApp Desktop -> {display}"
                    return f"Opened WhatsApp Desktop app for {display}."
            else:
                if automator.open_whatsapp_desktop():
                    self._last_action = "WhatsApp Desktop"
                    if clean_recipient:
                        return (
                            f"Opened WhatsApp Desktop app on your laptop. "
                            f"Add '{clean_recipient.lower()}' in Settings -> Phone Contacts to auto-fill messages."
                        )
                    return "Opened WhatsApp Desktop app on your laptop. Select a chat or say 'Send WhatsApp to <name> saying <message>'."

        if not num:
            return (
                f"Couldn't find a WhatsApp number for '{display or recipient}'. "
                f"Add '{clean_recipient.lower()}' in J.A.R.V.I.S. Settings -> Phone Contacts."
            )
        wa_num = re.sub(r"[^\d]", "", num)
        url = f"https://wa.me/{wa_num}?text={urllib.parse.quote(message.strip())}"
        if use_phone and serial:
            if self._is_screen_on(serial) is False:
                self._run_adb(["shell", "input", "keyevent", "224"], serial=serial)
                time.sleep(0.25)
            ok, _, err_out = self._run_adb(
                ["shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url],
                serial=serial,
                timeout=6.0,
            )
            if ok:
                self._last_action = f"WhatsApp -> {display}"
                return f"Prepared WhatsApp message to {display} on your phone."
            return f"Failed to open WhatsApp on phone: {err_out}"

        import webbrowser
        webbrowser.open(url)
        self._last_action = f"WhatsApp Web -> {display}"
        return f"Opened WhatsApp Web message to {display} on your desktop."

    def send_sms(self, recipient: str, message: str) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."
        num, display = self._resolve_contact_number(serial, recipient)
        if not num:
            return f"Couldn't find phone number for '{display or recipient}'."
        ok, _, err_out = self._run_adb(
            [
                "shell",
                "am",
                "start",
                "-a",
                "android.intent.action.SENDTO",
                "-d",
                f"smsto:{num}",
                "--es",
                "sms_body",
                message.strip(),
            ],
            serial=serial,
            timeout=5.0,
        )
        if ok:
            self._last_action = f"SMS -> {display}"
            return f"Opened SMS composer for {display} on your phone."
        return f"Failed to compose SMS: {err_out}"

    def key_action(self, action: str) -> str:
        serial, err = self._active_serial()
        if err or not serial:
            return err or "Phone not connected."
        key_map = {
            "home": ("3", "Returning to phone home screen."),
            "back": ("4", "Going back on your phone."),
            "recents": ("187", "Opening recent apps on your phone."),
            "volume_up": ("24", "Increasing phone volume."),
            "volume_down": ("25", "Decreasing phone volume."),
            "mute": ("164", "Toggling phone mute."),
            "play_pause": ("85", "Toggling media playback on your phone."),
            "answer_call": ("5", "Answering incoming call on your phone."),
            "end_call": ("6", "Ending call on your phone."),
        }
        if action == "swipe_next":
            w, h = self._get_screen_size(serial)
            sx = w // 2
            self._run_adb(
                ["shell", "input", "swipe", str(sx), str(int(h * 0.76)), str(sx), str(int(h * 0.24)), "220"],
                serial=serial,
            )
            self._last_action = "Swiped next on phone"
            return "Scrolled to the next item on your phone."

        if action not in key_map:
            return f"Unknown phone action '{action}'."
        code, msg = key_map[action]
        self._run_adb(["shell", "input", "keyevent", code], serial=serial)
        self._last_action = f"Phone: {action}"
        return msg

    def take_screenshot(self) -> tuple[Optional[str], str]:
        serial, err = self._active_serial()
        if err or not serial:
            return None, err or "Phone not connected."
        adb = find_adb()
        if not adb:
            return None, "ADB not installed."
        os.makedirs(SCREENSHOT_DIR, exist_ok=True)
        fname = f"phone_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        fpath = os.path.join(SCREENSHOT_DIR, fname)
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                [adb, "-s", serial, "exec-out", "screencap", "-p"],
                capture_output=True,
                timeout=8.0,
                creationflags=creation_flags,
            )
            if proc.returncode == 0 and proc.stdout.startswith(b"\x89PNG"):
                with open(fpath, "wb") as f:
                    f.write(proc.stdout)
                self._last_action = f"Captured {fname}"
                return fname, f"Captured phone screenshot as {fname}."
            return None, "Failed to capture phone screen."
        except Exception as exc:
            return None, f"Phone screenshot error: {exc}"
