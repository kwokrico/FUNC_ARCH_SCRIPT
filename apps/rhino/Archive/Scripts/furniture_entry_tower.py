# -*- coding: utf-8 -*-
"""Tall entry tower: top door, mid hooks/shelves, three drawers.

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

N_DRAWERS = 3
N_SIDE_SHELVES = 2
N_HOOKS = 3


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
        "doors": [],
        "drawers": [],
        "handles": [],
        "hooks": [],
    }


def layout_entry_tower(
        width,
        height,
        depth,
        thickness,
        plinth_height,
        plinth_setback,
        top_zone_height,
        drawer_zone_height,
        side_shelf_width,
        door_thickness,
        drawer_front_thickness,
        door_pull_width,
        door_pull_depth,
        door_pull_height,
        drawer_pull_width,
        drawer_pull_height,
        drawer_pull_depth,
        hook_size,
        hook_protrusion,
        hook_drop):
    """Local AABB parts for the entry tower. Empty lists if sizes invalid."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or thickness <= 0.0 or plinth_height <= 0.0
            or plinth_setback < 0.0 or top_zone_height <= 0.0
            or drawer_zone_height <= 0.0 or side_shelf_width <= 0.0
            or door_thickness <= 0.0 or drawer_front_thickness <= 0.0
            or door_pull_width <= 0.0 or door_pull_depth <= 0.0
            or door_pull_height <= 0.0 or drawer_pull_width <= 0.0
            or drawer_pull_height <= 0.0 or drawer_pull_depth <= 0.0
            or hook_size <= 0.0 or hook_protrusion <= 0.0
            or hook_drop <= 0.0):
        return empty

    t = thickness
    if 2.0 * t >= width or 2.0 * t >= depth:
        return empty
    if plinth_height + t >= height:
        return empty

    z_floor = plinth_height
    z_carcass_bot = z_floor
    # Zone split measured from overall height (top down / bottom up)
    z_top_split = height - top_zone_height
    z_drawer_top = z_floor + drawer_zone_height
    if z_top_split <= z_drawer_top + t:
        return empty
    if z_drawer_top <= z_floor + t:
        return empty
    if side_shelf_width + 2.0 * t >= width:
        return empty

    carcass = []
    interior = []
    doors = []
    drawers = []
    handles = []
    hooks = []

    # Plinth
    carcass.append(_box_aabb(
        plinth_setback, plinth_setback, 0.0,
        width - plinth_setback, depth, plinth_height))

    # Outer carcass: sides, top, bottom deck above plinth, back
    carcass.append(_box_aabb(0.0, 0.0, z_floor, t, depth, height))
    carcass.append(_box_aabb(
        width - t, 0.0, z_floor, width, depth, height))
    carcass.append(_box_aabb(t, 0.0, z_floor, width - t, depth, z_floor + t))
    carcass.append(_box_aabb(t, 0.0, height - t, width - t, depth, height))
    carcass.append(_box_aabb(
        t, depth - t, z_floor + t, width - t, depth, height - t))

    # Horizontal dividers: above drawers, below top cabinet
    carcass.append(_box_aabb(
        t, 0.0, z_drawer_top - t, width - t, depth - t, z_drawer_top))
    carcass.append(_box_aabb(
        t, 0.0, z_top_split, width - t, depth - t, z_top_split + t))

    # Mid: left shelf column divider
    x_shelf_div = t + side_shelf_width
    carcass.append(_box_aabb(
        x_shelf_div, 0.0, z_drawer_top,
        x_shelf_div + t, depth - t, z_top_split))

    # Side shelf boards (N_SIDE_SHELVES boards => N_SIDE_SHELVES+1 openings)
    mid_clear_h = z_top_split - z_drawer_top
    n_side_openings = N_SIDE_SHELVES + 1
    side_open = (mid_clear_h - N_SIDE_SHELVES * t) / float(n_side_openings)
    if side_open <= 0.0:
        return empty
    z = z_drawer_top
    for _ in range(N_SIDE_SHELVES):
        z = z + side_open
        interior.append(_box_aabb(
            t, 0.0, z, x_shelf_div, depth - t, z + t))
        z = z + t

    # Top cabinet door (cream panel) with right-edge finger pull notch
    door_z0 = z_top_split + t
    door_z1 = height - t
    door_x0 = t
    door_x1 = width - t
    if door_z1 <= door_z0 or door_x1 <= door_x0:
        return empty
    doors.append(_box_aabb(
        door_x0, 0.0, door_z0,
        door_x1, door_thickness, door_z1))
    # Recessed vertical pull carved into door front (thin void box as handle part)
    pull_z0 = door_z0 + (door_z1 - door_z0 - door_pull_height) * 0.5
    pull_z1 = pull_z0 + door_pull_height
    handles.append(_box_aabb(
        door_x1 - door_pull_width, 0.0, pull_z0,
        door_x1, door_pull_depth, pull_z1))

    # Three equal drawers
    drawer_inner_h = z_drawer_top - t - (z_floor + t)
    # Equal drawer faces with thickness rails between them
    face_clear = drawer_inner_h - (N_DRAWERS - 1) * t
    if face_clear <= 0.0:
        return empty
    face_h = face_clear / float(N_DRAWERS)
    if face_h <= 2.0 * drawer_pull_height:
        return empty
    z = z_floor + t
    for i in range(N_DRAWERS):
        dz0 = z
        dz1 = z + face_h
        drawers.append(_box_aabb(
            t, 0.0, dz0, width - t, drawer_front_thickness, dz1))
        # Smile / crescent approximated as wide shallow recess at top of face
        px0 = t + (width - 2.0 * t - drawer_pull_width) * 0.5
        px1 = px0 + drawer_pull_width
        handles.append(_box_aabb(
            px0, 0.0, dz1 - drawer_pull_height,
            px1, drawer_pull_depth, dz1))
        z = dz1
        if i < N_DRAWERS - 1:
            # Divider rail between drawers
            interior.append(_box_aabb(
                t, drawer_front_thickness, z,
                width - t, depth - t, z + t))
            z = z + t

    # Hooks on mid nook backboard
    nook_x0 = x_shelf_div + t
    nook_x1 = width - t
    nook_w = nook_x1 - nook_x0
    if nook_w <= 0.0:
        return empty
    hook_z = z_top_split - hook_drop
    hook_y1 = depth - t
    hook_y0 = hook_y1 - hook_protrusion
    margin = nook_w / float(N_HOOKS + 1)
    for i in range(N_HOOKS):
        cx = nook_x0 + margin * float(i + 1)
        hooks.append(_box_aabb(
            cx - hook_size * 0.5, hook_y0, hook_z - hook_size * 0.5,
            cx + hook_size * 0.5, hook_y1, hook_z + hook_size * 0.5))

    return {
        "carcass": carcass,
        "interior": interior,
        "doors": doors,
        "drawers": drawers,
        "handles": handles,
        "hooks": hooks,
    }


