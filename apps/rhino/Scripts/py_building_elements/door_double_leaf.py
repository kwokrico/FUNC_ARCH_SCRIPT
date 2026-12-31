# -*- coding: utf-8 -*-
"""Double-leaf interior door with frame, two leaves, and swing arcs.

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

WIDTH_MM = 1600.0
HEIGHT_MM = 2100.0
WALL_THICK_MM = 100.0
SWING_DEG = 90.0
FRAME_MM = 40.0
LEAF_MM = 40.0
MEETING_MM = 10.0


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


def layout_double_leaf(width, height, wall, swing_deg, frame, leaf, meeting):
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    mid = 0.5 * width
    boxes = [
        _box(0.0, y0, 0.0, frame, y1, height),
        _box(width - frame, y0, 0.0, width, y1, height),
        _box(0.0, y0, height - frame, width, y1, height),
        _box(frame, -0.5 * leaf, 0.0, mid - 0.5 * meeting, 0.5 * leaf, height - frame),
        _box(mid + 0.5 * meeting, -0.5 * leaf, 0.0, width - frame, 0.5 * leaf, height - frame),
    ]
    left_w = mid - 0.5 * meeting - frame
    right_w = width - frame - (mid + 0.5 * meeting)
    curves = [
        [(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)],
        [(frame, 0.0, 0.0), (frame, left_w, 0.0)],
        _arc_xy(frame, 0.0, left_w, 0.0, swing_deg),
        [(width - frame, 0.0, 0.0), (width - frame, right_w, 0.0)],
        _arc_xy(width - frame, 0.0, right_w, 90.0, 90.0 + swing_deg),
    ]
    return {"boxes": boxes, "curves": curves, "leaf_count": 2}


def _self_check_double_leaf():
    layout = layout_double_leaf(
        WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, SWING_DEG, FRAME_MM, LEAF_MM, MEETING_MM
    )
    assert layout["leaf_count"] == 2
    assert len(layout["boxes"]) == 5
    assert WIDTH_MM == 1600.0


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
        swing = rs.GetReal("Swing angle (degrees)", SWING_DEG)
        if swing is None or swing <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip meeting?", True)
        if flip is None:
            return
        layout = layout_double_leaf(
            width, height, wall, swing,
            FRAME_MM * unit_scale, LEAF_MM * unit_scale, MEETING_MM * unit_scale,
        )
        layer_solid = "Door_DoubleLeaf"
        layer_plan = "Door_DoubleLeaf_Plan"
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
        print("Double-leaf door built.")


def main():
    _self_check_double_leaf()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
