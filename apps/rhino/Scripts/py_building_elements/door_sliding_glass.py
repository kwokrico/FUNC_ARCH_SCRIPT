# -*- coding: utf-8 -*-
"""Sliding glass door with overlapping panels and slide path.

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

WIDTH_MM = 2400.0
HEIGHT_MM = 2400.0
PANEL_COUNT = 2
WALL_THICK_MM = 200.0
FRAME_MM = 50.0
GLASS_MM = 8.0
TRACK_MM = 40.0
OVERLAP_MM = 40.0


def resolve_panel_count(count):
    if count is None or int(count) <= 0:
        return PANEL_COUNT
    value = int(count)
    if value < 2:
        return 2
    if value > 4:
        return 4
    return value


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def layout_sliding_glass(width, height, wall, panel_count, frame, glass, track, overlap):
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    boxes = [
        _box(0.0, y0, 0.0, frame, y1, height),
        _box(width - frame, y0, 0.0, width, y1, height),
        _box(0.0, y0, height - frame, width, y1, height),
        _box(0.0, y0, 0.0, width, y1, track),
    ]
    inner = width - 2.0 * frame
    panel_w = (inner + overlap * (panel_count - 1)) / float(panel_count)
    for i in range(panel_count):
        x0 = frame + i * (panel_w - overlap)
        x1 = x0 + panel_w
        y_off = -0.5 * glass if i % 2 == 0 else 0.5 * glass
        boxes.append(_box(x0, y_off - 0.5 * glass, track, x1, y_off + 0.5 * glass, height - frame))
    curves = [
        [(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)],
        [(frame, 0.0, 0.0), (width - frame, 0.0, 0.0)],
    ]
    return {"boxes": boxes, "curves": curves, "panel_count": panel_count}


def _self_check_sliding_glass():
    assert resolve_panel_count(0) == 2
    assert resolve_panel_count(1) == 2
    assert resolve_panel_count(3) == 3
    assert resolve_panel_count(9) == 4
    layout = layout_sliding_glass(
        WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, 2, FRAME_MM, GLASS_MM, TRACK_MM, OVERLAP_MM
    )
    assert layout["panel_count"] == 2
    assert len(layout["boxes"]) == 6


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
        panel_count = rs.GetInteger("Panel count", PANEL_COUNT, 2, 4)
        if panel_count is None:
            return
        panel_count = resolve_panel_count(panel_count)
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM * unit_scale)
        if wall is None or wall <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip slide direction?", True)
        if flip is None:
            return
        layout = layout_sliding_glass(
            width, height, wall, panel_count,
            FRAME_MM * unit_scale, GLASS_MM * unit_scale, TRACK_MM * unit_scale, OVERLAP_MM * unit_scale,
        )
        layer_solid = "Door_SlidingGlass"
        layer_plan = "Door_SlidingGlass_Plan"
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
        print("Sliding glass door: {0} panel(s).".format(layout["panel_count"]))


def main():
    _self_check_sliding_glass()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
