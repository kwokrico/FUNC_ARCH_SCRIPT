# -*- coding: utf-8 -*-
"""Two-drawer nightstand with tray top and rounded vertical corners.

Rhino 7 Python Editor (IronPython 2.7). Inserts at a front-left World-XY
point (width +X, depth +Y, height +Z). Does not delete user input.
Image defaults: 500 W x 400 D x 500 H mm (width options 400/450/500).
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

N_DRAWERS = 2


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "base": [],
        "drawers": [],
        "bands": [],
        "tray": [],
        "hardware": [],
        "corner_radius": 0.0,
    }


def layout_nightstand(
        width,
        height,
        depth,
        plinth_height,
        plinth_setback,
        band_thickness,
        tray_lip_height,
        tray_recess,
        tray_wall,
        corner_radius,
        keypad_width,
        keypad_height,
        keypad_depth,
        keypad_z_ratio):
    """Local AABB nightstand parts. Empty if sizes invalid."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or plinth_height <= 0.0 or plinth_setback < 0.0
            or band_thickness <= 0.0 or tray_lip_height <= 0.0
            or tray_recess <= 0.0 or tray_wall <= 0.0
            or corner_radius <= 0.0 or keypad_width <= 0.0
            or keypad_height <= 0.0 or keypad_depth <= 0.0
            or keypad_z_ratio <= 0.0 or keypad_z_ratio >= 1.0):
        return empty
    if 2.0 * corner_radius >= min(width, depth):
        return empty
    if tray_recess >= tray_lip_height:
        return empty

    # Stack: plinth + drawer + band + drawer + band + tray lip
    # Two equal drawers share remaining height after fixed parts
    fixed = (
        plinth_height
        + 2.0 * band_thickness
        + tray_lip_height)
    if fixed >= height:
        return empty
    drawer_h = (height - fixed) / float(N_DRAWERS)
    if drawer_h <= 0.0:
        return empty

    base = []
    drawers = []
    bands = []
    tray = []
    hardware = []

    # Recessed plinth
    base.append(_box_aabb(
        plinth_setback, plinth_setback, 0.0,
        width - plinth_setback, depth - plinth_setback, plinth_height))

    z = plinth_height
    # Bottom drawer
    drawers.append(_box_aabb(0.0, 0.0, z, width, depth, z + drawer_h))
    # Keypad on bottom drawer front
    kx0 = (width - keypad_width) * 0.5
    kx1 = kx0 + keypad_width
    kz0 = z + drawer_h * keypad_z_ratio - keypad_height * 0.5
    kz1 = kz0 + keypad_height
    if kz0 < z:
        kz0 = z + drawer_h * 0.1
        kz1 = kz0 + keypad_height
    if kz1 > z + drawer_h:
        kz1 = z + drawer_h - drawer_h * 0.1
        kz0 = kz1 - keypad_height
    hardware.append(_box_aabb(
        kx0, -keypad_depth, kz0, kx1, 0.0, kz1))
    z = z + drawer_h

    # Mid band
    bands.append(_box_aabb(0.0, 0.0, z, width, depth, z + band_thickness))
    z = z + band_thickness

    # Top drawer
    drawers.append(_box_aabb(0.0, 0.0, z, width, depth, z + drawer_h))
    z = z + drawer_h

    # Upper band under tray
    bands.append(_box_aabb(0.0, 0.0, z, width, depth, z + band_thickness))
    z = z + band_thickness

    # Tray outer solid + inner cutter (boolean recess in Rhino)
    tray.append(_box_aabb(0.0, 0.0, z, width, depth, z + tray_lip_height))
    if width > 2.0 * tray_wall and depth > 2.0 * tray_wall:
        cut_z0 = z + (tray_lip_height - tray_recess)
        cut_z1 = z + tray_lip_height + tray_recess  # poke through top
        tray.append(_box_aabb(
            tray_wall, tray_wall, cut_z0,
            width - tray_wall, depth - tray_wall, cut_z1))

    return {
        "base": base,
        "drawers": drawers,
        "bands": bands,
        "tray": tray,
        "hardware": hardware,
        "corner_radius": corner_radius,
    }


def _all_boxes(layout):
    boxes = list(layout["base"])
    boxes.extend(layout["drawers"])
    boxes.extend(layout["bands"])
    boxes.extend(layout["tray"])
    boxes.extend(layout["hardware"])
    return boxes


