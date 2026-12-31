# -*- coding: utf-8 -*-
"""Fillet four corners, each with its own radius.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Wire the four edges in order around the outline. rad1 is the corner between
crv1 and crv2, rad2 between crv2 and crv3, rad3 between crv3 and crv4, and
rad4 between crv4 and crv1. An empty wire or 0 leaves that corner sharp. A
positive radius is in document units and rounds the shorter side of the corner
(under 180 degrees). On a convex plan that is the inside of the outline.

Straight edges are cut or stretched on their infinite lines. A kinked edge
is filleted at the ends that face each other.

Inputs (rename in the component; Type Hint / Access):
  crv1   Curve / Item  - first edge
  crv2   Curve / Item  - second edge
  crv3   Curve / Item  - third edge
  crv4   Curve / Item  - fourth edge
  rad1   float / Item  - fillet at crv1/crv2 (default FILLET_MM, sharp)
  rad2   float / Item  - fillet at crv2/crv3 (default FILLET_MM, sharp)
  rad3   float / Item  - fillet at crv3/crv4 (default FILLET_MM, sharp)
  rad4   float / Item  - fillet at crv4/crv1 (default FILLET_MM, sharp)

Outputs (rename in the component):
  closed   - one closed curve
  edges    - the four edges after the fillets, same order
  fillets  - four arcs. Null where that radius is 0. Same order as rad1..rad4

A float input with nothing wired arrives as 0. That is a sharp corner.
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


EDGE_COUNT = 4
FILLET_MM = 0.0
TOL_MM = 0.01
FILLET_ANGLE_TOL_DEG = 1.0
# |sin(angle)|^2 below this treats two lines as parallel.
PARALLEL_SIN2 = 1e-16
CRV_NAMES = ("crv1", "crv2", "crv3", "crv4")
RAD_NAMES = ("rad1", "rad2", "rad3", "rad4")
INPUT_NAMES = "crv1, crv2, crv3, crv4, rad1, rad2, rad3, rad4"


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(vector, factor):
    return (vector[0] * factor, vector[1] * factor, vector[2] * factor)


def _dist2(a, b):
    delta = _sub(a, b)
    return _dot(delta, delta)


def _unit(vector, tol):
    """Unit vector, or None when the vector is shorter than tol."""
    length = math.sqrt(_dot(vector, vector))
    if length <= tol:
        return None
    return _scale(vector, 1.0 / length)


def _corner_label(index):
    nxt = (index + 1) % EDGE_COUNT
    return "{0} and {1}".format(CRV_NAMES[index], CRV_NAMES[nxt])


def corner_radius(value, default_mm):
    """Fillet radius in mm. None, [], and <= 0 stay sharp (default_mm).

    A Grasshopper float with nothing wired arrives as 0. One-item lists
    are unwrapped. Two or more numbers are a wiring mistake.
    """
    if value is None or value == []:
        return float(default_mm)
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return float(default_mm)
        if len(value) != 1:
            raise ValueError("each radius must be one number")
        value = value[0]
        if value is None:
            return float(default_mm)
    radius = float(value)
    if radius <= 0.0:
        return float(default_mm)
    return radius


def point_on_segment(p0, p1, t):
    """Point at parameter t. 0 is p0, 1 is p1, outside that range is an extension."""
    return (
        p0[0] + (p1[0] - p0[0]) * t,
        p0[1] + (p1[1] - p0[1]) * t,
        p0[2] + (p1[2] - p0[2]) * t,
    )


def intersect_infinite_lines(a0, a1, b0, b1, tol):
    """Intersection of the infinite lines through two segments.

    Returns (point, t, u). t is 0 at a0 and 1 at a1. u is 0 at b0 and 1 at b1.
    """
    direction_a = _sub(a1, a0)
    direction_b = _sub(b1, b0)
    len2_a = _dot(direction_a, direction_a)
    len2_b = _dot(direction_b, direction_b)
    if len2_a <= tol * tol or len2_b <= tol * tol:
        raise ValueError("zero-length curve")
    crossed = _cross(direction_a, direction_b)
    denom = _dot(crossed, crossed)
    if denom <= PARALLEL_SIN2 * len2_a * len2_b:
        raise ValueError("parallel or colinear, no single corner")
    between = _sub(b0, a0)
    t_param = _dot(_cross(between, direction_b), crossed) / denom
    u_param = _dot(_cross(between, direction_a), crossed) / denom
    point_a = point_on_segment(a0, a1, t_param)
    point_b = point_on_segment(b0, b1, u_param)
    gap2 = _dist2(point_a, point_b)
    if gap2 > tol * tol:
        raise ValueError("do not meet (gap {0})".format(math.sqrt(gap2)))
    if gap2 == 0.0:
        return point_a, t_param, u_param
    return (
        (
            (point_a[0] + point_b[0]) * 0.5,
            (point_a[1] + point_b[1]) * 0.5,
            (point_a[2] + point_b[2]) * 0.5,
        ),
        t_param,
        u_param,
    )


def corners_from_segments(segments, tol):
    """Four segments in boundary order. Corner i meets segment i and segment i+1."""
    if len(segments) != EDGE_COUNT:
        raise ValueError("need 4 segments, got {0}".format(len(segments)))
    corners = []
    for index in range(EDGE_COUNT):
        nxt = (index + 1) % EDGE_COUNT
        try:
            point, _t_param, _u_param = intersect_infinite_lines(
                segments[index][0],
                segments[index][1],
                segments[nxt][0],
                segments[nxt][1],
                tol,
            )
        except ValueError as err:
            raise ValueError("{0}: {1}".format(_corner_label(index), err))
        corners.append(point)
    return corners


def _side_normal(direction, toward, tol):
    """Unit normal to direction that points toward the other vector. None if parallel."""
    plane = _cross(direction, toward)
    if _dot(plane, plane) <= tol * tol:
        return None
    return _unit(_cross(plane, direction), tol)


def _project_to_line(point, origin, direction_unit):
    along = _dot(_sub(point, origin), direction_unit)
    return _add(origin, _scale(direction_unit, along))


def _arc_midpoint(center, start, end, corner, tol):
    """Point on the fillet arc, on the side toward the sharp corner."""
    radius = math.sqrt(_dist2(center, start))
    toward = _unit(_sub(start, center), tol)
    other = _unit(_sub(end, center), tol)
    if toward is None or other is None or radius <= tol:
        raise ValueError("fillet radius collapses")
    mid_dir = _unit(_add(toward, other), tol)
    to_corner = _sub(corner, center)
    if mid_dir is None:
        mid_dir = _unit(to_corner, tol)
    elif _dot(mid_dir, to_corner) < 0.0:
        mid_dir = _scale(mid_dir, -1.0)
    if mid_dir is None:
        raise ValueError("fillet arc has no direction")
    return _add(center, _scale(mid_dir, radius))


def fillet_at_corner(corner, away_a, away_b, radius, tol):
    """Fillet where two edges leave a corner.

    away_a and away_b are unit vectors from the corner along each edge.
    radius <= 0 returns the sharp corner and no center. Otherwise the center
    is inset by radius on the shorter side (the angle under 180 degrees).
    """
    if radius <= 0.0:
        return {"center": None, "start": corner, "end": corner, "mid": None}
    normal_a = _side_normal(away_a, away_b, tol)
    normal_b = _side_normal(away_b, away_a, tol)
    if normal_a is None or normal_b is None:
        raise ValueError("corner is too sharp or flat to fillet")
    origin_a = _add(corner, _scale(normal_a, radius))
    origin_b = _add(corner, _scale(normal_b, radius))
    try:
        center, _t_param, _u_param = intersect_infinite_lines(
            origin_a,
            _add(origin_a, away_a),
            origin_b,
            _add(origin_b, away_b),
            tol,
        )
    except ValueError as err:
        raise ValueError("corner is too sharp or flat to fillet ({0})".format(err))
    start = _project_to_line(center, corner, away_a)
    end = _project_to_line(center, corner, away_b)
    mid = _arc_midpoint(center, start, end, corner, tol)
    return {"center": center, "start": start, "end": end, "mid": mid}


def _along(origin, target, point):
    """Parameter of point on the infinite line. 0 is origin, 1 is target."""
    span = _sub(target, origin)
    length2 = _dot(span, span)
    if length2 <= 0.0:
        return 0.0
    return _dot(_sub(point, origin), span) / length2


def fillet_four_lines(segments, radii, tol):
    """Fillet four line edges. segments are ((x, y, z), (x, y, z)) in order.

    Returns (edges, frames). edges[i] is (start, end) in boundary order.
    frames[i] is the fillet at the corner between edge i and edge i+1.
    A sharp corner has center None, and start and end are that corner.
    """
    if len(segments) != EDGE_COUNT:
        raise ValueError("need 4 segments, got {0}".format(len(segments)))
    if len(radii) != EDGE_COUNT:
        raise ValueError("need 4 radii, got {0}".format(len(radii)))
    corners = corners_from_segments(segments, tol)
    frames = []
    for index in range(EDGE_COUNT):
        prev = (index - 1) % EDGE_COUNT
        nxt = (index + 1) % EDGE_COUNT
        away_a = _unit(_sub(corners[prev], corners[index]), tol)
        away_b = _unit(_sub(corners[nxt], corners[index]), tol)
        if away_a is None or away_b is None:
            raise ValueError("{0} has no direction".format(_corner_label(index)))
        radius = float(radii[index])
        if radius <= 0.0:
            radius = 0.0
        try:
            frames.append(
                fillet_at_corner(corners[index], away_a, away_b, radius, tol)
            )
        except ValueError as err:
            raise ValueError("{0}: {1}".format(_corner_label(index), err))

    edges = []
    for index in range(EDGE_COUNT):
        prev = (index - 1) % EDGE_COUNT
        start = frames[prev]["end"]
        end = frames[index]["start"]
        span = math.sqrt(_dist2(corners[prev], corners[index]))
        t_start = _along(corners[prev], corners[index], start)
        t_end = _along(corners[prev], corners[index], end)
        if (t_end - t_start) * span <= tol:
            raise ValueError(
                "{0} is too short for {1} and {2}".format(
                    CRV_NAMES[index], RAD_NAMES[prev], RAD_NAMES[index]
                )
            )
        edges.append((start, end))
    return edges, frames


def _self_check_fillet_four_corners():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Sharp corners stay put. One radius moves only that corner. 60 degrees insets by R."""
    assert corner_radius(None, FILLET_MM) == 0.0
    assert corner_radius([], FILLET_MM) == 0.0
    assert corner_radius(0, FILLET_MM) == 0.0
    assert corner_radius(0.0, FILLET_MM) == 0.0
    assert corner_radius(-5.0, FILLET_MM) == 0.0
    assert corner_radius(500.0, FILLET_MM) == 500.0
    assert corner_radius([500.0], FILLET_MM) == 500.0
    try:
        corner_radius([100.0, 200.0], FILLET_MM)
    except ValueError as err:
        assert "one number" in str(err)
    else:
        raise AssertionError("two radii on one input should fail")

    # 60 degree corner. Setback is R * sqrt(3). Center is R / sin(30) along the bisector.
    away_b = (0.5, math.sqrt(3.0) / 2.0, 0.0)
    frame = fillet_at_corner(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), away_b, 10.0, TOL_MM
    )
    setback_mm = 10.0 * math.sqrt(3.0)
    assert abs(math.sqrt(_dist2(frame["start"], (0.0, 0.0, 0.0))) - setback_mm) < 1e-6
    assert abs(math.sqrt(_dist2(frame["end"], (0.0, 0.0, 0.0))) - setback_mm) < 1e-6
    assert abs(frame["center"][0] - setback_mm) < 1e-6
    assert abs(frame["center"][1] - 10.0) < 1e-6
    assert abs(frame["center"][2]) < 1e-6
    assert abs(math.sqrt(_dist2(frame["center"], frame["start"])) - 10.0) < 1e-6
    assert abs(math.sqrt(_dist2(frame["center"], frame["end"])) - 10.0) < 1e-6
    assert abs(math.sqrt(_dist2(frame["center"], frame["mid"])) - 10.0) < 1e-6
    assert _dist2(frame["mid"], (0.0, 0.0, 0.0)) < _dist2(frame["center"], (0.0, 0.0, 0.0))

    # Z is kept. Right angle, radius 10: center sits (10, 10) off the corner.
    raised = fillet_at_corner(
        (0.0, 0.0, 100.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 10.0, TOL_MM
    )
    assert _dist2(raised["start"], (10.0, 0.0, 100.0)) < 1e-8
    assert _dist2(raised["end"], (0.0, 10.0, 100.0)) < 1e-8
    assert _dist2(raised["center"], (10.0, 10.0, 100.0)) < 1e-8

    sharp = fillet_at_corner(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), 0.0, TOL_MM
    )
    assert sharp["center"] is None
    assert sharp["start"] == (0.0, 0.0, 0.0)

    # Clockwise square, 10000 mm side. Y is up: top, right, bottom, left.
    side_mm = 10000.0
    radius_mm = 500.0
    segments = (
        ((0.0, side_mm, 0.0), (side_mm, side_mm, 0.0)),
        ((side_mm, side_mm, 0.0), (side_mm, 0.0, 0.0)),
        ((side_mm, 0.0, 0.0), (0.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.0), (0.0, side_mm, 0.0)),
    )
    edges, frames = fillet_four_lines(segments, (0.0, 0.0, 0.0, 0.0), TOL_MM)
    assert frames[0]["center"] is None
    assert _dist2(edges[0][0], (0.0, side_mm, 0.0)) < 1e-6
    assert _dist2(edges[0][1], (side_mm, side_mm, 0.0)) < 1e-6
    assert _dist2(edges[1][1], (side_mm, 0.0, 0.0)) < 1e-6
    assert _dist2(edges[2][1], (0.0, 0.0, 0.0)) < 1e-6
    assert _dist2(edges[3][1], (0.0, side_mm, 0.0)) < 1e-6

    # Only the top-right corner (rad1) is rounded. The other three stay sharp.
    one_edges, frames = fillet_four_lines(
        segments, (radius_mm, 0.0, 0.0, 0.0), TOL_MM
    )
    edges = one_edges
    assert _dist2(frames[0]["start"], (side_mm - radius_mm, side_mm, 0.0)) < 1e-4
    assert _dist2(frames[0]["end"], (side_mm, side_mm - radius_mm, 0.0)) < 1e-4
    assert _dist2(frames[0]["center"], (side_mm - radius_mm, side_mm - radius_mm, 0.0)) < 1e-4
    assert abs(math.sqrt(_dist2(frames[0]["center"], frames[0]["mid"])) - radius_mm) < 1e-4
    radial = _sub(frames[0]["start"], frames[0]["center"])
    assert abs(_dot(radial, (1.0, 0.0, 0.0))) < 1e-3
    corner = (side_mm, side_mm, 0.0)
    assert _dist2(frames[0]["mid"], corner) < _dist2(frames[0]["center"], corner)
    assert _dist2(edges[0][1], frames[0]["start"]) < 1e-6
    assert _dist2(edges[1][0], frames[0]["end"]) < 1e-6
    assert frames[1]["center"] is None
    assert frames[2]["center"] is None
    assert frames[3]["center"] is None
    assert _dist2(edges[1][1], (side_mm, 0.0, 0.0)) < 1e-4
    assert _dist2(edges[0][0], (0.0, side_mm, 0.0)) < 1e-4

    edges, frames = fillet_four_lines(
        segments, (radius_mm, radius_mm, radius_mm, radius_mm), TOL_MM
    )
    assert _dist2(edges[0][0], (radius_mm, side_mm, 0.0)) < 1e-4
    assert _dist2(edges[0][1], (side_mm - radius_mm, side_mm, 0.0)) < 1e-4
    assert _dist2(edges[1][0], (side_mm, side_mm - radius_mm, 0.0)) < 1e-4
    assert _dist2(edges[1][1], (side_mm, radius_mm, 0.0)) < 1e-4
    for frame in frames:
        assert abs(math.sqrt(_dist2(frame["center"], frame["start"])) - radius_mm) < 1e-4
        assert abs(math.sqrt(_dist2(frame["center"], frame["end"])) - radius_mm) < 1e-4
        assert _dist2(edges[0][1], frames[0]["start"]) < 1e-6

    # Reversed edge direction is the same infinite line.
    flipped = tuple((seg[1], seg[0]) for seg in segments)
    flipped_edges, _flipped_frames = fillet_four_lines(
        flipped, (radius_mm, 0.0, 0.0, 0.0), TOL_MM
    )
    for edge, other in zip(one_edges, flipped_edges):
        assert _dist2(edge[0], other[0]) < 1e-4
        assert _dist2(edge[1], other[1]) < 1e-4

    # Short edges still meet on the infinite lines, then the fillet cuts 0.2.
    short = (
        ((0.2, 1.0, 0.0), (0.8, 1.0, 0.0)),
        ((1.0, 0.8, 0.0), (1.0, 0.2, 0.0)),
        ((0.8, 0.0, 0.0), (0.2, 0.0, 0.0)),
        ((0.0, 0.2, 0.0), (0.0, 0.8, 0.0)),
    )
    short_edges, short_frames = fillet_four_lines(short, (0.2, 0.0, 0.0, 0.0), TOL_MM)
    assert _dist2(short_frames[0]["start"], (0.8, 1.0, 0.0)) < 1e-6
    assert _dist2(short_frames[0]["end"], (1.0, 0.8, 0.0)) < 1e-6
    assert _dist2(short_edges[0][0], (0.0, 1.0, 0.0)) < 1e-6
    assert _dist2(short_edges[1][1], (1.0, 0.0, 0.0)) < 1e-6

    try:
        fillet_four_lines(segments, (6000.0, 6000.0, 0.0, 0.0), TOL_MM)
    except ValueError as err:
        assert "crv2" in str(err)
        assert "too short" in str(err)
    else:
        raise AssertionError("overlapping fillets should fail")

    parallel = (
        ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0)),
        ((0.0, 1.0, 0.0), (10.0, 1.0, 0.0)),
        ((10.0, 1.0, 0.0), (10.0, 5.0, 0.0)),
        ((0.0, 0.0, 0.0), (0.0, 5.0, 0.0)),
    )
    try:
        fillet_four_lines(parallel, (0.0, 0.0, 0.0, 0.0), TOL_MM)
    except ValueError as err:
        assert "parallel" in str(err)
    else:
        raise AssertionError("parallel edges should fail")


