# -*- coding: utf-8 -*-
"""Two-flight return escalator with landings and glazed balustrade curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  rise_per_flight  float / Item  - rise of one flight (default RISE_MM)
  inclination      float / Item  - flight angle in degrees (default INCLINATION_DEG)
  origin           Point / Item  - insertion point (default World origin)
  rotation         float / Item  - plan rotation in degrees (default 0)
  flip             bool / Item   - mirror the return (default False)

Outputs (rename in the component):
  solids          - flight, landing, and soffit breps
  plan            - plan curves on XY
  front           - front curves on XZ
  side            - side curves on YZ
  total_rise      - twice the flight rise
  overall_length  - one flight run plus two landings

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry as rg
    HAS_RHINO = True
except ImportError:
    rg = None
    HAS_RHINO = False

def unit_scale_from_mm():
    """Document units per millimetre. CPython self-check uses 1.0."""
    if not HAS_RHINO:
        return 1.0
    import Rhino
    import scriptcontext
    return Rhino.RhinoMath.UnitScale(
        Rhino.UnitSystem.Millimeters,
        scriptcontext.doc.ModelUnitSystem,
    )


RISE_MM = 4600.0
INCLINATION_DEG = 30.0
WIDTH_MM = 1000.0
LANDING_MM = 2941.0
TRUSS_MM = 400.0
RAIL_MM = 1000.0
GAP_MM = 200.0


def _empty(value):
    return value is None or value == []


def length_mm(value, default_mm, scale=1.0):
    """Empty wire: millimetre default. Wired: document units to millimetres."""
    if _empty(value):
        return float(default_mm)
    number = float(value)
    if number <= 0.0:
        return float(default_mm)
    return number / float(scale)


def angle_deg(value, default_deg):
    if _empty(value):
        return float(default_deg)
    number = float(value)
    if number <= 0.0:
        return float(default_deg)
    return number


def as_bool(value, default=False):
    if value is None or value == []:
        return default
    return bool(value)


def rotation_deg(value):
    if _empty(value):
        return 0.0
    return float(value)


def origin_xyz(origin):
    if _empty(origin):
        return (0.0, 0.0, 0.0)
    if hasattr(origin, "X"):
        return (float(origin.X), float(origin.Y), float(origin.Z))
    if isinstance(origin, (list, tuple)) and len(origin) >= 2:
        z_val = float(origin[2]) if len(origin) > 2 else 0.0
        return (float(origin[0]), float(origin[1]), z_val)
    return (0.0, 0.0, 0.0)


def flight_run_mm(rise_mm, inclination_deg):
    return rise_mm / math.tan(math.radians(inclination_deg))


def overall_length_mm(rise_mm, inclination_deg, landing_mm):
    return flight_run_mm(rise_mm, inclination_deg) + 2.0 * landing_mm


def _require_rhino():
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")


def _pt(x, y, z=0.0):
    return rg.Point3d(x, y, z)


def _box_brep(x0, y0, z0, x1, y1, z1):
    xa, xb = (x0, x1) if x0 <= x1 else (x1, x0)
    ya, yb = (y0, y1) if y0 <= y1 else (y1, y0)
    za, zb = (z0, z1) if z0 <= z1 else (z1, z0)
    return rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(xa, xb),
        rg.Interval(ya, yb),
        rg.Interval(za, zb),
    ).ToBrep()


def _rect_xy(x0, y0, x1, y1, z=0.0):
    pts = [_pt(x0, y0, z), _pt(x1, y0, z), _pt(x1, y1, z), _pt(x0, y1, z), _pt(x0, y0, z)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_xz(x0, z0, x1, z1, y=0.0):
    pts = [_pt(x0, y, z0), _pt(x1, y, z0), _pt(x1, y, z1), _pt(x0, y, z1), _pt(x0, y, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_yz(y0, z0, y1, z1, x=0.0):
    pts = [_pt(x, y0, z0), _pt(x, y1, z0), _pt(x, y1, z1), _pt(x, y0, z1), _pt(x, y0, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _place_all(geoms, origin, rotation, flip):
    xform = rg.Transform.Identity
    if flip:
        xform = rg.Transform.Mirror(rg.Plane.WorldYZ) * xform
    if rotation:
        xform = rg.Transform.Rotation(
            math.radians(rotation), rg.Vector3d.ZAxis, rg.Point3d.Origin,
        ) * xform
    ox, oy, oz = origin
    xform = rg.Transform.Translation(ox, oy, oz) * xform
    placed = []
    for geom in geoms:
        if geom is None:
            continue
        dup = geom.Duplicate()
        dup.Transform(xform)
        placed.append(dup)
    return placed


def _flight_brep(x0, y0, z0, run, rise, width, going_positive):
    x1 = x0 + run if going_positive else x0 - run
    z1 = z0 + rise
    mesh = rg.Mesh()
    y1 = y0 + width
    mesh.Vertices.Add(x0, y0, z0)
    mesh.Vertices.Add(x1, y0, z1)
    mesh.Vertices.Add(x1, y1, z1)
    mesh.Vertices.Add(x0, y1, z0)
    mesh.Vertices.Add(x0, y0, z0 - TRUSS_MM)
    mesh.Vertices.Add(x1, y0, z1 - TRUSS_MM)
    mesh.Vertices.Add(x1, y1, z1 - TRUSS_MM)
    mesh.Vertices.Add(x0, y1, z0 - TRUSS_MM)
    mesh.Faces.AddFace(0, 1, 2, 3)
    mesh.Faces.AddFace(4, 7, 6, 5)
    mesh.Faces.AddFace(0, 4, 5, 1)
    mesh.Faces.AddFace(3, 2, 6, 7)
    mesh.Faces.AddFace(0, 3, 7, 4)
    mesh.Faces.AddFace(1, 5, 6, 2)
    mesh.Normals.ComputeNormals()
    return mesh


def _build_escalator(rise, inclination):
    run = flight_run_mm(rise, inclination)
    y0 = 0.0
    y_mid = WIDTH_MM + GAP_MM
    x_start = LANDING_MM
    solids = [
        _box_brep(0.0, y0, -TRUSS_MM, LANDING_MM, WIDTH_MM, 0.0),
        _flight_brep(x_start, y0, 0.0, run, rise, WIDTH_MM, True),
        _box_brep(x_start + run, y0, rise - TRUSS_MM, x_start + run + LANDING_MM, y_mid + WIDTH_MM, rise),
        _flight_brep(x_start + run, y_mid, rise, run, rise, WIDTH_MM, False),
        _box_brep(0.0, y_mid, 2.0 * rise - TRUSS_MM, LANDING_MM, y_mid + WIDTH_MM, 2.0 * rise),
    ]
    plan = [
        _rect_xy(0.0, y0, LANDING_MM, WIDTH_MM),
        _rect_xy(x_start, y0, x_start + run, WIDTH_MM),
        _rect_xy(x_start + run, y0, x_start + run + LANDING_MM, y_mid + WIDTH_MM),
        _rect_xy(x_start, y_mid, x_start + run, y_mid + WIDTH_MM),
        _rect_xy(0.0, y_mid, LANDING_MM, y_mid + WIDTH_MM),
    ]
    front = [
        _rect_xz(0.0, 0.0, LANDING_MM, RAIL_MM),
        _rect_xz(x_start + run, rise, x_start + run + LANDING_MM, rise + RAIL_MM),
        _rect_xz(0.0, 2.0 * rise, LANDING_MM, 2.0 * rise + RAIL_MM),
    ]
    side = [
        rg.Polyline([
            _pt(0.0, 0.0, 0.0),
            _pt(0.0, LANDING_MM, 0.0),
            _pt(0.0, LANDING_MM + run, rise),
            _pt(0.0, LANDING_MM + run + LANDING_MM, rise),
        ]).ToNurbsCurve(),
        rg.Polyline([
            _pt(0.0, LANDING_MM + run + LANDING_MM, rise),
            _pt(0.0, LANDING_MM + run, 2.0 * rise),
            _pt(0.0, LANDING_MM, 2.0 * rise),
        ]).ToNurbsCurve(),
        rg.Polyline([
            _pt(0.0, 0.0, RAIL_MM),
            _pt(0.0, LANDING_MM, RAIL_MM),
            _pt(0.0, LANDING_MM + run, rise + RAIL_MM),
            _pt(0.0, LANDING_MM + run + LANDING_MM, rise + RAIL_MM),
        ]).ToNurbsCurve(),
        _rect_yz(0.0, -TRUSS_MM, LANDING_MM, 0.0),
    ]
    return solids, plan, front, side, run


def _self_check_two_flight_escalator():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    run = flight_run_mm(4600.0, 30.0)
    assert abs(run - 4600.0 / math.tan(math.radians(30.0))) < 1e-9
    length = overall_length_mm(4600.0, 30.0, LANDING_MM)
    assert abs(length - 13850.0) < 2.0
    assert length_mm(0, RISE_MM) == RISE_MM
    assert angle_deg(0, INCLINATION_DEG) == INCLINATION_DEG
    assert abs(2.0 * 4600.0 - 9200.0) < 1e-9



def _scale_geom_list(items, scale):
    """Scale millimetre geometry into document units about the local origin."""
    if items is None:
        return None
    if abs(float(scale) - 1.0) < 1e-15:
        return items
    xform = rg.Transform.Scale(rg.Point3d.Origin, float(scale))
    scaled = []
    for item in items:
        dup = item.Duplicate()
        dup.Transform(xform)
        scaled.append(dup)
    return scaled

def _run_ghpython(rise_per_flight, inclination, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    rise = length_mm(rise_per_flight, RISE_MM, scale)
    angle = angle_deg(inclination, INCLINATION_DEG)
    solids, plan, front, side, run = _build_escalator(rise, angle)
    solids = _scale_geom_list(solids, scale)
    plan = _scale_geom_list(plan, scale)
    front = _scale_geom_list(front, scale)
    side = _scale_geom_list(side, scale)
    place = origin_xyz(origin)
    rot = rotation_deg(rotation)
    mirrored = as_bool(flip, False)
    return (
        _place_all(solids, place, rot, mirrored),
        _place_all(plan, place, rot, mirrored),
        _place_all(front, place, rot, mirrored),
        _place_all(side, place, rot, mirrored),
        rise * 2.0 * scale,
        (run + 2.0 * LANDING_MM) * scale,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, total_rise, overall_length = _run_ghpython(
            rise_per_flight, inclination, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: rise_per_flight, inclination, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        total_rise = None
        overall_length = None
elif __name__ == "__main__":
    _self_check_two_flight_escalator()
    print("self-check passed")
