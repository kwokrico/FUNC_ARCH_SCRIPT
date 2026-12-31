# -*- coding: utf-8 -*-
"""Ergonomic chair with seat, back, headrest, and five-star base.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  seat_height  float / Item  - seat height (default SEAT_HEIGHT_MM)
  origin       Point / Item  - insertion point (default World origin)
  rotation     float / Item  - plan rotation in degrees (default 0)
  flip         bool / Item   - mirror the chair (default False)

Outputs (rename in the component):
  solids  - seat, back, headrest, stem, and base breps
  plan    - plan curves on XY
  front   - front curves on XZ
  side    - side curves on YZ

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


SEAT_HEIGHT_MM = 450.0
SEAT_W_MM = 500.0
SEAT_D_MM = 480.0
SEAT_THICK_MM = 50.0
BACK_H_MM = 520.0
HEAD_W_MM = 280.0
HEAD_H_MM = 140.0
STEM_R_MM = 30.0
BASE_R_MM = 320.0
BASE_H_MM = 40.0
ARM_H_MM = 220.0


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


def _cyl_brep(cx, cy, z0, radius, height):
    plane = rg.Plane(_pt(cx, cy, z0), rg.Vector3d.ZAxis)
    return rg.Cylinder(rg.Circle(plane, radius), height).ToBrep(True, True)


def _rect_xy(x0, y0, x1, y1, z=0.0):
    pts = [_pt(x0, y0, z), _pt(x1, y0, z), _pt(x1, y1, z), _pt(x0, y1, z), _pt(x0, y0, z)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_xz(x0, z0, x1, z1, y=0.0):
    pts = [_pt(x0, y, z0), _pt(x1, y, z0), _pt(x1, y, z1), _pt(x0, y, z1), _pt(x0, y, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_yz(y0, z0, y1, z1, x=0.0):
    pts = [_pt(x, y0, z0), _pt(x, y1, z0), _pt(x, y1, z1), _pt(x, y0, z1), _pt(x, y0, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _circle_xy(radius):
    return rg.Circle(rg.Plane.WorldXY, radius).ToNurbsCurve()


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


def _build_chair(seat_h):
    hw = SEAT_W_MM * 0.5
    hd = SEAT_D_MM * 0.5
    solids = [
        _box_brep(-hw, -hd, seat_h, hw, hd, seat_h + SEAT_THICK_MM),
        _box_brep(-hw, hd - 50.0, seat_h + SEAT_THICK_MM, hw, hd, seat_h + SEAT_THICK_MM + BACK_H_MM),
        _box_brep(-HEAD_W_MM * 0.5, hd - 40.0, seat_h + SEAT_THICK_MM + BACK_H_MM,
                  HEAD_W_MM * 0.5, hd, seat_h + SEAT_THICK_MM + BACK_H_MM + HEAD_H_MM),
        _box_brep(-hw - 40.0, -80.0, seat_h + SEAT_THICK_MM, -hw, 80.0, seat_h + SEAT_THICK_MM + ARM_H_MM),
        _box_brep(hw, -80.0, seat_h + SEAT_THICK_MM, hw + 40.0, 80.0, seat_h + SEAT_THICK_MM + ARM_H_MM),
        _cyl_brep(0.0, 0.0, BASE_H_MM, STEM_R_MM, seat_h - BASE_H_MM),
        _cyl_brep(0.0, 0.0, 0.0, BASE_R_MM, BASE_H_MM),
    ]
    plan = [
        _rect_xy(-hw, -hd, hw, hd),
        _circle_xy(BASE_R_MM),
        _rect_xy(-hw, hd - 50.0, hw, hd),
    ]
    top = seat_h + SEAT_THICK_MM + BACK_H_MM + HEAD_H_MM
    front = [
        _rect_xz(-hw, seat_h, hw, seat_h + SEAT_THICK_MM),
        _rect_xz(-hw, seat_h + SEAT_THICK_MM, hw, seat_h + SEAT_THICK_MM + BACK_H_MM),
        _rect_xz(-HEAD_W_MM * 0.5, seat_h + SEAT_THICK_MM + BACK_H_MM, HEAD_W_MM * 0.5, top),
        _rect_xz(-STEM_R_MM, BASE_H_MM, STEM_R_MM, seat_h),
        _rect_xz(-BASE_R_MM, 0.0, BASE_R_MM, BASE_H_MM),
    ]
    side = [
        _rect_yz(-hd, seat_h, hd, seat_h + SEAT_THICK_MM),
        _rect_yz(hd - 50.0, seat_h + SEAT_THICK_MM, hd, top),
        _rect_yz(-STEM_R_MM, BASE_H_MM, STEM_R_MM, seat_h),
        _rect_yz(-BASE_R_MM, 0.0, BASE_R_MM, BASE_H_MM),
    ]
    return solids, plan, front, side


def _self_check_ergonomic_chair():
    assert abs(length_mm(SEAT_HEIGHT_MM * 0.001, SEAT_HEIGHT_MM, 0.001) - SEAT_HEIGHT_MM) < 1e-9
    assert abs(length_mm(None, SEAT_HEIGHT_MM, 0.001) - SEAT_HEIGHT_MM) < 1e-9
    assert length_mm(0, SEAT_HEIGHT_MM) == SEAT_HEIGHT_MM
    assert length_mm(500.0, SEAT_HEIGHT_MM) == 500.0
    assert BASE_R_MM == 320.0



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

def _run_ghpython(seat_height, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_chair(length_mm(seat_height, SEAT_HEIGHT_MM, scale))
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
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side = _run_ghpython(
            seat_height, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: seat_height, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_ergonomic_chair()
    print("self-check passed")
