# -*- coding: utf-8 -*-
"""Floor-to-ceiling living-room shelf carcass from two floor points.

Rhino 7 Python Editor (IronPython 2.7). Irregular 4-column cubby layout.
Boards only (no backs, lights, or objects). Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

XY_TOL = 1e-9

COLUMN_SHARES = [
    [3.0, 1.0, 2.0, 2.0, 1.0],
    [2.0, 3.0, 2.0, 2.0],
    [1.0, 1.0, 1.0, 1.0],
    [2.5, 1.5, 1.5, 1.5, 1.5],
]


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def flatten_xy(dx, dy, dz):
    """Drop Z so the front edge sits on World XY. None if too short."""
    length = math.sqrt(dx * dx + dy * dy)
    if length < XY_TOL:
        return None
    return (dx / length, dy / length, 0.0)


def depth_axis(x_axis, flip):
    """World Z cross width axis; flip reverses into the other room side."""
    yx = -x_axis[1]
    yy = x_axis[0]
    if flip:
        yx = -yx
        yy = -yy
    return (yx, yy, 0.0)


def layout_carcass(width, height, depth, thickness, column_shares):
    """Local AABB boards for an equal-bay irregular-height cubby carcass.

    Sides run full height. Top and bottom span between sides. Interior
    verticals sit between top and bottom. Each bay gets (n_cells - 1)
    intermediate shelves. Empty if sizes are non-positive or an opening
    would vanish.
    """
    if width <= 0.0 or height <= 0.0 or depth <= 0.0 or thickness <= 0.0:
        return {"verticals": [], "horizontals": []}
    if not column_shares:
        return {"verticals": [], "horizontals": []}
    n_cols = len(column_shares)
    for shares in column_shares:
        if not shares:
            return {"verticals": [], "horizontals": []}
        n_cells = len(shares)
        if height - (n_cells + 1) * thickness <= 0.0:
            return {"verticals": [], "horizontals": []}
        if min(shares) <= 0.0:
            return {"verticals": [], "horizontals": []}

    n_interior = n_cols - 1
    clear_w = width - (n_cols + 1) * thickness
    if clear_w <= 0.0:
        return {"verticals": [], "horizontals": []}
    bay_w = clear_w / float(n_cols)

    t = thickness
    verticals = []
    horizontals = []

    verticals.append(_box_aabb(0.0, 0.0, 0.0, t, depth, height))
    verticals.append(_box_aabb(width - t, 0.0, 0.0, width, depth, height))

    horizontals.append(_box_aabb(t, 0.0, 0.0, width - t, depth, t))
    horizontals.append(_box_aabb(t, 0.0, height - t, width - t, depth, height))

    x = t
    bay_xs = []
    for i in range(n_cols):
        x0 = x
        x1 = x + bay_w
        bay_xs.append((x0, x1))
        x = x1
        if i < n_interior:
            verticals.append(_box_aabb(x, 0.0, t, x + t, depth, height - t))
            x = x + t

    for shares, (x0, x1) in zip(column_shares, bay_xs):
        n_cells = len(shares)
        share_sum = 0.0
        for s in shares:
            share_sum += s
        open_span = height - (n_cells + 1) * t
        z = t
        for i, share in enumerate(shares):
            opening = share / share_sum * open_span
            if opening <= 0.0:
                return {"verticals": [], "horizontals": []}
            z = z + opening
            if i < n_cells - 1:
                horizontals.append(_box_aabb(x0, 0.0, z, x1, depth, z + t))
                z = z + t

    return {"verticals": verticals, "horizontals": horizontals}


def _self_check_shelf_layout():
    """Default 2400 x 2700 carcass: 5 verticals, 16 horizontals, full bbox."""
    width = 2400.0
    height = 2700.0
    depth = 350.0
    thickness = 18.0
    layout = layout_carcass(width, height, depth, thickness, COLUMN_SHARES)
    verts = layout["verticals"]
    hors = layout["horizontals"]
    assert len(verts) == 5
    assert len(hors) == 16
    boxes = verts + hors
    xs0 = min(b[0] for b in boxes)
    ys0 = min(b[1] for b in boxes)
    zs0 = min(b[2] for b in boxes)
    xs1 = max(b[3] for b in boxes)
    ys1 = max(b[4] for b in boxes)
    zs1 = max(b[5] for b in boxes)
    assert abs(xs0) < 1e-9 and abs(ys0) < 1e-9 and abs(zs0) < 1e-9
    assert abs(xs1 - width) < 1e-9
    assert abs(ys1 - depth) < 1e-9
    assert abs(zs1 - height) < 1e-9
    for b in boxes:
        assert b[3] - b[0] > 0.0
        assert b[4] - b[1] > 0.0
        assert b[5] - b[2] > 0.0
    axis = flatten_xy(10.0, 0.0, 5.0)
    assert axis is not None
    assert abs(axis[0] - 1.0) < 1e-9 and abs(axis[1]) < 1e-9
    assert flatten_xy(0.0, 0.0, 1.0) is None
    dy = depth_axis((1.0, 0.0, 0.0), False)
    assert abs(dy[0]) < 1e-9 and abs(dy[1] - 1.0) < 1e-9
    dy_f = depth_axis((1.0, 0.0, 0.0), True)
    assert abs(dy_f[0]) < 1e-9 and abs(dy_f[1] + 1.0) < 1e-9
    assert layout_carcass(0.0, height, depth, thickness, COLUMN_SHARES) == {
        "verticals": [], "horizontals": []}
    tiny = layout_carcass(100.0, 50.0, depth, 18.0, COLUMN_SHARES)
    assert tiny == {"verticals": [], "horizontals": []}


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _world_pt(origin, x_axis, y_axis, z_axis, x, y, z):
        return (
            origin[0] + x * x_axis[0] + y * y_axis[0] + z * z_axis[0],
            origin[1] + x * x_axis[1] + y * y_axis[1] + z * z_axis[1],
            origin[2] + x * x_axis[2] + y * y_axis[2] + z * z_axis[2],
        )

    def _box_corners(box, origin, x_axis, y_axis, z_axis):
        x0, y0, z0, x1, y1, z1 = box
        return [
            _world_pt(origin, x_axis, y_axis, z_axis, x0, y0, z0),
            _world_pt(origin, x_axis, y_axis, z_axis, x1, y0, z0),
            _world_pt(origin, x_axis, y_axis, z_axis, x1, y1, z0),
            _world_pt(origin, x_axis, y_axis, z_axis, x0, y1, z0),
            _world_pt(origin, x_axis, y_axis, z_axis, x0, y0, z1),
            _world_pt(origin, x_axis, y_axis, z_axis, x1, y0, z1),
            _world_pt(origin, x_axis, y_axis, z_axis, x1, y1, z1),
            _world_pt(origin, x_axis, y_axis, z_axis, x0, y1, z1),
        ]

    def _add_box(box, origin, x_axis, y_axis, z_axis, layer):
        corners = _box_corners(box, origin, x_axis, y_axis, z_axis)
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for two floor points and sizes, then build carcass boxes."""
        p0 = rs.GetPoint("Start of front edge (bottom-left)")
        if p0 is None:
            return
        p1 = rs.GetPoint("End of front edge (bottom-right)")
        if p1 is None:
            return

        x_axis = flatten_xy(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        if x_axis is None:
            print("Front edge is too short or vertical.")
            return
        width = math.sqrt(
            (p1[0] - p0[0]) * (p1[0] - p0[0])
            + (p1[1] - p0[1]) * (p1[1] - p0[1]))
        if width < XY_TOL:
            print("Front edge is too short.")
            return

        flip_s = rs.GetString("Flip depth?", "No", ["Yes", "No"])
        if flip_s is None:
            return
        flip = flip_s.strip().lower() in ("yes", "y")
        y_axis = depth_axis(x_axis, flip)
        z_axis = (0.0, 0.0, 1.0)
        origin = (p0[0], p0[1], p0[2])

        HEIGHT_MM = 2700.0
        DEPTH_MM = 350.0
        THICKNESS_MM = 18.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        height = rs.GetReal("Shelf height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Shelf depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Board thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return

        layout = layout_carcass(
            width, height, depth, thickness, COLUMN_SHARES)
        if not layout["verticals"]:
            print("Sizes too small for the cubby layout.")
            return

        layer = "Shelf_Carcass"
        ensure_layer(layer)

        rs.EnableRedraw(False)
        try:
            for box in layout["verticals"]:
                _add_box(box, origin, x_axis, y_axis, z_axis, layer)
            for box in layout["horizontals"]:
                _add_box(box, origin, x_axis, y_axis, z_axis, layer)
        finally:
            rs.EnableRedraw(True)

        n_boards = len(layout["verticals"]) + len(layout["horizontals"])
        print(
            "Shelf carcass: {0} boards, width={1:.3f}, "
            "height={2:.3f}, depth={3:.3f}".format(
                n_boards, width, height, depth))


def main():
    _self_check_shelf_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
