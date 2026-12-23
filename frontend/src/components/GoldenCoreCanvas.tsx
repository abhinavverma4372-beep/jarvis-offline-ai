import { useEffect, useRef } from "react";
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

export type HoloTheme = "gold" | "cyan" | "crimson";

interface GoldenCoreCanvasProps {
  speaking: boolean;
  listening: boolean;
  active: boolean;
  dimmed?: boolean;
  dockedRight?: boolean;
  showConstellation?: boolean;
  holoTheme?: HoloTheme;
  voiceLevel?: number;
  voiceHearing?: boolean;
}

function createGlowTexture(stops: [number, string][]): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [offset, color] of stops) {
    g.addColorStop(offset, color);
  }
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

function extractUniqueVertices(geo: THREE.BufferGeometry): Float32Array {
  const pos = geo.getAttribute("position");
  const seen = new Set<string>();
  const verts: number[] = [];
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const key = `${x.toFixed(3)},${y.toFixed(3)},${z.toFixed(3)}`;
    if (!seen.has(key)) {
      seen.add(key);
      verts.push(x, y, z);
    }
  }
  return new Float32Array(verts);
}

export function GoldenCoreCanvas({
  speaking,
  listening,
  active,
  dimmed = false,
  dockedRight = false,
  showConstellation = false,
  holoTheme = "gold",
  voiceLevel = 0,
  voiceHearing = false,
}: GoldenCoreCanvasProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const stateRef = useRef({
    speaking,
    listening,
    active,
    dimmed,
    dockedRight,
    showConstellation,
    holoTheme,
    voiceLevel,
    voiceHearing,
  });
  stateRef.current = {
    speaking,
    listening,
    active,
    dimmed,
    dockedRight,
    showConstellation,
    holoTheme,
    voiceLevel,
    voiceHearing,
  };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const w = window.innerWidth;
    const h = window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(dpr);
    renderer.setSize(w, h);
    renderer.setClearColor(0x000000, 1);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.02;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.set(0, 0, 7.6);

    // Calibrated bloom keeps deep #000000 background razor-clean and turns amber plasma fiery without white washout
    let composer: EffectComposer | null = null;
    let bloomPass: UnrealBloomPass | null = null;
    try {
      composer = new EffectComposer(renderer);
      composer.setPixelRatio(dpr);
      composer.setSize(w, h);
      composer.addPass(new RenderPass(scene, camera));
      bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.36, 0.28, 0.34);
      composer.addPass(bloomPass);
      composer.addPass(new OutputPass());
    } catch {
      composer = null;
      bloomPass = null;
    }

    // Fiery Stark Amber-Orange gradients matching Shorts #5, #12, #14, #18
    const emberTex = createGlowTexture([
      [0, "rgba(255,252,235,1)"],
      [0.2, "rgba(255,180,55,0.95)"],
      [0.52, "rgba(255,95,0,0.42)"],
      [1, "rgba(0,0,0,0)"],
    ]);
    const coreTex = createGlowTexture([
      [0, "rgba(255,255,245,1)"],
      [0.16, "rgba(255,205,85,0.96)"],
      [0.42, "rgba(255,105,0,0.48)"],
      [0.72, "rgba(200,52,0,0.10)"],
      [1, "rgba(0,0,0,0)"],
    ]);
    const haloTex = createGlowTexture([
      [0, "rgba(255,120,10,0.30)"],
      [0.45, "rgba(235,75,0,0.10)"],
      [1, "rgba(0,0,0,0)"],
    ]);

    const coreGroup = new THREE.Group();
    scene.add(coreGroup);

    // 1. Compact Molten Center Core + Tight Fiery Atmosphere Halo (never blows out into foggy yellow blob)
    const haloMat = new THREE.SpriteMaterial({
      map: haloTex,
      color: 0xff7b00,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const haloSprite = new THREE.Sprite(haloMat);
    haloSprite.scale.set(2.35, 2.35, 1);
    coreGroup.add(haloSprite);

    const coreMat = new THREE.SpriteMaterial({
      map: coreTex,
      color: 0xffae34,
      transparent: true,
      opacity: 0.98,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const coreSprite = new THREE.Sprite(coreMat);
    coreSprite.scale.set(0.66, 0.66, 1);
    coreGroup.add(coreSprite);

    // 2. Crisp Amber Geodesic Sphere Web (outer detail 2 + inner detail 1)
    const outerIco = new THREE.IcosahedronGeometry(1.12, 2);
    const wireMat = new THREE.LineBasicMaterial({
      color: 0xff8c1a,
      transparent: true,
      opacity: 0.56,
      blending: THREE.AdditiveBlending,
    });
    const outerWire = new THREE.LineSegments(new THREE.WireframeGeometry(outerIco), wireMat);
    coreGroup.add(outerWire);

    const nodePositions = extractUniqueVertices(outerIco);
    const nodeGeo = new THREE.BufferGeometry();
    nodeGeo.setAttribute("position", new THREE.BufferAttribute(nodePositions, 3));
    const nodeMat = new THREE.PointsMaterial({
      size: 0.044,
      map: emberTex,
      color: 0xffc864,
      transparent: true,
      opacity: 0.92,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    outerWire.add(new THREE.Points(nodeGeo, nodeMat));

    const innerIco = new THREE.IcosahedronGeometry(0.72, 1);
    const innerWireMat = new THREE.LineBasicMaterial({
      color: 0xff5e00,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
    });
    const innerWire = new THREE.LineSegments(new THREE.WireframeGeometry(innerIco), innerWireMat);
    coreGroup.add(innerWire);

    // 3. Swirling Fiery Particle Accretion Belts & Sleek Gyroscopic HUD Arc Rings (Shorts #5/#12/#18)
    interface GyroLayer {
      group: THREE.Group;
      speedZ: number;
      speedX: number;
      speedY: number;
      bandMats: THREE.MeshBasicMaterial[];
      ptsMat: THREE.PointsMaterial;
    }
    const gyroLayers: GyroLayer[] = [];

    const ringSpecs: {
      rot: [number, number, number];
      innerR: number;
      outerR: number;
      spans: [number, number][];
      spd: [number, number, number];
      beltMinR: number;
      beltMaxR: number;
      ptCount: number;
      color: number;
    }[] = [
      {
        rot: [0.46, -0.54, 0.25],
        innerR: 1.56,
        outerR: 1.586,
        spans: [
          [0.15, Math.PI * 0.78],
          [Math.PI + 0.3, Math.PI * 0.56],
        ],
        spd: [0.34, 0.08, -0.05],
        beltMinR: 1.38,
        beltMaxR: 1.98,
        ptCount: 1150,
        color: 0xff941a,
      },
      {
        rot: [-0.78, 0.62, 0.14],
        innerR: 1.34,
        outerR: 1.366,
        spans: [
          [0.05, Math.PI * 0.85],
          [Math.PI + 0.2, Math.PI * 0.52],
        ],
        spd: [-0.42, -0.09, 0.07],
        beltMinR: 1.24,
        beltMaxR: 1.72,
        ptCount: 950,
        color: 0xff6200,
      },
      {
        rot: [1.02, 0.18, -0.44],
        innerR: 1.76,
        outerR: 1.78,
        spans: [
          [0.65, Math.PI * 0.66],
          [Math.PI + 0.85, Math.PI * 0.42],
        ],
        spd: [0.24, -0.05, 0.1],
        beltMinR: 1.62,
        beltMaxR: 2.15,
        ptCount: 750,
        color: 0xffb338,
      },
    ];

    ringSpecs.forEach((spec) => {
      const rg = new THREE.Group();
      rg.rotation.set(...spec.rot);
      const bandMats: THREE.MeshBasicMaterial[] = [];

      spec.spans.forEach(([startAngle, arcLen]) => {
        const segGeo = new THREE.RingGeometry(spec.innerR, spec.outerR, 96, 1, startAngle, arcLen);
        const segMat = new THREE.MeshBasicMaterial({
          color: spec.color,
          transparent: true,
          opacity: 0.65,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        bandMats.push(segMat);
        rg.add(new THREE.Mesh(segGeo, segMat));
      });

      const pPos = new Float32Array(spec.ptCount * 3);
      const pCol = new Float32Array(spec.ptCount * 3);
      for (let i = 0; i < spec.ptCount; i++) {
        const a = Math.random() * Math.PI * 2;
        const rr = spec.beltMinR + Math.pow(Math.random(), 0.72) * (spec.beltMaxR - spec.beltMinR);
        const zOff = (Math.random() - 0.5) * 0.14;
        pPos[i * 3] = Math.cos(a) * rr;
        pPos[i * 3 + 1] = Math.sin(a) * rr;
        pPos[i * 3 + 2] = zOff;
        // Rich fiery amber -> burnt orange hue (0.045..0.092) matching Shorts
        const c = new THREE.Color().setHSL(0.046 + Math.random() * 0.046, 1.0, 0.48 + Math.random() * 0.22);
        pCol[i * 3] = c.r;
        pCol[i * 3 + 1] = c.g;
        pCol[i * 3 + 2] = c.b;
      }
      const pGeo = new THREE.BufferGeometry();
      pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
      pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
      const ptsMat = new THREE.PointsMaterial({
        size: 0.036,
        map: emberTex,
        vertexColors: true,
        transparent: true,
        opacity: 0.86,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      rg.add(new THREE.Points(pGeo, ptsMat));

      coreGroup.add(rg);
      gyroLayers.push({
        group: rg,
        speedZ: spec.spd[0],
        speedX: spec.spd[1],
        speedY: spec.spd[2],
        bandMats,
        ptsMat,
      });
    });

    // Precision HUD calibration tick ring
    const tickCount = 72;
    const tickPositions = new Float32Array(tickCount * 6);
    for (let i = 0; i < tickCount; i++) {
      const a = (i / tickCount) * Math.PI * 2;
      const rIn = i % 6 === 0 ? 1.18 : 1.24;
      const rOut = 1.29;
      tickPositions[i * 6] = Math.cos(a) * rIn;
      tickPositions[i * 6 + 1] = Math.sin(a) * rIn;
      tickPositions[i * 6 + 2] = 0;
      tickPositions[i * 6 + 3] = Math.cos(a) * rOut;
      tickPositions[i * 6 + 4] = Math.sin(a) * rOut;
      tickPositions[i * 6 + 5] = 0;
    }
    const tickGeo = new THREE.BufferGeometry();
    tickGeo.setAttribute("position", new THREE.BufferAttribute(tickPositions, 3));
    const tickMat = new THREE.LineBasicMaterial({
      color: 0xffa630,
      transparent: true,
      opacity: 0.44,
      blending: THREE.AdditiveBlending,
    });
    const tickRing = new THREE.LineSegments(tickGeo, tickMat);
    tickRing.rotation.set(0.32, 0.2, 0);
    coreGroup.add(tickRing);

    // Voice-Reactive Radial Equalizer Spectrum Ring (pulses with J.A.R.V.I.S. voice)
    const eqCount = 64;
    const eqPos = new Float32Array(eqCount * 6);
    const eqGeo = new THREE.BufferGeometry();
    eqGeo.setAttribute("position", new THREE.BufferAttribute(eqPos, 3));
    const eqMat = new THREE.LineBasicMaterial({
      color: 0xffd166,
      transparent: true,
      opacity: 0.22,
      blending: THREE.AdditiveBlending,
    });
    const eqRing = new THREE.LineSegments(eqGeo, eqMat);
    coreGroup.add(eqRing);

    // 4. Outer Delicate Amber Ember Dust Swarm (crisp pinpoint dust around sphere)
    const cloudCount = 1600;
    const cloudPos = new Float32Array(cloudCount * 3);
    const cloudBase = new Float32Array(cloudCount * 3);
    const cloudCol = new Float32Array(cloudCount * 3);
    for (let i = 0; i < cloudCount; i++) {
      const u = Math.random();
      const v = Math.random();
      const theta = u * Math.PI * 2;
      const phi = Math.acos(2 * v - 1);
      const r = 1.16 + Math.pow(Math.random(), 0.72) * 0.96;
      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);
      cloudPos[i * 3] = x;
      cloudPos[i * 3 + 1] = y;
      cloudPos[i * 3 + 2] = z;
      cloudBase[i * 3] = x;
      cloudBase[i * 3 + 1] = y;
      cloudBase[i * 3 + 2] = z;

      const c = new THREE.Color().setHSL(0.044 + Math.random() * 0.048, 1.0, 0.46 + Math.random() * 0.24);
      cloudCol[i * 3] = c.r;
      cloudCol[i * 3 + 1] = c.g;
      cloudCol[i * 3 + 2] = c.b;
    }
    const cloudGeo = new THREE.BufferGeometry();
    cloudGeo.setAttribute("position", new THREE.BufferAttribute(cloudPos, 3));
    cloudGeo.setAttribute("color", new THREE.BufferAttribute(cloudCol, 3));
    const cloudMat = new THREE.PointsMaterial({
      size: 0.032,
      map: emberTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.78,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const cloudPoints = new THREE.Points(cloudGeo, cloudMat);
    coreGroup.add(cloudPoints);

    // 5. Symmetrical Fibonacci Radial Energy Shafts with black fade tails (Shorts #14/#18 — zero stray hard edges!)
    const rayCount = 32;
    const rayDirs: THREE.Vector3[] = [];
    const rayBaseLens: number[] = [];
    const rayPositions = new Float32Array(rayCount * 2 * 3);
    const rayColors = new Float32Array(rayCount * 2 * 3);
    const goldenRatio = (1 + Math.sqrt(5)) / 2;
    for (let i = 0; i < rayCount; i++) {
      const y = 1 - ((i + 0.5) / rayCount) * 2;
      const radiusAtY = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = (2 * Math.PI * i) / goldenRatio;
      rayDirs.push(new THREE.Vector3(Math.cos(theta) * radiusAtY, y, Math.sin(theta) * radiusAtY).normalize());
      rayBaseLens.push(1.42 + (i % 3) * 0.16);

      // Start warm amber-white, fade completely to black (0,0,0) at tip
      rayColors[i * 6] = 1.0;
      rayColors[i * 6 + 1] = 0.68;
      rayColors[i * 6 + 2] = 0.15;
      rayColors[i * 6 + 3] = 0.0;
      rayColors[i * 6 + 4] = 0.0;
      rayColors[i * 6 + 5] = 0.0;
    }
    const rayGeo = new THREE.BufferGeometry();
    rayGeo.setAttribute("position", new THREE.BufferAttribute(rayPositions, 3));
    rayGeo.setAttribute("color", new THREE.BufferAttribute(rayColors, 3));
    const rayMat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.55,
      blending: THREE.AdditiveBlending,
    });
    const rayLines = new THREE.LineSegments(rayGeo, rayMat);
    coreGroup.add(rayLines);

    // 6. Subtle Cyan Constellation Background for Chat Tab (Short #16 — sparse, crisp, never overlaps harsh blobs)
    const starCount = 34;
    const starNodes = Array.from({ length: starCount }, () => ({
      x: (Math.random() - 0.5) * 11,
      y: (Math.random() - 0.5) * 6.5,
      z: -3.2 - Math.random() * 1.4,
      vx: (Math.random() - 0.5) * 0.16,
      vy: (Math.random() - 0.5) * 0.16,
    }));
    const starPos = new Float32Array(starCount * 3);
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({
      size: 0.09,
      map: emberTex,
      color: 0x38bdf8,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const starPoints = new THREE.Points(starGeo, starMat);
    scene.add(starPoints);

    const maxLines = starCount * 4;
    const linePos = new Float32Array(maxLines * 6);
    const lineGeo = new THREE.BufferGeometry();
    lineGeo.setAttribute("position", new THREE.BufferAttribute(linePos, 3));
    const lineMat = new THREE.LineBasicMaterial({
      color: 0x00e5ff,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
    });
    const constLines = new THREE.LineSegments(lineGeo, lineMat);
    scene.add(constLines);

    let animId = 0;
    let speakMix = 0.0;
    let listenMix = 0.0;
    let activeMix = 0.0;
    let dockLerp = 0.0;
    let dimLerp = 0.0;
    let lastT = performance.now();

    let ptrX = 0;
    let ptrY = 0;
    const onPointerMove = (ev: PointerEvent) => {
      ptrX = (ev.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
      ptrY = (ev.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    const onResize = () => {
      const nw = window.innerWidth;
      const nh = window.innerHeight;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh);
      composer?.setSize(nw, nh);
      bloomPass?.setSize(nw, nh);
    };
    window.addEventListener("resize", onResize);

    const colGoldWire = new THREE.Color(0xff8c1a);
    const colGoldInner = new THREE.Color(0xff5e00);
    const colGoldCore = new THREE.Color(0xffae34);
    const colCyanWire = new THREE.Color(0x00e5ff);
    const colCyanInner = new THREE.Color(0x0284c7);
    const colCyanCore = new THREE.Color(0x67e8f9);
    const colCrimWire = new THREE.Color(0xf43f5e);
    const colCrimInner = new THREE.Color(0xbe123c);
    const colCrimCore = new THREE.Color(0xfb7185);
    let smoothRotX = 0;
    let smoothRotY = 0;
    let micMix = 0;

    const animate = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      const t = now * 0.001;

      const {
        speaking: spk,
        listening: lst,
        active: act,
        dimmed: dim,
        dockedRight: dock,
        showConstellation: showStars,
        holoTheme: theme,
        voiceLevel: vLvl,
        voiceHearing: vHear,
      } = stateRef.current;

      const tgtWire = theme === "cyan" ? colCyanWire : theme === "crimson" ? colCrimWire : colGoldWire;
      const tgtInner = theme === "cyan" ? colCyanInner : theme === "crimson" ? colCrimInner : colGoldInner;
      const tgtCore = theme === "cyan" ? colCyanCore : theme === "crimson" ? colCrimCore : colGoldCore;
      wireMat.color.lerp(tgtWire, Math.min(1, dt * 5));
      innerWireMat.color.lerp(tgtInner, Math.min(1, dt * 5));
      coreMat.color.lerp(tgtCore, Math.min(1, dt * 5));
      haloMat.color.lerp(tgtWire, Math.min(1, dt * 5));
      tickMat.color.lerp(tgtWire, Math.min(1, dt * 5));

      smoothRotY += (ptrX * 0.24 - smoothRotY) * Math.min(1, dt * 4.5);
      smoothRotX += (ptrY * 0.16 - smoothRotX) * Math.min(1, dt * 4.5);
      coreGroup.rotation.y = smoothRotY;
      coreGroup.rotation.x = smoothRotX;

      speakMix += ((spk ? 1 : 0) - speakMix) * Math.min(1, dt * (spk ? 9.5 : 4.2));
      listenMix += ((lst ? 1 : 0) - listenMix) * Math.min(1, dt * 6.0);
      micMix += ((vHear ? Math.max(0.42, vLvl) : vLvl * 0.6) - micMix) * Math.min(1, dt * 14.0);
      activeMix += ((act ? 1 : 0) - activeMix) * Math.min(1, dt * 5.0);
      dockLerp += ((dock ? 1 : 0) - dockLerp) * Math.min(1, dt * 6.5);
      dimLerp += ((dim && !dock ? 1 : 0) - dimLerp) * Math.min(1, dt * 6.5);

      const vocalWave = Math.max(
        0,
        Math.min(
          1,
          0.56 + 0.24 * Math.sin(t * 14.2) + 0.14 * Math.sin(t * 23.1 + 0.9) + 0.08 * Math.cos(t * 32.5)
        )
      );

      const energy = Math.max(speakMix * (0.8 + 0.2 * vocalWave), micMix * 0.72, activeMix * 0.55, listenMix * 0.35, 0.22);

      // Clear expansion & speed boost when JARVIS speaks or hears human voice
      const idleBreath = 1.0 + 0.016 * Math.sin(t * 1.8);
      const listenBoost = listenMix * (0.04 + 0.015 * Math.sin(t * 4.2)) + micMix * 0.075;
      const speakExpansion = speakMix * (0.24 + 0.11 * vocalWave);
      const targetScale = (1.0 - dockLerp * 0.36) * (idleBreath + listenBoost + speakExpansion);

      // Dock cleanly toward right side in Chat mode like Short #16
      coreGroup.position.set(dockLerp * 3.15, 0.05 * (1 - dockLerp), 0);
      coreGroup.scale.setScalar(targetScale);

      const speedMul = 1.0 + listenMix * 0.65 + activeMix * 0.9 + speakMix * (2.9 + 1.45 * vocalWave);

      outerWire.rotation.y += dt * 0.25 * speedMul;
      outerWire.rotation.x += dt * 0.09 * speedMul;
      innerWire.rotation.y -= dt * 0.38 * speedMul;
      innerWire.rotation.z += dt * 0.22 * speedMul;
      cloudPoints.rotation.y -= dt * 0.18 * speedMul;
      cloudPoints.rotation.z += dt * 0.07 * speedMul;
      tickRing.rotation.z -= dt * 0.34 * speedMul;
      tickRing.rotation.x = 0.32 + Math.sin(t * (1.2 + speakMix * 3.0)) * 0.16;

      for (const layer of gyroLayers) {
        layer.group.rotation.z += dt * layer.speedZ * speedMul;
        layer.group.rotation.x += dt * layer.speedX * speedMul;
        layer.group.rotation.y += dt * layer.speedY * speedMul;
        const ringAlpha = (1.0 - dimLerp * 0.72) * (0.52 + energy * 0.32);
        for (const m of layer.bandMats) {
          m.opacity = ringAlpha;
        }
        layer.ptsMat.opacity = (0.76 + energy * 0.2) * (1.0 - dimLerp * 0.72);
        layer.ptsMat.size = 0.034 + speakMix * 0.012 * vocalWave;
      }

      const opacityMul = 1.0 - dimLerp * 0.76;
      haloSprite.scale.setScalar(2.25 + speakMix * (0.65 + 0.24 * vocalWave) + listenMix * 0.16);
      haloMat.opacity = (0.34 + speakMix * 0.22 + listenMix * 0.08) * opacityMul;
      coreSprite.scale.setScalar(0.62 + speakMix * (0.28 + 0.14 * vocalWave) + listenMix * 0.08);
      coreMat.opacity = (0.94 + energy * 0.06) * opacityMul;

      wireMat.opacity = (0.48 + speakMix * 0.32 + listenMix * 0.1) * opacityMul;
      innerWireMat.opacity = (0.36 + speakMix * 0.3 + listenMix * 0.1) * opacityMul;
      nodeMat.size = 0.042 + speakMix * 0.02 * vocalWave;
      nodeMat.opacity = (0.82 + energy * 0.16) * opacityMul;
      cloudMat.opacity = (0.72 + energy * 0.22) * opacityMul;
      cloudMat.size = 0.032 + speakMix * 0.01 * vocalWave;
      tickMat.opacity = (0.38 + speakMix * 0.35) * opacityMul;
      rayMat.opacity = (0.28 + speakMix * 0.56 + listenMix * 0.12 + micMix * 0.22) * opacityMul;
      eqMat.opacity = (0.14 + speakMix * 0.68 + listenMix * 0.12 + micMix * 0.48) * opacityMul;
      eqMat.color.lerp(tgtCore, Math.min(1, dt * 5));

      const eqAttr = eqGeo.getAttribute("position") as THREE.BufferAttribute;
      const eqArr = eqAttr.array as Float32Array;
      for (let i = 0; i < eqCount; i++) {
        const a = (i / eqCount) * Math.PI * 2;
        const spec = 0.4 + 0.6 * Math.abs(Math.sin(t * (4.0 + speakMix * 12.0 + micMix * 9.0) + i * 0.45) * Math.cos(t * 7.2 - i * 0.22));
        const rStart = 1.15;
        const rEnd = rStart + 0.04 + spec * (0.04 + speakMix * 0.26 + micMix * 0.22 + listenMix * 0.05);
        eqArr[i * 6] = Math.cos(a) * rStart;
        eqArr[i * 6 + 1] = Math.sin(a) * rStart;
        eqArr[i * 6 + 2] = 0;
        eqArr[i * 6 + 3] = Math.cos(a) * rEnd;
        eqArr[i * 6 + 4] = Math.sin(a) * rEnd;
        eqArr[i * 6 + 5] = 0;
      }
      eqAttr.needsUpdate = true;
      eqRing.rotation.z += dt * (0.12 + speakMix * 0.45);

      if (bloomPass) {
        bloomPass.strength = (0.34 + listenMix * 0.06 + speakMix * (0.2 + 0.08 * vocalWave)) * (1.0 - dimLerp * 0.6);
      }

      const cAttr = cloudGeo.getAttribute("position") as THREE.BufferAttribute;
      const cArr = cAttr.array as Float32Array;
      const radialBoost = 1.0 + speakMix * 0.09 * vocalWave;
      for (let i = 0; i < cloudCount; i++) {
        const wave = 1.0 + speakMix * 0.035 * Math.sin(t * 7.5 + i * 0.17);
        const m = radialBoost * wave;
        cArr[i * 3] = cloudBase[i * 3] * m;
        cArr[i * 3 + 1] = cloudBase[i * 3 + 1] * m;
        cArr[i * 3 + 2] = cloudBase[i * 3 + 2] * m;
      }
      cAttr.needsUpdate = true;

      const rAttr = rayGeo.getAttribute("position") as THREE.BufferAttribute;
      const rArr = rAttr.array as Float32Array;
      for (let i = 0; i < rayCount; i++) {
        const d = rayDirs[i];
        const pulse = 0.78 + 0.22 * Math.sin(t * (2.6 + speakMix * 9.0) + i * 0.9);
        const len = rayBaseLens[i] * (0.85 + speakMix * (0.45 + 0.22 * vocalWave) + listenMix * 0.1) * pulse;
        rArr[i * 6] = 0;
        rArr[i * 6 + 1] = 0;
        rArr[i * 6 + 2] = 0;
        rArr[i * 6 + 3] = d.x * len;
        rArr[i * 6 + 4] = d.y * len;
        rArr[i * 6 + 5] = d.z * len;
      }
      rAttr.needsUpdate = true;
      rayLines.rotation.z += dt * 0.12 * speedMul;
      rayLines.rotation.y -= dt * 0.1 * speedMul;

      const targetStarAlpha = showStars ? 0.52 : 0.0;
      starMat.opacity += (targetStarAlpha - starMat.opacity) * Math.min(1, dt * 6);
      lineMat.opacity = starMat.opacity * 0.34;
      if (starMat.opacity > 0.01) {
        const sAttr = starGeo.getAttribute("position") as THREE.BufferAttribute;
        const sArr = sAttr.array as Float32Array;
        for (let i = 0; i < starCount; i++) {
          const sn = starNodes[i];
          sn.x += sn.vx * dt;
          sn.y += sn.vy * dt;
          if (sn.x > 5.5 || sn.x < -5.5) sn.vx *= -1;
          if (sn.y > 3.2 || sn.y < -3.2) sn.vy *= -1;
          sArr[i * 3] = sn.x;
          sArr[i * 3 + 1] = sn.y;
          sArr[i * 3 + 2] = sn.z;
        }
        sAttr.needsUpdate = true;

        let lIdx = 0;
        const lAttr = lineGeo.getAttribute("position") as THREE.BufferAttribute;
        const lArr = lAttr.array as Float32Array;
        for (let i = 0; i < starCount && lIdx < maxLines; i++) {
          for (let j = i + 1; j < starCount && lIdx < maxLines; j++) {
            const dx = starNodes[i].x - starNodes[j].x;
            const dy = starNodes[i].y - starNodes[j].y;
            if (dx * dx + dy * dy < 2.2) {
              lArr[lIdx * 6] = starNodes[i].x;
              lArr[lIdx * 6 + 1] = starNodes[i].y;
              lArr[lIdx * 6 + 2] = starNodes[i].z;
              lArr[lIdx * 6 + 3] = starNodes[j].x;
              lArr[lIdx * 6 + 4] = starNodes[j].y;
              lArr[lIdx * 6 + 5] = starNodes[j].z;
              lIdx++;
            }
          }
        }
        lineGeo.setDrawRange(0, lIdx * 2);
        lAttr.needsUpdate = true;
      }

      if (composer) {
        composer.render();
      } else {
        renderer.render(scene, camera);
      }
      animId = requestAnimationFrame(animate);
    };

    animId = requestAnimationFrame(animate);
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointerMove);
      emberTex.dispose();
      coreTex.dispose();
      haloTex.dispose();
      composer?.dispose();
      renderer.dispose();
    };
  }, []);

  return <div ref={mountRef} className="golden-core-canvas" />;
}
