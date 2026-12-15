# J.A.R.V.I.S. — 100% Offline AI Desktop Assistant

An offline, voice-controlled **J.A.R.V.I.S.** Windows desktop automation assistant with a futuristic **Arc-Reactor HUD**, **offline Windows Speech Recognition**, **offline SAPI5 TTS voice replies**, **Universal Auto-Scroller** (hands-free YouTube Shorts / Instagram Reels / Smooth Reading), real-time hardware telemetry, and optional local **Ollama** LLM support.

## Key Capabilities (100% Offline)

- **Offline Voice Recognition (`System.Speech`)**: Built-in Windows speech engine listens for commands like `"Activate auto scrolling"`, `"Stop scrolling"`, `"Next short"`, `"Open YouTube Shorts"`, `"Take screenshot"`, `"System status"`, `"Volume up"`.
- **Offline Jarvis Voice (`pyttsx3` / SAPI5)**: Speaks confirmations aloud (`"Universal scroller is now active. Enjoy watching!"`).
- **Universal Auto-Scroller**:
  - **Auto-End Vision Mode (Default)**: Watches the active Shorts/Reels player in real time (red seek-bar completion/reset + opening-frame loop detection) and scrolls automatically the moment the Short finishes—regardless of whether the Short is 6s or 58s.
  - **Fixed Timer & Smooth Reading Modes**: Optional interval timer or continuous smooth reading scroll with voice overrides (`Next`, `Prev`, `Faster`, `Slower`).
- **Desktop Automation & Diagnostics**: App/URL launcher, volume & media key controls, screenshot capture, clipboard reader, and live CPU / RAM / Disk / Battery / Active Window telemetry via `psutil`.
- **Optional Local LLM (Ollama)**: If `ollama` is running on `127.0.0.1:11434`, conversational queries automatically route to your local model completely offline.

## Quick Start

```bash
# 1. Build frontend HUD (already compiled in frontend/dist, or rebuild anytime)
cd frontend
npm install
npm run build
cd ..

# 2. Launch J.A.R.V.I.S.
python run_jarvis.py
```

Or double-click **`Start_Jarvis.bat`**, which starts the backend on `http://127.0.0.1:8765` and opens the HUD automatically.
