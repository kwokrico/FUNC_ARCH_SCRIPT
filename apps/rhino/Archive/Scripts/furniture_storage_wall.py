# -*- coding: utf-8 -*-
"""Triple modular storage wall: door / glass / open cubbies.

Rhino 7 Python Editor (IronPython 2.7). Inserts at a front-left World-XY
point (width +X, depth +Y, height +Z). Does not delete user input.

Image clears (mm): 6 rows x 320; columns 376+376+376+763+376+376+376.
"""
from __future__ import absolute_import, division, print_function

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

# Clear opening sizes from the annotated image (cm -> mm)
COLUMN_CLEARS_MM = [376.0, 376.0, 376.0, 763.0, 376.0, 376.0, 376.0]
ROW_CLEAR_MM = 320.0
N_ROWS = 6
# Left 3 cols = 掩门柜, center = 玻璃柜, right 3 = 开放式
N_LEFT_COLS = 3
N_CENTER_COLS = 1
N_RIGHT_COLS = 3


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "carcass": [],
        "doors": [],
        "glass": [],
        "leds": [],
    }


def outer_size(column_clears, row_clear, n_rows, thickness, plinth_height):
    """Overall width/height from clear openings + board thickness + plinth."""
    n_cols = len(column_clears)
    width = sum(column_clears) + (n_cols + 1) * thickness
    height = (
        plinth_height
        + n_rows * row_clear
        + (n_rows + 1) * thickness)
    return width, height


def layout_storage_wall(
        column_clears,
        row_clear,
        n_rows,
        depth,
        thickness,
        plinth_height,
        plinth_setback,
        door_thickness,
        door_gap,
        glass_frame,
        glass_thickness,
        glass_inset,
        led_thickness,
        led_depth):
    """Local AABB carcass, doors, glass, LEDs for the 7-col storage wall."""
    empty = _empty_layout()
    if (
            not column_clears or n_rows <= 0 or row_clear <= 0.0
            or depth <= 0.0 or thickness <= 0.0
            or plinth_height < 0.0 or plinth_setback < 0.0
            or door_thickness <= 0.0 or door_gap < 0.0
            or glass_frame <= 0.0 or glass_thickness <= 0.0
            or led_thickness <= 0.0 or led_depth <= 0.0):
        return empty
    if min(column_clears) <= 0.0:
        return empty
    if len(column_clears) != N_LEFT_COLS + N_CENTER_COLS + N_RIGHT_COLS:
        return empty

    t = thickness
    n_cols = len(column_clears)
    width, height = outer_size(
        column_clears, row_clear, n_rows, thickness, plinth_height)
    z_floor = plinth_height

    carcass = []
    doors = []
    glass = []
    leds = []

    if plinth_height > 0.0:
        carcass.append(_box_aabb(
            plinth_setback, plinth_setback, 0.0,
            width - plinth_setback, depth, plinth_height))

    # Outer sides
    carcass.append(_box_aabb(0.0, 0.0, z_floor, t, depth, height))
    carcass.append(_box_aabb(
        width - t, 0.0, z_floor, width, depth, height))
    # Back
    carcass.append(_box_aabb(
        t, depth - t, z_floor, width - t, depth, height))

    # Horizontal shelves (n_rows + 1 boards)
    z = z_floor
    for i in range(n_rows + 1):
        carcass.append(_box_aabb(t, 0.0, z, width - t, depth - t, z + t))
        z = z + t
        if i < n_rows:
            z = z + row_clear

    # Vertical dividers + bay x ranges
    x = t
    bay_xs = []
    for i, clear_w in enumerate(column_clears):
        x0 = x
        x1 = x + clear_w
        bay_xs.append((x0, x1))
        x = x1
        if i < n_cols - 1:
            carcass.append(_box_aabb(
                x, 0.0, z_floor + t, x + t, depth - t, height - t))
            x = x + t

    # LEDs under each shelf above a cell (front edge)
    z_cell0 = z_floor + t
    for row in range(n_rows):
        z_led1 = z_cell0 + (row + 1) * row_clear + row * t
        z_led0 = z_led1 - led_thickness
        for x0, x1 in bay_xs:
            leds.append(_box_aabb(
                x0, 0.0, z_led0, x1, led_depth, z_led1))

    # Left solid doors (one leaf per column), closed
    door_z0 = z_floor + t
    door_z1 = height - t
    for i in range(N_LEFT_COLS):
        x0, x1 = bay_xs[i]
        lx0 = x0 + door_gap * 0.5
        lx1 = x1 - door_gap * 0.5
        if lx1 > lx0:
            doors.append(_box_aabb(
                lx0, 0.0, door_z0, lx1, door_thickness, door_z1))

    # Center glass pair (two framed leaves across center bay)
    cx0, cx1 = bay_xs[N_LEFT_COLS]
    mid = 0.5 * (cx0 + cx1)
    leaves = [(cx0 + door_gap * 0.5, mid - door_gap * 0.5),
              (mid + door_gap * 0.5, cx1 - door_gap * 0.5)]
    for lx0, lx1 in leaves:
        if lx1 - lx0 <= 2.0 * glass_frame:
            continue
        doors.append(_box_aabb(lx0, 0.0, door_z0, lx0 + glass_frame, glass_frame, door_z1))
        doors.append(_box_aabb(lx1 - glass_frame, 0.0, door_z0, lx1, glass_frame, door_z1))
        doors.append(_box_aabb(
            lx0 + glass_frame, 0.0, door_z0,
            lx1 - glass_frame, glass_frame, door_z0 + glass_frame))
        doors.append(_box_aabb(
            lx0 + glass_frame, 0.0, door_z1 - glass_frame,
            lx1 - glass_frame, glass_frame, door_z1))
        gy0 = glass_inset
        glass.append(_box_aabb(
            lx0 + glass_frame, gy0, door_z0 + glass_frame,
            lx1 - glass_frame, gy0 + glass_thickness, door_z1 - glass_frame))

    # Right section stays open (no doors)

    return {
        "carcass": carcass,
        "doors": doors,
        "glass": glass,
        "leds": leds,
    }


