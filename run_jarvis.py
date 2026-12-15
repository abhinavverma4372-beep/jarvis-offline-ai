"""One-click launcher for J.A.R.V.I.S. Offline AI Assistant."""

import threading
import time
import webbrowser

import uvicorn

from backend.server import app


def open_hud() -> None:
    time.sleep(1.2)
    webbrowser.open("http://127.0.0.1:8765")


if __name__ == "__main__":
    print("======================================================")
    print("  J.A.R.V.I.S. // 100% Offline AI Desktop Assistant")
    print("  HUD URL: http://127.0.0.1:8765")
    print("======================================================")
    threading.Thread(target=open_hud, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="warning")
