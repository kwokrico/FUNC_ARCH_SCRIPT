# -*- coding: utf-8 -*-
"""Single elevator: car, shaft, and landing door.

Rhino 7 Python Editor (IronPython 2.7). Inserts at the landing centre.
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

CAR_WIDTH_MM = 1600.0
CAR_DEPTH_MM = 1400.0
DOOR_WIDTH_MM = 900.0
SHAFT_EXTRA_MM = 200.0
FLOOR_TO_FLOOR_MM = 3060.0
WALL_MM = 150.0
DOOR_THICK_MM = 40.0
CAR_HEIGHT_MM = 2300.0


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def layout_elevator(car_w, car_d, door_w, extra, ftf, wall, door_t, car_h):
    shaft_w = car_w + 2.0 * extra
    shaft_d = car_d + extra
    x0 = -0.5 * shaft_w
    x1 = 0.5 * shaft_w
    y0 = 0.0
    y1 = shaft_d
    boxes = [
        _box(x0, y0, 0.0, x0 + wall, y1, ftf),
        _box(x1 - wall, y0, 0.0, x1, y1, ftf),
        _box(x0, y1 - wall, 0.0, x1, y1, ftf),
        _box(x0, y0, 0.0, -0.5 * door_w, y0 + wall, ftf),
        _box(0.5 * door_w, y0, 0.0, x1, y0 + wall, ftf),
        _box(-0.5 * car_w, extra, 0.0, 0.5 * car_w, extra + car_d, car_h),
        _box(-0.5 * door_w, y0, 0.0, 0.5 * door_w, y0 + door_t, car_h),
    ]
    curves = [[
        (x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0), (x0, y0, 0.0),
    ]]
    return {"boxes": boxes, "curves": curves, "shaft_width": shaft_w, "shaft_depth": shaft_d}


def _self_check_elevator():
    layout = layout_elevator(
        CAR_WIDTH_MM, CAR_DEPTH_MM, DOOR_WIDTH_MM, SHAFT_EXTRA_MM,
        FLOOR_TO_FLOOR_MM, WALL_MM, DOOR_THICK_MM, CAR_HEIGHT_MM,
    )
    assert layout["shaft_width"] == 2000.0
    assert layout["shaft_depth"] == 1600.0
    assert len(layout["boxes"]) == 7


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
        origin = rs.GetPoint("Landing centre")
        if origin is None:
            return
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        car_w = rs.GetReal("Car width", CAR_WIDTH_MM * unit_scale)
        if car_w is None or car_w <= 0.0:
            return
        car_d = rs.GetReal("Car depth", CAR_DEPTH_MM * unit_scale)
        if car_d is None or car_d <= 0.0:
            return
        door_w = rs.GetReal("Door width", DOOR_WIDTH_MM * unit_scale)
        if door_w is None or door_w <= 0.0:
            return
        extra = rs.GetReal("Shaft extra", SHAFT_EXTRA_MM * unit_scale)
        if extra is None or extra <= 0.0:
            return
        ftf = rs.GetReal("Floor to floor", FLOOR_TO_FLOOR_MM * unit_scale)
        if ftf is None or ftf <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip elevator?", True)
        if flip is None:
            return
        layout = layout_elevator(
            car_w, car_d, door_w, extra, ftf,
            WALL_MM * unit_scale, DOOR_THICK_MM * unit_scale, CAR_HEIGHT_MM * unit_scale,
        )
        layer_solid = "Elevator_Car"
        layer_plan = "Elevator_Car_Plan"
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
            "Elevator: shaft {0:.1f} x {1:.1f}".format(
                layout["shaft_width"], layout["shaft_depth"]
            )
        )


def main():
    _self_check_elevator()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