def _self_check_nightstand_layout():
    """Default 500 x 400 x 500 nightstand: counts, outer span, invalid empty."""
    width = 500.0
    height = 500.0
    depth = 400.0
    plinth_height = 25.0
    plinth_setback = 15.0
    band_thickness = 10.0
    tray_lip_height = 40.0
    tray_recess = 15.0
    tray_wall = 12.0
    corner_radius = 40.0
    keypad_width = 28.0
    keypad_height = 55.0
    keypad_depth = 4.0
    keypad_z_ratio = 0.55

    layout = layout_nightstand(
        width, height, depth,
        plinth_height, plinth_setback, band_thickness,
        tray_lip_height, tray_recess, tray_wall, corner_radius,
        keypad_width, keypad_height, keypad_depth, keypad_z_ratio)

    assert len(layout["base"]) == 1
    assert len(layout["drawers"]) == N_DRAWERS
    assert len(layout["bands"]) == 2
    assert len(layout["tray"]) == 2
    assert len(layout["hardware"]) == 1
    assert abs(layout["corner_radius"] - corner_radius) < 1e-9

    boxes = _all_boxes(layout)
    # Keypad protrudes in -Y; body spans 0..W, 0..D, 0..H
    body = layout["base"] + layout["drawers"] + layout["bands"] + layout["tray"][:1]
    xs0 = min(b[0] for b in body)
    ys0 = min(b[1] for b in body)
    zs0 = min(b[2] for b in body)
    xs1 = max(b[3] for b in body)
    ys1 = max(b[4] for b in body)
    zs1 = max(b[5] for b in body)
    assert abs(xs0) < 1e-9 or xs0 >= 0.0
    assert abs(xs1 - width) < 1e-9
    assert ys0 >= 0.0
    assert abs(ys1 - depth) < 1e-9
    assert abs(zs0) < 1e-9
    assert abs(zs1 - height) < 1e-9

    # Equal drawer heights
    d0 = layout["drawers"][0]
    d1 = layout["drawers"][1]
    assert abs((d0[5] - d0[2]) - (d1[5] - d1[2])) < 1e-9

    for b in boxes:
        assert b[3] - b[0] > 0.0
        assert b[4] - b[1] > 0.0
        assert b[5] - b[2] > 0.0

    bad = layout_nightstand(
        0.0, height, depth,
        plinth_height, plinth_setback, band_thickness,
        tray_lip_height, tray_recess, tray_wall, corner_radius,
        keypad_width, keypad_height, keypad_depth, keypad_z_ratio)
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

    def _rounded_rect_polyline(origin, x0, y0, x1, y1, z, radius):
        """Closed polyline at z with all four corners filleted."""
        r = radius
        if r <= 0.0:
            pts = [
                _world_pt(origin, x0, y0, z),
                _world_pt(origin, x1, y0, z),
                _world_pt(origin, x1, y1, z),
                _world_pt(origin, x0, y1, z),
                _world_pt(origin, x0, y0, z),
            ]
            return rs.AddPolyline(pts)

        n_arc = 6
        pts = []
        # Front-left (x0+r, y0+r): pi -> 1.5pi
        for i in range(n_arc + 1):
            ang = math.pi + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x0 + r + r * math.cos(ang),
                y0 + r + r * math.sin(ang),
                z))
        # Front-right (x1-r, y0+r): -0.5pi -> 0
        for i in range(n_arc + 1):
            ang = -0.5 * math.pi + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x1 - r + r * math.cos(ang),
                y0 + r + r * math.sin(ang),
                z))
        # Back-right (x1-r, y1-r): 0 -> 0.5pi
        for i in range(n_arc + 1):
            ang = 0.0 + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x1 - r + r * math.cos(ang),
                y1 - r + r * math.sin(ang),
                z))
        # Back-left (x0+r, y1-r): 0.5pi -> pi
        for i in range(n_arc + 1):
            ang = 0.5 * math.pi + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x0 + r + r * math.cos(ang),
                y1 - r + r * math.sin(ang),
                z))
        pts.append(pts[0])
        return rs.AddPolyline(pts)

    def _add_rounded_slab(box, origin, radius, layer):
        x0, y0, z0, x1, y1, z1 = box
        thickness = z1 - z0
        crv = _rounded_rect_polyline(origin, x0, y0, x1, y1, z0, radius)
        if not crv:
            return _add_box(box, origin, layer)
        srf_ids = rs.AddPlanarSrf(crv)
        rs.DeleteObject(crv)
        if not srf_ids:
            return _add_box(box, origin, layer)
        srf = srf_ids[0]
        path_crv = rs.AddLine(
            _world_pt(origin, x0, y0, z0),
            _world_pt(origin, x0, y0, z0 + thickness))
        solid = rs.ExtrudeSurface(srf, path_crv)
        rs.DeleteObject(srf)
        rs.DeleteObject(path_crv)
        if not solid:
            return _add_box(box, origin, layer)
        if isinstance(solid, list):
            for s in solid:
                rs.CapPlanarHoles(s)
                rs.ObjectLayer(s, layer)
            return solid[0]
        rs.CapPlanarHoles(solid)
        rs.ObjectLayer(solid, layer)
        return solid

    def generate():
        """Prompt for front-left corner and sizes, then build the nightstand."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        WIDTH_MM = 500.0  # options on product: 400 / 450 / 500
        HEIGHT_MM = 500.0
        DEPTH_MM = 400.0
        PLINTH_HEIGHT_MM = 25.0
        PLINTH_SETBACK_MM = 15.0
        BAND_THICKNESS_MM = 10.0
        TRAY_LIP_HEIGHT_MM = 40.0
        TRAY_RECESS_MM = 15.0
        TRAY_WALL_MM = 12.0
        CORNER_RADIUS_MM = 40.0
        KEYPAD_WIDTH_MM = 28.0
        KEYPAD_HEIGHT_MM = 55.0
        KEYPAD_DEPTH_MM = 4.0
        KEYPAD_Z_RATIO = 0.55

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        width = rs.GetReal(
            "Nightstand width (400/450/500 mm typical)",
            WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Nightstand height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Nightstand depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        corner_radius = rs.GetReal(
            "Corner radius", CORNER_RADIUS_MM * unit_scale)
        if corner_radius is None or corner_radius <= 0.0:
            return

        plinth_height = PLINTH_HEIGHT_MM * unit_scale
        plinth_setback = PLINTH_SETBACK_MM * unit_scale
        band_thickness = BAND_THICKNESS_MM * unit_scale
        tray_lip_height = TRAY_LIP_HEIGHT_MM * unit_scale
        tray_recess = TRAY_RECESS_MM * unit_scale
        tray_wall = TRAY_WALL_MM * unit_scale
        keypad_width = KEYPAD_WIDTH_MM * unit_scale
        keypad_height = KEYPAD_HEIGHT_MM * unit_scale
        keypad_depth = KEYPAD_DEPTH_MM * unit_scale

        layout = layout_nightstand(
            width, height, depth,
            plinth_height, plinth_setback, band_thickness,
            tray_lip_height, tray_recess, tray_wall, corner_radius,
            keypad_width, keypad_height, keypad_depth, KEYPAD_Z_RATIO)
        if not layout["drawers"]:
            print("Sizes too small for the nightstand layout.")
            return

        layer_base = "Furniture_Base"
        layer_drawers = "Furniture_Drawers"
        layer_bands = "Furniture_Bands"
        layer_tray = "Furniture_Tray"
        layer_hw = "Furniture_Hardware"
        for name in (
                layer_base, layer_drawers, layer_bands,
                layer_tray, layer_hw):
            ensure_layer(name)

        r = layout["corner_radius"]
        rs.EnableRedraw(False)
        try:
            for box in layout["base"]:
                _add_rounded_slab(box, origin, r * 0.5, layer_base)
            for box in layout["drawers"]:
                _add_rounded_slab(box, origin, r, layer_drawers)
            for box in layout["bands"]:
                _add_rounded_slab(box, origin, r, layer_bands)
            if layout["tray"]:
                outer = _add_rounded_slab(
                    layout["tray"][0], origin, r, layer_tray)
                if len(layout["tray"]) > 1 and outer:
                    inner_r = max(r - tray_wall, unit_scale)
                    cutter = _add_rounded_slab(
                        layout["tray"][1], origin, inner_r, layer_tray)
                    if cutter:
                        result = rs.BooleanDifference(outer, cutter, True)
                        if result:
                            if isinstance(result, list):
                                for s in result:
                                    rs.ObjectLayer(s, layer_tray)
                            else:
                                rs.ObjectLayer(result, layer_tray)
            for box in layout["hardware"]:
                _add_box(box, origin, layer_hw)
        finally:
            rs.EnableRedraw(True)

        n_parts = (
            len(layout["base"]) + len(layout["drawers"])
            + len(layout["bands"]) + len(layout["tray"])
            + len(layout["hardware"]))
        print(
            "Nightstand: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}".format(
                n_parts, width, height, depth))


def main():
    _self_check_nightstand_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
