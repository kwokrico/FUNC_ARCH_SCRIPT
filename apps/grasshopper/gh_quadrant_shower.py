# -*- coding: utf-8 -*-
"""Quadrant shower with tray, glass walls, curved door, and swing arc.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  width     float / Item  - tray width (default WIDTH_MM)
  depth     float / Item  - tray depth (default DEPTH_MM)
  height    float / Item  - enclosure height (default HEIGHT_MM)
  origin    Point / Item  - insertion point (default World origin)
  rotation  float / Item  - plan rotation in degrees (default 0)
  flip      bool / Item   - mirror the quadrant (default False)

Outputs (rename in the component):
  solids  - tray, glass, and door breps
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


WIDTH_MM = 1000.0
DEPTH_MM = 800.0
HEIGHT_MM = 1950.0
TRAY_MM = 50.0
GLASS_MM = 8.0
FRAME_MM = 20.0
DOOR_RADIUS_MM = 500.0
SWING_DEG = 90.0
DRAIN_MM = 80.0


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


def door_radius_mm(width_mm, depth_mm):
    radius = DOOR_RADIUS_MM
    limit = min(width_mm, depth_mm) - FRAME_MM
    if radius > limit:
        return limit
    return radius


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
    return rg.Arc(rg.Circle(plane, radius), rg.Interval(math.radians(start_deg), math.radians(end_deg))).ToNurbsCurve()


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


def _build_shower(width, depth, height):
    radius = door_radius_mm(width, depth)
    solids = [
        _box_brep(0.0, 0.0, 0.0, width, depth, TRAY_MM),
        _box_brep(0.0, depth - GLASS_MM, TRAY_MM, width, depth, TRAY_MM + height),
        _box_brep(width - GLASS_MM, 0.0, TRAY_MM, width, depth, TRAY_MM + height),
        _box_brep(width * 0.5 - DRAIN_MM * 0.5, depth - 40.0 - DRAIN_MM, TRAY_MM - 5.0,
                  width * 0.5 + DRAIN_MM * 0.5, depth - 40.0, TRAY_MM),
    ]
    door_plane = rg.Plane(_pt(0.0, 0.0, TRAY_MM), rg.Vector3d.ZAxis)
    door_arc = rg.Arc(rg.Circle(door_plane, radius), rg.Interval(0.0, math.radians(90.0)))
    door_srf = rg.Surface.CreateExtrusion(door_arc.ToNurbsCurve(), rg.Vector3d(0.0, 0.0, height))
    if door_srf is not None:
        solids.append(door_srf.ToBrep())
    plan = [
        _rect_xy(0.0, 0.0, width, depth),
        _arc_xy(0.0, 0.0, radius, 0.0, 90.0),
        _arc_xy(radius, 0.0, radius, 90.0, 180.0),
        rg.LineCurve(_pt(width * 0.5 - DRAIN_MM * 0.5, depth - 40.0 - DRAIN_MM, 0.0),
                     _pt(width * 0.5 + DRAIN_MM * 0.5, depth - 40.0 - DRAIN_MM, 0.0)),
    ]
    front = [
        _rect_xz(0.0, 0.0, width, TRAY_MM),
        _rect_xz(0.0, TRAY_MM, width, TRAY_MM + height),
    ]
    side = [
        _rect_yz(0.0, 0.0, depth, TRAY_MM),
        _rect_yz(0.0, TRAY_MM, depth, TRAY_MM + height),
    ]
    return solids, plan, front, side


def _self_check_quadrant_shower():
    assert abs(length_mm(WIDTH_MM * 0.001, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert abs(length_mm(None, WIDTH_MM, 0.001) - WIDTH_MM) < 1e-9
    assert length_mm(0, WIDTH_MM) == WIDTH_MM
    assert length_mm(1200.0, WIDTH_MM) == 1200.0
    assert door_radius_mm(1000.0, 800.0) == 500.0
    assert door_radius_mm(400.0, 400.0) == 380.0
    assert HEIGHT_MM == 1950.0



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

def _run_ghpython(width, depth, height, origin, rotation, flip):
    scale = unit_scale_from_mm()
    _require_rhino()
    width_mm = length_mm(width, WIDTH_MM, scale)
    depth_mm = length_mm(depth, DEPTH_MM, scale)
    height_mm = length_mm(height, HEIGHT_MM, scale)
    solids, plan, front, side = _build_shower(width_mm, depth_mm, height_mm)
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
            width, depth, height, origin, rotation, flip,  # noqa: F821
        )
    except NameError:
        print("Name inputs: width, depth, height, origin, rotation, flip")
        solids = None
        plan = None
        front = None
        side = None
elif __name__ == "__main__":
    _self_check_quadrant_shower()
    print("self-check passed")
