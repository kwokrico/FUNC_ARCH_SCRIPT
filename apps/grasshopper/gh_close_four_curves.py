# -*- coding: utf-8 -*-
"""Close four clockwise curves into one four-sided curve.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each curve is one edge, wired in clockwise order. Consecutive edges are
cut or stretched to their intersection. A kink in the middle of an edge
stays. Only the two ends are trimmed or extended.

Inputs (rename in the component; Type Hint / Access):
  crv1    Curve / Item  - first edge, clockwise
  crv2    Curve / Item  - second edge
  crv3    Curve / Item  - third edge
  crv4    Curve / Item  - fourth edge
  extend  float / Item  - farthest a kinked end tangent may reach
                          (default EXTEND_MM). Empty wire or 0 uses that
                          default. Straight edges ignore this and meet on
                          their infinite lines.

Outputs (rename in the component):
  closed  - one closed curve, edges in input order
  edges   - the four trimmed or extended edges, same order

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry as rg  # noqa: F401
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
EXTEND_MM = 1000000.0
TOL_MM = 0.01
# |sin(angle)|^2 below this treats two lines as parallel.
PARALLEL_SIN2 = 1e-16
CRV_NAMES = ("crv1", "crv2", "crv3", "crv4")
INPUT_NAMES = "crv1, crv2, crv3, crv4, extend"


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


def _dist2(a, b):
    delta = _sub(a, b)
    return _dot(delta, delta)


def _scale(vector, factor):
    return (vector[0] * factor, vector[1] * factor, vector[2] * factor)


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def extension_length(value, default_mm):
    """Straight stretch allowed on a kinked end. Empty or <= 0 uses default_mm.

    A Grasshopper float input with nothing wired arrives as 0.
    """
    if value is None or value == []:
        return default_mm
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return default_mm
        value = value[0]
        if value is None:
            return default_mm
    number = float(value)
    if number <= 0.0:
        return default_mm
    return number


def choose_corner(points, target):
    """Index of the candidate closest to target. Equal distance keeps the first."""
    if not points:
        raise ValueError("no intersection")
    best_index = 0
    best_distance = _dist2(points[0], target)
    for index in range(1, len(points)):
        distance = _dist2(points[index], target)
        if distance < best_distance:
            best_distance = distance
            best_index = index
    return best_index


def closest_end_midpoint(a0, a1, b0, b1):
    """Midpoint of the closest pair of endpoints."""
    pairs = ((a0, b0), (a0, b1), (a1, b0), (a1, b1))
    best = pairs[0]
    best_distance = _dist2(best[0], best[1])
    for pair in pairs[1:]:
        distance = _dist2(pair[0], pair[1])
        if distance < best_distance:
            best = pair
            best_distance = distance
    return (
        (best[0][0] + best[1][0]) * 0.5,
        (best[0][1] + best[1][1]) * 0.5,
        (best[0][2] + best[1][2]) * 0.5,
    )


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
    t or u outside [0, 1] means that segment must be extended. Inside means
    the corner lies on the segment (the extra length is trimmed).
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
    t = _dot(_cross(between, direction_b), crossed) / denom
    u = _dot(_cross(between, direction_a), crossed) / denom
    point_a = point_on_segment(a0, a1, t)
    point_b = point_on_segment(b0, b1, u)
    gap2 = _dist2(point_a, point_b)
    if gap2 > tol * tol:
        raise ValueError("do not meet (gap {0})".format(math.sqrt(gap2)))
    if gap2 == 0.0:
        return point_a, t, u
    return (
        (
            (point_a[0] + point_b[0]) * 0.5,
            (point_a[1] + point_b[1]) * 0.5,
            (point_a[2] + point_b[2]) * 0.5,
        ),
        t,
        u,
    )


def corners_from_segments(segments, tol):
    """Four segments in boundary order. Corner i meets segment i and segment i+1.

    Returns (corners, params). params[i] is (t on segment i, u on segment i+1).
    """
    count = len(segments)
    if count != EDGE_COUNT:
        raise ValueError("need 4 segments, got {0}".format(count))
    corners = []
    params = []
    for index in range(count):
        nxt = (index + 1) % count
        point, t_here, u_next = intersect_infinite_lines(
            segments[index][0],
            segments[index][1],
            segments[nxt][0],
            segments[nxt][1],
            tol,
        )
        corners.append(point)
        params.append((t_here, u_next))
    return corners, params


def edge_endpoints(corners):
    """Edge i runs from the previous corner to corners[i], in input order."""
    count = len(corners)
    return [(corners[(index - 1) % count], corners[index]) for index in range(count)]


def _unit(vector, tol):
    """Unit vector, or None when the vector is shorter than tol."""
    length = math.sqrt(_dot(vector, vector))
    if length <= tol:
        return None
    return _scale(vector, 1.0 / length)


def nearer_end(ends, other_ends):
    """0 or 1. The end in `ends` closest to any end in `other_ends`."""
    best_index = 0
    best_distance = None
    for index, origin in enumerate(ends):
        for other in other_ends:
            distance = _dist2(origin, other)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_index = index
    return best_index


def outward_distance(origin, outward_unit, point, tol):
    """Distance along the ray. Negative is behind the origin. None if off the ray."""
    along = _dot(_sub(point, origin), outward_unit)
    projected = _add(origin, _scale(outward_unit, along))
    if _dist2(projected, point) > tol * tol:
        return None
    return along


def _ray_result(along_values, extend_mm, tol, payload):
    """None if a ray would have to run backwards. ('far', d) past the cap."""
    if any(along < -tol for along in along_values):
        return None
    limited = [along for along in along_values if along > extend_mm]
    if limited:
        return ("far", min(limited))
    return payload


def ray_line_corner(origin, outward, line_a, line_b, tol, extend_mm):
    """Where one outward ray hits the infinite line through line_a, line_b.

    Returns ('ok', midpoint, on_ray, on_line, along) or ('far', distance) or None.
    `outward` is a unit vector. `along` is document units from `origin`.
    """
    far = _add(origin, outward)
    try:
        midpoint, along, line_t = intersect_infinite_lines(
            origin, far, line_a, line_b, tol
        )
    except ValueError as err:
        if "parallel" in str(err):
            return ("parallel",)
        return None
    on_ray = point_on_segment(origin, far, along)
    on_line = point_on_segment(line_a, line_b, line_t)
    return _ray_result(
        (along,),
        extend_mm,
        tol,
        ("ok", midpoint, on_ray, on_line, along),
    )


def ray_ray_corner(origin_a, outward_a, origin_b, outward_b, tol, extend_mm):
    """Where two outward rays meet. Same return shape as ray_line_corner.

    ('ok', midpoint, on_a, on_b, along_a, along_b).
    """
    far_a = _add(origin_a, outward_a)
    far_b = _add(origin_b, outward_b)
    try:
        midpoint, along_a, along_b = intersect_infinite_lines(
            origin_a, far_a, origin_b, far_b, tol
        )
    except ValueError as err:
        if "parallel" in str(err):
            return ("parallel",)
        return None
    on_a = point_on_segment(origin_a, far_a, along_a)
    on_b = point_on_segment(origin_b, far_b, along_b)
    return _ray_result(
        (along_a, along_b),
        extend_mm,
        tol,
        ("ok", midpoint, on_a, on_b, along_a, along_b),
    )


def _self_check_close_four_curves():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Short edges extend, long edges trim, order stays clockwise."""
    assert extension_length(None, EXTEND_MM) == EXTEND_MM
    assert extension_length([], EXTEND_MM) == EXTEND_MM
    assert extension_length(0, EXTEND_MM) == EXTEND_MM
    assert extension_length(0.0, EXTEND_MM) == EXTEND_MM
    assert extension_length(-5.0, EXTEND_MM) == EXTEND_MM
    assert extension_length(2500.0, EXTEND_MM) == 2500.0
    assert extension_length([2500.0], EXTEND_MM) == 2500.0

    # Right end of a short bottom edge is the one that faces a vertical edge.
    assert nearer_end(
        ((0.0, 0.0, 0.0), (0.7, 0.0, 0.0)),
        ((1.0, 1.0, 0.0), (1.0, -0.2, 0.0)),
    ) == 1
    assert abs(outward_distance((0.7, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.0, 0.0), TOL_MM) - 0.3) < 1e-12

    # Vertical segment stops at y=0.2. The bottom ray still meets its line at (1, 0).
    hit = ray_line_corner(
        (0.7, 0.0, 0.0), (1.0, 0.0, 0.0),
        (1.0, 0.2, 0.0), (1.0, 1.0, 0.0),
        TOL_MM, 1000.0,
    )
    assert hit[0] == "ok"
    assert _dist2(hit[1], (1.0, 0.0, 0.0)) < 1e-12
    assert abs(hit[4] - 0.3) < 1e-12

    hit = ray_ray_corner(
        (0.7, 0.0, 0.0), (1.0, 0.0, 0.0),
        (1.0, 0.4, 0.0), (0.0, -1.0, 0.0),
        TOL_MM, 1000.0,
    )
    assert hit[0] == "ok"
    assert _dist2(hit[2], (1.0, 0.0, 0.0)) < 1e-12
    assert _dist2(hit[3], (1.0, 0.0, 0.0)) < 1e-12

    assert ray_ray_corner(
        (0.7, 0.0, 0.0), (-1.0, 0.0, 0.0),
        (1.0, 0.4, 0.0), (0.0, -1.0, 0.0),
        TOL_MM, 1000.0,
    ) is None
    far = ray_ray_corner(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
        (5.0, 1.0, 0.0), (0.0, -1.0, 0.0),
        TOL_MM, 1.0,
    )
    assert far[0] == "far" and abs(far[1] - 5.0) < 1e-12
    assert ray_ray_corner(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0), (1.0, 0.0, 0.0),
        TOL_MM, 1000.0,
    )[0] == "parallel"

    assert choose_corner([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)], (1.0, 0.0, 0.0)) == 0
    assert choose_corner([(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (3.0, 4.0, 0.0)], (2.9, 4.1, 0.0)) == 2
    # Equal distance keeps the first candidate.
    assert choose_corner([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], (0.5, 0.0, 0.0)) == 0
    try:
        choose_corner([], (0.0, 0.0, 0.0))
    except ValueError:
        pass
    else:
        raise AssertionError("empty candidates should fail")

    mid = closest_end_midpoint(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.5, 1.0, 0.0), (1.5, 2.0, 0.0)
    )
    assert _dist2(mid, (1.25, 0.5, 0.0)) < 1e-12

    point, t_param, u_param = intersect_infinite_lines(
        (0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (3.0, 1.0, 0.0), (3.0, -1.0, 0.0), TOL_MM
    )
    assert _dist2(point, (3.0, 0.0, 0.0)) < 1e-12
    assert abs(t_param - 1.5) < 1e-12
    assert abs(u_param - 0.5) < 1e-12

    point, _t, _u = intersect_infinite_lines(
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 0.001), (0.0, 1.0, 0.001), TOL_MM
    )
    assert abs(point[2] - 0.0005) < 1e-9

    try:
        intersect_infinite_lines(
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (2.0, 1.0, 0.0), TOL_MM
        )
    except ValueError as err:
        assert "parallel" in str(err)
    else:
        raise AssertionError("parallel lines should fail")

    try:
        intersect_infinite_lines(
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 1.0), TOL_MM
        )
    except ValueError as err:
        assert "do not meet" in str(err)
    else:
        raise AssertionError("skew lines should fail")

    # Clockwise square. Top, bottom, and left are short. Right overshoots.
    segments = (
        ((0.2, 1.0, 0.0), (0.8, 1.0, 0.0)),
        ((1.0, 1.2, 0.0), (1.0, -0.2, 0.0)),
        ((0.7, 0.0, 0.0), (0.3, 0.0, 0.0)),
        ((0.0, 0.2, 0.0), (0.0, 0.8, 0.0)),
    )
    corners, params = corners_from_segments(segments, TOL_MM)
    expected = (
        (1.0, 1.0, 0.0),
        (1.0, 0.0, 0.0),
        (0.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
    )
    for corner, want in zip(corners, expected):
        assert _dist2(corner, want) < 1e-12

    # Top must extend past both of its ends. Right already covers both corners.
    assert params[3][1] < 0.0
    assert params[0][0] > 1.0
    assert 0.0 < params[0][1] < 1.0
    assert 0.0 < params[1][0] < 1.0
    assert params[1][1] < 0.0
    assert params[2][0] > 1.0

    ends = edge_endpoints(corners)
    assert _dist2(ends[0][0], (0.0, 1.0, 0.0)) < 1e-12
    assert _dist2(ends[0][1], (1.0, 1.0, 0.0)) < 1e-12
    assert _dist2(ends[1][0], (1.0, 1.0, 0.0)) < 1e-12
    assert _dist2(ends[1][1], (1.0, 0.0, 0.0)) < 1e-12
    assert _dist2(ends[2][1], (0.0, 0.0, 0.0)) < 1e-12
    assert _dist2(ends[3][1], (0.0, 1.0, 0.0)) < 1e-12
    for index in range(EDGE_COUNT):
        nxt = (index + 1) % EDGE_COUNT
        assert _dist2(ends[index][1], ends[nxt][0]) < 1e-12

    area = 0.0
    ring = [start for start, _end in ends]
    for index in range(EDGE_COUNT):
        nxt = (index + 1) % EDGE_COUNT
        area += ring[index][0] * ring[nxt][1] - ring[nxt][0] * ring[index][1]
    area *= 0.5
    assert abs(area + 1.0) < 1e-9

    flipped = tuple((seg[1], seg[0]) for seg in segments)
    flipped_corners, _flipped_params = corners_from_segments(flipped, TOL_MM)
    for corner, other in zip(corners, flipped_corners):
        assert _dist2(corner, other) < 1e-12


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
                    name, INPUT_NAMES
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


def _line_curve(p0, p1):
    return rg.LineCurve(_to_point3d(p0), _to_point3d(p1))


def _xyz_of(point):
    return (point.X, point.Y, point.Z)


def _midpoint(a, b):
    return (
        (a[0] + b[0]) * 0.5,
        (a[1] + b[1]) * 0.5,
        (a[2] + b[2]) * 0.5,
    )


def _point_events(curve_a, curve_b, tol):
    """Point hits as (point_a, point_b, param_a, param_b), plus an overlap flag."""
    events = rg.Intersect.Intersection.CurveCurve(curve_a, curve_b, tol, tol)
    found = []
    saw_overlap = False
    if events is None:
        return found, saw_overlap
    for index in range(events.Count):
        event = events[index]
        if event.IsOverlap:
            saw_overlap = True
            continue
        found.append(
            (
                _xyz_of(event.PointA),
                _xyz_of(event.PointB),
                event.ParameterA,
                event.ParameterB,
            )
        )
    return found, saw_overlap


def _closest_target(curve_a, curve_b):
    """Point the wanted corner should sit near."""
    try:
        result = curve_a.ClosestPoints(curve_b)
    except TypeError:
        result = None
    if isinstance(result, tuple) and len(result) >= 3 and result[0]:
        on_a = result[1]
        on_b = result[2]
        return (
            (on_a.X + on_b.X) * 0.5,
            (on_a.Y + on_b.Y) * 0.5,
            (on_a.Z + on_b.Z) * 0.5,
        )
    a0, a1 = _curve_ends(curve_a)
    b0, b1 = _curve_ends(curve_b)
    return closest_end_midpoint(a0, a1, b0, b1)


def _outward_of(curve, at_start, tol):
    """Unit vector pointing out of this end, back along the end tangent."""
    if at_start:
        vector = curve.TangentAtStart
        raw = (-vector.X, -vector.Y, -vector.Z)
    else:
        vector = curve.TangentAtEnd
        raw = (vector.X, vector.Y, vector.Z)
    unit = _unit(raw, tol)
    if unit is not None:
        return unit
    t0 = curve.Domain.T0
    t1 = curve.Domain.T1
    step = (t1 - t0) * 0.01
    if step == 0.0:
        return None
    if at_start:
        head = curve.PointAt(t0)
        tail = curve.PointAt(t0 + step)
    else:
        head = curve.PointAt(t1)
        tail = curve.PointAt(t1 - step)
    raw = (head.X - tail.X, head.Y - tail.Y, head.Z - tail.Z)
    return _unit(raw, tol)


def _outward_rays(curve, tol):
    """(origin, unit outward) for the start and the end. None if that end has no tangent."""
    ends = _curve_ends(curve)
    rays = []
    for end_index, at_start in ((0, True), (1, False)):
        outward = _outward_of(curve, at_start, tol)
        if outward is None:
            rays.append(None)
        else:
            rays.append((ends[end_index], outward))
    return rays


def _end_tag(along, end_index, tol):
    """None when the hit is already on the curve end. Otherwise which end to extend."""
    if along <= tol:
        return None
    return end_index


def _remember(rejected, result):
    """Track a ray miss. An ok result is not a miss."""
    if result is None:
        return False
    kind = result[0]
    if kind == "far":
        if rejected["far"] is None or result[1] < rejected["far"]:
            rejected["far"] = result[1]
        return False
    if kind == "parallel":
        rejected["parallel"] = True
        return False
    return kind == "ok"


def _ray_curve_hits(curve, origin, outward, tol, extend_mm):
    """Points where the end-tangent line hits curve, as (point, along)."""
    far = _add(origin, outward)
    line = rg.Line(_to_point3d(origin), _to_point3d(far))
    events = rg.Intersect.Intersection.CurveLine(curve, line, tol, tol)
    hits = []
    far = None
    if events is None:
        return hits, far
    for index in range(events.Count):
        event = events[index]
        if event.IsOverlap:
            continue
        point = _xyz_of(event.PointA)
        along = outward_distance(origin, outward, point, tol)
        if along is None:
            other = _xyz_of(event.PointB)
            along = outward_distance(origin, outward, other, tol)
            if along is None:
                continue
            point = other
        if along < -tol:
            continue
        if along > extend_mm:
            if far is None or along < far:
                far = along
            continue
        hits.append((point, along))
    return hits, far


def _raise_no_corner(label, rejected, saw_overlap):
    if saw_overlap and rejected["far"] is None:
        raise ValueError("{0} overlap; need a point corner".format(label))
    if rejected["far"] is not None:
        raise ValueError(
            "{0} meet {1} mm past an end. Increase extend.".format(label, rejected["far"])
        )
    if rejected["parallel"]:
        raise ValueError("{0} end tangents are parallel and do not meet.".format(label))
    raise ValueError(
        "{0} do not meet. Check clockwise order and that these ends face each other.".format(
            label
        )
    )


def _corner_of_pair(prepared, index, nxt, extend_mm, tol):
    """Corner where edge index meets the next edge.

    Straight pair: infinite lines. Any kinked edge: its end tangents, not a
    finite Curve.Extend. Return (midpoint, on_first, on_second, end_first, end_second).
    end_* is 0 or 1 when that curve must grow from that end, else None.

    ponytail: a kinked end is its end tangent, capped by extend_mm. A kink
    that does not point at the next edge still misses.
    """
    label = "{0} and {1}".format(CRV_NAMES[index], CRV_NAMES[nxt])
    first = prepared[index]
    second = prepared[nxt]
    if first["line"] and second["line"]:
        try:
            point, _t, _u = intersect_infinite_lines(
                first["ends"][0],
                first["ends"][1],
                second["ends"][0],
                second["ends"][1],
                tol,
            )
        except ValueError as err:
            raise ValueError("{0}: {1}".format(label, err))
        return (point, point, point, None, None)

    found = []
    rejected = {"far": None, "parallel": False}
    body, saw_overlap = _point_events(first["curve"], second["curve"], tol)
    for on_first, on_second, _param_a, _param_b in body:
        found.append((_midpoint(on_first, on_second), on_first, on_second, None, None))

    rays_first = None if first["line"] else _outward_rays(first["curve"], tol)
    rays_second = None if second["line"] else _outward_rays(second["curve"], tol)

    if first["line"]:
        for end_index, ray in enumerate(rays_second):
            if ray is None:
                continue
            result = ray_line_corner(
                ray[0], ray[1], first["ends"][0], first["ends"][1], tol, extend_mm
            )
            if _remember(rejected, result):
                _mid, on_ray, on_line, along = result[1], result[2], result[3], result[4]
                found.append(
                    (_mid, on_line, on_ray, None, _end_tag(along, end_index, tol))
                )
    elif second["line"]:
        for end_index, ray in enumerate(rays_first):
            if ray is None:
                continue
            result = ray_line_corner(
                ray[0], ray[1], second["ends"][0], second["ends"][1], tol, extend_mm
            )
            if _remember(rejected, result):
                _mid, on_ray, on_line, along = result[1], result[2], result[3], result[4]
                found.append(
                    (_mid, on_ray, on_line, _end_tag(along, end_index, tol), None)
                )
    else:
        for index_a, ray_a in enumerate(rays_first):
            if ray_a is None:
                continue
            for index_b, ray_b in enumerate(rays_second):
                if ray_b is None:
                    continue
                result = ray_ray_corner(
                    ray_a[0], ray_a[1], ray_b[0], ray_b[1], tol, extend_mm
                )
                if _remember(rejected, result):
                    found.append(
                        (
                            result[1],
                            result[2],
                            result[3],
                            _end_tag(result[4], index_a, tol),
                            _end_tag(result[5], index_b, tol),
                        )
                    )
            hits, far = _ray_curve_hits(
                second["curve"], ray_a[0], ray_a[1], tol, extend_mm
            )
            if far is not None and (rejected["far"] is None or far < rejected["far"]):
                rejected["far"] = far
            for point, along in hits:
                found.append(
                    (point, point, point, _end_tag(along, index_a, tol), None)
                )
        for index_b, ray_b in enumerate(rays_second):
            if ray_b is None:
                continue
            hits, far = _ray_curve_hits(
                first["curve"], ray_b[0], ray_b[1], tol, extend_mm
            )
            if far is not None and (rejected["far"] is None or far < rejected["far"]):
                rejected["far"] = far
            for point, along in hits:
                found.append(
                    (point, point, point, None, _end_tag(along, index_b, tol))
                )

    if not found:
        _raise_no_corner(label, rejected, saw_overlap)
    target = _closest_target(first["curve"], second["curve"])
    pick = choose_corner([item[0] for item in found], target)
    return found[pick]


def _orient_to_corners(piece, start_pt, end_pt, tol, name):
    start = _to_point3d(start_pt)
    end = _to_point3d(end_pt)

    def _matches(curve):
        return (
            curve.PointAtStart.DistanceTo(start) <= tol
            and curve.PointAtEnd.DistanceTo(end) <= tol
        )

    if not _matches(piece):
        piece.Reverse()
    if not _matches(piece):
        raise ValueError("{0} trim does not end on the corners".format(name))
    return piece


def _trim_between(extended, t_start, t_end, start_pt, end_pt, tol, name):
    """Subcurve from the previous corner to the next, in input order."""
    if t_start is None or t_end is None:
        raise ValueError("{0} is missing a corner parameter".format(name))
    t0 = t_start
    t1 = t_end
    if t0 > t1:
        t0, t1 = t1, t0
    if t0 == t1:
        raise ValueError("{0} is zero length after trim".format(name))
    piece = extended.Trim(t0, t1)
    if piece is None:
        piece = extended.Trim(rg.Interval(t0, t1))
    if piece is None:
        raise ValueError("{0} could not be trimmed".format(name))
    return _orient_to_corners(piece, start_pt, end_pt, tol, name)


def _polyline_closed(corner_points):
    ring = [start for start, _end in edge_endpoints(corner_points)]
    polyline = rg.Polyline()
    for point in ring:
        polyline.Add(_to_point3d(point))
    polyline.Add(_to_point3d(ring[0]))
    if not polyline.IsClosed:
        raise ValueError("corners do not form a closed polygon")
    return rg.PolylineCurve(polyline)


def _as_curve_list(joined):
    if joined is None:
        return []
    return [curve for curve in joined if curve is not None]


def _join_open(pieces, tol):
    """One open curve from pieces that already meet end to end."""
    try:
        joined = rg.Curve.JoinCurves(pieces, tol, True)
    except TypeError:
        from System.Collections.Generic import List  # IronPython only
        net_curves = List[rg.Curve]()
        for piece in pieces:
            net_curves.Add(piece)
        joined = rg.Curve.JoinCurves(net_curves, tol, True)
    curves = _as_curve_list(joined)
    if len(curves) != 1:
        raise ValueError("could not extend the edge")
    return curves[0]


def _extend_open_end(curve, at_start, point, tol):
    """Add a straight line from this end to point. The input curve is not modified."""
    tip = _to_point3d(point)
    anchor = curve.PointAtStart if at_start else curve.PointAtEnd
    if anchor.DistanceTo(tip) <= tol:
        return curve
    if at_start:
        pieces = [rg.LineCurve(tip, anchor), curve]
    else:
        pieces = [curve, rg.LineCurve(anchor, tip)]
    return _join_open(pieces, tol)


def _closest_param(curve, point, tol):
    result = curve.ClosestPoint(_to_point3d(point))
    if not isinstance(result, tuple) or len(result) < 2 or not result[0]:
        return None
    parameter = result[1]
    if curve.PointAt(parameter).DistanceTo(_to_point3d(point)) > tol:
        return None
    return parameter


def _kinked_edge(curve, start_pt, start_end, end_pt, end_end, tol, name):
    """Trim or extend so the edge runs from start_pt to end_pt. Kinks in the body stay.

    start_end and end_end are 0 or 1 when that corner lies on the outward
    tangent of the curve's start or end. None means the corner is already on the curve.
    """
    if start_end is not None and start_end == end_end:
        raise ValueError("{0} corners fall on the same end".format(name))
    work = curve.DuplicateCurve()
    if work is None:
        raise ValueError("{0} could not be duplicated".format(name))
    if start_end is not None:
        work = _extend_open_end(work, start_end == 0, start_pt, tol)
    if end_end is not None:
        work = _extend_open_end(work, end_end == 0, end_pt, tol)
    t_start = _closest_param(work, start_pt, tol)
    t_end = _closest_param(work, end_pt, tol)
    if t_start is None or t_end is None:
        raise ValueError("{0} could not reach both corners".format(name))
    return _trim_between(work, t_start, t_end, start_pt, end_pt, tol, name)


def _join_edges(edges, tol):
    """One closed curve. Join tolerance is tol, so trimmed ends may be tol apart."""
    copies = [edge.DuplicateCurve() for edge in edges]
    try:
        joined = rg.Curve.JoinCurves(copies, tol, True)
    except TypeError:
        from System.Collections.Generic import List  # IronPython only
        net_curves = List[rg.Curve]()
        for edge in copies:
            net_curves.Add(edge)
        joined = rg.Curve.JoinCurves(net_curves, tol, True)
    curves = _as_curve_list(joined)
    if len(curves) != 1:
        raise ValueError("edges do not close within {0} mm".format(tol))
    closed = curves[0]
    if not closed.IsClosed and not closed.MakeClosed(tol):
        raise ValueError("edges do not close within {0} mm".format(tol))
    return closed


def close_four_curves(curves, extend_mm, tol):
    """Closed curve plus the four edges. curves is clockwise, length 4."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    if len(curves) != EDGE_COUNT:
        raise ValueError("need 4 curves, got {0}".format(len(curves)))

    prepared = []
    for index, curve in enumerate(curves):
        if curve.IsClosed:
            raise ValueError(
                "{0} is closed; pass the four open edges".format(CRV_NAMES[index])
            )
        start, end = _curve_ends(curve)
        prepared.append(
            {
                "curve": curve,
                "line": bool(curve.IsLinear(tol)),
                "ends": (start, end),
            }
        )

    raw_corners = []
    for index in range(EDGE_COUNT):
        nxt = (index + 1) % EDGE_COUNT
        raw_corners.append(_corner_of_pair(prepared, index, nxt, extend_mm, tol))

    corner_points = [item[0] for item in raw_corners]
    ends = edge_endpoints(corner_points)
    for index in range(EDGE_COUNT):
        if _dist2(ends[index][0], ends[index][1]) <= tol * tol:
            raise ValueError("{0} is zero length after trim".format(CRV_NAMES[index]))

    edges = []
    all_linear = True
    for index in range(EDGE_COUNT):
        start_pt, end_pt = ends[index]
        if prepared[index]["line"]:
            edges.append(_line_curve(start_pt, end_pt))
            continue
        all_linear = False
        prev = (index - 1) % EDGE_COUNT
        # Previous corner's second curve is this edge. This corner's first curve is too.
        edges.append(
            _kinked_edge(
                prepared[index]["curve"],
                raw_corners[prev][2],
                raw_corners[prev][4],
                raw_corners[index][1],
                raw_corners[index][3],
                tol,
                CRV_NAMES[index],
            )
        )

    if all_linear:
        closed = _polyline_closed(corner_points)
    else:
        closed = _join_edges(edges, tol)
    return closed, edges


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global EXTEND_MM, TOL_MM
    EXTEND_MM = EXTEND_MM * scale
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(crv1, crv2, crv3, crv4, extend):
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
        return None, None
    return close_four_curves(curves, extension_length(extend, EXTEND_MM), TOL_MM)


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
    else:
        # extend is optional. A component that only has the four curves still runs.
        try:
            _extend = extend  # noqa: F821
        except NameError:
            _extend = None
        closed, edges = _run_ghpython(_crv1, _crv2, _crv3, _crv4, _extend)
elif __name__ == "__main__":
    _self_check_close_four_curves()
    print("self-check passed")
