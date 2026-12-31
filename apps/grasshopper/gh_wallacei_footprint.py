# -*- coding: utf-8 -*-
"""Wallacei building footprint from a site boundary and gene offsets.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The site boundary is a closed polygon: each corner-to-corner side is one
side, not a dense polycurve. Each side is split into `divisions` equal
segments. That makes (sides * divisions) control points. One X gene and one
Y gene, multiplied by offset_scale, moves each point in the working plane. The footprint is then rotated
about the center axis. Its scale is solved so the area equals coverage times the site area.
A control point that would fall outside the site is pulled back along the ray from
the center axis, so the output point count stays sides * divisions.
The output polyline is the clipped outline, clockwise, starting at the
vertex first clockwise from the plane +X axis through the center axis.

Inputs (rename in the component; Type Hint / Access):
  axis       Curve / Item   - center axis (rotation and scale pivot)
  plane      Plane / Item   - current working plane (offset XY and +X)
  boundary   Curve / Item   - closed site polygon (one segment per side)
  x_offset      float / List  - gene pool, -1 to 1, plane-X offset per control point
  y_offset      float / List  - gene pool, -1 to 1, plane-Y offset per control point
  offset_scale  float / Item  - multiplies each X and Y gene (default 1)
  rotation      float / Item  - rotation about the center axis, degrees (default 0)
  coverage      float / Item  - site coverage, fraction 0 to 1 or percent 1 to 100
  divisions     int / Item    - equal segments on each side

Outputs (rename in the component):
  footprint  - closed PolyCurve through the control points
  points     - clipped outline vertices, same order, start not repeated
  area       - clipped footprint area in the working plane (document units squared)

A 4-sided site with divisions 3 needs 12 genes in each pool.
Positive rotation is counter-clockwise about the plane Z axis.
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


DEFAULT_ROTATION_DEG = 0.0
DEFAULT_OFFSET_SCALE_MM = 1.0
SCALE_FIT_MAX = 64.0
SCALE_FIT_STEPS = 40
COVERAGE_TOL = 1e-4
FULL_TURN_RAD = 2.0 * math.pi
TOL_MM = 1e-6


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, scale):
    return (a[0] * scale, a[1] * scale, a[2] * scale)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(vector):
    length = _length(vector)
    if length <= TOL_MM:
        raise ValueError("plane axis has zero length")
    return _mul(vector, 1.0 / length)


def _near(a, b):
    return _length(_sub(a, b)) <= TOL_MM


def _flatten_floats(values):
    """Float list. Unwraps a Grasshopper tree via .Branches."""
    if values is None:
        return []
    branches = getattr(values, "Branches", None)
    if branches is not None and not isinstance(values, (list, tuple, str)):
        out = []
        for branch in branches:
            out.extend(_flatten_floats(list(branch)))
        return out
    if isinstance(values, (list, tuple)):
        out = []
        for item in values:
            out.extend(_flatten_floats(item))
        return out
    return [float(values)]


def _as_divisions(value):
    """Whole number of segments per side. Empty wire is missing."""
    if value is None or value == []:
        return None
    number = float(value)
    divisions = int(round(number))
    if abs(number - divisions) > TOL_MM or divisions < 1:
        raise ValueError(
            "divisions per side must be an integer >= 1, got {0}".format(value)
        )
    return divisions


def _rotation_deg(rotation):
    """Degrees. Empty wire uses DEFAULT_ROTATION_DEG."""
    if rotation is None or rotation == []:
        return DEFAULT_ROTATION_DEG
    return float(rotation)


def _offset_scale(value):
    """Length multiplier for the -1..1 X/Y genes. Empty wire uses DEFAULT_OFFSET_SCALE_MM."""
    if value is None or value == []:
        return DEFAULT_OFFSET_SCALE_MM
    return float(value)


def _coverage_ratio(value):
    """Fraction of the site area. 0.4 and 40 both mean 40 percent. Empty wire is missing."""
    if value is None or value == []:
        return None
    number = float(value)
    if number > 1.0 and number <= 100.0:
        number = number / 100.0
    if number <= 0.0 or number > 1.0:
        raise ValueError(
            "coverage must be a fraction from 0 to 1, or a percent from 1 to 100, got {0}".format(
                value
            )
        )
    return number


def _require_gene_divisible(x_count, y_count, divisions):
    """Error when a gene-pool length is not a multiple of divisions."""
    bad = []
    if divisions == 0 or x_count % divisions != 0:
        bad.append("X offset count ({0})".format(x_count))
    if divisions == 0 or y_count % divisions != 0:
        bad.append("Y offset count ({0})".format(y_count))
    if bad:
        raise ValueError(
            "{0} cannot be divided by divisions per side ({1})".format(
                " and ".join(bad), divisions
            )
        )


def _plane_uv(point, origin, x_axis, y_axis):
    delta = _sub(point, origin)
    return (_dot(delta, x_axis), _dot(delta, y_axis))


def _signed_area(points, origin, x_axis, y_axis):
    """Shoelace in the working plane. Positive is counter-clockwise."""
    area = 0.0
    count = len(points)
    for i in range(count):
        u1, v1 = _plane_uv(points[i], origin, x_axis, y_axis)
        u2, v2 = _plane_uv(points[(i + 1) % count], origin, x_axis, y_axis)
        area += u1 * v2 - u2 * v1
    return 0.5 * area


def _open_ring(points):
    """Drop a repeated closing corner. Need 3 corners."""
    corners = [(float(p[0]), float(p[1]), float(p[2])) for p in points]
    if len(corners) >= 2 and _near(corners[0], corners[-1]):
        corners = corners[:-1]
    if len(corners) < 3:
        raise ValueError(
            "site boundary needs at least 3 corners, got {0}".format(len(corners))
        )
    return corners


def _clockwise_corners(corners, origin, x_axis, y_axis):
    """Walk the boundary clockwise in the working plane."""
    if _signed_area(corners, origin, x_axis, y_axis) > 0.0:
        corners = list(reversed(corners))
    if abs(_signed_area(corners, origin, x_axis, y_axis)) <= TOL_MM:
        raise ValueError("site boundary area is zero in the working plane")
    return corners


def _divide_sides(corners, divisions):
    """`divisions` points per side, including the start corner and not the end."""
    points = []
    count = len(corners)
    for i in range(count):
        start = corners[i]
        end = corners[(i + 1) % count]
        side = _sub(end, start)
        if _length(side) <= TOL_MM:
            raise ValueError("site boundary has a zero-length side at corner {0}".format(i))
        for step in range(divisions):
            t = float(step) / float(divisions)
            points.append(_add(start, _mul(side, t)))
    return points


def _start_clockwise_from_x(points, pivot, x_axis, y_axis):
    """Cyclic shift. Index 0 is the first point clockwise from plane +X."""
    best_i = 0
    best_key = None
    for i, point in enumerate(points):
        u, v = _plane_uv(point, pivot, x_axis, y_axis)
        clockwise = (-math.atan2(v, u)) % FULL_TURN_RAD
        if best_key is None or clockwise < best_key:
            best_key = clockwise
            best_i = i
    return points[best_i:] + points[:best_i]


def _axis_pivot(axis_a, axis_b, origin, normal):
    """Intersection of the infinite center axis with the working plane.

    A axis parallel to the plane uses the axis midpoint projected onto the plane.
    """
    direction = _sub(axis_b, axis_a)
    if _length(direction) <= TOL_MM:
        raise ValueError("center axis has zero length")
    denom = _dot(direction, normal)
    if abs(denom) <= TOL_MM:
        mid = _mul(_add(axis_a, axis_b), 0.5)
        dist = _dot(_sub(mid, origin), normal)
        return _sub(mid, _mul(normal, dist))
    t = _dot(_sub(origin, axis_a), normal) / denom
    return _add(axis_a, _mul(direction, t))


def _to_uvw(point, origin, x_axis, y_axis, z_axis):
    delta = _sub(point, origin)
    return (_dot(delta, x_axis), _dot(delta, y_axis), _dot(delta, z_axis))


def _from_uvw(uvw, origin, x_axis, y_axis, z_axis):
    return _add(
        origin,
        _add(_add(_mul(x_axis, uvw[0]), _mul(y_axis, uvw[1])), _mul(z_axis, uvw[2])),
    )


def _closest_on_ring(point, ring):
    """Closest point on the site ring. Used when the center ray misses the boundary."""
    best = ring[0]
    best_d = None
    count = len(ring)
    for i in range(count):
        a = ring[i]
        b = ring[(i + 1) % count]
        sx = b[0] - a[0]
        sy = b[1] - a[1]
        denom = sx * sx + sy * sy
        t = 0.0
        if denom > TOL_MM:
            t = ((point[0] - a[0]) * sx + (point[1] - a[1]) * sy) / denom
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        hit = (a[0] + t * sx, a[1] + t * sy, a[2] + t * (b[2] - a[2]))
        dist = (hit[0] - point[0]) ** 2 + (hit[1] - point[1]) ** 2
        if best_d is None or dist < best_d:
            best_d = dist
            best = hit
    return best


def _clamp_to_ray(point, pivot, site):
    """Keep point, or the site hit on the ray from the pivot toward that point."""
    dx = point[0] - pivot[0]
    dy = point[1] - pivot[1]
    dw = point[2] - pivot[2]
    if dx * dx + dy * dy <= TOL_MM * TOL_MM:
        return point
    best_t = None
    count = len(site)
    for i in range(count):
        a = site[i]
        b = site[(i + 1) % count]
        sx = b[0] - a[0]
        sy = b[1] - a[1]
        denom = dx * sy - dy * sx
        if abs(denom) <= TOL_MM:
            continue
        t = ((a[0] - pivot[0]) * sy - (a[1] - pivot[1]) * sx) / denom
        s = ((a[0] - pivot[0]) * dy - (a[1] - pivot[1]) * dx) / denom
        if t > TOL_MM and -TOL_MM <= s <= 1.0 + TOL_MM:
            if best_t is None or t < best_t:
                best_t = t
    if best_t is None:
        return _closest_on_ring(point, site)
    if best_t >= 1.0:
        return point
    return (pivot[0] + best_t * dx, pivot[1] + best_t * dy, pivot[2] + best_t * dw)


def _clamp_to_site(points, site, pivot, origin, x_axis, y_axis, z_axis):
    """One output point per control point. Outside points stop on the site boundary."""
    site_uv = [_to_uvw(point, origin, x_axis, y_axis, z_axis) for point in site]
    pivot_uv = _to_uvw(pivot, origin, x_axis, y_axis, z_axis)
    clamped = []
    for point in points:
        uv = _to_uvw(point, origin, x_axis, y_axis, z_axis)
        hit = _clamp_to_ray(uv, pivot_uv, site_uv)
        clamped.append(_from_uvw(hit, origin, x_axis, y_axis, z_axis))
    return clamped


def _offset_xy(point, dx, dy, x_axis, y_axis):
    return _add(point, _add(_mul(x_axis, dx), _mul(y_axis, dy)))


def _rotate_scale(point, pivot, x_axis, y_axis, z_axis, rotation_deg, scale):
    """In-plane rotation (CCW degrees) and scale about the pivot. Height is kept."""
    delta = _sub(point, pivot)
    u = _dot(delta, x_axis)
    v = _dot(delta, y_axis)
    w = _dot(delta, z_axis)
    rad = math.radians(rotation_deg)
    c = math.cos(rad)
    s = math.sin(rad)
    u2 = (c * u - s * v) * scale
    v2 = (s * u + c * v) * scale
    return _add(pivot, _add(_add(_mul(x_axis, u2), _mul(y_axis, v2)), _mul(z_axis, w)))


def _shape_at_scale(points, scale, pivot, x_axis, y_axis, z_axis, site, origin):
    """Scale about the pivot, then pull outside points back to the site."""
    scaled = [
        _rotate_scale(point, pivot, x_axis, y_axis, z_axis, 0.0, scale)
        for point in points
    ]
    clamped = _clamp_to_site(scaled, site, pivot, origin, x_axis, y_axis, z_axis)
    area = abs(_signed_area(clamped, origin, x_axis, y_axis))
    return clamped, area


def _fit_coverage(points, site, pivot, origin, x_axis, y_axis, z_axis, coverage):
    """Binary-search the scale whose clipped area equals coverage * site area."""
    site_area = abs(_signed_area(site, origin, x_axis, y_axis))
    target = coverage * site_area
    tol = max(COVERAGE_TOL * site_area, TOL_MM)

    def at_scale(scale):
        return _shape_at_scale(
            points, scale, pivot, x_axis, y_axis, z_axis, site, origin
        )

    lo = 0.0
    hi = 1.0
    clipped, area = at_scale(hi)
    expands = 0
    while area < target - tol and hi < SCALE_FIT_MAX and expands < 16:
        lo = hi
        hi = min(hi * 2.0, SCALE_FIT_MAX)
        clipped, area = at_scale(hi)
        expands += 1
    if area < target - tol:
        raise ValueError(
            "this shape cannot reach site coverage {0}. Largest area is {1}, site area is {2}".format(
                coverage, area, site_area
            )
        )
    if abs(area - target) <= tol and expands == 0 and hi == 1.0:
        return clipped, area
    best = clipped
    for _ in range(SCALE_FIT_STEPS):
        mid = 0.5 * (lo + hi)
        clipped, area = at_scale(mid)
        best = clipped
        if abs(area - target) <= tol:
            break
        if area < target:
            lo = mid
        else:
            hi = mid
    return best, abs(_signed_area(best, origin, x_axis, y_axis))


def build_footprint(
    corners, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
    x_offsets, y_offsets, rotation, coverage, divisions, offset_scale=None,
):
    """Control points and working-plane area. Raises if genes do not match."""
    x_axis = _unit(x_axis)
    y_axis = _unit(y_axis)
    z_axis = _unit(z_axis)
    divisions = _as_divisions(divisions)
    if divisions is None:
        raise ValueError("divisions per side is missing")
    rotation = _rotation_deg(rotation)
    coverage = _coverage_ratio(coverage)
    if coverage is None:
        raise ValueError("coverage is missing")
    offset_scale = _offset_scale(offset_scale)
    x_list = _flatten_floats(x_offsets)
    y_list = _flatten_floats(y_offsets)
    _require_gene_divisible(len(x_list), len(y_list), divisions)

    ring = _clockwise_corners(_open_ring(corners), origin, x_axis, y_axis)
    base = _divide_sides(ring, divisions)
    expected = len(ring) * divisions
    if len(x_list) != expected or len(y_list) != expected:
        raise ValueError(
            "X offset count ({0}) and Y offset count ({1}) must equal "
            "control points ({2} = {3} sides * {4} divisions per side)".format(
                len(x_list), len(y_list), expected, len(ring), divisions
            )
        )

    pivot = _axis_pivot(axis_a, axis_b, origin, z_axis)
    ordered = _start_clockwise_from_x(base, pivot, x_axis, y_axis)
    points = []
    for point, dx, dy in zip(ordered, x_list, y_list):
        moved = _offset_xy(point, dx * offset_scale, dy * offset_scale, x_axis, y_axis)
        points.append(
            _rotate_scale(moved, pivot, x_axis, y_axis, z_axis, rotation, 1.0)
        )
    points, area = _fit_coverage(
        points, ring, pivot, origin, x_axis, y_axis, z_axis, coverage
    )
    points = _start_clockwise_from_x(points, pivot, x_axis, y_axis)
    return points, area


def _self_check_wallacei_footprint():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Square site: seam on +X, area, scale, and the gene-division error."""
    origin = (0.0, 0.0, 0.0)
    x_axis = (1.0, 0.0, 0.0)
    y_axis = (0.0, 1.0, 0.0)
    z_axis = (0.0, 0.0, 1.0)
    ccw = [
        (0.0, 0.0, 0.0), (10.0, 0.0, 0.0),
        (10.0, 10.0, 0.0), (0.0, 10.0, 0.0),
    ]
    cw = [
        (0.0, 0.0, 0.0), (0.0, 10.0, 0.0),
        (10.0, 10.0, 0.0), (10.0, 0.0, 0.0),
    ]
    axis_a = (5.0, 5.0, -1.0)
    axis_b = (5.0, 5.0, 1.0)
    zeros = [0.0] * 8
    pts, area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, None, 1.0, 2,
    )
    assert abs(area - 100.0) < 1e-6
    assert len(pts) == 8
    assert _near(pts[0], (10.0, 5.0, 0.0))
    assert _near(pts[1], (10.0, 0.0, 0.0))
    cw_pts, cw_area = build_footprint(
        cw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, 0.0, 1.0, 2,
    )
    assert abs(cw_area - 100.0) < 1e-6
    assert all(_near(a, b) for a, b in zip(pts, cw_pts))

    scaled, scaled_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, 0.0, 0.5, 2,
    )
    assert abs(scaled_area - 50.0) < 1e-2
    half, half_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, 0.0, 50, 2,
    )
    assert abs(half_area - 50.0) < 1e-2
    assert _near(half[0], scaled[0])

    turned, turned_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, 90.0, 1.0, 2,
    )
    assert abs(turned_area - 100.0) < 1e-6
    assert len(turned) == 8
    assert _near(turned[0], (10.0, 5.0, 0.0))
    spun_hit, spun_hit_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, 25.0, 0.8, 2,
    )
    assert len(spun_hit) == 8
    assert abs(spun_hit_area - 80.0) < 1e-2
    spun, spun_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [-2.0] + [0.0] * 7, zeros, 90.0, 0.9, 2,
    )
    assert abs(spun_area - 90.0) < 1e-6
    assert any(_near(p, (5.0, 8.0, 0.0)) for p in spun)

    bumped = [2.0] + [0.0] * 7
    moved, bumped_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        bumped, zeros, 0.0, 1.0, 2,
    )
    assert abs(bumped_area - 100.0) < 1e-6
    assert all(p[0] <= 10.0 + 1e-5 for p in moved)
    inward = [-2.0] + [0.0] * 7
    _inset, inset_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        inward, zeros, 0.0, 0.9, 2,
    )
    assert abs(inset_area - 90.0) < 1e-6

    try:
        build_footprint(
            ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            [0.0] * 4, [0.0] * 4, 0.0, 1.0, 3,
        )
        raise AssertionError("expected a division error")
    except ValueError as exc:
        assert "cannot be divided" in str(exc)

    try:
        build_footprint(
            ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            [0.0] * 4, [0.0] * 4, 0.0, 1.0, 2,
        )
        raise AssertionError("expected a control-point count error")
    except ValueError as exc:
        assert "control points" in str(exc)

    assert _rotation_deg([]) == 0.0
    assert _coverage_ratio(0.4) == 0.4
    assert _coverage_ratio(40) == 0.4
    assert _offset_scale(None) == 1.0
    _gene, gene_area = build_footprint(
        ccw, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [-1.0] + [0.0] * 7, [0.0] * 8, 0.0, 0.9, 2, 2.0,
    )
    assert abs(gene_area - 90.0) < 1e-6


