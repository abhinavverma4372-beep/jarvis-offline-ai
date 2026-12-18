import { useEffect, useRef } from "react";
import * as THREE from "three";

interface GoldenCoreCanvasProps {
  speaking: boolean;
  listening: boolean;
  active: boolean;
  dimmed?: boolean;
  dockedRight?: boolean;
  showConstellation?: boolean;
}

function createGlowTexture(inner: string, mid: string, outer: string): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 128;
  const ctx = c.getContext("2d")!;
  const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, inner);
  g.addColorStop(0.28, mid);
  g.addColorStop(0.68, outer);
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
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

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setClearColor(0x000000, 1);
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.1, 100);
    camera.position.set(0, 0, 7.6);

    const particleTex = createGlowTexture("rgba(255,255,245,1)", "rgba(255,205,80,0.88)", "rgba(247,127,0,0.28)");
    const coreTex = createGlowTexture("rgba(255,255,250,1)", "rgba(255,220,110,0.9)", "rgba(251,133,0,0.18)");

    const coreGroup = new THREE.Group();
    scene.add(coreGroup);

    // 1. Central Solar Core Sprite
    const coreMat = new THREE.SpriteMaterial({
      map: coreTex,
      color: 0xffd166,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const coreSprite = new THREE.Sprite(coreMat);
    coreSprite.scale.set(2.3, 2.3, 1);
    coreGroup.add(coreSprite);

    // 2. Geodesic Wireframe Inner Sphere
    const wireGeo = new THREE.WireframeGeometry(new THREE.IcosahedronGeometry(1.18, 2));
    const wireMat = new THREE.LineBasicMaterial({
      color: 0xffb703,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
    });
    const wireMesh = new THREE.LineSegments(wireGeo, wireMat);
    coreGroup.add(wireMesh);

    // 3. Outer 3D Swirling Particle Cloud (1,600 golden sparks)
    const cloudCount = 1600;
    const cloudPos = new Float32Array(cloudCount * 3);
    const cloudCol = new Float32Array(cloudCount * 3);
    for (let i = 0; i < cloudCount; i++) {
      const u = Math.random();
      const v = Math.random();
      const theta = u * Math.PI * 2;
      const phi = Math.acos(2 * v - 1);
      const r = 1.25 + Math.random() * 0.72;
      cloudPos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      cloudPos[i * 3 + 1] = r * Math.cos(phi);
      cloudPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);

      const c = new THREE.Color().setHSL(0.08 + Math.random() * 0.06, 1.0, 0.52 + Math.random() * 0.28);
      cloudCol[i * 3] = c.r;
      cloudCol[i * 3 + 1] = c.g;
      cloudCol[i * 3 + 2] = c.b;
    }
    const cloudGeo = new THREE.BufferGeometry();
    cloudGeo.setAttribute("position", new THREE.BufferAttribute(cloudPos, 3));
    cloudGeo.setAttribute("color", new THREE.BufferAttribute(cloudCol, 3));
    const cloudMat = new THREE.PointsMaterial({
      size: 0.085,
      map: particleTex,
      vertexColors: true,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    const cloudPoints = new THREE.Points(cloudGeo, cloudMat);
    coreGroup.add(cloudPoints);

    // 4. Three Tilted Orbital Particle Ribbons + Glowing Energy Arcs
    const ringGroups: { group: THREE.Group; speed: number }[] = [];
    const tilts: [number, number, number, number][] = [
      [0.95, 0.35, 0, 0.42],
      [-0.85, 0.72, 0.3, -0.36],
      [0.25, -0.98, -0.2, 0.28],
    ];
    tilts.forEach(([rx, ry, rz, spd], idx) => {
      const rg = new THREE.Group();
      rg.rotation.set(rx, ry, rz);

      const count = 650;
      const rPos = new Float32Array(count * 3);
      const rCol = new Float32Array(count * 3);
      const rad = 1.56 + idx * 0.14;
      for (let i = 0; i < count; i++) {
        const a = (i / count) * Math.PI * 2 + (Math.random() - 0.5) * 0.15;
        const rr = rad + (Math.random() - 0.5) * 0.26;
        const zOff = (Math.random() - 0.5) * 0.14;
        rPos[i * 3] = Math.cos(a) * rr;
        rPos[i * 3 + 1] = Math.sin(a) * rr;
        rPos[i * 3 + 2] = zOff;
        const c = new THREE.Color().setHSL(0.075 + Math.random() * 0.055, 1.0, 0.56 + Math.random() * 0.28);
        rCol[i * 3] = c.r;
        rCol[i * 3 + 1] = c.g;
        rCol[i * 3 + 2] = c.b;
      }
      const rGeo = new THREE.BufferGeometry();
      rGeo.setAttribute("position", new THREE.BufferAttribute(rPos, 3));
      rGeo.setAttribute("color", new THREE.BufferAttribute(rCol, 3));
      const rPts = new THREE.Points(
        rGeo,
        new THREE.PointsMaterial({
          size: 0.095,
          map: particleTex,
          vertexColors: true,
          transparent: true,
          opacity: 0.92,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      rg.add(rPts);

      const arcGeo = new THREE.TorusGeometry(rad, 0.022, 8, 96, Math.PI * 1.45);
      const arcMesh = new THREE.Mesh(
        arcGeo,
        new THREE.MeshBasicMaterial({
          color: 0xffb703,
          transparent: true,
          opacity: 0.52,
          blending: THREE.AdditiveBlending,
        })
      );
      rg.add(arcMesh);

      coreGroup.add(rg);
      ringGroups.push({ group: rg, speed: spd });
    });

    // 5. Dynamic Radial Light Rays
    const rayCount = 22;
    const rayDirs: THREE.Vector3[] = [];
    const rayLens: number[] = [];
    const rayPositions = new Float32Array(rayCount * 2 * 3);
    for (let i = 0; i < rayCount; i++) {
      const theta = (i / rayCount) * Math.PI * 2 + Math.random() * 0.25;
      const phi = Math.PI * 0.5 + (Math.random() - 0.5) * 1.1;
      rayDirs.push(new THREE.Vector3(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta)).normalize());
      rayLens.push(1.5 + Math.random() * 1.15);
    }
    const rayGeo = new THREE.BufferGeometry();
    rayGeo.setAttribute("position", new THREE.BufferAttribute(rayPositions, 3));
    const rayMat = new THREE.LineBasicMaterial({
      color: 0xffd166,
      transparent: true,
      opacity: 0.55,
      blending: THREE.AdditiveBlending,
    });
    const rayLines = new THREE.LineSegments(rayGeo, rayMat);
    coreGroup.add(rayLines);

    // 6. Cyan Neural Constellation Background (active on Chat view, Shorts #11 & #16)
    const starCount = 54;
    const starNodes = Array.from({ length: starCount }, () => ({
      x: (Math.random() - 0.5) * 12,
      y: (Math.random() - 0.5) * 7,
      z: -2.2 - Math.random() * 1.8,
      vx: (Math.random() - 0.5) * 0.22,
      vy: (Math.random() - 0.5) * 0.22,
    }));
    const starPos = new Float32Array(starCount * 3);
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({
      size: 0.14,
      map: particleTex,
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
    let energy = 0.24;
    let dockLerp = 0.0;
    let dimLerp = 0.0;
    let lastT = performance.now();

    const onResize = () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    };
    window.addEventListener("resize", onResize);

    const animate = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;
      const t = now * 0.001;

      const { speaking: spk, listening: lst, active: act, dimmed: dim, dockedRight: dock, showConstellation: showStars } =
        stateRef.current;

      const targetEnergy = spk ? 1.0 : act ? 0.72 : lst ? 0.52 : 0.22;
      energy += (targetEnergy - energy) * Math.min(1, dt * 6.5);
      dockLerp += ((dock ? 1 : 0) - dockLerp) * Math.min(1, dt * 6.5);
      dimLerp += ((dim && !dock ? 1 : 0) - dimLerp) * Math.min(1, dt * 6.5);

      const scaleFactor = (1.0 - dockLerp * 0.44) * (1.0 + energy * 0.06 * Math.sin(t * 7.2));
      coreGroup.position.set(dockLerp * 2.9, 0, 0);
      coreGroup.scale.setScalar(scaleFactor);

      wireMesh.rotation.y += dt * (0.28 + energy * 0.35);
      wireMesh.rotation.x = Math.sin(t * 0.35) * 0.25;
      cloudPoints.rotation.y -= dt * (0.14 + energy * 0.18);
      cloudPoints.rotation.z += dt * 0.06;

      for (const rg of ringGroups) {
        rg.group.rotation.z += dt * rg.speed * (1 + energy * 0.8);
        rg.group.rotation.x += dt * 0.08;
      }

      const opacityMul = 1.0 - dimLerp * 0.74;
      coreSprite.scale.setScalar(2.1 + energy * 0.7 + Math.sin(t * 8) * 0.08 * energy);
      coreMat.opacity = (0.85 + energy * 0.15) * opacityMul;
      wireMat.opacity = (0.34 + energy * 0.34) * opacityMul;
      cloudMat.opacity = (0.76 + energy * 0.2) * opacityMul;
      rayMat.opacity = (0.18 + energy * 0.65) * opacityMul;

      const rAttr = rayGeo.getAttribute("position") as THREE.BufferAttribute;
      const arr = rAttr.array as Float32Array;
      for (let i = 0; i < rayCount; i++) {
        const d = rayDirs[i];
        const pulse = 0.75 + 0.25 * Math.sin(t * (3.0 + energy * 6.0) + i * 1.1);
        const len = rayLens[i] * (0.65 + energy * 0.75) * pulse;
        arr[i * 6] = 0;
        arr[i * 6 + 1] = 0;
        arr[i * 6 + 2] = 0;
        arr[i * 6 + 3] = d.x * len;
        arr[i * 6 + 4] = d.y * len;
        arr[i * 6 + 5] = d.z * len;
      }
      rAttr.needsUpdate = true;

      // Update cyan constellation mesh for Chat tab
      const targetStarAlpha = showStars ? 0.62 : 0.0;
      starMat.opacity += (targetStarAlpha - starMat.opacity) * Math.min(1, dt * 6);
      lineMat.opacity = starMat.opacity * 0.35;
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

      renderer.render(scene, camera);
      animId = requestAnimationFrame(animate);
    };

    animId = requestAnimationFrame(animate);
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", onResize);
      renderer.dispose();
    };
  }, []);

  return <div ref={mountRef} className="golden-core-canvas" />;
}
