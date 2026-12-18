import { ChangeEvent, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { Box, Grid, RotateCcw, Sparkles, Upload, X } from "lucide-react";

interface Viewport3DModalProps {
  modelName: string;
  onClose: () => void;
}

function buildIronManMark85(): THREE.Group {
  const suit = new THREE.Group();

  const redArmor = new THREE.MeshStandardMaterial({
    color: 0xb91c1c,
    metalness: 0.85,
    roughness: 0.24,
  });
  const goldArmor = new THREE.MeshStandardMaterial({
    color: 0xfbbf24,
    metalness: 0.9,
    roughness: 0.18,
  });
  const titanium = new THREE.MeshStandardMaterial({
    color: 0x334155,
    metalness: 0.82,
    roughness: 0.35,
  });
  const glowCyan = new THREE.MeshBasicMaterial({ color: 0x67e8f9 });

  // Helmet & Sculpted Gold Faceplate
  const headGroup = new THREE.Group();
  headGroup.position.set(0, 1.56, 0);
  const skull = new THREE.Mesh(new THREE.SphereGeometry(0.24, 28, 24), redArmor);
  skull.scale.set(0.92, 1.12, 1.02);
  headGroup.add(skull);

  const faceplate = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.14, 0.34, 16), goldArmor);
  faceplate.position.set(0, -0.02, 0.12);
  faceplate.scale.set(0.95, 1.0, 0.72);
  headGroup.add(faceplate);

  // Glowing Visor Eyes
  const eyeGeo = new THREE.BoxGeometry(0.085, 0.026, 0.04);
  const leftEye = new THREE.Mesh(eyeGeo, glowCyan);
  leftEye.position.set(-0.072, 0.04, 0.235);
  leftEye.rotation.z = -0.14;
  const rightEye = new THREE.Mesh(eyeGeo, glowCyan);
  rightEye.position.set(0.072, 0.04, 0.235);
  rightEye.rotation.z = 0.14;
  headGroup.add(leftEye, rightEye);
  suit.add(headGroup);

  // Neck
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.13, 0.16, 16), titanium);
  neck.position.set(0, 1.28, 0);
  suit.add(neck);

  // Sculpted Chest Plate & Clavicle Armor
  const chest = new THREE.Mesh(new THREE.CylinderGeometry(0.46, 0.34, 0.62, 24), redArmor);
  chest.position.set(0, 0.92, 0);
  chest.scale.set(1.06, 1.0, 0.64);
  suit.add(chest);

  const shoulderTrim = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.045, 12, 28, Math.PI), goldArmor);
  shoulderTrim.position.set(0, 1.15, 0.06);
  shoulderTrim.rotation.x = Math.PI * 0.52;
  suit.add(shoulderTrim);

  // Glowing Chest Arc Reactor
  const reactorOuter = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.022, 12, 28), titanium);
  reactorOuter.position.set(0, 0.96, 0.29);
  const reactorCore = new THREE.Mesh(new THREE.CircleGeometry(0.092, 24), glowCyan);
  reactorCore.position.set(0, 0.96, 0.305);
  suit.add(reactorOuter, reactorCore);

  // Segmented Abs & Waist
  for (let i = 0; i < 3; i++) {
    const ab = new THREE.Mesh(new THREE.CylinderGeometry(0.33 - i * 0.015, 0.31 - i * 0.015, 0.13, 20), i % 2 === 0 ? goldArmor : redArmor);
    ab.position.set(0, 0.55 - i * 0.14, 0);
    ab.scale.set(1.0, 1.0, 0.64);
    suit.add(ab);
  }

  const pelvis = new THREE.Mesh(new THREE.CylinderGeometry(0.31, 0.24, 0.24, 20), redArmor);
  pelvis.position.set(0, 0.12, 0);
  pelvis.scale.set(1.0, 1.0, 0.68);
  suit.add(pelvis);

  // Arms, Pauldrons & Palm Repulsors
  for (const side of [-1, 1]) {
    const pauldron = new THREE.Mesh(new THREE.SphereGeometry(0.19, 20, 16), redArmor);
    pauldron.position.set(side * 0.56, 1.12, 0);
    pauldron.scale.set(1.05, 0.88, 0.95);
    suit.add(pauldron);

    const bicep = new THREE.Mesh(new THREE.CapsuleGeometry(0.105, 0.34, 8, 16), goldArmor);
    bicep.position.set(side * 0.62, 0.8, 0);
    bicep.rotation.z = side * 0.16;
    suit.add(bicep);

    const forearm = new THREE.Mesh(new THREE.CylinderGeometry(0.105, 0.082, 0.42, 16), redArmor);
    forearm.position.set(side * 0.69, 0.38, 0.05);
    forearm.rotation.z = side * 0.1;
    forearm.rotation.x = -0.15;
    suit.add(forearm);

    const repulsor = new THREE.Mesh(new THREE.SphereGeometry(0.045, 12, 12), glowCyan);
    repulsor.position.set(side * 0.72, 0.14, 0.09);
    suit.add(repulsor);
  }

  // Legs, Knee Armor, Shins & Boots
  for (const side of [-1, 1]) {
    const thigh = new THREE.Mesh(new THREE.CapsuleGeometry(0.13, 0.48, 8, 18), goldArmor);
    thigh.position.set(side * 0.21, -0.32, 0);
    suit.add(thigh);

    const knee = new THREE.Mesh(new THREE.SphereGeometry(0.12, 16, 14), redArmor);
    knee.position.set(side * 0.21, -0.64, 0.04);
    suit.add(knee);

    const shin = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.09, 0.54, 18), redArmor);
    shin.position.set(side * 0.21, -0.96, 0);
    suit.add(shin);

    const boot = new THREE.Mesh(new THREE.BoxGeometry(0.19, 0.12, 0.32), redArmor);
    boot.position.set(side * 0.21, -1.28, 0.06);
    suit.add(boot);
  }

  return suit;
}

