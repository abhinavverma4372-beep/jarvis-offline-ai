import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import {
  Camera,
  Eraser,
  Hand,
  HelpCircle,
  Layers,
  Mic,
  PenTool,
  RefreshCw,
  Shield,
  Sparkles,
  Terminal,
  Zap,
} from "lucide-react";
import { FaceLandmarker, HandLandmarker } from "@mediapipe/tasks-vision";
import { audioFx } from "../utils/audioFx";
import {
  analyzeFaceHUD,
  analyzeSingleHand,
  CamDeviceItem,
  createFaceFilterState,
  createHandFilterState,
  drawCyberHandOverlay,
  drawStarkVisorFaceHUD,
  FaceFilterState,
  getSharedFaceLandmarker,
  getSharedHandLandmarker,
  HandFilterState,
  HandPoseName,
  startResilientCamera,
  TrackedFaceHUD,
  TrackedHand,
} from "../utils/handTracker";

interface TelemetryData {
  cpu_percent: number;
  ram_percent: number;
  disk_percent: number;
  battery_percent: number | null;
  gpu_name?: string;
  gpu_percent?: number | null;
  gpu_temp_c?: number | null;
  gpu_mem_used_mb?: number | null;
  gpu_mem_total_mb?: number | null;
  active_window?: string;
}

interface AirStageViewProps {
  speaking: boolean;
  listening: boolean;
  telemetry: TelemetryData;
  lastReply: string;
  phoneConnected: boolean;
  phoneModel?: string;
  onRunCommand: (text: string) => void;
  onToggleMic: () => void;
  onOpenFull3D: (modelName: string) => void;
}

type AirHoloStyle = "cyan" | "gold" | "armor";

interface AirExplodePart {
  mesh: THREE.Mesh;
  home: THREE.Vector3;
  dir: THREE.Vector3;
  lag: number;
}

interface Shockwave {
  x: number;
  y: number;
  r: number;
  maxR: number;
  alpha: number;
}

interface AirModelCanvasProps {
  url: string;
  holoStyle: AirHoloStyle;
  yaw: number;
  pitch: number;
  roll: number;
  explode: number;
  speaking: boolean;
}

function makeAirHoloMat(hex: number, uniforms: { uTime: { value: number } }) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(hex) },
      uTime: uniforms.uTime,
    },
    vertexShader: `
      varying vec3 vN;
      varying vec3 vPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vPos = wp.xyz;
        vec3 wn = mat3(modelMatrix) * normal;
        vN = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uTime;
      varying vec3 vN;
      varying vec3 vPos;
      void main() {
        vec3 vd = cameraPosition - vPos;
        vec3 vdir = length(vd) > 0.0001 ? normalize(vd) : vec3(0.0, 0.0, 1.0);
        float ndv = clamp(abs(dot(vdir, normalize(vN))), 0.0, 0.9999);
        float fresnel = pow(1.0 - ndv, 2.05);
        float sweep = exp(-abs(vPos.y - sin(uTime * 1.6) * 1.2) * 8.0) * 0.55;
        float scan = 0.86 + 0.14 * sin(vPos.y * 54.0 - uTime * 5.0);
        float a = clamp(0.11 + fresnel * 0.78 + sweep, 0.09, 0.95);
        gl_FragColor = vec4(uColor * (0.48 + fresnel * 1.25 + sweep) * scan, a);
      }
    `,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
}

function AirModelCanvas({ url, holoStyle, yaw, pitch, roll, explode, speaking }: AirModelCanvasProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const propsRef = useRef({ holoStyle, yaw, pitch, roll, explode, speaking });
  propsRef.current = { holoStyle, yaw, pitch, roll, explode, speaking };

  const rigRef = useRef<{
    root: THREE.Object3D | null;
    origMats: WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>;
    parts: AirExplodePart[];
    exCurr: number;
    uniforms: { uTime: { value: number } };
  }>({
    root: null,
    origMats: new WeakMap(),
    parts: [],
    exCurr: 0,
    uniforms: { uTime: { value: 0 } },
  });

  useEffect(() => {
    const el = hostRef.current;
    if (!el) return;
    const size = 250;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(size, size);
    renderer.setClearColor(0x000000, 0);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.96;
    el.innerHTML = "";
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.72;

    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 40);
    camera.position.set(0, 0.25, 4.4);

    scene.add(new THREE.AmbientLight(0xffffff, 0.45));
    const key = new THREE.DirectionalLight(0xfff4e0, 1.7);
    key.position.set(3, 4, 4);
    const rim = new THREE.DirectionalLight(0x00e5ff, 1.2);
    rim.position.set(-3, 2, -3);
    scene.add(key, rim);

    const modelHolder = new THREE.Group();
    scene.add(modelHolder);

    const applyMat = (mode: AirHoloStyle) => {
      const r = rigRef.current.root;
      if (!r) return;
      const mat =
        mode === "cyan"
          ? makeAirHoloMat(0x00e5ff, rigRef.current.uniforms)
          : mode === "gold"
          ? makeAirHoloMat(0xff941a, rigRef.current.uniforms)
          : null;
      r.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const m = obj as THREE.Mesh;
          if (mat) {
            if (!rigRef.current.origMats.has(m)) rigRef.current.origMats.set(m, m.material);
            m.material = mat;
          } else {
            const orig = rigRef.current.origMats.get(m);
            if (orig) m.material = orig;
          }
        }
      });
    };

    const loader = new GLTFLoader();
    loader.load(url, (gltf) => {
      const root = gltf.scene;
      const b = new THREE.Box3().setFromObject(root);
      if (!b.isEmpty()) {
        const sVec = b.getSize(new THREE.Vector3());
        const mDim = Math.max(sVec.x, sVec.y, sVec.z) || 1;
        const c = b.getCenter(new THREE.Vector3());
        const sc = 2.35 / mDim;
        root.scale.setScalar(sc);
        root.position.set(-c.x * sc, -c.y * sc, -c.z * sc);
      }
      root.updateMatrixWorld(true);
      const parts: AirExplodePart[] = [];
      const pb = new THREE.Box3();
      const pc = new THREE.Vector3();
      const rc = new THREE.Vector3();
      new THREE.Box3().setFromObject(root).getCenter(rc);

      root.traverse((obj) => {
        if (!(obj as THREE.Mesh).isMesh) return;
        const m = obj as THREE.Mesh;
        if (!m.geometry.attributes.normal) m.geometry.computeVertexNormals();
        rigRef.current.origMats.set(m, m.material);
        try {
          pb.setFromObject(m);
          if (!pb.isEmpty()) {
            pb.getCenter(pc);
            const dir = pc.clone().sub(rc);
            if (dir.length() < 0.02) dir.set(0, 1, 0);
            else dir.normalize();
            dir.divideScalar(root.scale.x || 1);
            parts.push({ mesh: m, home: m.position.clone(), dir, lag: pb.getSize(new THREE.Vector3()).length() });
          }
        } catch {
          /* ignore */
        }
      });
      parts.sort((a, b2) => b2.lag - a.lag);
      parts.forEach((p, idx) => {
        p.lag = parts.length > 1 ? (0.3 * idx) / (parts.length - 1) : 0;
      });
      rigRef.current.parts = parts;
      rigRef.current.root = root;
      modelHolder.add(root);
      applyMat(propsRef.current.holoStyle);
    });

    let lastStyle = propsRef.current.holoStyle;
    let rafId = 0;
    let lastT = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      const { holoStyle: st, yaw: yw, pitch: pt, roll: rl, explode: ex, speaking: spk } = propsRef.current;
      rigRef.current.uniforms.uTime.value = now * 0.001;

      if (st !== lastStyle) {
        lastStyle = st;
        applyMat(st);
      }

      modelHolder.rotation.y += dt * (spk ? 1.5 : 0.45);
      if (rigRef.current.root) {
        rigRef.current.root.rotation.y = yw;
        rigRef.current.root.rotation.x = pt;
        rigRef.current.root.rotation.z = rl;
      }

      rigRef.current.exCurr += (ex - rigRef.current.exCurr) * Math.min(1, dt * 7);
      const val = rigRef.current.exCurr;
      for (const p of rigRef.current.parts) {
        const eff = Math.max(0, Math.min(1, (val - p.lag) / Math.max(0.25, 1 - p.lag)));
        p.mesh.position.copy(p.home).addScaledVector(p.dir, eff * 0.42);
      }

      renderer.render(scene, camera);
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(rafId);
      envTex.dispose();
      pmrem.dispose();
      renderer.dispose();
    };
  }, [url]);

  return <div ref={hostRef} className="air-model-webgl" />;
}

