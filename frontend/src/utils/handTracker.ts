import { FilesetResolver, HandLandmarker, NormalizedLandmark } from "@mediapipe/tasks-vision";

export interface TrackedHand {
  index: number;
  landmarks: NormalizedLandmark[];
  screenX: number;
  screenY: number;
  thumbX: number;
  thumbY: number;
  indexTipX: number;
  indexTipY: number;
  pinched: boolean;
  wasPinched: boolean;
  palmOpen: boolean;
  pointing: boolean;
  claw: boolean;
  snap: boolean;
  speedPx: number;
  pinchRatio: number;
  palmSpan: number;
  palmAspect: number;
  aimDirX: number;
  aimDirY: number;
  c8: number;
  c12: number;
  c16: number;
  c20: number;
}

export interface CamDeviceItem {
  deviceId: string;
  label: string;
}

let cachedLandmarker: HandLandmarker | null = null;
let loadingPromise: Promise<HandLandmarker> | null = null;

export async function getSharedHandLandmarker(): Promise<HandLandmarker> {
  if (cachedLandmarker) return cachedLandmarker;
  if (loadingPromise) return loadingPromise;

  loadingPromise = (async () => {
    const vision = await FilesetResolver.forVisionTasks("/mediapipe/wasm");
    try {
      cachedLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: "/mediapipe/hand_landmarker.task",
          delegate: "GPU",
        },
        runningMode: "VIDEO",
        numHands: 2,
        minHandDetectionConfidence: 0.55,
        minHandPresenceConfidence: 0.55,
        minTrackingConfidence: 0.55,
      });
    } catch {
      cachedLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: "/mediapipe/hand_landmarker.task",
          delegate: "CPU",
        },
        runningMode: "VIDEO",
        numHands: 2,
        minHandDetectionConfidence: 0.55,
        minHandPresenceConfidence: 0.55,
        minTrackingConfidence: 0.55,
      });
    }
    return cachedLandmarker;
  })();

  return loadingPromise;
}

export async function startResilientCamera(
  videoEl: HTMLVideoElement,
  preferredDeviceId?: string | null
): Promise<{ devices: CamDeviceItem[]; activeIndex: number; label: string }> {
  if (videoEl.srcObject) {
    (videoEl.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
    videoEl.srcObject = null;
  }

  const baseVideo: MediaTrackConstraints = {
    width: { ideal: 1280 },
    height: { ideal: 720 },
  };
  if (preferredDeviceId) {
    baseVideo.deviceId = { exact: preferredDeviceId };
  }

  let stream: MediaStream | null = null;
  let lastErr: unknown = null;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: baseVideo, audio: false });
  } catch (err) {
    lastErr = err;
    try {
      const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
      for (const d of devs) {
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: { deviceId: { exact: d.deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } },
            audio: false,
          });
          break;
        } catch {
          /* continue trying remaining cameras */
        }
      }
    } catch {
      /* ignore enumerate failures */
    }
  }

  if (!stream) {
    throw lastErr || new Error("No camera device accessible");
  }

  videoEl.srcObject = stream;
  await new Promise<void>((resolve) => {
    if (videoEl.readyState >= 1) {
      resolve();
      return;
    }
    videoEl.onloadedmetadata = () => resolve();
  });
  await videoEl.play().catch(() => {});

  const devs = (await navigator.mediaDevices.enumerateDevices())
    .filter((d) => d.kind === "videoinput")
    .map((d) => ({ deviceId: d.deviceId, label: d.label || "Webcam" }));
  const liveTrack = stream.getVideoTracks()[0];
  const activeLabel = liveTrack?.label || "Camera";
  const activeIndex = Math.max(
    0,
    devs.findIndex((d) => d.label === activeLabel)
  );
  return { devices: devs, activeIndex, label: activeLabel };
}

function segVec(lms: NormalizedLandmark[], a: number, b: number): [number, number, number] {
  const dx = lms[b].x - lms[a].x;
  const dy = lms[b].y - lms[a].y;
  const dz = (lms[b].z || 0) - (lms[a].z || 0);
  const len = Math.hypot(dx, dy, dz) || 1;
  return [dx / len, dy / len, dz / len];
}

function fingerCurlDot(lms: NormalizedLandmark[], mcp: number, pip: number, dip: number, tip: number): number {
  const p = segVec(lms, mcp, pip);
  const d = segVec(lms, dip, tip);
  return p[0] * d[0] + p[1] * d[1] + p[2] * d[2];
}

