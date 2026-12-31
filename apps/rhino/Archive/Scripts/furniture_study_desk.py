# -*- coding: utf-8 -*-
"""Integrated study desk + wall shelf unit (AABB boxes).

Rhino 7 Python Editor (IronPython 2.7). Inserts at a front-left World-XY
point (width +X, depth +Y, height +Z). Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

N_TOP_DOORS = 4
N_DESK_DRAWERS = 2
N_UPPER_CUBBIES = 3
N_GLASS_SHELVES = 2


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "carcass": [],
        "desk": [],
        "interior": [],
        "doors": [],
        "glass": [],
        "leds": [],
    }


def _door_pair(x0, x1, y0, z0, z1, gap, thickness):
    """Two equal door leaves across [x0,x1] at front y0."""
    mid = 0.5 * (x0 + x1)
    left = _box_aabb(x0, y0, z0, mid - gap * 0.5, y0 + thickness, z1)
    right = _box_aabb(mid + gap * 0.5, y0, z0, x1, y0 + thickness, z1)
    return [left, right]


def _glass_door_pair(
        x0, x1, y0, z0, z1, gap, frame, glass_thickness, glass_inset):
    """Two framed glass doors; returns (frame_boxes, glass_boxes)."""
    frames = []
    glass = []
    mid = 0.5 * (x0 + x1)
    leaves = [
        (x0, mid - gap * 0.5),
        (mid + gap * 0.5, x1),
    ]
    for lx0, lx1 in leaves:
        if lx1 - lx0 <= 2.0 * frame:
            continue
        frames.append(_box_aabb(lx0, y0, z0, lx0 + frame, y0 + frame, z1))
        frames.append(_box_aabb(lx1 - frame, y0, z0, lx1, y0 + frame, z1))
        frames.append(_box_aabb(
            lx0 + frame, y0, z0, lx1 - frame, y0 + frame, z0 + frame))
        frames.append(_box_aabb(
            lx0 + frame, y0, z1 - frame, lx1 - frame, y0 + frame, z1))
        gy0 = y0 + glass_inset
        glass.append(_box_aabb(
            lx0 + frame, gy0, z0 + frame,
            lx1 - frame, gy0 + glass_thickness, z1 - frame))
    return frames, glass


def layout_study_desk(
        width,
        height,
        desk_height,
        desk_depth,
        right_width,
        top_zone_height,
        cabinet_depth,
        shelf_depth,
        thickness,
        desk_thickness,
        door_thickness,
        door_gap,
        glass_frame,
        glass_thickness,
        glass_inset,
        led_thickness,
        led_depth,
        drawer_height,
        leg_thickness,
        leg_inset_x,
        back_thickness):
    """Local AABB parts for the study desk wall unit."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or desk_height <= 0.0
            or desk_depth <= 0.0 or right_width <= 0.0
            or top_zone_height <= 0.0 or cabinet_depth <= 0.0
            or shelf_depth <= 0.0 or thickness <= 0.0
            or desk_thickness <= 0.0 or door_thickness <= 0.0
            or door_gap < 0.0 or glass_frame <= 0.0
            or glass_thickness <= 0.0 or led_thickness <= 0.0
            or led_depth <= 0.0 or drawer_height <= 0.0
            or leg_thickness <= 0.0 or leg_inset_x < 0.0
            or back_thickness <= 0.0):
        return empty
    if right_width + thickness >= width:
        return empty
    if desk_height + top_zone_height >= height:
        return empty
    if drawer_height + desk_thickness >= desk_height:
        return empty
    if shelf_depth > desk_depth or cabinet_depth > desk_depth:
        return empty

    t = thickness
    desk_w = width - right_width
    x_right = desk_w
    z_desk = desk_height
    z_top = height - top_zone_height
    if z_top <= z_desk + 3.0 * t:
        return empty

    carcass = []
    desk = []
    interior = []
    doors = []
    glass = []
    leds = []

    # --- Right full-height column carcass ---
    carcass.append(_box_aabb(
        x_right, 0.0, 0.0, x_right + t, cabinet_depth, height))
    carcass.append(_box_aabb(
        width - t, 0.0, 0.0, width, cabinet_depth, height))
    carcass.append(_box_aabb(
        x_right + t, cabinet_depth - t, 0.0, width - t, cabinet_depth, height))
    carcass.append(_box_aabb(
        x_right + t, 0.0, 0.0, width - t, cabinet_depth, t))
    carcass.append(_box_aabb(
        x_right + t, 0.0, height - t, width - t, cabinet_depth, height))
    # Horizontal splits: desk height, top zone
    carcass.append(_box_aabb(
        x_right + t, 0.0, z_desk - t, width - t, cabinet_depth - t, z_desk))
    carcass.append(_box_aabb(
        x_right + t, 0.0, z_top, width - t, cabinet_depth - t, z_top + t))

    # Bottom right cupboard doors (2)
    doors.extend(_door_pair(
        x_right + t, width - t, 0.0, t, z_desk - t,
        door_gap, door_thickness))

    # Mid glass cabinet: shelves + framed doors + LEDs
    gz0 = z_desk
    gz1 = z_top
    glass_clear_h = gz1 - gz0 - t
    shelf_span = glass_clear_h - N_GLASS_SHELVES * t
    if shelf_span <= 0.0:
        return empty
    cell = shelf_span / float(N_GLASS_SHELVES + 1)
    z = gz0
    for i in range(N_GLASS_SHELVES + 1):
        z = z + cell
        if i < N_GLASS_SHELVES:
            interior.append(_box_aabb(
                x_right + t, 0.0, z,
                width - t, cabinet_depth - t, z + t))
            leds.append(_box_aabb(
                x_right + t, cabinet_depth - t - led_depth, z + t - led_thickness,
                width - t, cabinet_depth - t, z + t))
            z = z + t
    frames, glass_panes = _glass_door_pair(
        x_right + t, width - t, 0.0, gz0, gz1,
        door_gap, glass_frame, glass_thickness, glass_inset)
    doors.extend(frames)
    glass.extend(glass_panes)

    # --- Top cabinets full width ---
    carcass.append(_box_aabb(0.0, 0.0, z_top, t, cabinet_depth, height))
    if x_right > t:
        # left end of top run already has right column left stile; add mid join none
        pass
    carcass.append(_box_aabb(
        t, cabinet_depth - t, z_top + t, x_right, cabinet_depth, height - t))
    carcass.append(_box_aabb(
        0.0, 0.0, height - t, width, cabinet_depth, height))
    # Bottom of top cabinets over desk span
    carcass.append(_box_aabb(
        t, 0.0, z_top, x_right, cabinet_depth - t, z_top + t))

    leaf_w = width / float(N_TOP_DOORS)
    for i in range(N_TOP_DOORS):
        lx0 = i * leaf_w + door_gap * 0.5
        lx1 = (i + 1) * leaf_w - door_gap * 0.5
        doors.append(_box_aabb(
            lx0, 0.0, z_top + t, lx1, door_thickness, height - t))

    # LED under top cabinets over desk
    leds.append(_box_aabb(
        t, 0.0, z_top - led_thickness,
        x_right, led_depth, z_top))

    # --- Desk slab + drawers + leg ---
    desk.append(_box_aabb(
        0.0, 0.0, z_desk - desk_thickness,
        x_right, desk_depth, z_desk))
    drawer_z1 = z_desk - desk_thickness
    drawer_z0 = drawer_z1 - drawer_height
    if drawer_z0 < 0.0:
        return empty
    drawer_mid = 0.5 * x_right
    drawers_x = [
        (t, drawer_mid - door_gap * 0.5),
        (drawer_mid + door_gap * 0.5, x_right - t),
    ]
    for dx0, dx1 in drawers_x:
        doors.append(_box_aabb(
            dx0, 0.0, drawer_z0, dx1, door_thickness, drawer_z1))
    # Drawer carcass sides/bottom under desk (simplified box)
    carcass.append(_box_aabb(
        0.0, door_thickness, drawer_z0,
        x_right, desk_depth * 0.55, drawer_z0 + t))
    carcass.append(_box_aabb(
        0.0, door_thickness, drawer_z0,
        t, desk_depth * 0.55, drawer_z1))
    carcass.append(_box_aabb(
        x_right - t, door_thickness, drawer_z0,
        x_right, desk_depth * 0.55, drawer_z1))

    # Support leg (dark panel, inset from left)
    leg_x0 = leg_inset_x
    leg_x1 = leg_x0 + leg_thickness
    desk.append(_box_aabb(
        leg_x0, desk_depth * 0.35, 0.0,
        leg_x1, desk_depth, drawer_z0))

    # Back panel behind desk / open shelves
    carcass.append(_box_aabb(
        0.0, desk_depth - back_thickness, 0.0,
        x_right, desk_depth, z_top))

    # --- Open shelving above desk ---
    mid_clear = z_top - z_desk
    # Lower open shelf at ~40% of mid clear; upper cubby deck at ~70%
    lower_shelf_z = z_desk + mid_clear * 0.38
    upper_deck_z = z_desk + mid_clear * 0.68
    if upper_deck_z <= lower_shelf_z + t:
        return empty

    interior.append(_box_aabb(
        t, desk_depth - shelf_depth, lower_shelf_z,
        x_right, desk_depth - back_thickness, lower_shelf_z + t))
    leds.append(_box_aabb(
        t, desk_depth - shelf_depth, lower_shelf_z - led_thickness,
        x_right, desk_depth - shelf_depth + led_depth, lower_shelf_z))

    interior.append(_box_aabb(
        t, desk_depth - shelf_depth, upper_deck_z,
        x_right, desk_depth - back_thickness, upper_deck_z + t))

    # Three upper cubbies: two interior verticals
    cubby_clear = x_right - 2.0 * t
    cubby_w = cubby_clear / float(N_UPPER_CUBBIES)
    x = t
    for i in range(N_UPPER_CUBBIES):
        x0 = x
        x1 = x + cubby_w
        if i < N_UPPER_CUBBIES - 1:
            interior.append(_box_aabb(
                x1, desk_depth - shelf_depth, upper_deck_z + t,
                x1 + t, desk_depth - back_thickness, z_top))
            x = x1 + t
        else:
            x = x1

    # Left side panel for open shelf bay (from desk to top)
    carcass.append(_box_aabb(
        0.0, desk_depth - shelf_depth, z_desk,
        t, desk_depth, z_top))

    return {
        "carcass": carcass,
        "desk": desk,
        "interior": interior,
        "doors": doors,
        "glass": glass,
        "leds": leds,
    }


