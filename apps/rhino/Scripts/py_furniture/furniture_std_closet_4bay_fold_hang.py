# -*- coding: utf-8 -*-
"""4-bay closet: short+pants, mid+drawers, fold@360, long hang; bedding 500.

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

def layout_closet_bays(
        width, height, depth, thickness, plinth_h, bay_ws,
        top_h, bay_specs, rod_d, rod_drop, rod_y, door_t, gap, hw, hd, hh, plinth_s=20.0):
    """bay_specs: list of dicts with keys shelves(list clear heights from bottom),
    rods(list z), drawers(n), drawer_h optional.
    """
    e = _empty()
    if min(width, height, depth, thickness) <= 0.0 or not bay_ws:
        return e
    s = sum(bay_ws)
    bay_ws = [w * width / s for w in bay_ws]
    t = thickness
    carcass, interior, doors, drawers, handles, rods = [], [], [], [], [], []
    z0 = plinth_h
    z_top = height
    z_bedding0 = z_top - top_h
    _plinth(carcass, width, depth, plinth_h, plinth_s)
    _shell(carcass, width, depth, z0, z_top, t)
    carcass.append(_box_aabb(t, 0.0, z0, width - t, depth - t, z0 + t))
    carcass.append(_box_aabb(t, 0.0, z_bedding0, width - t, depth - t, z_bedding0 + t))
    xs = [0.0]
    for w in bay_ws:
        xs.append(xs[-1] + w)
    for i in range(1, len(xs) - 1):
        carcass.append(_box_aabb(
            xs[i] - 0.5 * t, 0.0, z0 + t, xs[i] + 0.5 * t, depth - t, z_top - t))
    # bedding verticals already from main dividers; optional mid tops skipped
    for i, spec in enumerate(bay_specs):
        x0 = xs[i] + (t if i == 0 else 0.5 * t)
        x1 = xs[i + 1] - (t if i == len(bay_ws) - 1 else 0.5 * t)
        # sub vertical
        sub = spec.get("sub_x")
        if sub is not None:
            xv = x0 + sub
            carcass.append(_box_aabb(xv - 0.5 * t, 0.0, z0 + t, xv + 0.5 * t, depth - t, z_bedding0))
        clears = spec.get("shelves", [])
        z = z0 + t
        for clear in clears:
            z = z + clear
            if z + t >= z_bedding0:
                break
            interior.append(_box_aabb(x0, 0.0, z, x1, depth - t, z + t))
            z = z + t
        for rz in spec.get("rods", []):
            _rod(rods, x0, x1, depth - t - rod_y, rz, rod_d * 0.5)
        n_dr = int(spec.get("drawers", 0))
        dr_h = float(spec.get("drawer_h", 0.0))
        if n_dr > 0 and dr_h > 0.0:
            _drawers(drawers, handles, x0, x1, z0 + t, z0 + t + dr_h,
                     n_dr, door_t, gap, hw * 4.0, hd, hh * 0.15)
            # shelf above drawers
            interior.append(_box_aabb(
                x0, 0.0, z0 + t + dr_h, x1, depth - t, z0 + t + dr_h + t))
        # fold sub-bay shelves
        fold = spec.get("fold")
        if fold:
            fx0, fx1, n_fold, fold_clear = fold
            fz = z0 + t
            for _ in range(n_fold - 1):
                fz = fz + fold_clear
                interior.append(_box_aabb(fx0, 0.0, fz, fx1, depth - t, fz + t))
                fz = fz + t
    return {"carcass": carcass, "interior": interior, "doors": doors,
            "drawers": drawers, "handles": handles, "rods": rods}

def _self_check():
    assert abs(100.0 * 0.001 - 0.1) < 1e-12
    w, h, d, t = 2000.0, 2500.0, 600.0, 18.0
    plinth_h = 100.0
    specs = [
        {"shelves": [950.0], "rods": [plinth_h + 1900.0, plinth_h + 950.0]},
        {"drawer_h": 600.0, "drawers": 2, "rods": [plinth_h + 600.0 + 1250.0]},
        {"shelves": [360.0, 360.0, 360.0, 360.0]},
        {"rods": [plinth_h + 1450.0]},
    ]
    # bind plinth in rods via eval-like replacement
    specs_fixed = []
    for sp in specs:
        sp2 = dict(sp)
        if "rods" in sp2:
            sp2["rods"] = [plinth_h + (r - plinth_h) for r in sp2["rods"]]
        specs_fixed.append(sp2)
    layout = layout_closet_bays(
        w, h, d, t, plinth_h, [500.0, 500.0, 500.0, 500.0], 450.0, specs_fixed,
        25.0, 80.0, 200.0, 18.0, 2.0, 12.0, 20.0, 80.0)
    assert layout["carcass"]
    assert layout_closet_bays(0, h, d, t, plinth_h, [500.0, 500.0, 500.0, 500.0], 450.0, specs_fixed,
                              25, 80, 200, 18, 2, 12, 20, 80) == _empty()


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

        WIDTH_MM = 2000.0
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

        sx = width / (WIDTH_MM * unit_scale)
        sz = height / (HEIGHT_MM * unit_scale)
        plinth_h = 100.0 * unit_scale * sz
        top_h = 450.0 * unit_scale * sz
        raw = [500.0, 500.0, 500.0, 500.0]
        bays = [b * unit_scale * sx for b in raw]
        bays[-1] = width - sum(bays[:-1])
        specs = [
        {"shelves": [950.0 * unit_scale * sz], "rods": [plinth_h + 1900.0 * unit_scale * sz, plinth_h + 950.0 * unit_scale * sz]},
        {"drawer_h": 600.0 * unit_scale * sz, "drawers": 2, "rods": [plinth_h + 600.0 * unit_scale * sz + 1250.0 * unit_scale * sz]},
        {"shelves": [360.0 * unit_scale * sz, 360.0 * unit_scale * sz, 360.0 * unit_scale * sz, 360.0 * unit_scale * sz]},
        {"rods": [plinth_h + 1450.0 * unit_scale * sz]},
    ]


        layout = layout_closet_bays(width, height, depth, thickness, plinth_h, bays, top_h, specs, 25.0*unit_scale, 80.0*unit_scale, 200.0*unit_scale, 18.0*unit_scale, 2.0*unit_scale, 12.0*unit_scale, 20.0*unit_scale, 80.0*unit_scale, 20.0*unit_scale)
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
        print("Closet 4-bay fold/hang built.")


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
