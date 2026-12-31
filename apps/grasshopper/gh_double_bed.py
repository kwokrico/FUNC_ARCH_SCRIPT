# -*- coding: utf-8 -*-
"""Double bed with headboard, mattress, two pillows, and drawing curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  width     float / Item  - mattress width (default WIDTH_MM)
  length    float / Item  - mattress length (default LENGTH_MM)
  height    float / Item  - mattress top height (default HEIGHT_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror the bed (default False)

Outputs (rename in the component):
  solids  - frame, mattress, headboard, and pillow breps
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
LENGTH_MM = 2000.0
HEIGHT_MM = 550.0
FRAME_MM = 80.0
HEAD_MM = 900.0
HEAD_THICK_MM = 60.0
PILLOW_W_MM = 600.0
PILLOW_D_MM = 400.0
PILLOW_H_MM = 120.0
LEG_MM = 80.0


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


def _build_bed(width, length, height):
    solids = [
        _box_brep(0.0, 0.0, LEG_MM, width, length, height - 80.0),
        _box_brep(FRAME_MM, FRAME_MM, height - 80.0, width - FRAME_MM, length - FRAME_MM, height),
        _box_brep(0.0, length - HEAD_THICK_MM, height, width, length, HEAD_MM),
        _box_brep(40.0, 40.0, 0.0, 90.0, 90.0, LEG_MM),
        _box_brep(width - 90.0, 40.0, 0.0, width - 40.0, 90.0, LEG_MM),
        _box_brep(40.0, length - 90.0, 0.0, 90.0, length - 40.0, LEG_MM),
        _box_brep(width - 90.0, length - 90.0, 0.0, width - 40.0, length - 40.0, LEG_MM),
    ]
    gap = (width - 2.0 * PILLOW_W_MM) / 3.0
    p1x0 = gap
    p2x0 = gap * 2.0 + PILLOW_W_MM
    py0 = length - HEAD_THICK_MM - PILLOW_D_MM - 40.0
    solids.append(_box_brep(p1x0, py0, height, p1x0 + PILLOW_W_MM, py0 + PILLOW_D_MM, height + PILLOW_H_MM))
    solids.append(_box_brep(p2x0, py0, height, p2x0 + PILLOW_W_MM, py0 + PILLOW_D_MM, height + PILLOW_H_MM))
    plan = [
        _rect_xy(0.0, 0.0, width, length),
        _rect_xy(FRAME_MM, FRAME_MM, width - FRAME_MM, length - FRAME_MM),
        _rect_xy(p1x0, py0, p1x0 + PILLOW_W_MM, py0 + PILLOW_D_MM),
        _rect_xy(p2x0, py0, p2x0 + PILLOW_W_MM, py0 + PILLOW_D_MM),
    ]
    front = [
        _rect_xz(0.0, LEG_MM, width, height),
        _rect_xz(0.0, height, width, HEAD_MM),
        _rect_xz(p1x0, height, p1x0 + PILLOW_W_MM, height + PILLOW_H_MM),
        _rect_xz(p2x0, height, p2x0 + PILLOW_W_MM, height + PILLOW_H_MM),
    ]
    side = [
        _rect_yz(0.0, LEG_MM, length, height),
        _rect_yz(length - HEAD_THICK_MM, height, length, HEAD_MM),
        _rect_yz(py0, height, py0 + PILLOW_D_MM, height + PILLOW_H_MM),
    ]
    return solids, plan, front, side


def _self_check_double_bed():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, WIDTH_MM) == WIDTH_MM
    assert length_mm(1800.0, WIDTH_MM) == 1800.0
    assert length_mm([], LENGTH_MM) == LENGTH_MM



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

def _run_ghpython(width, length, height, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_bed(
        length_mm(width, WIDTH_MM, scale),
        length_mm(length, LENGTH_MM, scale),
        length_mm(height, HEIGHT_MM, scale),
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
            width, length, height, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: width, length, height, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_double_bed()
    print("self-check passed")
