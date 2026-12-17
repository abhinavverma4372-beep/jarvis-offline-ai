import { useEffect, useRef } from "react";

interface GoldenCoreCanvasProps {
  speaking: boolean;
  listening: boolean;
  active: boolean;
  dimmed?: boolean;
  dockedRight?: boolean;
  showConstellation?: boolean;
}

interface Particle3D {
  x: number;
  y: number;
  z: number;
  size: number;
  alpha: number;
  hue: number;
  ring: number;
  angle: number;
  radius: number;
  speed: number;
}

interface StarNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
}

interface Vec3 {
  x: number;
  y: number;
  z: number;
}

function buildSphereWireframe(latSteps = 8, lonSteps = 14): { verts: Vec3[]; edges: [number, number][] } {
  const verts: Vec3[] = [];
  const edges: [number, number][] = [];

  for (let i = 0; i <= latSteps; i++) {
    const theta = (i * Math.PI) / latSteps;
    const sinT = Math.sin(theta);
    const cosT = Math.cos(theta);
    for (let j = 0; j < lonSteps; j++) {
      const phi = (j * 2 * Math.PI) / lonSteps;
      verts.push({
        x: sinT * Math.cos(phi),
        y: cosT,
        z: sinT * Math.sin(phi),
      });
    }
  }

  for (let i = 0; i <= latSteps; i++) {
    for (let j = 0; j < lonSteps; j++) {
      const cur = i * lonSteps + j;
      const nextLon = i * lonSteps + ((j + 1) % lonSteps);
      edges.push([cur, nextLon]);
      if (i < latSteps) {
        const nextLat = (i + 1) * lonSteps + j;
        edges.push([cur, nextLat]);
        if ((i + j) % 2 === 0) {
          edges.push([cur, (i + 1) * lonSteps + ((j + 1) % lonSteps)]);
        }
      }
    }
  }
  return { verts, edges };
}

function rotatePoint(p: Vec3, rx: number, ry: number, rz: number): Vec3 {
  const cy = Math.cos(ry);
  const sy = Math.sin(ry);
  const x1 = p.x * cy + p.z * sy;
  const z1 = -p.x * sy + p.z * cy;

  const cx = Math.cos(rx);
  const sx = Math.sin(rx);
  const y2 = p.y * cx - z1 * sx;
  const z2 = p.y * sx + z1 * cx;

  const cz = Math.cos(rz);
  const sz = Math.sin(rz);
  return {
    x: x1 * cz - y2 * sz,
    y: x1 * sz + y2 * cz,
    z: z2,
  };
}

