# -*- coding: utf-8 -*-
"""Shoe cabinet 3-bay clears; depth 350 from section.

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


def _box_aabb(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _empty():
    return {
        "carcass": [], "interior": [], "doors": [], "drawers": [],
        "handles": [], "rods": [],
    }


def _shell(carcass, width, depth, z0, z1, t, back=True):
    carcass.append(_box_aabb(0.0, 0.0, z0, t, depth, z1))
    carcass.append(_box_aabb(width - t, 0.0, z0, width, depth, z1))
    carcass.append(_box_aabb(t, 0.0, z1 - t, width - t, depth, z1))
    if back:
        carcass.append(_box_aabb(t, depth - t, z0, width - t, depth, z1 - t))


def _plinth(carcass, width, depth, ph, ps):
    if ph > 0.0:
        carcass.append(_box_aabb(ps, ps, 0.0, width - ps, depth, ph))


def _handle(handles, x, z0, z1, hw, hd, hh, at_bottom=True):
    hz = z0 if at_bottom else z1 - hh
    handles.append(_box_aabb(x, -hd, hz, x + hw, 0.0, hz + hh))


def _door(doors, handles, x0, x1, z0, z1, dt, gap, hw, hd, hh, bottom=True):
    dx0 = x0 + gap
    dx1 = x1 - gap
    dz0 = z0 + gap
    dz1 = z1 - gap
    if dx1 <= dx0 or dz1 <= dz0:
        return
    doors.append(_box_aabb(dx0, 0.0, dz0, dx1, dt, dz1))
    _handle(handles, dx0 + hw, dz0, dz1, hw, hd, hh, at_bottom=bottom)


def _rod(rods, x0, x1, y, z, r):
    if x1 > x0 and r > 0.0:
        rods.append((x0, y, z, x1, r))


def _drawers(drawers, handles, x0, x1, z0, z1, n, dt, gap, hw, hd, hh):
    if n <= 0 or z1 <= z0:
        return
    clear = z1 - z0
    step = clear / float(n)
    for i in range(n):
        dz0 = z0 + i * step + gap
        dz1 = z0 + (i + 1) * step - gap
        if dz1 <= dz0:
            continue
        drawers.append(_box_aabb(x0 + gap, 0.0, dz0, x1 - gap, dt, dz1))
        cx = 0.5 * (x0 + x1) - 0.5 * hw
        handles.append(_box_aabb(
            cx, -hd, dz1 - hh - gap, cx + hw, 0.0, dz1 - gap))

def layout_unit(width, height, depth, thickness, plinth_h, bay_ws, shelf_groups, plinth_s=20.0):
    e = _empty()
    if min(width, height, depth, thickness) <= 0.0 or not bay_ws:
        return e
    s = sum(bay_ws)
    bay_ws = [w * width / s for w in bay_ws]
    t = thickness
    carcass, interior = [], []
    z0 = plinth_h
    _plinth(carcass, width, depth, plinth_h, plinth_s)
    _shell(carcass, width, depth, z0, height, t)
    carcass.append(_box_aabb(t, 0.0, z0, width - t, depth - t, z0 + t))
    xs = [t]
    for w in bay_ws[:-1]:
        xs.append(xs[-1] + w)
        carcass.append(_box_aabb(xs[-1] - 0.5 * t, 0.0, z0 + t, xs[-1] + 0.5 * t, depth - t, height - t))
    xs.append(width - t)
    for i, clears in enumerate(shelf_groups):
        x0 = xs[i] if i == 0 else xs[i]
        x1 = xs[i + 1]
        # adjust for divider half-thickness already in xs midpoints
        z = z0 + t
        for clear in clears[:-1]:
            z = z + clear
            interior.append(_box_aabb(x0, 0.0, z, x1, depth - t, z + t))
            z = z + t
    return {"carcass": carcass, "interior": interior, "doors": [],
            "drawers": [], "handles": [], "rods": []}


def _self_check():
    assert abs(100.0 * 0.001 - 0.1) < 1e-12
    layout = layout_unit(
        1200.0, 1050.0, 350.0, 18.0, 175.0,
        [400.0, 400.0, 400.0],
        [[500.0, 330.0], [300.0, 300.0, 220.0], [310.0, 200.0, 150.0, 150.0]])
    assert layout["carcass"] and len(layout["interior"]) >= 5
    assert layout_unit(0, 1050, 350, 18, 175, [400, 400, 400], [[], [], []]) == _empty()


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

        WIDTH_MM = 1200
        HEIGHT_MM = 1050
        DEPTH_MM = 350
        THICKNESS_MM = 18.0
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        width = rs.GetReal("Width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        height = rs.GetReal("Height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        depth = rs.GetReal("Depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Panel thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return

        sx = width / (WIDTH_MM * unit_scale)
        sz = height / (HEIGHT_MM * unit_scale)
        plinth_h = 175.0 * unit_scale * sz
        bays = [400.0 * unit_scale * sx] * 3
        shelves = [
            [500.0 * sz * unit_scale, 330.0 * sz * unit_scale],
            [300.0 * sz * unit_scale, 300.0 * sz * unit_scale, 220.0 * sz * unit_scale],
            [310.0 * sz * unit_scale, 200.0 * sz * unit_scale,
             150.0 * sz * unit_scale, 150.0 * sz * unit_scale],
        ]


        layout = layout_unit(width, height, depth, thickness, plinth_h, bays, shelves, 20.0*unit_scale)
        if not layout.get("carcass"):
            print("Sizes too small for layout.")
            return
        layer_map = {'carcass': 'Std_Carcass', 'interior': 'Std_Interior', 'doors': 'Std_Doors', 'drawers': 'Std_Drawers', 'handles': 'Std_Hardware', 'rods': 'Std_Hardware'}
        for name in set(layer_map.values()):
            ensure_layer(name)
        rs.EnableRedraw(False)
        try:
            for key, layer in layer_map.items():
                items = layout.get(key, [])
                for item in items:
                    if key == "rods":
                        _add_rod(item, origin, layer)
                    else:
                        _add_box(item, origin, layer)
        finally:
            rs.EnableRedraw(True)
        print("Shoe cabinet 3-bay built.")


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