def _as_one_curve(value, name):
    """One curve. A one-item list is unwrapped. None if the wire is empty."""
    if value is None or value == []:
        return None
    if isinstance(value, (list, tuple)):
        items = [item for item in value if item is not None]
        if len(items) == 0:
            return None
        if len(items) != 1:
            raise ValueError(
                "{0} must be one curve. Wire four curves to {1}.".format(
                    name, ", ".join(CRV_NAMES)
                )
            )
        value = items[0]
    if not hasattr(value, "PointAtStart") or not hasattr(value, "IsLinear"):
        raise ValueError("{0} is not a curve".format(name))
    return value


def _curve_ends(curve):
    start = curve.PointAtStart
    end = curve.PointAtEnd
    return (start.X, start.Y, start.Z), (end.X, end.Y, end.Z)


def _to_point3d(point):
    return rg.Point3d(point[0], point[1], point[2])


def _xyz_of(point):
    return (point.X, point.Y, point.Z)


def _line_curve(p0, p1):
    return rg.LineCurve(_to_point3d(p0), _to_point3d(p1))


def _is_line(curve, tol):
    try:
        return bool(curve.IsLinear(tol))
    except TypeError:
        return bool(curve.IsLinear())


def _as_curve_list(result):
    if result is None:
        return []
    try:
        return [curve for curve in result if curve is not None]
    except TypeError:
        return [result]


