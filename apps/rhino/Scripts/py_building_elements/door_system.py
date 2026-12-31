# -*- coding: utf-8 -*-
"""Door system family: swing, pocket, pivot, and bifold types.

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

DOOR_TYPES = (
    "concealed_frame",
    "equal_pair",
    "unequal_pair",
    "double_acting",
    "wall_mounted_single",
    "wall_mounted_pair",
    "pocket_single",
    "pocket_pair",
    "offset_pivot",
    "centre_pivot",
    "bifold_single",
    "bifold_pair",
)
DEFAULT_TYPE = "concealed_frame"
WIDTH_MM = 900.0
PAIR_WIDTH_MM = 1600.0
HEIGHT_MM = 2100.0
WALL_THICK_MM = 100.0
SWING_DEG = 90.0
FRAME_MM = 40.0
LEAF_MM = 40.0
POCKET_GAP_MM = 20.0
PIVOT_OFFSET_MM = 80.0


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


def is_pair_type(door_type):
    return door_type in (
        "equal_pair", "unequal_pair", "wall_mounted_pair", "pocket_pair", "bifold_pair",
    )


def default_width_mm(door_type):
    if is_pair_type(door_type):
        return PAIR_WIDTH_MM
    return WIDTH_MM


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


def layout_door_system(door_type, width, height, wall, swing_deg, frame, leaf, pocket_gap, pivot_off):
    y0 = -0.5 * wall
    y1 = 0.5 * wall
    boxes = []
    curves = [[(0.0, y0, 0.0), (width, y0, 0.0), (width, y1, 0.0), (0.0, y1, 0.0), (0.0, y0, 0.0)]]
    if door_type != "concealed_frame":
        boxes.extend([
            _box(0.0, y0, 0.0, frame, y1, height),
            _box(width - frame, y0, 0.0, width, y1, height),
            _box(0.0, y0, height - frame, width, y1, height),
        ])
    pair = is_pair_type(door_type)
    if door_type in ("pocket_single", "pocket_pair"):
        if pair:
            leaf_w = 0.5 * (width - 2.0 * frame)
            boxes.append(_box(-leaf_w, -0.5 * leaf, 0.0, 0.0, 0.5 * leaf, height - frame))
            boxes.append(_box(width, -0.5 * leaf, 0.0, width + leaf_w, 0.5 * leaf, height - frame))
            curves.append([(0.0, 0.0, 0.0), (-leaf_w, 0.0, 0.0)])
            curves.append([(width, 0.0, 0.0), (width + leaf_w, 0.0, 0.0)])
        else:
            leaf_w = width - 2.0 * frame
            boxes.append(_box(-leaf_w, -0.5 * leaf, 0.0, pocket_gap, 0.5 * leaf, height - frame))
            curves.append([(frame, 0.0, 0.0), (-leaf_w, 0.0, 0.0)])
    elif door_type in ("bifold_single", "bifold_pair"):
        fold_w = 0.25 * width if pair else 0.5 * (width - 2.0 * frame)
        boxes.append(_box(frame, -0.5 * leaf, 0.0, frame + fold_w, 0.5 * leaf, height - frame))
        boxes.append(_box(frame + fold_w, 0.5 * leaf, 0.0, frame + 2.0 * fold_w, 0.5 * leaf + leaf, height - frame))
        if pair:
            boxes.append(_box(width - frame - fold_w, -0.5 * leaf, 0.0, width - frame, 0.5 * leaf, height - frame))
            boxes.append(_box(
                width - frame - 2.0 * fold_w, 0.5 * leaf, 0.0,
                width - frame - fold_w, 0.5 * leaf + leaf, height - frame,
            ))
        curves.append([(frame, 0.0, 0.0), (frame, fold_w, 0.0)])
    elif door_type in ("offset_pivot", "centre_pivot"):
        pivot_x = 0.5 * width if door_type == "centre_pivot" else frame + pivot_off
        boxes.append(_box(frame, -0.5 * leaf, 0.0, width - frame, 0.5 * leaf, height - frame))
        radius = max(pivot_x - frame, width - frame - pivot_x)
        curves.append(_arc_xy(pivot_x, 0.0, radius, -swing_deg, swing_deg))
        boxes.append(_box(pivot_x - 0.5 * leaf, -0.5 * leaf, 0.0, pivot_x + 0.5 * leaf, 0.5 * leaf, height))
    elif pair:
        split = 0.5 * width if door_type != "unequal_pair" else width * 0.35
        boxes.append(_box(frame, -0.5 * leaf, 0.0, split, 0.5 * leaf, height - frame))
        boxes.append(_box(split, -0.5 * leaf, 0.0, width - frame, 0.5 * leaf, height - frame))
        curves.append(_arc_xy(frame, 0.0, split - frame, 0.0, swing_deg))
        curves.append(_arc_xy(width - frame, 0.0, width - frame - split, 90.0, 90.0 + swing_deg))
    else:
        y_leaf0 = y1 if door_type == "wall_mounted_single" else -0.5 * leaf
        y_leaf1 = y1 + leaf if door_type == "wall_mounted_single" else 0.5 * leaf
        boxes.append(_box(frame, y_leaf0, 0.0, width - frame, y_leaf1, height - frame))
        hinge = frame
        leaf_w = width - 2.0 * frame
        if door_type == "double_acting":
            curves.append(_arc_xy(hinge, 0.0, leaf_w, -swing_deg, swing_deg))
        else:
            curves.append(_arc_xy(hinge, 0.0, leaf_w, 0.0, swing_deg))
        curves.append([(hinge, 0.0, 0.0), (hinge, leaf_w, 0.0)])
    return {"boxes": boxes, "curves": curves, "door_type": door_type}


def _self_check_door_system():
    assert resolve_type(None, DOOR_TYPES, DEFAULT_TYPE) == "concealed_frame"
    assert resolve_type("Pocket Pair", DOOR_TYPES, DEFAULT_TYPE) == "pocket_pair"
    assert resolve_type("12", DOOR_TYPES, DEFAULT_TYPE) == "bifold_pair"
    assert resolve_type("nope", DOOR_TYPES, DEFAULT_TYPE) == "concealed_frame"
    assert default_width_mm("equal_pair") == 1600.0
    assert default_width_mm("concealed_frame") == 900.0
    layout = layout_door_system(
        "pocket_pair", PAIR_WIDTH_MM, HEIGHT_MM, WALL_THICK_MM, SWING_DEG,
        FRAME_MM, LEAF_MM, POCKET_GAP_MM, PIVOT_OFFSET_MM,
    )
    assert layout["door_type"] == "pocket_pair"
    assert len(layout["boxes"]) >= 4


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
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(DOOR_TYPES))
        if raw_type is None:
            return
        door_type = resolve_type(raw_type, DOOR_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        width = rs.GetReal("Width", default_width_mm(door_type) * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        wall = rs.GetReal("Wall thickness", WALL_THICK_MM * unit_scale)
        if wall is None or wall <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip hinge side or slide direction?", True)
        if flip is None:
            return
        layout = layout_door_system(
            door_type, width, height, wall, SWING_DEG,
            FRAME_MM * unit_scale, LEAF_MM * unit_scale,
            POCKET_GAP_MM * unit_scale, PIVOT_OFFSET_MM * unit_scale,
        )
        layer_solid = "Door_System"
        layer_plan = "Door_System_Plan"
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
        print("Door system ({0}) built.".format(door_type))


def main():
    _self_check_door_system()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