export interface HandFilterState {
  prevX: number;
  prevY: number;
  wasPinched: boolean;
  openPrev: boolean;
  pinchStartT: number;
  lastOpenT: number;
  ratioPeakHist: [number, number][];
  history: { x: number; y: number; t: number }[];
}

export function createHandFilterState(): HandFilterState {
  return {
    prevX: 0,
    prevY: 0,
    wasPinched: false,
    openPrev: false,
    pinchStartT: 0,
    lastOpenT: 0,
    ratioPeakHist: [],
    history: [],
  };
}

export function mapMirrorScreen(
  lm: NormalizedLandmark,
  viewW: number,
  viewH: number,
  videoW: number,
  videoH: number
): { x: number; y: number } {
  if (!videoW || !videoH) {
    return { x: (1 - lm.x) * viewW, y: lm.y * viewH };
  }
  const scale = Math.max(viewW / videoW, viewH / videoH);
  const dw = videoW * scale;
  const dh = videoH * scale;
  const ox = (viewW - dw) / 2;
  const oy = (viewH - dh) / 2;
  return {
    x: ox + (1 - lm.x) * dw,
    y: oy + lm.y * dh,
  };
}

export function analyzeSingleHand(
  index: number,
  lms: NormalizedLandmark[],
  viewW: number,
  viewH: number,
  videoW: number,
  videoH: number,
  st: HandFilterState,
  nowMs: number
): TrackedHand {
  const t4 = mapMirrorScreen(lms[4], viewW, viewH, videoW, videoH);
  const t8 = mapMirrorScreen(lms[8], viewW, viewH, videoW, videoH);
  const rawX = (t4.x + t8.x) * 0.5;
  const rawY = (t4.y + t8.y) * 0.5;

  // Light exponential jitter smoothing
  const screenX = st.history.length ? st.prevX + (rawX - st.prevX) * 0.62 : rawX;
  const screenY = st.history.length ? st.prevY + (rawY - st.prevY) * 0.62 : rawY;
  st.prevX = screenX;
  st.prevY = screenY;

  st.history.push({ x: screenX, y: screenY, t: nowMs });
  while (st.history.length > 6 && nowMs - st.history[0].t > 160) {
    st.history.shift();
  }
  let speedPx = 0;
  if (st.history.length >= 2) {
    const a = st.history[0];
    const b = st.history[st.history.length - 1];
    const dt = (b.t - a.t) / 1000;
    if (dt > 0) speedPx = Math.hypot(b.x - a.x, b.y - a.y) / dt;
  }

  const w0 = lms[0];
  const m9 = lms[9];
  const palmLen = Math.hypot(m9.x - w0.x, m9.y - w0.y);
  const knuckleSpan = Math.hypot(lms[17].x - lms[5].x, lms[17].y - lms[5].y) || 0.001;
  const palmAspect = palmLen / knuckleSpan;
  const palmSpan = Math.max(palmLen, knuckleSpan * 0.85, 0.02);

  const thumbIndexDist = Math.hypot(lms[4].x - lms[8].x, lms[4].y - lms[8].y);
  const pinchRatio = thumbIndexDist / palmSpan;

  const c8 = fingerCurlDot(lms, 5, 6, 7, 8);
  const c12 = fingerCurlDot(lms, 9, 10, 11, 12);
  const c16 = fingerCurlDot(lms, 13, 14, 15, 16);
  const c20 = fingerCurlDot(lms, 17, 18, 19, 20);

  const extCount = [c8, c12, c16, c20].filter((c) => c > 0.42).length;
  const backFingersClear = c12 > 0.05 && c16 > 0.02;

  const relThresh = speedPx > 800 ? 0.72 : 0.54;
  const openRead = pinchRatio >= relThresh;
  const relOk = speedPx > 800 ? openRead && st.openPrev : openRead;
  st.openPrev = openRead;

  const invalidAspect = palmAspect > 6.0;
  const enterThresh = palmAspect < 2.0 ? 0.36 : 0.31;
  const pinched = invalidAspect
    ? false
    : st.wasPinched
    ? !relOk
    : pinchRatio < enterThresh && (backFingersClear || extCount >= 1);

  const wasPinched = st.wasPinched;
  if (pinched && !wasPinched) st.pinchStartT = nowMs;
  st.wasPinched = pinched;

  const palmOpen = extCount >= 4 && pinchRatio > 0.78;
  if (!pinched && (palmOpen || extCount >= 3)) {
    st.lastOpenT = nowMs;
  }

  const pointing = !pinched && c8 > 0.7 && c12 < 0.28 && c16 < 0.28;

  const cMean = (c8 + c12 + c16) / 3;
  const claw =
    !pinched &&
    pinchRatio > 0.72 &&
    pinchRatio < 1.55 &&
    c8 < 0.62 &&
    c12 < 0.42 &&
    c16 < 0.58 &&
    cMean < 0.35 &&
    palmAspect > 0.95;

  st.ratioPeakHist.push([nowMs, pinchRatio]);
  while (st.ratioPeakHist.length && nowMs - st.ratioPeakHist[0][0] > 420) {
    st.ratioPeakHist.shift();
  }
  let peakRatio = 0;
  for (const [ts, rr] of st.ratioPeakHist) {
    if (nowMs - ts <= 300 && rr > peakRatio) peakRatio = rr;
  }
  const snap = pinchRatio < 0.34 || (pinchRatio < 0.48 && peakRatio - pinchRatio > 0.22);

  // Claw mouth normal aim vector away from palm center
  const p5 = mapMirrorScreen(lms[5], viewW, viewH, videoW, videoH);
  const p17 = mapMirrorScreen(lms[17], viewW, viewH, videoW, videoH);
  const palmCx = (p5.x + p17.x) * 0.5;
  const palmCy = (p5.y + p17.y) * 0.5;
  let dx = -(t8.y - t4.y);
  let dy = t8.x - t4.x;
  if (dx * (screenX - palmCx) + dy * (screenY - palmCy) < 0) {
    dx = -dx;
    dy = -dy;
  }
  const dlen = Math.hypot(dx, dy) || 1;

  return {
    index,
    landmarks: lms,
    screenX,
    screenY,
    thumbX: t4.x,
    thumbY: t4.y,
    indexTipX: t8.x,
    indexTipY: t8.y,
    pinched,
    wasPinched,
    palmOpen,
    pointing,
    claw,
    snap,
    speedPx,
    pinchRatio,
    palmSpan,
    palmAspect,
    aimDirX: dx / dlen,
    aimDirY: dy / dlen,
    c8,
    c12,
    c16,
    c20,
  };
}

