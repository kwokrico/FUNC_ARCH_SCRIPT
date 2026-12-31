# -*- coding: utf-8 -*-
"""Laundry unit: washer niche + sink base + 3-door upper. Depth 600 from section.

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

N_UPPER_DOORS = 3
N_UPPER_SHELVES = 3


def _box_aabb(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "carcass": [],
        "interior": [],
        "doors": [],
        "handles": [],
        "rods": [],
    }


def layout_laundry(
        width, height, depth, thickness,
        plinth_height, plinth_setback,
        washer_width, base_height, gap_height, upper_height,
        door_thickness, door_gap,
        handle_width, handle_depth, handle_height,
        rod_diameter, rod_drop, rod_y_inset,
        n_upper_shelves):
    """AABB layout for washer+sink base and 3-door upper cabinet."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or thickness <= 0.0 or plinth_height < 0.0
            or plinth_setback < 0.0 or washer_width <= 0.0
            or base_height <= 0.0 or gap_height <= 0.0
            or upper_height <= 0.0 or door_thickness <= 0.0
            or door_gap < 0.0 or handle_width <= 0.0
            or handle_depth <= 0.0 or handle_height <= 0.0
            or rod_diameter <= 0.0 or n_upper_shelves < 0):
        return empty
    t = thickness
    if 2.0 * t >= width or 2.0 * t >= depth:
        return empty
    if washer_width + t >= width:
        return empty
    expected = plinth_height + base_height + gap_height + upper_height
    if abs(expected - height) > 1e-6 and height < expected:
        return empty

    sink_width = width - washer_width
    z0 = plinth_height
    z_counter = z0 + base_height
    z_upper0 = z_counter + gap_height
    z_top = z_upper0 + upper_height
    if abs(z_top - height) > 1e-6:
        # Scale upper to match prompted overall height
        z_top = height
        upper_height = z_top - z_upper0
        if upper_height <= 0.0:
            return empty

    carcass = []
    interior = []
    doors = []
    handles = []
    rods = []

    if plinth_height > 0.0:
        carcass.append(_box_aabb(
            plinth_setback, plinth_setback, 0.0,
            width - plinth_setback, depth, plinth_height))

    # Full-height sides + top + back (upper + base continuous sides)
    carcass.append(_box_aabb(0.0, 0.0, z0, t, depth, z_top))
    carcass.append(_box_aabb(width - t, 0.0, z0, width, depth, z_top))
    carcass.append(_box_aabb(t, 0.0, z_top - t, width - t, depth, z_top))
    carcass.append(_box_aabb(
        t, depth - t, z0, width - t, depth, z_top - t))

    # Base bottom + counter + vertical divider
    carcass.append(_box_aabb(t, 0.0, z0, width - t, depth - t, z0 + t))
    carcass.append(_box_aabb(
        t, 0.0, z_counter - t, width - t, depth - t, z_counter))
    x_div = washer_width
    carcass.append(_box_aabb(
        x_div - t * 0.5, 0.0, z0 + t,
        x_div + t * 0.5, depth - t, z_counter - t))

    # Sink door (right bay)
    dx0 = x_div + t * 0.5 + door_gap
    dx1 = width - t - door_gap
    dz0 = z0 + t + door_gap
    dz1 = z_counter - t - door_gap
    if dx1 > dx0 and dz1 > dz0:
        doors.append(_box_aabb(
            dx0, 0.0, dz0, dx1, door_thickness, dz1))
        hx = dx0 + handle_width
        hz = 0.5 * (dz0 + dz1)
        handles.append(_box_aabb(
            hx, -handle_depth, hz - 0.5 * handle_height,
            hx + handle_width, 0.0, hz + 0.5 * handle_height))

    # Upper cabinet floor + vertical dividers for 3 doors + shelves
    carcass.append(_box_aabb(
        t, 0.0, z_upper0, width - t, depth - t, z_upper0 + t))
    clear_w = width - 2.0 * t
    bay = clear_w / float(N_UPPER_DOORS)
    for i in range(1, N_UPPER_DOORS):
        x = t + i * bay - 0.5 * t
        carcass.append(_box_aabb(
            x, 0.0, z_upper0 + t, x + t, depth - t, z_top - t))

    shelf_clear = upper_height - 2.0 * t
    if n_upper_shelves > 0 and shelf_clear > 0.0:
        step = shelf_clear / float(n_upper_shelves + 1)
        for i in range(1, n_upper_shelves + 1):
            zs = z_upper0 + t + i * step - 0.5 * t
            interior.append(_box_aabb(
                t, 0.0, zs, width - t, depth - t, zs + t))

    for i in range(N_UPPER_DOORS):
        ux0 = t + i * bay + door_gap
        ux1 = t + (i + 1) * bay - door_gap
        uz0 = z_upper0 + t + door_gap
        uz1 = z_top - t - door_gap
        if ux1 > ux0 and uz1 > uz0:
            doors.append(_box_aabb(
                ux0, 0.0, uz0, ux1, door_thickness, uz1))
            hx = ux0 + handle_width
            if i == N_UPPER_DOORS - 1:
                hx = ux1 - 2.0 * handle_width
            handles.append(_box_aabb(
                hx, -handle_depth, uz0,
                hx + handle_width, 0.0, uz0 + handle_height))

    # Hanging rod above washer
    rod_r = rod_diameter * 0.5
    rod_z = z_upper0 - rod_drop
    rod_y = depth - t - rod_y_inset
    if rod_z > z_counter and washer_width > 2.0 * t:
        rods.append((
            t, rod_y, rod_z,
            washer_width - t, rod_r))

    return {
        "carcass": carcass,
        "interior": interior,
        "doors": doors,
        "handles": handles,
        "rods": rods,
    }