def _join_curves(pieces, tol):
    """One curve. Inputs are duplicated and are not modified."""
    copies = []
    for piece in pieces:
        if piece is None:
            continue
        duplicate = piece.DuplicateCurve()
        if duplicate is None:
            raise ValueError("could not duplicate a curve")
        copies.append(duplicate)
    if len(copies) == 0:
        raise ValueError("nothing to join")
    try:
        joined = rg.Curve.JoinCurves(copies, tol, True)
    except TypeError:
        from System.Collections.Generic import List  # IronPython only
        net_curves = List[rg.Curve]()
        for piece in copies:
            net_curves.Add(piece)
        joined = rg.Curve.JoinCurves(net_curves, tol, True)
    curves = _as_curve_list(joined)
    if len(curves) != 1:
        raise ValueError("curves do not meet within {0} mm".format(tol))
    return curves[0]


def _closest_param(curve, point, tol):
    result = curve.ClosestPoint(_to_point3d(point))
    if not isinstance(result, tuple) or len(result) < 2 or not result[0]:
        return None
    if curve.PointAt(result[1]).DistanceTo(_to_point3d(point)) > tol:
        return None
    return result[1]


def _extend_to_point(curve, point, tol):
    """Straight run from the nearer end to point, when point is not already on the curve."""
    if _closest_param(curve, point, tol) is not None:
        return curve
    tip = _to_point3d(point)
    if curve.PointAtStart.DistanceTo(tip) <= curve.PointAtEnd.DistanceTo(tip):
        pieces = [rg.LineCurve(tip, curve.PointAtStart), curve]
    else:
        pieces = [curve, rg.LineCurve(curve.PointAtEnd, tip)]
    return _join_curves(pieces, tol)