const HAND_CONNECTIONS: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

export function drawCyberHandOverlay(
  ctx: CanvasRenderingContext2D,
  hands: TrackedHand[],
  viewW: number,
  viewH: number,
  videoW: number,
  videoH: number
): void {
  for (const h of hands) {
    const pts = h.landmarks.map((lm) => mapMirrorScreen(lm, viewW, viewH, videoW, videoH));

    // Glow skeleton lines
    ctx.save();
    ctx.strokeStyle = h.pinched
      ? "rgba(255, 183, 3, 0.92)"
      : h.claw
      ? "rgba(244, 63, 94, 0.9)"
      : "rgba(0, 240, 255, 0.78)";
    ctx.lineWidth = 2.2;
    ctx.shadowColor = h.pinched ? "#ffb703" : "#00f0ff";
    ctx.shadowBlur = 10;
    ctx.beginPath();
    for (const [a, b] of HAND_CONNECTIONS) {
      ctx.moveTo(pts[a].x, pts[a].y);
      ctx.lineTo(pts[b].x, pts[b].y);
    }
    ctx.stroke();

    // Knuckle & fingertip holographic dots
    for (let i = 0; i < pts.length; i++) {
      const isTip = i === 4 || i === 8 || i === 12 || i === 16 || i === 20;
      ctx.beginPath();
      ctx.arc(pts[i].x, pts[i].y, isTip ? 4.4 : 2.5, 0, Math.PI * 2);
      ctx.fillStyle = isTip ? "#ffd166" : "#a5f3fc";
      ctx.fill();
    }

    // Pinch line / Force-Pull Claw Aim ray
    if (h.claw) {
      ctx.beginPath();
      ctx.setLineDash([7, 6]);
      ctx.strokeStyle = "rgba(255, 140, 26, 0.85)";
      ctx.lineWidth = 2;
      ctx.moveTo(h.screenX, h.screenY);
      ctx.lineTo(h.screenX + h.aimDirX * 680, h.screenY + h.aimDirY * 680);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.restore();
  }
}
