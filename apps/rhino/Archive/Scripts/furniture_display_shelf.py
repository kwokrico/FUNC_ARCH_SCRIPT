# -*- coding: utf-8 -*-
"""Five-tier display shelf with side posts and slatted back.

Rhino 7 Python Editor (IronPython 2.7). Inserts at a front-left World-XY
point (width +X, depth +Y, height +Z). Does not delete user input.
Image defaults: 1000 x 2000 x 350 mm, 450 mm clear between shelves.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

N_INTERMEDIATE = 3
N_SLATS_EACH_SIDE = 3


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty_layout():
    return {
        "shelves": [],
        "frame": [],
        "corner_radius": 0.0,
    }


def layout_display_shelf(
        width,
        height,
        depth,
        shelf_clear,
        base_thickness,
        shelf_thickness,
        top_thickness,
        post_width,
        post_depth,
        back_panel_width,
        slat_width,
        slat_gap,
        back_depth,
        corner_radius):
    """Local AABB shelves + vertical frame. Empty if sizes invalid."""
    empty = _empty_layout()
    if (
            width <= 0.0 or height <= 0.0 or depth <= 0.0
            or shelf_clear <= 0.0 or base_thickness <= 0.0
            or shelf_thickness <= 0.0 or top_thickness <= 0.0
            or post_width <= 0.0 or post_depth <= 0.0
            or back_panel_width <= 0.0 or slat_width <= 0.0
            or slat_gap < 0.0 or back_depth <= 0.0
            or corner_radius < 0.0):
        return empty

    n_openings = N_INTERMEDIATE + 1
    stack = (
        base_thickness + top_thickness
        + N_INTERMEDIATE * shelf_thickness
        + n_openings * shelf_clear)
    if abs(stack - height) > 1e-6:
        # Allow caller to pass thicknesses that sum with clear to height
        return empty
    if 2.0 * post_width >= width:
        return empty
    if post_depth + back_depth > depth:
        return empty
    if corner_radius * 2.0 >= min(width, depth):
        return empty

    shelves = []
    frame = []

    # Shelf top surfaces (z of top face) and boards
    z = 0.0
    # Base
    shelves.append(_box_aabb(0.0, 0.0, z, width, depth, z + base_thickness))
    z = z + base_thickness
    for _ in range(N_INTERMEDIATE):
        z = z + shelf_clear
        shelves.append(_box_aabb(
            0.0, 0.0, z, width, depth, z + shelf_thickness))
        z = z + shelf_thickness
    z = z + shelf_clear
    shelves.append(_box_aabb(0.0, 0.0, z, width, depth, z + top_thickness))

    # Front side posts (full height between base top and top underside)
    z_post0 = base_thickness
    z_post1 = height - top_thickness
    frame.append(_box_aabb(
        0.0, 0.0, z_post0, post_width, post_depth, z_post1))
    frame.append(_box_aabb(
        width - post_width, 0.0, z_post0, width, post_depth, z_post1))

    # Back central panel + flanking slats
    y0 = depth - back_depth
    y1 = depth
    cx = width * 0.5
    frame.append(_box_aabb(
        cx - back_panel_width * 0.5, y0, z_post0,
        cx + back_panel_width * 0.5, y1, z_post1))

    # Slats outward from center panel on each side
    left_edge = cx - back_panel_width * 0.5
    right_edge = cx + back_panel_width * 0.5
    for i in range(N_SLATS_EACH_SIDE):
        # Left: move left from center panel
        lx1 = left_edge - slat_gap - i * (slat_width + slat_gap)
        lx0 = lx1 - slat_width
        if lx0 < post_width:
            break
        frame.append(_box_aabb(lx0, y0, z_post0, lx1, y1, z_post1))
        # Right
        rx0 = right_edge + slat_gap + i * (slat_width + slat_gap)
        rx1 = rx0 + slat_width
        if rx1 > width - post_width:
            break
        frame.append(_box_aabb(rx0, y0, z_post0, rx1, y1, z_post1))

    return {
        "shelves": shelves,
        "frame": frame,
        "corner_radius": corner_radius,
    }


def _self_check_display_shelf_layout():
    """Default 1000 x 2000 x 350 shelf: 5 boards, pitch, outer bbox."""
    width = 1000.0
    height = 2000.0
    depth = 350.0
    shelf_clear = 450.0
    # 2000 - 4*450 = 200 for all board thicknesses
    base_thickness = 55.0
    top_thickness = 55.0
    shelf_thickness = (200.0 - base_thickness - top_thickness) / float(
        N_INTERMEDIATE)
    post_width = 40.0
    post_depth = 45.0
    back_panel_width = 90.0
    slat_width = 18.0
    slat_gap = 22.0
    back_depth = 20.0
    corner_radius = 40.0

    layout = layout_display_shelf(
        width, height, depth, shelf_clear,
        base_thickness, shelf_thickness, top_thickness,
        post_width, post_depth, back_panel_width,
        slat_width, slat_gap, back_depth, corner_radius)

    assert len(layout["shelves"]) == N_INTERMEDIATE + 2
    assert len(layout["frame"]) >= 2 + 1 + 2 * N_SLATS_EACH_SIDE
    assert abs(layout["corner_radius"] - corner_radius) < 1e-9

    boxes = layout["shelves"] + layout["frame"]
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

    # Clear openings between consecutive shelves
    for i in range(len(layout["shelves"]) - 1):
        clear = layout["shelves"][i + 1][2] - layout["shelves"][i][5]
        assert abs(clear - shelf_clear) < 1e-6

    bad = layout_display_shelf(
        0.0, height, depth, shelf_clear,
        base_thickness, shelf_thickness, top_thickness,
        post_width, post_depth, back_panel_width,
        slat_width, slat_gap, back_depth, corner_radius)
    assert bad == _empty_layout()

    # Thicknesses that do not sum to height must fail
    bad2 = layout_display_shelf(
        width, height, depth, shelf_clear,
        50.0, 20.0, 50.0,
        post_width, post_depth, back_panel_width,
        slat_width, slat_gap, back_depth, corner_radius)
    assert bad2 == _empty_layout()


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
        """Closed polyline at height z with filleted front corners only."""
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

        # Approximate quarter-circles with polyline segments
        n_arc = 6
        pts = []
        # Front-left arc center (x0+r, y0+r)
        for i in range(n_arc + 1):
            ang = math.pi + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x0 + r + r * math.cos(ang),
                y0 + r + r * math.sin(ang),
                z))
        # Front-right arc center (x1-r, y0+r)
        for i in range(n_arc + 1):
            ang = -0.5 * math.pi + i * (0.5 * math.pi) / float(n_arc)
            pts.append(_world_pt(
                origin,
                x1 - r + r * math.cos(ang),
                y0 + r + r * math.sin(ang),
                z))
        pts.append(_world_pt(origin, x1, y1, z))
        pts.append(_world_pt(origin, x0, y1, z))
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
        """Prompt for front-left corner and sizes, then build the shelf."""
        origin = rs.GetPoint("Front-left corner (floor)")
        if origin is None:
            return

        WIDTH_MM = 1000.0
        HEIGHT_MM = 2000.0
        DEPTH_MM = 350.0
        SHELF_CLEAR_MM = 450.0
        BASE_THICKNESS_MM = 55.0
        TOP_THICKNESS_MM = 55.0
        # Remaining thickness budget for 3 intermediate shelves
        _board_budget = HEIGHT_MM - 4.0 * SHELF_CLEAR_MM
        SHELF_THICKNESS_MM = (
            _board_budget - BASE_THICKNESS_MM - TOP_THICKNESS_MM
        ) / float(N_INTERMEDIATE)
        POST_WIDTH_MM = 40.0
        POST_DEPTH_MM = 45.0
        BACK_PANEL_WIDTH_MM = 90.0
        SLAT_WIDTH_MM = 18.0
        SLAT_GAP_MM = 22.0
        BACK_DEPTH_MM = 20.0
        CORNER_RADIUS_MM = 40.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        width = rs.GetReal("Shelf width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Shelf height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Shelf depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        shelf_clear = rs.GetReal(
            "Clear height between shelves", SHELF_CLEAR_MM * unit_scale)
        if shelf_clear is None or shelf_clear <= 0.0:
            return

        # Recompute intermediate thickness so stack matches height
        board_budget = height - 4.0 * shelf_clear
        base_thickness = BASE_THICKNESS_MM * unit_scale
        top_thickness = TOP_THICKNESS_MM * unit_scale
        if board_budget <= base_thickness + top_thickness:
            print("Height too small for 450mm-style clear openings.")
            return
        shelf_thickness = (
            board_budget - base_thickness - top_thickness
        ) / float(N_INTERMEDIATE)

        post_width = POST_WIDTH_MM * unit_scale
        post_depth = POST_DEPTH_MM * unit_scale
        back_panel_width = BACK_PANEL_WIDTH_MM * unit_scale
        slat_width = SLAT_WIDTH_MM * unit_scale
        slat_gap = SLAT_GAP_MM * unit_scale
        back_depth = BACK_DEPTH_MM * unit_scale
        corner_radius = CORNER_RADIUS_MM * unit_scale

        layout = layout_display_shelf(
            width, height, depth, shelf_clear,
            base_thickness, shelf_thickness, top_thickness,
            post_width, post_depth, back_panel_width,
            slat_width, slat_gap, back_depth, corner_radius)
        if not layout["shelves"]:
            print("Sizes too small for the display shelf layout.")
            return

        layer_shelves = "Furniture_Shelves"
        layer_frame = "Furniture_Frame"
        ensure_layer(layer_shelves)
        ensure_layer(layer_frame)

        rs.EnableRedraw(False)
        try:
            for box in layout["shelves"]:
                _add_rounded_slab(
                    box, origin, layout["corner_radius"], layer_shelves)
            for box in layout["frame"]:
                _add_box(box, origin, layer_frame)
        finally:
            rs.EnableRedraw(True)

        n_parts = len(layout["shelves"]) + len(layout["frame"])
        print(
            "Display shelf: {0} parts, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}, clear={4:.3f}".format(
                n_parts, width, height, depth, shelf_clear))


def main():
    _self_check_display_shelf_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
