# -*- coding: utf-8 -*-
"""Elevator array: compact, centre pair, flush portal, wide lobby, hospital bed.

Rhino 7 Python Editor (IronPython 2.7). Inserts at the lobby start.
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

ARRAY_TYPES = ("compact", "centre_pair", "flush_portal", "wide_lobby", "hospital_bed")
DEFAULT_TYPE = "compact"
CAR_WIDTH_MM = 1600.0
CAR_DEPTH_MM = 1400.0
COUNT = 2
LOBBY_DEPTH_MM = 2400.0
HOSPITAL_WIDTH_MM = 1800.0
HOSPITAL_DEPTH_MM = 2700.0
SHAFT_EXTRA_MM = 200.0
FLOOR_TO_FLOOR_MM = 3060.0
WALL_MM = 150.0
GAP_MM = 200.0
DOOR_WIDTH_MM = 900.0
HOSPITAL_DOOR_MM = 1300.0
WIDE_LOBBY_MM = 3600.0
CAR_HEIGHT_MM = 2300.0
LOBBY_SLAB_MM = 50.0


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


def resolve_count(count, array_type):
    if array_type == "centre_pair":
        return 2
    if count is None or int(count) <= 0:
        return COUNT
    value = int(count)
    if value < 1:
        return 1
    if value > 8:
        return 8
    return value


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _add_car(boxes, curves, x, car_w, car_d, extra, ftf, wall, door_w, car_h=CAR_HEIGHT_MM):
    shaft_w = car_w + 2.0 * extra
    shaft_d = car_d + extra
    boxes.append(_box(x, 0.0, 0.0, x + wall, shaft_d, ftf))
    boxes.append(_box(x + shaft_w - wall, 0.0, 0.0, x + shaft_w, shaft_d, ftf))
    boxes.append(_box(x, shaft_d - wall, 0.0, x + shaft_w, shaft_d, ftf))
    boxes.append(_box(
        x + extra, extra, 0.0, x + extra + car_w, extra + car_d, min(car_h, ftf)))
    mid = x + 0.5 * shaft_w
    boxes.append(_box(
        mid - 0.5 * door_w, 0.0, 0.0, mid + 0.5 * door_w, wall, min(car_h, ftf)))
    curves.append([
        (x, 0.0, 0.0), (x + shaft_w, 0.0, 0.0), (x + shaft_w, shaft_d, 0.0),
        (x, shaft_d, 0.0), (x, 0.0, 0.0),
    ])
    return shaft_w


def layout_elevator_array(
    array_type, car_w, car_d, count, lobby, extra, ftf, wall, gap, door_w,
    hospital_w=None, hospital_d=None, hospital_door=None, wide_lobby=None,
    car_h=None, slab_h=None,
):
    if hospital_w is None:
        hospital_w = HOSPITAL_WIDTH_MM
    if hospital_d is None:
        hospital_d = HOSPITAL_DEPTH_MM
    if hospital_door is None:
        hospital_door = HOSPITAL_DOOR_MM
    if wide_lobby is None:
        wide_lobby = WIDE_LOBBY_MM
    if car_h is None:
        car_h = CAR_HEIGHT_MM
    if slab_h is None:
        slab_h = LOBBY_SLAB_MM
    if array_type == "hospital_bed":
        car_w = hospital_w
        car_d = hospital_d
        door_w = hospital_door
    if array_type == "wide_lobby":
        lobby = max(lobby, wide_lobby)
    if array_type == "flush_portal":
        extra = extra * 0.5
    n = resolve_count(count, array_type)
    boxes = []
    curves = []
    x = 0.0
    shaft_w = car_w + 2.0 * extra
    for i in range(n):
        _add_car(boxes, curves, x, car_w, car_d, extra, ftf, wall, door_w, car_h)
        x += shaft_w + gap
    total_w = x - gap
    boxes.append(_box(0.0, -lobby, 0.0, total_w, 0.0, slab_h))
    curves.append([(0.0, -lobby, 0.0), (total_w, -lobby, 0.0), (total_w, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, -lobby, 0.0)])
    return {"boxes": boxes, "curves": curves, "count": n, "lobby_depth": lobby, "total_width": total_w}


def _self_check_elevator_array():
    assert resolve_type(None, ARRAY_TYPES, DEFAULT_TYPE) == "compact"
    assert resolve_type("Hospital Bed", ARRAY_TYPES, DEFAULT_TYPE) == "hospital_bed"
    assert resolve_count(0, "compact") == 2
    assert resolve_count(5, "centre_pair") == 2
    layout = layout_elevator_array(
        "compact", CAR_WIDTH_MM, CAR_DEPTH_MM, 2, LOBBY_DEPTH_MM,
        SHAFT_EXTRA_MM, FLOOR_TO_FLOOR_MM, WALL_MM, GAP_MM, DOOR_WIDTH_MM,
    )
    assert layout["count"] == 2
    hospital = layout_elevator_array(
        "hospital_bed", CAR_WIDTH_MM, CAR_DEPTH_MM, 1, LOBBY_DEPTH_MM,
        SHAFT_EXTRA_MM, FLOOR_TO_FLOOR_MM, WALL_MM, GAP_MM, DOOR_WIDTH_MM,
    )
    assert hospital["count"] == 1
    assert abs(CAR_HEIGHT_MM * 0.001 - 2.3) < 1e-12
    assert abs(LOBBY_SLAB_MM * 0.001 - 0.05) < 1e-12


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
        origin = rs.GetPoint("Lobby start")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(ARRAY_TYPES))
        if raw_type is None:
            return
        array_type = resolve_type(raw_type, ARRAY_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        car_w = rs.GetReal("Car width", CAR_WIDTH_MM * unit_scale)
        if car_w is None or car_w <= 0.0:
            return
        car_d = rs.GetReal("Car depth", CAR_DEPTH_MM * unit_scale)
        if car_d is None or car_d <= 0.0:
            return
        count = rs.GetInteger("Car count", COUNT, 1, 8)
        if count is None:
            return
        lobby = rs.GetReal("Lobby depth", LOBBY_DEPTH_MM * unit_scale)
        if lobby is None or lobby <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip array?", True)
        if flip is None:
            return
        layout = layout_elevator_array(
            array_type, car_w, car_d, count, lobby,
            SHAFT_EXTRA_MM * unit_scale, FLOOR_TO_FLOOR_MM * unit_scale,
            WALL_MM * unit_scale, GAP_MM * unit_scale, DOOR_WIDTH_MM * unit_scale,
            HOSPITAL_WIDTH_MM * unit_scale, HOSPITAL_DEPTH_MM * unit_scale,
            HOSPITAL_DOOR_MM * unit_scale, WIDE_LOBBY_MM * unit_scale,
            CAR_HEIGHT_MM * unit_scale, LOBBY_SLAB_MM * unit_scale,
        )
        layer_solid = "Elevator_Array"
        layer_plan = "Elevator_Array_Plan"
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
        print("Elevator array ({0}): {1} car(s).".format(array_type, layout["count"]))


def main():
    _self_check_elevator_array()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
