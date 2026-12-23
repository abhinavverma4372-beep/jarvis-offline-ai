"""100% Offline Text-to-3D GLB Hologram Synthesizer (trimesh + local Ollama Blueprint + Blender integration)."""

from __future__ import annotations

import glob
import json
import math
import os
import re
import shutil
import subprocess
import urllib.request
from typing import Any, Optional

import numpy as np
import trimesh

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "generated", "models")


def _slug(text: str, max_len: int = 32) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return (s or "hologram_model")[:max_len]


def find_blender_bin() -> Optional[str]:
    """Locate Blender 4/5 executable across D:\\Blender, Program Files, and PATH."""
    found = shutil.which("blender")
    if found and os.path.isfile(found):
        return found

    candidates = [
        r"D:\Blender\blender.exe",
        r"C:\Program Files\Blender Foundation\Blender\blender.exe",
    ]
    candidates.extend(sorted(glob.glob(r"D:\Blender*\blender.exe"), reverse=True))
    candidates.extend(sorted(glob.glob(r"D:\Blender\*\blender.exe"), reverse=True))
    candidates.extend(sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"), reverse=True))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def open_in_blender(glb_path: str) -> tuple[bool, str]:
    """Launch Blender with the selected .glb model automatically imported into the 3D scene."""
    blender = find_blender_bin()
    if not blender:
        return False, "Blender was not found on this PC."
    if not os.path.isfile(glb_path):
        return False, f"Model file not found: {glb_path}"
    safe_path = glb_path.replace("\\", "\\\\")
    expr = (
        "import bpy; "
        "bpy.ops.object.select_all(action='SELECT'); "
        "bpy.ops.object.delete(use_global=False); "
        f"bpy.ops.import_scene.gltf(filepath=r'{safe_path}')"
    )
    try:
        subprocess.Popen([blender, "--python-expr", expr])
        return True, f"Opened {os.path.basename(glb_path)} in Blender."
    except Exception as exc:
        return False, f"Failed to open Blender: {exc}"


def _make_pbr_mesh(
    mesh: trimesh.Trimesh,
    rgba: tuple[int, int, int, int],
    metallic: float = 0.78,
    roughness: float = 0.28,
    emissive: Optional[tuple[int, int, int]] = None,
) -> trimesh.Trimesh:
    base = np.array([rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0, rgba[3] / 255.0], dtype=np.float32)
    em_factor = (
        [emissive[0] / 255.0, emissive[1] / 255.0, emissive[2] / 255.0]
        if emissive
        else [0.0, 0.0, 0.0]
    )
    mat = trimesh.visual.material.PBRMaterial(
        baseColorFactor=base,
        metallicFactor=metallic,
        roughnessFactor=roughness,
        emissiveFactor=em_factor,
    )
    mesh.visual = trimesh.visual.TextureVisuals(material=mat)
    return mesh


def _transform(
    mesh: trimesh.Trimesh,
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> trimesh.Trimesh:
    if scale != (1.0, 1.0, 1.0):
        mesh.apply_scale(list(scale))
    rx, ry, rz = [math.radians(a) for a in rot_deg]
    if rx or ry or rz:
        rot = trimesh.transformations.euler_matrix(rx, ry, rz, axes="sxyz")
        mesh.apply_transform(rot)
    if pos != (0.0, 0.0, 0.0):
        mesh.apply_translation(list(pos))
    return mesh


def _add_part(
    scene: trimesh.Scene,
    name: str,
    mesh: trimesh.Trimesh,
    rgba: tuple[int, int, int, int],
    pos: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    metallic: float = 0.82,
    roughness: float = 0.25,
    emissive: Optional[tuple[int, int, int]] = None,
) -> None:
    m = mesh.copy()
    _transform(m, pos=pos, rot_deg=rot_deg, scale=scale)
    _make_pbr_mesh(m, rgba, metallic=metallic, roughness=roughness, emissive=emissive)
    scene.add_geometry(m, node_name=name)


def _extrude_poly(points_2d: list[tuple[float, float]], height: float) -> trimesh.Trimesh:
    from shapely.geometry import Polygon as ShapelyPoly  # type: ignore

    poly = ShapelyPoly(points_2d)
    m = trimesh.creation.extrude_polygon(poly, height=height)
    m.apply_translation([0.0, 0.0, -height * 0.5])
    return m


def _safe_extrude_prism(points_2d: list[tuple[float, float]], height: float) -> trimesh.Trimesh:
    """Extrude a 2D polygon without requiring shapely by fan-triangulating into a closed prism."""
    try:
        return _extrude_poly(points_2d, height)
    except Exception:
        n = len(points_2d)
        hz = height * 0.5
        verts = []
        for x, y in points_2d:
            verts.append([x, y, -hz])
        for x, y in points_2d:
            verts.append([x, y, hz])
        cx = sum(p[0] for p in points_2d) / n
        cy = sum(p[1] for p in points_2d) / n
        verts.append([cx, cy, -hz])
        verts.append([cx, cy, hz])
        b_center = 2 * n
        t_center = 2 * n + 1
        faces = []
        for i in range(n):
            j = (i + 1) % n
            faces.append([b_center, j, i])
            faces.append([t_center, n + i, n + j])
            faces.append([i, j, n + j])
            faces.append([i, n + j, n + i])
        m = trimesh.Trimesh(vertices=np.array(verts, dtype=np.float64), faces=np.array(faces, dtype=np.int64))
        m.fix_normals()
        return m


# ==================== BUILT-IN MULTI-PART 3D GENERATORS ====================

def _build_fighter_jet() -> trimesh.Scene:
    s = trimesh.Scene()
    slate = (90, 105, 125, 255)
    dark = (35, 42, 54, 255)
    gold_glass = (255, 200, 45, 230)
    cyan_glow = (0, 240, 255, 255)

    # Fuselage & nose cone along +Z axis (trimesh capsule/cone/cylinder default to Z-axis)
    _add_part(s, "fuselage", trimesh.creation.capsule(height=2.1, radius=0.22, count=[16, 16]), slate, pos=(0, 0.0, 0.05), scale=(1.15, 0.72, 1.0))
    _add_part(s, "nose_cone", trimesh.creation.cone(radius=0.21, height=0.88, sections=20), dark, pos=(0, 0.0, 1.05), scale=(1.12, 0.72, 1.0))
    _add_part(s, "canopy", trimesh.creation.icosphere(subdivisions=2, radius=0.17), gold_glass, pos=(0, 0.16, 0.58), scale=(0.82, 0.62, 2.35), roughness=0.08, emissive=(60, 45, 0))
    _add_part(s, "intake_l", trimesh.creation.box(extents=(0.14, 0.14, 0.55)), dark, pos=(0.22, -0.04, 0.32))
    _add_part(s, "intake_r", trimesh.creation.box(extents=(0.14, 0.14, 0.55)), dark, pos=(-0.22, -0.04, 0.32))

    # Swept delta main wings (XZ plane, leading edge +Z sweeping back to -Z)
    wing_l = _safe_extrude_prism([(0.16, 0.45), (1.38, -0.45), (1.32, -0.82), (0.16, -0.68)], 0.045)
    wing_r = _safe_extrude_prism([(-0.16, 0.45), (-0.16, -0.68), (-1.32, -0.82), (-1.38, -0.45)], 0.045)
    _add_part(s, "wing_left", wing_l, slate, pos=(0, -0.01, 0), rot_deg=(90, 0, 0))
    _add_part(s, "wing_right", wing_r, slate, pos=(0, -0.01, 0), rot_deg=(90, 0, 0))

    # Rear elevons + twin canted tail fins + twin engines & afterburners
    for side in (-1, 1):
        fin = _safe_extrude_prism([(0, 0), (0.38, 0), (0.1, 0.48), (-0.14, 0.48)], 0.03)
        _add_part(s, f"tail_fin_{side}", fin, dark, pos=(side * 0.22, 0.05, -0.92), rot_deg=(0, -90, side * -22))
        _add_part(s, f"elevon_{side}", trimesh.creation.box(extents=(0.48, 0.03, 0.34)), dark, pos=(side * 0.42, -0.01, -0.98))
        _add_part(s, f"engine_{side}", trimesh.creation.cylinder(radius=0.11, height=0.72, sections=16), dark, pos=(side * 0.14, -0.01, -0.88))
        _add_part(s, f"afterburner_{side}", trimesh.creation.cylinder(radius=0.088, height=0.1, sections=16), cyan_glow, pos=(side * 0.14, -0.01, -1.26), emissive=(0, 220, 255))
        _add_part(s, f"missile_{side}", trimesh.creation.cylinder(radius=0.028, height=0.52, sections=12), (245, 190, 20, 255), pos=(side * 0.85, -0.07, -0.2))
        _add_part(s, f"missile_tip_{side}", trimesh.creation.cone(radius=0.028, height=0.11, sections=12), dark, pos=(side * 0.85, -0.07, 0.06))
    return s


def _build_sports_car() -> trimesh.Scene:
    s = trimesh.Scene()
    body_col = (245, 175, 18, 255)
    carbon = (28, 34, 46, 255)
    glass = (56, 189, 248, 220)
    rim_gold = (255, 215, 70, 255)

    # Wedge supercar profile rotated -90 around Y so x(+1.42 nose) maps to +Z
    profile = _safe_extrude_prism([(-1.35, -0.18), (1.35, -0.18), (1.42, 0.04), (0.75, 0.22), (0.2, 0.5), (-0.55, 0.48), (-1.28, 0.2)], 1.06)
    _add_part(s, "chassis", profile, body_col, pos=(0, 0.1, 0), rot_deg=(0, -90, 0))
    _add_part(s, "cabin_glass", trimesh.creation.box(extents=(0.86, 0.24, 0.92)), glass, pos=(0, 0.44, -0.08), roughness=0.08, emissive=(0, 40, 80))
    _add_part(s, "splitter", trimesh.creation.box(extents=(1.08, 0.04, 0.28)), carbon, pos=(0, -0.1, 1.32))
    _add_part(s, "spoiler_wing", trimesh.creation.box(extents=(1.12, 0.04, 0.24)), carbon, pos=(0, 0.52, -1.24))
    for sx in (-0.36, 0.36):
        _add_part(s, f"wing_strut_{sx}", trimesh.creation.box(extents=(0.04, 0.24, 0.12)), carbon, pos=(sx, 0.4, -1.2))
        _add_part(s, f"headlight_{sx}", trimesh.creation.box(extents=(0.18, 0.05, 0.08)), (255, 250, 200, 255), pos=(sx * 1.15, 0.12, 1.38), emissive=(255, 235, 130))
    _add_part(s, "taillight_bar", trimesh.creation.box(extents=(0.94, 0.05, 0.05)), (255, 40, 40, 255), pos=(0, 0.26, -1.32), emissive=(255, 35, 35))

    # Wheels aligned along X-axis (Ry 90 maps cylinder Z-axis -> X axle)
    for idx, (wx, wz) in enumerate([(-0.54, 0.88), (0.54, 0.88), (-0.54, -0.85), (0.54, -0.85)]):
        _add_part(s, f"tire_{idx}", trimesh.creation.cylinder(radius=0.25, height=0.18, sections=22), carbon, pos=(wx, -0.12, wz), rot_deg=(0, 90, 0), roughness=0.7)
        _add_part(s, f"rim_{idx}", trimesh.creation.cylinder(radius=0.155, height=0.195, sections=16), rim_gold, pos=(wx, -0.12, wz), rot_deg=(0, 90, 0))
    return s


def _build_rocket() -> trimesh.Scene:
    s = trimesh.Scene()
    hull = (235, 240, 248, 255)
    dark = (35, 40, 52, 255)
    gold = (255, 195, 25, 255)
    glow = (255, 145, 0, 255)

    # Vertical along Y axis: Rx(+-90) maps Z cylinder/cone axis -> Y
    _add_part(s, "core_stage", trimesh.creation.cylinder(radius=0.28, height=1.75, sections=24), hull, pos=(0, -0.1, 0), rot_deg=(90, 0, 0), roughness=0.25)
    _add_part(s, "interstage", trimesh.creation.cylinder(radius=0.29, height=0.18, sections=24), dark, pos=(0, 0.55, 0), rot_deg=(90, 0, 0))
    _add_part(s, "fairing", trimesh.creation.cone(radius=0.28, height=0.68, sections=24), gold, pos=(0, 0.77, 0), rot_deg=(-90, 0, 0))
    _add_part(s, "nozzle", trimesh.creation.cone(radius=0.22, height=0.28, sections=20), dark, pos=(0, -1.18, 0), rot_deg=(-90, 0, 0))
    _add_part(s, "plume", trimesh.creation.cone(radius=0.16, height=0.52, sections=18), glow, pos=(0, -1.18, 0), rot_deg=(90, 0, 0), emissive=(255, 180, 20))
    for i in range(4):
        ang = i * 90.0
        rad = math.radians(ang)
        cx, cz = math.cos(rad) * 0.34, math.sin(rad) * 0.34
        _add_part(s, f"grid_fin_{i}", trimesh.creation.box(extents=(0.22, 0.03, 0.16)), dark, pos=(cx, 0.58, cz), rot_deg=(0, -ang, 15))
        lx, lz = math.cos(rad) * 0.36, math.sin(rad) * 0.36
        _add_part(s, f"leg_{i}", trimesh.creation.box(extents=(0.45, 0.06, 0.08)), dark, pos=(lx, -1.03, lz), rot_deg=(0, -ang, -48))
    return s


def _build_drone() -> trimesh.Scene:
    s = trimesh.Scene()
    body = (38, 45, 58, 255)
    gold = (255, 195, 25, 255)
    cyan = (0, 240, 255, 255)

    _add_part(s, "pod", trimesh.creation.icosphere(subdivisions=2, radius=0.32), body, scale=(1.2, 0.52, 1.45))
    _add_part(s, "lens", trimesh.creation.cylinder(radius=0.11, height=0.14, sections=18), cyan, pos=(0, -0.06, 0.44), emissive=(0, 200, 255))
    for i, ang_deg in enumerate([45, 135, 225, 315]):
        a = math.radians(ang_deg)
        mx, mz = math.cos(a) * 0.85, math.sin(a) * 0.85
        _add_part(s, f"arm_{i}", trimesh.creation.box(extents=(0.95, 0.06, 0.07)), gold, pos=(mx * 0.5, 0.04, mz * 0.5), rot_deg=(0, -ang_deg, 0))
        _add_part(s, f"motor_{i}", trimesh.creation.cylinder(radius=0.08, height=0.14, sections=16), body, pos=(mx, 0.08, mz), rot_deg=(90, 0, 0))
        _add_part(s, f"shroud_{i}", trimesh.creation.annulus(r_min=0.32, r_max=0.37, height=0.04, sections=28), cyan, pos=(mx, 0.12, mz), rot_deg=(90, 0, 0), emissive=(0, 140, 180))
        _add_part(s, f"blade_{i}", trimesh.creation.box(extents=(0.56, 0.015, 0.05)), (255, 235, 130, 220), pos=(mx, 0.14, mz), rot_deg=(0, ang_deg + 25, 0))
    return s


def _build_dna() -> trimesh.Scene:
    s = trimesh.Scene()
    gold = (255, 205, 40, 255)
    cyan = (0, 240, 255, 255)
    crimson = (244, 63, 94, 255)
    steps = 24
    for i in range(steps):
        y = -1.25 + (i / (steps - 1)) * 2.5
        a = (i / (steps - 1)) * math.pi * 4.0
        r = 0.56
        x1, z1 = math.cos(a) * r, math.sin(a) * r
        x2, z2 = -x1, -z1
        _add_part(s, f"node_a_{i}", trimesh.creation.icosphere(subdivisions=1, radius=0.09), gold, pos=(x1, y, z1), emissive=(180, 120, 0))
        _add_part(s, f"node_b_{i}", trimesh.creation.icosphere(subdivisions=1, radius=0.09), cyan, pos=(x2, y, z2), emissive=(0, 140, 180))
        if i % 2 == 0:
            rung_col = crimson if (i // 2) % 2 == 0 else (52, 211, 153, 255)
            # Ry(90 - a) maps Z-axis cylinder cleanly onto (cos(a), 0, sin(a)) in XZ plane
            _add_part(s, f"rung_{i}", trimesh.creation.cylinder(radius=0.032, height=r * 1.9, sections=10), rung_col, pos=(0, y, 0), rot_deg=(0, 90.0 - math.degrees(a), 0), emissive=(rung_col[0] // 3, rung_col[1] // 3, rung_col[2] // 3))
    return s


def _build_planet() -> trimesh.Scene:
    s = trimesh.Scene()
    _add_part(s, "core_globe", trimesh.creation.icosphere(subdivisions=3, radius=0.72), (245, 165, 20, 255), roughness=0.35, emissive=(120, 65, 0))
    _add_part(s, "ring_inner", trimesh.creation.annulus(r_min=0.95, r_max=1.22, height=0.02, sections=48), (255, 225, 90, 220), rot_deg=(68, 18, 0), emissive=(140, 110, 20))
    _add_part(s, "ring_outer", trimesh.creation.annulus(r_min=1.28, r_max=1.5, height=0.015, sections=48), (0, 240, 255, 200), rot_deg=(68, 18, 0), emissive=(0, 120, 150))
    _add_part(s, "moon_1", trimesh.creation.icosphere(subdivisions=2, radius=0.14), (226, 232, 240, 255), pos=(1.15, 0.42, 0.35))
    _add_part(s, "moon_2", trimesh.creation.icosphere(subdivisions=2, radius=0.09), (255, 210, 80, 255), pos=(-1.28, -0.25, -0.3))
    return s


def _build_sword_or_hammer(low: str) -> trimesh.Scene:
    s = trimesh.Scene()
    gold = (255, 200, 30, 255)
    steel = (215, 225, 240, 255)
    dark = (40, 45, 58, 255)
    if "hammer" in low or "mjolnir" in low:
        _add_part(s, "head", trimesh.creation.box(extents=(1.15, 0.65, 0.68)), steel, pos=(0, 0.72, 0), metallic=0.95, roughness=0.18)
        _add_part(s, "trim_cap", trimesh.creation.box(extents=(1.2, 0.56, 0.58)), (0, 235, 255, 255), pos=(0, 0.72, 0), emissive=(0, 160, 210))
        _add_part(s, "shaft", trimesh.creation.cylinder(radius=0.08, height=1.3, sections=16), dark, pos=(0, -0.2, 0), rot_deg=(90, 0, 0))
        _add_part(s, "pommel", trimesh.creation.cylinder(radius=0.12, height=0.16, sections=16), gold, pos=(0, -0.9, 0), rot_deg=(90, 0, 0))
        return s

    is_saber = "saber" in low or "energy" in low
    blade_col = (0, 240, 255, 255) if is_saber else steel
    _add_part(s, "blade", trimesh.creation.box(extents=(0.12, 1.75, 0.045)), blade_col, pos=(0, 0.35, 0), emissive=(0, 220, 255) if is_saber else (40, 50, 70))
    _add_part(s, "tip", trimesh.creation.cone(radius=0.075, height=0.3, sections=4), blade_col, pos=(0, 1.22, 0), rot_deg=(-90, 0, 0), scale=(0.82, 0.34, 1.0), emissive=(0, 220, 255) if is_saber else None)
    _add_part(s, "guard", trimesh.creation.box(extents=(0.56, 0.09, 0.14)), gold, pos=(0, -0.54, 0))
    _add_part(s, "grip", trimesh.creation.cylinder(radius=0.055, height=0.45, sections=14), dark, pos=(0, -0.8, 0), rot_deg=(90, 0, 0))
    _add_part(s, "pommel", trimesh.creation.icosphere(subdivisions=2, radius=0.095), gold, pos=(0, -1.06, 0))
    return s


def _build_from_ollama_blueprint(prompt: str, ollama_model: Optional[str]) -> Optional[trimesh.Scene]:
    """Use local Ollama (qwen2.5-coder:7b / qwen2.5:7b) to synthesize structured 3D parts for ANY object."""
    if not ollama_model:
        return None
    sys_msg = (
        "You are a 3D CAD geometry architect. Return ONLY valid JSON (no markdown fences) describing a realistic "
        "12 to 24 part 3D model centered at [0,0,0] inside a [-1.3, 1.3] bounding cube.\n"
        'Schema: {"parts":[{"shape":"box|sphere|cylinder|cone|torus|capsule","pos":[x,y,z],"rot":[rx_deg,ry_deg,rz_deg],"size":[sx,sy,sz],"rgb":[r,g,b],"glow":bool}]}\n'
        "Notes: use rich recognizable proportions, warm gold [255,200,35], steel [170,185,205], crimson [190,30,30], or cyan [0,240,255] accents."
    )
    payload = json.dumps(
        {
            "model": ollama_model,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": f"Build a recognizable multi-part 3D CAD model of: {prompt}"},
            ],
            "stream": False,
            "keep_alive": "15m",
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=65.0) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = str(raw.get("message", {}).get("content", "") or raw.get("response", "")).strip()
        content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
        m = re.search(r"\{.*\}", content, re.S)
        if not m:
            return None
        spec = json.loads(m.group(0))
        parts = spec.get("parts", [])
        if not isinstance(parts, list) or len(parts) < 3:
            return None

        scene = trimesh.Scene()
        for idx, part in enumerate(parts[:30]):
            if not isinstance(part, dict):
                continue
            shape = str(part.get("shape", "box")).lower()
            pos = tuple(float(v) for v in (part.get("pos") or [0, 0, 0])[:3])
            rot = tuple(float(v) for v in (part.get("rot") or [0, 0, 0])[:3])
            sz = [max(0.03, min(3.0, float(v))) for v in (part.get("size") or [0.4, 0.4, 0.4])[:3]]
            while len(sz) < 3:
                sz.append(0.4)
            rgb = [max(0, min(255, int(v))) for v in (part.get("rgb") or [255, 200, 40])[:3]]
            while len(rgb) < 3:
                rgb.append(180)
            glow = bool(part.get("glow", False))

            if shape == "sphere":
                base = trimesh.creation.icosphere(subdivisions=2, radius=0.5)
                scale = (sz[0], sz[1], sz[2])
            elif shape == "cylinder":
                base = trimesh.creation.cylinder(radius=0.5, height=1.0, sections=18)
                base.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2.0, [1, 0, 0]))
                scale = (sz[0], sz[1], sz[2])
            elif shape == "cone":
                base = trimesh.creation.cone(radius=0.5, height=1.0, sections=18)
                base.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2.0, [1, 0, 0]))
                base.apply_translation([0.0, -0.5, 0.0])
                scale = (sz[0], sz[1], sz[2])
            elif shape == "torus":
                base = trimesh.creation.annulus(r_min=0.35, r_max=0.5, height=0.14, sections=24)
                base.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2.0, [1, 0, 0]))
                scale = (sz[0], sz[1], sz[2])
            elif shape == "capsule":
                base = trimesh.creation.capsule(height=0.6, radius=0.28, count=[12, 12])
                base.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2.0, [1, 0, 0]))
                scale = (sz[0], sz[1], sz[2])
            else:
                base = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
                scale = (sz[0], sz[1], sz[2])

            _add_part(
                scene,
                f"ai_part_{idx}",
                base,
                (rgb[0], rgb[1], rgb[2], 255),
                pos=pos,  # type: ignore[arg-type]
                rot_deg=rot,  # type: ignore[arg-type]
                scale=scale,
                emissive=(rgb[0], rgb[1], rgb[2]) if glow else None,
            )
        return scene if len(scene.geometry) >= 3 else None
    except Exception:
        return None


