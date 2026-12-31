# -*- coding: utf-8 -*-
"""Landing ramp: straight, top landing, two runs, or L-shaped.

Rhino 7 Python Editor (IronPython 2.7). Inserts at the start of the run.
Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

RAMP_TYPES = ("straight", "top_landing", "two_runs", "l_shaped")
DEFAULT_TYPE = "top_landing"
RUN_MM = 6000.0
RISE_MM = 400.0
WIDTH_MM = 1840.0
LANDING_MM = 1600.0
DECK_THICK_MM = 80.0
KERB_MM = 100.0
RAIL_MM = 900.0
POST_MM = 40.0
POST_SPACING_MM = 1200.0


def resolve_type(raw, types, default):
    types = tuple(types)
    if raw is None:
        return default
    text = str(raw).strip()
    if text == "":
        return default
    try:
        idx = int(text)
        if idx >= 1 and idx <= len(types):
            return types[idx - 1]
    except (TypeError, ValueError):
        pass
    token = text.lower().replace(" ", "_").replace("-", "_")
    if token in types:
        return token
    print("Unknown type {0}. Allowed: {1}".format(raw, ", ".join(types)))
    return default


def slope_percent(rise_mm, run_mm):
    return rise_mm / run_mm * 100.0


def deck_length_mm(run_mm, landing_mm):
    return run_mm + landing_mm


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _slope_mesh(x0, y0, x1, y1, z0, z1, thick):
    verts = [
        (x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0),
        (x0, y0, z0 - thick), (x1, y0, z1 - thick), (x1, y1, z1 - thick), (x0, y1, z0 - thick),
    ]
    faces = [
        [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
        [3, 2, 6, 7], [0, 3, 7, 4], [1, 5, 6, 2],
    ]
    return {"verts": verts, "faces": faces}


def _add_rail_posts(layout, x0, y0, z0, x1, y1, z1, height, post, spacing):
    length = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2)
    if length <= 0.0 or spacing <= 0.0:
        return
    count = max(1, int(math.ceil(length / spacing)))
    for i in range(count + 1):
        t = float(i) / float(count)
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        z = z0 + (z1 - z0) * t
        layout["cylinders"].append((x, y, z, z + height, 0.5 * post))
    layout["curves"].append([(x0, y0, z0 + height), (x1, y1, z1 + height)])


def layout_ramp(ramp_type, run, rise, width, landing, thick, kerb, railings, rail_h, post, spacing):
    layout = {"boxes": [], "meshes": [], "cylinders": [], "curves": []}
    use_landing = ramp_type != "straight"
    two_runs = ramp_type in ("two_runs", "l_shaped")
    run_rise = rise * 0.5 if two_runs else rise
    layout["meshes"].append(_slope_mesh(0.0, 0.0, run, width, 0.0, run_rise, thick))
    layout["boxes"].append(_box(0.0, 0.0, 0.0, run, kerb, run_rise))
    layout["boxes"].append(_box(0.0, width - kerb, 0.0, run, width, run_rise))
    layout["curves"].append([(0.0, 0.0, 0.0), (run, 0.0, run_rise), (run, width, run_rise), (0.0, width, 0.0), (0.0, 0.0, 0.0)])
    x_end = run
    z_end = run_rise
    if two_runs:
        if ramp_type == "l_shaped":
            layout["boxes"].append(_box(run, 0.0, run_rise - thick, run + landing, width + landing, run_rise))
            layout["meshes"].append(
                _slope_mesh(run, width, run + width, width + landing, run_rise, rise, thick)
            )
            x_end = run + width
            z_end = rise
        else:
            layout["boxes"].append(_box(run, 0.0, run_rise - thick, run + landing, width, run_rise))
            layout["meshes"].append(
                _slope_mesh(run + landing, 0.0, run + landing + run, width, run_rise, rise, thick)
            )
            x_end = run + landing + run
            z_end = rise
    elif use_landing:
        layout["boxes"].append(_box(run, 0.0, rise - thick, run + landing, width, rise))
        layout["boxes"].append(_box(run, 0.0, rise, run + landing, kerb, rise + kerb))
        layout["boxes"].append(_box(run, width - kerb, rise, run + landing, width, rise + kerb))
        x_end = run + landing
        z_end = rise
        layout["curves"].append([
            (run, 0.0, rise), (run + landing, 0.0, rise),
            (run + landing, width, rise), (run, width, rise), (run, 0.0, rise),
        ])
    if railings:
        _add_rail_posts(layout, 0.0, 0.5 * kerb, 0.0, run, 0.5 * kerb, run_rise, rail_h, post, spacing)
        _add_rail_posts(
            layout, 0.0, width - 0.5 * kerb, 0.0, run, width - 0.5 * kerb, run_rise, rail_h, post, spacing
        )
        if use_landing and not two_runs:
            _add_rail_posts(layout, run, 0.5 * kerb, rise, run + landing, 0.5 * kerb, rise, rail_h, post, spacing)
            _add_rail_posts(
                layout, run, width - 0.5 * kerb, rise, run + landing, width - 0.5 * kerb, rise, rail_h, post, spacing
            )
    layout["deck_length"] = deck_length_mm(run, landing) if ramp_type == "top_landing" else x_end
    layout["slope_percent"] = slope_percent(rise, run)
    layout["x_end"] = x_end
    layout["z_end"] = z_end
    return layout


def _self_check_landing_ramp():
    assert abs(slope_percent(400.0, 6000.0) - 6.666666666666667) < 1e-9
    assert deck_length_mm(6000.0, 1600.0) == 7600.0
    assert abs(slope_percent(400.0, 3600.0) - 11.11111111111111) < 1e-9
    assert resolve_type(None, RAMP_TYPES, DEFAULT_TYPE) == "top_landing"
    assert resolve_type("L shaped", RAMP_TYPES, DEFAULT_TYPE) == "l_shaped"
    layout = layout_ramp(
        "top_landing", 6000.0, 400.0, 1840.0, 1600.0, 80.0, 100.0, False, 900.0, 40.0, 1200.0
    )
    assert layout["deck_length"] == 7600.0
    assert abs(layout["slope_percent"] - 6.666666666666667) < 1e-9


if HAS_RHINO:

    def ensure_layer(name):
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def world_pt(origin, x, y, z, rotation_deg, flip):
        if flip:
            y = -y
        rad = math.radians(rotation_deg)
        c = math.cos(rad)
        s = math.sin(rad)
        return (
            origin[0] + x * c - y * s,
            origin[1] + x * s + y * c,
            origin[2] + z,
        )

    def add_box(box, origin, rotation_deg, flip, layer):
        x0, y0, z0, x1, y1, z1 = box
        corners = [
            world_pt(origin, x0, y0, z0, rotation_deg, flip),
            world_pt(origin, x1, y0, z0, rotation_deg, flip),
            world_pt(origin, x1, y1, z0, rotation_deg, flip),
            world_pt(origin, x0, y1, z0, rotation_deg, flip),
            world_pt(origin, x0, y0, z1, rotation_deg, flip),
            world_pt(origin, x1, y0, z1, rotation_deg, flip),
            world_pt(origin, x1, y1, z1, rotation_deg, flip),
            world_pt(origin, x0, y1, z1, rotation_deg, flip),
        ]
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def add_mesh(mesh, origin, rotation_deg, flip, layer):
        verts = [world_pt(origin, v[0], v[1], v[2], rotation_deg, flip) for v in mesh["verts"]]
        obj_id = rs.AddMesh(verts, mesh["faces"])
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def add_cyl(cyl, origin, rotation_deg, flip, layer):
        x, y, z0, z1, radius = cyl
        start = world_pt(origin, x, y, z0, rotation_deg, flip)
        base = rs.MovePlane(rs.WorldXYPlane(), start)
        obj_id = rs.AddCylinder(base, z1 - z0, radius)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def add_curve(points, origin, rotation_deg, flip, layer):
        if len(points) < 2:
            return None
        world = [world_pt(origin, p[0], p[1], p[2], rotation_deg, flip) for p in points]
        obj_id = rs.AddPolyline(world)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def prompt_yes(message, default_no=True):
        default = "No" if default_no else "Yes"
        choice = rs.GetString(message, default, ["Yes", "No"])
        if choice is None:
            return None
        return choice.strip().lower() in ("yes", "y")

    def generate():
        origin = rs.GetPoint("Start of ramp run")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(RAMP_TYPES))
        if raw_type is None:
            return
        ramp_type = resolve_type(raw_type, RAMP_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        run = rs.GetReal("Run", RUN_MM * unit_scale)
        if run is None or run <= 0.0:
            return
        rise = rs.GetReal("Rise", RISE_MM * unit_scale)
        if rise is None or rise <= 0.0:
            return
        width = rs.GetReal("Width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        landing = LANDING_MM * unit_scale
        if ramp_type != "straight":
            landing = rs.GetReal("Landing depth", LANDING_MM * unit_scale)
            if landing is None or landing <= 0.0:
                return
        railings = prompt_yes("Add railings?", True)
        if railings is None:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip ramp?", True)
        if flip is None:
            return
        layout = layout_ramp(
            ramp_type, run, rise, width, landing,
            DECK_THICK_MM * unit_scale, KERB_MM * unit_scale, railings,
            RAIL_MM * unit_scale, POST_MM * unit_scale, POST_SPACING_MM * unit_scale,
        )
        layer_solid = "Ramp_Landing"
        layer_plan = "Ramp_Landing_Plan"
        ensure_layer(layer_solid)
        ensure_layer(layer_plan)
        rs.EnableRedraw(False)
        try:
            for box in layout["boxes"]:
                add_box(box, origin, rotation, flip, layer_solid)
            for mesh in layout["meshes"]:
                add_mesh(mesh, origin, rotation, flip, layer_solid)
            for cyl in layout["cylinders"]:
                add_cyl(cyl, origin, rotation, flip, layer_solid)
            for curve in layout["curves"]:
                add_curve(curve, origin, rotation, flip, layer_plan)
        finally:
            rs.EnableRedraw(True)
        print(
            "Ramp ({0}): deck length {1:.1f}, slope {2:.2f} percent".format(
                ramp_type, layout["deck_length"], layout["slope_percent"]
            )
        )


def main():
    _self_check_landing_ramp()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