def _all_boxes(layout):
    boxes = []
    for key in ("carcass", "desk", "interior", "doors", "glass", "leds"):
        boxes.extend(layout[key])
    return boxes


def _self_check_study_desk_layout():
    """Default 2300 x 2480 study unit: counts, outer span, invalid empty."""
    width = 2300.0
    height = 2480.0
    desk_height = 800.0
    desk_depth = 520.0
    right_width = 800.0
    top_zone_height = 700.0
    cabinet_depth = 350.0
    shelf_depth = 280.0
    thickness = 18.0
    desk_thickness = 36.0
    door_thickness = 18.0
    door_gap = 2.0
    glass_frame = 16.0
    glass_thickness = 6.0
    glass_inset = 2.0
    led_thickness = 8.0
    led_depth = 20.0
    drawer_height = 180.0
    leg_thickness = 40.0
    leg_inset_x = 420.0
    back_thickness = 18.0

    layout = layout_study_desk(
        width, height, desk_height, desk_depth, right_width,
        top_zone_height, cabinet_depth, shelf_depth, thickness,
        desk_thickness, door_thickness, door_gap,
        glass_frame, glass_thickness, glass_inset,
        led_thickness, led_depth, drawer_height,
        leg_thickness, leg_inset_x, back_thickness)

    assert layout["carcass"]
    assert len(layout["desk"]) >= 2  # slab + leg
    assert len(layout["doors"]) >= N_TOP_DOORS + N_DESK_DRAWERS + 2
    assert len(layout["glass"]) == 2
    assert len(layout["leds"]) >= 3
    # upper cubby dividers
    assert len(layout["interior"]) >= N_GLASS_SHELVES + 2 + (N_UPPER_CUBBIES - 1)

    boxes = _all_boxes(layout)
    xs0 = min(b[0] for b in boxes)
    ys0 = min(b[1] for b in boxes)
    zs0 = min(b[2] for b in boxes)
    xs1 = max(b[3] for b in boxes)
    ys1 = max(b[4] for b in boxes)
    zs1 = max(b[5] for b in boxes)
    assert abs(xs0) < 1e-9
    assert abs(xs1 - width) < 1e-9
    assert abs(ys0) < 1e-9
    assert abs(ys1 - desk_depth) < 1e-9
    assert abs(zs0) < 1e-9
    assert abs(zs1 - height) < 1e-9
    for b in boxes:
        assert b[3] - b[0] > 0.0
        assert b[4] - b[1] > 0.0
        assert b[5] - b[2] > 0.0

    bad = layout_study_desk(
        0.0, height, desk_height, desk_depth, right_width,
        top_zone_height, cabinet_depth, shelf_depth, thickness,
        desk_thickness, door_thickness, door_gap,
        glass_frame, glass_thickness, glass_inset,
        led_thickness, led_depth, drawer_height,
        leg_thickness, leg_inset_x, back_thickness)
    assert bad == _empty_layout()


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _world_pt(origin, x, y, z):
        return (origin[0] + x, origin[1] + y, origin[2] + z)

    def _box_corners(box, origin):
        x0, y0, z0, x1, y1, z1 = box
        return [
            _world_pt(origin, x0, y0, z0),
            _world_pt(origin, x1, y0, z0),
            _world_pt(origin, x1, y1, z0),
            _world_pt(origin, x0, y1, z0),
            _world_pt(origin, x0, y0, z1),
            _world_pt(origin, x1, y0, z1),
            _world_pt(origin, x1, y1, z1),
            _world_pt(origin, x0, y1, z1),
        ]

    def _add_box(box, origin, layer):
        corners = _box_corners(box, origin)
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for front-left corner and sizes, then build the unit."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        WIDTH_MM = 2300.0
        HEIGHT_MM = 2480.0
        DESK_HEIGHT_MM = 800.0
        DESK_DEPTH_MM = 520.0
        RIGHT_WIDTH_MM = 800.0
        TOP_ZONE_HEIGHT_MM = 700.0
        CABINET_DEPTH_MM = 350.0
        SHELF_DEPTH_MM = 280.0
        THICKNESS_MM = 18.0
        DESK_THICKNESS_MM = 36.0
        DOOR_THICKNESS_MM = 18.0
        DOOR_GAP_MM = 2.0
        GLASS_FRAME_MM = 16.0
        GLASS_THICKNESS_MM = 6.0
        GLASS_INSET_MM = 2.0
        LED_THICKNESS_MM = 8.0
        LED_DEPTH_MM = 20.0
        DRAWER_HEIGHT_MM = 180.0
        LEG_THICKNESS_MM = 40.0
        LEG_INSET_X_MM = 420.0
        BACK_THICKNESS_MM = 18.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        width = rs.GetReal("Total width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Total height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        desk_height = rs.GetReal("Desk height", DESK_HEIGHT_MM * unit_scale)
        if desk_height is None or desk_height <= 0.0:
            return
        desk_depth = rs.GetReal("Desk depth", DESK_DEPTH_MM * unit_scale)
        if desk_depth is None or desk_depth <= 0.0:
            return
        right_width = rs.GetReal(
            "Right cabinet width", RIGHT_WIDTH_MM * unit_scale)
        if right_width is None or right_width <= 0.0:
            return
        top_zone_height = rs.GetReal(
            "Top cabinet height", TOP_ZONE_HEIGHT_MM * unit_scale)
        if top_zone_height is None or top_zone_height <= 0.0:
            return

        cabinet_depth = CABINET_DEPTH_MM * unit_scale
        shelf_depth = SHELF_DEPTH_MM * unit_scale
        thickness = THICKNESS_MM * unit_scale
        desk_thickness = DESK_THICKNESS_MM * unit_scale
        door_thickness = DOOR_THICKNESS_MM * unit_scale
        door_gap = DOOR_GAP_MM * unit_scale
        glass_frame = GLASS_FRAME_MM * unit_scale
        glass_thickness = GLASS_THICKNESS_MM * unit_scale
        glass_inset = GLASS_INSET_MM * unit_scale
        led_thickness = LED_THICKNESS_MM * unit_scale
        led_depth = LED_DEPTH_MM * unit_scale
        drawer_height = DRAWER_HEIGHT_MM * unit_scale
        leg_thickness = LEG_THICKNESS_MM * unit_scale
        leg_inset_x = LEG_INSET_X_MM * unit_scale
        back_thickness = BACK_THICKNESS_MM * unit_scale

        layout = layout_study_desk(
            width, height, desk_height, desk_depth, right_width,
            top_zone_height, cabinet_depth, shelf_depth, thickness,
            desk_thickness, door_thickness, door_gap,
            glass_frame, glass_thickness, glass_inset,
            led_thickness, led_depth, drawer_height,
            leg_thickness, leg_inset_x, back_thickness)
        if not layout["carcass"]:
            print("Sizes too small for the study desk layout.")
            return

        layers = {
            "carcass": "Furniture_Carcass",
            "desk": "Furniture_Desk",
            "interior": "Furniture_Interior",
            "doors": "Furniture_Doors",
            "glass": "Furniture_Glass",
            "leds": "Furniture_LED",
        }
        for name in layers.values():
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for key, layer in layers.items():
                for box in layout[key]:
                    _add_box(box, origin, layer)
        finally:
            rs.EnableRedraw(True)

        n_parts = sum(len(layout[k]) for k in layers)
        print(
            "Study desk: {0} parts, width={1:.3f}, "
            "height={2:.3f}, desk_h={3:.3f}, desk_d={4:.3f}".format(
                n_parts, width, height, desk_height, desk_depth))


def main():
    _self_check_study_desk_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
