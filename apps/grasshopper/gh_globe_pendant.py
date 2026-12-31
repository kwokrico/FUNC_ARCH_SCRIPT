# -*- coding: utf-8 -*-
"""Three-globe pendant with a ceiling bar, drops, and drawing curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  drop          float / Item  - longest drop from the bar (default DROP_MM)
  globe_radius  float / Item  - globe radius (default GLOBE_RADIUS_MM)
  spacing       float / Item  - centre spacing (default SPACING_MM)
  origin        Point / Item  - insertion point at the ceiling bar (default World origin)
  rotation      float / Item  - plan rotation in degrees (default 0)
  flip          bool / Item   - mirror the pendant (default False)

Outputs (rename in the component):
  solids  - bar, drops, and globe breps
  plan    - bottom/plan curves on XY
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


DROP_MM = 800.0
GLOBE_RADIUS_MM = 120.0
SPACING_MM = 400.0
BAR_W_MM = 40.0
BAR_H_MM = 20.0
DROP_R_MM = 6.0
DROP_RATIOS = (0.70, 1.00, 0.82)
GLOBE_COUNT = 3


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


def globe_centres_x(spacing_mm):
    half = spacing_mm * (GLOBE_COUNT - 1) * 0.5
    return [-half + spacing_mm * i for i in range(GLOBE_COUNT)]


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


def _cyl_z(cx, cy, z0, radius, height):
    plane = rg.Plane(_pt(cx, cy, z0), rg.Vector3d.ZAxis)
    return rg.Cylinder(rg.Circle(plane, radius), height).ToBrep(True, True)


def _sphere(cx, cy, cz, radius):
    return rg.Sphere(_pt(cx, cy, cz), radius).ToBrep()


def _rect_xy(x0, y0, x1, y1, z=0.0):
    pts = [_pt(x0, y0, z), _pt(x1, y0, z), _pt(x1, y1, z), _pt(x0, y1, z), _pt(x0, y0, z)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_xz(x0, z0, x1, z1, y=0.0):
    pts = [_pt(x0, y, z0), _pt(x1, y, z0), _pt(x1, y, z1), _pt(x0, y, z1), _pt(x0, y, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _rect_yz(y0, z0, y1, z1, x=0.0):
    pts = [_pt(x, y0, z0), _pt(x, y1, z0), _pt(x, y1, z1), _pt(x, y0, z1), _pt(x, y0, z0)]
    return rg.Polyline(pts).ToNurbsCurve()


def _circle_xy(cx, cy, radius):
    return rg.Circle(rg.Plane(_pt(cx, cy, 0.0), rg.Vector3d.ZAxis), radius).ToNurbsCurve()


def _circle_xz(cx, cz, radius):
    return rg.Circle(rg.Plane(_pt(cx, 0.0, cz), rg.Vector3d.YAxis), radius).ToNurbsCurve()


def _circle_yz(cy, cz, radius):
    return rg.Circle(rg.Plane(_pt(0.0, cy, cz), rg.Vector3d.XAxis), radius).ToNurbsCurve()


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


def _build_pendant(drop, radius, spacing):
    xs = globe_centres_x(spacing)
    bar_half = abs(xs[-1]) + radius
    solids = [_box_brep(-bar_half, -BAR_W_MM * 0.5, -BAR_H_MM, bar_half, BAR_W_MM * 0.5, 0.0)]
    plan = [_rect_xy(-bar_half, -BAR_W_MM * 0.5, bar_half, BAR_W_MM * 0.5)]
    front = [_rect_xz(-bar_half, -BAR_H_MM, bar_half, 0.0)]
    side = [_rect_yz(-BAR_W_MM * 0.5, -BAR_H_MM, BAR_W_MM * 0.5, 0.0)]
    for i, cx in enumerate(xs):
        this_drop = drop * DROP_RATIOS[i]
        cz = -this_drop
        solids.append(_cyl_z(cx, 0.0, -this_drop, DROP_R_MM, this_drop))
        solids.append(_sphere(cx, 0.0, cz, radius))
        plan.append(_circle_xy(cx, 0.0, radius))
        front.append(rg.LineCurve(_pt(cx, 0.0, 0.0), _pt(cx, 0.0, cz)))
        front.append(_circle_xz(cx, cz, radius))
        side.append(rg.LineCurve(_pt(0.0, 0.0, 0.0), _pt(0.0, 0.0, cz)))
        side.append(_circle_yz(0.0, cz, radius))
    return solids, plan, front, side


def _self_check_globe_pendant():
    assert abs(length_mm(DROP_MM * 0.001, DROP_MM, 0.001) - DROP_MM) < 1e-9
    assert abs(length_mm(None, DROP_MM, 0.001) - DROP_MM) < 1e-9
    assert length_mm(0, DROP_MM) == DROP_MM
    assert length_mm(150.0, GLOBE_RADIUS_MM) == 150.0
    xs = globe_centres_x(400.0)
    assert xs == [-400.0, 0.0, 400.0]
    assert GLOBE_COUNT == 3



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

def _run_ghpython(drop, globe_radius, spacing, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_pendant(
        length_mm(drop, DROP_MM, scale),
        length_mm(globe_radius, GLOBE_RADIUS_MM, scale),
        length_mm(spacing, SPACING_MM, scale),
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
            drop, globe_radius, spacing, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: drop, globe_radius, spacing, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_globe_pendant()
    print("self-check passed")
