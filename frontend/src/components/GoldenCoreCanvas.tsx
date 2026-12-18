import { useEffect, useRef } from "react";
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

interface GoldenCoreCanvasProps {
  speaking: boolean;
  listening: boolean;
  active: boolean;
  dimmed?: boolean;
  dockedRight?: boolean;
  showConstellation?: boolean;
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
}: GoldenCoreCanvasProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const stateRef = useRef({ speaking, listening, active, dimmed, dockedRight, showConstellation });
  stateRef.current = { speaking, listening, active, dimmed, dockedRight, showConstellation };

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    const w = window.innerWidth;
    const h = window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(dpr);
    renderer.setSize(w, h);
    renderer.setClearColor(0x000000, 1);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.18;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.set(0, 0, 7.8);

    // Post-processing HDR optical bloom for authentic yellow-gold hologram glow
    let composer: EffectComposer | null = null;
    let bloomPass: UnrealBloomPass | null = null;
    try {
      composer = new EffectComposer(renderer);
      composer.setPixelRatio(dpr);
      composer.setSize(w, h);
      composer.addPass(new RenderPass(scene, camera));
      bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.98, 0.68, 0.08);
      composer.addPass(bloomPass);
      composer.addPass(new OutputPass());
    } catch {
      composer = null;
      bloomPass = null;
    }

    const sparkTex = createGlowTexture([
      [0, "rgba(255,255,255,1)"],
      [0.24, "rgba(255,236,125,0.95)"],
      [0.58, "rgba(255,183,3,0.36)"],
      [1, "rgba(0,0,0,0)"],
    ]);
    const coreTex = createGlowTexture([
      [0, "rgba(255,255,255,1)"],
      [0.18, "rgba(255,244,160,0.98)"],
      [0.45, "rgba(255,204,25,0.58)"],
      [0.78, "rgba(251,146,0,0.16)"],
      [1, "rgba(0,0,0,0)"],
    ]);
    const haloTex = createGlowTexture([
      [0, "rgba(255,220,70,0.48)"],
      [0.36, "rgba(255,183,3,0.22)"],
      [0.72, "rgba(245,130,0,0.06)"],
      [1, "rgba(0,0,0,0)"],
    ]);

    const coreGroup = new THREE.Group();
    scene.add(coreGroup);

    // 1. Wide Yellow-Gold Hologram Atmospheric Halo + Central Molten Core
    const haloMat = new THREE.SpriteMaterial({
      map: haloTex,
      color: 0xffd000,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const haloSprite = new THREE.Sprite(haloMat);
    haloSprite.scale.set(4.1, 4.1, 1);
    coreGroup.add(haloSprite);

    const coreMat = new THREE.SpriteMaterial({
      map: coreTex,
      color: 0xfff3a1,
      transparent: true,
      opacity: 0.96,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const coreSprite = new THREE.Sprite(coreMat);
    coreSprite.scale.set(1.75, 1.75, 1);
    coreGroup.add(coreSprite);

    // 2. Dual Geodesic Triangulated Hologram Spheres + Glowing Intersection Nodes
    const outerIco = new THREE.IcosahedronGeometry(1.14, 2);
    const wireMat = new THREE.LineBasicMaterial({
      color: 0xffd84d,
      transparent: true,
      opacity: 0.62,
      blending: THREE.AdditiveBlending,
    });
    const outerWire = new THREE.LineSegments(new THREE.WireframeGeometry(outerIco), wireMat);
    coreGroup.add(outerWire);

    const nodePositions = extractUniqueVertices(outerIco);
    const nodeGeo = new THREE.BufferGeometry();
    nodeGeo.setAttribute("position", new THREE.BufferAttribute(nodePositions, 3));
    const nodeMat = new THREE.PointsMaterial({
      size: 0.095,
      map: sparkTex,
      color: 0xfff5b8,
      transparent: true,
      opacity: 0.95,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const nodePoints = new THREE.Points(nodeGeo, nodeMat);
    outerWire.add(nodePoints);

    const innerIco = new THREE.IcosahedronGeometry(0.74, 1);
    const innerWireMat = new THREE.LineBasicMaterial({
      color: 0xffea61,
      transparent: true,
      opacity: 0.45,
      blending: THREE.AdditiveBlending,
    });
    const innerWire = new THREE.LineSegments(new THREE.WireframeGeometry(innerIco), innerWireMat);
    coreGroup.add(innerWire);

    // 3. Thick Segmented Stark Gyroscope HUD Arcs & Calibrated Tick Dial
    interface GyroLayer {
      group: THREE.Group;
      speedZ: number;
      speedX: number;
      speedY: number;
      bandMats: THREE.Material[];
      ptsMat: THREE.PointsMaterial;
    }
    const gyroLayers: GyroLayer[] = [];

    const ringSpecs: {
      rot: [number, number, number];
      innerR: number;
      outerR: number;
      spans: [number, number][];
      spd: [number, number, number];
      ptRadius: number;
      ptCount: number;
      color: number;
    }[] = [
      {
        rot: [0.35, -0.58, 0.28],
        innerR: 1.48,
        outerR: 1.62,
        spans: [
          [0.2, Math.PI * 0.72],
          [Math.PI + 0.35, Math.PI * 0.46],
        ],
        spd: [0.34, 0.09, -0.07],
        ptRadius: 1.66,
        ptCount: 900,
        color: 0xffd000,
      },
      {
        rot: [-0.82, 0.64, 0.15],
        innerR: 1.29,
        outerR: 1.38,
        spans: [
          [0.0, Math.PI * 0.88],
          [Math.PI + 0.25, Math.PI * 0.52],
        ],
        spd: [-0.42, -0.11, 0.08],
        ptRadius: 1.44,
        ptCount: 780,
        color: 0xffb703,
      },
      {
        rot: [0.98, 0.22, -0.45],
        innerR: 1.69,
        outerR: 1.76,
        spans: [
          [0.85, Math.PI * 0.58],
          [Math.PI + 0.9, Math.PI * 0.38],
        ],
        spd: [0.24, -0.06, 0.12],
        ptRadius: 1.79,
        ptCount: 720,
        color: 0xffe066,
      },
    ];

    ringSpecs.forEach((spec) => {
      const rg = new THREE.Group();
      rg.rotation.set(...spec.rot);
      const bandMats: THREE.Material[] = [];

      spec.spans.forEach(([startAngle, arcLen]) => {
        const segGeo = new THREE.RingGeometry(spec.innerR, spec.outerR, 72, 1, startAngle, arcLen);
        const segMat = new THREE.MeshBasicMaterial({
          color: spec.color,
          transparent: true,
          opacity: 0.72,
          side: THREE.DoubleSide,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        bandMats.push(segMat);
        rg.add(new THREE.Mesh(segGeo, segMat));

        const rimGeo = new THREE.TorusGeometry((spec.innerR + spec.outerR) * 0.5, 0.012, 8, 72, arcLen);
        const rimMat = new THREE.MeshBasicMaterial({
          color: 0xfff3b0,
          transparent: true,
          opacity: 0.85,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        });
        const rim = new THREE.Mesh(rimGeo, rimMat);
        rim.rotation.z = startAngle;
        bandMats.push(rimMat);
        rg.add(rim);
      });

      const pPos = new Float32Array(spec.ptCount * 3);
      const pCol = new Float32Array(spec.ptCount * 3);
      for (let i = 0; i < spec.ptCount; i++) {
        const a = (i / spec.ptCount) * Math.PI * 2 + (Math.random() - 0.5) * 0.22;
        const rr = spec.ptRadius + (Math.random() - 0.5) * 0.26;
        const zOff = (Math.random() - 0.5) * 0.14;
        pPos[i * 3] = Math.cos(a) * rr;
        pPos[i * 3 + 1] = Math.sin(a) * rr;
        pPos[i * 3 + 2] = zOff;
        const c = new THREE.Color().setHSL(0.105 + Math.random() * 0.042, 1.0, 0.56 + Math.random() * 0.3);
        pCol[i * 3] = c.r;
        pCol[i * 3 + 1] = c.g;
        pCol[i * 3 + 2] = c.b;
      }
      const pGeo = new THREE.BufferGeometry();
      pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
      pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
      const ptsMat = new THREE.PointsMaterial({
        size: 0.088,
        map: sparkTex,
        vertexColors: true,
        transparent: true,
        opacity: 0.94,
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

    // Calibrated Precision Tick Ring around Core
    const tickCount = 72;
    const tickPositions = new Float32Array(tickCount * 6);
    for (let i = 0; i < tickCount; i++) {
      const a = (i / tickCount) * Math.PI * 2;
      const rIn = i % 6 === 0 ? 1.2 : 1.25;
      const rOut = 1.32;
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
      color: 0xffe066,
      transparent: true,
      opacity: 0.55,
      blending: THREE.AdditiveBlending,
    });
    const tickRing = new THREE.LineSegments(tickGeo, tickMat);
    tickRing.rotation.set(0.32, 0.2, 0);
    coreGroup.add(tickRing);

    // 4. Outer Swirling Gold-Yellow Hologram Dust Shell (2,600 sparks)
    const cloudCount = 2600;
    const cloudPos = new Float32Array(cloudCount * 3);
    const cloudBase = new Float32Array(cloudCount * 3);
    const cloudCol = new Float32Array(cloudCount * 3);
    for (let i = 0; i < cloudCount; i++) {
      const u = Math.random();
      const v = Math.random();
      const theta = u * Math.PI * 2;
      const phi = Math.acos(2 * v - 1);
      const r = 1.18 + Math.pow(Math.random(), 0.72) * 0.96;
      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);
      cloudPos[i * 3] = x;
      cloudPos[i * 3 + 1] = y;
      cloudPos[i * 3 + 2] = z;
      cloudBase[i * 3] = x;
      cloudBase[i * 3 + 1] = y;
      cloudBase[i * 3 + 2] = z;

      const c = new THREE.Color().setHSL(0.105 + Math.random() * 0.045, 1.0, 0.55 + Math.random() * 0.34);
      cloudCol[i * 3] = c.r;
      cloudCol[i * 3 + 1] = c.g;
      cloudCol[i * 3 + 2] = c.b;
    }
    const cloudGeo = new THREE.BufferGeometry();
    cloudGeo.setAttribute("position", new THREE.BufferAttribute(cloudPos, 3));
    cloudGeo.setAttribute("color", new THREE.BufferAttribute(cloudCol, 3));
    const cloudMat = new THREE.PointsMaterial({
      size: 0.072,
      map: sparkTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.88,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const cloudPoints = new THREE.Points(cloudGeo, cloudMat);
    coreGroup.add(cloudPoints);

    // 5. Sharp Radial Laser/Starburst Light Rays extending beyond rings (Shorts #14 & #18)
    const rayCount = 32;
    const rayDirs: THREE.Vector3[] = [];
    const rayLens: number[] = [];
    const rayPositions = new Float32Array(rayCount * 2 * 3);
    const rayColors = new Float32Array(rayCount * 2 * 3);
    for (let i = 0; i < rayCount; i++) {
      const theta = (i / rayCount) * Math.PI * 2 + (Math.random() - 0.5) * 0.22;
      const phi = Math.PI * 0.5 + (Math.random() - 0.5) * 1.15;
      rayDirs.push(new THREE.Vector3(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta)).normalize());
      rayLens.push(1.55 + Math.random() * 1.35);

      // Center bright yellow-white, fading outward to amber gold
      rayColors[i * 6] = 1.0;
      rayColors[i * 6 + 1] = 0.96;
      rayColors[i * 6 + 2] = 0.65;
      rayColors[i * 6 + 3] = 1.0;
      rayColors[i * 6 + 4] = 0.62;
      rayColors[i * 6 + 5] = 0.04;
    }
    const rayGeo = new THREE.BufferGeometry();
    rayGeo.setAttribute("position", new THREE.BufferAttribute(rayPositions, 3));
    rayGeo.setAttribute("color", new THREE.BufferAttribute(rayColors, 3));
    const rayMat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.68,
      blending: THREE.AdditiveBlending,
    });
    const rayLines = new THREE.LineSegments(rayGeo, rayMat);
    coreGroup.add(rayLines);

    // 6. Cyan Neural Constellation Background (active on Chat tab, Shorts #11 & #16)
    const starCount = 58;
    const starNodes = Array.from({ length: starCount }, () => ({
      x: (Math.random() - 0.5) * 12,
      y: (Math.random() - 0.5) * 7,
      z: -2.2 - Math.random() * 1.8,
      vx: (Math.random() - 0.5) * 0.24,
      vy: (Math.random() - 0.5) * 0.24,
    }));
    const starPos = new Float32Array(starCount * 3);
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({
      size: 0.14,
      map: sparkTex,
      color: 0x38bdf8,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const starPoints = new THREE.Points(starGeo, starMat);
    scene.add(starPoints);

    const maxLines = starCount * 6;
    const linePos = new Float32Array(maxLines * 6);
    const lineGeo = new THREE.BufferGeometry();
    lineGeo.setAttribute("position", new THREE.BufferAttribute(linePos, 3));
    const lineMat = new THREE.LineBasicMaterial({
      color: 0x00f0ff,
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

    const animate = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      const t = now * 0.001;

      const { speaking: spk, listening: lst, active: act, dimmed: dim, dockedRight: dock, showConstellation: showStars } =
        stateRef.current;

      // Fast surge up when speaking begins, smooth settle when finished
      speakMix += ((spk ? 1 : 0) - speakMix) * Math.min(1, dt * (spk ? 9.5 : 4.2));
      listenMix += ((lst ? 1 : 0) - listenMix) * Math.min(1, dt * 6.0);
      activeMix += ((act ? 1 : 0) - activeMix) * Math.min(1, dt * 5.0);
      dockLerp += ((dock ? 1 : 0) - dockLerp) * Math.min(1, dt * 6.5);
      dimLerp += ((dim && !dock ? 1 : 0) - dimLerp) * Math.min(1, dt * 6.5);

      // Multi-harmonic syllabic voice waveform while J.A.R.V.I.S. is talking
      const vocalWave = Math.max(
        0,
        Math.min(
          1,
          0.56 + 0.25 * Math.sin(t * 13.8) + 0.14 * Math.sin(t * 22.3 + 1.1) + 0.08 * Math.cos(t * 31.7)
        )
      );

      const energy = Math.max(speakMix * (0.78 + 0.22 * vocalWave), activeMix * 0.65, listenMix * 0.48, 0.22);

      // SPEAKING EXPANSION: noticeably larger scale (1.30x - 1.44x) & orbital speed boost (3.8x - 5.2x)
      const idleBreath = 1.0 + 0.022 * Math.sin(t * 1.9);
      const listenBoost = listenMix * (0.08 + 0.025 * Math.sin(t * 4.5));
      const speakExpansion = speakMix * (0.31 + 0.14 * vocalWave);
      const targetScale = (1.0 - dockLerp * 0.45) * (idleBreath + listenBoost + speakExpansion);

      coreGroup.position.set(dockLerp * 2.95, 0, 0);
      coreGroup.scale.setScalar(targetScale);

      const speedMul = 1.0 + listenMix * 0.8 + activeMix * 0.95 + speakMix * (2.95 + 1.45 * vocalWave);

      outerWire.rotation.y += dt * 0.24 * speedMul;
      outerWire.rotation.x += dt * 0.09 * speedMul;
      innerWire.rotation.y -= dt * 0.38 * speedMul;
      innerWire.rotation.z += dt * 0.21 * speedMul;
      cloudPoints.rotation.y -= dt * 0.16 * speedMul;
      cloudPoints.rotation.z += dt * 0.07 * speedMul;
      tickRing.rotation.z -= dt * 0.32 * speedMul;
      tickRing.rotation.x = 0.32 + Math.sin(t * (1.2 + speakMix * 3.0)) * 0.16;

      for (const layer of gyroLayers) {
        layer.group.rotation.z += dt * layer.speedZ * speedMul;
        layer.group.rotation.x += dt * layer.speedX * speedMul;
        layer.group.rotation.y += dt * layer.speedY * speedMul;
        const ringAlpha = (1.0 - dimLerp * 0.72) * (0.58 + energy * 0.4);
        for (const m of layer.bandMats) {
          (m as THREE.MeshBasicMaterial).opacity = ringAlpha;
        }
        layer.ptsMat.opacity = (0.76 + energy * 0.24) * (1.0 - dimLerp * 0.72);
        layer.ptsMat.size = 0.084 + speakMix * 0.036 * vocalWave;
      }

      const opacityMul = 1.0 - dimLerp * 0.74;
      haloSprite.scale.setScalar(3.95 + speakMix * (1.85 + 0.65 * vocalWave) + listenMix * 0.45);
      haloMat.opacity = (0.52 + speakMix * 0.45 + listenMix * 0.2) * opacityMul;
      coreSprite.scale.setScalar(1.65 + speakMix * (0.88 + 0.32 * vocalWave) + listenMix * 0.22);
      coreMat.opacity = (0.88 + energy * 0.12) * opacityMul;

      wireMat.opacity = (0.52 + speakMix * 0.44 + listenMix * 0.18) * opacityMul;
      innerWireMat.opacity = (0.38 + speakMix * 0.5 + listenMix * 0.16) * opacityMul;
      nodeMat.size = 0.09 + speakMix * 0.055 * vocalWave;
      nodeMat.opacity = (0.82 + energy * 0.18) * opacityMul;
      cloudMat.opacity = (0.78 + energy * 0.22) * opacityMul;
      cloudMat.size = 0.068 + speakMix * 0.03 * vocalWave;
      tickMat.opacity = (0.42 + speakMix * 0.52) * opacityMul;
      rayMat.opacity = (0.34 + speakMix * 0.64 + listenMix * 0.2) * opacityMul;

      // Dynamic bloom flare while speaking / dimmed
      if (bloomPass) {
        bloomPass.strength = (0.94 + listenMix * 0.38 + speakMix * (0.95 + 0.4 * vocalWave)) * (1.0 - dimLerp * 0.62);
      }

      // Subtle cloud breathing wave when speaking
      const cAttr = cloudGeo.getAttribute("position") as THREE.BufferAttribute;
      const cArr = cAttr.array as Float32Array;
      const radialBoost = 1.0 + speakMix * 0.12 * vocalWave;
      for (let i = 0; i < cloudCount; i++) {
        const wave = 1.0 + speakMix * 0.045 * Math.sin(t * 7.5 + i * 0.17);
        const m = radialBoost * wave;
        cArr[i * 3] = cloudBase[i * 3] * m;
        cArr[i * 3 + 1] = cloudBase[i * 3 + 1] * m;
        cArr[i * 3 + 2] = cloudBase[i * 3 + 2] * m;
      }
      cAttr.needsUpdate = true;

      // Radial laser/starburst filament rays shooting outward
      const rAttr = rayGeo.getAttribute("position") as THREE.BufferAttribute;
      const rArr = rAttr.array as Float32Array;
      for (let i = 0; i < rayCount; i++) {
        const d = rayDirs[i];
        const pulse = 0.72 + 0.28 * Math.sin(t * (3.2 + speakMix * 9.5) + i * 1.13);
        const len = rayLens[i] * (0.7 + speakMix * (0.85 + 0.38 * vocalWave) + listenMix * 0.25) * pulse;
        rArr[i * 6] = 0;
        rArr[i * 6 + 1] = 0;
        rArr[i * 6 + 2] = 0;
        rArr[i * 6 + 3] = d.x * len;
        rArr[i * 6 + 4] = d.y * len;
        rArr[i * 6 + 5] = d.z * len;
      }
      rAttr.needsUpdate = true;
      rayLines.rotation.z += dt * 0.14 * speedMul;
      rayLines.rotation.y -= dt * 0.1 * speedMul;

      // Update cyan constellation mesh for Chat tab
      const targetStarAlpha = showStars ? 0.65 : 0.0;
      starMat.opacity += (targetStarAlpha - starMat.opacity) * Math.min(1, dt * 6);
      lineMat.opacity = starMat.opacity * 0.38;
      if (starMat.opacity > 0.01) {
        const sAttr = starGeo.getAttribute("position") as THREE.BufferAttribute;
        const sArr = sAttr.array as Float32Array;
        for (let i = 0; i < starCount; i++) {
          const sn = starNodes[i];
          sn.x += sn.vx * dt;
          sn.y += sn.vy * dt;
          if (sn.x > 6 || sn.x < -6) sn.vx *= -1;
          if (sn.y > 3.6 || sn.y < -3.6) sn.vy *= -1;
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
            if (dx * dx + dy * dy < 3.4) {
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
      sparkTex.dispose();
      coreTex.dispose();
      haloTex.dispose();
      composer?.dispose();
      renderer.dispose();
    };
  }, []);

  return <div ref={mountRef} className="golden-core-canvas" />;
}
