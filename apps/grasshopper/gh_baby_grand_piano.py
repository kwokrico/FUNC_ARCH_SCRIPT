# -*- coding: utf-8 -*-
"""Baby grand piano with lid, bench, and player-space toggles.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  open_lid       bool / Item   - raise the lid (default True)
  include_bench  bool / Item   - draw the bench (default True)
  player_space   bool / Item   - draw the player clearance (default False)
  origin         Point / Item  - insertion point (default World origin)
  rotation       float / Item  - plan rotation in degrees (default 0)
  flip           bool / Item   - mirror the piano (default False)

Outputs (rename in the component):
  solids  - body, lid, legs, and optional bench breps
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


WIDTH_MM = 1460.0
DEPTH_MM = 1980.0
HEIGHT_MM = 1626.0
BODY_H_MM = 280.0
BODY_Z_MM = 620.0
LEG_MM = 70.0
LID_OPEN_DEG = 21.3
BENCH_W_MM = 700.0
BENCH_D_MM = 350.0
BENCH_H_MM = 480.0
PLAYER_D_MM = 600.0
KEY_D_MM = 120.0


def _empty(value):
    return value is None or value == []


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


def lid_height_mm(open_lid):
    if open_lid:
        return BODY_Z_MM + BODY_H_MM + math.tan(math.radians(LID_OPEN_DEG)) * (DEPTH_MM - KEY_D_MM)
    return BODY_Z_MM + BODY_H_MM + 40.0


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


def _build_piano(open_lid, include_bench, player_space):
    hw = WIDTH_MM * 0.5
    body_top = BODY_Z_MM + BODY_H_MM
    solids = [
        _box_brep(-hw, 0.0, BODY_Z_MM, hw, DEPTH_MM, body_top),
        _box_brep(-hw + 40.0, 0.0, body_top, hw - 40.0, KEY_D_MM, body_top + 30.0),
        _box_brep(-hw + 40.0, 40.0, 0.0, -hw + 40.0 + LEG_MM, 40.0 + LEG_MM, BODY_Z_MM),
        _box_brep(hw - 40.0 - LEG_MM, 40.0, 0.0, hw - 40.0, 40.0 + LEG_MM, BODY_Z_MM),
        _box_brep(-LEG_MM * 0.5, DEPTH_MM - 120.0, 0.0, LEG_MM * 0.5, DEPTH_MM - 120.0 + LEG_MM, BODY_Z_MM),
    ]
    lid_z = lid_height_mm(open_lid)
    if open_lid:
        lid = _box_brep(-hw, KEY_D_MM, body_top, hw, DEPTH_MM, body_top + 30.0)
        lid.Transform(rg.Transform.Rotation(
            math.radians(LID_OPEN_DEG), rg.Vector3d.XAxis, _pt(0.0, KEY_D_MM, body_top),
        ))
        solids.append(lid)
        solids.append(_box_brep(hw - 80.0, DEPTH_MM * 0.55, body_top, hw - 50.0, DEPTH_MM * 0.55 + 30.0, lid_z))
    else:
        solids.append(_box_brep(-hw, KEY_D_MM, body_top, hw, DEPTH_MM, body_top + 40.0))
    plan = [
        _rect_xy(-hw, 0.0, hw, DEPTH_MM),
        _rect_xy(-hw + 40.0, 0.0, hw - 40.0, KEY_D_MM),
    ]
    front = [
        _rect_xz(-hw, BODY_Z_MM, hw, body_top),
        _rect_xz(-hw, body_top, hw, lid_z),
        _rect_xz(-hw + 40.0, 0.0, -hw + 40.0 + LEG_MM, BODY_Z_MM),
        _rect_xz(hw - 40.0 - LEG_MM, 0.0, hw - 40.0, BODY_Z_MM),
    ]
    side = [
        _rect_yz(0.0, BODY_Z_MM, DEPTH_MM, body_top),
        rg.LineCurve(_pt(0.0, KEY_D_MM, body_top), _pt(0.0, DEPTH_MM, lid_z if open_lid else body_top + 40.0)),
        _rect_yz(40.0, 0.0, 40.0 + LEG_MM, BODY_Z_MM),
    ]
    if include_bench:
        bx0 = -BENCH_W_MM * 0.5
        solids.append(_box_brep(bx0, -BENCH_D_MM - 80.0, BENCH_H_MM - 40.0, bx0 + BENCH_W_MM, -80.0, BENCH_H_MM))
        solids.append(_box_brep(bx0 + 40.0, -BENCH_D_MM - 40.0, 0.0, bx0 + 80.0, -120.0, BENCH_H_MM - 40.0))
        solids.append(_box_brep(bx0 + BENCH_W_MM - 80.0, -BENCH_D_MM - 40.0, 0.0, bx0 + BENCH_W_MM - 40.0, -120.0, BENCH_H_MM - 40.0))
        plan.append(_rect_xy(bx0, -BENCH_D_MM - 80.0, bx0 + BENCH_W_MM, -80.0))
        front.append(_rect_xz(bx0, 0.0, bx0 + BENCH_W_MM, BENCH_H_MM))
        side.append(_rect_yz(-BENCH_D_MM - 80.0, 0.0, -80.0, BENCH_H_MM))
    if player_space:
        plan.append(_rect_xy(-hw - 100.0, -PLAYER_D_MM - BENCH_D_MM, hw + 100.0, 0.0))
    return solids, plan, front, side


def _self_check_baby_grand_piano():
    assert abs(WIDTH_MM * 0.001 - WIDTH_MM / 1000.0) < 1e-12
    assert WIDTH_MM == 1460.0
    assert DEPTH_MM == 1980.0
    closed = lid_height_mm(False)
    opened = lid_height_mm(True)
    assert closed < HEIGHT_MM
    assert opened > closed
    assert abs(opened - HEIGHT_MM) < 80.0
    assert as_bool(None, True) is True
    assert as_bool(False, True) is False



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

def _run_ghpython(open_lid, include_bench, player_space, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    solids, plan, front, side = _build_piano(
        as_bool(open_lid, True),
        as_bool(include_bench, True),
        as_bool(player_space, False),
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
            open_lid, include_bench, player_space, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: open_lid, include_bench, player_space, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_baby_grand_piano()
    print("self-check passed")
