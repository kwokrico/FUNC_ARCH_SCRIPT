# -*- coding: utf-8 -*-
"""Twin palms with proportional scale from tree height.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  height    float / Item  - overall tree height (default HEIGHT_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror the pair (default False)

Outputs (rename in the component):
  solids       - trunk and crown breps
  plan         - plan curves on XY
  front        - side curves on XZ
  side         - end curves on YZ
  crown_width  - scaled crown width
  crown_depth  - scaled crown depth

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


HEIGHT_MM = 6450.0
CROWN_WIDTH_MM = 5450.0
CROWN_DEPTH_MM = 3500.0
TRUNK_R_MM = 90.0
LEAN_MM = 280.0
FROND_COUNT = 8
REF_HEIGHT_MM = 6450.0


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


def crown_width_mm(height_mm):
    return CROWN_WIDTH_MM * scale_from_height(height_mm)


def crown_depth_mm(height_mm):
    return CROWN_DEPTH_MM * scale_from_height(height_mm)


def _require_rhino():
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")


def _pt(x, y, z=0.0):
    return rg.Point3d(x, y, z)


def _cyl_brep(cx, cy, z0, radius, height):
    plane = rg.Plane(_pt(cx, cy, z0), rg.Vector3d.ZAxis)
    return rg.Cylinder(rg.Circle(plane, radius), height).ToBrep(True, True)


def _rect_xy(x0, y0, x1, y1, z=0.0):
    pts = [_pt(x0, y0, z), _pt(x1, y0, z), _pt(x1, y1, z), _pt(x0, y1, z), _pt(x0, y0, z)]
    return rg.Polyline(pts).ToNurbsCurve()


def _circle_xy(cx, cy, radius):
    return rg.Circle(rg.Plane(_pt(cx, cy, 0.0), rg.Vector3d.ZAxis), radius).ToNurbsCurve()


def _ellipse_xy(cx, cy, rx, ry):
    return rg.Ellipse(rg.Plane(_pt(cx, cy, 0.0), rg.Vector3d.ZAxis), rx, ry).ToNurbsCurve()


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


def _palm(cx, lean, height, scale):
    trunk_h = height * 0.72
    radius = TRUNK_R_MM * scale
    solids = [_cyl_brep(cx, 0.0, 0.0, radius, trunk_h)]
    top_x = cx + lean
    crown_z = trunk_h
    crown_r = height * 0.22
    solids.append(rg.Sphere(_pt(top_x, 0.0, crown_z + crown_r * 0.3), crown_r).ToBrep())
    plan = [_circle_xy(cx, 0.0, radius)]
    front = [rg.LineCurve(_pt(cx, 0.0, 0.0), _pt(top_x, 0.0, trunk_h))]
    side = [rg.LineCurve(_pt(0.0, 0.0, 0.0), _pt(0.0, 0.0, trunk_h))]
    for i in range(FROND_COUNT):
        ang = 360.0 * i / float(FROND_COUNT)
        rad = math.radians(ang)
        reach = crown_r * 1.6
        fx = top_x + reach * math.cos(rad)
        fy = reach * 0.7 * math.sin(rad)
        plan.append(rg.LineCurve(_pt(top_x, 0.0, 0.0), _pt(fx, fy, 0.0)))
        front.append(rg.LineCurve(_pt(top_x, 0.0, crown_z), _pt(fx, 0.0, crown_z + crown_r * 0.2)))
        side.append(rg.LineCurve(_pt(0.0, 0.0, crown_z), _pt(0.0, fy, crown_z + crown_r * 0.2)))
    return solids, plan, front, side


def _build_palms(height):
    scale = scale_from_height(height)
    lean = LEAN_MM * scale
    gap = 400.0 * scale
    left = _palm(-gap, -lean, height, scale)
    right = _palm(gap, lean, height, scale)
    solids = left[0] + right[0]
    plan = left[1] + right[1]
    plan.append(_ellipse_xy(0.0, 0.0, crown_width_mm(height) * 0.5, crown_depth_mm(height) * 0.5))
    front = left[2] + right[2]
    side = left[3] + right[3]
    return solids, plan, front, side


def _self_check_twin_palms():
    assert abs(length_mm(HEIGHT_MM * 0.001, HEIGHT_MM, 0.001) - HEIGHT_MM) < 1e-9
    assert abs(length_mm(None, HEIGHT_MM, 0.001) - HEIGHT_MM) < 1e-9
    assert length_mm(0, HEIGHT_MM) == HEIGHT_MM
    assert abs(scale_from_height(6450.0) - 1.0) < 1e-12
    assert abs(crown_width_mm(6450.0) - 5450.0) < 1e-9
    assert abs(crown_depth_mm(6450.0) - 3500.0) < 1e-9
    assert abs(crown_width_mm(12900.0) - 10900.0) < 1e-9
    assert abs(crown_width_mm(2500.0) / 2500.0 - 5450.0 / 6450.0) < 1e-12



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
    solids, plan, front, side = _build_palms(height_mm)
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
        crown_width_mm(height_mm) * scale,
        crown_depth_mm(height_mm) * scale,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, crown_width, crown_depth = _run_ghpython(
            height, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: height, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        crown_width = None
        crown_depth = None
elif __name__ == "__main__":
    _self_check_twin_palms()
    print("self-check passed")
