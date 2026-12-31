# -*- coding: utf-8 -*-
"""Fillet each corner of a polygon with its own radius.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The first radius is the curve start corner. The list then follows the curve
direction. One value is used on every corner. A shorter list repeats. A
longer list uses the first radii and ignores the rest. 0, or a negative
number, leaves that corner sharp.

Each fillet is a circular arc in the smaller angle between the two edges.
A convex corner is cut back. A reflex corner rounds the notch. If two
fillets do not fit on the edge between them, both radii are scaled down by
the same factor until the tangent points meet.

Inputs (rename in the component; Type Hint / Access):
  curve   Curve / Item  - closed polygon (a polyline)
  radii   float / List  - fillet radius at each corner, document units
                          (default DEFAULT_RADIUS_MM)

Outputs (rename in the component):
  fillet      - polygon with one circular fillet per rounded corner
  radii_used  - radius actually used at each corner, same order as radii

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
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


DEFAULT_RADIUS_MM = 1000.0
JOIN_TOL_MM = 0.001
MIN_TANGENT_MM = 0.001
TANGENT_OVERFLOW_MM = 0.000001
STRAIGHT_ANGLE_DEG = 0.1
_INPUT_NAMES = "curve, radii"


def _xyz(point):
    """(x, y, z) floats. A 2D point gets z = 0."""
    if hasattr(point, "X"):
        z_value = point.Z if hasattr(point, "Z") else 0.0
        return (float(point.X), float(point.Y), float(z_value))
    if len(point) == 2:
        return (float(point[0]), float(point[1]), 0.0)
    return (float(point[0]), float(point[1]), float(point[2]))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(vector, scale):
    return (vector[0] * scale, vector[1] * scale, vector[2] * scale)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _length(vector):
    return math.sqrt(_dot(vector, vector))


def _dist(a, b):
    return _length(_sub(a, b))


def _unit(vector):
    """Unit vector, or None when the vector has no length."""
    span = _length(vector)
    if span <= 0.0:
        return None
    return _mul(vector, 1.0 / span)


def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def _near(a, b, tol):
    return _dist(a, b) <= tol


def _flatten_numbers(value):
    """Flat list of floats, or None when the wire is empty."""
    if value is None:
        return None
    if hasattr(value, "Branches"):
        numbers = []
        for branch in value.Branches:
            for item in branch:
                if item is None:
                    continue
                numbers.append(_as_float(item))
        if not numbers:
            return None
        return numbers
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return None
        numbers = []
        for item in value:
            flat = _flatten_numbers(item)
            if flat is None:
                continue
            numbers.extend(flat)
        if not numbers:
            return None
        return numbers
    return [_as_float(value)]


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("radii must be numbers, got {0}".format(value))


def align_radii(radii, count, default_mm):
    """One radius per corner.

    None or [] uses default_mm on every corner. One value is repeated.
    A shorter list cycles. A longer list keeps the first `count` values.
    Negative radii become 0 (sharp corner).
    """
    if count < 0:
        raise ValueError("count must be >= 0, got {0}".format(count))
    values = _flatten_numbers(radii)
    if values is None:
        return [float(default_mm)] * count
    clean = []
    for value in values:
        number = float(value)
        if number < 0.0:
            number = 0.0
        clean.append(number)
    if len(clean) == 1:
        return clean * count
    return [clean[i % len(clean)] for i in range(count)]


def _ring(points, closed, tol):
    """Drop a repeated closing point and consecutive duplicates.

    Returns (points, closed). A first point that matches the last point
    marks the ring closed.
    """
    pts = [_xyz(point) for point in points]
    if len(pts) >= 2 and _dist(pts[0], pts[-1]) <= tol:
        pts = pts[:-1]
        closed = True
    if not pts:
        return [], closed
    cleaned = [pts[0]]
    for point in pts[1:]:
        if _dist(cleaned[-1], point) > tol:
            cleaned.append(point)
    if closed and len(cleaned) >= 2 and _dist(cleaned[0], cleaned[-1]) <= tol:
        cleaned.pop()
    return cleaned, closed


def _corner_frame(points, index, closed):
    """Unit directions from the corner along each edge, and the angle between them.

    The angle is the smaller one, in radians, from 0 to pi.
    """
    count = len(points)
    if not closed and (index <= 0 or index >= count - 1):
        return None
    if closed:
        prev_pt = points[(index - 1) % count]
        next_pt = points[(index + 1) % count]
    else:
        prev_pt = points[index - 1]
        next_pt = points[index + 1]
    back = _unit(_sub(prev_pt, points[index]))
    forward = _unit(_sub(next_pt, points[index]))
    if back is None or forward is None:
        return None
    cosine = _clamp(_dot(back, forward), -1.0, 1.0)
    theta = math.acos(cosine)
    return back, forward, theta


def _tangent_length(radius, theta, straight_rad):
    """Distance from the corner to each tangent point.

    t = radius / tan(theta / 2), where theta is the smaller edge angle.
    A straight or hairpin corner returns 0.
    """
    if radius <= 0.0:
        return 0.0
    if theta <= straight_rad or theta >= math.pi - straight_rad:
        return 0.0
    half = theta * 0.5
    tan_half = math.tan(half)
    if tan_half <= 0.0:
        return 0.0
    return radius / tan_half


def _edge_lengths(points, closed):
    count = len(points)
    edge_count = count if closed else count - 1
    lengths = []
    for index in range(edge_count):
        nxt = (index + 1) % count
        lengths.append(_dist(points[index], points[nxt]))
    return lengths


def _fit_tangents(tangent, edge_lengths):
    """Scale tangent lengths so each edge can hold both of its fillets.

    Both corners on an edge that is too short share one scale factor.
    A corner limited by either neighbouring edge keeps the smaller scale.
    """
    count = len(tangent)
    closed = len(edge_lengths) == count
    scale = [1.0] * count
    edge_count = count if closed else count - 1
    for index in range(edge_count):
        nxt = (index + 1) % count
        need = tangent[index] + tangent[nxt]
        avail = edge_lengths[index]
        if avail <= 0.0:
            scale[index] = 0.0
            scale[nxt] = 0.0
            continue
        if need > avail:
            factor = avail / need
            if factor < scale[index]:
                scale[index] = factor
            if factor < scale[nxt]:
                scale[nxt] = factor
    return [tangent[index] * scale[index] for index in range(count)]


def _trim_overflow(fitted, edge_lengths, overflow_mm):
    """Pull a float-error overlap back onto the edge."""
    count = len(fitted)
    closed = len(edge_lengths) == count
    edge_count = count if closed else count - 1
    for index in range(edge_count):
        nxt = (index + 1) % count
        extra = fitted[index] + fitted[nxt] - edge_lengths[index]
        if extra <= overflow_mm:
            continue
        if fitted[index] >= fitted[nxt]:
            fitted[index] = max(0.0, fitted[index] - extra)
        else:
            fitted[nxt] = max(0.0, fitted[nxt] - extra)
    return fitted


def _fillet_at_corner(vertex, back, forward, theta, tangent):
    """Arc data for one corner, or None when the tangent length is 0.

    The centre sits on the bisector of the smaller angle. The arc midpoint
    is the point on that circle closest to the original corner.
    """
    if tangent <= 0.0:
        return None
    half = theta * 0.5
    tan_half = math.tan(half)
    sin_half = math.sin(half)
    if tan_half <= 0.0 or sin_half <= 0.0:
        return None
    radius = tangent * tan_half
    if radius <= 0.0:
        return None
    bisector = _unit(_add(back, forward))
    if bisector is None:
        return None
    centre = _add(vertex, _mul(bisector, radius / sin_half))
    toward_corner = _unit(_sub(vertex, centre))
    if toward_corner is None:
        return None
    return {
        "radius": radius,
        "t0": _add(vertex, _mul(back, tangent)),
        "t1": _add(vertex, _mul(forward, tangent)),
        "mid": _add(centre, _mul(toward_corner, radius)),
    }


def _segments(points, fillets, closed, tol):
    """Lines and arcs in curve order.

    Each item is ("line", start, end) or ("arc", start, mid, end).
    A line shorter than tol is omitted, so two fillets may meet directly.
    """
    count = len(points)
    segments = []
    edge_count = count if closed else count - 1
    for index in range(edge_count):
        nxt = (index + 1) % count
        start = points[index] if fillets[index] is None else fillets[index]["t1"]
        end = points[nxt] if fillets[nxt] is None else fillets[nxt]["t0"]
        if _dist(start, end) > tol:
            segments.append(("line", start, end))
        fillet = fillets[nxt]
        if fillet is not None:
            segments.append(("arc", fillet["t0"], fillet["mid"], fillet["t1"]))
    return segments


def fillet_polygon(
    points,
    radii,
    closed,
    default_radius_mm,
    join_tol_mm,
    min_tangent_mm,
    straight_angle_deg,
):
    """Fillet a polyline. Returns (segments, radii_used, radii_asked).

    `closed` is True for a polygon. An open curve fillets interior corners
    only. radii_used is the radius after the edge-fit scale. radii_asked is
    the aligned request, before that scale.
    """
    ring, is_closed = _ring(points, bool(closed), join_tol_mm)
    if is_closed and len(ring) < 3:
        raise ValueError(
            "polygon needs at least 3 corners, got {0}".format(len(ring))
        )
    if not is_closed and len(ring) < 2:
        raise ValueError(
            "curve needs at least 2 points, got {0}".format(len(ring))
        )
    straight_rad = float(straight_angle_deg) * math.pi / 180.0
    asked = align_radii(radii, len(ring), default_radius_mm)
    frames = []
    raw_tangent = []
    for index in range(len(ring)):
        frame = _corner_frame(ring, index, is_closed)
        frames.append(frame)
        if frame is None:
            raw_tangent.append(0.0)
            continue
        _back, _forward, theta = frame
        raw_tangent.append(_tangent_length(asked[index], theta, straight_rad))
    fitted = _fit_tangents(raw_tangent, _edge_lengths(ring, is_closed))
    fitted = _trim_overflow(fitted, _edge_lengths(ring, is_closed), TANGENT_OVERFLOW_MM)
    fillets = []
    radii_used = []
    for index, frame in enumerate(frames):
        tangent = fitted[index]
        if frame is None or tangent < min_tangent_mm:
            fillets.append(None)
            radii_used.append(0.0)
            continue
        back, forward, theta = frame
        fillet = _fillet_at_corner(ring[index], back, forward, theta, tangent)
        fillets.append(fillet)
        if fillet is None:
            radii_used.append(0.0)
        else:
            radii_used.append(fillet["radius"])
    segments = _segments(ring, fillets, is_closed, join_tol_mm)
    return segments, radii_used, asked


def _point3d(xyz):
    return Rhino.Geometry.Point3d(xyz[0], xyz[1], xyz[2])


def _points_from_curve(curve):
    """Polyline corners and a closed flag. Raises if the curve is not a polygon."""
    if isinstance(curve, (list, tuple)):
        if len(curve) == 0:
            return None, False
        curve = curve[0]
    if curve is None:
        return None, False
    if hasattr(curve, "TryGetPolyline"):
        success, polyline = curve.TryGetPolyline()
        if not success:
            raise ValueError(
                "curve must be a polygon (polyline). "
                "A smooth curve has no corners to fillet."
            )
        pts = [_xyz(polyline[index]) for index in range(polyline.Count)]
        is_closed = bool(curve.IsClosed) or bool(polyline.IsClosed)
        return pts, is_closed
    if hasattr(curve, "Count") and hasattr(curve, "IsClosed"):
        pts = [_xyz(curve[index]) for index in range(curve.Count)]
        return pts, bool(curve.IsClosed)
    raise ValueError("curve must be a polygon (polyline)")


def _rhino_curves(segments):
    curves = []
    for segment in segments:
        kind = segment[0]
        if kind == "line":
            curves.append(Rhino.Geometry.LineCurve(
                _point3d(segment[1]), _point3d(segment[2]),
            ))
            continue
        if kind == "arc":
            arc = Rhino.Geometry.Arc(
                _point3d(segment[1]),
                _point3d(segment[2]),
                _point3d(segment[3]),
            )
            if not arc.IsValid:
                raise ValueError("fillet arc is invalid")
            curves.append(Rhino.Geometry.ArcCurve(arc))
            continue
        raise ValueError("unknown segment {0}".format(kind))
    return curves


def _as_curve_list(joined):
    if joined is None:
        return []
    if hasattr(joined, "Count") and not isinstance(joined, (str, list, tuple)):
        return [joined[index] for index in range(joined.Count)]
    return list(joined)


def _join_curves(curves, tol, closed):
    """One curve when the pieces meet. A list if a gap remains."""
    if len(curves) == 0:
        return None
    if len(curves) == 1:
        curve = curves[0]
    else:
        pieces = _as_curve_list(Rhino.Geometry.Curve.JoinCurves(curves, tol))
        if len(pieces) == 0:
            return curves
        if len(pieces) != 1:
            return pieces
        curve = pieces[0]
    if closed and hasattr(curve, "IsClosed") and not curve.IsClosed:
        curve.MakeClosed(tol)
    return curve


def _print_reduced(asked, used, tol):
    reduced = 0
    for requested, actual in zip(asked, used):
        if requested > actual + tol:
            reduced += 1
    if reduced:
        print(
            "{0} corner radii were reduced to fit the edge lengths. See radii_used.".format(
                reduced
            )
        )


def _print_radius_count(radii, corner_count):
    values = _flatten_numbers(radii)
    if values is None or len(values) == 1 or len(values) == corner_count:
        return
    print(
        "radii count is {0} and corner count is {1}. Radii repeat from the start of the list.".format(
            len(values), corner_count
        )
    )


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM
    DEFAULT_RADIUS_MM = DEFAULT_RADIUS_MM * scale
    JOIN_TOL_MM = JOIN_TOL_MM * scale
    MIN_TANGENT_MM = MIN_TANGENT_MM * scale
    return scale


def _run_ghpython(curve, radii):
    _apply_document_mm_defaults()
    if curve is None or curve == []:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None, None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    if radii is None or radii == []:
        print("radii is empty; every corner uses {0}".format(DEFAULT_RADIUS_MM))
    points, closed = _points_from_curve(curve)
    if not points:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None, None
    _print_radius_count(radii, len(_ring(points, closed, JOIN_TOL_MM)[0]))
    segments, used, asked = fillet_polygon(
        points,
        radii,
        closed,
        DEFAULT_RADIUS_MM,
        JOIN_TOL_MM,
        MIN_TANGENT_MM,
        STRAIGHT_ANGLE_DEG,
    )
    _print_reduced(asked, used, JOIN_TOL_MM)
    if not segments:
        return None, used
    return _join_curves(_rhino_curves(segments), JOIN_TOL_MM, closed), used


def _self_check_fillet_polygon():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Square, triangle, reflex notch, and list-length rules. No Rhino calls."""
    tol = 1e-6
    square = [
        (0.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (10.0, 10.0, 0.0),
        (0.0, 10.0, 0.0),
    ]
    segments, used, asked = fillet_polygon(
        square, [1.0, 1.0, 1.0, 1.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert asked == [1.0, 1.0, 1.0, 1.0]
    assert len(used) == 4
    for radius in used:
        assert abs(radius - 1.0) < tol
    assert len(segments) == 8
    assert segments[0][0] == "line"
    assert _near(segments[0][1], (1.0, 0.0, 0.0), tol)
    assert _near(segments[0][2], (9.0, 0.0, 0.0), tol)
    arc = segments[-1]
    assert arc[0] == "arc"
    assert _near(arc[1], (0.0, 1.0, 0.0), tol)
    assert _near(arc[3], (1.0, 0.0, 0.0), tol)
    mid = (1.0 - math.sqrt(2.0) / 2.0, 1.0 - math.sqrt(2.0) / 2.0, 0.0)
    assert _near(arc[2], mid, tol)

    # Radius 100 on a side-10 square meets at the edge midpoints: radius 5.
    segments, used, _asked = fillet_polygon(
        square, [100.0, 100.0, 100.0, 100.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert len(segments) == 4
    assert all(segment[0] == "arc" for segment in segments)
    centre = (5.0, 5.0, 0.0)
    for radius in used:
        assert abs(radius - 5.0) < tol
    for segment in segments:
        for point in segment[1:]:
            assert abs(_dist(point, centre) - 5.0) < tol

    # One huge corner consumes both adjacent edges and becomes radius 10.
    _segments, used, _asked = fillet_polygon(
        square, [100.0, 0.0, 0.0, 0.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert abs(used[0] - 10.0) < tol
    assert used[1:] == [0.0, 0.0, 0.0]

    _segments, used, _asked = fillet_polygon(
        square, [0.0, 0.0, 0.0, 0.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert used == [0.0, 0.0, 0.0, 0.0]
    assert len(_segments) == 4
    assert all(segment[0] == "line" for segment in _segments)

    _segments, used, asked = fillet_polygon(
        square, None, True,
        2.0, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert asked == [2.0, 2.0, 2.0, 2.0]
    assert all(abs(radius - 2.0) < tol for radius in used)

    _segments, used, asked = fillet_polygon(
        square, [1.0, 2.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert asked == [1.0, 2.0, 1.0, 2.0]
    assert all(abs(actual - requested) < tol for actual, requested in zip(used, asked))

    _segments, used, asked = fillet_polygon(
        square, [-5.0, 1.0, 1.0, 1.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert asked[0] == 0.0
    assert used[0] == 0.0
    assert abs(used[1] - 1.0) < tol

    # Repeated closing point is the same polygon.
    _segments, used, _asked = fillet_polygon(
        square + [square[0]], [1.0, 1.0, 1.0, 1.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert len(used) == 4
    assert all(abs(radius - 1.0) < tol for radius in used)

    # Equilateral triangle, 60 degrees, radius 1. Tangent length is sqrt(3).
    height = 5.0 * math.sqrt(3.0)
    triangle = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (5.0, height, 0.0)]
    segments, used, _asked = fillet_polygon(
        triangle, [1.0, 1.0, 1.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert all(abs(radius - 1.0) < tol for radius in used)
    assert len(segments) == 6
    root3 = math.sqrt(3.0)
    corner_arc = segments[-1]
    assert corner_arc[0] == "arc"
    assert _near(corner_arc[1], (root3 / 2.0, 1.5, 0.0), tol)
    assert _near(corner_arc[3], (root3, 0.0, 0.0), tol)
    assert _near(corner_arc[2], (root3 / 2.0, 0.5, 0.0), tol)

    # Reflex inner corner of an L. The arc rounds the notch.
    ell = [
        (0.0, 0.0, 0.0),
        (6.0, 0.0, 0.0),
        (6.0, 3.0, 0.0),
        (3.0, 3.0, 0.0),
        (3.0, 6.0, 0.0),
        (0.0, 6.0, 0.0),
    ]
    segments, used, _asked = fillet_polygon(
        ell, [0.0, 0.0, 0.0, 1.0, 0.0, 0.0], True,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert abs(used[3] - 1.0) < tol
    assert used[0] == 0.0 and used[4] == 0.0
    arcs = [segment for segment in segments if segment[0] == "arc"]
    assert len(arcs) == 1
    inset = 1.0 - math.sqrt(2.0) / 2.0
    assert _near(arcs[0][1], (4.0, 3.0, 0.0), tol)
    assert _near(arcs[0][3], (3.0, 4.0, 0.0), tol)
    assert _near(arcs[0][2], (3.0 + inset, 3.0 + inset, 0.0), tol)

    # Open curve: endpoints stay sharp. A straight middle corner stays sharp.
    _segments, used, _asked = fillet_polygon(
        square, [5.0, 5.0, 5.0, 5.0], False,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert used[0] == 0.0 and used[3] == 0.0
    assert abs(used[1] - 5.0) < tol
    assert abs(used[2] - 5.0) < tol
    _segments, used, _asked = fillet_polygon(
        [(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (10.0, 0.0, 0.0)],
        [9.0, 9.0, 9.0],
        False,
        DEFAULT_RADIUS_MM, JOIN_TOL_MM, MIN_TANGENT_MM, STRAIGHT_ANGLE_DEG,
    )
    assert used == [0.0, 0.0, 0.0]

    assert align_radii(None, 4, 1000.0) == [1000.0, 1000.0, 1000.0, 1000.0]
    assert align_radii([], 4, 1000.0) == [1000.0, 1000.0, 1000.0, 1000.0]
    assert align_radii(5, 3, 1000.0) == [5.0, 5.0, 5.0]
    assert align_radii([1.0, 2.0, 3.0, 4.0, 5.0], 4, 1000.0) == [1.0, 2.0, 3.0, 4.0]
    assert abs(_tangent_length(2.0, math.pi / 2.0, 0.001) - 2.0) < tol
    assert _tangent_length(0.0, math.pi / 2.0, 0.001) == 0.0
    assert _tangent_length(5.0, math.pi, 0.001) == 0.0


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _curve = curve  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        fillet = None
        radii_used = None
    else:
        try:
            _radii = radii  # noqa: F821
        except NameError:
            _radii = None
        fillet, radii_used = _run_ghpython(_curve, _radii)
elif __name__ == "__main__":
    _self_check_fillet_polygon()
    print("self-check passed")