export function GoldenCoreCanvas({
  speaking,
  listening,
  active,
  dimmed = false,
  dockedRight = false,
  showConstellation = false,
}: GoldenCoreCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef({ speaking, listening, active, dimmed, dockedRight, showConstellation });
  stateRef.current = { speaking, listening, active, dimmed, dockedRight, showConstellation };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const { verts, edges } = buildSphereWireframe(9, 16);

    const particles: Particle3D[] = [];
    for (let i = 0; i < 620; i++) {
      const u = Math.random();
      const v = Math.random();
      const theta = 2 * Math.PI * u;
      const phi = Math.acos(2 * v - 1);
      const r = 0.96 + Math.random() * 0.42;
      particles.push({
        x: r * Math.sin(phi) * Math.cos(theta),
        y: r * Math.cos(phi),
        z: r * Math.sin(phi) * Math.sin(theta),
        size: 0.7 + Math.random() * 1.7,
        alpha: 0.25 + Math.random() * 0.75,
        hue: 28 + Math.random() * 20,
        ring: 0,
        angle: theta,
        radius: r,
        speed: (Math.random() - 0.5) * 0.4,
      });
    }

    for (let ring = 1; ring <= 3; ring++) {
      const count = 210;
      for (let i = 0; i < count; i++) {
        const angle = (i / count) * Math.PI * 2 + (Math.random() - 0.5) * 0.12;
        const radius = 1.02 + (Math.random() - 0.5) * 0.16;
        particles.push({
          x: 0,
          y: 0,
          z: 0,
          size: 0.8 + Math.random() * 1.9,
          alpha: 0.35 + Math.random() * 0.65,
          hue: 26 + Math.random() * 22,
          ring,
          angle,
          radius,
          speed: (ring === 2 ? -1 : 1) * (0.28 + Math.random() * 0.25),
        });
      }
    }

    const stars: StarNode[] = Array.from({ length: 48 }, () => ({
      x: Math.random(),
      y: Math.random(),
      vx: (Math.random() - 0.5) * 0.015,
      vy: (Math.random() - 0.5) * 0.015,
      r: 1 + Math.random() * 1.4,
    }));

    const rays = Array.from({ length: 18 }, (_, i) => ({
      angle: (i / 18) * Math.PI * 2 + Math.random() * 0.25,
      len: 0.95 + Math.random() * 0.65,
      width: 1.0 + Math.random() * 1.8,
      phase: Math.random() * Math.PI * 2,
      speed: 0.25 + Math.random() * 0.45,
    }));

    let animId = 0;
    let energy = 0.25;
    let dockLerp = 0.0;
    let lastT = performance.now();

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = window.innerWidth;
      const h = window.innerHeight;
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const draw = (now: number) => {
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
      } = stateRef.current;

      const targetEnergy = spk ? 1.0 : act ? 0.72 : lst ? 0.52 : 0.22;
      energy += (targetEnergy - energy) * Math.min(1, dt * 6.5);
      dockLerp += ((dock ? 1 : 0) - dockLerp) * Math.min(1, dt * 7.0);

      const w = window.innerWidth;
      const h = window.innerHeight;
      const cx = w * (0.5 + dockLerp * 0.31);
      const cy = h * 0.49;
      const scaleFactor = 1.0 - dockLerp * 0.44;
      const baseR = Math.min(w, h) * 0.235 * scaleFactor * (1 + energy * 0.06 * Math.sin(t * 7.0));
      const focal = Math.min(w, h) * 1.35;

      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "#000000";
      ctx.fillRect(0, 0, w, h);

      // Subtle cyan neural constellation network behind Chat (Shorts #11 & #16)
      if (showStars) {
        ctx.save();
        for (const s of stars) {
          s.x = (s.x + s.vx * dt + 1) % 1;
          s.y = (s.y + s.vy * dt + 1) % 1;
        }
        ctx.lineWidth = 0.7;
        for (let i = 0; i < stars.length; i++) {
          const a = stars[i];
          const ax = a.x * w;
          const ay = a.y * h;
          ctx.fillStyle = "rgba(56, 189, 248, 0.55)";
          ctx.beginPath();
          ctx.arc(ax, ay, a.r, 0, Math.PI * 2);
          ctx.fill();
          for (let j = i + 1; j < stars.length; j++) {
            const b = stars[j];
            const dx = ax - b.x * w;
            const dy = ay - b.y * h;
            const d2 = dx * dx + dy * dy;
            if (d2 < 24000) {
              ctx.strokeStyle = `rgba(0, 240, 255, ${(1 - d2 / 24000) * 0.22})`;
              ctx.beginPath();
              ctx.moveTo(ax, ay);
              ctx.lineTo(b.x * w, b.y * h);
              ctx.stroke();
            }
          }
        }
        ctx.restore();
      }

      ctx.save();
      if (dim && !dock) {
        ctx.globalAlpha = 0.22;
      }

      ctx.globalCompositeOperation = "lighter";

      const auraGrad = ctx.createRadialGradient(cx, cy, baseR * 0.08, cx, cy, baseR * 1.9);
      auraGrad.addColorStop(0, `rgba(255, 245, 195, ${0.42 + energy * 0.3})`);
      auraGrad.addColorStop(0.22, `rgba(255, 180, 45, ${0.26 + energy * 0.22})`);
      auraGrad.addColorStop(0.55, `rgba(245, 110, 10, ${0.1 + energy * 0.1})`);
      auraGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = auraGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.9, 0, Math.PI * 2);
      ctx.fill();

      const rayStrength = 0.22 + energy * 0.78;
      for (const ray of rays) {
        const pulse = 0.6 + 0.4 * Math.sin(t * (2.2 + energy * 5.0) + ray.phase);
        const ang = ray.angle + t * 0.08 * ray.speed;
        const dist = baseR * ray.len * (0.9 + energy * 0.42) * (0.88 + 0.14 * pulse);
        const x2 = cx + Math.cos(ang) * dist;
        const y2 = cy + Math.sin(ang) * dist;
        const grad = ctx.createLinearGradient(cx, cy, x2, y2);
        grad.addColorStop(0, `rgba(255, 248, 210, ${0.75 * rayStrength * pulse})`);
        grad.addColorStop(0.45, `rgba(255, 165, 30, ${0.42 * rayStrength * pulse})`);
        grad.addColorStop(1, "rgba(255, 110, 0, 0)");
        ctx.strokeStyle = grad;
        ctx.lineWidth = ray.width * (0.9 + energy * 0.7);
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }

      const sphereScale = baseR * 0.72;
      const rx = t * 0.18 + Math.sin(t * 0.3) * 0.15;
      const ry = t * (0.28 + energy * 0.25);
      const rz = t * 0.08;
      const projVerts = verts.map((v) => {
        const rv = rotatePoint(v, rx, ry, rz);
        const px = rv.x * sphereScale;
        const py = rv.y * sphereScale;
        const pz = rv.z * sphereScale;
        const scale = focal / (focal + pz);
        return { sx: cx + px * scale, sy: cy + py * scale, z: rv.z };
      });

      ctx.lineWidth = 0.85;
      for (const [a, b] of edges) {
        const va = projVerts[a];
        const vb = projVerts[b];
        const depthAlpha = Math.max(0.06, Math.min(0.65, 0.28 + (va.z + vb.z) * 0.16 + energy * 0.15));
        ctx.strokeStyle = `rgba(255, 192, 68, ${depthAlpha})`;
        ctx.beginPath();
        ctx.moveTo(va.sx, va.sy);
        ctx.lineTo(vb.sx, vb.sy);
        ctx.stroke();
      }

      const ringTilts: [number, number, number][] = [
        [0.95, 0.35, t * 0.42],
        [-0.85, 0.72, -t * 0.36],
        [0.25, -0.98, t * 0.28],
      ];
      ringTilts.forEach(([tx, ty, spin], idx) => {
        const rr = baseR * (1.02 + idx * 0.06);
        ctx.strokeStyle = `rgba(255, 182, 52, ${0.32 + energy * 0.28})`;
        ctx.lineWidth = (3.5 + energy * 2.5) * scaleFactor;
        ctx.beginPath();
        for (let s = 0; s <= 48; s++) {
          const a = spin + (s / 48) * Math.PI * 1.45;
          const pt = rotatePoint({ x: Math.cos(a), y: Math.sin(a), z: 0 }, tx + t * 0.12, ty - t * 0.09, 0);
          const sc = focal / (focal + pt.z * rr);
          const sx = cx + pt.x * rr * sc;
          const sy = cy + pt.y * rr * sc;
          if (s === 0) ctx.moveTo(sx, sy);
          else ctx.lineTo(sx, sy);
        }
        ctx.stroke();
      });

      for (const p of particles) {
        let vx: number;
        let vy: number;
        let vz: number;
        if (p.ring === 0) {
          const spinY = t * (0.22 + p.speed * 0.3 + energy * 0.2);
          const rp = rotatePoint({ x: p.x, y: p.y, z: p.z }, t * 0.07, spinY, 0);
          vx = rp.x;
          vy = rp.y;
          vz = rp.z;
        } else {
          const [tx, ty] = ringTilts[p.ring - 1];
          const ang = p.angle + t * (p.speed + (p.ring === 2 ? -energy * 0.35 : energy * 0.35));
          const jitter = Math.sin(ang * 4 + t * 2) * 0.04;
          const rp = rotatePoint(
            { x: Math.cos(ang) * p.radius, y: Math.sin(ang) * p.radius, z: jitter },
            tx + t * 0.12,
            ty - t * 0.09,
            0
          );
          vx = rp.x;
          vy = rp.y;
          vz = rp.z;
        }

        const pr = baseR * (1 + energy * 0.05);
        const px = vx * pr;
        const py = vy * pr;
        const pz = vz * pr;
        const sc = focal / (focal + pz);
        const sx = cx + px * sc;
        const sy = cy + py * sc;
        const depthAlpha = Math.max(0.12, Math.min(1.0, p.alpha * (0.65 + vz * 0.35) * (0.85 + energy * 0.35)));
        const rSize = Math.max(0.5, p.size * sc * (0.9 + energy * 0.25));

        ctx.fillStyle = `hsla(${p.hue}, 100%, ${62 + energy * 16}%, ${depthAlpha})`;
        ctx.beginPath();
        ctx.arc(sx, sy, rSize, 0, Math.PI * 2);
        ctx.fill();
      }

      const coreR = baseR * (0.34 + energy * 0.14);
      const coreGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR);
      coreGrad.addColorStop(0, "rgba(255, 255, 245, 1)");
      coreGrad.addColorStop(0.28, "rgba(255, 235, 145, 0.95)");
      coreGrad.addColorStop(0.62, `rgba(255, 170, 35, ${0.58 + energy * 0.25})`);
      coreGrad.addColorStop(1, "rgba(255, 120, 0, 0)");
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
      animId = requestAnimationFrame(draw);
    };

    animId = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return <canvas ref={canvasRef} className="golden-core-canvas" />;
}
