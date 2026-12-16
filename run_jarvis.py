"""One-click launcher for J.A.R.V.I.S. Offline AI Assistant + Floating Mini HUD."""

import sys
import threading
import time
import webbrowser

import uvicorn

from backend.overlay import JarvisMiniOverlay
from backend.server import app, scroller, speaker, voice


def open_hud() -> None:
    time.sleep(1.2)
    webbrowser.open("http://127.0.0.1:8765")


def run_server() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="warning")


if __name__ == "__main__":
    print("======================================================")
    print("  J.A.R.V.I.S. // 100% Offline AI Desktop Assistant")
    print("  HUD URL: http://127.0.0.1:8765")
    print("======================================================")
    threading.Thread(target=run_server, daemon=True).start()
    threading.Thread(target=open_hud, daemon=True).start()

    if "--no-overlay" in sys.argv:
        while True:
            time.sleep(1)
    else:
        overlay = JarvisMiniOverlay(scroller=scroller, speaker=speaker, voice=voice)
        overlay.run()
