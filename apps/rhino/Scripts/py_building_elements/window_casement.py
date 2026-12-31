# -*- coding: utf-8 -*-
"""Casement window with swinging leaves in plan.

Rhino 7 Python Editor (IronPython 2.7). Inserts on the wall centreline.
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

WIDTH_MM = 1200.0
HEIGHT_MM = 1500.0
WALL_THICK_MM = 200.0
LEAF_COUNT = 2
FRAME_MM = 50.0
GLASS_MM = 8.0
SILL_MM = 900.0
SWING_DEG = 90.0


def resolve_leaf_count(count):
    if count is None or int(count) <= 0:
        return LEAF_COUNT
    value = int(count)
    if value < 1:
        return 1
    if value > 3:
        return 3
    return value


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _arc_xy(cx, cy, radius, start_deg, end_deg, steps=12):
    pts = []
    span = end_deg - start_deg
    for i in range(steps + 1):
        ang = math.radians(start_deg + span * float(i) / float(steps))
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang), 0.0))
    return pts


def layout_casement_window(width, height, wall, leaf_count, frame, glass, sill, swing_deg):
    z0 = sill
    z1 = sill + height
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    boxes = [
        _box(0.0, y0, z0, frame, y1, z1),
        _box(width - frame, y0, z0, width, y1, z1),
        _box(0.0, y0, z0, width, y1, z0 + frame),
        _box(0.0, y0, z1 - frame, width, y1, z1),
    ]
    inner = width - 2.0 * frame
    leaf_w = inner / float(leaf_count)
    curves = [[(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)]]
    for i in range(leaf_count):
        x0 = frame + i * leaf_w
        x1 = x0 + leaf_w
        boxes.append(_box(x0, -0.5 * glass, z0 + frame, x1, 0.5 * glass, z1 - frame))
        hinge = x0 if i % 2 == 0 else x1
        curves.append([(hinge, y1, 0.0), (hinge, y1 + leaf_w, 0.0)])
        if i % 2 == 0:
            curves.append(_arc_xy(hinge, y1, leaf_w, 0.0, swing_deg))
        else:
            curves.append(_arc_xy(hinge, y1, leaf_w, 90.0, 90.0 + swing_deg))
        if i > 0:
            boxes.append(_box(x0 - 0.5 * frame, y0, z0 + frame, x0 + 0.5 * frame, y1, z1 - frame))
    return {"boxes": boxes, "curves": curves, "leaf_count": leaf_count}


def _self_check_casement_window():
    assert resolve_leaf_count(0) == 2
    assert resolve_leaf_count(1) == 1
    assert resolve_leaf_count(9) == 3
    layout = layout_casement_window(
        WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, 2, FRAME_MM, GLASS_MM, SILL_MM, SWING_DEG
    )
    assert layout["leaf_count"] == 2
    assert len(layout["boxes"]) >= 6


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
        origin = rs.GetPoint("Wall centreline, left jamb")
        if origin is None:
            return
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        width = rs.GetReal("Width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM * unit_scale)
        if wall is None or wall <= 0.0:
            return
        leaf_count = rs.GetInteger("Leaf count", LEAF_COUNT, 1, 3)
        if leaf_count is None:
            return
        leaf_count = resolve_leaf_count(leaf_count)
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip casement swing?", True)
        if flip is None:
            return
        layout = layout_casement_window(
            width, height, wall, leaf_count,
            FRAME_MM * unit_scale, GLASS_MM * unit_scale, SILL_MM * unit_scale, SWING_DEG,
        )
        layer_solid = "Window_Casement"
        layer_plan = "Window_Casement_Plan"
        ensure_layer(layer_solid)
        ensure_layer(layer_plan)
        rs.EnableRedraw(False)
        try:
            for box in layout["boxes"]:
                add_box(box, origin, rotation, flip, layer_solid)
            for curve in layout["curves"]:
                add_curve(curve, origin, rotation, flip, layer_plan)
        finally:
            rs.EnableRedraw(True)
        print("Casement window: {0} leaf(s).".format(layout["leaf_count"]))


def main():
    _self_check_casement_window()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
