# J.A.R.V.I.S. V6.5 — 100% Offline AI Desktop & Phone Assistant

An offline, voice-controlled **J.A.R.V.I.S. V6.5** desktop and Android phone automation assistant featuring the **Holographic Boot Splash**, a **3D Golden Particle Sphere HUD** (`Home` / `Chat` / `Dashboard` + Settings), **Android Phone Control via ADB**, **offline Windows Speech Recognition**, **offline SAPI5 TTS voice replies**, **Universal Auto-Scroller**, real-time hardware telemetry, and optional local **Ollama** LLM support.

## Key Capabilities (100% Offline)

- **J.A.R.V.I.S. V6.5 Visual HUD (`frontend/`)**:
  - **Holographic Boot Splash**: Cyan cognitive OS initialization screen transitioning into a pure-black 3D Golden Particle Sphere that pulses dynamically when J.A.R.V.I.S. listens or speaks (`"Welcome back."`).
  - **Clean Top Nav (`Home` · `Chat` · `Dashboard` + `⚙ Settings`)**: Minimal golden orb view with live voice subtitles on `Home`, command stream on `Chat`, and full Phone + Auto-Scroller + Telemetry controls on `Dashboard`.
- **Android Phone Control via ADB (`backend/phone_controller.py`)**:
  - **Hands-Free Phone Commands**: `"Unlock my phone"` (wakes screen, swipes lockscreen, enters your configured PIN), `"Lock my phone"`, `"Open JioHotstar in my phone"` / `"Open YouTube in my phone"` / `"Open WhatsApp in my phone"` (fuzzy-matches any installed Android app), `"Call my sister"` (uses saved aliases in Settings or live phone contacts), `"End call"`, `"Take phone screenshot"`, `"Phone home"`, `"Phone back"`, and `"Next short on phone"`.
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
