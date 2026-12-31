# -*- coding: utf-8 -*-
"""Adjustable stair: straight flight or return with landing.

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

STAIR_TYPES = ("straight", "return")
DEFAULT_TYPE = "return"
DEFAULT_TREADS = 8
LANDING_MM = 1200.0
RISE_MM = 170.0
TREAD_MM = 290.0
WIDTH_MM = 1000.0
GAP_MM = 100.0
WAIST_MM = 150.0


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


def resolve_treads(treads_per_flight):
    if treads_per_flight is None or int(treads_per_flight) <= 0:
        return DEFAULT_TREADS
    count = int(treads_per_flight)
    if count < 3:
        return 3
    if count > 15:
        return 15
    return count


def floor_to_floor_return_mm(treads, rise_mm):
    return (2 * treads + 2) * rise_mm


def floor_to_floor_straight_mm(treads, rise_mm):
    return (treads + 1) * rise_mm


def overall_length_return_mm(treads, tread_mm, landing_mm):
    return treads * tread_mm + landing_mm


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def layout_adjustable_stair(stair_type, treads, landing, rise, tread, width, gap, waist):
    boxes = []
    curves = []
    if stair_type == "straight":
        for i in range(treads):
            y0 = i * tread
            y1 = y0 + tread
            z1 = (i + 1) * rise
            boxes.append(_box(0.0, y0, z1 - waist, width, y1, z1))
            curves.append([
                (0.0, y0, z1), (width, y0, z1), (width, y1, z1), (0.0, y1, z1), (0.0, y0, z1),
            ])
        ftf = floor_to_floor_straight_mm(treads, rise)
        overall = treads * tread
        return {"boxes": boxes, "curves": curves, "floor_to_floor": ftf, "overall_length": overall}

    for i in range(treads):
        y0 = i * tread
        y1 = y0 + tread
        z1 = (i + 1) * rise
        boxes.append(_box(0.0, y0, z1 - waist, width, y1, z1))
        curves.append([
            (0.0, y0, z1), (width, y0, z1), (width, y1, z1), (0.0, y1, z1), (0.0, y0, z1),
        ])
    landing_y0 = treads * tread
    landing_y1 = landing_y0 + landing
    landing_z = (treads + 1) * rise
    y2 = width + gap
    boxes.append(_box(0.0, landing_y0, landing_z - waist, width + gap + width, landing_y1, landing_z))
    curves.append([
        (0.0, landing_y0, landing_z),
        (width + gap + width, landing_y0, landing_z),
        (width + gap + width, landing_y1, landing_z),
        (0.0, landing_y1, landing_z),
        (0.0, landing_y0, landing_z),
    ])
    for i in range(treads):
        y1 = landing_y0 - i * tread
        y0 = y1 - tread
        z1 = landing_z + (i + 1) * rise
        boxes.append(_box(y2, y0, z1 - waist, y2 + width, y1, z1))
        curves.append([
            (y2, y0, z1), (y2 + width, y0, z1), (y2 + width, y1, z1), (y2, y1, z1), (y2, y0, z1),
        ])
    return {
        "boxes": boxes,
        "curves": curves,
        "floor_to_floor": floor_to_floor_return_mm(treads, rise),
        "overall_length": overall_length_return_mm(treads, tread, landing),
    }


def _self_check_adjustable_stair():
    assert resolve_type(None, STAIR_TYPES, DEFAULT_TYPE) == "return"
    assert resolve_type("Straight", STAIR_TYPES, DEFAULT_TYPE) == "straight"
    assert resolve_type("1", STAIR_TYPES, DEFAULT_TYPE) == "straight"
    assert resolve_type("nope", STAIR_TYPES, DEFAULT_TYPE) == "return"
    assert resolve_treads(0) == 8
    assert resolve_treads(None) == 8
    assert resolve_treads(2) == 3
    assert resolve_treads(20) == 15
    assert floor_to_floor_return_mm(8, 170.0) == 3060.0
    assert overall_length_return_mm(8, 290.0, 1200.0) == 3520.0
    assert floor_to_floor_return_mm(4, 170.0) == 1700.0
    assert floor_to_floor_straight_mm(8, 170.0) == 1530.0
    layout = layout_adjustable_stair(
        "return", 8, 1200.0, 170.0, 290.0, 1000.0, 100.0, 150.0
    )
    assert layout["floor_to_floor"] == 3060.0
    assert layout["overall_length"] == 3520.0
    assert len(layout["boxes"]) == 17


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
        origin = rs.GetPoint("Start of first run")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(STAIR_TYPES))
        if raw_type is None:
            return
        stair_type = resolve_type(raw_type, STAIR_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        treads_in = rs.GetInteger("Treads per flight", DEFAULT_TREADS, 3, 15)
        if treads_in is None:
            return
        treads = resolve_treads(treads_in)
        landing = LANDING_MM * unit_scale
        if stair_type == "return":
            landing = rs.GetReal("Landing depth", LANDING_MM * unit_scale)
            if landing is None or landing <= 0.0:
                return
        rise = rs.GetReal("Riser height", RISE_MM * unit_scale)
        if rise is None or rise <= 0.0:
            return
        tread = rs.GetReal("Tread going", TREAD_MM * unit_scale)
        if tread is None or tread <= 0.0:
            return
        width = rs.GetReal("Flight width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip stair?", True)
        if flip is None:
            return
        layout = layout_adjustable_stair(
            stair_type,
            treads,
            landing,
            rise,
            tread,
            width,
            GAP_MM * unit_scale,
            WAIST_MM * unit_scale,
        )
        layer_solid = "Stair_Adjustable"
        layer_plan = "Stair_Adjustable_Plan"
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
        print(
            "Adjustable stair ({0}): floor-to-floor {1:.1f}, overall length {2:.1f}".format(
                stair_type, layout["floor_to_floor"], layout["overall_length"]
            )
        )


def main():
    _self_check_adjustable_stair()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
