"""Headless Blender 5.3.1 sculptural .glb generator for J.A.R.V.I.S. V6.5 3D Hologram Viewport.

Builds high-poly subdivided (Catmull-Clark SUBSURF + Bevel + Smooth Normals) PBR models
that export cleanly as binary glTF 2.0 (.glb) into generated/models/.

Run via:
    blender -b --python backend/blender_models.py -- --all
"""

import math
import os
import sys

import bmesh  # type: ignore
import bpy  # type: ignore
from mathutils import Euler, Vector  # type: ignore

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "generated", "models")


def _reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _make_mat(
    name: str,
    rgba: tuple[float, float, float, float],
    metallic: float = 0.9,
    roughness: float = 0.22,
    coat: float = 0.35,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = 0.08
        if emission is not None and emission_strength > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def _finish_mesh_obj(
    obj: bpy.types.Object,
    mat: bpy.types.Material,
    subsurf: int = 2,
    bevel: float = 0.0,
    solidify: float = 0.0,
) -> None:
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if solidify > 0.0:
        mod_s = obj.modifiers.new(name="Solidify", type="SOLIDIFY")
        mod_s.thickness = solidify
        mod_s.offset = 0.0
    if bevel > 0.0:
        mod_b = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod_b.width = bevel
        mod_b.segments = 2
        mod_b.limit_method = "ANGLE"
    if subsurf > 0:
        mod_sub = obj.modifiers.new(name="Subsurf", type="SUBSURF")
        mod_sub.levels = subsurf
        mod_sub.render_levels = subsurf


def _loft_rings(
    name: str,
    rings: list[tuple[float, float, float, float, float]],
    mat: bpy.types.Material,
    segments: int = 24,
    cap_ends: bool = True,
    subsurf: int = 2,
    sculpt_fn=None,
) -> bpy.types.Object:
    """Loft a smooth anatomical or aerodynamic surface across (y_fwd, z_up, rx, ry_depth, tilt_x) rings."""
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    loop_verts = []
    for ring_idx, (cy, cz, rx, ry, x_off) in enumerate(rings):
        ring = []
        for s in range(segments):
            ang = (s / segments) * math.pi * 2.0
            vx = x_off + math.cos(ang) * rx
            vy = cy + math.sin(ang) * ry
            vz = cz
            if sculpt_fn is not None:
                vx, vy, vz = sculpt_fn(ring_idx, ang, vx, vy, vz)
            ring.append(bm.verts.new((vx, vy, vz)))
        loop_verts.append(ring)

    bm.verts.ensure_lookup_table()
    for r in range(len(loop_verts) - 1):
        r0 = loop_verts[r]
        r1 = loop_verts[r + 1]
        for s in range(segments):
            s_next = (s + 1) % segments
            bm.faces.new((r0[s], r0[s_next], r1[s_next], r1[s]))

    if cap_ends and len(loop_verts) >= 2:
        bm.faces.new(list(reversed(loop_verts[0])))
        bm.faces.new(loop_verts[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    _finish_mesh_obj(obj, mat, subsurf=subsurf)
    return obj


def _add_primitive(
    name: str,
    kind: str,
    mat: bpy.types.Material,
    loc: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    subsurf: int = 2,
    bevel: float = 0.012,
) -> bpy.types.Object:
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=0.5, location=loc)
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.5, depth=1.0, location=loc)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=28, radius1=0.5, radius2=0.05, depth=1.0, location=loc)
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(
            major_segments=42,
            minor_segments=16,
            major_radius=0.5,
            minor_radius=0.085,
            location=loc,
        )
    else:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)

    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = Euler([math.radians(a) for a in rot_deg], "XYZ")
    obj.scale = scale
    _finish_mesh_obj(obj, mat, subsurf=subsurf, bevel=bevel)
    return obj


