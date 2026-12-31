# -*- coding: utf-8 -*-
"""Railing run: level, stair, or ramp posts and handrail.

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

RAIL_TYPES = ("level", "stair", "ramp")
DEFAULT_TYPE = "level"
LENGTH_MM = 3000.0
HEIGHT_MM = 1100.0
POST_SPACING_MM = 1200.0
POST_MM = 40.0
RAIL_MM = 40.0
STAIR_RISE_MM = 170.0
STAIR_TREAD_MM = 290.0
RAMP_RISE_MM = 400.0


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


def post_count(length, spacing):
    if length <= 0.0 or spacing <= 0.0:
        return 2
    count = int(math.ceil(length / spacing)) + 1
    if count < 2:
        return 2
    return count


def end_rise(rail_type, length, stair_rise, stair_tread, ramp_rise):
    if rail_type == "level":
        return 0.0
    if rail_type == "ramp":
        return ramp_rise
    treads = max(1, int(round(length / stair_tread)))
    return treads * stair_rise


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def layout_railing(rail_type, length, height, spacing, post, rail, stair_rise, stair_tread, ramp_rise):
    n = post_count(length, spacing)
    rise = end_rise(rail_type, length, stair_rise, stair_tread, ramp_rise)
    cylinders = []
    boxes = []
    rail_pts = []
    for i in range(n):
        t = float(i) / float(n - 1)
        x = length * t
        z = rise * t
        cylinders.append((x, 0.0, z, z + height, 0.5 * post))
        rail_pts.append((x, 0.0, z + height))
    meshes = []
    if rail_type == "level":
        boxes.append(_box(0.0, -0.5 * rail, height - 0.5 * rail, length, 0.5 * rail, height + 0.5 * rail))
    else:
        meshes.append({
            "verts": [
                (0.0, -0.5 * rail, height - 0.5 * rail),
                (length, -0.5 * rail, rise + height - 0.5 * rail),
                (length, 0.5 * rail, rise + height - 0.5 * rail),
                (0.0, 0.5 * rail, height - 0.5 * rail),
                (0.0, -0.5 * rail, height + 0.5 * rail),
                (length, -0.5 * rail, rise + height + 0.5 * rail),
                (length, 0.5 * rail, rise + height + 0.5 * rail),
                (0.0, 0.5 * rail, height + 0.5 * rail),
            ],
            "faces": [
                [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
                [3, 2, 6, 7], [0, 3, 7, 4], [1, 5, 6, 2],
            ],
        })
    curves = [rail_pts, [(0.0, 0.0, 0.0), (length, 0.0, rise)]]
    return {
        "cylinders": cylinders,
        "boxes": boxes,
        "meshes": meshes,
        "curves": curves,
        "post_count": n,
        "end_rise": rise,
    }


def _self_check_railing_run():
    assert resolve_type(None, RAIL_TYPES, DEFAULT_TYPE) == "level"
    assert resolve_type("Stair", RAIL_TYPES, DEFAULT_TYPE) == "stair"
    assert post_count(3000.0, 1200.0) == 4
    assert end_rise("level", 3000.0, 170.0, 290.0, 400.0) == 0.0
    assert abs(end_rise("ramp", 3000.0, 170.0, 290.0, 400.0) - 400.0) < 1e-9
    layout = layout_railing(
        "level", LENGTH_MM, HEIGHT_MM, POST_SPACING_MM, POST_MM, RAIL_MM,
        STAIR_RISE_MM, STAIR_TREAD_MM, RAMP_RISE_MM,
    )
    assert layout["post_count"] == 4
    assert layout["end_rise"] == 0.0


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

    def add_box(box, origin, rotation_deg, flip, layer):
        x0, y0, z0, x1, y1, z1 = box
        corners = [
            world_pt(origin, x0, y0, z0, rotation_deg, flip),
            world_pt(origin, x1, y0, z0, rotation_deg, flip),
            world_pt(origin, x1, y1, z0, rotation_deg, flip),
            world_pt(origin, x0, y1, z0, rotation_deg, flip),
            world_pt(origin, x0, y0, z1, rotation_deg, flip),
            world_pt(origin, x1, y0, z1, rotation_deg, flip),
            world_pt(origin, x1, y1, z1, rotation_deg, flip),
            world_pt(origin, x0, y1, z1, rotation_deg, flip),
        ]
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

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
        origin = rs.GetPoint("Start of railing run")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(RAIL_TYPES))
        if raw_type is None:
            return
        rail_type = resolve_type(raw_type, RAIL_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        length = rs.GetReal("Length", LENGTH_MM * unit_scale)
        if length is None or length <= 0.0:
            return
        height = rs.GetReal("Height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        spacing = rs.GetReal("Post spacing", POST_SPACING_MM * unit_scale)
        if spacing is None or spacing <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip railing?", True)
        if flip is None:
            return
        layout = layout_railing(
            rail_type, length, height, spacing,
            POST_MM * unit_scale, RAIL_MM * unit_scale,
            STAIR_RISE_MM * unit_scale, STAIR_TREAD_MM * unit_scale, RAMP_RISE_MM * unit_scale,
        )
        layer_solid = "Railing_Run"
        layer_plan = "Railing_Run_Plan"
        ensure_layer(layer_solid)
        ensure_layer(layer_plan)
        rs.EnableRedraw(False)
        try:
            for box in layout["boxes"]:
                add_box(box, origin, rotation, flip, layer_solid)
            for mesh in layout["meshes"]:
                add_mesh(mesh, origin, rotation, flip, layer_solid)
            for cyl in layout["cylinders"]:
                add_cyl(cyl, origin, rotation, flip, layer_solid)
            for curve in layout["curves"]:
                add_curve(curve, origin, rotation, flip, layer_plan)
        finally:
            rs.EnableRedraw(True)
        print(
            "Railing ({0}): {1} posts, end rise {2:.1f}".format(
                rail_type, layout["post_count"], layout["end_rise"]
            )
        )


def main():
    _self_check_railing_run()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
