import { ChangeEvent, FormEvent, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { Box, FolderOpen, Grid, Hand, Layers, RotateCcw, Sparkles, Upload, Wand2, X } from "lucide-react";
import { audioFx } from "../utils/audioFx";
import {
  analyzeSingleHand,
  createHandFilterState,
  drawCyberHandOverlay,
  getSharedHandLandmarker,
  HandFilterState,
  startResilientCamera,
} from "../utils/handTracker";

export type RenderMode = "gold_holo" | "cyan_holo" | "crimson_holo" | "wireframe" | "armor";

interface Viewport3DModalProps {
  modelName: string;
  initialMode?: RenderMode;
  externalExplode?: number;
  speaking?: boolean;
  onClose: () => void;
}

function createExtrudedPlate(
  pts: [number, number][],
  depth: number,
  bevelSize = 0.025,
  mat: THREE.Material
): THREE.Mesh {
  const shape = new THREE.Shape();
  shape.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) {
    shape.lineTo(pts[i][0], pts[i][1]);
  }
  shape.closePath();
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelThickness: bevelSize,
    bevelSize,
    bevelSegments: 2,
  });
  geo.center();
  return new THREE.Mesh(geo, mat);
}

function buildIronManMark85(): THREE.Group {
  const suit = new THREE.Group();

  const redArmor = new THREE.MeshStandardMaterial({
    color: 0xb91c1c,
    metalness: 0.88,
    roughness: 0.2,
  });
  const goldArmor = new THREE.MeshStandardMaterial({
    color: 0xfacc15,
    metalness: 0.92,
    roughness: 0.16,
  });
  const titanium = new THREE.MeshStandardMaterial({
    color: 0x1e293b,
    metalness: 0.84,
    roughness: 0.34,
  });
  const glowEnergy = new THREE.MeshBasicMaterial({ color: 0xa5f3fc });
  const glowGold = new THREE.MeshBasicMaterial({ color: 0xfff3b0 });

  // 1. Sculpted Mark 85 Helmet & Brow Cowl
  const headGroup = new THREE.Group();
  headGroup.position.set(0, 1.56, 0.02);

  const cranium = new THREE.Mesh(new THREE.SphereGeometry(0.225, 28, 22), redArmor);
  cranium.scale.set(0.9, 1.12, 1.04);
  headGroup.add(cranium);

  const faceplate = createExtrudedPlate(
    [
      [-0.145, 0.18],
      [0.145, 0.18],
      [0.158, 0.02],
      [0.115, -0.17],
      [0.045, -0.21],
      [-0.045, -0.21],
      [-0.115, -0.17],
      [-0.158, 0.02],
    ],
    0.09,
    0.02,
    goldArmor
  );
  faceplate.position.set(0, -0.015, 0.145);
  headGroup.add(faceplate);

  // Brow crest + chin guard
  const brow = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.045, 0.12), redArmor);
  brow.position.set(0, 0.125, 0.16);
  brow.rotation.x = 0.25;
  const chinGuard = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.055, 0.12), redArmor);
  chinGuard.position.set(0, -0.195, 0.13);
  headGroup.add(brow, chinGuard);

  // Ear transducers + Glowing Eyes
  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.04, 14), goldArmor);
    ear.rotation.z = Math.PI * 0.5;
    ear.position.set(s * 0.205, 0.01, -0.02);
    const eye = new THREE.Mesh(new THREE.BoxGeometry(0.088, 0.024, 0.03), glowGold);
    eye.position.set(s * 0.068, 0.055, 0.215);
    eye.rotation.z = s * 0.16;
    eye.rotation.y = s * -0.14;
    headGroup.add(ear, eye);
  }
  suit.add(headGroup);

  // Neck + Collar
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.135, 0.17, 16), titanium);
  neck.position.set(0, 1.28, 0);
  const collar = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.045, 10, 28, Math.PI * 1.15), goldArmor);
  collar.position.set(0, 1.22, 0.03);
  collar.rotation.x = Math.PI * 0.48;
  collar.rotation.z = -Math.PI * 0.08;
  suit.add(neck, collar);

  // 2. Angular Mark LXXXV Breastplate & Chest Arc Reactor
  const torsoCore = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.31, 0.64, 16), redArmor);
  torsoCore.position.set(0, 0.9, -0.02);
  torsoCore.scale.set(1.06, 1.0, 0.62);
  suit.add(torsoCore);

  const chestPlate = createExtrudedPlate(
    [
      [-0.4, 0.26],
      [-0.14, 0.32],
      [0.14, 0.32],
      [0.4, 0.26],
      [0.34, -0.16],
      [0.14, -0.28],
      [-0.14, -0.28],
      [-0.34, -0.16],
    ],
    0.16,
    0.03,
    redArmor
  );
  chestPlate.position.set(0, 0.96, 0.17);
  suit.add(chestPlate);

  // Gold clavicle vents + Trapezium shoulder trim
  for (const s of [-1, 1]) {
    const trap = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.08, 0.22), goldArmor);
    trap.position.set(s * 0.28, 1.22, 0.04);
    trap.rotation.z = s * -0.26;
    const chestFlare = createExtrudedPlate(
      [
        [0, 0.12],
        [0.17, 0.08],
        [0.14, -0.12],
        [-0.02, -0.06],
      ],
      0.06,
      0.015,
      goldArmor
    );
    chestFlare.position.set(s * 0.26, 0.99, 0.24);
    suit.add(trap, chestFlare);
  }

  // Hexagonal Mark 85 Arc Reactor
  const reactorHousing = new THREE.Mesh(new THREE.CylinderGeometry(0.135, 0.145, 0.06, 6), titanium);
  reactorHousing.rotation.x = Math.PI * 0.5;
  reactorHousing.position.set(0, 0.99, 0.265);
  const reactorRing = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.016, 10, 6), glowEnergy);
  reactorRing.position.set(0, 0.99, 0.295);
  const reactorCore = new THREE.Mesh(new THREE.CylinderGeometry(0.062, 0.062, 0.03, 6), glowEnergy);
  reactorCore.rotation.x = Math.PI * 0.5;
  reactorCore.position.set(0, 0.99, 0.295);
  suit.add(reactorHousing, reactorRing, reactorCore);

  // 3. Dorsal Nanotech Winglet / Thruster Flaps
  for (const s of [-1, 1]) {
    const wing = createExtrudedPlate(
      [
        [0, 0.22],
        [0.24, 0.34],
        [0.32, 0.05],
        [0.05, -0.18],
      ],
      0.04,
      0.012,
      redArmor
    );
    wing.position.set(s * 0.24, 1.04, -0.26);
    wing.rotation.y = s * -0.38;
    const booster = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.04, 0.12, 12), glowEnergy);
    booster.position.set(s * 0.14, 0.92, -0.24);
    booster.rotation.x = -0.35;
    suit.add(wing, booster);
  }

  // 4. Segmented Nanotech Abs + Obliques + Pelvis Armor
  for (let i = 0; i < 4; i++) {
    const wTop = 0.32 - i * 0.015;
    const ab = new THREE.Mesh(
      new THREE.CylinderGeometry(wTop, wTop - 0.012, 0.1, 16),
      i === 1 ? goldArmor : titanium
    );
    ab.position.set(0, 0.56 - i * 0.11, 0);
    ab.scale.set(0.98, 1.0, 0.62);
    suit.add(ab);
  }
  const pelvis = createExtrudedPlate(
    [
      [-0.31, 0.12],
      [0.31, 0.12],
      [0.24, -0.12],
      [0.08, -0.2],
      [-0.08, -0.2],
      [-0.24, -0.12],
    ],
    0.24,
    0.025,
    redArmor
  );
  pelvis.position.set(0, 0.12, 0.01);
  suit.add(pelvis);

  // 5. Layered Arms, Flared Pauldrons & Palm Repulsors
  for (const s of [-1, 1]) {
    const pauldronOuter = new THREE.Mesh(new THREE.SphereGeometry(0.21, 20, 16), redArmor);
    pauldronOuter.position.set(s * 0.57, 1.13, 0);
    pauldronOuter.scale.set(1.12, 0.85, 0.96);

    const pauldronTrim = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.05, 0.24), goldArmor);
    pauldronTrim.position.set(s * 0.6, 1.21, 0);
    pauldronTrim.rotation.z = s * -0.28;

    const bicep = new THREE.Mesh(new THREE.CapsuleGeometry(0.108, 0.33, 8, 16), goldArmor);
    bicep.position.set(s * 0.63, 0.79, 0);
    bicep.rotation.z = s * 0.15;

    const elbow = new THREE.Mesh(new THREE.SphereGeometry(0.095, 14, 12), titanium);
    elbow.position.set(s * 0.67, 0.57, 0.02);

    const forearm = new THREE.Mesh(new THREE.CylinderGeometry(0.112, 0.084, 0.43, 14), redArmor);
    forearm.position.set(s * 0.71, 0.34, 0.06);
    forearm.rotation.z = s * 0.09;
    forearm.rotation.x = -0.16;

    const gauntletCrest = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.26, 0.06), goldArmor);
    gauntletCrest.position.set(s * 0.75, 0.34, 0.06);

    const hand = new THREE.Mesh(new THREE.BoxGeometry(0.095, 0.12, 0.11), redArmor);
    hand.position.set(s * 0.73, 0.09, 0.1);
    const repulsor = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.025, 16), glowEnergy);
    repulsor.rotation.x = Math.PI * 0.5;
    repulsor.position.set(s * 0.73, 0.08, 0.155);

    suit.add(pauldronOuter, pauldronTrim, bicep, elbow, forearm, gauntletCrest, hand, repulsor);
  }

  // 6. Sculpted Legs, Knee Shields, Shins & Thruster Boots
  for (const s of [-1, 1]) {
    const thigh = new THREE.Mesh(new THREE.CapsuleGeometry(0.135, 0.46, 8, 18), goldArmor);
    thigh.position.set(s * 0.21, -0.31, 0);
    const thighPlate = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.38, 0.14), redArmor);
    thighPlate.position.set(s * 0.22, -0.31, 0.065);

    const knee = createExtrudedPlate(
      [
        [-0.08, 0.11],
        [0.08, 0.11],
        [0.1, -0.04],
        [0, -0.12],
        [-0.1, -0.04],
      ],
      0.09,
      0.015,
      goldArmor
    );
    knee.position.set(s * 0.21, -0.62, 0.11);

    const shin = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.095, 0.56, 16), redArmor);
    shin.position.set(s * 0.21, -0.96, 0);
    const shinTrim = new THREE.Mesh(new THREE.BoxGeometry(0.075, 0.44, 0.08), goldArmor);
    shinTrim.position.set(s * 0.21, -0.94, 0.115);

    const boot = new THREE.Mesh(new THREE.BoxGeometry(0.19, 0.12, 0.34), redArmor);
    boot.position.set(s * 0.21, -1.29, 0.065);
    const toeCap = new THREE.Mesh(new THREE.BoxGeometry(0.17, 0.065, 0.12), goldArmor);
    toeCap.position.set(s * 0.21, -1.31, 0.2);

    suit.add(thigh, thighPlate, knee, shin, shinTrim, boot, toeCap);
  }

  return suit;
}

