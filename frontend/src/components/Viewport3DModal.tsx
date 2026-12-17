import { useEffect, useRef, useState } from "react";
import { Box, Grid, RotateCcw, Sparkles, X } from "lucide-react";

interface Viewport3DModalProps {
  modelName: string;
  onClose: () => void;
}

interface Vec3 {
  x: number;
  y: number;
  z: number;
}

interface EdgeColor {
  a: number;
  b: number;
  color: string;
}

function buildModelGeometry(modelName: string): { verts: Vec3[]; edges: EdgeColor[] } {
  const verts: Vec3[] = [];
  const edges: EdgeColor[] = [];
  const low = modelName.toLowerCase();

  const addBox = (cx: number, cy: number, cz: number, sx: number, sy: number, sz: number, color: string) => {
    const base = verts.length;
    const dx = sx * 0.5;
    const dy = sy * 0.5;
    const dz = sz * 0.5;
    for (const py of [cy - dy, cy + dy]) {
      for (const pz of [cz - dz, cz + dz]) {
        for (const px of [cx - dx, cx + dx]) {
          verts.push({ x: px, y: py, z: pz });
        }
      }
    }
    const pairs = [
      [0, 1], [1, 3], [3, 2], [2, 0],
      [4, 5], [5, 7], [7, 6], [6, 4],
      [0, 4], [1, 5], [2, 6], [3, 7],
    ];
    for (const [u, v] of pairs) edges.push({ a: base + u, b: base + v, color });
  };

  const addRing = (cy: number, r: number, segs: number, color: string) => {
    const base = verts.length;
    for (let i = 0; i < segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      verts.push({ x: Math.cos(a) * r, y: cy, z: Math.sin(a) * r });
      edges.push({ a: base + i, b: base + ((i + 1) % segs), color });
    }
  };

  if (low.includes("arc") || low.includes("reactor")) {
    addRing(0, 0.9, 28, "#00f0ff");
    addRing(0.12, 0.72, 24, "#38bdf8");
    addRing(-0.12, 0.72, 24, "#38bdf8");
    addRing(0, 0.38, 16, "#ffd166");
    for (let i = 0; i < 10; i++) {
      const ang = (i / 10) * Math.PI * 2;
      addBox(Math.cos(ang) * 0.65, 0, Math.sin(ang) * 0.65, 0.16, 0.24, 0.16, "#ffb703");
    }
  } else {
    // Iron Man Mark 85 procedural 3D wireframe suit + glowing arc reactor core
    addBox(0, -1.12, 0, 0.42, 0.50, 0.44, "#ffd166"); // Helmet
    addBox(0, -0.45, 0, 0.96, 0.85, 0.52, "#ef4444"); // Chest
    addBox(0, 0.18, 0, 0.68, 0.42, 0.40, "#f59e0b");  // Abs/Waist
    addRing(-0.52, 0.18, 16, "#00f0ff");               // Chest Arc Reactor
    addBox(-0.74, -0.52, 0, 0.36, 0.42, 0.42, "#ef4444"); // L Shoulder
    addBox(0.74, -0.52, 0, 0.36, 0.42, 0.42, "#ef4444");  // R Shoulder
    addBox(-0.82, 0.05, 0, 0.26, 0.74, 0.28, "#ffd166");  // L Arm
    addBox(0.82, 0.05, 0, 0.26, 0.74, 0.28, "#ffd166");   // R Arm
    addBox(-0.26, 0.92, 0, 0.34, 1.05, 0.38, "#ef4444");  // L Leg
    addBox(0.26, 0.92, 0, 0.34, 1.05, 0.38, "#ef4444");   // R Leg
  }
  return { verts, edges };
}

