# -*- coding: utf-8 -*-
"""Glazed door assembly with sidelights, leaves, and swing arcs.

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

WIDTH_MM = 1800.0
HEIGHT_MM = 2400.0
LEAF_COUNT = 2
WALL_THICK_MM = 200.0
SWING_DEG = 90.0
FRAME_MM = 50.0
GLASS_MM = 8.0
SIDELIGHT_MM = 300.0


def resolve_leaf_count(count):
    if count is None or int(count) <= 0:
        return LEAF_COUNT
    value = int(count)
    if value < 1:
        return 1
    if value > 2:
        return 2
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


def layout_glazed_assembly(width, height, wall, leaf_count, swing_deg, frame, glass, sidelight):
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    boxes = [
        _box(0.0, y0, 0.0, frame, y1, height),
        _box(width - frame, y0, 0.0, width, y1, height),
        _box(0.0, y0, height - frame, width, y1, height),
    ]
    door_x0 = frame
    door_x1 = width - frame
    if width > 2.0 * sidelight + 4.0 * frame:
        boxes.append(_box(frame, y0, 0.0, frame + sidelight, y1, height - frame))
        boxes.append(_box(frame + frame, -0.5 * glass, frame, frame + sidelight - frame, 0.5 * glass, height - 2.0 * frame))
        boxes.append(_box(width - frame - sidelight, y0, 0.0, width - frame, y1, height - frame))
        boxes.append(_box(
            width - frame - sidelight + frame, -0.5 * glass, frame,
            width - 2.0 * frame, 0.5 * glass, height - 2.0 * frame,
        ))
        door_x0 = frame + sidelight
        door_x1 = width - frame - sidelight
    curves = [
        [(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)],
    ]
    opening = door_x1 - door_x0
    if leaf_count == 1:
        boxes.append(_box(door_x0, -0.5 * glass, 0.0, door_x1, 0.5 * glass, height - frame))
        curves.append([(door_x0, 0.0, 0.0), (door_x0, opening, 0.0)])
        curves.append(_arc_xy(door_x0, 0.0, opening, 0.0, swing_deg))
    else:
        mid = 0.5 * (door_x0 + door_x1)
        boxes.append(_box(door_x0, -0.5 * glass, 0.0, mid, 0.5 * glass, height - frame))
        boxes.append(_box(mid, -0.5 * glass, 0.0, door_x1, 0.5 * glass, height - frame))
        left_w = mid - door_x0
        right_w = door_x1 - mid
        curves.append([(door_x0, 0.0, 0.0), (door_x0, left_w, 0.0)])
        curves.append(_arc_xy(door_x0, 0.0, left_w, 0.0, swing_deg))
        curves.append([(door_x1, 0.0, 0.0), (door_x1, right_w, 0.0)])
        curves.append(_arc_xy(door_x1, 0.0, right_w, 90.0, 90.0 + swing_deg))
    return {"boxes": boxes, "curves": curves, "leaf_count": leaf_count}


def _self_check_glazed_assembly():
    assert resolve_leaf_count(0) == 2
    assert resolve_leaf_count(1) == 1
    assert resolve_leaf_count(9) == 2
    layout = layout_glazed_assembly(
        WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, 2, SWING_DEG, FRAME_MM, GLASS_MM, SIDELIGHT_MM
    )
    assert layout["leaf_count"] == 2
    assert len(layout["boxes"]) >= 5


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
        leaf_count = rs.GetInteger("Leaf count", LEAF_COUNT, 1, 2)
        if leaf_count is None:
            return
        leaf_count = resolve_leaf_count(leaf_count)
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM * unit_scale)
        if wall is None or wall <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip hinge side?", True)
        if flip is None:
            return
        layout = layout_glazed_assembly(
            width, height, wall, leaf_count, SWING_DEG,
            FRAME_MM * unit_scale, GLASS_MM * unit_scale, SIDELIGHT_MM * unit_scale,
        )
        layer_solid = "Door_GlazedAssembly"
        layer_plan = "Door_GlazedAssembly_Plan"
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
        print("Glazed door assembly: {0} leaf(s).".format(layout["leaf_count"]))


def main():
    _self_check_glazed_assembly()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