function buildIronManHelmetBust(): THREE.Group {
  const bust = new THREE.Group();
  const redArmor = new THREE.MeshStandardMaterial({ color: 0xb91c1c, metalness: 0.9, roughness: 0.18 });
  const goldArmor = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.94, roughness: 0.14 });
  const glowEyes = new THREE.MeshBasicMaterial({ color: 0xfff5b8 });
  const titanium = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.85, roughness: 0.3 });

  const dome = new THREE.Mesh(new THREE.SphereGeometry(0.85, 36, 28), redArmor);
  dome.scale.set(0.88, 1.15, 1.05);
  bust.add(dome);

  const mask = createExtrudedPlate(
    [
      [-0.56, 0.68],
      [0.56, 0.68],
      [0.62, 0.08],
      [0.44, -0.66],
      [0.18, -0.82],
      [-0.18, -0.82],
      [-0.44, -0.66],
      [-0.62, 0.08],
    ],
    0.34,
    0.06,
    goldArmor
  );
  mask.position.set(0, -0.06, 0.56);
  bust.add(mask);

  const brow = new THREE.Mesh(new THREE.BoxGeometry(1.06, 0.18, 0.45), redArmor);
  brow.position.set(0, 0.48, 0.56);
  brow.rotation.x = 0.25;
  const jaw = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.22, 0.5), redArmor);
  jaw.position.set(0, -0.78, 0.46);
  const neckStand = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.58, 0.48, 24), titanium);
  neckStand.position.set(0, -1.16, 0);
  bust.add(brow, jaw, neckStand);

  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.16, 20), goldArmor);
    ear.rotation.z = Math.PI * 0.5;
    ear.position.set(s * 0.78, 0.02, -0.05);
    const eye = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.095, 0.08), glowEyes);
    eye.position.set(s * 0.26, 0.2, 0.78);
    eye.rotation.z = s * 0.16;
    eye.rotation.y = s * -0.15;
    bust.add(ear, eye);
  }
  return bust;
}