def _all_boxes(layout):
    boxes = list(layout["carcass"])
    boxes.extend(layout["interior"])
    boxes.extend(layout["doors"])
    boxes.extend(layout["drawers"])
    boxes.extend(layout["handles"])
    boxes.extend(layout["hooks"])
    return boxes


def _self_check_entry_tower_layout():
    """Default 400 x 2400 x 600 tower: counts, outer span, invalid empty."""
    width = 400.0
    height = 2400.0
    depth = 600.0
    thickness = 18.0
    plinth_height = 60.0
    plinth_setback = 20.0
    top_zone_height = 420.0
    drawer_zone_height = 780.0
    side_shelf_width = 100.0
    door_thickness = 18.0
    drawer_front_thickness = 18.0
    door_pull_width = 12.0
    door_pull_depth = 8.0
    door_pull_height = 80.0
    drawer_pull_width = 120.0
    drawer_pull_height = 18.0
    drawer_pull_depth = 8.0
    hook_size = 16.0
    hook_protrusion = 30.0
    hook_drop = 80.0

    layout = layout_entry_tower(
        width, height, depth, thickness,
        plinth_height, plinth_setback,
        top_zone_height, drawer_zone_height, side_shelf_width,
        door_thickness, drawer_front_thickness,
        door_pull_width, door_pull_depth, door_pull_height,
        drawer_pull_width, drawer_pull_height, drawer_pull_depth,
        hook_size, hook_protrusion, hook_drop)

    assert len(layout["doors"]) == 1
    assert len(layout["drawers"]) == N_DRAWERS
    assert len(layout["hooks"]) == N_HOOKS
    # 1 door pull + 3 drawer pulls
    assert len(layout["handles"]) == 1 + N_DRAWERS
    # 2 side shelves + 2 inter-drawer rails
    assert len(layout["interior"]) == N_SIDE_SHELVES + (N_DRAWERS - 1)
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

    bad = layout_entry_tower(
        0.0, height, depth, thickness,
        plinth_height, plinth_setback,
        top_zone_height, drawer_zone_height, side_shelf_width,
        door_thickness, drawer_front_thickness,
        door_pull_width, door_pull_depth, door_pull_height,
        drawer_pull_width, drawer_pull_height, drawer_pull_depth,
        hook_size, hook_protrusion, hook_drop)
    assert bad == _empty_layout()

    tiny = layout_entry_tower(
        50.0, 100.0, depth, thickness,
        plinth_height, plinth_setback,
        top_zone_height, drawer_zone_height, side_shelf_width,
        door_thickness, drawer_front_thickness,
        door_pull_width, door_pull_depth, door_pull_height,
        drawer_pull_width, drawer_pull_height, drawer_pull_depth,
        hook_size, hook_protrusion, hook_drop)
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

    def generate():
        """Prompt for front-left corner and sizes, then build the tower."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        HEIGHT_MM = 2400.0
        WIDTH_MM = 400.0
        DEPTH_MM = 600.0
        THICKNESS_MM = 18.0
        PLINTH_HEIGHT_MM = 60.0
        PLINTH_SETBACK_MM = 20.0
        TOP_ZONE_HEIGHT_MM = 420.0
        DRAWER_ZONE_HEIGHT_MM = 780.0
        SIDE_SHELF_WIDTH_MM = 100.0
        DOOR_THICKNESS_MM = 18.0
        DRAWER_FRONT_THICKNESS_MM = 18.0
        DOOR_PULL_WIDTH_MM = 12.0
        DOOR_PULL_DEPTH_MM = 8.0
        DOOR_PULL_HEIGHT_MM = 80.0
        DRAWER_PULL_WIDTH_MM = 120.0
        DRAWER_PULL_HEIGHT_MM = 18.0
        DRAWER_PULL_DEPTH_MM = 8.0
        HOOK_SIZE_MM = 16.0
        HOOK_PROTRUSION_MM = 30.0
        HOOK_DROP_MM = 80.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        height = rs.GetReal("Tower height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        width = rs.GetReal("Tower width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        depth = rs.GetReal("Tower depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Panel thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        plinth_height = rs.GetReal(
            "Plinth height", PLINTH_HEIGHT_MM * unit_scale)
        if plinth_height is None or plinth_height <= 0.0:
            return
        top_zone_height = rs.GetReal(
            "Top cabinet zone height", TOP_ZONE_HEIGHT_MM * unit_scale)
        if top_zone_height is None or top_zone_height <= 0.0:
            return
        drawer_zone_height = rs.GetReal(
            "Drawer zone height (above plinth)",
            DRAWER_ZONE_HEIGHT_MM * unit_scale)
        if drawer_zone_height is None or drawer_zone_height <= 0.0:
            return

        plinth_setback = PLINTH_SETBACK_MM * unit_scale
        side_shelf_width = SIDE_SHELF_WIDTH_MM * unit_scale
        door_thickness = DOOR_THICKNESS_MM * unit_scale
        drawer_front_thickness = DRAWER_FRONT_THICKNESS_MM * unit_scale
        door_pull_width = DOOR_PULL_WIDTH_MM * unit_scale
        door_pull_depth = DOOR_PULL_DEPTH_MM * unit_scale
        door_pull_height = DOOR_PULL_HEIGHT_MM * unit_scale
        drawer_pull_width = DRAWER_PULL_WIDTH_MM * unit_scale
        drawer_pull_height = DRAWER_PULL_HEIGHT_MM * unit_scale
        drawer_pull_depth = DRAWER_PULL_DEPTH_MM * unit_scale
        hook_size = HOOK_SIZE_MM * unit_scale
        hook_protrusion = HOOK_PROTRUSION_MM * unit_scale
        hook_drop = HOOK_DROP_MM * unit_scale

        layout = layout_entry_tower(
            width, height, depth, thickness,
            plinth_height, plinth_setback,
            top_zone_height, drawer_zone_height, side_shelf_width,
            door_thickness, drawer_front_thickness,
            door_pull_width, door_pull_depth, door_pull_height,
            drawer_pull_width, drawer_pull_height, drawer_pull_depth,
            hook_size, hook_protrusion, hook_drop)
        if not layout["carcass"]:
            print("Sizes too small for the entry tower layout.")
            return

        layer_carcass = "Shelf_Carcass"
        layer_interior = "Shelf_Interior"
        layer_doors = "Shelf_Doors"
        layer_drawers = "Shelf_Drawers"
        layer_hardware = "Shelf_Hardware"
        for name in (
                layer_carcass, layer_interior, layer_doors,
                layer_drawers, layer_hardware):
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for box in layout["carcass"]:
                _add_box(box, origin, layer_carcass)
            for box in layout["interior"]:
                _add_box(box, origin, layer_interior)
            for box in layout["doors"]:
                _add_box(box, origin, layer_doors)
            for box in layout["drawers"]:
                _add_box(box, origin, layer_drawers)
            for box in layout["handles"]:
                _add_box(box, origin, layer_hardware)
            for box in layout["hooks"]:
                _add_box(box, origin, layer_hardware)
        finally:
            rs.EnableRedraw(True)

        n_parts = (
            len(layout["carcass"]) + len(layout["interior"])
            + len(layout["doors"]) + len(layout["drawers"])
            + len(layout["handles"]) + len(layout["hooks"]))
        print(
            "Entry tower: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}".format(
                n_parts, width, height, depth))


def main():
    _self_check_entry_tower_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
