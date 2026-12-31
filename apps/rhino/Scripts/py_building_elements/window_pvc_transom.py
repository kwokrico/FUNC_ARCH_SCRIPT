# -*- coding: utf-8 -*-
"""PVC window with a top glazed transom band.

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
HEIGHT_MM = 1800.0
TRANSOM_MM = 400.0
WALL_THICK_MM = 200.0
FRAME_MM = 60.0
GLASS_MM = 8.0
SILL_MM = 900.0
MULLION_MM = 50.0


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def layout_pvc_transom(width, height, transom, wall, frame, glass, sill, mullion):
    z0 = sill
    z1 = sill + height
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    transom_z = z1 - transom
    boxes = [
        _box(0.0, y0, z0, frame, y1, z1),
        _box(width - frame, y0, z0, width, y1, z1),
        _box(0.0, y0, z0, width, y1, z0 + frame),
        _box(0.0, y0, z1 - frame, width, y1, z1),
        _box(frame, y0, transom_z - 0.5 * mullion, width - frame, y1, transom_z + 0.5 * mullion),
        _box(frame, -0.5 * glass, z0 + frame, width - frame, 0.5 * glass, transom_z - 0.5 * mullion),
        _box(frame, -0.5 * glass, transom_z + 0.5 * mullion, width - frame, 0.5 * glass, z1 - frame),
    ]
    curves = [
        [(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)],
        [(0.0, 0.0, transom_z), (width, 0.0, transom_z)],
    ]
    return {"boxes": boxes, "curves": curves, "transom_z": transom_z}


def _self_check_pvc_transom():
    layout = layout_pvc_transom(
        WIDTH_MM, HEIGHT_MM, TRANSOM_MM, WALL_THICK_MM, FRAME_MM, GLASS_MM, SILL_MM, MULLION_MM
    )
    assert len(layout["boxes"]) == 7
    assert abs(layout["transom_z"] - (SILL_MM + HEIGHT_MM - TRANSOM_MM)) < 1e-9
    assert TRANSOM_MM == 400.0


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
        transom = rs.GetReal("Transom height", TRANSOM_MM * unit_scale)
        if transom is None or transom <= 0.0:
            return
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM * unit_scale)
        if wall is None or wall <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip window?", True)
        if flip is None:
            return
        layout = layout_pvc_transom(
            width, height, transom, wall,
            FRAME_MM * unit_scale, GLASS_MM * unit_scale, SILL_MM * unit_scale, MULLION_MM * unit_scale,
        )
        layer_solid = "Window_PvcTransom"
        layer_plan = "Window_PvcTransom_Plan"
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
        print("PVC transom window built.")


def main():
    _self_check_pvc_transom()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
