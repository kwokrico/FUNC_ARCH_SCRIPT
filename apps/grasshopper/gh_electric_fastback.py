# -*- coding: utf-8 -*-
"""Simplified electric fastback massing with plan/front/side curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - reverse facing (default False)

Outputs (rename in the component):
  solids  - body, cabin, and wheel breps
  plan    - plan curves on XY
  front   - front curves on XZ
  side    - side curves on YZ
  length  - overall length
  width   - body width
  height  - overall height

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


LENGTH_MM = 4850.0
WIDTH_MM = 1880.0
HEIGHT_MM = 1480.0
WHEEL_R_MM = 330.0
WHEEL_W_MM = 220.0
BODY_Z_MM = 280.0
CABIN_Z_MM = 780.0


def _empty(value):
    return value is None or value == []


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


def _wheel(cx, cy):
    plane = rg.Plane(_pt(cx, cy - WHEEL_W_MM * 0.5, WHEEL_R_MM), rg.Vector3d.YAxis)
    return rg.Cylinder(rg.Circle(plane, WHEEL_R_MM), WHEEL_W_MM).ToBrep(True, True)


def _rect_xy(x0, y0, x1, y1, z=0.0):
    pts = [_pt(x0, y0, z), _pt(x1, y0, z), _pt(x1, y1, z), _pt(x0, y1, z), _pt(x0, y0, z)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_xz(x0, z0, x1, z1, y=0.0):
    pts = [_pt(x0, y, z0), _pt(x1, y, z0), _pt(x1, y, z1), _pt(x0, y, z1), _pt(x0, y, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_yz(y0, z0, y1, z1, x=0.0):
    pts = [_pt(x, y0, z0), _pt(x, y1, z0), _pt(x, y1, z1), _pt(x, y0, z1), _pt(x, y0, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _circle_xz(cx, cz, radius):
    return rg.Circle(rg.Plane(_pt(cx, 0.0, cz), rg.Vector3d.YAxis), radius).ToNurbsCurve()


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


def _build_car():
    hw = WIDTH_MM * 0.5
    solids = [
        _box_brep(200.0, -hw + 80.0, BODY_Z_MM, LENGTH_MM - 200.0, hw - 80.0, CABIN_Z_MM),
        _box_brep(1400.0, -hw + 160.0, CABIN_Z_MM, 3400.0, hw - 160.0, HEIGHT_MM),
        _box_brep(0.0, -hw + 120.0, BODY_Z_MM, 400.0, hw - 120.0, 620.0),
        _box_brep(LENGTH_MM - 350.0, -hw + 120.0, BODY_Z_MM, LENGTH_MM, hw - 120.0, 700.0),
        _wheel(900.0, -hw + WHEEL_W_MM * 0.5),
        _wheel(900.0, hw - WHEEL_W_MM * 0.5),
        _wheel(LENGTH_MM - 950.0, -hw + WHEEL_W_MM * 0.5),
        _wheel(LENGTH_MM - 950.0, hw - WHEEL_W_MM * 0.5),
    ]
    plan = [
        _rect_xy(0.0, -hw, LENGTH_MM, hw),
        _rect_xy(1400.0, -hw + 160.0, 3400.0, hw - 160.0),
        _rect_xy(780.0, -hw, 1020.0, -hw + WHEEL_W_MM),
        _rect_xy(780.0, hw - WHEEL_W_MM, 1020.0, hw),
        _rect_xy(LENGTH_MM - 1070.0, -hw, LENGTH_MM - 830.0, -hw + WHEEL_W_MM),
        _rect_xy(LENGTH_MM - 1070.0, hw - WHEEL_W_MM, LENGTH_MM - 830.0, hw),
    ]
    front = [
        _rect_xz(-hw, BODY_Z_MM, hw, HEIGHT_MM),
        _rect_xz(-hw + 160.0, CABIN_Z_MM, hw - 160.0, HEIGHT_MM),
    ]
    side = [
        rg.Polyline([
            _pt(0.0, 0.0, BODY_Z_MM),
            _pt(0.0, LENGTH_MM, BODY_Z_MM),
            _pt(0.0, LENGTH_MM - 200.0, 700.0),
            _pt(0.0, 3400.0, HEIGHT_MM),
            _pt(0.0, 1400.0, HEIGHT_MM),
            _pt(0.0, 400.0, 620.0),
            _pt(0.0, 0.0, BODY_Z_MM),
        ]).ToNurbsCurve(),
        _circle_xz(900.0, WHEEL_R_MM, WHEEL_R_MM),
        _circle_xz(LENGTH_MM - 950.0, WHEEL_R_MM, WHEEL_R_MM),
    ]
    return solids, plan, front, side


def _self_check_electric_fastback():
    assert abs(WIDTH_MM * 0.001 - WIDTH_MM / 1000.0) < 1e-12
    assert LENGTH_MM == 4850.0
    assert WIDTH_MM == 1880.0
    assert HEIGHT_MM == 1480.0
    assert origin_xyz(None) == (0.0, 0.0, 0.0)
    assert rotation_deg(0) == 0.0
    assert as_bool(None, False) is False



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

def _run_ghpython(origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_car()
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
        LENGTH_MM * scale,
        WIDTH_MM * scale,
        HEIGHT_MM * scale,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, length, width, height = _run_ghpython(
            origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        length = None
        width = None
        height = None
elif __name__ == "__main__":
    _self_check_electric_fastback()
    print("self-check passed")
