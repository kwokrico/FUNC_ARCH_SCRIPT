# -*- coding: utf-8 -*-
"""Corner booth with an L bench, table, and 1-4 chairs.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  table_width  float / Item  - table width (default TABLE_WIDTH_MM)
  chair_count  int / Item    - chairs on the open side (default 2)
  origin       Point / Item  - insertion point (default World origin)
  rotation     float / Item  - plan rotation in degrees (default 0)
  flip         bool / Item   - mirror the L corner (default False)

Outputs (rename in the component):
  solids  - bench, table, and chair breps
  plan    - plan curves on XY
  front   - front curves on XZ
  side    - side curves on YZ
  chairs  - seat count used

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


TABLE_WIDTH_MM = 1450.0
TABLE_DEPTH_MM = 800.0
TABLE_TOP_MM = 750.0
TABLE_THICK_MM = 40.0
BENCH_DEPTH_MM = 550.0
BENCH_SEAT_MM = 450.0
BENCH_BACK_MM = 900.0
BENCH_THICK_MM = 80.0
GAP_MM = 50.0
CHAIR_WIDTH_MM = 420.0
CHAIR_DEPTH_MM = 420.0
CHAIR_SEAT_MM = 450.0
CHAIR_BACK_MM = 400.0
DEFAULT_CHAIRS = 2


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


def resolve_chair_count(chair_count):
    if _empty(chair_count) or int(chair_count) <= 0:
        return DEFAULT_CHAIRS
    count = int(chair_count)
    if count < 1:
        return 1
    if count > 4:
        return 4
    return count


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


def _build_booth(table_width, chairs):
    table_x0 = BENCH_DEPTH_MM + GAP_MM
    table_y0 = BENCH_DEPTH_MM + GAP_MM
    table_x1 = table_x0 + table_width
    table_y1 = table_y0 + TABLE_DEPTH_MM
    bench_x1 = table_x1 + GAP_MM
    bench_y1 = table_y1 + GAP_MM
    solids = [
        _box_brep(0.0, 0.0, 0.0, bench_x1, BENCH_DEPTH_MM, BENCH_SEAT_MM),
        _box_brep(0.0, BENCH_DEPTH_MM, 0.0, BENCH_DEPTH_MM, bench_y1, BENCH_SEAT_MM),
        _box_brep(0.0, 0.0, BENCH_SEAT_MM, bench_x1, BENCH_THICK_MM, BENCH_BACK_MM),
        _box_brep(0.0, BENCH_THICK_MM, BENCH_SEAT_MM, BENCH_THICK_MM, bench_y1, BENCH_BACK_MM),
        _box_brep(table_x0, table_y0, TABLE_TOP_MM - TABLE_THICK_MM, table_x1, table_y1, TABLE_TOP_MM),
        _box_brep(
            (table_x0 + table_x1) * 0.5 - 40.0, (table_y0 + table_y1) * 0.5 - 40.0, 0.0,
            (table_x0 + table_x1) * 0.5 + 40.0, (table_y0 + table_y1) * 0.5 + 40.0,
            TABLE_TOP_MM - TABLE_THICK_MM,
        ),
    ]
    plan = [
        _rect_xy(0.0, 0.0, bench_x1, BENCH_DEPTH_MM),
        _rect_xy(0.0, BENCH_DEPTH_MM, BENCH_DEPTH_MM, bench_y1),
        _rect_xy(table_x0, table_y0, table_x1, table_y1),
    ]
    front = [
        _rect_xz(0.0, 0.0, bench_x1, BENCH_BACK_MM),
        _rect_xz(table_x0, TABLE_TOP_MM - TABLE_THICK_MM, table_x1, TABLE_TOP_MM),
    ]
    side = [
        _rect_yz(0.0, 0.0, bench_y1, BENCH_BACK_MM),
        _rect_yz(table_y0, TABLE_TOP_MM - TABLE_THICK_MM, table_y1, TABLE_TOP_MM),
    ]
    span = table_width
    step = span / float(chairs)
    chair_y = table_y1 + GAP_MM + CHAIR_DEPTH_MM * 0.5
    for i in range(chairs):
        cx = table_x0 + step * (i + 0.5)
        solids.append(_box_brep(
            cx - CHAIR_WIDTH_MM * 0.5, chair_y - CHAIR_DEPTH_MM * 0.5, 0.0,
            cx + CHAIR_WIDTH_MM * 0.5, chair_y + CHAIR_DEPTH_MM * 0.5, CHAIR_SEAT_MM,
        ))
        solids.append(_box_brep(
            cx - CHAIR_WIDTH_MM * 0.5, chair_y + CHAIR_DEPTH_MM * 0.5 - 40.0, CHAIR_SEAT_MM,
            cx + CHAIR_WIDTH_MM * 0.5, chair_y + CHAIR_DEPTH_MM * 0.5, CHAIR_SEAT_MM + CHAIR_BACK_MM,
        ))
        plan.append(_rect_xy(
            cx - CHAIR_WIDTH_MM * 0.5, chair_y - CHAIR_DEPTH_MM * 0.5,
            cx + CHAIR_WIDTH_MM * 0.5, chair_y + CHAIR_DEPTH_MM * 0.5,
        ))
        front.append(_rect_xz(
            cx - CHAIR_WIDTH_MM * 0.5, 0.0,
            cx + CHAIR_WIDTH_MM * 0.5, CHAIR_SEAT_MM + CHAIR_BACK_MM,
        ))
    return solids, plan, front, side


def _self_check_corner_booth():
    assert abs(length_mm(TABLE_WIDTH_MM * 0.001, TABLE_WIDTH_MM, 0.001) - TABLE_WIDTH_MM) < 1e-9
    assert abs(length_mm(None, TABLE_WIDTH_MM, 0.001) - TABLE_WIDTH_MM) < 1e-9
    assert length_mm(0, TABLE_WIDTH_MM) == TABLE_WIDTH_MM
    assert length_mm(2100.0, TABLE_WIDTH_MM) == 2100.0
    assert resolve_chair_count(None) == 2
    assert resolve_chair_count(0) == 2
    assert resolve_chair_count(1) == 1
    assert resolve_chair_count(4) == 4
    assert resolve_chair_count(9) == 4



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

def _run_ghpython(table_width, chair_count, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    width = length_mm(table_width, TABLE_WIDTH_MM, scale)
    chairs = resolve_chair_count(chair_count)
    solids, plan, front, side = _build_booth(width, chairs)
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
        chairs,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, chairs = _run_ghpython(
            table_width, chair_count, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: table_width, chair_count, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        chairs = None
elif __name__ == "__main__":
    _self_check_corner_booth()
    print("self-check passed")
