# -*- coding: utf-8 -*-
"""Return staircase with two flights, a landing, and plan/front/side curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  treads_per_flight  int / Item    - treads on each flight (default 8)
  landing_depth      float / Item  - landing depth (default LANDING_MM)
  rise               float / Item  - riser height (default RISE_MM)
  tread              float / Item  - going (default TREAD_MM)
  width              float / Item  - flight width (default WIDTH_MM)
  origin             Point / Item  - insertion point (default World origin)
  rotation           float / Item  - plan rotation in degrees (default 0)
  flip               bool / Item   - mirror the return (default False)

Outputs (rename in the component):
  solids          - tread, riser, and landing breps
  plan            - plan curves on XY
  front           - front curves on XZ
  side            - side curves on YZ
  floor_to_floor  - (2 * treads_per_flight + 2) * rise
  overall_length  - treads_per_flight * tread + landing_depth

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


DEFAULT_TREADS = 8
LANDING_MM = 1200.0
RISE_MM = 170.0
TREAD_MM = 290.0
WIDTH_MM = 1000.0
GAP_MM = 100.0
WAIST_MM = 150.0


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


def resolve_treads(treads_per_flight):
    if _empty(treads_per_flight) or int(treads_per_flight) <= 0:
        return DEFAULT_TREADS
    count = int(treads_per_flight)
    if count < 3:
        return 3
    if count > 15:
        return 15
    return count


def floor_to_floor_mm(treads, rise_mm):
    return (2 * treads + 2) * rise_mm


def overall_length_mm(treads, tread_mm, landing_mm):
    return treads * tread_mm + landing_mm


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


def _build_stair(treads, landing, rise, tread, width):
    solids = []
    plan = []
    side_pts = [_pt(0.0, 0.0, 0.0)]
    for i in range(treads):
        y0 = i * tread
        y1 = y0 + tread
        z0 = i * rise
        z1 = z0 + rise
        solids.append(_box_brep(0.0, y0, z1 - WAIST_MM, width, y1, z1))
        plan.append(_rect_xy(0.0, y0, width, y1, z1))
        side_pts.append(_pt(0.0, y0, z1))
        side_pts.append(_pt(0.0, y1, z1))
    landing_y0 = treads * tread
    landing_y1 = landing_y0 + landing
    landing_z = (treads + 1) * rise
    y2 = width + GAP_MM
    solids.append(_box_brep(0.0, landing_y0, landing_z - WAIST_MM, width + GAP_MM + width, landing_y1, landing_z))
    plan.append(_rect_xy(0.0, landing_y0, width + GAP_MM + width, landing_y1, landing_z))
    side_pts.append(_pt(0.0, landing_y0, landing_z))
    side_pts.append(_pt(0.0, landing_y1, landing_z))
    for i in range(treads):
        y1 = landing_y0 - i * tread
        y0 = y1 - tread
        z0 = landing_z + i * rise
        z1 = z0 + rise
        solids.append(_box_brep(y2, y0, z1 - WAIST_MM, y2 + width, y1, z1))
        plan.append(_rect_xy(y2, y0, y2 + width, y1, z1))
    ftf = floor_to_floor_mm(treads, rise)
    front = [
        _rect_xz(0.0, 0.0, width, landing_z),
        _rect_xz(y2, landing_z, y2 + width, ftf),
        _rect_xz(0.0, landing_z - WAIST_MM, y2 + width, landing_z),
    ]
    side = [
        rg.Polyline(side_pts).ToNurbsCurve(),
        _rect_yz(0.0, 0.0, landing_y1, ftf),
    ]
    return solids, plan, front, side


def _self_check_return_staircase():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert resolve_treads(0) == 8
    assert resolve_treads(None) == 8
    assert resolve_treads(2) == 3
    assert resolve_treads(20) == 15
    assert floor_to_floor_mm(8, 170.0) == 3060.0
    assert overall_length_mm(8, 290.0, 1200.0) == 3520.0
    assert floor_to_floor_mm(4, 170.0) == 1700.0
    assert length_mm(0, LANDING_MM) == LANDING_MM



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

def _run_ghpython(treads_per_flight, landing_depth, rise, tread, width, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    treads = resolve_treads(treads_per_flight)
    landing = length_mm(landing_depth, LANDING_MM, scale)
    rise_mm = length_mm(rise, RISE_MM, scale)
    tread_mm = length_mm(tread, TREAD_MM, scale)
    width_mm = length_mm(width, WIDTH_MM, scale)
    solids, plan, front, side = _build_stair(treads, landing, rise_mm, tread_mm, width_mm)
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
        floor_to_floor_mm(treads, rise_mm),
        overall_length_mm(treads, tread_mm, landing, scale),
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, floor_to_floor, overall_length = _run_ghpython(
            treads_per_flight, landing_depth, rise, tread, width, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: treads_per_flight, landing_depth, rise, tread, width, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        floor_to_floor = None
        overall_length = None
elif __name__ == "__main__":
    _self_check_return_staircase()
    print("self-check passed")
