import {
  FaceLandmarker,
  FilesetResolver,
  HandLandmarker,
  NormalizedLandmark,
} from "@mediapipe/tasks-vision";

export type HandPoseName =
  | "PINCH"
  | "REPULSOR"
  | "CLAW"
  | "POINT"
  | "PEACE"
  | "THREE"
  | "SHAKA"
  | "THUMBS_UP"
  | "THUMBS_DOWN"
  | "FIST"
  | "OPEN_PALM"
  | "IDLE";

export interface TrackedHand {
  index: number;
  landmarks: NormalizedLandmark[];
  screenX: number;
  screenY: number;
  wristX: number;
  wristY: number;
  palmCenterX: number;
  palmCenterY: number;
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
  repulsor: boolean;
  pose: HandPoseName;
  justEnteredPose: HandPoseName | null;
  swipeDir: "left" | "right" | null;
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

export interface TrackedFaceHUD {
  detected: boolean;
  centerX: number;
  centerY: number;
  leftEyeX: number;
  leftEyeY: number;
  rightEyeX: number;
  rightEyeY: number;
  boxW: number;
  boxH: number;
  yawDeg: number;
  pitchDeg: number;
  rollDeg: number;
  blinkLeft: boolean;
  blinkRight: boolean;
  browRaised: boolean;
  nodYes: boolean;
  shakeNo: boolean;
}

export interface CamDeviceItem {
  deviceId: string;
  label: string;
}

let cachedHandLandmarker: HandLandmarker | null = null;
let handLoadingPromise: Promise<HandLandmarker> | null = null;
let cachedFaceLandmarker: FaceLandmarker | null = null;
let faceLoadingPromise: Promise<FaceLandmarker> | null = null;

export async function getSharedHandLandmarker(): Promise<HandLandmarker> {
  if (cachedHandLandmarker) return cachedHandLandmarker;
  if (handLoadingPromise) return handLoadingPromise;

  handLoadingPromise = (async () => {
    const vision = await FilesetResolver.forVisionTasks("/mediapipe/wasm");
    try {
      cachedHandLandmarker = await HandLandmarker.createFromOptions(vision, {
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
      cachedHandLandmarker = await HandLandmarker.createFromOptions(vision, {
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
    return cachedHandLandmarker;
  })();

  return handLoadingPromise;
}

export async function getSharedFaceLandmarker(): Promise<FaceLandmarker> {
  if (cachedFaceLandmarker) return cachedFaceLandmarker;
  if (faceLoadingPromise) return faceLoadingPromise;

  faceLoadingPromise = (async () => {
    const vision = await FilesetResolver.forVisionTasks("/mediapipe/wasm");
    try {
      cachedFaceLandmarker = await FaceLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: "/mediapipe/face_landmarker.task",
          delegate: "GPU",
        },
        runningMode: "VIDEO",
        numFaces: 1,
        outputFaceBlendshapes: true,
        minFaceDetectionConfidence: 0.5,
        minFacePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });
    } catch {
      cachedFaceLandmarker = await FaceLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath: "/mediapipe/face_landmarker.task",
          delegate: "CPU",
        },
        runningMode: "VIDEO",
        numFaces: 1,
        outputFaceBlendshapes: true,
        minFaceDetectionConfidence: 0.5,
        minFacePresenceConfidence: 0.5,
        minTrackingConfidence: 0.5,
      });
    }
    return cachedFaceLandmarker;
  })();

  return faceLoadingPromise;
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
  lastSwipeT: number;
  lastRepulsorT: number;
  prevPalmSpan: number;
  poseCandidate: HandPoseName;
  poseStreak: number;
  confirmedPose: HandPoseName;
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
    lastSwipeT: 0,
    lastRepulsorT: 0,
    prevPalmSpan: 0,
    poseCandidate: "IDLE",
    poseStreak: 0,
    confirmedPose: "IDLE",
    ratioPeakHist: [],
    history: [],
  };
}

export interface FaceFilterState {
  pitchHist: { ts: number; v: number }[];
  yawHist: { ts: number; v: number }[];
  lastNodT: number;
  lastShakeT: number;
  smoothYaw: number;
  smoothPitch: number;
  smoothRoll: number;
}

