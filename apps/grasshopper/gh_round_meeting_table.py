# -*- coding: utf-8 -*-
"""Round meeting table with a polar chair ring and plan/front/side curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  radius          float / Item  - table radius (default RADIUS_MM)
  chair_count     int / Item    - seats; empty or 0 uses the radius pairing
  include_chairs  bool / Item   - draw chairs (default True)
  origin          Point / Item  - insertion point (default World origin)
  rotation        float / Item  - plan rotation in degrees (default 0)
  flip            bool / Item   - mirror about World YZ (default False)

Outputs (rename in the component):
  solids    - table and chair breps
  plan      - plan curves on XY
  front     - front curves on XZ
  side      - side curves on YZ
  chairs    - seat count used
  diameter  - table diameter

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


RADIUS_MM = 1500.0
TABLE_HEIGHT_MM = 750.0
TOP_THICK_MM = 40.0
PEDESTAL_RADIUS_MM = 180.0
BASE_RADIUS_MM = 320.0
BASE_HEIGHT_MM = 30.0
CHAIR_GAP_MM = 80.0
CHAIR_WIDTH_MM = 480.0
CHAIR_DEPTH_MM = 500.0
CHAIR_SEAT_MM = 450.0
CHAIR_BACK_MM = 420.0
CHAIR_THICK_MM = 40.0
RADIUS_CHAIR_PAIRS = (
    (400.0, 2),
    (500.0, 4),
    (600.0, 5),
    (800.0, 6),
    (1000.0, 8),
    (1200.0, 10),
    (1500.0, 12),
    (1700.0, 14),
    (1900.0, 16),
)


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


def chair_count_for_radius(radius_mm):
    """Nearest published radius pairing. Clamps to 2..16."""
    best_count = RADIUS_CHAIR_PAIRS[0][1]
    best_delta = abs(radius_mm - RADIUS_CHAIR_PAIRS[0][0])
    for preset_radius, count in RADIUS_CHAIR_PAIRS:
        delta = abs(radius_mm - preset_radius)
        if delta < best_delta:
            best_delta = delta
            best_count = count
    return best_count


def resolve_chair_count(chair_count, radius_mm):
    if _empty(chair_count) or int(chair_count) <= 0:
        return chair_count_for_radius(radius_mm)
    count = int(chair_count)
    if count < 2:
        return 2
    if count > 16:
        return 16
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
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(xa, xb),
        rg.Interval(ya, yb),
        rg.Interval(za, zb),
    )
    return box.ToBrep()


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


def _circle_xy(cx, cy, z, radius):
    return rg.Circle(rg.Plane(_pt(cx, cy, z), rg.Vector3d.ZAxis), radius).ToNurbsCurve()


def _xform_place(origin, rotation, flip):
    xform = rg.Transform.Identity
    if flip:
        xform = rg.Transform.Mirror(rg.Plane.WorldYZ) * xform
    if rotation:
        xform = rg.Transform.Rotation(
            math.radians(rotation), rg.Vector3d.ZAxis, rg.Point3d.Origin,
        ) * xform
    ox, oy, oz = origin
    return rg.Transform.Translation(ox, oy, oz) * xform


def _place_all(geoms, origin, rotation, flip):
    xform = _xform_place(origin, rotation, flip)
    placed = []
    for geom in geoms:
        if geom is None:
            continue
        dup = geom.Duplicate()
        dup.Transform(xform)
        placed.append(dup)
    return placed


def _rotate_geom(geom, angle_deg, cx, cy):
    dup = geom.Duplicate()
    dup.Transform(rg.Transform.Rotation(
        math.radians(angle_deg), rg.Vector3d.ZAxis, _pt(cx, cy, 0.0),
    ))
    return dup


def _chair_solids(cx, cy, facing_deg):
    half_w = CHAIR_WIDTH_MM * 0.5
    half_d = CHAIR_DEPTH_MM * 0.5
    seat = _box_brep(
        cx - half_w, cy - half_d, CHAIR_SEAT_MM,
        cx + half_w, cy + half_d, CHAIR_SEAT_MM + CHAIR_THICK_MM,
    )
    back = _box_brep(
        cx - half_w, cy + half_d - CHAIR_THICK_MM, CHAIR_SEAT_MM + CHAIR_THICK_MM,
        cx + half_w, cy + half_d, CHAIR_SEAT_MM + CHAIR_THICK_MM + CHAIR_BACK_MM,
    )
    stem = _cyl_brep(cx, cy, 40.0, 25.0, CHAIR_SEAT_MM - 40.0)
    base = _cyl_brep(cx, cy, 0.0, 220.0, 40.0)
    parts = [seat, back, stem, base]
    return [_rotate_geom(part, facing_deg, cx, cy) for part in parts]


def _chair_plan(cx, cy, facing_deg):
    half_w = CHAIR_WIDTH_MM * 0.5
    half_d = CHAIR_DEPTH_MM * 0.5
    curve = _rect_xy(cx - half_w, cy - half_d, cx + half_w, cy + half_d)
    return _rotate_geom(curve, facing_deg, cx, cy)


def _build_table(radius, chairs, include_chairs):
    solids = [
        _cyl_brep(0.0, 0.0, TABLE_HEIGHT_MM - TOP_THICK_MM, radius, TOP_THICK_MM),
        _cyl_brep(0.0, 0.0, BASE_HEIGHT_MM, PEDESTAL_RADIUS_MM, TABLE_HEIGHT_MM - TOP_THICK_MM - BASE_HEIGHT_MM),
        _cyl_brep(0.0, 0.0, 0.0, BASE_RADIUS_MM, BASE_HEIGHT_MM),
    ]
    plan = [_circle_xy(0.0, 0.0, 0.0, radius)]
    front = [
        _rect_xz(-radius, TABLE_HEIGHT_MM - TOP_THICK_MM, radius, TABLE_HEIGHT_MM),
        _rect_xz(-PEDESTAL_RADIUS_MM, BASE_HEIGHT_MM, PEDESTAL_RADIUS_MM, TABLE_HEIGHT_MM - TOP_THICK_MM),
        _rect_xz(-BASE_RADIUS_MM, 0.0, BASE_RADIUS_MM, BASE_HEIGHT_MM),
    ]
    side = [
        _rect_yz(-radius, TABLE_HEIGHT_MM - TOP_THICK_MM, radius, TABLE_HEIGHT_MM),
        _rect_yz(-PEDESTAL_RADIUS_MM, BASE_HEIGHT_MM, PEDESTAL_RADIUS_MM, TABLE_HEIGHT_MM - TOP_THICK_MM),
        _rect_yz(-BASE_RADIUS_MM, 0.0, BASE_RADIUS_MM, BASE_HEIGHT_MM),
    ]
    if include_chairs:
        ring = radius + CHAIR_GAP_MM + CHAIR_DEPTH_MM * 0.5
        step = 360.0 / float(chairs)
        for i in range(chairs):
            angle = step * i
            rad = math.radians(angle)
            cx = ring * math.cos(rad)
            cy = ring * math.sin(rad)
            facing = angle + 90.0
            solids.extend(_chair_solids(cx, cy, facing))
            plan.append(_chair_plan(cx, cy, facing))
            front.append(_rect_xz(
                cx - CHAIR_WIDTH_MM * 0.5, 0.0,
                cx + CHAIR_WIDTH_MM * 0.5, CHAIR_SEAT_MM + CHAIR_THICK_MM + CHAIR_BACK_MM,
            ))
            side.append(_rect_yz(
                cy - CHAIR_DEPTH_MM * 0.5, 0.0,
                cy + CHAIR_DEPTH_MM * 0.5, CHAIR_SEAT_MM + CHAIR_THICK_MM + CHAIR_BACK_MM,
            ))
    return solids, plan, front, side


def _self_check_round_meeting_table():
    assert abs(length_mm(RADIUS_MM * 0.001, RADIUS_MM, 0.001) - RADIUS_MM) < 1e-9
    assert abs(length_mm(None, RADIUS_MM, 0.001) - RADIUS_MM) < 1e-9
    assert length_mm(None, RADIUS_MM) == RADIUS_MM
    assert length_mm([], RADIUS_MM) == RADIUS_MM
    assert length_mm(0, RADIUS_MM) == RADIUS_MM
    assert length_mm(0.0, RADIUS_MM) == RADIUS_MM
    assert length_mm(-1.0, RADIUS_MM) == RADIUS_MM
    assert length_mm(1200.0, RADIUS_MM) == 1200.0
    assert chair_count_for_radius(400.0) == 2
    assert chair_count_for_radius(500.0) == 4
    assert chair_count_for_radius(1500.0) == 12
    assert chair_count_for_radius(1900.0) == 16
    assert resolve_chair_count(0, 1500.0) == 12
    assert resolve_chair_count(None, 800.0) == 6
    assert resolve_chair_count(10, 400.0) == 10
    assert resolve_chair_count(1, 1500.0) == 2
    assert resolve_chair_count(20, 1500.0) == 16
    assert origin_xyz(None) == (0.0, 0.0, 0.0)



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

def _run_ghpython(radius, chair_count, include_chairs, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    radius_mm = length_mm(radius, RADIUS_MM, scale)
    chairs = resolve_chair_count(chair_count, radius_mm)
    draw_chairs = as_bool(include_chairs, True)
    solids, plan, front, side = _build_table(radius_mm, chairs, draw_chairs)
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
        radius_mm * 2.0 * scale,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        solids, plan, front, side, chairs, diameter = _run_ghpython(
            radius, chair_count, include_chairs, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: radius, chair_count, include_chairs, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
        chairs = None
        diameter = None
elif __name__ == "__main__":
    _self_check_round_meeting_table()
    print("self-check passed")