def _self_check_storage_wall_layout():
    """Image grid: outer size, 7 bays, 6 rows, LED/door counts."""
    column_clears = list(COLUMN_CLEARS_MM)
    row_clear = ROW_CLEAR_MM
    n_rows = N_ROWS
    depth = 400.0
    thickness = 18.0
    plinth_height = 40.0
    plinth_setback = 15.0
    door_thickness = 18.0
    door_gap = 2.0
    glass_frame = 20.0
    glass_thickness = 6.0
    glass_inset = 2.0
    led_thickness = 8.0
    led_depth = 20.0

    width, height = outer_size(
        column_clears, row_clear, n_rows, thickness, plinth_height)
    assert abs(sum(column_clears) - 3019.0) < 1e-6
    assert abs(width - (3019.0 + 8.0 * thickness)) < 1e-6
    assert abs(height - (
        plinth_height + 6.0 * row_clear + 7.0 * thickness)) < 1e-6

    layout = layout_storage_wall(
        column_clears, row_clear, n_rows, depth, thickness,
        plinth_height, plinth_setback,
        door_thickness, door_gap,
        glass_frame, glass_thickness, glass_inset,
        led_thickness, led_depth)

    assert layout["carcass"]
    assert len(layout["doors"]) >= N_LEFT_COLS  # solid + glass frames
    assert len(layout["glass"]) == 2
    assert len(layout["leds"]) == n_rows * len(column_clears)

    boxes = layout["carcass"] + layout["doors"] + layout["glass"] + layout["leds"]
    xs0 = min(b[0] for b in boxes)
    zs0 = min(b[2] for b in boxes)
    xs1 = max(b[3] for b in boxes)
    ys1 = max(b[4] for b in boxes)
    zs1 = max(b[5] for b in boxes)
    assert abs(xs0) < 1e-9
    assert abs(xs1 - width) < 1e-9
    assert abs(ys1 - depth) < 1e-9
    assert abs(zs0) < 1e-9
    assert abs(zs1 - height) < 1e-9

    bad = layout_storage_wall(
        [], row_clear, n_rows, depth, thickness,
        plinth_height, plinth_setback,
        door_thickness, door_gap,
        glass_frame, glass_thickness, glass_inset,
        led_thickness, led_depth)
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
        """Prompt for front-left corner and depth, then build the wall unit."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        COLUMN_CLEARS = list(COLUMN_CLEARS_MM)
        ROW_CLEAR = ROW_CLEAR_MM
        DEPTH_MM = 400.0
        THICKNESS_MM = 18.0
        PLINTH_HEIGHT_MM = 40.0
        PLINTH_SETBACK_MM = 15.0
        DOOR_THICKNESS_MM = 18.0
        DOOR_GAP_MM = 2.0
        GLASS_FRAME_MM = 20.0
        GLASS_THICKNESS_MM = 6.0
        GLASS_INSET_MM = 2.0
        LED_THICKNESS_MM = 8.0
        LED_DEPTH_MM = 20.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        # Scale image clears
        column_clears = [c * unit_scale for c in COLUMN_CLEARS]
        row_clear = ROW_CLEAR * unit_scale
        thickness = rs.GetReal("Panel thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        depth = rs.GetReal("Cabinet depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        plinth_height = rs.GetReal(
            "Plinth height", PLINTH_HEIGHT_MM * unit_scale)
        if plinth_height is None or plinth_height < 0.0:
            return

        plinth_setback = PLINTH_SETBACK_MM * unit_scale
        door_thickness = DOOR_THICKNESS_MM * unit_scale
        door_gap = DOOR_GAP_MM * unit_scale
        glass_frame = GLASS_FRAME_MM * unit_scale
        glass_thickness = GLASS_THICKNESS_MM * unit_scale
        glass_inset = GLASS_INSET_MM * unit_scale
        led_thickness = LED_THICKNESS_MM * unit_scale
        led_depth = LED_DEPTH_MM * unit_scale

        width, height = outer_size(
            column_clears, row_clear, N_ROWS, thickness, plinth_height)

        layout = layout_storage_wall(
            column_clears, row_clear, N_ROWS, depth, thickness,
            plinth_height, plinth_setback,
            door_thickness, door_gap,
            glass_frame, glass_thickness, glass_inset,
            led_thickness, led_depth)
        if not layout["carcass"]:
            print("Sizes too small for the storage wall layout.")
            return

        layer_carcass = "Furniture_Carcass"
        layer_doors = "Furniture_Doors"
        layer_glass = "Furniture_Glass"
        layer_led = "Furniture_LED"
        for name in (layer_carcass, layer_doors, layer_glass, layer_led):
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for box in layout["carcass"]:
                _add_box(box, origin, layer_carcass)
            for box in layout["doors"]:
                _add_box(box, origin, layer_doors)
            for box in layout["glass"]:
                _add_box(box, origin, layer_glass)
            for box in layout["leds"]:
                _add_box(box, origin, layer_led)
        finally:
            rs.EnableRedraw(True)

        n_parts = (
            len(layout["carcass"]) + len(layout["doors"])
            + len(layout["glass"]) + len(layout["leds"]))
        print(
            "Storage wall: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f} "
            "(left doors / center glass / right open)".format(
                n_parts, width, height, depth))


def main():
    _self_check_storage_wall_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
