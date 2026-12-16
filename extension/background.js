const API_BASE = "http://127.0.0.1:8765";

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "JARVIS_HEARTBEAT") {
    fetch(`${API_BASE}/api/scroller/heartbeat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_time: msg.currentTime,
        duration: msg.duration,
        center_x: msg.centerX ?? null,
        center_y: msg.centerY ?? null,
      }),
    })
      .then((r) => r.json())
      .then((data) => sendResponse({ ok: true, active: Boolean(data?.scroller?.active) }))
      .catch(() => sendResponse({ ok: false, active: false }));
    return true;
  }

  if (msg?.type === "JARVIS_VIDEO_ENDED") {
    fetch(`${API_BASE}/api/scroller/video_ended`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: msg.reason || "Exact DOM video end" }),
    })
      .then((r) => r.json())
      .then((data) => sendResponse({ ok: true, scrolled: Boolean(data?.scrolled), data }))
      .catch(() => sendResponse({ ok: false, scrolled: false }));
    return true;
  }

  return false;
});
