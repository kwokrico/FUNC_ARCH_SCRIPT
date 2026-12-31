# -*- coding: utf-8 -*-
"""Spiral, helical, and winder stair family.

Rhino 7 Python Editor (IronPython 2.7). Inserts at the start of the run.
Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

STAIR_TYPES = (
    "spiral_open_tread",
    "spiral_solid_return",
    "spiral_open_sweep",
    "spiral_three_quarter",
    "helical_shallow_arc",
    "helical_half_turn",
    "helical_wide_return",
    "helical_three_quarter",
    "quarter_turn_three_winders",
    "quarter_turn_four_winders",
    "half_turn_six_winders",
    "offset_eight_winders",
)
DEFAULT_TYPE = "spiral_open_tread"
RISE_MM = 170.0
TREAD_MM = 250.0
RADIUS_MM = 900.0
FLOOR_TO_FLOOR_MM = 3060.0
INNER_MM = 80.0
WAIST_MM = 50.0
WELL_MM = 200.0


def resolve_type(raw, types, default):
    types = tuple(types)
    if raw is None:
        return default
    text = str(raw).strip()
    if text == "":
        return default
    try:
        idx = int(text)
        if idx >= 1 and idx <= len(types):
            return types[idx - 1]
    except (TypeError, ValueError):
        pass
    token = text.lower().replace(" ", "_").replace("-", "_")
    if token in types:
        return token
    print("Unknown type {0}. Allowed: {1}".format(raw, ", ".join(types)))
    return default


def riser_count(floor_to_floor, rise):
    if floor_to_floor <= 0.0 or rise <= 0.0:
        return 1
    count = int(round(floor_to_floor / rise))
    if count < 1:
        return 1
    return count


def floor_to_floor_mm(risers, rise):
    return risers * rise


def sweep_deg(stair_type):
    table = {
        "spiral_open_tread": 360.0,
        "spiral_solid_return": 360.0,
        "spiral_open_sweep": 360.0,
        "spiral_three_quarter": 270.0,
        "helical_shallow_arc": 90.0,
        "helical_half_turn": 180.0,
        "helical_wide_return": 180.0,
        "helical_three_quarter": 270.0,
        "quarter_turn_three_winders": 90.0,
        "quarter_turn_four_winders": 90.0,
        "half_turn_six_winders": 180.0,
        "offset_eight_winders": 180.0,
    }
    return table.get(stair_type, 360.0)


def radius_scale(stair_type):
    if stair_type == "helical_wide_return":
        return 1.25
    if stair_type == "offset_eight_winders":
        return 1.1
    return 1.0


def _sector_mesh(cx, cy, r0, r1, a0, a1, z, thick, solid):
    steps = 4
    verts = []
    faces = []
    z0 = z - thick if solid else z - thick
    z1 = z
    for i in range(steps + 1):
        t = float(i) / float(steps)
        ang = a0 + (a1 - a0) * t
        ca = math.cos(ang)
        sa = math.sin(ang)
        verts.append((cx + r0 * ca, cy + r0 * sa, z1))
        verts.append((cx + r1 * ca, cy + r1 * sa, z1))
        verts.append((cx + r0 * ca, cy + r0 * sa, z0))
        verts.append((cx + r1 * ca, cy + r1 * sa, z0))
    for i in range(steps):
        b = i * 4
        n = b + 4
        faces.append([b, n, n + 1, b + 1])
        faces.append([b + 2, b + 3, n + 3, n + 2])
        faces.append([b, b + 2, n + 2, n])
        faces.append([b + 1, n + 1, n + 3, b + 3])
    faces.append([0, 1, 3, 2])
    last = steps * 4
    faces.append([last, last + 2, last + 3, last + 1])
    return {"verts": verts, "faces": faces}


def layout_spiral_stair(stair_type, rise, tread, radius, floor_to_floor, inner, waist):
    risers = riser_count(floor_to_floor, rise)
    actual_rise = floor_to_floor / float(risers)
    sweep = math.radians(sweep_deg(stair_type))
    rad = radius * radius_scale(stair_type)
    solid = stair_type == "spiral_solid_return"
    meshes = []
    curves = []
    cx = rad
    cy = 0.0
    start = math.pi
    step = sweep / float(risers)
    plan = []
    for i in range(risers):
        a0 = start + step * i
        a1 = a0 + step
        z = (i + 1) * actual_rise
        meshes.append(_sector_mesh(cx, cy, inner, rad, a0, a1, z, waist, solid))
        mid = 0.5 * (a0 + a1)
        plan.append((cx + rad * math.cos(mid), cy + rad * math.sin(mid), 0.0))
    if plan:
        curves.append(plan)
    post_h = floor_to_floor
    cylinders = [(cx, cy, 0.0, post_h, inner)]
    return {
        "meshes": meshes,
        "cylinders": cylinders,
        "curves": curves,
        "riser_count": risers,
        "floor_to_floor": floor_to_floor_mm(risers, actual_rise),
        "sweep_deg": sweep_deg(stair_type),
    }


def _self_check_spiral_stair():
    assert resolve_type(None, STAIR_TYPES, DEFAULT_TYPE) == "spiral_open_tread"
    assert resolve_type("Helical Half Turn", STAIR_TYPES, DEFAULT_TYPE) == "helical_half_turn"
    assert riser_count(3060.0, 170.0) == 18
    assert floor_to_floor_mm(18, 170.0) == 3060.0
    assert sweep_deg("spiral_three_quarter") == 270.0
    assert sweep_deg("quarter_turn_three_winders") == 90.0
    layout = layout_spiral_stair(
        "spiral_open_tread", 170.0, 250.0, 900.0, 3060.0, 80.0, 50.0
    )
    assert layout["riser_count"] == 18
    assert abs(layout["floor_to_floor"] - 3060.0) < 1e-9
    assert len(layout["meshes"]) == 18


if HAS_RHINO:

    def ensure_layer(name):
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def world_pt(origin, x, y, z, rotation_deg, flip):
        if flip:
            y = -y
        rad = math.radians(rotation_deg)
        c = math.cos(rad)
        s = math.sin(rad)
        return (
            origin[0] + x * c - y * s,
            origin[1] + x * s + y * c,
            origin[2] + z,
        )

    def add_mesh(mesh, origin, rotation_deg, flip, layer):
        verts = [world_pt(origin, v[0], v[1], v[2], rotation_deg, flip) for v in mesh["verts"]]
        obj_id = rs.AddMesh(verts, mesh["faces"])
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def add_cyl(cyl, origin, rotation_deg, flip, layer):
        x, y, z0, z1, radius = cyl
        start = world_pt(origin, x, y, z0, rotation_deg, flip)
        base = rs.MovePlane(rs.WorldXYPlane(), start)
        obj_id = rs.AddCylinder(base, z1 - z0, radius)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def add_curve(points, origin, rotation_deg, flip, layer):
        if len(points) < 2:
            return None
        world = [world_pt(origin, p[0], p[1], p[2], rotation_deg, flip) for p in points]
        obj_id = rs.AddPolyline(world)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def prompt_yes(message, default_no=True):
        default = "No" if default_no else "Yes"
        choice = rs.GetString(message, default, ["Yes", "No"])
        if choice is None:
            return None
        return choice.strip().lower() in ("yes", "y")

    def generate():
        origin = rs.GetPoint("Start of stair run")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(STAIR_TYPES))
        if raw_type is None:
            return
        stair_type = resolve_type(raw_type, STAIR_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        rise = rs.GetReal("Riser height", RISE_MM * unit_scale)
        if rise is None or rise <= 0.0:
            return
        tread = rs.GetReal("Tread going", TREAD_MM * unit_scale)
        if tread is None or tread <= 0.0:
            return
        radius = rs.GetReal("Radius", RADIUS_MM * unit_scale)
        if radius is None or radius <= 0.0:
            return
        floor_to_floor = rs.GetReal("Floor to floor", FLOOR_TO_FLOOR_MM * unit_scale)
        if floor_to_floor is None or floor_to_floor <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip stair?", True)
        if flip is None:
            return
        inner = max(INNER_MM * unit_scale, radius * 0.08)
        layout = layout_spiral_stair(
            stair_type, rise, tread, radius, floor_to_floor, inner, WAIST_MM * unit_scale
        )
        layer_solid = "Stair_Spiral"
        layer_plan = "Stair_Spiral_Plan"
        ensure_layer(layer_solid)
        ensure_layer(layer_plan)
        rs.EnableRedraw(False)
        try:
            for mesh in layout["meshes"]:
                add_mesh(mesh, origin, rotation, flip, layer_solid)
            for cyl in layout["cylinders"]:
                add_cyl(cyl, origin, rotation, flip, layer_solid)
            for curve in layout["curves"]:
                add_curve(curve, origin, rotation, flip, layer_plan)
        finally:
            rs.EnableRedraw(True)
        print(
            "Spiral stair ({0}): {1} risers, floor-to-floor {2:.1f}".format(
                stair_type, layout["riser_count"], layout["floor_to_floor"]
            )
        )


def main():
    _self_check_spiral_stair()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