export function createFaceFilterState(): FaceFilterState {
  return {
    pitchHist: [],
    yawHist: [],
    lastNodT: 0,
    lastShakeT: 0,
    smoothYaw: 0,
    smoothPitch: 0,
    smoothRoll: 0,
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
  const w0s = mapMirrorScreen(lms[0], viewW, viewH, videoW, videoH);
  const p5 = mapMirrorScreen(lms[5], viewW, viewH, videoW, videoH);
  const p9 = mapMirrorScreen(lms[9], viewW, viewH, videoW, videoH);
  const p17 = mapMirrorScreen(lms[17], viewW, viewH, videoW, videoH);

  const rawX = (t4.x + t8.x) * 0.5;
  const rawY = (t4.y + t8.y) * 0.5;

  const screenX = st.history.length ? st.prevX + (rawX - st.prevX) * 0.62 : rawX;
  const screenY = st.history.length ? st.prevY + (rawY - st.prevY) * 0.62 : rawY;
  st.prevX = screenX;
  st.prevY = screenY;

  st.history.push({ x: screenX, y: screenY, t: nowMs });
  while (st.history.length > 8 && nowMs - st.history[0].t > 210) {
    st.history.shift();
  }
  let speedPx = 0;
  let vx = 0;
  if (st.history.length >= 2) {
    const a = st.history[0];
    const b = st.history[st.history.length - 1];
    const dt = (b.t - a.t) / 1000;
    if (dt > 0) {
      vx = (b.x - a.x) / dt;
      speedPx = Math.hypot(b.x - a.x, b.y - a.y) / dt;
    }
  }

  const w0 = lms[0];
  const m9 = lms[9];
  const palmLen = Math.hypot(m9.x - w0.x, m9.y - w0.y);
  const knuckleSpan = Math.hypot(lms[17].x - lms[5].x, lms[17].y - lms[5].y) || 0.001;
  const palmAspect = palmLen / knuckleSpan;
  const palmSpan = Math.max(palmLen, knuckleSpan * 0.85, 0.02);
  const palmSpanDelta = st.prevPalmSpan > 0 ? (palmSpan - st.prevPalmSpan) / st.prevPalmSpan : 0;
  st.prevPalmSpan = palmSpan;

  const thumbIndexDist = Math.hypot(lms[4].x - lms[8].x, lms[4].y - lms[8].y);
  const pinchRatio = thumbIndexDist / palmSpan;

  const c8 = fingerCurlDot(lms, 5, 6, 7, 8);
  const c12 = fingerCurlDot(lms, 9, 10, 11, 12);
  const c16 = fingerCurlDot(lms, 13, 14, 15, 16);
  const c20 = fingerCurlDot(lms, 17, 18, 19, 20);

  const ext8 = c8 > 0.56;
  const ext12 = c12 > 0.56;
  const ext16 = c16 > 0.54;
  const ext20 = c20 > 0.52;
  const cur8 = c8 < 0.25;
  const cur12 = c12 < 0.25;
  const cur16 = c16 < 0.25;
  const cur20 = c20 < 0.25;
  const extCount = [ext8, ext12, ext16, ext20].filter(Boolean).length;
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

  const pointing = !pinched && ext8 && cur12 && cur16 && cur20;
  const peace = !pinched && ext8 && ext12 && cur16 && cur20;
  const three = !pinched && ext8 && ext12 && ext16 && cur20;
  const rockOn = !pinched && ext8 && cur12 && cur16 && ext20;
  const shaka = !pinched && cur8 && cur12 && cur16 && ext20 && thumbIndexDist > palmSpan * 0.65;

  const thumbExtLen = Math.hypot(lms[4].x - lms[2].x, lms[4].y - lms[2].y);
  const allCurled = cur8 && cur12 && cur16 && cur20 && thumbExtLen > palmSpan * 0.38;
  const thumbsUp = !pinched && allCurled && lms[4].y < lms[2].y - 0.05 && lms[4].y < lms[5].y - 0.03;
  const thumbsDown = !pinched && allCurled && lms[4].y > lms[2].y + 0.05 && lms[4].y > lms[17].y + 0.02;
  const fist = !pinched && cur8 && cur12 && cur16 && cur20 && !thumbsUp && !thumbsDown && thumbIndexDist < palmSpan * 0.72;

  const cMean = (c8 + c12 + c16) / 3;
  const claw =
    !pinched &&
    !palmOpen &&
    pinchRatio > 0.72 &&
    pinchRatio < 1.55 &&
    c8 < 0.62 &&
    c12 < 0.42 &&
    c16 < 0.58 &&
    cMean < 0.35 &&
    palmAspect > 0.95;

  // Iron Man Repulsor Thrust: wide open frontal palm pushed toward camera (palmSpan surges > +6.5%/frame with upright wide palm)
  const repulsorBurst =
    palmOpen &&
    palmSpan > 0.14 &&
    palmSpanDelta > 0.065 &&
    nowMs - st.lastRepulsorT > 1100;
  if (repulsorBurst) {
    st.lastRepulsorT = nowMs;
  }

  let swipeDir: "left" | "right" | null = null;
  if (!pinched && (palmOpen || fist) && Math.abs(vx) > 1050 && nowMs - st.lastSwipeT > 950) {
    swipeDir = vx > 0 ? "right" : "left";
    st.lastSwipeT = nowMs;
  }

  st.ratioPeakHist.push([nowMs, pinchRatio]);
  while (st.ratioPeakHist.length && nowMs - st.ratioPeakHist[0][0] > 420) {
    st.ratioPeakHist.shift();
  }
  let peakRatio = 0;
  for (const [ts, rr] of st.ratioPeakHist) {
    if (nowMs - ts <= 300 && rr > peakRatio) peakRatio = rr;
  }
  const snap = pinchRatio < 0.34 || (pinchRatio < 0.48 && peakRatio - pinchRatio > 0.22);

  let rawPose: HandPoseName = "IDLE";
  if (pinched) rawPose = "PINCH";
  else if (repulsorBurst) rawPose = "REPULSOR";
  else if (claw) rawPose = "CLAW";
  else if (peace) rawPose = "PEACE";
  else if (three) rawPose = "THREE";
  else if (rockOn || shaka) rawPose = "SHAKA";
  else if (thumbsUp) rawPose = "THUMBS_UP";
  else if (thumbsDown) rawPose = "THUMBS_DOWN";
  else if (pointing) rawPose = "POINT";
  else if (fist) rawPose = "FIST";
  else if (palmOpen) rawPose = "OPEN_PALM";

  if (rawPose === st.poseCandidate) {
    st.poseStreak++;
  } else {
    st.poseCandidate = rawPose;
    st.poseStreak = 1;
  }

  let justEnteredPose: HandPoseName | null = null;
  const neededStreak = rawPose === "REPULSOR" || rawPose === "PINCH" ? 1 : 5;
  if (st.poseStreak >= neededStreak && rawPose !== st.confirmedPose) {
    st.confirmedPose = rawPose;
    if (rawPose !== "IDLE") justEnteredPose = rawPose;
  }

  const palmCx = (p5.x + p9.x + p17.x + w0s.x) * 0.25;
  const palmCy = (p5.y + p9.y + p17.y + w0s.y) * 0.25;
  let dx = -(t8.y - t4.y);
  let dy = t8.x - t4.x;
  if (dx * (screenX - (p5.x + p17.x) * 0.5) + dy * (screenY - (p5.y + p17.y) * 0.5) < 0) {
    dx = -dx;
    dy = -dy;
  }
  const dlen = Math.hypot(dx, dy) || 1;

  return {
    index,
    landmarks: lms,
    screenX,
    screenY,
    wristX: w0s.x,
    wristY: w0s.y,
    palmCenterX: palmCx,
    palmCenterY: palmCy,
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
    repulsor: repulsorBurst,
    pose: st.confirmedPose,
    justEnteredPose,
    swipeDir,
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

export function analyzeFaceHUD(
  faceLandmarks: NormalizedLandmark[] | undefined,
  blendshapes: { categoryName: string; score: number }[] | undefined,
  viewW: number,
  viewH: number,
  videoW: number,
  videoH: number,
  st: FaceFilterState,
  nowMs: number
): TrackedFaceHUD {
  if (!faceLandmarks || faceLandmarks.length < 400) {
    return {
      detected: false,
      centerX: viewW * 0.5,
      centerY: viewH * 0.42,
      leftEyeX: viewW * 0.46,
      leftEyeY: viewH * 0.4,
      rightEyeX: viewW * 0.54,
      rightEyeY: viewH * 0.4,
      boxW: 160,
      boxH: 190,
      yawDeg: 0,
      pitchDeg: 0,
      rollDeg: 0,
      blinkLeft: false,
      blinkRight: false,
      browRaised: false,
      nodYes: false,
      shakeNo: false,
    };
  }

  const nose = faceLandmarks[1];
  const noseBridge = faceLandmarks[6];
  const leftTemple = faceLandmarks[234];
  const rightTemple = faceLandmarks[454];
  const forehead = faceLandmarks[10];
  const chin = faceLandmarks[152];
  const lEye = faceLandmarks[159];
  const rEye = faceLandmarks[386];

  const noseSc = mapMirrorScreen(noseBridge, viewW, viewH, videoW, videoH);
  const leSc = mapMirrorScreen(lEye, viewW, viewH, videoW, videoH);
  const reSc = mapMirrorScreen(rEye, viewW, viewH, videoW, videoH);
  const fhSc = mapMirrorScreen(forehead, viewW, viewH, videoW, videoH);
  const chSc = mapMirrorScreen(chin, viewW, viewH, videoW, videoH);
  const ltSc = mapMirrorScreen(leftTemple, viewW, viewH, videoW, videoH);
  const rtSc = mapMirrorScreen(rightTemple, viewW, viewH, videoW, videoH);

  const eyeMidX = (leSc.x + reSc.x) * 0.5;
  const eyeMidY = (leSc.y + reSc.y) * 0.5;
  const faceW = Math.abs(rtSc.x - ltSc.x) || 140;
  const faceH = Math.abs(chSc.y - fhSc.y) || 180;

  // Estimate head yaw, pitch & roll cleanly
  const midTempleX = (leftTemple.x + rightTemple.x) * 0.5;
  const rawYaw = ((nose.x - midTempleX) / Math.max(0.05, Math.abs(rightTemple.x - leftTemple.x))) * 95;
  const midVertY = (forehead.y + chin.y) * 0.5;
  const rawPitch = ((nose.y - midVertY) / Math.max(0.05, Math.abs(chin.y - forehead.y))) * 85;
  const rawRoll = (Math.atan2(reSc.y - leSc.y, reSc.x - leSc.x) * 180) / Math.PI;

  st.smoothYaw += (rawYaw - st.smoothYaw) * 0.35;
  st.smoothPitch += (rawPitch - st.smoothPitch) * 0.35;
  st.smoothRoll += (rawRoll - st.smoothRoll) * 0.35;

  st.pitchHist.push({ ts: nowMs, v: rawPitch });
  st.yawHist.push({ ts: nowMs, v: rawYaw });
  st.pitchHist = st.pitchHist.filter((p) => nowMs - p.ts < 800);
  st.yawHist = st.yawHist.filter((p) => nowMs - p.ts < 800);

  let nodYes = false;
  if (st.pitchHist.length >= 6 && nowMs - st.lastNodT > 1600) {
    const pMin = Math.min(...st.pitchHist.map((x) => x.v));
    const pMax = Math.max(...st.pitchHist.map((x) => x.v));
    if (pMax - pMin > 16) {
      nodYes = true;
      st.lastNodT = nowMs;
      st.pitchHist = [];
    }
  }

  let shakeNo = false;
  if (st.yawHist.length >= 6 && nowMs - st.lastShakeT > 1800) {
    const yMin = Math.min(...st.yawHist.map((x) => x.v));
    const yMax = Math.max(...st.yawHist.map((x) => x.v));
    if (yMax - yMin > 22) {
      shakeNo = true;
      st.lastShakeT = nowMs;
      st.yawHist = [];
    }
  }

  const bsMap = new Map<string, number>();
  if (blendshapes) {
    for (const c of blendshapes) bsMap.set(c.categoryName, c.score);
  }
  const blinkLeft = (bsMap.get("eyeBlinkLeft") || 0) > 0.55;
  const blinkRight = (bsMap.get("eyeBlinkRight") || 0) > 0.55;
  const browRaised = (bsMap.get("browInnerUp") || 0) > 0.45;

  return {
    detected: true,
    centerX: noseSc.x || eyeMidX,
    centerY: eyeMidY,
    leftEyeX: leSc.x,
    leftEyeY: leSc.y,
    rightEyeX: reSc.x,
    rightEyeY: reSc.y,
    boxW: faceW * 1.15,
    boxH: faceH * 1.12,
    yawDeg: st.smoothYaw,
    pitchDeg: st.smoothPitch,
    rollDeg: st.smoothRoll,
    blinkLeft,
    blinkRight,
    browRaised,
    nodYes,
    shakeNo,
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

    ctx.save();
    const boneCol = h.pinched
      ? "rgba(255, 183, 3, 0.92)"
      : h.claw
      ? "rgba(244, 63, 94, 0.92)"
      : h.pose === "REPULSOR" || h.palmOpen
      ? "rgba(255, 145, 0, 0.88)"
      : "rgba(0, 240, 255, 0.82)";

    ctx.strokeStyle = boneCol;
    ctx.lineWidth = 2.2;
    ctx.shadowColor = h.pinched ? "#ffb703" : "#00f0ff";
    ctx.shadowBlur = 10;
    ctx.beginPath();
    for (const [a, b] of HAND_CONNECTIONS) {
      ctx.moveTo(pts[a].x, pts[a].y);
      ctx.lineTo(pts[b].x, pts[b].y);
    }
    ctx.stroke();

    for (let i = 0; i < pts.length; i++) {
      const isTip = i === 4 || i === 8 || i === 12 || i === 16 || i === 20;
      ctx.beginPath();
      ctx.arc(pts[i].x, pts[i].y, isTip ? 4.4 : 2.5, 0, Math.PI * 2);
      ctx.fillStyle = isTip ? "#ffd166" : "#a5f3fc";
      ctx.fill();
    }

    // Iron Man Palm Repulsor Charge Emitter ring on Open Palm
    if (h.palmOpen) {
      const rPalm = Math.max(16, h.palmSpan * 95);
      ctx.beginPath();
      ctx.arc(h.palmCenterX, h.palmCenterY, rPalm, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(255, 200, 60, 0.72)";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(h.palmCenterX, h.palmCenterY, rPalm * 0.48, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(255, 245, 210, 0.42)";
      ctx.fill();
    }

    // Claw aim ray
    if (h.claw) {
      ctx.beginPath();
      ctx.setLineDash([7, 6]);
      ctx.strokeStyle = "rgba(255, 110, 30, 0.9)";
      ctx.lineWidth = 2.2;
      ctx.moveTo(h.screenX, h.screenY);
      ctx.lineTo(h.screenX + h.aimDirX * 680, h.screenY + h.aimDirY * 680);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Compact glowing gesture badge beside wrist
    if (h.pose !== "IDLE") {
      ctx.font = '600 10px "JetBrains Mono", Consolas, monospace';
      ctx.fillStyle = "rgba(255, 215, 100, 0.95)";
      ctx.fillText(h.pose, h.wristX - 24, h.wristY + 20);
    }

    ctx.restore();
  }
}

export function drawStarkVisorFaceHUD(
  ctx: CanvasRenderingContext2D,
  face: TrackedFaceHUD,
  nowMs: number
): void {
  if (!face.detected) return;
  ctx.save();
  const hw = face.boxW * 0.56;
  const hh = face.boxH * 0.56;
  const cx = face.centerX;
  const cy = face.centerY;
  const len = 18;

  // Translucent cyan corner brackets around Stark user face
  ctx.strokeStyle = face.browRaised ? "rgba(255, 183, 3, 0.72)" : "rgba(0, 240, 255, 0.48)";
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  // Top-left
  ctx.moveTo(cx - hw, cy - hh + len);
  ctx.lineTo(cx - hw, cy - hh);
  ctx.lineTo(cx - hw + len, cy - hh);
  // Top-right
  ctx.moveTo(cx + hw - len, cy - hh);
  ctx.lineTo(cx + hw, cy - hh);
  ctx.lineTo(cx + hw, cy - hh + len);
  // Bottom-left
  ctx.moveTo(cx - hw, cy + hh - len);
  ctx.lineTo(cx - hw, cy + hh);
  ctx.lineTo(cx - hw + len, cy + hh);
  // Bottom-right
  ctx.moveTo(cx + hw - len, cy + hh);
  ctx.lineTo(cx + hw, cy + hh);
  ctx.lineTo(cx + hw, cy + hh - len);
  ctx.stroke();

  // Micro retinal ring over eyes
  const spin = nowMs * 0.0018;
  for (const [ex, ey, isBlink] of [
    [face.leftEyeX, face.leftEyeY, face.blinkLeft] as const,
    [face.rightEyeX, face.rightEyeY, face.blinkRight] as const,
  ]) {
    ctx.beginPath();
    ctx.arc(ex, ey, isBlink ? 6 : 12, spin, spin + Math.PI * 1.45);
    ctx.strokeStyle = isBlink ? "rgba(255, 183, 3, 0.85)" : "rgba(0, 240, 255, 0.42)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }

  ctx.font = '600 9.5px "JetBrains Mono", Consolas, monospace';
  ctx.fillStyle = "rgba(165, 243, 252, 0.85)";
  ctx.fillText(
    `ID: STARK_SIR · YAW:${face.yawDeg.toFixed(0)}° PITCH:${face.pitchDeg.toFixed(0)}°`,
    cx - hw,
    cy - hh - 7
  );
  ctx.restore();
}
