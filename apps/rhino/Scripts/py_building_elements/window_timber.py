# -*- coding: utf-8 -*-
"""Timber window with scaled panes and two swinging casements.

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

WIDTH_MM = 2500.0
HEIGHT_MM = 1500.0
WALL_THICK_MM = 200.0
FRAME_MM = 50.0
MULLION_MM = 40.0
GLASS_MM = 8.0
SILL_MM = 900.0
PANE_SPAN_MM = 500.0
SWING_DEG = 90.0
DEFAULT_ROWS = 2


def pane_columns(width_mm, pane_span=PANE_SPAN_MM):
    """Keep about 500 mm per column. Default 2500 mm stays at 5 columns."""
    cols = int(round(width_mm / float(pane_span)))
    if cols < 3:
        return 3
    if cols > 10:
        return 10
    return cols


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _blank():
    return {"boxes": [], "meshes": [], "curves": []}


def layout_timber_window(
        width, height, wall, frame, mullion, glass, sill, swing_deg,
        pane_span=PANE_SPAN_MM):
    layout = _blank()
    cols = pane_columns(width, pane_span)
    rows = DEFAULT_ROWS
    z0 = sill
    z1 = sill + height
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    layout["boxes"].extend([
        _box(0.0, y0, z0, frame, y1, z1),
        _box(width - frame, y0, z0, width, y1, z1),
        _box(0.0, y0, z0, width, y1, z0 + frame),
        _box(0.0, y0, z1 - frame, width, y1, z1),
    ])
    inner_w = width - 2.0 * frame
    inner_h = height - 2.0 * frame
    col_w = inner_w / float(cols)
    row_h = inner_h / float(rows)
    glass_y0 = -0.5 * glass
    glass_y1 = 0.5 * glass
    for c in range(1, cols):
        x = frame + col_w * c
        layout["boxes"].append(
            _box(x - 0.5 * mullion, y0, z0 + frame, x + 0.5 * mullion, y1, z1 - frame)
        )
    transom_z = z0 + frame + row_h
    layout["boxes"].append(
        _box(frame, y0, transom_z - 0.5 * mullion, width - frame, y1, transom_z + 0.5 * mullion)
    )
    for c in range(cols):
        for r in range(rows):
            gx0 = frame + col_w * c + 0.5 * mullion
            gx1 = frame + col_w * (c + 1) - 0.5 * mullion
            gz0 = z0 + frame + row_h * r + 0.5 * mullion
            gz1 = z0 + frame + row_h * (r + 1) - 0.5 * mullion
            if gx1 > gx0 and gz1 > gz0:
                layout["boxes"].append(_box(gx0, glass_y0, gz0, gx1, glass_y1, gz1))
    layout["curves"].append([
        (0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0),
    ])
    leaf_w = col_w
    left_hinge = frame
    right_hinge = width - frame
    layout["curves"].append([(left_hinge, y1, 0.0), (left_hinge, y1 + leaf_w, 0.0)])
    layout["curves"].append(_arc_xy(left_hinge, y1, leaf_w, 0.0, swing_deg))
    layout["curves"].append([(right_hinge, y1, 0.0), (right_hinge, y1 + leaf_w, 0.0)])
    layout["curves"].append(_arc_xy(right_hinge, y1, leaf_w, 90.0, 90.0 + swing_deg))
    layout["cols"] = cols
    return layout


def _arc_xy(cx, cy, radius, start_deg, end_deg, steps=12):
    pts = []
    if steps < 2:
        steps = 2
    span = end_deg - start_deg
    for i in range(steps + 1):
        ang = math.radians(start_deg + span * float(i) / float(steps))
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang), 0.0))
    return pts


def _self_check_timber_window():
    assert pane_columns(2500.0) == 5
    assert pane_columns(1800.0) == 4
    assert pane_columns(4500.0) == 9
    assert pane_columns(800.0) == 3
    assert pane_columns(8000.0) == 10
    assert pane_columns(2.5, PANE_SPAN_MM * 0.001) == 5
    assert abs(WIDTH_MM * 0.001 - 2.5) < 1e-12
    layout = layout_timber_window(
        WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, FRAME_MM, MULLION_MM, GLASS_MM, SILL_MM, SWING_DEG
    )
    assert layout["cols"] == 5
    assert len(layout["boxes"]) > 4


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
        WIDTH_MM_P = WIDTH_MM
        HEIGHT_MM_P = HEIGHT_MM
        WALL_THICK_MM_P = WALL_THICK_MM
        origin = rs.GetPoint("Wall centreline, left jamb")
        if origin is None:
            return
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        width = rs.GetReal("Width", WIDTH_MM_P * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Height", HEIGHT_MM_P * unit_scale)
        if height is None or height <= 0.0:
            return
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM_P * unit_scale)
        if wall is None or wall <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip swing?", True)
        if flip is None:
            return
        layout = layout_timber_window(
            width,
            height,
            wall,
            FRAME_MM * unit_scale,
            MULLION_MM * unit_scale,
            GLASS_MM * unit_scale,
            SILL_MM * unit_scale,
            SWING_DEG,
            PANE_SPAN_MM * unit_scale,
        )
        layer_solid = "Window_Timber"
        layer_plan = "Window_Timber_Plan"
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
        print("Timber window: pane columns {0}".format(layout["cols"]))


def main():
    _self_check_timber_window()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