function buildArcReactor(): THREE.Group {
  const grp = new THREE.Group();
  const metal = new THREE.MeshStandardMaterial({ color: 0x1e293b, metalness: 0.9, roughness: 0.22 });
  const gold = new THREE.MeshStandardMaterial({ color: 0xfacc15, metalness: 0.92, roughness: 0.16 });
  const glow = new THREE.MeshBasicMaterial({ color: 0x67e8f9 });
  const glowCore = new THREE.MeshBasicMaterial({ color: 0xffffff });

  const outerRing = new THREE.Mesh(new THREE.TorusGeometry(1.1, 0.13, 20, 56), metal);
  const innerRing = new THREE.Mesh(new THREE.TorusGeometry(0.7, 0.075, 18, 48), glow);
  const triFrame = new THREE.Mesh(new THREE.TorusGeometry(0.45, 0.045, 12, 3), gold);
  const centerCore = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.22, 32), glowCore);
  centerCore.rotation.x = Math.PI * 0.5;
  grp.add(outerRing, innerRing, triFrame, centerCore);

  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const coil = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.28, 0.24), gold);
    coil.position.set(Math.cos(a) * 1.08, Math.sin(a) * 1.08, 0);
    coil.rotation.z = a + Math.PI * 0.5;
    grp.add(coil);
  }
  return grp;
}

function createFresnelHologramMaterial(hexColor: number, uniforms: { uTime: { value: number }; uScanY: { value: number } }) {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(hexColor) },
      uTime: uniforms.uTime,
      uScanY: uniforms.uScanY,
    },
    vertexShader: `
      varying vec3 vNormalWorld;
      varying vec3 vPosWorld;
      void main() {
        vec4 worldPos = modelMatrix * vec4(position, 1.0);
        vPosWorld = worldPos.xyz;
        vec3 wn = mat3(modelMatrix) * normal;
        vNormalWorld = length(wn) > 0.00001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
        gl_Position = projectionMatrix * viewMatrix * worldPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uTime;
      uniform float uScanY;
      varying vec3 vNormalWorld;
      varying vec3 vPosWorld;
      void main() {
        vec3 vDiff = cameraPosition - vPosWorld;
        vec3 viewDir = length(vDiff) > 0.00001 ? normalize(vDiff) : vec3(0.0, 0.0, 1.0);
        vec3 n = length(vNormalWorld) > 0.00001 ? normalize(vNormalWorld) : vec3(0.0, 1.0, 0.0);
        float ndotv = clamp(abs(dot(viewDir, n)), 0.0, 0.9999);
        float fresnel = pow(1.0 - ndotv, 1.85);
        float scanlines = 0.86 + 0.14 * sin(vPosWorld.y * 68.0 - uTime * 5.2);
        float beam = exp(-abs(vPosWorld.y - uScanY) * 8.5) * 0.52;
        float alpha = clamp(0.14 + fresnel * 0.72 + beam, 0.12, 0.92);
        vec3 finalCol = uColor * (0.42 + fresnel * 1.15 + beam * 0.75) * scanlines;
        gl_FragColor = vec4(finalCol, alpha);
      }
    `,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.NormalBlending,
  });
}

function createBeamAlphaTex(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 4;
  c.height = 128;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, 4, 128);
  const g = ctx.createLinearGradient(0, 0, 0, 128);
  g.addColorStop(0.0, "#000000");
  g.addColorStop(0.32, "#141414");
  g.addColorStop(0.78, "#454545");
  g.addColorStop(0.94, "#686868");
  g.addColorStop(1.0, "#000000");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 4, 128);
  const t = new THREE.CanvasTexture(c);
  t.needsUpdate = true;
  return t;
}

interface ExplodePart {
  mesh: THREE.Mesh;
  home: THREE.Vector3;
  dir: THREE.Vector3;
  lag: number;
}