interface AirBoardItem {
  id: string;
  kind: "widget" | "orb" | "model" | "card";
  title: string;
  x: number;
  y: number;
  scale: number;
  yaw: number;
  pitch: number;
  roll: number;
  explode: number;
  modelUrl?: string;
  body?: string;
  action?: () => void;
  strain?: number;
  spinLocked?: boolean;
}

const PRESET_PROPS = [
  { title: "Iron Man Mark 85", url: "/api/generated/models/iron_man_mark_85.glb" },
  { title: "Hulkbuster Mk 44", url: "/api/generated/models/hulkbuster.glb" },
  { title: "F-22 Fighter Jet", url: "/api/generated/models/fighter_jet.glb" },
  { title: "Quantum Core", url: "/api/generated/models/quantum_core.glb" },
  { title: "Arc Reactor Mk VII", url: "/api/generated/models/arc_reactor_mk_vii.glb" },
  { title: "Aero Supercar", url: "/api/generated/models/sports_car.glb" },
  { title: "Heavy Rocket", url: "/api/generated/models/rocket.glb" },
];

const GESTURE_GUIDE: { gesture: string; effect: string }[] = [
  { gesture: "Pinch + Drag", effect: "Grab & glide holograms / glass cards" },
  { gesture: "Hold Pinch 0.7s", effect: "Lock 3D Rotate in mid-air" },
  { gesture: "Two-Hand Pinch Stretch", effect: "Scale size + Twist-Roll angle" },
  { gesture: "Empty Pinch Drag", effect: "Scrub Exploded View 0–100%" },
  { gesture: "Two-Hand Pull Apart", effect: "Instant Stark Suit Exploded View" },
  { gesture: "Two-Hand Clap", effect: "Clear stage & center Core Ring" },
  { gesture: "Open Palm Thrust", effect: "Fire Iron Man Repulsor Shockwave" },
  { gesture: "Claw -> Aim -> Snap", effect: "Force-Pull item from across room" },
  { gesture: "Peace Sign (✌️)", effect: "Cycle Spectrum (Cyan / Gold / Armor)" },
  { gesture: "Shaka / Rock (🤘)", effect: "Switch next Iron Man / Stark 3D asset" },
  { gesture: "Thumbs Up (👍)", effect: "Approve & capture PC Screenshot" },
  { gesture: "Thumbs Down (👎)", effect: "Assemble all exploded models" },
  { gesture: "3 Fingers Up", effect: "Toggle Voice Listening Mic ON/OFF" },
  { gesture: "Head Nod / Shake", effect: "Nod = Next Model · Shake = Assemble" },
];

