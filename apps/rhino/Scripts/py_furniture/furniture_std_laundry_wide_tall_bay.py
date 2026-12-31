# -*- coding: utf-8 -*-
"""Wide laundry: washer+sink+tall cleaning bay; 50mm counter; H2500.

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

def layout_unit(width, height, depth, thickness, plinth_h, counter_t,
                w_washer, w_sink, w_tall, base_h, splash_h, soap_h, upper_h,
                door_t, gap, hw, hd, hh, plinth_s=20.0, handle_cap=400.0, rod_back=200.0, rod_r=12.0, size_tol=1.0):
    e = _empty()
    if min(width, height, depth, thickness) <= 0.0:
        return e
    if abs(w_washer + w_sink + w_tall - width) > size_tol:
        # allow scale: treat as shares
        pass
    t = thickness
    carcass, interior, doors, handles, rods = [], [], [], [], []
    z0 = plinth_h
    z_counter = z0 + base_h
    z_soap0 = z_counter + splash_h
    z_upper0 = z_soap0 + soap_h
    z_top = height
    _plinth(carcass, width, depth, plinth_h, plinth_s)
    _shell(carcass, width, depth, z0, z_top, t)
    x1 = w_washer
    x2 = w_washer + w_sink
    # base bottom + counter over washer+sink only, tall bay full height filled
    carcass.append(_box_aabb(t, 0.0, z0, width - t, depth - t, z0 + t))
    carcass.append(_box_aabb(
        t, 0.0, z_counter - counter_t, x2, depth - t, z_counter))
    carcass.append(_box_aabb(x1 - 0.5 * t, 0.0, z0 + t, x1 + 0.5 * t, depth - t, z_counter - counter_t))
    carcass.append(_box_aabb(x2 - 0.5 * t, 0.0, z0 + t, x2 + 0.5 * t, depth - t, z_top - t))
    # sink door
    _door(doors, handles, x1 + 0.5 * t, x2 - 0.5 * t,
          z0 + t, z_counter - counter_t, door_t, gap, hw, hd, hh, False)
    # tall bay door full height
    _door(doors, handles, x2 + 0.5 * t, width - t,
          z0 + t, z_top - t, door_t, gap, hw, hd, min(hh * 2, handle_cap), False)
    # soap shelf over washer
    carcass.append(_box_aabb(t, 0.0, z_soap0, x1, depth - t, z_soap0 + t))
    carcass.append(_box_aabb(t, 0.0, z_upper0 - t, x1, depth - t, z_upper0))
    # hanging rod over sink zone
    _rod(rods, x1, x2, depth - t - rod_back, z_soap0 + 0.5 * soap_h, rod_r)
    # upper floor + 4 door bays
    carcass.append(_box_aabb(t, 0.0, z_upper0, width - t, depth - t, z_upper0 + t))
    bay = (width - 2.0 * t) / 4.0
    for i in range(1, 4):
        x = t + i * bay - 0.5 * t
        carcass.append(_box_aabb(x, 0.0, z_upper0 + t, x + t, depth - t, z_top - t))
    for i in range(4):
        _door(doors, handles, t + i * bay, t + (i + 1) * bay,
              z_upper0 + t, z_top - t, door_t, gap, hw, hd, hh, True)
    return {"carcass": carcass, "interior": interior, "doors": doors,
            "drawers": [], "handles": handles, "rods": rods}


def _self_check():
    assert abs(100.0 * 0.001 - 0.1) < 1e-12
    w = 1780.0
    h = 2500.0
    d = 600.0
    t = 18.0
    layout = layout_unit(
        w, h, d, t, 50.0, 50.0,
        680.0, 600.0, 500.0, 900.0, 400.0, 250.0, 900.0,
        18.0, 2.0, 12.0, 20.0, 200.0)
    assert layout["carcass"] and len(layout["doors"]) >= 5
    assert layout_unit(0, h, d, t, 50, 50, 680, 600, 500, 900, 400, 250, 900,
                       18, 2, 12, 20, 200) == _empty()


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
        HEIGHT_MM = 2500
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
        plinth_h = 50.0 * unit_scale * sz
        counter_t = 50.0 * unit_scale
        w_washer = 680.0 * unit_scale * sx
        w_sink = 600.0 * unit_scale * sx
        w_tall = width - w_washer - w_sink
        base_h = 900.0 * unit_scale * sz
        splash_h = 400.0 * unit_scale * sz
        soap_h = 250.0 * unit_scale * sz
        upper_h = 900.0 * unit_scale * sz


        layout = layout_unit(width, height, depth, thickness, plinth_h, counter_t, w_washer, w_sink, w_tall, base_h, splash_h, soap_h, upper_h, 18.0*unit_scale, 2.0*unit_scale, 12.0*unit_scale, 20.0*unit_scale, 200.0*unit_scale, 20.0*unit_scale, 400.0*unit_scale, 200.0*unit_scale, 12.0*unit_scale, 1.0*unit_scale)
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
        print("Laundry wide tall bay built.")


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
