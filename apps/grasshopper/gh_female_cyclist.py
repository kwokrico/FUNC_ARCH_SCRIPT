# -*- coding: utf-8 -*-
"""Simplified standing cyclist with bicycle, scaled from figure height.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  height    float / Item  - figure height (default HEIGHT_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror facing (default False)

Outputs (rename in the component):
  solids  - person and bicycle breps
  plan    - plan curves on XY
  front   - front curves on XZ
  side    - side curves on YZ
  length  - scaled overall length
  width   - scaled overall width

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


HEIGHT_MM = 1620.0
LENGTH_MM = 1708.0
WIDTH_MM = 1112.0
REF_HEIGHT_MM = 1620.0
WHEEL_R_MM = 340.0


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


def scale_from_height(height_mm):
    return height_mm / REF_HEIGHT_MM


def cyclist_length_mm(height_mm):
    return LENGTH_MM * scale_from_height(height_mm)


def cyclist_width_mm(height_mm):
    return WIDTH_MM * scale_from_height(height_mm)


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


def _wheel(cx, radius, width):
    plane = rg.Plane(_pt(cx, -width * 0.5, radius), rg.Vector3d.YAxis)
    return rg.Cylinder(rg.Circle(plane, radius), width).ToBrep(True, True)


def _build_cyclist(height):
    scale = scale_from_height(height)
    length = cyclist_length_mm(height)
    width = cyclist_width_mm(height)
    wheel_r = WHEEL_R_MM * scale
    bike_w = 40.0 * scale
    solids = [
        _wheel(wheel_r + 40.0 * scale, wheel_r, bike_w),
        _wheel(length - wheel_r - 40.0 * scale, wheel_r, bike_w),
        _box_brep(wheel_r, -20.0 * scale, wheel_r, length - wheel_r, 20.0 * scale, wheel_r + 40.0 * scale),
        _box_brep(length * 0.42, -80.0 * scale, wheel_r + 40.0 * scale, length * 0.50, 80.0 * scale, height * 0.55),
        _box_brep(length * 0.38, -120.0 * scale, 0.0, length * 0.48, -40.0 * scale, height * 0.48),
        _box_brep(length * 0.38, 40.0 * scale, 0.0, length * 0.48, 120.0 * scale, height * 0.48),
        _box_brep(length * 0.36, -140.0 * scale, height * 0.48, length * 0.52, 140.0 * scale, height * 0.82),
        rg.Sphere(_pt(length * 0.44, 0.0, height * 0.90), 90.0 * scale).ToBrep(),
        _box_brep(length * 0.50, -20.0 * scale, height * 0.55, length - wheel_r, 20.0 * scale, height * 0.62),
    ]
    plan = [
        _rect_xy(0.0, -width * 0.5, length, width * 0.5),
        _rect_xy(length * 0.36, -140.0 * scale, length * 0.52, 140.0 * scale),
    ]
    front = [
        _rect_xz(-width * 0.5, 0.0, width * 0.5, height),
        _rect_xz(-bike_w, 0.0, bike_w, wheel_r * 2.0),
    ]
    side = [
        _circle_xz(wheel_r + 40.0 * scale, wheel_r, wheel_r),
        _circle_xz(length - wheel_r - 40.0 * scale, wheel_r, wheel_r),
        _rect_yz(length * 0.36, 0.0, length * 0.52, height),
        rg.LineCurve(_pt(0.0, wheel_r, wheel_r), _pt(0.0, length - wheel_r, wheel_r)),
    ]
    return solids, plan, front, side


def _self_check_female_cyclist():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, HEIGHT_MM) == HEIGHT_MM
    assert abs(scale_from_height(1620.0) - 1.0) < 1e-12
    assert abs(cyclist_length_mm(1620.0) - 1708.0) < 1e-9
    assert abs(cyclist_width_mm(1620.0) - 1112.0) < 1e-9
    assert abs(cyclist_length_mm(1730.0) / 1730.0 - 1708.0 / 1620.0) < 1e-12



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

def _run_ghpython(height, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    height_mm = length_mm(height, HEIGHT_MM, scale)
    solids, plan, front, side = _build_cyclist(height_mm)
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
        cyclist_length_mm(height_mm) * scale,
        cyclist_width_mm(height_mm) * scale,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, length, width = _run_ghpython(
            height, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: height, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        length = None
        width = None
elif __name__ == "__main__":
    _self_check_female_cyclist()
    print("self-check passed")
