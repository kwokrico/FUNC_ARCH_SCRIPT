# -*- coding: utf-8 -*-
"""Entry wall H2500 with stroller niche; hang right. Stepped depth.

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

def _add_shelves_in_bay(interior, x0, x1, y0, y1, z_levels, t):
    for z in z_levels:
        interior.append(_box_aabb(x0, y0, z, x1, y1, z + t))


def layout_entry_wall(
        width, height, depth_shoe, depth_hang, thickness, plinth_h,
        bay_widths, shoe_bay_count, shelf_zs_by_bay, hang_bay_index,
        hang_z0, hang_z1, rod_d, rod_drop, rod_y, plinth_s=20.0, size_tol=1.0):
    """Multi-bay entry: first shoe_bay_count bays use depth_shoe, hang bay depth_hang."""
    e = _empty()
    if min(width, height, depth_shoe, depth_hang, thickness) <= 0.0:
        return e
    if not bay_widths or abs(sum(bay_widths) - width) > size_tol:
        # rescale shares
        s = sum(bay_widths)
        if s <= 0.0:
            return e
        bay_widths = [w * width / s for w in bay_widths]
    t = thickness
    depth = max(depth_shoe, depth_hang)
    carcass, interior, doors, handles, rods = [], [], [], [], []
    z0 = plinth_h
    z_top = height
    _plinth(carcass, width, depth, plinth_h, plinth_s)
    # sides / top / back at full depth
    _shell(carcass, width, depth, z0, z_top, t)
    carcass.append(_box_aabb(t, 0.0, z0, width - t, depth - t, z0 + t))
    xs = [0.0]
    for w in bay_widths:
        xs.append(xs[-1] + w)
    for i in range(1, len(xs) - 1):
        carcass.append(_box_aabb(
            xs[i] - 0.5 * t, 0.0, z0 + t, xs[i] + 0.5 * t, depth - t, z_top - t))
    for i, w in enumerate(bay_widths):
        x0 = xs[i] + (t if i == 0 else 0.5 * t)
        x1 = xs[i + 1] - (t if i == len(bay_widths) - 1 else 0.5 * t)
        d_bay = depth_hang if i == hang_bay_index else depth_shoe
        # front filler if shallow bay
        if d_bay < depth - 1e-6:
            # leave front open; back of bay already on full back panel
            pass
        zs = shelf_zs_by_bay[i] if i < len(shelf_zs_by_bay) else []
        _add_shelves_in_bay(interior, x0, x1, 0.0, d_bay - t, zs, t)
        if i == hang_bay_index:
            _rod(rods, x0, x1, d_bay - t - rod_y, hang_z1 - rod_drop, rod_d * 0.5)
            # bench shelf at hang_z0
            interior.append(_box_aabb(x0, 0.0, hang_z0, x1, d_bay - t, hang_z0 + t))
    return {"carcass": carcass, "interior": interior, "doors": doors,
            "drawers": [], "handles": handles, "rods": rods}

def _self_check():
    assert abs(100.0 * 0.001 - 0.1) < 1e-12
    w, h = 1780.0, 2500.0
    bays = [600.0, 700.0, 600.0]
    layout = layout_entry_wall(
        w, h, 350.0, 600.0, 18.0, 100.0, bays, 2,
        [[400, 900, 1400], [200, 400, 600, 1000, 1400], []],
        2, 450.0, 1750.0, 25.0, 80.0, 200.0)
    assert layout["carcass"] and layout["rods"]
    assert layout_entry_wall(0, h, 350, 600, 18, 100, bays, 2, [[], [], []], 2,
                             450, 1750, 25, 80, 200) == _empty()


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

        WIDTH_MM = 1780
        HEIGHT_MM = 2500.0
        DEPTH_MM = 600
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

        DEPTH_SHOE_MM = 350.0
        depth_shoe = rs.GetReal("Shoe bay depth", DEPTH_SHOE_MM * unit_scale)
        if depth_shoe is None or depth_shoe <= 0.0:
            return
        depth_hang = depth
        sx = width / (WIDTH_MM * unit_scale)
        sz = height / (HEIGHT_MM * unit_scale)
        plinth_h = 100.0 * unit_scale * sz
        raw = [600.0, 700.0, 600.0]
        bays = [b * unit_scale * sx for b in raw]
        bays[-1] = width - sum(bays[:-1])

        z = plinth_h
        shelves = [
            [z + v for v in [1050 * unit_scale * sz, 1200 * unit_scale * sz, 1350 * unit_scale * sz, 1500 * unit_scale * sz, 1800 * unit_scale * sz]],
            [z + v for v in [200 * unit_scale * sz, 400 * unit_scale * sz, 600 * unit_scale * sz, 900 * unit_scale * sz, 1500 * unit_scale * sz, 1800 * unit_scale * sz]],
            [z + 150.0 * sz * unit_scale],
        ]
        hang_z0 = z + 350.0 * sz * unit_scale
        hang_z1 = hang_z0 + 1300.0 * sz * unit_scale


        layout = layout_entry_wall(width, height, depth_shoe, depth_hang, thickness, plinth_h, bays, 2, shelves, 2, hang_z0, hang_z1, 25.0*unit_scale, 80.0*unit_scale, 200.0*unit_scale, 20.0*unit_scale, 1.0*unit_scale)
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
        print("Entry wall shoe+stroller built.")


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
