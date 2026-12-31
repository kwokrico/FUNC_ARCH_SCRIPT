# -*- coding: utf-8 -*-
"""Straight landing ramp with kerbs, handrail curves, slope, and deck length.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  run       float / Item  - horizontal run of the slope (default RUN_MM)
  rise      float / Item  - vertical rise (default RISE_MM)
  width     float / Item  - overall width (default WIDTH_MM)
  landing   float / Item  - top landing depth (default LANDING_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror the ramp (default False)

Outputs (rename in the component):
  solids         - deck, landing, and kerb breps
  plan           - plan curves on XY
  front          - front curves on XZ
  side           - side curves on YZ
  deck_length    - run + landing
  slope_percent  - rise / run * 100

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


RUN_MM = 6000.0
RISE_MM = 400.0
WIDTH_MM = 1840.0
LANDING_MM = 1600.0
DECK_THICK_MM = 80.0
KERB_MM = 100.0
RAIL_MM = 900.0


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


def slope_percent(rise_mm, run_mm):
    return rise_mm / run_mm * 100.0


def deck_length_mm(run_mm, landing_mm):
    return run_mm + landing_mm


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


def _slope_mesh(run, rise, width):
    mesh = rg.Mesh()
    mesh.Vertices.Add(0.0, 0.0, 0.0)
    mesh.Vertices.Add(run, 0.0, rise)
    mesh.Vertices.Add(run, width, rise)
    mesh.Vertices.Add(0.0, width, 0.0)
    mesh.Vertices.Add(0.0, 0.0, -DECK_THICK_MM)
    mesh.Vertices.Add(run, 0.0, rise - DECK_THICK_MM)
    mesh.Vertices.Add(run, width, rise - DECK_THICK_MM)
    mesh.Vertices.Add(0.0, width, -DECK_THICK_MM)
    mesh.Faces.AddFace(0, 1, 2, 3)
    mesh.Faces.AddFace(4, 7, 6, 5)
    mesh.Faces.AddFace(0, 4, 5, 1)
    mesh.Faces.AddFace(3, 2, 6, 7)
    mesh.Faces.AddFace(0, 3, 7, 4)
    mesh.Faces.AddFace(1, 5, 6, 2)
    mesh.Normals.ComputeNormals()
    return mesh


def _build_ramp(run, rise, width, landing):
    solids = [
        _slope_mesh(run, rise, width),
        _box_brep(run, 0.0, rise - DECK_THICK_MM, run + landing, width, rise),
        _box_brep(0.0, 0.0, 0.0, run, KERB_MM, rise),
        _box_brep(0.0, width - KERB_MM, 0.0, run, width, rise),
        _box_brep(run, 0.0, rise, run + landing, KERB_MM, rise + KERB_MM),
        _box_brep(run, width - KERB_MM, rise, run + landing, width, rise + KERB_MM),
    ]
    plan = [
        _rect_xy(0.0, 0.0, run, width),
        _rect_xy(run, 0.0, run + landing, width),
        rg.LineCurve(_pt(0.0, KERB_MM, 0.0), _pt(run, KERB_MM, 0.0)),
        rg.LineCurve(_pt(0.0, width - KERB_MM, 0.0), _pt(run, width - KERB_MM, 0.0)),
    ]
    front = [
        _rect_xz(0.0, 0.0, width, RAIL_MM),
        _rect_xz(0.0, rise, width, rise + RAIL_MM),
    ]
    side = [
        rg.Polyline([
            _pt(0.0, 0.0, 0.0),
            _pt(0.0, run, rise),
            _pt(0.0, run + landing, rise),
        ]).ToNurbsCurve(),
        rg.Polyline([
            _pt(0.0, 0.0, RAIL_MM),
            _pt(0.0, run, rise + RAIL_MM),
            _pt(0.0, run + landing, rise + RAIL_MM),
        ]).ToNurbsCurve(),
        rg.Polyline([
            _pt(0.0, 0.0, RAIL_MM * 0.5),
            _pt(0.0, run, rise + RAIL_MM * 0.5),
            _pt(0.0, run + landing, rise + RAIL_MM * 0.5),
        ]).ToNurbsCurve(),
    ]
    return solids, plan, front, side


def _self_check_landing_ramp():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(slope_percent(400.0, 6000.0) - 6.666666666666667) < 1e-9
    assert deck_length_mm(6000.0, 1600.0) == 7600.0
    assert abs(slope_percent(400.0, 3600.0) - 11.11111111111111) < 1e-9
    assert length_mm(0, RUN_MM) == RUN_MM
    assert length_mm(8400.0, RUN_MM) == 8400.0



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

def _run_ghpython(run, rise, width, landing, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    run_mm = length_mm(run, RUN_MM, scale)
    rise_mm = length_mm(rise, RISE_MM, scale)
    width_mm = length_mm(width, WIDTH_MM, scale)
    landing_mm = length_mm(landing, LANDING_MM, scale)
    solids, plan, front, side = _build_ramp(run_mm, rise_mm, width_mm, landing_mm)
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
        deck_length_mm(run_mm, landing_mm, scale),
        slope_percent(rise_mm, run_mm),
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, deck_length, slope_percent = _run_ghpython(
            run, rise, width, landing, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: run, rise, width, landing, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        deck_length = None
        slope_percent = None
elif __name__ == "__main__":
    _self_check_landing_ramp()
    print("self-check passed")
