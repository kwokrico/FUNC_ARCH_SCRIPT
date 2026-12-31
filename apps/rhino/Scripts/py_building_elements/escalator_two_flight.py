# -*- coding: utf-8 -*-
"""Escalator family: single, parallel, or two-flight return, classic or glazed.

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

ESCALATOR_TYPES = (
    "classic_single",
    "classic_parallel",
    "classic_two_flight_return",
    "glazed_single",
    "glazed_parallel",
    "glazed_two_flight_return",
)
DEFAULT_TYPE = "classic_two_flight_return"
RISE_MM = 4600.0
INCLINATION_DEG = 30.0
WIDTH_MM = 1000.0
LANDING_MM = 2941.0
TRUSS_MM = 400.0
RAIL_MM = 1000.0
GAP_MM = 200.0
GLASS_MM = 12.0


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


def flight_run_mm(rise_mm, inclination_deg):
    return rise_mm / math.tan(math.radians(inclination_deg))


def overall_length_two_flight_mm(rise_mm, inclination_deg, landing_mm):
    return flight_run_mm(rise_mm, inclination_deg) + 2.0 * landing_mm


def _box(x0, y0, z0, x1, y1, z1):
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _flight_mesh(x0, y0, z0, run, rise, width, going_positive, truss):
    x1 = x0 + run if going_positive else x0 - run
    z1 = z0 + rise
    y1 = y0 + width
    verts = [
        (x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0),
        (x0, y0, z0 - truss), (x1, y0, z1 - truss), (x1, y1, z1 - truss), (x0, y1, z0 - truss),
    ]
    faces = [
        [0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1],
        [3, 2, 6, 7], [0, 3, 7, 4], [1, 5, 6, 2],
    ]
    return {"verts": verts, "faces": faces}


def _add_unit(
        layout, rise, run, width, landing, truss, y0, two_flight, glazed, glass, rail,
        gap=GAP_MM):
    y1 = y0 + width
    layout["boxes"].append(_box(0.0, y0, -truss, landing, y1, 0.0))
    layout["meshes"].append(_flight_mesh(landing, y0, 0.0, run, rise, width, True, truss))
    x_top = landing + run
    if two_flight:
        y_mid = y1 + gap
        layout["boxes"].append(_box(x_top, y0, rise - truss, x_top + landing, y_mid + width, rise))
        layout["meshes"].append(_flight_mesh(x_top, y_mid, rise, run, rise, width, False, truss))
        layout["boxes"].append(_box(0.0, y_mid, 2.0 * rise - truss, landing, y_mid + width, 2.0 * rise))
        layout["curves"].append([(0.0, y0, 0.0), (landing + run + landing, y0, 0.0)])
    else:
        layout["boxes"].append(_box(x_top, y0, rise - truss, x_top + landing, y1, rise))
        layout["curves"].append([(0.0, y0, 0.0), (x_top + landing, y0, 0.0)])
    if glazed:
        layout["boxes"].append(_box(landing, y0, 0.0, landing + run, y0 + glass, rise + rail))
        layout["boxes"].append(_box(landing, y1 - glass, 0.0, landing + run, y1, rise + rail))


def layout_escalator(
        esc_type, rise, inclination, width, landing, truss, rail, glass, gap=GAP_MM):
    layout = {"boxes": [], "meshes": [], "curves": []}
    run = flight_run_mm(rise, inclination)
    two_flight = "two_flight" in esc_type
    parallel = "parallel" in esc_type
    glazed = esc_type.startswith("glazed")
    _add_unit(
        layout, rise, run, width, landing, truss, 0.0, two_flight, glazed, glass, rail, gap)
    if parallel:
        y2 = (width + gap) * (2.0 if two_flight else 1.0)
        if two_flight:
            y2 = width + gap + width + gap
        _add_unit(
            layout, rise, run, width, landing, truss, y2, two_flight, glazed, glass, rail, gap)
    if two_flight:
        overall = overall_length_two_flight_mm(rise, inclination, landing)
        total_rise = 2.0 * rise
    else:
        overall = run + 2.0 * landing
        total_rise = rise
    layout["run"] = run
    layout["overall_length"] = overall
    layout["total_rise"] = total_rise
    return layout


def _self_check_two_flight_escalator():
    run = flight_run_mm(4600.0, 30.0)
    assert abs(run - 4600.0 / math.tan(math.radians(30.0))) < 1e-9
    length = overall_length_two_flight_mm(4600.0, 30.0, LANDING_MM)
    assert abs(length - 13850.0) < 2.0
    assert resolve_type(None, ESCALATOR_TYPES, DEFAULT_TYPE) == "classic_two_flight_return"
    assert resolve_type("Glazed Parallel", ESCALATOR_TYPES, DEFAULT_TYPE) == "glazed_parallel"
    layout = layout_escalator(
        "classic_two_flight_return", 4600.0, 30.0, 1000.0, LANDING_MM, 400.0, 1000.0, 12.0
    )
    assert abs(layout["overall_length"] - 13850.0) < 2.0
    assert layout["total_rise"] == 9200.0
    assert abs(GAP_MM * 0.001 - 0.2) < 1e-12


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
        origin = rs.GetPoint("Start of escalator")
        if origin is None:
            return
        raw_type = rs.GetString("Type", DEFAULT_TYPE, list(ESCALATOR_TYPES))
        if raw_type is None:
            return
        esc_type = resolve_type(raw_type, ESCALATOR_TYPES, DEFAULT_TYPE)
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        rise = rs.GetReal("Rise per flight", RISE_MM * unit_scale)
        if rise is None or rise <= 0.0:
            return
        inclination = rs.GetReal("Inclination (degrees)", INCLINATION_DEG)
        if inclination is None or inclination <= 0.0:
            return
        rotation = rs.GetReal("Plan rotation (degrees)", 0.0)
        if rotation is None:
            return
        flip = prompt_yes("Flip escalator?", True)
        if flip is None:
            return
        layout = layout_escalator(
            esc_type, rise, inclination,
            WIDTH_MM * unit_scale, LANDING_MM * unit_scale, TRUSS_MM * unit_scale,
            RAIL_MM * unit_scale, GLASS_MM * unit_scale, GAP_MM * unit_scale,
        )
        layer_solid = "Escalator"
        layer_plan = "Escalator_Plan"
        ensure_layer(layer_solid)
        ensure_layer(layer_plan)
        rs.EnableRedraw(False)
        try:
            for box in layout["boxes"]:
                add_box(box, origin, rotation, flip, layer_solid)
            for mesh in layout["meshes"]:
                add_mesh(mesh, origin, rotation, flip, layer_solid)
            for curve in layout["curves"]:
                add_curve(curve, origin, rotation, flip, layer_plan)
        finally:
            rs.EnableRedraw(True)
        print(
            "Escalator ({0}): total rise {1:.1f}, overall length {2:.1f}".format(
                esc_type, layout["total_rise"], layout["overall_length"]
            )
        )


def main():
    _self_check_two_flight_escalator()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