def _orient_curve(curve, start_pt, end_pt, tol, name):
    start = _to_point3d(start_pt)
    end = _to_point3d(end_pt)

    def _matches(item):
        return (
            item.PointAtStart.DistanceTo(start) <= tol
            and item.PointAtEnd.DistanceTo(end) <= tol
        )

    if not _matches(curve):
        curve.Reverse()
    if not _matches(curve):
        raise ValueError("{0} trim does not end on the fillet points".format(name))
    return curve


def _trim_span(curve, t_start, t_end, start_pt, end_pt, tol, name):
    if t_start == t_end:
        raise ValueError("{0} is zero length after fillet".format(name))
    if t_start < t_end:
        t0, t1 = t_start, t_end
    else:
        t0, t1 = t_end, t_start
    piece = curve.Trim(t0, t1)
    if piece is None:
        piece = curve.Trim(rg.Interval(t0, t1))
    if piece is None:
        raise ValueError("{0} could not be trimmed".format(name))
    return _orient_curve(piece, start_pt, end_pt, tol, name)


def _piece_between(curve, start_pt, end_pt, tol, name):
    """Edge from start_pt to end_pt. A kink in the middle stays."""
    if _dist2(start_pt, end_pt) <= tol * tol:
        raise ValueError("{0} is too short for the fillets on its ends".format(name))
    work = curve.DuplicateCurve()
    if work is None:
        raise ValueError("{0} could not be duplicated".format(name))
    work = _extend_to_point(work, start_pt, tol)
    work = _extend_to_point(work, end_pt, tol)
    t_start = _closest_param(work, start_pt, tol)
    t_end = _closest_param(work, end_pt, tol)
    if t_start is None or t_end is None:
        raise ValueError("{0} could not reach both fillet points".format(name))
    return _trim_span(work, t_start, t_end, start_pt, end_pt, tol, name)