def _plane_frame(plane):
    origin = (plane.Origin.X, plane.Origin.Y, plane.Origin.Z)
    return (
        origin,
        (plane.XAxis.X, plane.XAxis.Y, plane.XAxis.Z),
        (plane.YAxis.X, plane.YAxis.Y, plane.YAxis.Z),
        (plane.ZAxis.X, plane.ZAxis.Y, plane.ZAxis.Z),
    )


def _boundary_corners(curve):
    if not curve.IsClosed:
        raise ValueError("site boundary must be a closed curve")
    success, polyline = curve.TryGetPolyline()
    if not success:
        raise ValueError("site boundary must be a polygon (one segment per side)")
    return [(point.X, point.Y, point.Z) for point in polyline]


def _axis_ends(axis):
    start = axis.PointAtStart
    end = axis.PointAtEnd
    return (start.X, start.Y, start.Z), (end.X, end.Y, end.Z)


def _to_points(points):
    return [Rhino.Geometry.Point3d(p[0], p[1], p[2]) for p in points]


def _to_polyline(points):
    """Closed PolyCurve. A Python list cannot construct a PolylineCurve in GhPython."""
    curve = Rhino.Geometry.PolyCurve()
    count = len(points)
    for i in range(count):
        a = points[i]
        b = points[(i + 1) % count]
        segment = Rhino.Geometry.LineCurve(
            Rhino.Geometry.Point3d(a[0], a[1], a[2]),
            Rhino.Geometry.Point3d(b[0], b[1], b[2]),
        )
        if segment.GetLength() <= TOL_MM:
            continue
        curve.Append(segment)
    return curve