function buildArcReactor(): THREE.Group {
  const grp = new THREE.Group();
  const metal = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.9, roughness: 0.22 });
  const gold = new THREE.MeshStandardMaterial({ color: 0xfbbf24, metalness: 0.92, roughness: 0.18 });
  const glow = new THREE.MeshBasicMaterial({ color: 0x00f0ff });

  const outerRing = new THREE.Mesh(new THREE.TorusGeometry(1.05, 0.12, 18, 48), metal);
  const innerRing = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.065, 16, 40), glow);
  const centerCore = new THREE.Mesh(new THREE.CylinderGeometry(0.38, 0.38, 0.18, 32), glow);
  centerCore.rotation.x = Math.PI * 0.5;
  grp.add(outerRing, innerRing, centerCore);

  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * Math.PI * 2;
    const coil = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.28, 0.22), gold);
    coil.position.set(Math.cos(a) * 1.02, Math.sin(a) * 1.02, 0);
    coil.rotation.z = a + Math.PI * 0.5;
    grp.add(coil);
  }
  return grp;
}

export function Viewport3DModal({ modelName, onClose }: Viewport3DModalProps) {
  const [selectedModel, setSelectedModel] = useState(modelName);
  const [hologramMode, setHologramMode] = useState(false);
  const [showGrid, setShowGrid] = useState(true);
  const [autoRotate, setAutoRotate] = useState(true);
  const [telemetry, setTelemetry] = useState({ yaw: "0.00", pitch: "0.00", dist: "4.8" });

  const mountRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<{
    scene: THREE.Scene;
    modelGroup: THREE.Group;
    gridGroup: THREE.Group;
    controls: OrbitControls;
    camera: THREE.PerspectiveCamera;
    originalMats: WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>;
  } | null>(null);

  const optsRef = useRef({ hologramMode, showGrid, autoRotate });
  optsRef.current = { hologramMode, showGrid, autoRotate };

  useEffect(() => {
    setSelectedModel(modelName);
  }, [modelName]);

  useEffect(() => {
    const box = mountRef.current;
    if (!box) return;

    const w = box.clientWidth || 560;
    const h = 380;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.25;
    box.innerHTML = "";
    box.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100);
    camera.position.set(0.6, 0.5, 4.7);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.autoRotate = true;
    controls.autoRotateSpeed = 1.8;

    scene.add(new THREE.AmbientLight(0xdbeafe, 0.75));
    const keyLight = new THREE.DirectionalLight(0xfff1d6, 2.4);
    keyLight.position.set(3, 5, 4);
    const rimLight = new THREE.DirectionalLight(0x00f0ff, 1.8);
    rimLight.position.set(-4, 2, -3);
    const reactorLight = new THREE.PointLight(0x00f0ff, 2.2, 6);
    reactorLight.position.set(0, 0.8, 1.2);
    scene.add(keyLight, rimLight, reactorLight);

    const gridGroup = new THREE.Group();
    const gridHelper = new THREE.GridHelper(6, 20, 0x00f0ff, 0x0c4a6e);
    gridHelper.position.y = -1.42;
    gridGroup.add(gridHelper);
    for (const r of [0.85, 1.45, 2.05]) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(r, r + 0.015, 64),
        new THREE.MeshBasicMaterial({ color: 0x00f0ff, side: THREE.DoubleSide, transparent: true, opacity: 0.45 })
      );
      ring.rotation.x = -Math.PI * 0.5;
      ring.position.y = -1.41;
      gridGroup.add(ring);
    }
    scene.add(gridGroup);

    const modelGroup = new THREE.Group();
    scene.add(modelGroup);

    const originalMats = new WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>();
    sceneRef.current = { scene, modelGroup, gridGroup, controls, camera, originalMats };

    let animId = 0;
    let tick = 0;
    const loop = () => {
      controls.autoRotate = optsRef.current.autoRotate;
      controls.update();
      gridGroup.visible = optsRef.current.showGrid;
      renderer.render(scene, camera);

      tick++;
      if (tick % 10 === 0) {
        setTelemetry({
          yaw: controls.getAzimuthalAngle().toFixed(2),
          pitch: controls.getPolarAngle().toFixed(2),
          dist: camera.position.length().toFixed(2),
        });
      }
      animId = requestAnimationFrame(loop);
    };
    animId = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(animId);
      controls.dispose();
      renderer.dispose();
      sceneRef.current = null;
    };
  }, []);

  // Load selected built-in 3D model
  useEffect(() => {
    const ctx = sceneRef.current;
    if (!ctx) return;
    if (selectedModel.startsWith("custom:")) return;

    while (ctx.modelGroup.children.length) {
      ctx.modelGroup.remove(ctx.modelGroup.children[0]);
    }
    const built = selectedModel.toLowerCase().includes("arc") ? buildArcReactor() : buildIronManMark85();
    built.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        ctx.originalMats.set(mesh, mesh.material);
      }
    });
    ctx.modelGroup.add(built);
  }, [selectedModel]);

  // Toggle Hologram Cyan Wireframe Shader
  useEffect(() => {
    const ctx = sceneRef.current;
    if (!ctx) return;
    const holoMat = new THREE.MeshBasicMaterial({
      color: 0x00f0ff,
      wireframe: true,
      transparent: true,
      opacity: 0.72,
    });
    ctx.modelGroup.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        if (hologramMode) {
          if (!ctx.originalMats.has(mesh)) ctx.originalMats.set(mesh, mesh.material);
          mesh.material = holoMat;
        } else {
          const orig = ctx.originalMats.get(mesh);
          if (orig) mesh.material = orig;
        }
      }
    });
  }, [hologramMode, selectedModel]);

  function handleGlbUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    const ctx = sceneRef.current;
    if (!file || !ctx) return;

    const url = URL.createObjectURL(file);
    const loader = new GLTFLoader();
    loader.load(
      url,
      (gltf) => {
        while (ctx.modelGroup.children.length) {
          ctx.modelGroup.remove(ctx.modelGroup.children[0]);
        }
        const root = gltf.scene;
        const b = new THREE.Box3().setFromObject(root);
        const sz = b.getSize(new THREE.Vector3()).length() || 1;
        const center = b.getCenter(new THREE.Vector3());
        root.position.sub(center);
        root.scale.setScalar(2.8 / sz);
        root.traverse((obj) => {
          if ((obj as THREE.Mesh).isMesh) {
            const m = obj as THREE.Mesh;
            ctx.originalMats.set(m, m.material);
          }
        });
        ctx.modelGroup.add(root);
        setSelectedModel(`custom:${file.name}`);
        URL.revokeObjectURL(url);
      },
      undefined,
      () => URL.revokeObjectURL(url)
    );
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="holo-modal" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head" style={{ borderBottom: "1px solid rgba(0,240,255,0.22)", paddingBottom: 10 }}>
          <span className="panel-title mono" style={{ color: "#67e8f9", letterSpacing: 2 }}>
            <Box size={16} color="#00f0ff" /> JARVIS 3D VIEWPORT CANVAS
          </span>
          <button type="button" className="icon-btn" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="holo-grid">
          <div className="holo-canvas-box">
            <div className="holo-hud-top mono">
              <span>// JARVIS HUD V6.5</span>
              <span>// DIAGNOSTIC OVERLAY</span>
            </div>

            <div ref={mountRef} style={{ width: "100%", height: "380px", cursor: "grab" }} />

            <div className="holo-hud-controls">
              <button type="button" className={`btn-holo ${showGrid ? "active" : ""}`} onClick={() => setShowGrid(!showGrid)}>
                <Grid size={12} /> GRID
              </button>
              <button
                type="button"
                className={`btn-holo ${hologramMode ? "active" : ""}`}
                onClick={() => setHologramMode(!hologramMode)}
              >
                <Sparkles size={12} /> HOLOGRAM
              </button>
              <button type="button" className={`btn-holo ${autoRotate ? "active" : ""}`} onClick={() => setAutoRotate(!autoRotate)}>
                AUTO ROTATE
              </button>
              <button
                type="button"
                className="btn-holo"
                onClick={() => {
                  const ctx = sceneRef.current;
                  if (ctx) {
                    ctx.camera.position.set(0.6, 0.5, 4.7);
                    ctx.controls.reset();
                  }
                }}
              >
                <RotateCcw size={12} /> RESET
              </button>
            </div>
          </div>

          <div className="holo-inspector">
            <div className="metric-box" style={{ borderColor: "rgba(0,240,255,0.28)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#38bdf8" }}>ASSET INSPECTOR</div>
              <div style={{ fontSize: 16, fontWeight: 700, color: "#f8fafc", marginTop: 4 }}>
                {selectedModel.replace(/^custom:/, "")}
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#6ee7b7", marginTop: 4 }}>
                Status: WebGL 3D Active · 60 FPS
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#94a3b8", marginTop: 6 }}>
                Yaw: {telemetry.yaw} · Pitch: {telemetry.pitch} · Dist: {telemetry.dist}
              </div>
              <div style={{ fontSize: 11.5, color: "#94a3b8", marginTop: 6 }}>
                Drag to rotate • Right-drag to pan • Scroll to zoom
              </div>
            </div>

            <div className="metric-box" style={{ borderColor: "rgba(0,240,255,0.22)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#38bdf8", marginBottom: 8 }}>MODELS &amp; .GLB LOADER</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
                {["Iron Man Mark 85", "Arc Reactor Mk VII"].map((m) => (
                  <button
                    key={m}
                    type="button"
                    className={`btn-holo ${selectedModel === m ? "active" : ""}`}
                    onClick={() => setSelectedModel(m)}
                  >
                    {m}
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
