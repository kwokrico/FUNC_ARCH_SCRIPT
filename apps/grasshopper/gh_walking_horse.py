# -*- coding: utf-8 -*-
"""Simplified walking horse massing that scales from overall height.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  height    float / Item  - overall height (default HEIGHT_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror facing (default False)

Outputs (rename in the component):
  solids  - body, neck, head, and leg breps
  plan    - plan curves on XY
  front   - front curves on XZ
  side    - side curves on YZ
  length  - scaled body length
  width   - scaled body width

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


HEIGHT_MM = 2040.0
LENGTH_MM = 2664.0
WIDTH_MM = 702.0
REF_HEIGHT_MM = 2040.0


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


def horse_length_mm(height_mm):
    return LENGTH_MM * scale_from_height(height_mm)


def horse_width_mm(height_mm):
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


def _build_horse(height):
    scale = scale_from_height(height)
    length = horse_length_mm(height)
    width = horse_width_mm(height)
    hw = width * 0.5
    body_z0 = height * 0.38
    body_z1 = height * 0.72
    solids = [
        _box_brep(length * 0.18, -hw, body_z0, length * 0.78, hw, body_z1),
        _box_brep(length * 0.72, -hw * 0.45, body_z1 * 0.85, length * 0.88, hw * 0.45, height * 0.88),
        _box_brep(length * 0.84, -hw * 0.35, height * 0.78, length, hw * 0.35, height),
        _box_brep(length * 0.22, -hw * 0.7, 0.0, length * 0.30, -hw * 0.25, body_z0),
        _box_brep(length * 0.22, hw * 0.25, 0.0, length * 0.30, hw * 0.7, body_z0),
        _box_brep(length * 0.62, -hw * 0.7, 0.0, length * 0.70, -hw * 0.25, body_z0),
        _box_brep(length * 0.62, hw * 0.25, 0.0, length * 0.70, hw * 0.7, body_z0),
        _box_brep(0.0, -40.0 * scale, body_z1 * 0.7, length * 0.20, 40.0 * scale, body_z1),
    ]
    plan = [
        _rect_xy(length * 0.18, -hw, length * 0.78, hw),
        _rect_xy(length * 0.84, -hw * 0.35, length, hw * 0.35),
    ]
    front = [
        _rect_xz(-hw, body_z0, hw, body_z1),
        _rect_xz(-hw * 0.35, height * 0.78, hw * 0.35, height),
    ]
    side = [
        _rect_yz(length * 0.18, body_z0, length * 0.78, body_z1),
        _rect_yz(length * 0.84, height * 0.78, length, height),
        _rect_yz(length * 0.22, 0.0, length * 0.30, body_z0),
        _rect_yz(length * 0.62, 0.0, length * 0.70, body_z0),
    ]
    return solids, plan, front, side


def _self_check_walking_horse():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, HEIGHT_MM) == HEIGHT_MM
    assert abs(scale_from_height(2040.0) - 1.0) < 1e-12
    assert abs(horse_length_mm(2040.0) - 2664.0) < 1e-9
    assert abs(horse_width_mm(2040.0) - 702.0) < 1e-9
    assert abs(horse_length_mm(1020.0) - 1332.0) < 1e-9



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
    solids, plan, front, side = _build_horse(height_mm)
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
        horse_length_mm(height_mm) * scale,
        horse_width_mm(height_mm) * scale,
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
    _self_check_walking_horse()
    print("self-check passed")