def _arc_curve(frame):
    arc = rg.Arc(
        _to_point3d(frame["start"]),
        _to_point3d(frame["mid"]),
        _to_point3d(frame["end"]),
    )
    if not arc.IsValid:
        raise ValueError("fillet arc is invalid")
    curve = arc.ToNurbsCurve()
    if curve is None:
        raise ValueError("fillet arc is invalid")
    return curve


def _dist_point_curve(point, curve):
    result = curve.ClosestPoint(point)
    if not isinstance(result, tuple) or len(result) < 2 or not result[0]:
        return None
    return point.DistanceTo(curve.PointAt(result[1]))


def _facing_end(curve, other):
    """0 for the start, 1 for the end, whichever endpoint is closer to other."""
    start_distance = _dist_point_curve(curve.PointAtStart, other)
    end_distance = _dist_point_curve(curve.PointAtEnd, other)
    if start_distance is None or end_distance is None:
        return 0
    if start_distance <= end_distance:
        return 0
    return 1


def _end_point(curve, end_index):
    if end_index == 0:
        return curve.PointAtStart
    return curve.PointAtEnd


def _choose_closest(points, target):
    best_index = 0
    best_distance = _dist2(points[0], target)
    for index in range(1, len(points)):
        distance = _dist2(points[index], target)
        if distance < best_distance:
            best_distance = distance
            best_index = index
    return best_index