def _build_extruded_poly(
    name: str,
    pts_xy: list[tuple[float, float]],
    thickness: float,
    mat: bpy.types.Material,
    loc: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.015,
    subsurf: int = 1,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    hz = thickness * 0.5
    bot = [bm.verts.new((x, y, -hz)) for x, y in pts_xy]
    top = [bm.verts.new((x, y, hz)) for x, y in pts_xy]
    n = len(pts_xy)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj.location = loc
    obj.rotation_euler = Euler([math.radians(a) for a in rot_deg], "XYZ")
    _finish_mesh_obj(obj, mat, subsurf=subsurf, bevel=bevel)
    return obj


def _normalize_and_export(out_path: str, target_extent: float = 2.65) -> None:
    """Normalize all meshes to centered origin with max extent = 2.65 and export binary .glb (Y-up)."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.context.view_layer.update()
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        return

    # Bake object scales into world coords via parent empty for exact uniform normalization
    parent = bpy.data.objects.new("ROOT_NORMALIZE", None)
    bpy.context.collection.objects.link(parent)
    for o in objs:
        o.parent = parent

    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        eval_o = o.evaluated_get(deps)
        for corner in eval_o.bound_box:
            wc = eval_o.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)

    ext = max_v - min_v
    m_dim = max(ext.x, ext.y, ext.z, 1e-4)
    center = (min_v + max_v) * 0.5
    sc = target_extent / m_dim
    parent.scale = (sc, sc, sc)
    parent.location = (-center.x * sc, -center.y * sc, -center.z * sc)
    bpy.context.view_layer.update()

    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
    )


# ==================== SCULPTED IRON MAN MARK 85 (HERO SUBSURF ARMOR) ====================

def build_iron_man_mark_85(out_path: str) -> None:
    """Build anatomical V-taper high-poly sculpted Mark 85 armor facing glTF +Z (Blender -Y)."""
    _reset_scene()
    crimson = _make_mat("MK85_Crimson", (0.58, 0.035, 0.035, 1.0), metallic=0.92, roughness=0.17, coat=0.75)
    gold = _make_mat("MK85_Gold", (0.88, 0.64, 0.16, 1.0), metallic=0.96, roughness=0.19, coat=0.55)
    titanium = _make_mat("MK85_Titanium", (0.14, 0.17, 0.21, 1.0), metallic=0.88, roughness=0.34, coat=0.15)
    arc_cyan = _make_mat(
        "MK85_ArcGlow",
        (0.45, 0.94, 1.0, 1.0),
        metallic=0.1,
        roughness=0.08,
        emission=(0.25, 0.88, 1.0),
        emission_strength=1.9,
    )

    # Note Blender coords: X=left/right, -Y=front facing viewer, +Z=up
    # 1. Sculpted Anatomical Torso (narrow athletic waist -> sculpted chest -> traps)
    def torso_sculpt(idx, ang, vx, vy, vz):
        # Flatten back slightly and jut chest plates cleanly toward -Y
        if idx in (4, 5, 6) and math.sin(ang) < 0:
            vy *= 1.18
        return vx, vy, vz

    _loft_rings(
        "Torso_Core",
        [
            (0.0, -0.02, 0.175, 0.125, 0.0),   # pelvis top
            (0.0, 0.10, 0.152, 0.105, 0.0),    # trim waist
            (0.0, 0.22, 0.168, 0.115, 0.0),    # lower ribs
            (-0.01, 0.34, 0.215, 0.138, 0.0),  # mid lats
            (-0.02, 0.45, 0.258, 0.152, 0.0),  # broad heroic chest
            (-0.01, 0.56, 0.218, 0.128, 0.0),  # clavicles
            (0.01, 0.63, 0.112, 0.098, 0.0),   # neck base
            (0.01, 0.70, 0.072, 0.072, 0.0),   # upper neck
        ],
        crimson,
        segments=28,
        subsurf=2,
        sculpt_fn=torso_sculpt,
    )

    # Contoured Left & Right Pectoral Breastplates + Gold Collar Armor + Gold Ab Ribs
    for side in (-1, 1):
        _loft_rings(
            f"PecPlate_{side}",
            [
                (-0.115, 0.37, 0.092, 0.032, side * 0.11),
                (-0.138, 0.44, 0.112, 0.042, side * 0.115),
                (-0.128, 0.52, 0.098, 0.036, side * 0.118),
                (-0.092, 0.565, 0.064, 0.024, side * 0.11),
            ],
            crimson,
            segments=20,
            subsurf=2,
        )
        # Mk85 Gold clavicle/shoulder accent straps
        _add_primitive(
            f"GoldCollar_{side}",
            "box",
            gold,
            loc=(side * 0.13, -0.07, 0.57),
            rot_deg=(24, side * -18, side * 14),
            scale=(0.145, 0.07, 0.035),
            subsurf=2,
            bevel=0.008,
        )

    # Sculpted 4-segment gold/crimson abdominal plates
    for i, (zw, sx, sy) in enumerate([(0.30, 0.145, 0.062), (0.245, 0.132, 0.058), (0.19, 0.122, 0.056), (0.135, 0.126, 0.058)]):
        _add_primitive(
            f"AbSeg_{i}",
            "box",
            gold if i % 2 == 0 else titanium,
            loc=(0.0, -0.098, zw),
            rot_deg=(-6, 0, 0),
            scale=(sx * 1.45, 0.065, 0.044),
            subsurf=2,
            bevel=0.009,
        )

    # Layered Pelvis Codpiece + Belt Trim
    _loft_rings(
        "Pelvis_Armor",
        [
            (-0.015, -0.14, 0.075, 0.092, 0.0),
            (-0.02, -0.06, 0.165, 0.115, 0.0),
            (-0.01, 0.02, 0.172, 0.118, 0.0),
            (0.0, 0.08, 0.155, 0.105, 0.0),
        ],
        crimson,
        segments=24,
        subsurf=2,
    )
    for side in (-1, 1):
        _add_primitive(
            f"HipPlate_{side}",
            "box",
            gold,
            loc=(side * 0.155, -0.04, 0.01),
            rot_deg=(0, side * 16, side * -10),
            scale=(0.05, 0.16, 0.14),
            subsurf=2,
            bevel=0.008,
        )

    # Glowing Hexagonal MK-85 Arc Reactor Cavity
    _add_primitive(
        "ArcHousingOuter",
        "torus",
        titanium,
        loc=(0.0, -0.145, 0.455),
        rot_deg=(96, 0, 0),
        scale=(0.115, 0.115, 0.085),
        subsurf=2,
        bevel=0.0,
    )
    _add_primitive(
        "ArcCoreGlow",
        "cylinder",
        arc_cyan,
        loc=(0.0, -0.148, 0.455),
        rot_deg=(96, 0, 0),
        scale=(0.088, 0.088, 0.026),
        subsurf=1,
        bevel=0.006,
    )

    # 2. Detailed Sculpted Helmet Cranium + Angular Gold Faceplate + Glowing Optics
    _loft_rings(
        "Helmet_Cranium",
        [
            (-0.01, 0.68, 0.072, 0.088, 0.0),
            (-0.015, 0.74, 0.095, 0.112, 0.0),
            (-0.01, 0.81, 0.106, 0.125, 0.0),
            (0.005, 0.88, 0.098, 0.116, 0.0),
            (0.015, 0.935, 0.058, 0.068, 0.0),
        ],
        crimson,
        segments=28,
        subsurf=2,
    )
    # Contoured Gold Faceplate Mask (tapered jaw to broad brow)
    _loft_rings(
        "Helmet_Faceplate",
        [
            (-0.092, 0.70, 0.052, 0.036, 0.0),
            (-0.108, 0.76, 0.074, 0.042, 0.0),
            (-0.114, 0.825, 0.082, 0.046, 0.0),
            (-0.102, 0.885, 0.072, 0.038, 0.0),
            (-0.075, 0.915, 0.042, 0.024, 0.0),
        ],
        gold,
        segments=20,
        subsurf=2,
    )
    for side in (-1, 1):
        _add_primitive(
            f"EyeGlow_{side}",
            "box",
            arc_cyan,
            loc=(side * 0.036, -0.132, 0.825),
            rot_deg=(4, side * -12, side * 14),
            scale=(0.042, 0.016, 0.013),
            subsurf=1,
            bevel=0.002,
        )
        _add_primitive(
            f"EarCap_{side}",
            "cylinder",
            gold,
            loc=(side * 0.104, -0.005, 0.795),
            rot_deg=(0, 90, 0),
            scale=(0.062, 0.062, 0.024),
            subsurf=1,
            bevel=0.005,
        )

    # 3. Sculpted Articulated Arms (Layered Pauldrons, Heroic Tapered Biceps, MK85 Gold/Red Forearm Gauntlets)
    for side in (-1, 1):
        sx = side * 0.285
        # Layered Deltoid Pauldron
        _loft_rings(
            f"Pauldron_{side}",
            [
                (-0.01, 0.43, 0.088, 0.095, side * 0.305),
                (-0.01, 0.50, 0.114, 0.122, side * 0.295),
                (-0.01, 0.56, 0.102, 0.108, side * 0.265),
                (-0.01, 0.59, 0.062, 0.066, side * 0.225),
            ],
            crimson,
            segments=22,
            subsurf=2,
        )
        _add_primitive(
            f"PauldronTrim_{side}",
            "box",
            gold,
            loc=(side * 0.325, -0.01, 0.535),
            rot_deg=(0, side * 32, 0),
            scale=(0.06, 0.15, 0.06),
            subsurf=2,
            bevel=0.008,
        )

        # Gold Upper Bicep
        _loft_rings(
            f"Bicep_{side}",
            [
                (0.0, 0.24, 0.056, 0.062, side * 0.345),
                (0.0, 0.33, 0.072, 0.078, side * 0.335),
                (-0.01, 0.42, 0.076, 0.082, side * 0.315),
                (-0.01, 0.48, 0.068, 0.074, side * 0.295),
            ],
            gold,
            segments=20,
            subsurf=2,
        )
        # Elbow Actuator Ring
        _add_primitive(
            f"Elbow_{side}",
            "sphere",
            titanium,
            loc=(side * 0.352, 0.005, 0.23),
            scale=(0.115, 0.115, 0.11),
            subsurf=1,
            bevel=0.0,
        )
        # Tapered Crimson Forearm Gauntlet (slight heroic forward-down curl)
        _loft_rings(
            f"Forearm_{side}",
            [
                (-0.085, -0.02, 0.044, 0.048, side * 0.382),
                (-0.065, 0.07, 0.058, 0.064, side * 0.372),
                (-0.035, 0.16, 0.072, 0.076, side * 0.362),
                (-0.005, 0.23, 0.064, 0.068, side * 0.352),
            ],
            crimson,
            segments=22,
            subsurf=2,
        )
        # Armored Fist + Palm Repulsor Emitter
        _add_primitive(
            f"GauntletHand_{side}",
            "box",
            gold,
            loc=(side * 0.388, -0.095, -0.065),
            rot_deg=(14, side * 8, 0),
            scale=(0.075, 0.095, 0.115),
            subsurf=2,
            bevel=0.012,
        )
        _add_primitive(
            f"PalmRepulsor_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.355, -0.105, -0.075),
            rot_deg=(0, 90, 0),
            scale=(0.038, 0.038, 0.014),
            subsurf=1,
            bevel=0.003,
        )

    # 4. Sculpted Muscular Legs (Heroic Contrapposto Stance, Gold/Crimson Thighs, Articulated Knees, Greaves & Thruster Boots)
    for side in (-1, 1):
        # Upper Quad Thigh (gold upper/side contour + crimson panel)
        _loft_rings(
            f"Thigh_{side}",
            [
                (-0.02, -0.45, 0.074, 0.082, side * 0.145),
                (-0.028, -0.31, 0.098, 0.108, side * 0.142),
                (-0.022, -0.17, 0.112, 0.118, side * 0.132),
                (-0.01, -0.06, 0.098, 0.106, side * 0.118),
            ],
            gold,
            segments=24,
            subsurf=2,
        )
        _add_primitive(
            f"ThighOuterCrimson_{side}",
            "box",
            crimson,
            loc=(side * 0.172, -0.025, -0.28),
            rot_deg=(0, side * 6, 0),
            scale=(0.095, 0.165, 0.24),
            subsurf=2,
            bevel=0.014,
        )
        # Knee Cop Armor + Titanium Joint
        _add_primitive(
            f"KneeJoint_{side}",
            "sphere",
            titanium,
            loc=(side * 0.148, -0.01, -0.48),
            scale=(0.135, 0.135, 0.125),
            subsurf=1,
            bevel=0.0,
        )
        _add_primitive(
            f"KneeCap_{side}",
            "box",
            crimson,
            loc=(side * 0.148, -0.088, -0.46),
            rot_deg=(-12, 0, 0),
            scale=(0.095, 0.055, 0.115),
            subsurf=2,
            bevel=0.012,
        )
        # Sculpted Calf / Shin Greave (tapered ankle, athletic calf curve)
        _loft_rings(
            f"Shin_{side}",
            [
                (-0.005, -0.89, 0.056, 0.065, side * 0.156),
                (0.018, -0.74, 0.078, 0.094, side * 0.152),
                (0.015, -0.60, 0.092, 0.102, side * 0.148),
                (-0.008, -0.49, 0.076, 0.086, side * 0.148),
            ],
            crimson,
            segments=24,
            subsurf=2,
        )
        _add_primitive(
            f"ShinGoldTrim_{side}",
            "box",
            gold,
            loc=(side * 0.155, -0.065, -0.66),
            scale=(0.072, 0.04, 0.24),
            subsurf=2,
            bevel=0.01,
        )
        # Sculpted Armored Boot
        _loft_rings(
            f"Boot_{side}",
            [
                (-0.11, -0.975, 0.064, 0.125, side * 0.16),
                (-0.08, -0.935, 0.072, 0.135, side * 0.158),
                (-0.025, -0.885, 0.062, 0.085, side * 0.156),
            ],
            crimson,
            segments=20,
            subsurf=2,
        )

    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED IRON MAN HELMET ====================

def build_iron_man_helmet(out_path: str) -> None:
    _reset_scene()
    crimson = _make_mat("Hel_Crimson", (0.60, 0.035, 0.035, 1.0), metallic=0.92, roughness=0.16, coat=0.75)
    gold = _make_mat("Hel_Gold", (0.90, 0.65, 0.16, 1.0), metallic=0.96, roughness=0.18, coat=0.55)
    titanium = _make_mat("Hel_Titanium", (0.14, 0.16, 0.2, 1.0), metallic=0.88, roughness=0.32)
    cyan = _make_mat("Hel_Optics", (0.6, 0.96, 1.0, 1.0), metallic=0.1, roughness=0.05, emission=(0.4, 0.95, 1.0), emission_strength=7.0)

    _loft_rings(
        "Cranium",
        [
            (0.02, -0.42, 0.32, 0.42, 0.0),
            (0.0, -0.22, 0.46, 0.56, 0.0),
            (0.02, 0.05, 0.52, 0.64, 0.0),
            (0.05, 0.34, 0.50, 0.61, 0.0),
            (0.10, 0.58, 0.36, 0.44, 0.0),
            (0.12, 0.70, 0.14, 0.18, 0.0),
        ],
        crimson,
        segments=32,
        subsurf=2,
    )
    _loft_rings(
        "Faceplate",
        [
            (-0.46, -0.34, 0.25, 0.18, 0.0),
            (-0.54, -0.10, 0.38, 0.22, 0.0),
            (-0.58, 0.16, 0.42, 0.24, 0.0),
            (-0.52, 0.42, 0.37, 0.18, 0.0),
            (-0.38, 0.56, 0.22, 0.10, 0.0),
        ],
        gold,
        segments=28,
        subsurf=2,
    )
    for side in (-1, 1):
        _add_primitive(f"Optic_{side}", "box", cyan, loc=(side * 0.18, -0.68, 0.16), rot_deg=(4, side * -12, side * 14), scale=(0.21, 0.06, 0.055), subsurf=2, bevel=0.006)
        _add_primitive(f"CheekPlate_{side}", "box", titanium, loc=(side * 0.38, -0.32, -0.16), rot_deg=(0, side * 26, side * -14), scale=(0.14, 0.36, 0.18), subsurf=2, bevel=0.015)
        _add_primitive(f"EarDisc_{side}", "cylinder", gold, loc=(side * 0.52, -0.02, 0.02), rot_deg=(0, 90, 0), scale=(0.28, 0.28, 0.09), subsurf=1, bevel=0.012)
    _add_primitive("NeckRing", "torus", titanium, loc=(0.0, 0.02, -0.45), scale=(0.76, 0.88, 0.38), subsurf=2, bevel=0.0)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED ARC REACTOR MK VII ====================

def build_arc_reactor(out_path: str) -> None:
    _reset_scene()
    palladium = _make_mat("Palladium", (0.72, 0.78, 0.86, 1.0), metallic=0.95, roughness=0.16, coat=0.4)
    copper = _make_mat("Copper", (0.85, 0.52, 0.18, 1.0), metallic=0.96, roughness=0.22, coat=0.35)
    dark = _make_mat("ReactorDark", (0.10, 0.12, 0.16, 1.0), metallic=0.86, roughness=0.35)
    cyan = _make_mat("ReactorCore", (0.55, 0.96, 1.0, 1.0), metallic=0.1, roughness=0.04, emission=(0.35, 0.92, 1.0), emission_strength=8.0)

    _add_primitive("OuterFrame", "torus", dark, rot_deg=(90, 0, 0), scale=(1.9, 1.9, 0.55), subsurf=2, bevel=0.0)
    _add_primitive("CopperCoilRing", "torus", copper, rot_deg=(90, 0, 0), scale=(1.56, 1.56, 0.48), subsurf=2, bevel=0.0)
    _add_primitive("PlasmaTorus", "torus", cyan, rot_deg=(90, 0, 0), scale=(1.18, 1.18, 0.38), subsurf=2, bevel=0.0)
    _add_primitive("InnerHeart", "cylinder", cyan, loc=(0.0, 0.0, 0.0), rot_deg=(90, 0, 0), scale=(0.72, 0.72, 0.12), subsurf=2, bevel=0.012)
    _add_primitive("CenterBoss", "torus", palladium, loc=(0.0, -0.06, 0.0), rot_deg=(90, 0, 0), scale=(0.68, 0.68, 0.3), subsurf=2, bevel=0.0)
    for i in range(10):
        ang = i * 36.0
        rad = math.radians(ang)
        _add_primitive(
            f"Clamp_{i}",
            "box",
            palladium,
            loc=(math.cos(rad) * 0.78, -0.03, math.sin(rad) * 0.78),
            rot_deg=(0, -ang, 0),
            scale=(0.34, 0.22, 0.11),
            subsurf=1,
            bevel=0.01,
        )
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED F-22 STEALTH FIGHTER JET ====================

def build_fighter_jet(out_path: str) -> None:
    """Blended lofted chine fuselage F-22 Raptor nose facing glTF +Z (Blender -Y), wings along X."""
    _reset_scene()
    slate = _make_mat("F22_Slate", (0.28, 0.33, 0.40, 1.0), metallic=0.84, roughness=0.28, coat=0.3)
    dark = _make_mat("F22_Carbon", (0.09, 0.11, 0.15, 1.0), metallic=0.86, roughness=0.34)
    canopy_gold = _make_mat("F22_Canopy", (0.85, 0.62, 0.14, 1.0), metallic=0.92, roughness=0.08, coat=0.9, emission=(0.12, 0.08, 0.01), emission_strength=0.3)
    ab_cyan = _make_mat("F22_Afterburner", (0.25, 0.88, 1.0, 1.0), metallic=0.1, roughness=0.08, emission=(0.20, 0.82, 1.0), emission_strength=2.2)

    # Note loft rings run along Y_fwd (nose at -1.45 -> tail at +1.15)
    # _loft_rings puts rings stacked along Z normally, so for Jet along Y we build direct Y-loft in bmesh!
    mesh = bpy.data.meshes.new("F22_Fuselage")
    obj = bpy.data.objects.new("F22_Fuselage", mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    stations = [
        (-1.48, 0.0, 0.02, 0.015),
        (-1.22, -0.01, 0.11, 0.055),
        (-0.85, 0.01, 0.19, 0.11),
        (-0.42, 0.02, 0.28, 0.145),
        (0.05, 0.01, 0.33, 0.15),
        (0.55, 0.0, 0.30, 0.13),
        (0.98, 0.0, 0.25, 0.105),
        (1.18, 0.0, 0.19, 0.08),
    ]
    segs = 24
    r_verts = []
    for y_pos, z_c, rx, rz in stations:
        ring = []
        for s in range(segs):
            a = (s / segs) * math.pi * 2.0
            vx = math.cos(a) * rx
            # Sharpen side stealth chines at cos(a) ~ +-1
            vz = z_c + math.sin(a) * rz * (0.65 + 0.35 * abs(math.sin(a)))
            ring.append(bm.verts.new((vx, y_pos, vz)))
        r_verts.append(ring)
    for i in range(len(r_verts) - 1):
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r_verts[i][s], r_verts[i][sn], r_verts[i + 1][sn], r_verts[i + 1][s]))
    bm.faces.new(list(reversed(r_verts[0])))
    bm.faces.new(r_verts[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    _finish_mesh_obj(obj, slate, subsurf=2)

    # Gold-tinted bubble stealth canopy
    _add_primitive("Canopy", "sphere", canopy_gold, loc=(0.0, -0.58, 0.13), scale=(0.24, 0.72, 0.22), subsurf=2, bevel=0.0)

    # Clipped Diamond Delta Wings + Rear Horizontal Stabilators + Canted Twin Vertical Tail Fins
    for side in (-1, 1):
        w_pts = [(side * 0.24, -0.42), (side * 1.24, 0.38), (side * 1.20, 0.68), (side * 0.26, 0.62)]
        if side < 0:
            w_pts = list(reversed(w_pts))
        _build_extruded_poly(f"Wing_{side}", w_pts, 0.042, slate, loc=(0.0, 0.0, -0.01), bevel=0.012, subsurf=1)

        s_pts = [(side * 0.22, 0.68), (side * 0.76, 0.96), (side * 0.72, 1.18), (side * 0.22, 1.12)]
        if side < 0:
            s_pts = list(reversed(s_pts))
        _build_extruded_poly(f"Stab_{side}", s_pts, 0.032, slate, loc=(0.0, 0.0, -0.01), bevel=0.01, subsurf=1)

        # Canted vertical stealth tail fins built in explicit 3D coords aft at y=+0.56..+1.16, canted outward +-X
        mesh_fin = bpy.data.meshes.new(f"TailFin_{side}")
        obj_fin = bpy.data.objects.new(f"TailFin_{side}", mesh_fin)
        bpy.context.collection.objects.link(obj_fin)
        bmf = bmesh.new()
        r0 = 0.21 * side
        t0 = 0.36 * side
        th = 0.016
        f_ring_in = [
            bmf.verts.new((r0 - th, 0.56, 0.04)),
            bmf.verts.new((r0 - th, 1.08, 0.04)),
            bmf.verts.new((t0 - th, 1.24, 0.44)),
            bmf.verts.new((t0 - th, 0.86, 0.44)),
        ]
        f_ring_out = [
            bmf.verts.new((r0 + th, 0.56, 0.04)),
            bmf.verts.new((r0 + th, 1.08, 0.04)),
            bmf.verts.new((t0 + th, 1.24, 0.44)),
            bmf.verts.new((t0 + th, 0.86, 0.44)),
        ]
        bmf.faces.new(list(reversed(f_ring_in)))
        bmf.faces.new(f_ring_out)
        for fi in range(4):
            fj = (fi + 1) % 4
            bmf.faces.new((f_ring_in[fi], f_ring_in[fj], f_ring_out[fj], f_ring_out[fi]))
        bmesh.ops.recalc_face_normals(bmf, faces=bmf.faces)
        bmf.to_mesh(mesh_fin)
        bmf.free()
        _finish_mesh_obj(obj_fin, dark, subsurf=1, bevel=0.008)
        # Side intake cowlings + twin afterburners
        _add_primitive(f"Intake_{side}", "box", dark, loc=(side * 0.26, -0.42, -0.03), scale=(0.14, 0.46, 0.12), subsurf=2, bevel=0.015)
        _add_primitive(f"Nozzle_{side}", "box", dark, loc=(side * 0.11, 1.16, 0.0), scale=(0.15, 0.24, 0.10), subsurf=2, bevel=0.012)
        _add_primitive(f"Afterburner_{side}", "box", ab_cyan, loc=(side * 0.11, 1.26, 0.0), scale=(0.11, 0.06, 0.07), subsurf=1, bevel=0.006)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED SUPERCAR (LAMBORGHINI AERO SHELL) ====================

def build_sports_car(out_path: str) -> None:
    _reset_scene()
    gold_body = _make_mat("Car_Gold", (0.94, 0.68, 0.08, 1.0), metallic=0.88, roughness=0.14, coat=0.9)
    carbon = _make_mat("Car_Carbon", (0.07, 0.08, 0.11, 1.0), metallic=0.72, roughness=0.32)
    glass = _make_mat("Car_Glass", (0.10, 0.24, 0.34, 1.0), metallic=0.25, roughness=0.04, coat=1.0)
    rim_gold = _make_mat("Car_Rim", (0.95, 0.78, 0.25, 1.0), metallic=0.96, roughness=0.16)
    drl = _make_mat("Car_DRL", (0.75, 0.94, 1.0, 1.0), metallic=0.1, roughness=0.08, emission=(0.55, 0.88, 1.0), emission_strength=1.8)
    tail_red = _make_mat("Car_Tail", (1.0, 0.12, 0.12, 1.0), metallic=0.1, roughness=0.08, emission=(1.0, 0.08, 0.08), emission_strength=2.0)

    # Low sleek aero supercar profile pointing toward -Y nose (extruded along X)
    prof = [
        (-1.38, -0.06),
        (-1.42, 0.06),
        (-0.92, 0.18),
        (-0.35, 0.38),
        (0.28, 0.42),
        (0.95, 0.28),
        (1.36, 0.22),
        (1.32, -0.04),
    ]
    _build_extruded_poly("Car_Monocoque", prof, 1.08, gold_body, loc=(0.0, 0.0, 0.06), rot_deg=(90, 0, 90), bevel=0.045, subsurf=2)
    _add_primitive("Car_Canopy", "sphere", glass, loc=(0.0, -0.02, 0.32), scale=(0.86, 1.16, 0.36), subsurf=2, bevel=0.0)
    _add_primitive("FrontSplitter", "box", carbon, loc=(0.0, -1.36, -0.02), scale=(1.12, 0.24, 0.04), subsurf=1, bevel=0.01)
    _add_primitive("RearDiffuser", "box", carbon, loc=(0.0, 1.32, 0.02), scale=(1.08, 0.2, 0.12), subsurf=1, bevel=0.012)
    _add_primitive("GTWing", "box", carbon, loc=(0.0, 1.24, 0.44), scale=(1.18, 0.24, 0.035), subsurf=2, bevel=0.008)
    for sx in (-0.38, 0.38):
        _add_primitive(f"WingStrut_{sx}", "box", carbon, loc=(sx, 1.22, 0.33), scale=(0.04, 0.12, 0.20), subsurf=1, bevel=0.005)
        _add_primitive(f"Headlight_{sx}", "box", drl, loc=(sx * 1.15, -1.36, 0.12), scale=(0.20, 0.08, 0.045), subsurf=1, bevel=0.005)
    _add_primitive("TailBar", "box", tail_red, loc=(0.0, 1.35, 0.22), scale=(0.94, 0.045, 0.04), subsurf=1, bevel=0.005)

    for i, (wx, wy) in enumerate([(-0.56, -0.84), (0.56, -0.84), (-0.56, 0.84), (0.56, 0.84)]):
        _add_primitive(f"Tire_{i}", "cylinder", carbon, loc=(wx, wy, -0.08), rot_deg=(0, 90, 0), scale=(0.46, 0.46, 0.20), subsurf=2, bevel=0.025)
        _add_primitive(f"Rim_{i}", "cylinder", rim_gold, loc=(wx, wy, -0.08), rot_deg=(0, 90, 0), scale=(0.30, 0.30, 0.22), subsurf=1, bevel=0.012)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED HEAVY ROCKET ====================

def build_rocket(out_path: str) -> None:
    _reset_scene()
    hull = _make_mat("Rkt_Hull", (0.86, 0.89, 0.94, 1.0), metallic=0.72, roughness=0.22, coat=0.45)
    dark = _make_mat("Rkt_Dark", (0.10, 0.12, 0.16, 1.0), metallic=0.85, roughness=0.35)
    gold = _make_mat("Rkt_Gold", (0.94, 0.72, 0.16, 1.0), metallic=0.95, roughness=0.18)
    plume = _make_mat("Rkt_Plume", (1.0, 0.58, 0.08, 1.0), metallic=0.0, roughness=0.2, emission=(1.0, 0.52, 0.06), emission_strength=7.5)

    _loft_rings(
        "Rocket_Body",
        [
            (0.0, -0.85, 0.26, 0.26, 0.0),
            (0.0, -0.20, 0.28, 0.28, 0.0),
            (0.0, 0.55, 0.28, 0.28, 0.0),
            (0.0, 0.82, 0.27, 0.27, 0.0),
            (0.0, 1.10, 0.18, 0.18, 0.0),
            (0.0, 1.28, 0.05, 0.05, 0.0),
        ],
        hull,
        segments=28,
        subsurf=2,
    )
    _add_primitive("Interstage", "cylinder", dark, loc=(0.0, 0.0, 0.42), scale=(0.58, 0.58, 0.18), subsurf=1, bevel=0.008)
    _add_primitive("GoldCapBand", "torus", gold, loc=(0.0, 0.0, 0.72), scale=(0.56, 0.56, 0.14), subsurf=1, bevel=0.0)
    _add_primitive("BellNozzle", "cone", dark, loc=(0.0, 0.0, -0.98), scale=(0.40, 0.40, 0.28), subsurf=2, bevel=0.008)
    _add_primitive("ThrustPlume", "cone", plume, loc=(0.0, 0.0, -1.26), rot_deg=(180, 0, 0), scale=(0.30, 0.30, 0.52), subsurf=2, bevel=0.0)
    for i in range(4):
        ang = i * 90.0
        rad = math.radians(ang)
        cx, cy = math.cos(rad) * 0.34, math.sin(rad) * 0.34
        _add_primitive(f"GridFin_{i}", "box", dark, loc=(cx, cy, 0.46), rot_deg=(0, 12, ang), scale=(0.20, 0.15, 0.025), subsurf=1, bevel=0.005)
        lx, ly = math.cos(rad) * 0.33, math.sin(rad) * 0.33
        _add_primitive(f"Leg_{i}", "box", dark, loc=(lx, ly, -0.84), rot_deg=(0, -48, ang), scale=(0.42, 0.075, 0.055), subsurf=2, bevel=0.008)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED DRONE & PLANET ====================

def build_drone(out_path: str) -> None:
    _reset_scene()
    body = _make_mat("Dr_Body", (0.13, 0.16, 0.21, 1.0), metallic=0.88, roughness=0.25)
    gold = _make_mat("Dr_Gold", (0.94, 0.72, 0.14, 1.0), metallic=0.95, roughness=0.2)
    cyan = _make_mat("Dr_Cyan", (0.1, 0.92, 1.0, 1.0), metallic=0.2, roughness=0.05, emission=(0.08, 0.85, 1.0), emission_strength=6.0)

    _add_primitive("Pod", "sphere", body, scale=(0.68, 0.94, 0.32), subsurf=2, bevel=0.0)
    _add_primitive("GimbalLens", "cylinder", cyan, loc=(0.0, -0.46, -0.05), rot_deg=(90, 0, 0), scale=(0.20, 0.20, 0.12), subsurf=1, bevel=0.008)
    for i, ang in enumerate([45, 135, 225, 315]):
        r = math.radians(ang)
        mx, my = math.cos(r) * 0.82, math.sin(r) * 0.82
        _add_primitive(f"Arm_{i}", "box", gold, loc=(mx * 0.5, my * 0.5, 0.03), rot_deg=(0, 0, ang), scale=(0.88, 0.07, 0.05), subsurf=2, bevel=0.008)
        _add_primitive(f"Motor_{i}", "cylinder", body, loc=(mx, my, 0.06), scale=(0.16, 0.16, 0.14), subsurf=1, bevel=0.006)
        _add_primitive(f"Shroud_{i}", "torus", cyan, loc=(mx, my, 0.10), scale=(0.68, 0.68, 0.18), subsurf=2, bevel=0.0)
        _add_primitive(f"Blade_{i}", "box", gold, loc=(mx, my, 0.11), rot_deg=(0, 0, ang + 25), scale=(0.54, 0.045, 0.014), subsurf=1, bevel=0.002)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


def build_planet(out_path: str) -> None:
    _reset_scene()
    amber = _make_mat("Pl_Globe", (0.94, 0.56, 0.12, 1.0), metallic=0.35, roughness=0.45, emission=(0.45, 0.22, 0.02), emission_strength=0.6)
    ring_gold = _make_mat("Pl_RingG", (0.96, 0.78, 0.28, 1.0), metallic=0.85, roughness=0.22, emission=(0.55, 0.40, 0.08), emission_strength=0.8)
    ring_cyan = _make_mat("Pl_RingC", (0.15, 0.90, 1.0, 1.0), metallic=0.75, roughness=0.18, emission=(0.08, 0.75, 0.95), emission_strength=1.2)
    moon = _make_mat("Pl_Moon", (0.82, 0.86, 0.92, 1.0), metallic=0.2, roughness=0.6)

    _add_primitive("Globe", "sphere", amber, scale=(1.36, 1.36, 1.36), subsurf=2, bevel=0.0)
    _add_primitive("RingInner", "torus", ring_gold, rot_deg=(24, 18, 0), scale=(2.15, 2.15, 0.28), subsurf=2, bevel=0.0)
    _add_primitive("RingOuter", "torus", ring_cyan, rot_deg=(24, 18, 0), scale=(2.68, 2.68, 0.20), subsurf=2, bevel=0.0)
    _add_primitive("Moon1", "sphere", moon, loc=(1.12, 0.35, 0.42), scale=(0.24, 0.24, 0.24), subsurf=1, bevel=0.0)
    _add_primitive("Moon2", "sphere", ring_gold, loc=(-1.24, -0.32, -0.26), scale=(0.16, 0.16, 0.16), subsurf=1, bevel=0.0)
    # Dorsal Nano Flight Stabilizer Wings on Upper Back (+Y side in Blender coords, subtle outward flare)
    for side in (-1, 1):
        _build_extruded_poly(
            f"BackFin_{side}",
            [(0.0, 0.0), (0.28, 0.14), (0.24, 0.36), (0.04, 0.24)],
            0.024,
            crimson,
            loc=(side * 0.08, 0.14, 0.42),
            rot_deg=(78, side * -18, 0),
            bevel=0.008,
            subsurf=1,
        )
        _add_primitive(
            f"BackThruster_{side}",
            "cylinder",
            arc_cyan,
            loc=(side * 0.09, 0.145, 0.44),
            rot_deg=(70, 0, 0),
            scale=(0.055, 0.055, 0.04),
            subsurf=1,
            bevel=0.004,
        )

    _normalize_and_export(out_path)


# ==================== SCULPTED HULKBUSTER MK 44 EXO-ARMOR ====================

def build_hulkbuster(out_path: str) -> None:
    """Heavy Hulkbuster Mk 44 armor with massive domed pauldrons, triple chest reactors & hydraulic limbs."""
    _reset_scene()
    crimson = _make_mat("HB_Crimson", (0.56, 0.03, 0.03, 1.0), metallic=0.92, roughness=0.20, coat=0.7)
    gold = _make_mat("HB_Gold", (0.88, 0.62, 0.14, 1.0), metallic=0.95, roughness=0.22, coat=0.5)
    steel = _make_mat("HB_Steel", (0.16, 0.18, 0.22, 1.0), metallic=0.88, roughness=0.32)
    cyan = _make_mat("HB_Arc", (0.42, 0.94, 1.0, 1.0), metallic=0.1, roughness=0.06, emission=(0.25, 0.88, 1.0), emission_strength=2.0)

    # Massive barrel chest core
    _loft_rings(
        "HB_Torso",
        [
            (0.0, -0.05, 0.26, 0.20, 0.0),
            (-0.02, 0.16, 0.29, 0.22, 0.0),
            (-0.04, 0.36, 0.37, 0.26, 0.0),
            (-0.03, 0.56, 0.42, 0.28, 0.0),
            (0.02, 0.68, 0.28, 0.22, 0.0),
        ],
        crimson,
        segments=28,
        subsurf=2,
    )
    # Domed recessed Hulkbuster helmet cowl
    _add_primitive("HB_CowlDome", "sphere", crimson, loc=(0.0, -0.05, 0.72), scale=(0.40, 0.42, 0.32), subsurf=2, bevel=0.0)
    _add_primitive("HB_FaceMask", "sphere", gold, loc=(0.0, -0.18, 0.70), scale=(0.22, 0.14, 0.20), subsurf=2, bevel=0.0)
    for side in (-1, 1):
        _add_primitive(f"HB_Visor_{side}", "box", cyan, loc=(side * 0.045, -0.25, 0.73), rot_deg=(0, side * -12, 0), scale=(0.055, 0.02, 0.018), subsurf=1, bevel=0.002)

    # Main Chest Arc Reactor + Twin Auxiliary Thruster Nodes
    _add_primitive("HB_MainArcRing", "torus", gold, loc=(0.0, -0.29, 0.46), rot_deg=(88, 0, 0), scale=(0.18, 0.18, 0.10), subsurf=2, bevel=0.0)
    _add_primitive("HB_MainArcCore", "cylinder", cyan, loc=(0.0, -0.30, 0.46), rot_deg=(88, 0, 0), scale=(0.11, 0.11, 0.03), subsurf=1, bevel=0.005)
    for side in (-1, 1):
        _add_primitive(f"HB_SideNode_{side}", "cylinder", cyan, loc=(side * 0.19, -0.23, 0.52), rot_deg=(82, side * 20, 0), scale=(0.065, 0.065, 0.03), subsurf=1, bevel=0.004)
        # Giant Layered Shoulder Domes
        _add_primitive(f"HB_ShoulderDome_{side}", "sphere", crimson, loc=(side * 0.48, -0.02, 0.56), scale=(0.36, 0.38, 0.36), subsurf=2, bevel=0.0)
        _add_primitive(f"HB_ShoulderGold_{side}", "box", gold, loc=(side * 0.52, -0.04, 0.65), rot_deg=(0, side * 24, 0), scale=(0.24, 0.28, 0.10), subsurf=2, bevel=0.015)
        # Heavy Hydraulic Bicep + Oversized Forearm Cannon Gauntlet
        _add_primitive(f"HB_Bicep_{side}", "cylinder", gold, loc=(side * 0.54, 0.0, 0.32), scale=(0.22, 0.24, 0.28), subsurf=2, bevel=0.015)
        _add_primitive(f"HB_Elbow_{side}", "sphere", steel, loc=(side * 0.56, 0.01, 0.16), scale=(0.20, 0.20, 0.18), subsurf=1, bevel=0.0)
        _add_primitive(f"HB_Forearm_{side}", "box", crimson, loc=(side * 0.59, -0.08, -0.04), rot_deg=(12, 0, 0), scale=(0.24, 0.26, 0.34), subsurf=2, bevel=0.025)
        _add_primitive(f"HB_Knuckle_{side}", "box", gold, loc=(side * 0.59, -0.14, -0.22), rot_deg=(12, 0, 0), scale=(0.18, 0.20, 0.14), subsurf=2, bevel=0.018)
        _add_primitive(f"HB_Repulsor_{side}", "cylinder", cyan, loc=(side * 0.52, -0.14, -0.24), rot_deg=(0, 90, 0), scale=(0.08, 0.08, 0.02), subsurf=1, bevel=0.004)
        # Heavy Armored Thighs, Piston Knees, Thick Shins, Stomper Boots
        _add_primitive(f"HB_Thigh_{side}", "box", gold, loc=(side * 0.21, -0.02, -0.32), scale=(0.24, 0.28, 0.38), subsurf=2, bevel=0.024)
        _add_primitive(f"HB_KneeCowl_{side}", "box", crimson, loc=(side * 0.22, -0.14, -0.52), rot_deg=(-12, 0, 0), scale=(0.20, 0.12, 0.20), subsurf=2, bevel=0.02)
        _add_primitive(f"HB_Shin_{side}", "box", crimson, loc=(side * 0.23, 0.01, -0.74), scale=(0.26, 0.30, 0.38), subsurf=2, bevel=0.025)
        _add_primitive(f"HB_ShinThruster_{side}", "cylinder", steel, loc=(side * 0.28, 0.12, -0.72), scale=(0.12, 0.12, 0.24), subsurf=1, bevel=0.01)
        _add_primitive(f"HB_Boot_{side}", "box", gold, loc=(side * 0.24, -0.06, -0.96), scale=(0.28, 0.42, 0.16), subsurf=2, bevel=0.024)
    _add_primitive("HB_Pelvis", "box", gold, loc=(0.0, -0.02, -0.10), scale=(0.48, 0.34, 0.18), subsurf=2, bevel=0.02)
    _normalize_and_export(out_path)


# ==================== SCULPTED QUANTUM MOBIUS CORE & MJOLNIR ====================

def build_quantum_core(out_path: str) -> None:
    """Nested Stark Quantum Gyroscope + Time-Heist Mobius Containment Core."""
    _reset_scene()
    gold = _make_mat("QC_Gold", (0.94, 0.72, 0.16, 1.0), metallic=0.96, roughness=0.16, coat=0.5)
    titanium = _make_mat("QC_Tit", (0.20, 0.24, 0.30, 1.0), metallic=0.90, roughness=0.28)
    cyan = _make_mat("QC_Cyan", (0.35, 0.94, 1.0, 1.0), metallic=0.1, roughness=0.05, emission=(0.25, 0.90, 1.0), emission_strength=2.4)
    amber = _make_mat("QC_Amber", (1.0, 0.56, 0.08, 1.0), metallic=0.2, roughness=0.1, emission=(1.0, 0.5, 0.05), emission_strength=2.2)

    _add_primitive("QuantumCrystal", "sphere", cyan, scale=(0.56, 0.56, 0.56), subsurf=1, bevel=0.0)
    _add_primitive("InnerCage", "torus", amber, rot_deg=(35, 25, 0), scale=(1.05, 1.05, 0.35), subsurf=2, bevel=0.0)
    _add_primitive("MidGimbal", "torus", gold, rot_deg=(-52, 40, 18), scale=(1.46, 1.46, 0.36), subsurf=2, bevel=0.0)
    _add_primitive("OuterGimbal", "torus", titanium, rot_deg=(78, -28, 12), scale=(1.88, 1.88, 0.42), subsurf=2, bevel=0.0)
    for i in range(6):
        ang = i * 60.0
        rad = math.radians(ang)
        _add_primitive(
            f"StabilizerNode_{i}",
            "box",
            gold,
            loc=(math.cos(rad) * 1.05, math.sin(rad) * 1.05, 0.0),
            rot_deg=(0, 0, ang),
            scale=(0.22, 0.10, 0.14),
            subsurf=2,
            bevel=0.01,
        )
    _normalize_and_export(out_path)


def build_mjolnir(out_path: str) -> None:
    """High-poly beveled Uru metal Mjolnir hammer with inlaid Odin-rune glowing seam."""
    _reset_scene()
    uru = _make_mat("Mj_Uru", (0.64, 0.70, 0.78, 1.0), metallic=0.96, roughness=0.20, coat=0.45)
    leather = _make_mat("Mj_Leather", (0.28, 0.16, 0.09, 1.0), metallic=0.1, roughness=0.65)
    gold = _make_mat("Mj_Gold", (0.94, 0.72, 0.16, 1.0), metallic=0.96, roughness=0.18)
    rune = _make_mat("Mj_Rune", (0.35, 0.94, 1.0, 1.0), metallic=0.1, roughness=0.08, emission=(0.25, 0.9, 1.0), emission_strength=2.1)

    _add_primitive("HammerHead", "box", uru, loc=(0.0, 0.0, 0.70), scale=(1.18, 0.66, 0.68), subsurf=1, bevel=0.045)
    _add_primitive("RuneBand", "box", rune, loc=(0.0, 0.0, 0.70), scale=(1.21, 0.50, 0.52), subsurf=1, bevel=0.025)
    _add_primitive("Shaft", "cylinder", leather, loc=(0.0, 0.0, -0.22), scale=(0.16, 0.16, 1.32), subsurf=2, bevel=0.01)
    for i in range(6):
        _add_primitive(f"GripRing_{i}", "torus", gold, loc=(0.0, 0.0, -0.64 + i * 0.14), scale=(0.19, 0.19, 0.08), subsurf=1, bevel=0.0)
    _add_primitive("Pommel", "cylinder", gold, loc=(0.0, 0.0, -0.92), scale=(0.24, 0.24, 0.16), subsurf=2, bevel=0.015)
    _normalize_and_export(out_path)


PRESET_BUILDERS = {
    "iron_man_mark_85.glb": build_iron_man_mark_85,
    "hulkbuster.glb": build_hulkbuster,
    "iron_man_helmet.glb": build_iron_man_helmet,
    "arc_reactor_mk_vii.glb": build_arc_reactor,
    "quantum_core.glb": build_quantum_core,
    "mjolnir_hammer.glb": build_mjolnir,
    "fighter_jet.glb": build_fighter_jet,
    "sports_car.glb": build_sports_car,
    "rocket.glb": build_rocket,
    "drone.glb": build_drone,
    "planet.glb": build_planet,
}


def main() -> None:
    os.makedirs(MODEL_DIR, exist_ok=True)
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else ["--all"]
    if "--all" in args:
        for fname, fn in PRESET_BUILDERS.items():
            out = os.path.join(MODEL_DIR, fname)
            fn(out)
            print("BLENDER_EXPORTED:", fname, os.path.getsize(out))
    elif "--single" in args:
        idx = args.index("--single")
        key = args[idx + 1]
        if key in PRESET_BUILDERS:
            out = os.path.join(MODEL_DIR, key)
            PRESET_BUILDERS[key](out)
            print("BLENDER_EXPORTED:", key, os.path.getsize(out))


if __name__ == "__main__":
    main()
