(() => {
  let trackedVideo = null;
  let trackedSrc = "";
  let maxSeenTime = 0;
  let lastTriggerAt = 0;
  let lastHeartbeatAt = 0;
  let triggeredForCycle = false;
  let jarvisActive = true;

  function findActiveVideo() {
    const videos = Array.from(document.querySelectorAll("video"));
    let best = null;
    let bestArea = 0;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    for (const v of videos) {
      if (v.readyState < 2 || !Number.isFinite(v.duration) || v.duration <= 1.0) continue;
      const rect = v.getBoundingClientRect();
      const ix = Math.max(0, Math.min(rect.right, vw) - Math.max(rect.left, 0));
      const iy = Math.max(0, Math.min(rect.bottom, vh) - Math.max(rect.top, 0));
      const area = ix * iy;
      if (area > bestArea && (!v.paused || v.ended)) {
        bestArea = area;
        best = { video: v, rect };
      }
    }
    return best;
  }

  function triggerScroll(reason) {
    if (!jarvisActive) return;
    const now = performance.now();
    if (now - lastTriggerAt < 1500) return;
    lastTriggerAt = now;
    triggeredForCycle = true;
    try {
      chrome.runtime.sendMessage({ type: "JARVIS_VIDEO_ENDED", reason }, (resp) => {
        if (chrome.runtime.lastError) return;
        if (resp && resp.scrolled === false) {
          triggeredForCycle = false;
        }
      });
    } catch {
      // Extension context invalidated on reload
    }
  }

  setInterval(() => {
    if (document.visibilityState !== "visible") return;
    const found = findActiveVideo();
    if (!found) return;
    const { video: v, rect } = found;

    const srcKey = `${location.href}|${v.currentSrc || ""}|${v.duration.toFixed(2)}`;
    if (v !== trackedVideo || srcKey !== trackedSrc) {
      trackedVideo = v;
      trackedSrc = srcKey;
      maxSeenTime = v.currentTime || 0;
      triggeredForCycle = false;
    }

    const cur = v.currentTime || 0;
    const dur = v.duration || 0;
    if (cur > maxSeenTime) maxSeenTime = cur;

    const now = performance.now();
    if (now - lastHeartbeatAt >= 450) {
      lastHeartbeatAt = now;
      const vw = Math.max(1, window.innerWidth);
      const vh = Math.max(1, window.innerHeight);
      const centerX = Math.min(0.95, Math.max(0.05, (rect.left + rect.width * 0.5) / vw));
      const centerY = Math.min(0.95, Math.max(0.05, (rect.top + rect.height * 0.5) / vh));
      try {
        chrome.runtime.sendMessage(
          { type: "JARVIS_HEARTBEAT", currentTime: cur, duration: dur, centerX, centerY },
          (resp) => {
            if (chrome.runtime.lastError || !resp?.ok) return;
            jarvisActive = Boolean(resp.active);
          }
        );
      } catch {
        // Ignore when offline
      }
    }

    if (triggeredForCycle) {
      // Reset cycle lock once a fresh playback starts cleanly near 0s
      if (cur > 0.35 && cur < dur * 0.75 && now - lastTriggerAt > 1600) {
        triggeredForCycle = false;
        maxSeenTime = cur;
      }
      return;
    }

    if (v.ended) {
      triggerScroll(`Exact video end (${dur.toFixed(1)}s)`);
      return;
    }

    if (dur > 1.5 && cur >= dur - 0.12) {
      triggerScroll(`Exact video end (${cur.toFixed(1)}/${dur.toFixed(1)}s)`);
      return;
    }

    if (dur > 1.5 && maxSeenTime >= dur * 0.85 && cur <= 0.45) {
      triggerScroll(`Exact loop wrap (${dur.toFixed(1)}s)`);
    }
  }, 50);
})();