def _sharp_corner(curve_a, curve_b, tol, label):
    """Point where two curves meet, or where their facing end-tangents meet."""
    events = rg.Intersect.Intersection.CurveCurve(curve_a, curve_b, tol, tol)
    found = []
    if events is not None:
        for index in range(events.Count):
            event = events[index]
            if event.IsOverlap:
                continue
            found.append(_xyz_of(event.PointA))
    if found:
        end_a = _xyz_of(_end_point(curve_a, _facing_end(curve_a, curve_b)))
        end_b = _xyz_of(_end_point(curve_b, _facing_end(curve_b, curve_a)))
        target = (
            (end_a[0] + end_b[0]) * 0.5,
            (end_a[1] + end_b[1]) * 0.5,
            (end_a[2] + end_b[2]) * 0.5,
        )
        return found[_choose_closest(found, target)]

    end_index_a = _facing_end(curve_a, curve_b)
    end_index_b = _facing_end(curve_b, curve_a)
    origin_a = _end_point(curve_a, end_index_a)
    origin_b = _end_point(curve_b, end_index_b)
    tangent_a = curve_a.TangentAtStart if end_index_a == 0 else curve_a.TangentAtEnd
    tangent_b = curve_b.TangentAtStart if end_index_b == 0 else curve_b.TangentAtEnd
    far_a = (origin_a.X + tangent_a.X, origin_a.Y + tangent_a.Y, origin_a.Z + tangent_a.Z)
    far_b = (origin_b.X + tangent_b.X, origin_b.Y + tangent_b.Y, origin_b.Z + tangent_b.Z)
    try:
        point, _t_param, _u_param = intersect_infinite_lines(
            _xyz_of(origin_a), far_a, _xyz_of(origin_b), far_b, tol
        )
    except ValueError as err:
        raise ValueError("{0}: {1}".format(label, err))
    return point