def _all_boxes(layout):
    boxes = list(layout["carcass"])
    boxes.extend(layout["interior"])
    boxes.extend(layout["doors"])
    boxes.extend(layout["handles"])
    return boxes


def _self_check():
    width = 1280.0
    depth = 600.0
    thickness = 18.0
    plinth = 50.0
    washer_w = 680.0
    base_h = 900.0
    gap_h = 750.0
    upper_h = 900.0
    height = plinth + base_h + gap_h + upper_h
    layout = layout_laundry(
        width, height, depth, thickness,
        plinth, 20.0, washer_w, base_h, gap_h, upper_h,
        18.0, 2.0, 12.0, 20.0, 200.0, 25.0, 80.0, 200.0,
        N_UPPER_SHELVES)
    assert layout["carcass"]
    assert len(layout["doors"]) == 1 + N_UPPER_DOORS
    assert len(layout["interior"]) == N_UPPER_SHELVES
    assert len(layout["rods"]) == 1
    boxes = _all_boxes(layout)
    assert abs(min(b[0] for b in boxes)) < 1e-9
    assert abs(max(b[3] for b in boxes) - width) < 1e-9
    assert abs(max(b[5] for b in boxes) - height) < 1e-9
    bad = layout_laundry(
        0.0, height, depth, thickness,
        plinth, 20.0, washer_w, base_h, gap_h, upper_h,
        18.0, 2.0, 12.0, 20.0, 200.0, 25.0, 80.0, 200.0,
        N_UPPER_SHELVES)
    assert bad == _empty_layout()


if HAS_RHINO:

    def ensure_layer(name):
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _world_pt(origin, x, y, z):
        return (origin[0] + x, origin[1] + y, origin[2] + z)

    def _add_box(box, origin, layer):
        x0, y0, z0, x1, y1, z1 = box
        corners = [
            _world_pt(origin, x0, y0, z0),
            _world_pt(origin, x1, y0, z0),
            _world_pt(origin, x1, y1, z0),
            _world_pt(origin, x0, y1, z0),
            _world_pt(origin, x0, y0, z1),
            _world_pt(origin, x1, y0, z1),
            _world_pt(origin, x1, y1, z1),
            _world_pt(origin, x0, y1, z1),
        ]
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def _add_rod(rod, origin, layer):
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
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        WIDTH_MM = 1280.0
        DEPTH_MM = 600.0
        THICKNESS_MM = 18.0
        PLINTH_HEIGHT_MM = 50.0
        PLINTH_SETBACK_MM = 20.0
        WASHER_WIDTH_MM = 680.0
        BASE_HEIGHT_MM = 900.0
        GAP_HEIGHT_MM = 750.0
        UPPER_HEIGHT_MM = 900.0
        DOOR_THICKNESS_MM = 18.0
        DOOR_GAP_MM = 2.0
        HANDLE_WIDTH_MM = 12.0
        HANDLE_DEPTH_MM = 20.0
        HANDLE_HEIGHT_MM = 200.0
        ROD_DIAMETER_MM = 25.0
        ROD_DROP_MM = 80.0
        ROD_Y_INSET_MM = 200.0

        HEIGHT_MM = (
            PLINTH_HEIGHT_MM + BASE_HEIGHT_MM
            + GAP_HEIGHT_MM + UPPER_HEIGHT_MM)

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        width = rs.GetReal("Unit width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Unit height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Unit depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Panel thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return

        plinth_height = PLINTH_HEIGHT_MM * unit_scale
        plinth_setback = PLINTH_SETBACK_MM * unit_scale
        washer_width = WASHER_WIDTH_MM * unit_scale * (width / (WIDTH_MM * unit_scale))
        base_height = BASE_HEIGHT_MM * unit_scale
        gap_height = GAP_HEIGHT_MM * unit_scale
        upper_height = UPPER_HEIGHT_MM * unit_scale
        # Scale vertical zones to prompted height
        scale_z = height / (HEIGHT_MM * unit_scale)
        base_height *= scale_z
        gap_height *= scale_z
        upper_height *= scale_z
        plinth_height *= scale_z

        layout = layout_laundry(
            width, height, depth, thickness,
            plinth_height, plinth_setback,
            washer_width, base_height, gap_height, upper_height,
            DOOR_THICKNESS_MM * unit_scale, DOOR_GAP_MM * unit_scale,
            HANDLE_WIDTH_MM * unit_scale, HANDLE_DEPTH_MM * unit_scale,
            HANDLE_HEIGHT_MM * unit_scale,
            ROD_DIAMETER_MM * unit_scale, ROD_DROP_MM * unit_scale,
            ROD_Y_INSET_MM * unit_scale, N_UPPER_SHELVES)
        if not layout["carcass"]:
            print("Sizes too small for laundry layout.")
            return

        layers = {
            "carcass": "Laundry_Carcass",
            "interior": "Laundry_Interior",
            "doors": "Laundry_Doors",
            "handles": "Laundry_Hardware",
            "rods": "Laundry_Hardware",
        }
        for name in set(layers.values()):
            ensure_layer(name)

        rs.EnableRedraw(False)
        try:
            for box in layout["carcass"]:
                _add_box(box, origin, layers["carcass"])
            for box in layout["interior"]:
                _add_box(box, origin, layers["interior"])
            for box in layout["doors"]:
                _add_box(box, origin, layers["doors"])
            for box in layout["handles"]:
                _add_box(box, origin, layers["handles"])
            for rod in layout["rods"]:
                _add_rod(rod, origin, layers["rods"])
        finally:
            rs.EnableRedraw(True)
        print("Laundry washer+sink+upper built.")


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