export function AirStageView({
  speaking,
  listening,
  telemetry,
  lastReply,
  phoneConnected,
  phoneModel,
  onRunCommand,
  onToggleMic,
  onOpenFull3D,
}: AirStageViewProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const [camActive, setCamActive] = useState(true);
  const [suitHudOn, setSuitHudOn] = useState(true);
  const [camError, setCamError] = useState("");
  const [cameras, setCameras] = useState<CamDeviceItem[]>([]);
  const [camIdx, setCamIdx] = useState(0);
  const [holoStyle, setHoloStyle] = useState<AirHoloStyle>("cyan");
  const [airDrawOn, setAirDrawOn] = useState(false);
  const [showDebug, setShowDebug] = useState(false);
  const [showGuide, setShowGuide] = useState(false);
  const [propCursorIdx, setPropCursorIdx] = useState(0);
  const [activePose, setActivePose] = useState<HandPoseName>("IDLE");
  const [gestureBanner, setGestureBanner] = useState(
    "STARK VISOR ONLINE · Pinch · Claw Force-Pull · Peace=Mode · Shaka=Next · Repulsor=Palm Thrust"
  );
  const [debugText, setDebugText] = useState("");
  const [orbsOpen, setOrbsOpen] = useState(false);
  const [faceState, setFaceState] = useState<TrackedFaceHUD>({
    detected: false,
    centerX: 640,
    centerY: 360,
    leftEyeX: 600,
    leftEyeY: 350,
    rightEyeX: 680,
    rightEyeY: 350,
    boxW: 160,
    boxH: 180,
    yawDeg: 0,
    pitchDeg: 0,
    rollDeg: 0,
    blinkLeft: false,
    blinkRight: false,
    browRaised: false,
    nodYes: false,
    shakeNo: false,
  });

  const [items, setItems] = useState<AirBoardItem[]>(() => {
    const cx = typeof window !== "undefined" ? window.innerWidth * 0.5 : 640;
    const cy = typeof window !== "undefined" ? window.innerHeight * 0.48 : 380;
    return [
      {
        id: "core-ring",
        kind: "widget",
        title: "J.A.R.V.I.S.",
        x: cx * 0.42,
        y: cy,
        scale: 1,
        yaw: 0,
        pitch: 0,
        roll: 0,
        explode: 0,
      },
      {
        id: "model-mk85",
        kind: "model",
        title: "Iron Man Mark 85",
        modelUrl: "/api/generated/models/iron_man_mark_85.glb",
        x: cx * 1.12,
        y: cy,
        scale: 1.05,
        yaw: 0.35,
        pitch: 0.08,
        roll: 0,
        explode: 0,
      },
      {
        id: "card-sys",
        kind: "card",
        title: "STARK TELEMETRY",
        x: cx * 1.68,
        y: cy * 0.72,
        scale: 0.92,
        yaw: 0,
        pitch: 0,
        roll: 0,
        explode: 0,
      },
    ];
  });

  const itemsRef = useRef(items);
  itemsRef.current = items;
  const laserStrokesRef = useRef<{ x: number; y: number }[][]>([]);
  const shockwavesRef = useRef<Shockwave[]>([]);
  const drawingStrokeRef = useRef<boolean[]>([false, false]);
  const airDrawRef = useRef(airDrawOn);
  airDrawRef.current = airDrawOn;
  const suitHudRef = useRef(suitHudOn);
  suitHudRef.current = suitHudOn;
  const propIdxRef = useRef(propCursorIdx);
  propIdxRef.current = propCursorIdx;

  const dragMouseRef = useRef<{
    id: string;
    ox: number;
    oy: number;
    rotate: boolean;
    sx: number;
    sy: number;
    baseYaw: number;
    basePitch: number;
  } | null>(null);

  useEffect(() => {
    audioFx.playHudBoot();
  }, []);

  const cycleHoloStyle = () => {
    setHoloStyle((s) => (s === "cyan" ? "gold" : s === "gold" ? "armor" : "cyan"));
    audioFx.playModeSwitch();
  };

  const cycleShowcaseProp = () => {
    const nextIdx = (propIdxRef.current + 1) % PRESET_PROPS.length;
    setPropCursorIdx(nextIdx);
    const chosen = PRESET_PROPS[nextIdx];
    audioFx.playBloom();
    setItems((cur) => {
      const idx = cur.findIndex((it) => it.kind === "model");
      if (idx >= 0) {
        const copy = [...cur];
        copy[idx] = { ...copy[idx], title: chosen.title, modelUrl: chosen.url, explode: 0 };
        return copy;
      }
      return [
        ...cur,
        {
          id: `model-${Date.now()}`,
          kind: "model",
          title: chosen.title,
          modelUrl: chosen.url,
          x: window.innerWidth * 0.52,
          y: window.innerHeight * 0.48,
          scale: 1,
          yaw: 0.3,
          pitch: 0.06,
          roll: 0,
          explode: 0,
        },
      ];
    });
    setGestureBanner(`Projected Stark Schematic: ${chosen.title}`);
  };

  const toggleOrbs = () => {
    audioFx.playBloom();
    setOrbsOpen((prev) => {
      const next = !prev;
      setItems((cur) => {
        const cleaned = cur.filter((it) => it.kind !== "orb");
        if (!next) return cleaned;
        const ring = cleaned.find((it) => it.id === "core-ring") || { x: 280, y: 360 };
        const orbDefs = [
          { title: "Mark 85", modelUrl: "/api/generated/models/iron_man_mark_85.glb" },
          { title: "Hulkbuster", modelUrl: "/api/generated/models/hulkbuster.glb" },
          { title: "Fighter Jet", modelUrl: "/api/generated/models/fighter_jet.glb" },
          { title: "Quantum Core", modelUrl: "/api/generated/models/quantum_core.glb" },
          { title: "Arc Reactor", modelUrl: "/api/generated/models/arc_reactor_mk_vii.glb" },
          { title: "Screen Scan", cmd: "What is on my screen?" },
        ];
        const spawned: AirBoardItem[] = orbDefs.map((o, idx) => {
          const ang = -Math.PI * 0.48 + (idx / (orbDefs.length - 1)) * Math.PI * 1.15;
          const r = 175;
          return {
            id: `orb-${idx}-${Date.now()}`,
            kind: "orb",
            title: o.title,
            x: ring.x + Math.cos(ang) * r,
            y: ring.y + Math.sin(ang) * r,
            scale: 1,
            yaw: 0,
            pitch: 0,
            roll: 0,
            explode: 0,
            action: () => {
              if ("cmd" in o && o.cmd) {
                onRunCommand(o.cmd);
                spawnGlassCard("SCREEN VISION", "Scanning screen via WinRT OCR + Ollama...");
              } else {
                const mUrl = ("modelUrl" in o ? o.modelUrl : PRESET_PROPS[0].url) || PRESET_PROPS[0].url;
                spawnModelOnBoard(o.title, mUrl);
              }
            },
          };
        });
        return [...cleaned, ...spawned];
      });
      return next;
    });
  };

  function spawnModelOnBoard(title: string, modelUrl: string) {
    audioFx.playBloom();
    setItems((cur) => {
      const cx = window.innerWidth * 0.52 + (Math.random() - 0.5) * 90;
      const cy = window.innerHeight * 0.46 + (Math.random() - 0.5) * 70;
      const next: AirBoardItem = {
        id: `model-${Date.now()}`,
        kind: "model",
        title,
        modelUrl,
        x: cx,
        y: cy,
        scale: 1.0,
        yaw: 0.3,
        pitch: 0.06,
        roll: 0,
        explode: 0,
      };
      return [...cur.filter((k) => k.id !== "empty"), next].slice(-9);
    });
  }

  function spawnGlassCard(title: string, body: string) {
    audioFx.playGrab();
    setItems((cur) => [
      ...cur.slice(-8),
      {
        id: `card-${Date.now()}`,
        kind: "card",
        title,
        body,
        x: window.innerWidth * 0.68,
        y: window.innerHeight * 0.42,
        scale: 0.95,
        yaw: 0,
        pitch: 0,
        roll: 0,
        explode: 0,
      },
    ]);
  }

  function resetAirBoard() {
    audioFx.playClapReset();
    laserStrokesRef.current = [];
    setOrbsOpen(false);
    const cx = window.innerWidth * 0.5;
    const cy = window.innerHeight * 0.48;
    setItems([
      {
        id: "core-ring",
        kind: "widget",
        title: "J.A.R.V.I.S.",
        x: cx,
        y: cy,
        scale: 1,
        yaw: 0,
        pitch: 0,
        roll: 0,
        explode: 0,
      },
    ]);
    setGestureBanner("Clap / Reset -> Core Ring Center Stage");
  }

  async function initCameraStream(deviceId?: string | null) {
    const vid = videoRef.current;
    if (!vid) return;
    setCamError("");
    try {
      const res = await startResilientCamera(vid, deviceId);
      setCameras(res.devices);
      setCamIdx(res.activeIndex);
      if (deviceId) localStorage.setItem("jarvis-cam-id", deviceId);
      setGestureBanner(`Mark 85 AR Visor Online (${res.label}) — All 13 Hand + Head Gestures Active`);
    } catch (err) {
      setCamError(err instanceof Error ? err.message : "Camera unavailable — mouse spatial mode active");
    }
  }

  function cycleNextCamera() {
    if (cameras.length < 2) {
      setGestureBanner("Only one webcam detected");
      return;
    }
    const nextIdx = (camIdx + 1) % cameras.length;
    setCamIdx(nextIdx);
    initCameraStream(cameras[nextIdx].deviceId);
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT") return;
      if (e.key === "r" || e.key === "R") resetAirBoard();
      if (e.key === "c" || e.key === "C") cycleNextCamera();
      if (e.key === "d" || e.key === "D") setShowDebug((v) => !v);
      if (e.key === "h" || e.key === "H") setSuitHudOn((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // Main Multimodal Barehands Hand + Face Landmarker Loop
  useEffect(() => {
    if (!camActive) {
      if (videoRef.current?.srcObject) {
        (videoRef.current.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
        videoRef.current.srcObject = null;
      }
      return;
    }

    let cancelled = false;
    let rafId = 0;
    const filters: [HandFilterState, HandFilterState] = [createHandFilterState(), createHandFilterState()];
    const faceFilter: FaceFilterState = createFaceFilterState();
    let lastVidTime = -1;
    let clapHist: { ts: number; d: number }[] = [];
    let lastClapT = 0;
    let pullApartBase: number | null = null;
    let lastPullApartT = 0;
    let fpsCount = 0;
    let fpsT0 = performance.now();
    let measuredFps = 0;
    let frameIdx = 0;
    let lastFaceHud: TrackedFaceHUD | null = null;

    const grabs: Record<
      number,
      {
        itemId: string;
        ox: number;
        oy: number;
        startX: number;
        startY: number;
        startT: number;
        holdStartT: number;
        holdAnchorX: number;
        holdAnchorY: number;
        spinLatch: boolean;
        baseYaw: number;
        basePitch: number;
      } | null
    > = { 0: null, 1: null };
    let twoHandScale: { itemId: string; d0: number; s0: number; ang0: number; r0: number } | null = null;
    let emptyScrub: { itemId: string; startX: number; baseEx: number; engaged: boolean } | null = null;
    const clawState: Record<number, { targetId: string | null; strainStart: number }> = {
      0: { targetId: null, strainStart: 0 },
      1: { targetId: null, strainStart: 0 },
    };

    (async () => {
      await initCameraStream(localStorage.getItem("jarvis-cam-id"));
      if (cancelled) return;
      let handLm: HandLandmarker | null = null;
      let faceLm: FaceLandmarker | null = null;
      try {
        handLm = await getSharedHandLandmarker();
      } catch (err) {
        if (!cancelled) {
          setCamError(`Hand tracker load note: ${err instanceof Error ? err.message : String(err)}`);
        }
        return;
      }
      // FaceLandmarker loads asynchronously as optional visor enhancer
      getSharedFaceLandmarker()
        .then((fl) => {
          if (!cancelled) faceLm = fl;
        })
        .catch(() => {});

      const loop = () => {
        if (cancelled) return;
        const vid = videoRef.current;
        const canvas = overlayCanvasRef.current;
        const stage = stageRef.current;
        if (vid && canvas && stage && vid.readyState >= 2) {
          const vw = stage.clientWidth || window.innerWidth;
          const vh = stage.clientHeight || window.innerHeight;
          if (canvas.width !== vw || canvas.height !== vh) {
            canvas.width = vw;
            canvas.height = vh;
          }
          const ctx = canvas.getContext("2d");
          if (ctx) {
            ctx.clearRect(0, 0, vw, vh);

            // Render Repulsor Shockwaves on Canvas
            if (shockwavesRef.current.length) {
              ctx.save();
              for (const sw of shockwavesRef.current) {
                sw.r += 24;
                sw.alpha *= 0.91;
                ctx.beginPath();
                ctx.arc(sw.x, sw.y, sw.r, 0, Math.PI * 2);
                ctx.strokeStyle = `rgba(255, 190, 50, ${sw.alpha})`;
                ctx.lineWidth = 4;
                ctx.stroke();

                ctx.beginPath();
                ctx.arc(sw.x, sw.y, sw.r * 0.68, 0, Math.PI * 2);
                ctx.strokeStyle = `rgba(0, 240, 255, ${sw.alpha * 0.8})`;
                ctx.lineWidth = 2;
                ctx.stroke();
              }
              shockwavesRef.current = shockwavesRef.current.filter((sw) => sw.alpha > 0.04 && sw.r < sw.maxR);
              ctx.restore();
            }

            // Render Air Laser Sketch Strokes
            if (laserStrokesRef.current.length) {
              ctx.save();
              ctx.lineCap = "round";
              ctx.lineJoin = "round";
              ctx.strokeStyle = "#00f0ff";
              ctx.shadowColor = "#00f0ff";
              ctx.shadowBlur = 14;
              ctx.lineWidth = 4;
              for (const stroke of laserStrokesRef.current) {
                if (stroke.length < 2) continue;
                ctx.beginPath();
                ctx.moveTo(stroke[0].x, stroke[0].y);
                for (let k = 1; k < stroke.length; k++) ctx.lineTo(stroke[k].x, stroke[k].y);
                ctx.stroke();
              }
              ctx.restore();
            }

            if (vid.currentTime !== lastVidTime && handLm) {
              lastVidTime = vid.currentTime;
              const now = performance.now();
              frameIdx++;
              fpsCount++;
              if (now - fpsT0 >= 1000) {
                measuredFps = fpsCount;
                fpsCount = 0;
                fpsT0 = now;
              }

              // Run Face/Head tracking every 2nd video frame for blazing 60fps smoothness
              if (faceLm && suitHudRef.current && frameIdx % 2 === 0) {
                try {
                  const fRes = faceLm.detectForVideo(vid, now);
                  const fLms = fRes.faceLandmarks?.[0];
                  const fBs = fRes.faceBlendshapes?.[0]?.categories;
                  lastFaceHud = analyzeFaceHUD(fLms, fBs, vw, vh, vid.videoWidth, vid.videoHeight, faceFilter, now);
                  setFaceState(lastFaceHud);
                  if (lastFaceHud.nodYes) {
                    audioFx.playNodConfirm();
                    cycleShowcaseProp();
                    setGestureBanner("HEAD NOD -> Cycling Next Stark Hologram");
                  } else if (lastFaceHud.shakeNo) {
                    audioFx.playShakeCancel();
                    setItems((cur) => cur.map((k) => (k.kind === "model" ? { ...k, explode: 0 } : k)));
                    setGestureBanner("HEAD SHAKE -> Assembling Hologram");
                  }
                } catch {
                  /* ignore transient face errors */
                }
              }

              if (lastFaceHud && suitHudRef.current) {
                drawStarkVisorFaceHUD(ctx, lastFaceHud, now);
              }

              const res = handLm.detectForVideo(vid, now);
              const rawHands = (res.landmarks || []).slice(0, 2);
              const tracked: TrackedHand[] = rawHands.map((lms, idx) =>
                analyzeSingleHand(idx, lms, vw, vh, vid.videoWidth, vid.videoHeight, filters[idx], now)
              );

              drawCyberHandOverlay(ctx, tracked, vw, vh, vid.videoWidth, vid.videoHeight);

              for (const h of tracked) {
                ctx.save();
                ctx.beginPath();
                ctx.arc(h.screenX, h.screenY, h.pinched ? 12 : 20, 0, Math.PI * 2);
                ctx.strokeStyle = h.pinched ? "#ffb703" : "#00f0ff";
                ctx.lineWidth = h.pinched ? 3 : 2;
                ctx.stroke();
                ctx.restore();
              }

              const curItems = [...itemsRef.current];
              let mutated = false;

              if (tracked.length) {
                setActivePose(tracked[0].pose);
              } else {
                setActivePose("IDLE");
              }

              // Two-Hand Interactions: CLAP (reset) & PULL APART (Explode!)
              if (tracked.length === 2 && !tracked[0].pinched && !tracked[1].pinched) {
                const handDist =
                  Math.hypot(tracked[0].palmCenterX - tracked[1].palmCenterX, tracked[0].palmCenterY - tracked[1].palmCenterY) /
                  Math.max(40, vw);
                clapHist.push({ ts: now, d: handDist });
                clapHist = clapHist.filter((s) => now - s.ts < 550);
                const maxD = Math.max(...clapHist.map((s) => s.d));
                if (maxD > 0.25 && handDist < 0.08 && now - lastClapT > 1800) {
                  lastClapT = now;
                  clapHist = [];
                  resetAirBoard();
                }

                // Dual Pull Apart: two open hands spread apart rapidly -> EXPLODE!
                if (tracked[0].palmOpen && tracked[1].palmOpen) {
                  if (pullApartBase === null && handDist < 0.22) {
                    pullApartBase = handDist;
                  } else if (pullApartBase !== null && handDist - pullApartBase > 0.22 && now - lastPullApartT > 1500) {
                    lastPullApartT = now;
                    pullApartBase = null;
                    audioFx.playSnapPull();
                    for (const it of curItems) {
                      if (it.kind === "model") it.explode = 1;
                    }
                    mutated = true;
                    setGestureBanner("TWO-HAND PULL APART -> STARK EXPLODED SCHEMATIC!");
                  }
                } else {
                  pullApartBase = null;
                }
              } else {
                clapHist = [];
                pullApartBase = null;
              }

              const hitAt = (sx: number, sy: number): AirBoardItem | undefined => {
                for (let idx = curItems.length - 1; idx >= 0; idx--) {
                  const it = curItems[idx];
                  const halfW = it.kind === "widget" ? 90 * it.scale : it.kind === "orb" ? 56 * it.scale : 145 * it.scale;
                  const halfH = it.kind === "widget" ? 90 * it.scale : it.kind === "orb" ? 56 * it.scale : 145 * it.scale;
                  if (Math.abs(sx - it.x) < halfW && Math.abs(sy - it.y) < halfH) {
                    return it;
                  }
                }
                return undefined;
              };

              // Two-Hand Pinch Stretch + Roll Steering Tilt
              if (tracked.length === 2 && tracked[0].pinched && tracked[1].pinched) {
                const midX = (tracked[0].screenX + tracked[1].screenX) * 0.5;
                const midY = (tracked[0].screenY + tracked[1].screenY) * 0.5;
                const target =
                  (grabs[0] && curItems.find((k) => k.id === grabs[0]!.itemId)) ||
                  (grabs[1] && curItems.find((k) => k.id === grabs[1]!.itemId)) ||
                  hitAt(midX, midY) ||
                  curItems.find((k) => k.kind === "model");
                if (target) {
                  const dist = Math.hypot(tracked[0].screenX - tracked[1].screenX, tracked[0].screenY - tracked[1].screenY);
                  const ang = Math.atan2(tracked[1].screenY - tracked[0].screenY, tracked[1].screenX - tracked[0].screenX);
                  if (!twoHandScale || twoHandScale.itemId !== target.id) {
                    twoHandScale = { itemId: target.id, d0: Math.max(30, dist), s0: target.scale, ang0: ang, r0: target.roll };
                    setGestureBanner(`Two-Hand Stretch & Roll -> ${target.title}`);
                  } else {
                    target.scale = Math.max(0.45, Math.min(2.6, twoHandScale.s0 * (dist / twoHandScale.d0)));
                    target.roll = twoHandScale.r0 + (ang - twoHandScale.ang0) * 0.7;
                    mutated = true;
                  }
                }
              } else {
                twoHandScale = null;
              }

              // Per-Hand Gestures (13 Full Gestures!)
              for (const h of tracked) {
                // 1. Repulsor Blast Shockwave on palm thrust
                if (h.repulsor) {
                  audioFx.playRepulsorBlast();
                  shockwavesRef.current.push({ x: h.palmCenterX, y: h.palmCenterY, r: 22, maxR: Math.max(vw, vh) * 0.6, alpha: 0.95 });
                  for (const it of curItems) {
                    if (it.kind === "model") {
                      it.yaw += 1.65;
                      it.explode = it.explode > 0.4 ? 0 : 0.75;
                    }
                  }
                  mutated = true;
                  setGestureBanner("IRON MAN REPULSOR BLAST -> SHOCKWAVE IMPACT!");
                }

                // 2. Discrete Pose Commands on fresh entry
                if (h.justEnteredPose === "PEACE") {
                  cycleHoloStyle();
                  setGestureBanner("PEACE ✌️ -> Cycled Hologram Render Spectrum");
                } else if (h.justEnteredPose === "SHAKA") {
                  cycleShowcaseProp();
                } else if (h.justEnteredPose === "THREE") {
                  audioFx.playTargetLock();
                  onToggleMic();
                  setGestureBanner("3 FINGERS -> Toggled J.A.R.V.I.S. Voice Microphone!");
                } else if (h.justEnteredPose === "THUMBS_UP") {
                  audioFx.playNodConfirm();
                  onRunCommand("take screenshot");
                  setGestureBanner("THUMBS UP 👍 -> Stark Approval / Screenshot Captured!");
                } else if (h.justEnteredPose === "THUMBS_DOWN") {
                  audioFx.playShakeCancel();
                  for (const it of curItems) {
                    if (it.kind === "model") it.explode = 0;
                  }
                  mutated = true;
                  setGestureBanner("THUMBS DOWN 👎 -> Assembled Schematic Components");
                }

                // 3. Swipe Left / Right -> Carousel Model Switch
                if (h.swipeDir) {
                  cycleShowcaseProp();
                  setGestureBanner(`SWIPE ${h.swipeDir.toUpperCase()} -> Switched Hologram`);
                }

                // 4. Pointing Air Draw Laser Trail
                if (airDrawRef.current && h.pointing) {
                  if (!drawingStrokeRef.current[h.index]) {
                    laserStrokesRef.current.push([{ x: h.indexTipX, y: h.indexTipY }]);
                    drawingStrokeRef.current[h.index] = true;
                  } else {
                    const st = laserStrokesRef.current[laserStrokesRef.current.length - 1];
                    st?.push({ x: h.indexTipX, y: h.indexTipY });
                  }
                } else {
                  drawingStrokeRef.current[h.index] = false;
                }

                // 5. Pinch Grab / 3D Rotate / Empty Explode Scrub
                if (h.pinched && !h.wasPinched && h.speedPx < 900) {
                  const target = hitAt(h.screenX, h.screenY);
                  if (target) {
                    audioFx.playGrab();
                    grabs[h.index] = {
                      itemId: target.id,
                      ox: target.x - h.screenX,
                      oy: target.y - h.screenY,
                      startX: h.screenX,
                      startY: h.screenY,
                      startT: now,
                      holdStartT: now,
                      holdAnchorX: h.screenX,
                      holdAnchorY: h.screenY,
                      spinLatch: false,
                      baseYaw: target.yaw,
                      basePitch: target.pitch,
                    };
                    setGestureBanner(`Pinched ${target.title}`);
                  } else {
                    const lastMod = [...curItems].reverse().find((k) => k.kind === "model");
                    if (lastMod) {
                      emptyScrub = {
                        itemId: lastMod.id,
                        startX: h.screenX,
                        baseEx: lastMod.explode,
                        engaged: false,
                      };
                    }
                  }
                } else if (h.pinched && grabs[h.index]) {
                  const g = grabs[h.index]!;
                  const target = curItems.find((k) => k.id === g.itemId);
                  if (target && !twoHandScale) {
                    if (target.kind === "model" && !g.spinLatch) {
                      const movedSinceAnchor = Math.hypot(h.screenX - g.holdAnchorX, h.screenY - g.holdAnchorY);
                      if (movedSinceAnchor > 34) {
                        g.holdStartT = now;
                        g.holdAnchorX = h.screenX;
                        g.holdAnchorY = h.screenY;
                      } else if (now - g.holdStartT > 680) {
                        g.spinLatch = true;
                        target.spinLocked = true;
                        g.baseYaw = target.yaw;
                        g.basePitch = target.pitch;
                        g.startX = h.screenX;
                        g.startY = h.screenY;
                        audioFx.playModeSwitch();
                        setGestureBanner(`3D Rotate Locked -> Spin ${target.title} in mid-air`);
                      }
                    }

                    if (g.spinLatch) {
                      target.yaw = g.baseYaw + (h.screenX - g.startX) * 0.012;
                      target.pitch = Math.max(-1.2, Math.min(1.2, g.basePitch + (h.screenY - g.startY) * 0.009));
                      mutated = true;
                    } else if (target.kind !== "orb") {
                      target.x = h.screenX + g.ox;
                      target.y = h.screenY + g.oy;
                      mutated = true;
                    }
                  }
                } else if (h.pinched && emptyScrub && !grabs[h.index]) {
                  const target = curItems.find((k) => k.id === emptyScrub!.itemId);
                  if (target) {
                    const dx = h.screenX - emptyScrub.startX;
                    if (!emptyScrub.engaged && Math.abs(dx) > 28) {
                      emptyScrub.engaged = true;
                      emptyScrub.startX = h.screenX;
                      setGestureBanner(`Explode Scrubbing ${target.title}`);
                    }
                    if (emptyScrub.engaged) {
                      target.explode = Math.max(0, Math.min(1, emptyScrub.baseEx + (h.screenX - emptyScrub.startX) / 280));
                      mutated = true;
                    }
                  }
                } else if (!h.pinched && h.wasPinched) {
                  emptyScrub = null;
                  const g = grabs[h.index];
                  if (g) {
                    const target = curItems.find((k) => k.id === g.itemId);
                    if (target) {
                      target.spinLocked = false;
                      const travel = Math.hypot(h.screenX - g.startX, h.screenY - g.startY);
                      const dur = now - g.startT;
                      if (travel < 26 && dur < 520) {
                        if (target.id === "core-ring") toggleOrbs();
                        else if (target.kind === "orb" && target.action) target.action();
                      } else {
                        audioFx.playRelease();
                      }
                    }
                    grabs[h.index] = null;
                    mutated = true;
                  }
                }

                // 6. THE CLAW Force-Pull
                const cl = clawState[h.index];
                if (h.claw && !grabs[h.index]) {
                  let best: AirBoardItem | null = null;
                  let bestDot = 0.86;
                  for (const it of curItems) {
                    if (it.kind === "orb") continue;
                    const vx = it.x - h.screenX;
                    const vy = it.y - h.screenY;
                    const d = Math.hypot(vx, vy);
                    if (d < 140) continue;
                    const dot = (vx / d) * h.aimDirX + (vy / d) * h.aimDirY;
                    if (dot > bestDot) {
                      bestDot = dot;
                      best = it;
                    }
                  }
                  if (best) {
                    if (cl.targetId !== best.id) {
                      cl.targetId = best.id;
                      cl.strainStart = now;
                      audioFx.playRepulsorCharge();
                    }
                    const strain = Math.min(1, (now - cl.strainStart) / 1400);
                    best.strain = strain;
                    mutated = true;
                    setGestureBanner(`FORCE PULL LOCK ${best.title} (${Math.round(strain * 100)}%) -> SNAP SHUT!`);
                  }
                } else if (cl.targetId) {
                  const locked = curItems.find((k) => k.id === cl.targetId);
                  if (locked && h.snap && now - cl.strainStart > 900) {
                    audioFx.playSnapPull();
                    locked.x = h.screenX;
                    locked.y = h.screenY;
                    locked.strain = 0;
                    mutated = true;
                    setGestureBanner(`FORCE PULLED ${locked.title}!`);
                  } else if (locked) {
                    locked.strain = 0;
                    mutated = true;
                  }
                  cl.targetId = null;
                }
              }

              for (const idx of [0, 1]) {
                if (!tracked.some((h) => h.index === idx) && grabs[idx]) {
                  const target = curItems.find((k) => k.id === grabs[idx]!.itemId);
                  if (target) target.spinLocked = false;
                  grabs[idx] = null;
                  mutated = true;
                }
              }

              if (mutated) setItems(curItems);

              if (tracked.length) {
                const h0 = tracked[0];
                setDebugText(
                  `FPS:${measuredFps} Pose:${h0.pose} r:${h0.pinchRatio.toFixed(2)} ` +
                    `c:${h0.c8.toFixed(1)}/${h0.c12.toFixed(1)}/${h0.c16.toFixed(1)}/${h0.c20.toFixed(1)} ` +
                    `Face:${lastFaceHud?.detected ? "LOCK" : "SCAN"}`
                );
              } else {
                setDebugText(`FPS:${measuredFps} | Pose:SCAN | Face:${lastFaceHud?.detected ? "LOCK" : "SCAN"}`);
              }
            }
          }
        }
        rafId = requestAnimationFrame(loop);
      };
      rafId = requestAnimationFrame(loop);
    })();

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      if (videoRef.current?.srcObject) {
        (videoRef.current.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
      }
    };
  }, [camActive]);

  function onItemPointerDown(item: AirBoardItem, e: React.PointerEvent) {
    if ((e.target as HTMLElement).closest("button, input")) return;
    e.stopPropagation();
    const rotate = e.button === 2 || e.shiftKey || e.altKey;
    dragMouseRef.current = {
      id: item.id,
      ox: item.x - e.clientX,
      oy: item.y - e.clientY,
      rotate,
      sx: e.clientX,
      sy: e.clientY,
      baseYaw: item.yaw,
      basePitch: item.pitch,
    };
  }

  function onStagePointerMove(e: React.PointerEvent) {
    const d = dragMouseRef.current;
    if (!d) return;
    setItems((cur) =>
      cur.map((it) => {
        if (it.id !== d.id) return it;
        if (d.rotate && it.kind === "model") {
          return {
            ...it,
            yaw: d.baseYaw + (e.clientX - d.sx) * 0.012,
            pitch: Math.max(-1.2, Math.min(1.2, d.basePitch + (e.clientY - d.sy) * 0.01)),
          };
        }
        return { ...it, x: e.clientX + d.ox, y: e.clientY + d.oy };
      })
    );
  }

  function onStagePointerUp(e: React.PointerEvent) {
    const d = dragMouseRef.current;
    if (!d) return;
    const dist = Math.hypot(e.clientX - d.sx, e.clientY - d.sy);
    if (dist < 6) {
      const it = items.find((k) => k.id === d.id);
      if (it?.id === "core-ring") toggleOrbs();
      else if (it?.kind === "orb" && it.action) it.action();
    }
    dragMouseRef.current = null;
  }

  const horizonTiltStyle = {
    transform: `translate(-50%, -50%) rotate(${(-faceState.rollDeg * 0.5).toFixed(1)}deg) translateY(${(
      faceState.pitchDeg * 0.9
    ).toFixed(1)}px)`,
  };

  return (
    <div
      ref={stageRef}
      className="air-stage"
      onPointerMove={onStagePointerMove}
      onPointerUp={onStagePointerUp}
      onContextMenu={(e) => e.preventDefault()}
    >
      <video
        ref={videoRef}
        autoPlay
        playsInline
        muted
        className={`air-cam-video ${camActive && !camError ? "visible" : ""}`}
      />
      <div className="air-cam-vignette" />
      <canvas ref={overlayCanvasRef} className="air-overlay-canvas" />

      {/* TONY STARK HELMET VISOR OVERLAY (Corner Reticles + Live Horizon Ladder + Gauges) */}
      {suitHudOn && (
        <div className="stark-suit-hud">
          <div className="stark-corner tl" />
          <div className="stark-corner tr" />
          <div className="stark-corner bl" />
          <div className="stark-corner br" />

          {/* Artificial Horizon Pitch Ladder driven live by head pose */}
          <div className="stark-horizon" style={horizonTiltStyle}>
            <div className="stark-horizon-wing left" />
            <div className="stark-horizon-dot" />
            <div className="stark-horizon-wing right" />
          </div>

          <div className="stark-side-gauge left mono">
            <div className="stark-gauge-title">STARK MK-85 // OS V10.0</div>
            <div>ARC CORE: 100% NOMINAL</div>
            <div>CPU LOAD: {telemetry.cpu_percent}%</div>
            <div>RTX GPU : {telemetry.gpu_percent !== null && telemetry.gpu_percent !== undefined ? `${Math.round(telemetry.gpu_percent)}% · ${telemetry.gpu_temp_c}°C` : "ONLINE"}</div>
          </div>

          <div className="stark-side-gauge right mono">
            <div className="stark-gauge-title">GESTURE VECTOR // {activePose}</div>
            <div>FACE ID : {faceState.detected ? "STARK_SIR LOCK" : "SCANNING..."}</div>
            <div>AUDIO   : {speaking ? "TRANSMITTING" : listening ? "ARMED" : "STANDBY"}</div>
            <div>ADB LINK: {phoneConnected ? phoneModel || "CONNECTED" : "WAITING"}</div>
          </div>
        </div>
      )}

      {/* Top Gesture Status Ribbon */}
      <div className="air-gesture-ribbon mono">
        <Hand size={13} color="#00f0ff" />
        <span>{camError || gestureBanner}</span>
      </div>

      {showDebug && (
        <div className="air-debug-box mono">
          {debugText || "Waiting for MediaPipe tracker..."}
        </div>
      )}

      {showGuide && (
        <div className="stark-guide-drawer mono">
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8, color: "#ffd166", fontWeight: 700 }}>
            <span>STARK LAB GESTURE MATRIX (14 MODES)</span>
            <button type="button" className="air-mini-btn" onClick={() => setShowGuide(false)}>
              CLOSE
            </button>
          </div>
          <div className="stark-guide-grid">
            {GESTURE_GUIDE.map((g) => (
              <div key={g.gesture} className="stark-guide-item">
                <span style={{ color: "#00f0ff", fontWeight: 700 }}>{g.gesture}:</span>{" "}
                <span style={{ color: "#cbd5e1" }}>{g.effect}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Interactive Spatial Cards & Live 3D Hologram Models */}
      <div className="air-board-layer">
        {items.map((it) => {
          const jitterX = it.strain ? (Math.random() - 0.5) * 14 * it.strain : 0;
          const jitterY = it.strain ? (Math.random() - 0.5) * 14 * it.strain : 0;
          const style: React.CSSProperties = {
            left: it.x + jitterX,
            top: it.y + jitterY,
            transform: `translate(-50%, -50%) scale(${it.scale})`,
          };

          if (it.kind === "widget") {
            return (
              <div
                key={it.id}
                className={`air-core-ring ${speaking ? "speaking" : ""} ${listening ? "listening" : ""}`}
                style={style}
                onPointerDown={(e) => onItemPointerDown(it, e)}
                title="Tap / Pinch to bloom quick orbs"
              >
                <div className="air-core-arc outer" />
                <div className="air-core-arc inner" />
                <div className="air-core-label mono">
                  <div>{speaking ? "SPEAKING" : listening ? "LISTENING" : "J.A.R.V.I.S."}</div>
                  <span>{orbsOpen ? "CLOSE ORBS" : "TAP FOR ORBS"}</span>
                </div>
              </div>
            );
          }

          if (it.kind === "orb") {
            return (
              <button
                key={it.id}
                type="button"
                className="air-orb-btn mono"
                style={style}
                onPointerDown={(e) => onItemPointerDown(it, e)}
              >
                <Sparkles size={14} color="#ffd166" />
                <span>{it.title}</span>
              </button>
            );
          }

          if (it.kind === "model") {
            return (
              <div
                key={it.id}
                className={`air-holo-card ${it.spinLocked ? "spin-locked" : ""} ${it.strain ? "strained" : ""}`}
                style={style}
                onPointerDown={(e) => onItemPointerDown(it, e)}
                onWheel={(e) => {
                  e.stopPropagation();
                  setItems((cur) =>
                    cur.map((k) =>
                      k.id === it.id
                        ? { ...k, scale: Math.max(0.45, Math.min(2.3, k.scale - e.deltaY * 0.0012)) }
                        : k
                    )
                  );
                }}
              >
                <AirModelCanvas
                  url={it.modelUrl || PRESET_PROPS[0].url}
                  holoStyle={holoStyle}
                  yaw={it.yaw}
                  pitch={it.pitch}
                  roll={it.roll}
                  explode={it.explode}
                  speaking={speaking}
                />
                <div className="air-card-footer mono">
                  <span>{it.title}</span>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button
                      type="button"
                      className="air-mini-btn"
                      onClick={() =>
                        setItems((cur) =>
                          cur.map((k) => (k.id === it.id ? { ...k, explode: k.explode > 0.4 ? 0 : 1 } : k))
                        )
                      }
                    >
                      {it.explode > 0.4 ? "Assemble" : "Explode"}
                    </button>
                    <button
                      type="button"
                      className="air-mini-btn"
                      onClick={() => onOpenFull3D(`${it.modelUrl}|${it.title}`)}
                    >
                      Lab 3D
                    </button>
                  </div>
                </div>
              </div>
            );
          }

          return (
            <div
              key={it.id}
              className={`air-glass-card ${it.strain ? "strained" : ""}`}
              style={style}
              onPointerDown={(e) => onItemPointerDown(it, e)}
            >
              <div className="air-glass-head mono">
                <span>{it.title}</span>
                <button
                  type="button"
                  className="air-mini-btn"
                  onClick={() => setItems((cur) => cur.filter((k) => k.id !== it.id))}
                >
                  ×
                </button>
              </div>
              {it.id === "card-sys" ? (
                <div className="air-glass-body mono">
                  <div>CPU: {telemetry.cpu_percent}% · RAM: {telemetry.ram_percent}%</div>
                  {telemetry.gpu_percent !== null && telemetry.gpu_percent !== undefined && (
                    <div style={{ color: "#ffd166" }}>
                      GPU: {Math.round(telemetry.gpu_percent)}% · {telemetry.gpu_temp_c}°C ({Math.round(telemetry.gpu_mem_used_mb || 0)}MB)
                    </div>
                  )}
                  <div>
                    BAT: {telemetry.battery_percent !== null ? `${telemetry.battery_percent}%` : "AC"} ·{" "}
                    {phoneConnected ? `PHONE: ${phoneModel}` : "ADB: WAIT"}
                  </div>
                  <div style={{ color: "#a5f3fc", marginTop: 4 }}>{lastReply || "Stark systems online."}</div>
                </div>
              ) : (
                <div className="air-glass-body">{it.body || lastReply}</div>
              )}
            </div>
          );
        })}
      </div>

      {/* Bottom Stark Lab Toolbar */}
      <div className="air-toolbar">
        <button type="button" className={`btn-holo ${camActive ? "active" : ""}`} onClick={() => setCamActive((v) => !v)}>
          <Camera size={12} /> {camActive ? "Cam On" : "Cam Off"}
        </button>
        <button type="button" className="btn-holo" onClick={cycleNextCamera} title="Shortcut: C">
          <RefreshCw size={12} /> Cam (C)
        </button>
        <button type="button" className={`btn-holo ${suitHudOn ? "active" : ""}`} onClick={() => setSuitHudOn((v) => !v)}>
          <Shield size={12} color="#ffd166" /> Suit HUD
        </button>
        <button type="button" className="btn-holo" onClick={cycleHoloStyle}>
          <Sparkles size={12} /> {holoStyle.toUpperCase()}
        </button>
        <button
          type="button"
          className="btn-holo"
          onClick={() => {
            const next = items.some((k) => k.kind === "model" && k.explode > 0.4) ? 0 : 1;
            setItems((cur) => cur.map((k) => (k.kind === "model" ? { ...k, explode: next } : k)));
            audioFx.playSnapPull();
          }}
        >
          <Layers size={12} /> Explode
        </button>
        <button
          type="button"
          className="btn-holo"
          onClick={() => {
            audioFx.playRepulsorBlast();
            shockwavesRef.current.push({
              x: window.innerWidth * 0.5,
              y: window.innerHeight * 0.5,
              r: 25,
              maxR: 600,
              alpha: 0.95,
            });
            setItems((cur) => cur.map((k) => (k.kind === "model" ? { ...k, yaw: k.yaw + 1.4, explode: 0.65 } : k)));
            setGestureBanner("MANUAL REPULSOR PULSE -> TEST FIRED");
          }}
        >
          <Zap size={12} color="#ffd166" /> Repulsor
        </button>
        <button type="button" className={`btn-holo ${airDrawOn ? "active" : ""}`} onClick={() => setAirDrawOn((v) => !v)}>
          <PenTool size={12} /> Air Draw
        </button>
        {laserStrokesRef.current.length > 0 && (
          <button type="button" className="btn-holo" onClick={() => (laserStrokesRef.current = [])}>
            <Eraser size={12} /> Clear Ink
          </button>
        )}
        <button type="button" className={`btn-holo ${listening ? "active" : ""}`} onClick={onToggleMic}>
          <Mic size={12} /> {listening ? "Listening" : "Mic"}
        </button>
        <button type="button" className="btn-holo" onClick={cycleShowcaseProp}>
          Next Model
        </button>
        <button type="button" className={`btn-holo ${showGuide ? "active" : ""}`} onClick={() => setShowGuide((v) => !v)}>
          <HelpCircle size={12} /> Gestures
        </button>
        <button type="button" className={`btn-holo ${showDebug ? "active" : ""}`} onClick={() => setShowDebug((v) => !v)}>
          <Terminal size={12} /> Debug
        </button>
        <button type="button" className="btn-holo" onClick={resetAirBoard}>
          Reset
        </button>
      </div>
    </div>
  );
}