def _pick_fillet_arc(curves, curve_a, curve_b, tol):
    """The result whose midpoint lies on neither input. That is the fillet."""
    for curve in curves:
        mid = curve.PointAt(curve.Domain.Mid)
        dist_a = _dist_point_curve(mid, curve_a)
        dist_b = _dist_point_curve(mid, curve_b)
        if dist_a is None or dist_b is None:
            continue
        if dist_a > tol and dist_b > tol:
            return curve
    return None


def _fillet_arc_between(curve_a, curve_b, radius, tol, label):
    point_a = _end_point(curve_a, _facing_end(curve_a, curve_b))
    point_b = _end_point(curve_b, _facing_end(curve_b, curve_a))
    try:
        result = rg.Curve.CreateFilletCurves(
            curve_a,
            point_a,
            curve_b,
            point_b,
            float(radius),
            False,
            True,
            True,
            tol,
            math.radians(FILLET_ANGLE_TOL_DEG),
        )
    except Exception as err:
        raise ValueError("{0}: {1}".format(label, err))
    arc = _pick_fillet_arc(_as_curve_list(result), curve_a, curve_b, tol)
    if arc is None:
        raise ValueError("{0}: radius {1} mm does not fit".format(label, radius))
    start_on_a = _dist_point_curve(arc.PointAtStart, curve_a)
    end_on_a = _dist_point_curve(arc.PointAtEnd, curve_a)
    if start_on_a is None or (end_on_a is not None and end_on_a < start_on_a):
        arc.Reverse()
    return arc, _xyz_of(arc.PointAtStart), _xyz_of(arc.PointAtEnd)


def _assemble(edges, fillets, tol):
    pieces = []
    for index in range(EDGE_COUNT):
        pieces.append(edges[index])
        if fillets[index] is not None:
            pieces.append(fillets[index])
    closed = _join_curves(pieces, tol)
    if not closed.IsClosed and not closed.MakeClosed(tol):
        raise ValueError("fillets do not close within {0} mm".format(tol))
    return closed