def _missing(*values):
    for value in values:
        if value is None or value == []:
            return True
    return False


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global DEFAULT_OFFSET_SCALE_MM, TOL_MM
    DEFAULT_OFFSET_SCALE_MM = DEFAULT_OFFSET_SCALE_MM * scale
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(
    axis, plane, boundary, x_offset, y_offset, offset_scale, rotation, coverage, divisions,
):
    _apply_document_mm_defaults()
    if _missing(axis, plane, boundary, x_offset, y_offset, coverage, divisions):
        print(
            "Name inputs: axis, plane, boundary, x_offset, y_offset, "
            "offset_scale, rotation, coverage, divisions"
        )
        return None, None, None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    origin, x_axis, y_axis, z_axis = _plane_frame(plane)
    axis_a, axis_b = _axis_ends(axis)
    points, area = build_footprint(
        _boundary_corners(boundary), axis_a, axis_b,
        origin, x_axis, y_axis, z_axis,
        x_offset, y_offset, rotation, coverage, divisions, offset_scale,
    )
    return _to_polyline(points), _to_points(points), area


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        footprint, points, area = _run_ghpython(  # noqa: F821
            axis, plane, boundary, x_offset, y_offset, offset_scale,
            rotation, coverage, divisions,
        )
    except NameError:
        print(
            "Name inputs: axis, plane, boundary, x_offset, y_offset, "
            "offset_scale, rotation, coverage, divisions"
        )
        footprint = None
        points = None
        area = None
elif __name__ == "__main__":
    _self_check_wallacei_footprint()
    print("self-check passed")
