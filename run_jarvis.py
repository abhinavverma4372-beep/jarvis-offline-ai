"""Standalone Native Desktop Launcher for J.A.R.V.I.S. V6.5 (no browser tabs/chrome)."""

import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
os.chdir(BASE_DIR)

HOST = "127.0.0.1"
PORT = 8765
URL = f"http://{HOST}:{PORT}"
LOG_PATH = os.path.join(BASE_DIR, "jarvis.log")


def _ensure_stdio() -> None:
    """pythonw.exe sets sys.stdout/sys.stderr to None, which crashes uvicorn's formatter.isatty()."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        if os.path.isfile(LOG_PATH) and os.path.getsize(LOG_PATH) > 1_000_000:
            os.remove(LOG_PATH)
        stream = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    except Exception:
        stream = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


_ensure_stdio()

import uvicorn  # noqa: E402
from backend.server import app  # noqa: E402


def _is_port_open(host: str = HOST, port: int = PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.35)
        return s.connect_ex((host, port)) == 0


def run_server(host: str = HOST, port: int = PORT) -> None:
    _ensure_stdio()
    try:
        uvicorn.run(app, host=host, port=port, log_level="warning", use_colors=False)
    except Exception:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")


def _wait_for_server(host: str = HOST, port: int = PORT, timeout_sec: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if _is_port_open(host, port):
            return True
        time.sleep(0.15)
    return False


def _launch_app_fallback() -> None:
    """Fallback to Chromium app-mode window (still no tabs/address bar) if WebView2 unavailable."""
    for browser_exe in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ):
        if os.path.isfile(browser_exe):
            try:
                subprocess.Popen([browser_exe, f"--app={URL}", "--window-size=1360,840"])
                return
            except Exception:
                pass
    webbrowser.open(URL)


def main() -> None:
    if not _is_port_open():
        threading.Thread(target=run_server, daemon=True).start()
        ready = _wait_for_server()
    else:
        ready = True

    if "--browser" in sys.argv:
        webbrowser.open(URL)
        while True:
            time.sleep(1)
        return

    try:
        import webview

        if ready:
            webview.create_window(
                "J.A.R.V.I.S. V6.5",
                URL,
                width=1360,
                height=840,
                min_size=(960, 620),
                background_color="#000000",
            )
        else:
            err_html = (
                "<html><body style='background:#05070c;color:#ffd166;font-family:Segoe UI,sans-serif;"
                "display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh'>"
                "<h2>J.A.R.V.I.S. V6.5 Backend Failed to Start</h2>"
                f"<p style='color:#94a3b8'>Check log file: {LOG_PATH}</p></body></html>"
            )
            webview.create_window(
                "J.A.R.V.I.S. V6.5",
                html=err_html,
                width=960,
                height=620,
                background_color="#000000",
            )
        webview.start(private_mode=False)
    except Exception:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
        _launch_app_fallback()
        while True:
            time.sleep(1)


if __name__ == "__main__":
    main()