def _fillet_curved(curves, radii, tol):
    """Kinked or curved edges. Fillet at the facing ends, not at a mid-edge kink.

    ponytail: a kink that is not the facing end is left alone. Lines already
    took the infinite-line path. Upgrade path is the corner search in
    gh_close_four_curves.py, then fillet at that point.
    """
    frames = []
    fillets = []
    for index in range(EDGE_COUNT):
        nxt = (index + 1) % EDGE_COUNT
        label = _corner_label(index)
        radius = float(radii[index])
        if radius <= 0.0:
            point = _sharp_corner(curves[index], curves[nxt], tol, label)
            frames.append((point, point))
            fillets.append(None)
            continue
        arc, on_a, on_b = _fillet_arc_between(
            curves[index], curves[nxt], radius, tol, label
        )
        frames.append((on_a, on_b))
        fillets.append(arc)

    edges = []
    for index in range(EDGE_COUNT):
        prev = (index - 1) % EDGE_COUNT
        edges.append(
            _piece_between(
                curves[index],
                frames[prev][1],
                frames[index][0],
                tol,
                CRV_NAMES[index],
            )
        )
    closed = _assemble(edges, fillets, tol)
    return closed, edges, fillets


def _fillet_straight(curves, radii, tol):
    segments = [_curve_ends(curve) for curve in curves]
    edge_pairs, frames = fillet_four_lines(segments, radii, tol)
    edges = [_line_curve(pair[0], pair[1]) for pair in edge_pairs]
    fillets = []
    for index, frame in enumerate(frames):
        if frame["center"] is None:
            fillets.append(None)
            continue
        try:
            fillets.append(_arc_curve(frame))
        except ValueError as err:
            raise ValueError("{0}: {1}".format(_corner_label(index), err))
    closed = _assemble(edges, fillets, tol)
    return closed, edges, fillets


def fillet_four_curves(curves, radii, tol):
    """Closed outline, four edges, and four fillet arcs. radii follow the corners."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    if len(curves) != EDGE_COUNT:
        raise ValueError("need 4 curves, got {0}".format(len(curves)))
    if len(radii) != EDGE_COUNT:
        raise ValueError("need 4 radii, got {0}".format(len(radii)))
    for index, curve in enumerate(curves):
        if curve.IsClosed:
            raise ValueError(
                "{0} is closed; pass the four open edges".format(CRV_NAMES[index])
            )
    if all(_is_line(curve, tol) for curve in curves):
        return _fillet_straight(curves, radii, tol)
    return _fillet_curved(curves, radii, tol)


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global FILLET_MM, TOL_MM
    FILLET_MM = FILLET_MM * scale
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(crv1, crv2, crv3, crv4, rad1, rad2, rad3, rad4):
    _apply_document_mm_defaults()
    named = (
        (crv1, CRV_NAMES[0]),
        (crv2, CRV_NAMES[1]),
        (crv3, CRV_NAMES[2]),
        (crv4, CRV_NAMES[3]),
    )
    curves = []
    for value, name in named:
        curves.append(_as_one_curve(value, name))
    if any(curve is None for curve in curves):
        print("Name inputs: {0}".format(INPUT_NAMES))
        return None, None, None
    radii = (
        corner_radius(rad1, FILLET_MM),
        corner_radius(rad2, FILLET_MM),
        corner_radius(rad3, FILLET_MM),
        corner_radius(rad4, FILLET_MM),
    )
    return fillet_four_curves(curves, radii, TOL_MM)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _crv1 = crv1  # noqa: F821
        _crv2 = crv2  # noqa: F821
        _crv3 = crv3  # noqa: F821
        _crv4 = crv4  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(INPUT_NAMES))
        closed = None
        edges = None
        fillets = None
    else:
        # Radii are optional. A missing input is a sharp corner.
        try:
            _rad1 = rad1  # noqa: F821
        except NameError:
            _rad1 = None
        try:
            _rad2 = rad2  # noqa: F821
        except NameError:
            _rad2 = None
        try:
            _rad3 = rad3  # noqa: F821
        except NameError:
            _rad3 = None
        try:
            _rad4 = rad4  # noqa: F821
        except NameError:
            _rad4 = None
        closed, edges, fillets = _run_ghpython(
            _crv1, _crv2, _crv3, _crv4, _rad1, _rad2, _rad3, _rad4
        )
elif __name__ == "__main__":
    _self_check_fillet_four_corners()
    print("self-check passed")
