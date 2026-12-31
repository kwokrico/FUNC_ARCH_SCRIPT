# -*- coding: utf-8 -*-
"""Five-leaf closet carcass with interiors, doors, and LED boxes.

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

N_BAYS = 5


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "carcass": [],
        "interior": [],
        "dividers": [],
        "doors": [],
        "handles": [],
        "rods": [],
        "leds": [],
    }


def _door_leaf_boxes(
        x0, x1, y0, z0, z1, frame, glass_thickness, glass_inset_y):
    """Frame rim + glass pane for one door leaf (local AABB boxes)."""
    boxes = []
    # Stiles and rails (frame)
    boxes.append(_box_aabb(x0, y0, z0, x0 + frame, y0 + frame, z1))
    boxes.append(_box_aabb(x1 - frame, y0, z0, x1, y0 + frame, z1))
    boxes.append(_box_aabb(
        x0 + frame, y0, z0, x1 - frame, y0 + frame, z0 + frame))
    boxes.append(_box_aabb(
        x0 + frame, y0, z1 - frame, x1 - frame, y0 + frame, z1))
    # Glass pane inset from frame and slightly back from front face
    gx0 = x0 + frame
    gx1 = x1 - frame
    gz0 = z0 + frame
    gz1 = z1 - frame
    gy0 = y0 + glass_inset_y
    gy1 = gy0 + glass_thickness
    if gx1 > gx0 and gz1 > gz0 and glass_thickness > 0.0:
        boxes.append(_box_aabb(gx0, gy0, gz0, gx1, gy1, gz1))
    return boxes


def layout_closet(
        width,
        height,
        depth,
        thickness,
        plinth_height,
        plinth_setback,
        door_frame,
        door_glass_thickness,
        door_gap,
        door_inset_y,
        handle_width,
        handle_depth,
        handle_height,
        handle_z_center,
        rod_diameter,
        rod_drop,
        rod_y_inset,
        led_thickness,
        led_depth,
        mid_shelf_ratio,
        bay3_opening_shares):
    """Local AABB boards, door parts, rods, and LEDs for a 5-bay closet.

    Rods are (x0, y, z, x1, radius). Empty dict lists if sizes are invalid.
    """
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or thickness <= 0.0 or plinth_height <= 0.0
            or plinth_setback < 0.0 or door_frame <= 0.0
            or door_glass_thickness <= 0.0 or door_gap < 0.0
            or rod_diameter <= 0.0 or led_thickness <= 0.0
            or led_depth <= 0.0 or mid_shelf_ratio <= 0.0
            or mid_shelf_ratio >= 1.0 or not bay3_opening_shares):
        return empty
    if plinth_height + thickness >= height:
        return empty
    if 2.0 * thickness >= depth:
        return empty
    n_interior = N_BAYS - 1
    clear_w = width - (N_BAYS + 1) * thickness
    if clear_w <= 0.0:
        return empty
    bay_w = clear_w / float(N_BAYS)
    if bay_w <= 0.0:
        return empty

    t = thickness
    z_floor = plinth_height
    z_bottom = z_floor + t
    z_top = height - t
    if z_top <= z_bottom:
        return empty
    clear_h = z_top - z_bottom
    rod_r = rod_diameter * 0.5

    carcass = []
    interior = []
    dividers = []
    doors = []
    handles = []
    rods = []
    leds = []

    # Recessed plinth
    carcass.append(_box_aabb(
        plinth_setback, plinth_setback, 0.0,
        width - plinth_setback, depth, plinth_height))

    # Sides (sit on plinth top to overall height)
    carcass.append(_box_aabb(0.0, 0.0, z_floor, t, depth, height))
    carcass.append(_box_aabb(
        width - t, 0.0, z_floor, width, depth, height))

    # Bottom, top, back
    carcass.append(_box_aabb(t, 0.0, z_floor, width - t, depth, z_bottom))
    carcass.append(_box_aabb(t, 0.0, z_top, width - t, depth, height))
    carcass.append(_box_aabb(
        t, depth - t, z_bottom, width - t, depth, z_top))

    # Bay X ranges and interior dividers
    x = t
    bay_xs = []
    for i in range(N_BAYS):
        x0 = x
        x1 = x + bay_w
        bay_xs.append((x0, x1))
        x = x1
        if i < n_interior:
            dividers.append(_box_aabb(x, 0.0, z_bottom, x + t, depth - t, z_top))
            x = x + t

    def add_rod(x0, x1, z_center):
        if x1 <= x0 or rod_r <= 0.0:
            return
        y = rod_y_inset
        if y - rod_r < 0.0 or y + rod_r > depth - t:
            y = depth * 0.5
        rods.append((x0, y, z_center, x1, rod_r))

    def add_shelf(x0, x1, z_bot):
        interior.append(_box_aabb(
            x0, 0.0, z_bot, x1, depth - t, z_bot + t))

    # Bays 1-2: mid shelf + upper/lower hanging rods
    mid_z = z_bottom + mid_shelf_ratio * clear_h
    upper_rod_z = z_top - rod_drop
    lower_rod_z = mid_z - rod_drop
    for bay_i in (0, 1):
        bx0, bx1 = bay_xs[bay_i]
        add_shelf(bx0, bx1, mid_z - t)
        add_rod(bx0, bx1, upper_rod_z)
        add_rod(bx0, bx1, lower_rod_z)

    # Bay 3: equal openings from shares; rod in top niche; shelves between
    bx0, bx1 = bay_xs[2]
    share_sum = 0.0
    for s in bay3_opening_shares:
        if s <= 0.0:
            return empty
        share_sum += s
    n_cells = len(bay3_opening_shares)
    open_span = clear_h - (n_cells - 1) * t
    if open_span <= 0.0:
        return empty
    z = z_bottom
    for i, share in enumerate(bay3_opening_shares):
        opening = share / share_sum * open_span
        if opening <= 0.0:
            return empty
        if i == 0:
            add_rod(bx0, bx1, z + opening - rod_drop)
        z = z + opening
        if i < n_cells - 1:
            add_shelf(bx0, bx1, z)
            z = z + t

    # Bay 4: top rod + open below
    bx0, bx1 = bay_xs[3]
    add_rod(bx0, bx1, upper_rod_z)

    # Bay 5: top rod + tall clear
    bx0, bx1 = bay_xs[4]
    add_rod(bx0, bx1, upper_rod_z)

    # LED strips under top, front of each bay
    for bx0, bx1 in bay_xs:
        leds.append(_box_aabb(
            bx0, 0.0, z_top - led_thickness,
            bx1, led_depth, z_top))

    # Five door leaves across full width at front
    leaf_pitch = width / float(N_BAYS)
    door_z0 = z_floor
    door_z1 = height
    glass_inset_y = door_inset_y
    for i in range(N_BAYS):
        lx0 = i * leaf_pitch + door_gap * 0.5
        lx1 = (i + 1) * leaf_pitch - door_gap * 0.5
        if lx1 - lx0 <= 2.0 * door_frame:
            return empty
        leaf = _door_leaf_boxes(
            lx0, lx1, 0.0, door_z0, door_z1,
            door_frame, door_glass_thickness, glass_inset_y)
        doors.append(leaf)
        # Handle on leading (right) stile of each leaf
        hx1 = lx1 - door_frame * 0.25
        hx0 = hx1 - handle_width
        hy0 = -handle_depth
        hy1 = 0.0
        hz0 = handle_z_center - handle_height * 0.5
        hz1 = handle_z_center + handle_height * 0.5
        if hz0 < door_z0:
            hz0 = door_z0
            hz1 = hz0 + handle_height
        if hz1 > door_z1:
            hz1 = door_z1
            hz0 = hz1 - handle_height
        handles.append(_box_aabb(hx0, hy0, hz0, hx1, hy1, hz1))

    return {
        "carcass": carcass,
        "interior": interior,
        "dividers": dividers,
        "doors": doors,
        "handles": handles,
        "rods": rods,
        "leds": leds,
    }


def _all_boxes(layout):
    boxes = list(layout["carcass"])
    boxes.extend(layout["interior"])
    boxes.extend(layout["dividers"])
    for leaf in layout["doors"]:
        boxes.extend(leaf)
    boxes.extend(layout["handles"])
    boxes.extend(layout["leds"])
    return boxes


def _self_check_closet_layout():
    """Default 2000 x 2000 x 600 closet: counts, outer bbox, invalid empty."""
    width = 2000.0
    height = 2000.0
    depth = 600.0
    thickness = 18.0
    plinth_height = 80.0
    plinth_setback = 40.0
    door_frame = 20.0
    door_glass_thickness = 6.0
    door_gap = 2.0
    door_inset_y = 2.0
    handle_width = 12.0
    handle_depth = 20.0
    handle_height = 600.0
    handle_z_center = 1000.0
    rod_diameter = 25.0
    rod_drop = 80.0
    rod_y_inset = 300.0
    led_thickness = 8.0
    led_depth = 20.0
    mid_shelf_ratio = 0.5
    bay3_opening_shares = [1.0, 1.0, 1.0, 1.0]

    layout = layout_closet(
        width, height, depth, thickness,
        plinth_height, plinth_setback,
        door_frame, door_glass_thickness, door_gap, door_inset_y,
        handle_width, handle_depth, handle_height, handle_z_center,
        rod_diameter, rod_drop, rod_y_inset,
        led_thickness, led_depth, mid_shelf_ratio, bay3_opening_shares)

    assert len(layout["dividers"]) == 4
    assert len(layout["doors"]) == 5
    assert len(layout["handles"]) == 5
    assert len(layout["leds"]) == 5
    # Bays 1-2: 2 rods each; bays 3-5: 1 each => 7
    assert len(layout["rods"]) == 7
    # Mid shelves in bays 1-2 + 3 shelves in bay 3
    assert len(layout["interior"]) == 5

    boxes = _all_boxes(layout)
    assert boxes
    xs0 = min(b[0] for b in boxes)
    ys0 = min(b[1] for b in boxes)
    zs0 = min(b[2] for b in boxes)
    xs1 = max(b[3] for b in boxes)
    ys1 = max(b[4] for b in boxes)
    zs1 = max(b[5] for b in boxes)
    # Handles protrude slightly in -Y; plinth/carcass span 0..W, 0..D, 0..H
    assert abs(xs0) < 1e-9 or xs0 >= -1e-9
    assert abs(xs1 - width) < 1e-9
    assert ys0 <= 0.0
    assert abs(ys1 - depth) < 1e-9
    assert abs(zs0) < 1e-9
    assert abs(zs1 - height) < 1e-9

    for b in boxes:
        assert b[3] - b[0] > 0.0
        assert b[4] - b[1] > 0.0
        assert b[5] - b[2] > 0.0

    bad = layout_closet(
        0.0, height, depth, thickness,
        plinth_height, plinth_setback,
        door_frame, door_glass_thickness, door_gap, door_inset_y,
        handle_width, handle_depth, handle_height, handle_z_center,
        rod_diameter, rod_drop, rod_y_inset,
        led_thickness, led_depth, mid_shelf_ratio, bay3_opening_shares)
    assert bad == _empty_layout()

    tiny = layout_closet(
        100.0, 50.0, depth, thickness,
        plinth_height, plinth_setback,
        door_frame, door_glass_thickness, door_gap, door_inset_y,
        handle_width, handle_depth, handle_height, handle_z_center,
        rod_diameter, rod_drop, rod_y_inset,
        led_thickness, led_depth, mid_shelf_ratio, bay3_opening_shares)
    assert tiny == _empty_layout()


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

    def _add_rod(rod, origin, layer):
        # World YZ plane extruded along +X (cylinder axis = width)
        x0, y, z, x1, radius = rod
        length = x1 - x0
        if length <= 0.0 or radius <= 0.0:
            return None
        start = _world_pt(origin, x0, y, z)
        base = rs.MovePlane(rs.WorldYZPlane(), start)
        obj_id = rs.AddCylinder(base, length, radius)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for front-left corner and sizes, then build the closet."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        HEIGHT_MM = 2000.0
        WIDTH_MM = 2000.0
        DEPTH_MM = 600.0
        THICKNESS_MM = 18.0
        PLINTH_HEIGHT_MM = 80.0
        PLINTH_SETBACK_MM = 40.0
        DOOR_FRAME_MM = 20.0
        DOOR_GLASS_THICKNESS_MM = 6.0
        DOOR_GAP_MM = 2.0
        DOOR_INSET_Y_MM = 2.0
        HANDLE_WIDTH_MM = 12.0
        HANDLE_DEPTH_MM = 20.0
        HANDLE_HEIGHT_MM = 600.0
        HANDLE_Z_CENTER_MM = 1000.0
        ROD_DIAMETER_MM = 25.0
        ROD_DROP_MM = 80.0
        ROD_Y_INSET_MM = 300.0
        LED_THICKNESS_MM = 8.0
        LED_DEPTH_MM = 20.0
        MID_SHELF_RATIO = 0.5
        BAY3_OPENING_SHARES = [1.0, 1.0, 1.0, 1.0]

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        height = rs.GetReal("Closet height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        width = rs.GetReal("Closet width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        depth = rs.GetReal("Closet depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Panel thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        plinth_height = rs.GetReal(
            "Plinth height", PLINTH_HEIGHT_MM * unit_scale)
        if plinth_height is None or plinth_height <= 0.0:
            return
        plinth_setback = rs.GetReal(
            "Plinth setback", PLINTH_SETBACK_MM * unit_scale)
        if plinth_setback is None or plinth_setback < 0.0:
            return

        door_frame = DOOR_FRAME_MM * unit_scale
        door_glass_thickness = DOOR_GLASS_THICKNESS_MM * unit_scale
        door_gap = DOOR_GAP_MM * unit_scale
        door_inset_y = DOOR_INSET_Y_MM * unit_scale
        handle_width = HANDLE_WIDTH_MM * unit_scale
        handle_depth = HANDLE_DEPTH_MM * unit_scale
        handle_height = HANDLE_HEIGHT_MM * unit_scale
        handle_z_center = HANDLE_Z_CENTER_MM * unit_scale
        rod_diameter = ROD_DIAMETER_MM * unit_scale
        rod_drop = ROD_DROP_MM * unit_scale
        rod_y_inset = ROD_Y_INSET_MM * unit_scale
        led_thickness = LED_THICKNESS_MM * unit_scale
        led_depth = LED_DEPTH_MM * unit_scale

        layout = layout_closet(
            width, height, depth, thickness,
            plinth_height, plinth_setback,
            door_frame, door_glass_thickness, door_gap, door_inset_y,
            handle_width, handle_depth, handle_height, handle_z_center,
            rod_diameter, rod_drop, rod_y_inset,
            led_thickness, led_depth, MID_SHELF_RATIO, BAY3_OPENING_SHARES)
        if not layout["carcass"]:
            print("Sizes too small for the closet layout.")
            return

        layer_carcass = "Closet_Carcass"
        layer_interior = "Closet_Interior"
        layer_doors = "Closet_Doors"
        layer_hardware = "Closet_Hardware"
        layer_led = "Closet_LED"
        for name in (
                layer_carcass, layer_interior, layer_doors,
                layer_hardware, layer_led):
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for box in layout["carcass"]:
                _add_box(box, origin, layer_carcass)
            for box in layout["dividers"]:
                _add_box(box, origin, layer_carcass)
            for box in layout["interior"]:
                _add_box(box, origin, layer_interior)
            for leaf in layout["doors"]:
                for box in leaf:
                    _add_box(box, origin, layer_doors)
            for box in layout["handles"]:
                _add_box(box, origin, layer_hardware)
            for rod in layout["rods"]:
                _add_rod(rod, origin, layer_hardware)
            for box in layout["leds"]:
                _add_box(box, origin, layer_led)
        finally:
            rs.EnableRedraw(True)

        n_parts = (
            len(layout["carcass"]) + len(layout["dividers"])
            + len(layout["interior"]) + len(layout["handles"])
            + len(layout["rods"]) + len(layout["leds"]))
        for leaf in layout["doors"]:
            n_parts += len(leaf)
        print(
            "Closet 5-leaf: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}".format(
                n_parts, width, height, depth))


def main():
    _self_check_closet_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