export function Viewport3DModal({
  modelName,
  initialMode,
  externalExplode,
  speaking = false,
  onClose,
}: Viewport3DModalProps) {
  const [selectedModel, setSelectedModel] = useState(modelName);
  const [renderMode, setRenderMode] = useState<RenderMode>(initialMode || "armor");
  const [showGrid, setShowGrid] = useState(true);
  const [autoRotate, setAutoRotate] = useState(true);
  const [showHud, setShowHud] = useState(true);
  const [explodeAmt, setExplodeAmt] = useState(externalExplode ?? 0);
  const [handCamOn, setHandCamOn] = useState(false);
  const [handCamStatus, setHandCamStatus] = useState("");
  const [telemetry, setTelemetry] = useState({ yaw: "0.00", pitch: "1.42", dist: "4.65" });
  const [genPrompt, setGenPrompt] = useState("");
  const [generating, setGenerating] = useState(false);
  const [savedModels, setSavedModels] = useState<{ name: string; url: string }[]>([]);
  const [blenderInstalled, setBlenderInstalled] = useState(false);
  const [actionMsg, setActionMsg] = useState("");

  const mountRef = useRef<HTMLDivElement | null>(null);
  const pipVideoRef = useRef<HTMLVideoElement | null>(null);
  const pipCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const sceneRef = useRef<{
    scene: THREE.Scene;
    modelGroup: THREE.Group;
    gridGroup: THREE.Group;
    controls: OrbitControls;
    camera: THREE.PerspectiveCamera;
    originalMats: WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>;
    explodeParts: ExplodePart[];
    explodeCurrent: number;
    edgeOverlays: THREE.LineSegments[];
    sharedUniforms: { uTime: { value: number }; uScanY: { value: number } };
  } | null>(null);

  const optsRef = useRef({ renderMode, showGrid, autoRotate, speaking, explodeAmt });
  optsRef.current = { renderMode, showGrid, autoRotate, speaking, explodeAmt };

  useEffect(() => {
    setSelectedModel(modelName);
  }, [modelName]);

  useEffect(() => {
    if (initialMode) setRenderMode(initialMode);
  }, [initialMode]);

  useEffect(() => {
    if (typeof externalExplode === "number") setExplodeAmt(externalExplode);
  }, [externalExplode]);

  async function refreshModelsList() {
    try {
      const r = await fetch("/api/models");
      const d = await r.json();
      setSavedModels(d.models || []);
      setBlenderInstalled(Boolean(d.blender_installed));
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    refreshModelsList();
  }, []);

  useEffect(() => {
    const box = mountRef.current;
    if (!box) return;

    const w = box.clientWidth || 560;
    const h = 400;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true });
    renderer.setPixelRatio(dpr);
    renderer.setSize(w, h);
    renderer.setClearColor(0x000206, 1);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.94;
    box.innerHTML = "";
    box.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;
    scene.environmentIntensity = 0.68;

    const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
    camera.position.set(1.65, 0.42, 4.45);

    let composer: EffectComposer | null = null;
    let bloomPass: UnrealBloomPass | null = null;
    try {
      composer = new EffectComposer(renderer);
      composer.setPixelRatio(dpr);
      composer.setSize(w, h);
      composer.addPass(new RenderPass(scene, camera));
      bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.14, 0.22, 0.78);
      composer.addPass(bloomPass);
      composer.addPass(new OutputPass());
    } catch {
      composer = null;
      bloomPass = null;
    }

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.04, 0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.autoRotate = true;
    controls.autoRotateSpeed = 2.0;

    scene.add(new THREE.AmbientLight(0xf1f5f9, 0.42));
    const keyLight = new THREE.DirectionalLight(0xfff4e0, 1.65);
    keyLight.position.set(3.2, 4.8, 4.2);
    const rimLight = new THREE.DirectionalLight(0xff8c1a, 0.95);
    rimLight.position.set(-4.0, 2.0, -3.2);
    const cyanBounce = new THREE.PointLight(0x00e5ff, 0.85, 7);
    cyanBounce.position.set(0, -1.2, 1.4);
    scene.add(keyLight, rimLight, cyanBounce);

    // Holographic Emitter Pedestal & Calibrated Rings
    const gridGroup = new THREE.Group();
    const gridHelper = new THREE.GridHelper(6.5, 22, 0x00e5ff, 0x072b42);
    gridHelper.position.y = -1.42;
    gridGroup.add(gridHelper);

    const floorRings: THREE.Mesh[] = [];
    const ringDefs: [number, number, number][] = [
      [0.85, 0.87, 0x00e5ff],
      [1.25, 1.276, 0xff8c1a],
      [1.68, 1.705, 0x00e5ff],
      [2.12, 2.138, 0xff8c1a],
    ];
    ringDefs.forEach(([rIn, rOut, col]) => {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(rIn, rOut, 64),
        new THREE.MeshBasicMaterial({
          color: col,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.65,
          blending: THREE.AdditiveBlending,
        })
      );
      ring.rotation.x = -Math.PI * 0.5;
      ring.position.y = -1.41;
      gridGroup.add(ring);
      floorRings.push(ring);
    });

    // Vertical holographic laser sweep ring
    const scanRingMat = new THREE.MeshBasicMaterial({
      color: 0xffd000,
      transparent: true,
      opacity: 0.7,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    const scanRing = new THREE.Mesh(new THREE.RingGeometry(1.18, 1.24, 64), scanRingMat);
    scanRing.rotation.x = Math.PI * 0.5;
    gridGroup.add(scanRing);

    // Volumetric Hologram Projector Beam shining up from emitter rings
    const beamTex = createBeamAlphaTex();
    const beamConeMat = new THREE.MeshBasicMaterial({
      color: 0x00e5ff,
      alphaMap: beamTex,
      transparent: true,
      opacity: 0.24,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const beamCone = new THREE.Mesh(new THREE.CylinderGeometry(1.85, 0.72, 2.55, 48, 1, true), beamConeMat);
    beamCone.position.y = -0.14;
    gridGroup.add(beamCone);

    // 240 Rising Hologram Emitter Particles around suit
    const pCount = 240;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i++) {
      const a = Math.random() * Math.PI * 2;
      const r = 0.5 + Math.random() * 1.45;
      pPos[i * 3] = Math.cos(a) * r;
      pPos[i * 3 + 1] = -1.4 + Math.random() * 3.3;
      pPos[i * 3 + 2] = Math.sin(a) * r;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({
      size: 0.042,
      color: 0xffd84d,
      transparent: true,
      opacity: 0.78,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const holoParticles = new THREE.Points(pGeo, pMat);
    gridGroup.add(holoParticles);
    scene.add(gridGroup);

    const modelGroup = new THREE.Group();
    scene.add(modelGroup);

    const originalMats = new WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>();
    const sharedUniforms = { uTime: { value: 0 }, uScanY: { value: 0 } };
    sceneRef.current = {
      scene,
      modelGroup,
      gridGroup,
      controls,
      camera,
      originalMats,
      explodeParts: [],
      explodeCurrent: 0,
      edgeOverlays: [],
      sharedUniforms,
    };

    let animId = 0;
    let tick = 0;
    let lastT = performance.now();
    const loop = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      const t = now * 0.001;
      const { autoRotate: rot, showGrid: grid, renderMode: mode, speaking: spk, explodeAmt: tgtEx } = optsRef.current;

      sharedUniforms.uTime.value = t;
      const scanY = Math.sin(t * (spk ? 2.4 : 1.35)) * 1.55;
      sharedUniforms.uScanY.value = scanY;

      controls.autoRotate = rot;
      controls.autoRotateSpeed = spk ? 4.4 : 2.0;
      controls.update();

      gridGroup.visible = grid;
      scanRing.position.y = scanY;
      const holoCol =
        mode === "cyan_holo" || mode === "wireframe"
          ? 0x00f0ff
          : mode === "crimson_holo"
          ? 0xf43f5e
          : 0xff9d1a;
      scanRingMat.color.setHex(holoCol);
      beamConeMat.color.setHex(holoCol);
      beamConeMat.opacity = mode === "armor" ? 0.055 : 0.11;
      pMat.color.setHex(holoCol);
      pMat.opacity = spk ? 0.95 : 0.72;

      // Smooth mechanical staggered Explode / Assemble animation
      const curCtx = sceneRef.current;
      if (curCtx && curCtx.explodeParts.length) {
        curCtx.explodeCurrent += (tgtEx - curCtx.explodeCurrent) * Math.min(1, dt * 6.5);
        const exVal = curCtx.explodeCurrent;
        if (exVal > 0.001 || Math.abs(tgtEx - exVal) > 0.001) {
          for (const part of curCtx.explodeParts) {
            const eff = Math.max(0, Math.min(1, (exVal - part.lag) / Math.max(0.25, 1 - part.lag)));
            part.mesh.position.copy(part.home).addScaledVector(part.dir, eff * 0.56);
          }
        }
      }

      floorRings.forEach((fr, idx) => {
        fr.rotation.z += dt * (idx % 2 === 0 ? 0.45 : -0.35) * (spk ? 2.5 : 1.0);
      });

      const posAttr = pGeo.getAttribute("position") as THREE.BufferAttribute;
      const arr = posAttr.array as Float32Array;
      const riseSpeed = spk ? 1.15 : 0.52;
      for (let i = 0; i < pCount; i++) {
        arr[i * 3 + 1] += dt * riseSpeed;
        if (arr[i * 3 + 1] > 1.9) arr[i * 3 + 1] = -1.4;
      }
      posAttr.needsUpdate = true;

      if (bloomPass) {
        bloomPass.strength = mode === "armor" ? (spk ? 0.16 : 0.1) : spk ? 0.34 : 0.24;
      }

      tick++;
      if (tick % 10 === 0) {
        setTelemetry({
          yaw: controls.getAzimuthalAngle().toFixed(2),
          pitch: controls.getPolarAngle().toFixed(2),
          dist: camera.position.length().toFixed(2),
        });
      }
      if (composer) {
        composer.render();
      } else {
        renderer.render(scene, camera);
      }
      animId = requestAnimationFrame(loop);
    };
    animId = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(animId);
      controls.dispose();
      beamTex.dispose();
      envTex.dispose();
      pmrem.dispose();
      composer?.dispose();
      renderer.dispose();
      sceneRef.current = null;
    };
  }, []);

  function prepareExplodeRig(ctx: NonNullable<typeof sceneRef.current>, root: THREE.Object3D) {
    root.updateMatrixWorld(true);
    const parts: ExplodePart[] = [];
    const pb = new THREE.Box3();
    const pc = new THREE.Vector3();
    const rootCenter = new THREE.Vector3();
    new THREE.Box3().setFromObject(root).getCenter(rootCenter);

    root.traverse((obj) => {
      if (!(obj as THREE.Mesh).isMesh) return;
      const m = obj as THREE.Mesh;
      try {
        pb.setFromObject(m);
      } catch {
        return;
      }
      if (pb.isEmpty()) return;
      pb.getCenter(pc);
      const dir = pc.clone().sub(rootCenter);
      if (dir.length() < 0.02) dir.set(0, 1, 0);
      else dir.normalize();
      // Transform world dir to parent's local scale cleanly
      const scaleInv = root.scale.x || 1;
      dir.divideScalar(scaleInv);
      parts.push({
        mesh: m,
        home: m.position.clone(),
        dir,
        lag: pb.getSize(new THREE.Vector3()).length(),
      });
    });
    // Sort large panels outward first, smaller subassemblies trailing slightly
    parts.sort((a, b) => b.lag - a.lag);
    parts.forEach((p, idx) => {
      p.lag = parts.length > 1 ? (0.32 * idx) / (parts.length - 1) : 0;
    });
    ctx.explodeParts = parts;
    ctx.explodeCurrent = 0;
  }

  function applyModeToScene(
    ctx: NonNullable<typeof sceneRef.current>,
    mode: RenderMode
  ) {
    ctx.edgeOverlays.forEach((e) => e.removeFromParent());
    ctx.edgeOverlays = [];

    const holoMat =
      mode === "gold_holo"
        ? createFresnelHologramMaterial(0xff8c1a, ctx.sharedUniforms)
        : mode === "cyan_holo"
        ? createFresnelHologramMaterial(0x00e5ff, ctx.sharedUniforms)
        : mode === "crimson_holo"
        ? createFresnelHologramMaterial(0xf43f5e, ctx.sharedUniforms)
        : mode === "wireframe"
        ? new THREE.MeshBasicMaterial({
            color: 0x38bdf8,
            wireframe: true,
            transparent: true,
            opacity: 0.15,
            depthWrite: false,
          })
        : null;

    ctx.modelGroup.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        if (holoMat) {
          if (!ctx.originalMats.has(mesh)) ctx.originalMats.set(mesh, mesh.material);
          mesh.material = holoMat;
        } else {
          const orig = ctx.originalMats.get(mesh);
          if (orig) mesh.material = orig;
        }
      }
    });
  }

  function loadGlbUrl(url: string, revokeAfter = false, onError?: () => void) {
    const ctx = sceneRef.current;
    if (!ctx) return;
    const loader = new GLTFLoader();
    loader.load(
      url,
      (gltf) => {
        ctx.edgeOverlays.forEach((ov) => ov.removeFromParent());
        ctx.edgeOverlays = [];
        while (ctx.modelGroup.children.length) {
          ctx.modelGroup.remove(ctx.modelGroup.children[0]);
        }
        const root = gltf.scene;
        const b = new THREE.Box3().setFromObject(root);
        if (!b.isEmpty()) {
          const szVec = b.getSize(new THREE.Vector3());
          const maxDim = Math.max(szVec.x, szVec.y, szVec.z) || 1;
          const center = b.getCenter(new THREE.Vector3());
          const scale = 2.65 / maxDim;
          root.scale.setScalar(scale);
          root.position.set(-center.x * scale, -0.05 - center.y * scale, -center.z * scale);
        }
        root.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            const m = obj as THREE.Mesh;
            if (!m.geometry.attributes.normal) {
              m.geometry.computeVertexNormals();
            }
            ctx.originalMats.set(m, m.material);
          }
        });
        ctx.modelGroup.add(root);
        prepareExplodeRig(ctx, root);
        applyModeToScene(ctx, optsRef.current.renderMode);
        if (revokeAfter) URL.revokeObjectURL(url);
      },
      undefined,
      () => {
        if (revokeAfter) URL.revokeObjectURL(url);
        if (onError) onError();
      }
    );
  }

  // Load selected built-in or generated URL .glb 3D model
  useEffect(() => {
    const ctx = sceneRef.current;
    if (!ctx || selectedModel.startsWith("custom:")) return;

    if (selectedModel.startsWith("/api/generated/")) {
      const [urlPath] = selectedModel.split("|");
      loadGlbUrl(urlPath, false);
      return;
    }

    const low = selectedModel.toLowerCase();
    const builtinUrl = low.includes("hulkbuster")
      ? "/api/generated/models/hulkbuster.glb"
      : low.includes("quantum")
      ? "/api/generated/models/quantum_core.glb"
      : low.includes("arc")
      ? "/api/generated/models/arc_reactor_mk_vii.glb"
      : low.includes("helmet")
      ? "/api/generated/models/iron_man_helmet.glb"
      : "/api/generated/models/iron_man_mark_85.glb";

    const loadFallbackProcedural = () => {
      const cur = sceneRef.current;
      if (!cur) return;
      cur.edgeOverlays.forEach((e) => e.removeFromParent());
      cur.edgeOverlays = [];
      while (cur.modelGroup.children.length) {
        cur.modelGroup.remove(cur.modelGroup.children[0]);
      }
      const built = low.includes("arc")
        ? buildArcReactor()
        : low.includes("helmet")
        ? buildIronManHelmetBust()
        : buildIronManMark85();
      built.traverse((obj) => {
        if ((obj as THREE.Mesh).isMesh) {
          const mesh = obj as THREE.Mesh;
          cur.originalMats.set(mesh, mesh.material);
        }
      });
      cur.modelGroup.add(built);
      prepareExplodeRig(cur, built);
      applyModeToScene(cur, optsRef.current.renderMode);
    };

    loadGlbUrl(builtinUrl, false, loadFallbackProcedural);
  }, [selectedModel]);

  // Barehands Webcam Hand Control inside 3D Viewport
  useEffect(() => {
    if (!handCamOn) {
      if (pipVideoRef.current?.srcObject) {
        (pipVideoRef.current.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
        pipVideoRef.current.srcObject = null;
      }
      setHandCamStatus("");
      return;
    }

    let cancelled = false;
    let rafId = 0;
    const filters: [HandFilterState, HandFilterState] = [createHandFilterState(), createHandFilterState()];
    let lastVidTime = -1;
    let prevPinchPos: { x: number; y: number } | null = null;
    let prevTwoDist: number | null = null;
    let clawHoldStart = 0;

    (async () => {
      try {
        setHandCamStatus("Initializing camera & MediaPipe...");
        const vid = pipVideoRef.current;
        if (!vid) return;
        const { label } = await startResilientCamera(vid, localStorage.getItem("jarvis-cam-id"));
        if (cancelled) return;
        const landmarker = await getSharedHandLandmarker();
        if (cancelled) return;
        setHandCamStatus(`Live: ${label.slice(0, 22)}`);

        const step = () => {
          if (cancelled) return;
          const v = pipVideoRef.current;
          const c = pipCanvasRef.current;
          if (v && c && v.readyState >= 2 && v.currentTime !== lastVidTime) {
            lastVidTime = v.currentTime;
            const res = landmarker.detectForVideo(v, performance.now());
            const ctx2 = c.getContext("2d");
            if (ctx2) {
              ctx2.clearRect(0, 0, c.width, c.height);
              const hands = (res.landmarks || []).slice(0, 2).map((lms, idx) =>
                analyzeSingleHand(idx, lms, c.width, c.height, v.videoWidth, v.videoHeight, filters[idx], performance.now())
              );
              drawCyberHandOverlay(ctx2, hands, c.width, c.height, v.videoWidth, v.videoHeight);

              const sceneCtx = sceneRef.current;
              if (sceneCtx) {
                const pinchedHands = hands.filter((h) => h.pinched);
                if (pinchedHands.length === 2) {
                  const d = Math.hypot(
                    pinchedHands[0].screenX - pinchedHands[1].screenX,
                    pinchedHands[0].screenY - pinchedHands[1].screenY
                  );
                  if (prevTwoDist !== null) {
                    const delta = (prevTwoDist - d) * 0.04;
                    const dir = sceneCtx.camera.position.clone().sub(sceneCtx.controls.target);
                    const newLen = Math.max(2.1, Math.min(9.5, dir.length() + delta));
                    dir.setLength(newLen);
                    sceneCtx.camera.position.copy(sceneCtx.controls.target).add(dir);
                  }
                  prevTwoDist = d;
                  prevPinchPos = null;
                } else if (pinchedHands.length === 1) {
                  prevTwoDist = null;
                  const h = pinchedHands[0];
                  if (prevPinchPos) {
                    const dx = h.screenX - prevPinchPos.x;
                    const dy = h.screenY - prevPinchPos.y;
                    const offset = sceneCtx.camera.position.clone().sub(sceneCtx.controls.target);
                    const sph = new THREE.Spherical().setFromVector3(offset);
                    sph.theta -= dx * 0.028;
                    sph.phi = Math.max(0.25, Math.min(Math.PI - 0.25, sph.phi - dy * 0.022));
                    offset.setFromSpherical(sph);
                    sceneCtx.camera.position.copy(sceneCtx.controls.target).add(offset);
                    sceneCtx.controls.update();
                  }
                  prevPinchPos = { x: h.screenX, y: h.screenY };
                } else {
                  prevPinchPos = null;
                  prevTwoDist = null;
                }

                // Peace cycles render spectrum; ThumbsDown assembles; Repulsor tests blast spin + explode
                for (const h of hands) {
                  if (h.justEnteredPose === "PEACE") {
                    audioFx.playModeSwitch();
                    setRenderMode((m) =>
                      m === "armor" ? "gold_holo" : m === "gold_holo" ? "cyan_holo" : m === "cyan_holo" ? "wireframe" : "armor"
                    );
                  } else if (h.justEnteredPose === "THUMBS_DOWN") {
                    setExplodeAmt(0);
                    audioFx.playShakeCancel();
                  } else if (h.repulsor) {
                    audioFx.playRepulsorBlast();
                    setExplodeAmt(0.75);
                  }
                }

                // Claw triggers Exploded Schematic View cleanly
                const anyClaw = hands.some((h) => h.claw);
                if (anyClaw) {
                  if (!clawHoldStart) clawHoldStart = performance.now();
                  if (performance.now() - clawHoldStart > 450) {
                    setExplodeAmt((cur) => (cur < 0.5 ? 1 : cur));
                    audioFx.playSnapPull();
                    clawHoldStart = performance.now() + 1200;
                  }
                } else {
                  clawHoldStart = 0;
                }
              }
            }
          }
          rafId = requestAnimationFrame(step);
        };
        rafId = requestAnimationFrame(step);
      } catch (err) {
        if (!cancelled) {
          setHandCamStatus(err instanceof Error ? err.message : "Camera permission denied or missing");
        }
      }
    })();

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      if (pipVideoRef.current?.srcObject) {
        (pipVideoRef.current.srcObject as MediaStream).getTracks().forEach((t) => t.stop());
      }
    };
  }, [handCamOn]);

  // Apply Yellow-Gold Fresnel Hologram, Cyan Hologram, or Full Armor PBR mode
  useEffect(() => {
    const ctx = sceneRef.current;
    if (!ctx) return;
    applyModeToScene(ctx, renderMode);
  }, [renderMode]);

  function handleGlbUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    loadGlbUrl(url, true);
    setSelectedModel(`custom:${file.name}`);
  }

  async function handleGenerateCustom(e: FormEvent) {
    e.preventDefault();
    if (!genPrompt.trim() || generating) return;
    setGenerating(true);
    setActionMsg(`Synthesizing 3D hologram for "${genPrompt.trim()}"...`);
    try {
      const r = await fetch("/api/models/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: genPrompt.trim() }),
      });
      const d = await r.json();
      if (d.ok && d.url) {
        setSelectedModel(`${d.url}|${d.title}`);
        setGenPrompt("");
        setActionMsg(`Generated ${d.name} (${d.size_kb} KB)`);
        refreshModelsList();
      } else {
        setActionMsg("Failed to synthesize custom hologram.");
      }
    } catch {
      setActionMsg("Generation error.");
    } finally {
      setGenerating(false);
    }
  }

  async function openCurrentInBlender() {
    const fname = selectedModel.startsWith("/api/generated/models/")
      ? selectedModel.split("|")[0].split("/").pop() || ""
      : "";
    setActionMsg("Opening in Blender...");
    try {
      const r = await fetch("/api/models/open_blender", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: fname }),
      });
      const d = await r.json();
      setActionMsg(d.message || (d.ok ? "Launched Blender." : "Blender not ready."));
    } catch {
      setActionMsg("Could not launch Blender.");
    }
  }

  async function openModelsFolder() {
    await fetch("/api/models/open_folder", { method: "POST" });
  }

  const displayLabel = selectedModel.startsWith("/api/generated/")
    ? (selectedModel.split("|")[1] || selectedModel.split("/").pop() || "Custom Hologram")
    : selectedModel.replace(/^custom:/, "");

  return (
    <div className="modal-backdrop holo-backdrop" onClick={onClose}>
      <div className="holo-modal" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head" style={{ borderBottom: "1px solid rgba(0,240,255,0.28)", paddingBottom: 10 }}>
          <span className="panel-title mono" style={{ color: "#ffd166", letterSpacing: 2 }}>
            <Box size={16} color="#ffd000" /> JARVIS 3D VIEWPORT CANVAS
          </span>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="holo-grid">
          <div className="holo-canvas-box">
            {showHud && (
              <>
                <div className="holo-hud-top mono">
                  <span>// STARK HUD V10.0 · CORE_TEMP: 43.9°C</span>
                  <span>
                    // {renderMode.replace("_", " ").toUpperCase()}
                    {explodeAmt > 0.05 ? ` · EXPLODED ${Math.round(explodeAmt * 100)}%` : ""}
                  </span>
                </div>
                <div className="holo-scan-overlay" />
                {explodeAmt > 0.42 && (
                  <div className="holo-callouts mono">
                    <div className="holo-callout c1">[01] CRANIUM / OPTICS · LOCKED</div>
                    <div className="holo-callout c2">[02] PALLADIUM ARC · 3.2 GJ/S</div>
                    <div className="holo-callout c3">[03] REPULSOR ARRAY · ARMED</div>
                    <div className="holo-callout c4">[04] EXOSKELETON · TITANIUM</div>
                  </div>
                )}
              </>
            )}

            {handCamOn && (
              <div className="holo-pip-box">
                <video ref={pipVideoRef} autoPlay playsInline muted className="holo-pip-video" />
                <canvas ref={pipCanvasRef} width={180} height={108} className="holo-pip-canvas" />
                <div className="holo-pip-label mono">{handCamStatus || "Hand Tracking"}</div>
              </div>
            )}

            <div ref={mountRef} style={{ width: "100%", height: "400px", cursor: "grab" }} />

            <div className="holo-hud-controls">
              <button
                type="button"
                className={`btn-holo ${renderMode === "gold_holo" ? "active" : ""}`}
                onClick={() => {
                  setRenderMode("gold_holo");
                  audioFx.playModeSwitch();
                }}
              >
                <Sparkles size={12} color="#ffd000" /> GOLD HOLOGRAM
              </button>
              <button
                type="button"
                className={`btn-holo ${renderMode === "cyan_holo" ? "active" : ""}`}
                onClick={() => {
                  setRenderMode("cyan_holo");
                  audioFx.playModeSwitch();
                }}
              >
                <Sparkles size={12} color="#00f0ff" /> CYAN HOLO
              </button>
              <button
                type="button"
                className={`btn-holo ${renderMode === "crimson_holo" ? "active" : ""}`}
                onClick={() => {
                  setRenderMode("crimson_holo");
                  audioFx.playModeSwitch();
                }}
              >
                CRIMSON
              </button>
              <button
                type="button"
                className={`btn-holo ${renderMode === "wireframe" ? "active" : ""}`}
                onClick={() => {
                  setRenderMode("wireframe");
                  audioFx.playModeSwitch();
                }}
              >
                BLUEPRINT
              </button>
              <button
                type="button"
                className={`btn-holo ${renderMode === "armor" ? "active" : ""}`}
                onClick={() => {
                  setRenderMode("armor");
                  audioFx.playModeSwitch();
                }}
              >
                ARMOR PBR
              </button>
              <button
                type="button"
                className={`btn-holo ${explodeAmt > 0.4 ? "active" : ""}`}
                onClick={() => {
                  const next = explodeAmt > 0.4 ? 0 : 1;
                  setExplodeAmt(next);
                  audioFx.playSnapPull();
                }}
              >
                <Layers size={12} color="#ffd166" /> {explodeAmt > 0.4 ? "ASSEMBLE" : "EXPLODE"}
              </button>
              <input
                type="range"
                min={0}
                max={100}
                value={Math.round(explodeAmt * 100)}
                onChange={(e) => setExplodeAmt(Number(e.target.value) / 100)}
                title="Exploded Schematic View"
                style={{ width: 68, accentColor: "#00f0ff" }}
              />
              <button
                type="button"
                className={`btn-holo ${handCamOn ? "active" : ""}`}
                onClick={() => setHandCamOn(!handCamOn)}
                title="Control 3D Hologram with Webcam Barehands Gestures"
              >
                <Hand size={12} color="#6ee7b7" /> HAND CAM
              </button>
              <button type="button" className={`btn-holo ${showGrid ? "active" : ""}`} onClick={() => setShowGrid(!showGrid)}>
                <Grid size={12} /> GRID
              </button>
              <button type="button" className={`btn-holo ${autoRotate ? "active" : ""}`} onClick={() => setAutoRotate(!autoRotate)}>
                AUTO ROTATE
              </button>
              <button type="button" className={`btn-holo ${showHud ? "active" : ""}`} onClick={() => setShowHud(!showHud)}>
                HUD
              </button>
              <button
                type="button"
                className="btn-holo"
                onClick={() => {
                  const ctx = sceneRef.current;
                  setExplodeAmt(0);
                  if (ctx) {
                    ctx.camera.position.set(1.65, 0.42, 4.45);
                    ctx.controls.target.set(0, 0.04, 0);
                    ctx.controls.update();
                  }
                }}
              >
                <RotateCcw size={12} /> RESET
              </button>
            </div>
          </div>

          <div className="holo-inspector">
            <div className="metric-box" style={{ borderColor: "rgba(255,208,0,0.34)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#ffd166" }}>ASSET: {displayLabel.toUpperCase()}</div>
              <div className="mono" style={{ fontSize: 11, color: "#94a3b8", marginTop: 4 }}>
                Format: WebGL Hologram · GLB/GLTF · Blender {blenderInstalled ? "Ready" : "Detectable"}
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#6ee7b7", marginTop: 4 }}>
                // TELEMETRY YAW:{telemetry.yaw} · PITCH:{telemetry.pitch} · DIST:{telemetry.dist}
              </div>
              <div className="row-gap" style={{ marginTop: 8 }}>
                <button type="button" className="btn-holo" onClick={openCurrentInBlender}>
                  Open in Blender
                </button>
                <button type="button" className="btn-holo" onClick={openModelsFolder}>
                  <FolderOpen size={12} /> Open Folder
                </button>
              </div>
              {actionMsg && (
                <div className="mono" style={{ fontSize: 10.5, color: "#fcd34d", marginTop: 6 }}>
                  {actionMsg}
                </div>
              )}
            </div>

            <div className="metric-box" style={{ borderColor: "rgba(255,208,0,0.32)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#ffd166", marginBottom: 6 }}>
                <Wand2 size={12} /> CREATE ANY 3D HOLOGRAM
              </div>
              <form onSubmit={handleGenerateCustom} className="row-gap" style={{ marginBottom: 8 }}>
                <input
                  className="hud-input"
                  style={{ flex: 1 }}
                  value={genPrompt}
                  onChange={(e) => setGenPrompt(e.target.value)}
                  placeholder="Fighter jet, sports car, DNA, dragon..."
                />
                <button type="submit" className="btn-gold" disabled={generating}>
                  {generating ? "..." : "Make"}
                </button>
              </form>
              <div className="row-gap">
                {["Fighter Jet", "Sports Car", "Rocket", "Drone", "DNA Helix", "Planet", "Mjolnir Hammer"].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    className="btn-dark"
                    style={{ fontSize: 11, padding: "4px 8px" }}
                    onClick={async () => {
                      setGenerating(true);
                      setActionMsg(`Synthesizing ${preset}...`);
                      try {
                        const r = await fetch("/api/models/generate", {
                          method: "POST",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ prompt: preset }),
                        });
                        const d = await r.json();
                        if (d.ok && d.url) {
                          setSelectedModel(`${d.url}|${d.title}`);
                          setActionMsg(`Projected ${d.title}`);
                          refreshModelsList();
                        }
                      } finally {
                        setGenerating(false);
                      }
                    }}
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </div>

            <div className="metric-box" style={{ borderColor: "rgba(0,240,255,0.28)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#38bdf8", marginBottom: 8 }}>BUILT-IN &amp; GENERATED .GLB</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 170, overflowY: "auto" }}>
                {["Iron Man Mark 85", "Hulkbuster Mk 44", "Iron Man Helmet", "Arc Reactor Mk VII", "Quantum Core"].map((m) => (
                  <button
                    key={m}
                    type="button"
                    className={`btn-holo ${selectedModel === m ? "active" : ""}`}
                    onClick={() => setSelectedModel(m)}
                  >
                    {m}
                  </button>
                ))}
                {savedModels
                  .filter(
                    (gm) =>
                      ![
                        "iron_man_mark_85.glb",
                        "hulkbuster.glb",
                        "iron_man_helmet.glb",
                        "arc_reactor_mk_vii.glb",
                        "quantum_core.glb",
                      ].includes(gm.name)
                  )
                  .map((gm) => (
                  <button
                    key={gm.name}
                    type="button"
                    className={`btn-holo ${selectedModel.startsWith(gm.url) ? "active" : ""}`}
                    onClick={() => setSelectedModel(`${gm.url}|${gm.name.replace(/\.glb$/i, "").replace(/_/g, " ")}`)}
                  >
                    {gm.name}
                  </button>
                ))}
                <label className="btn-holo" style={{ justifyContent: "center" }}>
                  <Upload size={12} /> Import .GLB / .GLTF
                  <input type="file" accept=".glb,.gltf" hidden onChange={handleGlbUpload} />
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
