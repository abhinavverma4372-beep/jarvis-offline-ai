# J.A.R.V.I.S. V6.5 — 100% Offline AI Desktop & Phone Assistant

An offline, voice-controlled **J.A.R.V.I.S. V6.5** desktop and Android phone automation assistant featuring the **Holographic Boot Splash**, a **3D Golden Particle Sphere HUD** (`Home` / `Chat` / `Dashboard` + Settings), **Android Phone Control via ADB**, **offline Windows Speech Recognition**, **offline SAPI5 TTS voice replies**, **Universal Auto-Scroller**, real-time hardware telemetry, and optional local **Ollama** LLM support.

## Key Capabilities (100% Offline)

- **J.A.R.V.I.S. V6.5 Visual HUD (`frontend/`)**:
  - **Holographic Boot Splash**: Cyan cognitive OS initialization screen transitioning into a pure-black 3D Golden Particle Sphere that pulses dynamically when J.A.R.V.I.S. listens or speaks (`"Welcome back."`).
  - **Clean Top Nav (`Home` · `Chat` · `Dashboard` + `⚙ Settings`)**: Minimal golden orb view with live voice subtitles on `Home`, command stream on `Chat`, and full Phone + Auto-Scroller + Telemetry controls on `Dashboard`.
- **100% Offline Cognitive Brain & Persistent Memory (`backend/offline_brain.py`, `backend/memory_store.py`)**:
  - **SQLite Vector-Style Memory (`jarvis_memory.db` & `personalization.json`)**: Stores long-term facts, preferences, and conversation turns across restarts (`"Remember that ..."`, `"What do you remember about ..."`), ranked locally via TF-IDF cosine similarity.
  - **Offline Reminders & Alarms (`reminders.db`)**: Parses natural reminders (`"Remind me in 10 minutes to stretch"`, `"Remind me at 9 PM to call mom"`) and triggers SAPI5 voice alerts + Dynamic Island notifications automatically.
  - **Built-in Offline Math, Units & Utilities + Local Ollama Discovery**: Evaluates math (`15% of 2400`), converts units (`5 miles to km`, `100 f to c`), generates passwords, and auto-detects any running local Ollama model (`http://127.0.0.1:11434`) with recalled memory context.
- **Studio Ring Light, Clap Wake & Desktop Orchestration (`backend/ring_light.py`, `backend/clap_detector.py`, `backend/automator.py`)**:
  - **Click-Through Screen Ring Light**: `"Turn on ring light"`, `"Ring light warmer"`, `"Ring light brighter"` — illuminates a studio edge halo without blocking clicks.
  - **Double-Clap Wake (`sounddevice`)**: Hands-free offline acoustic trigger to wake voice listening.
  - **Window Tiling, Brightness & File Organizer**: `"Snap window left/right"`, `"Maximize window"`, `"Set brightness to 70"`, `"Organize downloads"`, `"Find file ..."`, and `"Open my jarvis workspace"`.
- **Android Phone Control via ADB (`backend/phone_controller.py`)**:
  - **Hands-Free Phone Commands**: `"Unlock my phone"`, `"Lock my phone"`, `"Open JioHotstar in my phone"` / `"Open YouTube in my phone"` / `"Open WhatsApp in my phone"`, `"Call my sister"`, `"Send WhatsApp to sister saying on my way"`, `"End call"`, `"Take phone screenshot"`, `"Phone home"`, `"Phone back"`, and `"Next short on phone"`.
  - **USB & Wireless Debugging**: Connect over USB or pair/connect via Wi-Fi ADB right from the Dashboard.
- **Offline Voice Recognition (`System.Speech`) & TTS (`pyttsx3` / SAPI5)**: Recognizes desktop, scroller, and phone voice commands offline and responds aloud.
- **Universal Auto-Scroller**:
  - **Chrome Exact DOM Sync (`extension/`)**: Optional unpacked Chrome MV3 extension reading `<video>` `currentTime`/`duration` at 20Hz (`50ms`) on YouTube Shorts, Instagram Reels, TikTok, and Facebook Reels so it scrolls at the exact end of every clip.
  - **12.5Hz Screen-Vision Fallback (`scroller.py`)**: Works immediately with zero extension setup via seek-bar + grey track tracking and 2-frame opening loop matching.
  - **Fixed Timer & Smooth Reading Modes**: Optional interval timer or continuous smooth reading scroll with voice overrides (`Next`, `Prev`, `Faster`, `Slower`).
- **Desktop Automation & Optional Local LLM (Ollama)**: App/URL launcher, volume & media key controls, screenshot capture, clipboard reader, live `psutil` hardware telemetry, and local Ollama (`127.0.0.1:11434`) chat fallback.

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