def _build_poly_crystal_core(prompt: str) -> trimesh.Scene:
    s = trimesh.Scene()
    _add_part(s, "crystal_core", trimesh.creation.icosphere(subdivisions=2, radius=0.65), (255, 200, 35, 255), emissive=(160, 110, 0))
    _add_part(s, "gimbal_1", trimesh.creation.annulus(r_min=0.92, r_max=1.02, height=0.05, sections=36), (0, 240, 255, 255), rot_deg=(45, 25, 0), emissive=(0, 140, 190))
    _add_part(s, "gimbal_2", trimesh.creation.annulus(r_min=1.12, r_max=1.2, height=0.04, sections=36), (255, 210, 60, 255), rot_deg=(-50, 35, 20), emissive=(140, 100, 0))
    return s


def generate_3d_model(prompt: str, ollama_model: Optional[str] = None) -> tuple[str, str, str]:
    """Generate a real binary .glb 3D model for any user prompt. Returns (fname, fpath, display_title)."""
    os.makedirs(MODEL_DIR, exist_ok=True)
    clean_title = re.sub(
        r"\b(?:generate|create|make|build|show|project|display|a|an|the|3d|model|hologram|holographic|of|for|in)\b",
        " ",
        prompt.lower(),
    )
    clean_title = re.sub(r"\s+", " ", clean_title).strip() or "Custom Hologram"
    display_title = clean_title.title()
    low = clean_title.lower()

    # Use high-poly Blender 5.3.1 sculpted showcase models when matching showcase subjects
    preset_file: Optional[str] = None
    if re.search(r"\b(?:hulkbuster|mark\s*44|mark44|heavy\s*armor)\b", low):
        preset_file = "hulkbuster.glb"
    elif re.search(r"\b(?:mark\s*85|mark85|iron\s*man)\b", low) and "helmet" not in low and "sword" not in low:
        preset_file = "iron_man_mark_85.glb"
    elif "helmet" in low:
        preset_file = "iron_man_helmet.glb"
    elif "quantum" in low or "mobius" in low or "gyro" in low:
        preset_file = "quantum_core.glb"
    elif "arc" in low or "reactor" in low:
        preset_file = "arc_reactor_mk_vii.glb"
    elif "mjolnir" in low or "hammer" in low:
        preset_file = "mjolnir_hammer.glb"
    elif re.search(r"\b(?:jet|fighter|plane|airplane|aircraft|f-22|f22|spaceship|x-wing)\b", low):
        preset_file = "fighter_jet.glb"
    elif re.search(r"\b(?:car|supercar|lamborghini|lambo|ferrari|porsche|bugatti)\b", low):
        preset_file = "sports_car.glb"
    elif re.search(r"\b(?:rocket|starship|falcon|shuttle|missile)\b", low):
        preset_file = "rocket.glb"
    elif re.search(r"\b(?:drone|quadcopter|satellite)\b", low):
        preset_file = "drone.glb"
    elif re.search(r"\b(?:planet|saturn|earth|solar|globe|moon)\b", low):
        preset_file = "planet.glb"

    if preset_file:
        preset_path = os.path.join(MODEL_DIR, preset_file)
        if not os.path.isfile(preset_path):
            blender_bin = find_blender_bin()
            script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_models.py")
            if blender_bin and os.path.isfile(script_path):
                try:
                    subprocess.run(
                        [blender_bin, "-b", "--python", script_path, "--", "--single", preset_file],
                        capture_output=True,
                        timeout=45,
                    )
                except Exception:
                    pass
        if os.path.isfile(preset_path) and os.path.getsize(preset_path) > 4096:
            return preset_file, preset_path, display_title

    scene: Optional[trimesh.Scene] = None
    if re.search(r"\b(?:jet|fighter|plane|airplane|aircraft|f-22|f22|spaceship|x-wing)\b", low):
        scene = _build_fighter_jet()
    elif re.search(r"\b(?:car|supercar|lamborghini|lambo|ferrari|porsche|bugatti)\b", low):
        scene = _build_sports_car()
    elif re.search(r"\b(?:rocket|starship|falcon|shuttle|missile)\b", low):
        scene = _build_rocket()
    elif re.search(r"\b(?:drone|quadcopter|satellite)\b", low):
        scene = _build_drone()
    elif re.search(r"\b(?:dna|helix|gene)\b", low):
        scene = _build_dna()
    elif re.search(r"\b(?:planet|saturn|earth|solar|globe|moon)\b", low):
        scene = _build_planet()
    elif re.search(r"\b(?:sword|katana|lightsaber|blade|hammer|mjolnir)\b", low):
        scene = _build_sword_or_hammer(low)
    else:
        # Ask local Ollama (e.g. qwen2.5-coder:7b) to synthesize ANY user-requested 3D geometry
        scene = _build_from_ollama_blueprint(display_title, ollama_model)
        if scene is None:
            scene = _build_poly_crystal_core(display_title)

    # Normalize overall scale & center cleanly on hologram stage
    bounds = scene.bounds
    if bounds is not None:
        extents = bounds[1] - bounds[0]
        max_dim = float(np.max(extents)) or 1.0
        center = (bounds[0] + bounds[1]) * 0.5
        scale = 2.65 / max_dim
        mat = np.eye(4)
        mat[:3, :3] *= scale
        mat[:3, 3] = -center * scale
        scene.apply_transform(mat)

    fname = f"{_slug(display_title, 26)}.glb"
    fpath = os.path.join(MODEL_DIR, fname)
    glb_bytes = scene.export(file_type="glb")
    with open(fpath, "wb") as f:
        f.write(glb_bytes)

    return fname, fpath, display_title
