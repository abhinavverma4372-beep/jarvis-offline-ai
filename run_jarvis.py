"""Standalone Native Desktop Launcher for J.A.R.V.I.S. V6.5 (no browser tabs/chrome)."""

import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn

from backend.server import app

HOST = "127.0.0.1"
PORT = 8765
URL = f"http://{HOST}:{PORT}"


def _is_port_open(host: str = HOST, port: int = PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.35)
        return s.connect_ex((host, port)) == 0


def run_server() -> None:
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


def _wait_for_server(timeout_sec: float = 12.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if _is_port_open():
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


if __name__ == "__main__":
    if not _is_port_open():
        threading.Thread(target=run_server, daemon=True).start()
        _wait_for_server()

    if "--browser" in sys.argv:
        webbrowser.open(URL)
        while True:
            time.sleep(1)
    else:
        try:
            import webview

            webview.create_window(
                "J.A.R.V.I.S. V6.5",
                URL,
                width=1360,
                height=840,
                min_size=(960, 620),
                background_color="#000000",
            )
            webview.start()
        except Exception:
            _launch_app_fallback()
            while True:
                time.sleep(1)
