# -*- coding: utf-8 -*-
"""Timber window with scaled panes, two casements, and plan/front/section curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  width           float / Item  - overall width (default WIDTH_MM)
  height          float / Item  - overall height (default HEIGHT_MM)
  wall_thickness  float / Item  - wall depth in plan (default WALL_THICK_MM)
  origin          Point / Item  - insertion point (default World origin)
  rotation        float / Item  - plan rotation in degrees (default 0)
  flip            bool / Item   - mirror the casement swing (default False)

Outputs (rename in the component):
  solids     - frame, mullions, glass, and casement breps
  plan       - plan curves on XY
  front      - front curves on XZ
  side       - section curves on YZ
  pane_cols  - glazed columns across the width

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


WIDTH_MM = 2500.0
HEIGHT_MM = 1500.0
WALL_THICK_MM = 200.0
FRAME_MM = 50.0
MULLION_MM = 40.0
GLASS_MM = 8.0
SILL_MM = 900.0
SWING_DEG = 90.0
DEFAULT_COLS = 5
DEFAULT_ROWS = 2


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


def pane_columns(width_mm):
    """Keep about 500 mm per column. Default 2500 mm stays at 5 columns."""
    cols = int(round(width_mm / 500.0))
    if cols < 3:
        return 3
    if cols > 10:
        return 10
    return cols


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


def _arc_xy(cx, cy, radius, start_deg, end_deg):
    plane = rg.Plane(_pt(cx, cy, 0.0), rg.Vector3d.ZAxis)
    start = math.radians(start_deg)
    end = math.radians(end_deg)
    arc = rg.Arc(rg.Circle(plane, radius), rg.Interval(start, end))
    return arc.ToNurbsCurve()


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


def _build_window(width, height, wall):
    cols = pane_columns(width)
    rows = DEFAULT_ROWS
    z0 = SILL_MM
    z1 = SILL_MM + height
    y0 = 0.0
    y1 = wall
    solids = [
        _box_brep(0.0, y0, z0, FRAME_MM, y1, z1),
        _box_brep(width - FRAME_MM, y0, z0, width, y1, z1),
        _box_brep(0.0, y0, z0, width, y1, z0 + FRAME_MM),
        _box_brep(0.0, y0, z1 - FRAME_MM, width, y1, z1),
    ]
    inner_w = width - 2.0 * FRAME_MM
    inner_h = height - 2.0 * FRAME_MM
    col_w = inner_w / float(cols)
    row_h = inner_h / float(rows)
    glass_y0 = wall * 0.5 - GLASS_MM * 0.5
    glass_y1 = glass_y0 + GLASS_MM
    for c in range(1, cols):
        x = FRAME_MM + col_w * c
        solids.append(_box_brep(x - MULLION_MM * 0.5, y0, z0 + FRAME_MM, x + MULLION_MM * 0.5, y1, z1 - FRAME_MM))
    transom_z = z0 + FRAME_MM + row_h
    solids.append(_box_brep(FRAME_MM, y0, transom_z - MULLION_MM * 0.5, width - FRAME_MM, y1, transom_z + MULLION_MM * 0.5))
    for c in range(cols):
        for r in range(rows):
            gx0 = FRAME_MM + col_w * c + MULLION_MM * 0.5
            gx1 = FRAME_MM + col_w * (c + 1) - MULLION_MM * 0.5
            gz0 = z0 + FRAME_MM + row_h * r + MULLION_MM * 0.5
            gz1 = z0 + FRAME_MM + row_h * (r + 1) - MULLION_MM * 0.5
            solids.append(_box_brep(gx0, glass_y0, gz0, gx1, glass_y1, gz1))
    plan = [
        _rect_xy(0.0, y0, width, y1),
        _rect_xy(FRAME_MM, glass_y0, width - FRAME_MM, glass_y1),
    ]
    leaf_w = col_w
    left_hinge = FRAME_MM
    right_hinge = width - FRAME_MM
    plan.append(rg.LineCurve(_pt(left_hinge, y1, 0.0), _pt(left_hinge, y1 + leaf_w, 0.0)))
    plan.append(_arc_xy(left_hinge, y1, leaf_w, 0.0, SWING_DEG))
    plan.append(rg.LineCurve(_pt(right_hinge, y1, 0.0), _pt(right_hinge, y1 + leaf_w, 0.0)))
    plan.append(_arc_xy(right_hinge, y1, leaf_w, 90.0, 180.0))
    front = [_rect_xz(0.0, z0, width, z1), _rect_xz(FRAME_MM, z0 + FRAME_MM, width - FRAME_MM, z1 - FRAME_MM)]
    for c in range(1, cols):
        x = FRAME_MM + col_w * c
        front.append(rg.LineCurve(_pt(x, 0.0, z0 + FRAME_MM), _pt(x, 0.0, z1 - FRAME_MM)))
    front.append(rg.LineCurve(_pt(FRAME_MM, 0.0, transom_z), _pt(width - FRAME_MM, 0.0, transom_z)))
    front.append(rg.LineCurve(_pt(FRAME_MM, 0.0, z0 + FRAME_MM), _pt(FRAME_MM + col_w, 0.0, transom_z)))
    front.append(rg.LineCurve(_pt(width - FRAME_MM, 0.0, z0 + FRAME_MM), _pt(width - FRAME_MM - col_w, 0.0, transom_z)))
    side = [
        _rect_yz(y0, z0, y1, z1),
        _rect_yz(glass_y0, z0 + FRAME_MM, glass_y1, z1 - FRAME_MM),
        rg.LineCurve(_pt(0.0, y0, transom_z), _pt(0.0, y1, transom_z)),
    ]
    return solids, plan, front, side, cols


def _self_check_timber_window():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, WIDTH_MM) == WIDTH_MM
    assert length_mm(3600.0, WIDTH_MM) == 3600.0
    assert pane_columns(2500.0) == 5
    assert pane_columns(1800.0) == 4
    assert pane_columns(4500.0) == 9
    assert pane_columns(800.0) == 3
    assert pane_columns(8000.0) == 10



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

def _run_ghpython(width, height, wall_thickness, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    width_mm = length_mm(width, WIDTH_MM, scale)
    height_mm = length_mm(height, HEIGHT_MM, scale)
    wall_mm = length_mm(wall_thickness, WALL_THICK_MM, scale)
    solids, plan, front, side, cols = _build_window(width_mm, height_mm, wall_mm)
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
        cols,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, pane_cols = _run_ghpython(
            width, height, wall_thickness, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: width, height, wall_thickness, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        pane_cols = None
elif __name__ == "__main__":
    _self_check_timber_window()
    print("self-check passed")