export function Viewport3DModal({ modelName, onClose }: Viewport3DModalProps) {
  const [selectedModel, setSelectedModel] = useState(modelName);
  const [wireframeOnly, setWireframeOnly] = useState(false);
  const [showGrid, setShowGrid] = useState(true);
  const [autoRotate, setAutoRotate] = useState(true);
  const [rot, setRot] = useState({ yaw: 0.4, pitch: 0.18, zoom: 1.0 });

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{ active: boolean; x: number; y: number }>({ active: false, x: 0, y: 0 });
  const cfgRef = useRef({ selectedModel, wireframeOnly, showGrid, autoRotate, rot });
  cfgRef.current = { selectedModel, wireframeOnly, showGrid, autoRotate, rot };

  useEffect(() => {
    setSelectedModel(modelName);
  }, [modelName]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    let lastT = performance.now();

    const loop = (now: number) => {
      const dt = Math.min(0.05, (now - lastT) / 1000);
      lastT = now;

      const { selectedModel: mdl, wireframeOnly: wf, showGrid: grid, autoRotate: spin, rot: rState } = cfgRef.current;
      if (spin && !dragRef.current.active) {
        setRot((prev) => ({ ...prev, yaw: prev.yaw + dt * 0.7 }));
      }

      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      // Diagnostic radar rings & ground grid
      const cx = w * 0.5;
      const cy = h * 0.52;
      if (grid) {
        ctx.strokeStyle = "rgba(0, 240, 255, 0.14)";
        ctx.lineWidth = 1;
        for (let x = 0; x <= w; x += 34) {
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
        }
        for (let y = 0; y <= h; y += 34) {
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
        }
        for (const rr of [75, 130, 185]) {
          ctx.strokeStyle = "rgba(0, 240, 255, 0.22)";
          ctx.beginPath();
          ctx.ellipse(cx, cy + 120, rr * 1.25, rr * 0.34, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
      }

      const { verts, edges } = buildModelGeometry(mdl);
      const scale = 135 * rState.zoom;
      const focal = 520;
      const cosY = Math.cos(rState.yaw);
      const sinY = Math.sin(rState.yaw);
      const cosX = Math.cos(rState.pitch);
      const sinX = Math.sin(rState.pitch);

      const proj = verts.map((v) => {
        const x1 = v.x * cosY + v.z * sinY;
        const z1 = -v.x * sinY + v.z * cosY;
        const y2 = v.y * cosX - z1 * sinX;
        const z2 = v.y * sinX + z1 * cosX;
        const s = focal / (focal + z2 * 100);
        return { sx: cx + x1 * scale * s, sy: cy + y2 * scale * s };
      });

      ctx.lineWidth = wf ? 1.5 : 2.1;
      for (const e of edges) {
        const a = proj[e.a];
        const b = proj[e.b];
        ctx.strokeStyle = wf ? "#00f0ff" : e.color;
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }

      animId = requestAnimationFrame(loop);
    };

    animId = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(animId);
  }, []);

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

            <canvas
              ref={canvasRef}
              width={540}
              height={390}
              style={{ width: "100%", height: "360px", cursor: "grab" }}
              onMouseDown={(e) => {
                dragRef.current = { active: true, x: e.clientX, y: e.clientY };
              }}
              onMouseMove={(e) => {
                if (!dragRef.current.active) return;
                const dx = e.clientX - dragRef.current.x;
                const dy = e.clientY - dragRef.current.y;
                dragRef.current = { active: true, x: e.clientX, y: e.clientY };
                setRot((prev) => ({
                  ...prev,
                  yaw: prev.yaw + dx * 0.012,
                  pitch: Math.max(-1.2, Math.min(1.2, prev.pitch + dy * 0.012)),
                }));
              }}
              onMouseUp={() => {
                dragRef.current.active = false;
              }}
              onMouseLeave={() => {
                dragRef.current.active = false;
              }}
              onWheel={(e) => {
                e.preventDefault();
                setRot((prev) => ({
                  ...prev,
                  zoom: Math.max(0.55, Math.min(2.1, prev.zoom - e.deltaY * 0.001)),
                }));
              }}
            />

            <div className="holo-hud-controls">
              <button type="button" className={`btn-holo ${showGrid ? "active" : ""}`} onClick={() => setShowGrid(!showGrid)}>
                <Grid size={12} /> GRID
              </button>
              <button type="button" className={`btn-holo ${wireframeOnly ? "active" : ""}`} onClick={() => setWireframeOnly(!wireframeOnly)}>
                <Sparkles size={12} /> HOLOGRAM
              </button>
              <button type="button" className={`btn-holo ${autoRotate ? "active" : ""}`} onClick={() => setAutoRotate(!autoRotate)}>
                AUTO ROTATE
              </button>
              <button
                type="button"
                className="btn-holo"
                onClick={() => setRot({ yaw: 0.4, pitch: 0.18, zoom: 1.0 })}
              >
                <RotateCcw size={12} /> RESET
              </button>
            </div>
          </div>

          <div className="holo-inspector">
            <div className="metric-box" style={{ borderColor: "rgba(0,240,255,0.28)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#38bdf8" }}>ASSET INSPECTOR</div>
              <div style={{ fontSize: 16, fontWeight: 700, color: "#f8fafc", marginTop: 4 }}>{selectedModel}</div>
              <div className="mono" style={{ fontSize: 11, color: "#6ee7b7", marginTop: 4 }}>
                Status: Viewport Active · 60 FPS
              </div>
              <div className="mono" style={{ fontSize: 11, color: "#94a3b8", marginTop: 6 }}>
                Yaw: {rot.yaw.toFixed(2)} rad · Zoom: {rot.zoom.toFixed(2)}x
              </div>
              <div style={{ fontSize: 11.5, color: "#94a3b8", marginTop: 6 }}>
                Drag to rotate • Scroll to zoom
              </div>
            </div>

            <div className="metric-box" style={{ borderColor: "rgba(0,240,255,0.22)" }}>
              <div className="mono" style={{ fontSize: 11, color: "#38bdf8", marginBottom: 8 }}>SELECT HOLOGRAM</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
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
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
