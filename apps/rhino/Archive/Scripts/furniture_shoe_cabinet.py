# -*- coding: utf-8 -*-
"""Ultra-thin tip-out shoe cabinet with pegboard coat rack.

Rhino 7 Python Editor (IronPython 2.7). Inserts at a front-left World-XY
point (width +X, depth +Y, height +Z). Does not delete user input.
Defaults: 1200 x 170 x 2200 mm (120 x 17 x 220 cm).
"""
from __future__ import absolute_import, division, print_function

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

N_TIP_DRAWERS = 3
N_SIDE_DOORS = 2
N_PEG_SHELVES = 2
N_HOOKS = 5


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
        "drawers": [],
        "pegboard": [],
        "holes": [],
        "accessories": [],
    }


def layout_shoe_cabinet(
        width,
        height,
        depth,
        thickness,
        plinth_height,
        plinth_setback,
        base_height,
        side_bay_width,
        door_thickness,
        door_gap,
        frame_reveal,
        peg_spacing,
        peg_hole_radius,
        peg_hole_depth,
        shelf_depth,
        shelf_thickness,
        shelf_width,
        hook_size,
        hook_protrusion):
    """Local AABB / hole layout for the thin shoe + pegboard unit."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or thickness <= 0.0 or plinth_height <= 0.0
            or plinth_setback < 0.0 or base_height <= 0.0
            or side_bay_width <= 0.0 or door_thickness <= 0.0
            or door_gap < 0.0 or frame_reveal < 0.0
            or peg_spacing <= 0.0 or peg_hole_radius <= 0.0
            or peg_hole_depth <= 0.0 or shelf_depth <= 0.0
            or shelf_thickness <= 0.0 or shelf_width <= 0.0
            or hook_size <= 0.0 or hook_protrusion <= 0.0):
        return empty
    if 2.0 * thickness >= width or 2.0 * thickness >= depth:
        return empty
    if plinth_height + base_height >= height:
        return empty
    if side_bay_width + 3.0 * thickness >= width:
        return empty

    t = thickness
    z_floor = plinth_height
    z_base = z_floor + base_height
    if z_base + t >= height:
        return empty

    carcass = []
    doors = []
    drawers = []
    pegboard = []
    holes = []
    accessories = []

    # Plinth
    carcass.append(_box_aabb(
        plinth_setback, plinth_setback, 0.0,
        width - plinth_setback, depth, plinth_height))

    # Full-height side panels + top ledge
    carcass.append(_box_aabb(0.0, 0.0, z_floor, t, depth, height))
    carcass.append(_box_aabb(
        width - t, 0.0, z_floor, width, depth, height))
    carcass.append(_box_aabb(t, 0.0, height - t, width - t, depth, height))

    # Base carcass: bottom, countertop, back, vertical divider
    carcass.append(_box_aabb(t, 0.0, z_floor, width - t, depth, z_floor + t))
    carcass.append(_box_aabb(t, 0.0, z_base - t, width - t, depth, z_base))
    carcass.append(_box_aabb(
        t, depth - t, z_floor + t, width - t, depth, z_base - t))

    x_div = width - t - side_bay_width - t
    if x_div <= t:
        return empty
    carcass.append(_box_aabb(
        x_div, 0.0, z_floor + t, x_div + t, depth - t, z_base - t))

    # Left tip-out drawer fronts (3 equal)
    left_x0 = t + frame_reveal
    left_x1 = x_div - frame_reveal
    left_clear_h = (z_base - t) - (z_floor + t) - (N_TIP_DRAWERS - 1) * door_gap
    if left_clear_h <= 0.0 or left_x1 <= left_x0:
        return empty
    face_h = left_clear_h / float(N_TIP_DRAWERS)
    z = z_floor + t
    for i in range(N_TIP_DRAWERS):
        z1 = z + face_h
        drawers.append(_box_aabb(
            left_x0, 0.0, z, left_x1, door_thickness, z1))
        z = z1 + door_gap

    # Right stacked doors (2 equal)
    right_x0 = x_div + t + frame_reveal
    right_x1 = width - t - frame_reveal
    right_clear_h = (z_base - t) - (z_floor + t) - (N_SIDE_DOORS - 1) * door_gap
    if right_clear_h <= 0.0 or right_x1 <= right_x0:
        return empty
    door_h = right_clear_h / float(N_SIDE_DOORS)
    z = z_floor + t
    for i in range(N_SIDE_DOORS):
        z1 = z + door_h
        doors.append(_box_aabb(
            right_x0, 0.0, z, right_x1, door_thickness, z1))
        z = z1 + door_gap

    # Pegboard back panel (upper zone)
    peg_z0 = z_base
    peg_z1 = height - t
    pegboard.append(_box_aabb(
        t, depth - t, peg_z0, width - t, depth, peg_z1))

    # Hole grid on pegboard front face
    hole_y = depth - t
    margin = peg_spacing
    x_start = t + margin
    x_end = width - t - margin
    z_start = peg_z0 + margin
    z_end = peg_z1 - margin
    if x_end <= x_start or z_end <= z_start:
        return empty
    nx = int((x_end - x_start) / peg_spacing) + 1
    nz = int((z_end - z_start) / peg_spacing) + 1
    for ix in range(nx):
        hx = x_start + ix * peg_spacing
        if hx > x_end + 1e-9:
            break
        for iz in range(nz):
            hz = z_start + iz * peg_spacing
            if hz > z_end + 1e-9:
                break
            # (x, y_front, z, radius, depth_into_board)
            holes.append((hx, hole_y, hz, peg_hole_radius, peg_hole_depth))

    # Floating peg shelves (left side of pegboard)
    shelf_x0 = t + peg_spacing
    shelf_x1 = shelf_x0 + shelf_width
    shelf_zs = [
        peg_z0 + (peg_z1 - peg_z0) * 0.28,
        peg_z0 + (peg_z1 - peg_z0) * 0.55,
    ]
    for sz in shelf_zs[:N_PEG_SHELVES]:
        accessories.append(_box_aabb(
            shelf_x0, depth - t - shelf_depth, sz,
            shelf_x1, depth - t, sz + shelf_thickness))

    # Hooks / pegs across upper pegboard
    hook_z = peg_z0 + (peg_z1 - peg_z0) * 0.72
    hook_span0 = t + peg_spacing * 2.0
    hook_span1 = width - t - peg_spacing * 2.0
    if N_HOOKS > 1:
        hook_step = (hook_span1 - hook_span0) / float(N_HOOKS - 1)
    else:
        hook_step = 0.0
    for i in range(N_HOOKS):
        cx = hook_span0 + i * hook_step
        accessories.append(_box_aabb(
            cx - hook_size * 0.5,
            depth - t - hook_protrusion,
            hook_z - hook_size * 0.5,
            cx + hook_size * 0.5,
            depth - t,
            hook_z + hook_size * 0.5))

    return {
        "carcass": carcass,
        "doors": doors,
        "drawers": drawers,
        "pegboard": pegboard,
        "holes": holes,
        "accessories": accessories,
    }


def _all_boxes(layout):
    boxes = list(layout["carcass"])
    boxes.extend(layout["doors"])
    boxes.extend(layout["drawers"])
    boxes.extend(layout["pegboard"])
    boxes.extend(layout["accessories"])
    return boxes


def _self_check_shoe_cabinet_layout():
    """Default 1200 x 2200 x 170 unit: counts, outer span, invalid empty."""
    width = 1200.0
    height = 2200.0
    depth = 170.0
    thickness = 20.0
    plinth_height = 40.0
    plinth_setback = 10.0
    base_height = 1000.0
    side_bay_width = 280.0
    door_thickness = 12.0
    door_gap = 3.0
    frame_reveal = 4.0
    peg_spacing = 50.0
    peg_hole_radius = 3.0
    peg_hole_depth = 8.0
    shelf_depth = 80.0
    shelf_thickness = 12.0
    shelf_width = 180.0
    hook_size = 14.0
    hook_protrusion = 40.0

    layout = layout_shoe_cabinet(
        width, height, depth, thickness,
        plinth_height, plinth_setback, base_height, side_bay_width,
        door_thickness, door_gap, frame_reveal,
        peg_spacing, peg_hole_radius, peg_hole_depth,
        shelf_depth, shelf_thickness, shelf_width,
        hook_size, hook_protrusion)

    assert len(layout["drawers"]) == N_TIP_DRAWERS
    assert len(layout["doors"]) == N_SIDE_DOORS
    assert len(layout["pegboard"]) == 1
    assert len(layout["accessories"]) == N_PEG_SHELVES + N_HOOKS
    assert len(layout["holes"]) > 20
    assert layout["carcass"]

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
    assert abs(ys1 - depth) < 1e-9
    assert abs(zs0) < 1e-9
    assert abs(zs1 - height) < 1e-9
    for b in boxes:
        assert b[3] - b[0] > 0.0
        assert b[4] - b[1] > 0.0
        assert b[5] - b[2] > 0.0
    for h in layout["holes"]:
        assert h[3] > 0.0 and h[4] > 0.0

    bad = layout_shoe_cabinet(
        0.0, height, depth, thickness,
        plinth_height, plinth_setback, base_height, side_bay_width,
        door_thickness, door_gap, frame_reveal,
        peg_spacing, peg_hole_radius, peg_hole_depth,
        shelf_depth, shelf_thickness, shelf_width,
        hook_size, hook_protrusion)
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

    def _add_hole(hole, origin, layer):
        # Shallow cylinder into pegboard along -Y (World YZ plane extruded -Y)
        hx, hy, hz, radius, hdepth = hole
        start = _world_pt(origin, hx, hy, hz)
        # Plane normal = -Y so extrusion goes into the board
        base = rs.MovePlane(rs.WorldZXPlane(), start)
        obj_id = rs.AddCylinder(base, hdepth, radius)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for front-left corner and sizes, then build the cabinet."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        WIDTH_MM = 1200.0
        HEIGHT_MM = 2200.0
        DEPTH_MM = 170.0
        THICKNESS_MM = 20.0
        PLINTH_HEIGHT_MM = 40.0
        PLINTH_SETBACK_MM = 10.0
        BASE_HEIGHT_MM = 1000.0
        SIDE_BAY_WIDTH_MM = 280.0
        DOOR_THICKNESS_MM = 12.0
        DOOR_GAP_MM = 3.0
        FRAME_REVEAL_MM = 4.0
        PEG_SPACING_MM = 50.0
        PEG_HOLE_RADIUS_MM = 3.0
        PEG_HOLE_DEPTH_MM = 8.0
        SHELF_DEPTH_MM = 80.0
        SHELF_THICKNESS_MM = 12.0
        SHELF_WIDTH_MM = 180.0
        HOOK_SIZE_MM = 14.0
        HOOK_PROTRUSION_MM = 40.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        width = rs.GetReal("Cabinet width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Cabinet height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Cabinet depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        base_height = rs.GetReal(
            "Lower cabinet height (above plinth)",
            BASE_HEIGHT_MM * unit_scale)
        if base_height is None or base_height <= 0.0:
            return
        side_bay_width = rs.GetReal(
            "Right bay clear width", SIDE_BAY_WIDTH_MM * unit_scale)
        if side_bay_width is None or side_bay_width <= 0.0:
            return

        thickness = THICKNESS_MM * unit_scale
        plinth_height = PLINTH_HEIGHT_MM * unit_scale
        plinth_setback = PLINTH_SETBACK_MM * unit_scale
        door_thickness = DOOR_THICKNESS_MM * unit_scale
        door_gap = DOOR_GAP_MM * unit_scale
        frame_reveal = FRAME_REVEAL_MM * unit_scale
        peg_spacing = PEG_SPACING_MM * unit_scale
        peg_hole_radius = PEG_HOLE_RADIUS_MM * unit_scale
        peg_hole_depth = PEG_HOLE_DEPTH_MM * unit_scale
        shelf_depth = SHELF_DEPTH_MM * unit_scale
        shelf_thickness = SHELF_THICKNESS_MM * unit_scale
        shelf_width = SHELF_WIDTH_MM * unit_scale
        hook_size = HOOK_SIZE_MM * unit_scale
        hook_protrusion = HOOK_PROTRUSION_MM * unit_scale

        layout = layout_shoe_cabinet(
            width, height, depth, thickness,
            plinth_height, plinth_setback, base_height, side_bay_width,
            door_thickness, door_gap, frame_reveal,
            peg_spacing, peg_hole_radius, peg_hole_depth,
            shelf_depth, shelf_thickness, shelf_width,
            hook_size, hook_protrusion)
        if not layout["carcass"]:
            print("Sizes too small for the shoe cabinet layout.")
            return

        layer_carcass = "Furniture_Carcass"
        layer_doors = "Furniture_Doors"
        layer_drawers = "Furniture_Drawers"
        layer_peg = "Furniture_Pegboard"
        layer_acc = "Furniture_Hardware"
        for name in (
                layer_carcass, layer_doors, layer_drawers,
                layer_peg, layer_acc):
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for box in layout["carcass"]:
                _add_box(box, origin, layer_carcass)
            for box in layout["doors"]:
                _add_box(box, origin, layer_doors)
            for box in layout["drawers"]:
                _add_box(box, origin, layer_drawers)
            for box in layout["pegboard"]:
                _add_box(box, origin, layer_peg)
            for hole in layout["holes"]:
                _add_hole(hole, origin, layer_peg)
            for box in layout["accessories"]:
                _add_box(box, origin, layer_acc)
        finally:
            rs.EnableRedraw(True)

        n_parts = (
            len(layout["carcass"]) + len(layout["doors"])
            + len(layout["drawers"]) + len(layout["pegboard"])
            + len(layout["holes"]) + len(layout["accessories"]))
        print(
            "Shoe cabinet: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}".format(
                n_parts, width, height, depth))


def main():
    _self_check_shoe_cabinet_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
