# -*- coding: utf-8 -*-
"""Pedestal desk with an optional L return, matching the sample drawing.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The sample row labels this piece Corner desk. The drawing is a rectangular
desk with two drawer banks. corner True adds an L return.

Inputs (rename in the component; Type Hint / Access):
  width     float / Item  - desk width (default WIDTH_MM)
  depth     float / Item  - desk depth (default DEPTH_MM)
  height    float / Item  - desk height (default HEIGHT_MM)
  corner    bool / Item   - add an L return (default False)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror the desk (default False)

Outputs (rename in the component):
  solids  - top, pedestals, and optional return breps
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


WIDTH_MM = 1600.0
DEPTH_MM = 800.0
HEIGHT_MM = 750.0
TOP_MM = 30.0
PEDESTAL_MM = 400.0
DRAWER_MM = 180.0
RETURN_MM = 600.0
KNOB_MM = 20.0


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


def _drawer_fronts(x0, x1, height):
    curves = []
    z = 40.0
    while z + DRAWER_MM < height - TOP_MM:
        curves.append(_rect_xz(x0 + 20.0, z, x1 - 20.0, z + DRAWER_MM - 20.0))
        z += DRAWER_MM
    return curves


def _build_desk(width, depth, height, corner):
    solids = [
        _box_brep(0.0, 0.0, height - TOP_MM, width, depth, height),
        _box_brep(0.0, 0.0, 0.0, PEDESTAL_MM, depth, height - TOP_MM),
        _box_brep(width - PEDESTAL_MM, 0.0, 0.0, width, depth, height - TOP_MM),
    ]
    plan = [
        _rect_xy(0.0, 0.0, width, depth),
        _rect_xy(0.0, 0.0, PEDESTAL_MM, depth),
        _rect_xy(width - PEDESTAL_MM, 0.0, width, depth),
    ]
    front = [
        _rect_xz(0.0, 0.0, width, height),
        _rect_xz(0.0, 0.0, PEDESTAL_MM, height - TOP_MM),
        _rect_xz(width - PEDESTAL_MM, 0.0, width, height - TOP_MM),
    ]
    front.extend(_drawer_fronts(0.0, PEDESTAL_MM, height))
    front.extend(_drawer_fronts(width - PEDESTAL_MM, width, height))
    side = [
        _rect_yz(0.0, 0.0, depth, height),
        _rect_yz(0.0, 0.0, depth, height - TOP_MM),
    ]
    if corner:
        solids.append(_box_brep(width, 0.0, height - TOP_MM, width + RETURN_MM, depth + RETURN_MM, height))
        solids.append(_box_brep(width, depth, 0.0, width + RETURN_MM, depth + RETURN_MM, height - TOP_MM))
        plan.append(_rect_xy(width, 0.0, width + RETURN_MM, depth + RETURN_MM))
        front.append(_rect_xz(width, 0.0, width + RETURN_MM, height))
        side.append(_rect_yz(depth, 0.0, depth + RETURN_MM, height))
    return solids, plan, front, side


def _self_check_corner_desk():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, WIDTH_MM) == WIDTH_MM
    assert length_mm(1800.0, WIDTH_MM) == 1800.0
    assert as_bool(None, False) is False
    assert as_bool(True, False) is True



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

def _run_ghpython(width, depth, height, corner, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_desk(
        length_mm(width, WIDTH_MM, scale),
        length_mm(depth, DEPTH_MM, scale),
        length_mm(height, HEIGHT_MM, scale),
        as_bool(corner, False),
    )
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
            width, depth, height, corner, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: width, depth, height, corner, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_corner_desk()
    print("self-check passed")
