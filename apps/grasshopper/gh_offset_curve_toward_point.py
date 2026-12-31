# -*- coding: utf-8 -*-
"""Rhino 7 GhPython — offset curves toward a reference point.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The point picks the side. Positive distance moves the curve toward the point.
Negative distance moves it away from the point by the absolute value. Zero
or an empty dist wire uses OFFSET_MM toward the point. A point inside a
closed curve offsets inward when dist is positive.
Corners are sharp, so a closed outline stays joined.

Inputs (rename in the component; Type Hint / Access):
  curve  Curve / List  - curves to offset
  point  Point / Item   - reference point. Every offset moves toward this point.
  dist   float / List  - offset distances (default OFFSET_MM). Positive moves
                         toward the point; negative moves away. Longest-list
                         pairing with curve. Empty wire or 0 uses OFFSET_MM.
                         An unwired float input arrives as 0.

Outputs (rename in the component):
  out_crv  - one entry per paired curve and distance. Each entry is a curve, or
             a list when that offset splits. Do not name this output "offset";
             that name can break GhPython parsing (unexpected token Offset).

Units are document units.
Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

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


# Empty dist wire. Grasshopper sends 0 for an unwired float input.
OFFSET_MM = 1000.0
# Used when the Rhino document tolerance is missing or not positive.
TOL_MM = 0.01
# Relative band for "these two distances are the same".
TIE_REL = 1e-9
# Squared relative band for "this point sits on the tangent line".
SIDE_TIE_REL_SQ = 1e-18
_INPUT_NAMES = "curve, point, dist"


def _empty(value):
    return value is None or value == []


def _input_curves(curve):
    """Flat list of curves from a List input. None skips."""
    if _empty(curve):
        return None
    if isinstance(curve, (list, tuple)):
        return [item for item in curve if item is not None]
    if hasattr(curve, "Branches"):
        items = []
        for branch in curve.Branches:
            for item in branch:
                if item is not None:
                    items.append(item)
        return items if items else None
    return [curve]


def _input_distances(dist, default_mm):
    """Flat list of (magnitude, toward_point) from a List or Item input."""
    if _empty(dist):
        return [parse_distance(None, default_mm)]
    if not isinstance(dist, (list, tuple)):
        return [parse_distance(dist, default_mm)]
    if len(dist) == 0:
        return [parse_distance(None, default_mm)]
    return [parse_distance(item, default_mm) for item in dist]


def longest_list_pairs(curve_list, dist_list):
    """(curve, distance) pairs using Grasshopper longest-list rules.

    One curve and several distances yields one pair per distance. One distance
    and several curves yields one pair per curve. Unequal lengths repeat the
    last item on the shorter list.
    """
    n_curves = len(curve_list)
    n_dist = len(dist_list)
    if n_curves == 0 or n_dist == 0:
        return []
    count = n_curves if n_curves >= n_dist else n_dist
    pairs = []
    for index in range(count):
        curve_index = index if index < n_curves else n_curves - 1
        dist_index = index if index < n_dist else n_dist - 1
        pairs.append((curve_list[curve_index], dist_list[dist_index]))
    return pairs


def parse_distance(dist, default_mm):
    """Return (magnitude, toward_point). None, [], or 0 uses +default_mm inward.

    Negative values keep magnitude and set toward_point False (away from point).
    A Grasshopper float input with an empty wire arrives as 0.
    """
    if isinstance(dist, (list, tuple)):
        if len(dist) == 0:
            dist = None
        else:
            dist = dist[0]
    if dist is None or dist == []:
        return float(default_mm), True
    dist = float(dist)
    if dist == 0.0:
        return float(default_mm), True
    if dist > 0.0:
        return dist, True
    return -dist, False


def offset_length(dist, default_mm):
    """Positive magnitude only. None, [], or 0 uses default_mm."""
    magnitude, _toward = parse_distance(dist, default_mm)
    return magnitude


def _cross(a, b):
    """Cross product of two (x, y, z) vectors."""
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def side_sign(origin, tangent, normal, point):
    """+1 when point is on the positive-offset side of the tangent, else -1.

    Positive offset is to the left of the tangent: left = normal x tangent.
    Returns 0 when the point is on the curve, on the tangent line, or straight
    along the plane normal (neither side).
    """
    left = _cross(normal, tangent)
    vx = point[0] - origin[0]
    vy = point[1] - origin[1]
    vz = point[2] - origin[2]
    dot = left[0] * vx + left[1] * vy + left[2] * vz
    left_sq = left[0] * left[0] + left[1] * left[1] + left[2] * left[2]
    to_sq = vx * vx + vy * vy + vz * vz
    if left_sq == 0.0 or to_sq == 0.0:
        return 0
    if dot * dot <= SIDE_TIE_REL_SQ * left_sq * to_sq:
        return 0
    if dot > 0.0:
        return 1
    return -1


def choose_offset_side(dist_positive, dist_negative, tie_sign):
    """1 if the positive offset is nearer the point, -1 if the negative is.

    None if both sides failed. A missing side loses. Equal distances use
    tie_sign, then +1.
    """
    if dist_positive is None and dist_negative is None:
        return None
    if dist_positive is None:
        return -1
    if dist_negative is None:
        return 1
    scale = abs(dist_positive)
    other = abs(dist_negative)
    if other > scale:
        scale = other
    if scale < 1.0:
        scale = 1.0
    if abs(dist_positive - dist_negative) <= TIE_REL * scale:
        if tie_sign < 0:
            return -1
        return 1
    if dist_positive < dist_negative:
        return 1
    return -1


def point_faces_plane(dist_to_plane, dist_to_curve, tol):
    """True when the point is off to the side of the curve in this plane.

    A point that only differs along the plane normal does not pick a side.
    dist_to_curve is the 3D distance from the point to the curve.
    """
    if tol < 0.0:
        tol = 0.0
    gap_sq = dist_to_curve * dist_to_curve - dist_to_plane * dist_to_plane
    if gap_sq < 0.0:
        gap_sq = 0.0
    return gap_sq > tol * tol


def _positive_tol(tol, fallback_mm):
    """Fitting and offset tolerance. A non-positive value uses fallback_mm."""
    if tol is None:
        return float(fallback_mm)
    tol = float(tol)
    if tol <= 0.0:
        return float(fallback_mm)
    return tol


def _as_curve_list(curves):
    """Rhino curve.Offset result: array, None, or sometimes one curve.

    A curve has PointAt. An array of curves does not, so it is iterated.
    """
    if curves is None:
        return []
    if isinstance(curves, (list, tuple)):
        return [crv for crv in curves if crv is not None]
    if hasattr(curves, "PointAt"):
        return [curves]
    try:
        return [crv for crv in curves if crv is not None]
    except TypeError:
        return [curves]


def _closest_distance(curves, point):
    """Shortest distance from point to any curve. None if none can be measured."""
    if not curves:
        return None
    best = None
    for crv in curves:
        ok, t = crv.ClosestPoint(point)
        if not ok:
            continue
        dist = crv.PointAt(t).DistanceTo(point)
        if best is None or dist < best:
            best = dist
    return best


def _unwrap(curves):
    """One curve stays one curve. Several stay a list."""
    if len(curves) == 1:
        return curves[0]
    return list(curves)


def _model_tolerance():
    """Rhino document tolerance, or TOL_MM when the document has none."""
    try:
        import scriptcontext as sc
        doc = sc.doc
        if doc is not None:
            tol = float(doc.ModelAbsoluteTolerance)
            if tol > 0.0:
                return tol
    except Exception:
        pass
    return TOL_MM


def _as_point3d(point):
    """Rhino.Geometry.Point3d, or None when the wire is empty."""
    if point is None or point == []:
        return None
    if isinstance(point, (list, tuple)):
        if len(point) == 0:
            return None
        point = point[0]
        if point is None:
            return None
    if hasattr(point, "Location"):
        point = point.Location
    rg = Rhino.Geometry
    if isinstance(point, rg.Point3d):
        return point
    if hasattr(point, "X") and hasattr(point, "Y"):
        z = 0.0
        if hasattr(point, "Z"):
            z = float(point.Z)
        return rg.Point3d(float(point.X), float(point.Y), z)
    return None


def _try_plane(curve, tol):
    """Plane of a planar curve, or None."""
    ok, plane = curve.TryGetPlane(tol)
    if ok:
        return plane
    return None


def _point_in_fitted_plane(curve, point, plane, tol):
    """True when the point has a sideways component in the curve plane."""
    ok, t = curve.ClosestPoint(point)
    if not ok:
        return False
    dist_curve = curve.PointAt(t).DistanceTo(point)
    dist_plane = abs(plane.DistanceTo(point))
    return point_faces_plane(dist_plane, dist_curve, tol)


def _plane_from_point(curve, point, fallback):
    """Plane that contains the tangent and the direction toward point.

    Falls back when the point lies on the curve and no side can be built.
    """
    ok, t = curve.ClosestPoint(point)
    if not ok:
        return fallback
    origin = curve.PointAt(t)
    tangent = curve.TangentAt(t)
    if not tangent.Unitize():
        return fallback
    toward = point - origin
    dot = tangent.X * toward.X + tangent.Y * toward.Y + tangent.Z * toward.Z
    toward = Rhino.Geometry.Vector3d(
        toward.X - tangent.X * dot,
        toward.Y - tangent.Y * dot,
        toward.Z - tangent.Z * dot,
    )
    if not toward.Unitize():
        return fallback
    return Rhino.Geometry.Plane(origin, tangent, toward)


def _offset_curves(curve, plane, distance, tol):
    """One side. Empty list when Rhino cannot build that offset."""
    style = Rhino.Geometry.CurveOffsetCornerStyle.Sharp
    try:
        offset_fn = curve.Offset
        result = offset_fn(plane, distance, tol, style)
    except Exception:
        return []
    return _as_curve_list(result)


def _pick_offset(curve, point, plane, distance, tol, toward_point):
    """Curves on the chosen side. toward_point picks the side nearer the point."""
    positive = _offset_curves(curve, plane, distance, tol)
    negative = _offset_curves(curve, plane, -distance, tol)
    dist_pos = _closest_distance(positive, point)
    dist_neg = _closest_distance(negative, point)
    ok, t = curve.ClosestPoint(point)
    if ok:
        origin = curve.PointAt(t)
        tangent = curve.TangentAt(t)
        tie = side_sign(
            (origin.X, origin.Y, origin.Z),
            (tangent.X, tangent.Y, tangent.Z),
            (plane.ZAxis.X, plane.ZAxis.Y, plane.ZAxis.Z),
            (point.X, point.Y, point.Z),
        )
    else:
        tie = 0
    sign = choose_offset_side(dist_pos, dist_neg, tie)
    if sign is None:
        return None
    if not toward_point:
        sign = -sign
    if sign < 0:
        return _unwrap(negative)
    return _unwrap(positive)


def offset_toward_point(curve, point, distance, tol):
    """Offset one curve toward point by distance. Needs Rhino.Geometry."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    point3d = _as_point3d(point)
    if curve is None or point3d is None:
        return None
    magnitude, toward = parse_distance(distance, OFFSET_MM)
    return _offset_toward_point_one(curve, point3d, magnitude, tol, toward)


def _offset_toward_point_one(curve, point3d, distance, tol, toward_point):
    """Offset one curve. point3d is already Rhino.Geometry.Point3d."""
    tol = _positive_tol(tol, TOL_MM)
    fitted = _try_plane(curve, tol)
    plane = fitted
    if fitted is None or not _point_in_fitted_plane(curve, point3d, fitted, tol):
        plane = _plane_from_point(curve, point3d, fitted)
    if plane is None:
        print("Curve is not planar and the reference point does not define a side.")
        return None
    chosen = _pick_offset(curve, point3d, plane, distance, tol, toward_point)
    if chosen is None and fitted is not None and plane is not fitted:
        chosen = _pick_offset(curve, point3d, fitted, distance, tol, toward_point)
    if chosen is None:
        print("Offset failed on both sides. Check dist and the curve.")
        return None
    return chosen


def offset_toward_point_list(curves, point, dist, tol):
    """One offset result per curve-and-distance pair (longest-list pairing)."""
    curve_list = _input_curves(curves)
    if not curve_list:
        return None
    point3d = _as_point3d(point)
    if point3d is None:
        return None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    tol = _positive_tol(tol, TOL_MM)
    dist_list = _input_distances(dist, OFFSET_MM)
    pairs = longest_list_pairs(curve_list, dist_list)
    results = []
    for curve, dist_spec in pairs:
        magnitude, toward = dist_spec
        results.append(
            _offset_toward_point_one(curve, point3d, magnitude, tol, toward)
        )
    return results


def _self_check_offset_toward_point():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Side choice is pure math. The nearer offset wins."""
    assert parse_distance(None, OFFSET_MM) == (1000.0, True)
    assert parse_distance([], OFFSET_MM) == (1000.0, True)
    assert parse_distance(0.0, OFFSET_MM) == (1000.0, True)
    assert parse_distance([0.0], OFFSET_MM) == (1000.0, True)
    assert parse_distance(250.0, OFFSET_MM) == (250.0, True)
    assert parse_distance([12.5], OFFSET_MM) == (12.5, True)
    assert parse_distance(-500.0, OFFSET_MM) == (500.0, False)
    assert parse_distance([-80.0], OFFSET_MM) == (80.0, False)
    assert offset_length(None, OFFSET_MM) == 1000.0
    assert offset_length(-5.0, OFFSET_MM) == 5.0

    # Left of +X, with +Z up, is +Y. That is Rhino's positive planar offset.
    assert side_sign((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 5.0, 0.0)) == 1
    assert side_sign((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -5.0, 0.0)) == -1
    assert side_sign((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (9.0, 0.0, 0.0)) == 0
    assert side_sign((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 4.0)) == 0
    assert side_sign((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 0.0, 3.0), (0.0, 5.0, 0.0)) == 1
    # Tangent (1, 1, 0), left is (-1, 1, 0).
    assert side_sign((0.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 1.0, 0.0)) == 1
    assert side_sign((0.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, -1.0, 0.0)) == -1

    # Straight offset of 1: the side toward the point is nearer by 2.
    assert choose_offset_side(2.0, 4.0, 0) == 1
    assert choose_offset_side(4.0, 2.0, 0) == -1
    assert choose_offset_side(None, 4.0, 1) == -1
    assert choose_offset_side(4.0, None, -1) == 1
    assert choose_offset_side(None, None, 1) is None
    assert choose_offset_side(5.0, 5.0, -1) == -1
    assert choose_offset_side(5.0, 5.0, 0) == 1
    assert choose_offset_side(5.0, 5.0, 1) == 1
    assert choose_offset_side(0.0, 3.0, -1) == 1
    assert choose_offset_side(10.0, 10.0 + 1e-12, -1) == -1

    assert point_faces_plane(0.0, 5.0, TOL_MM) is True
    assert point_faces_plane(5.0, 5.0, TOL_MM) is False
    assert point_faces_plane(3.0, 5.0, TOL_MM) is True
    assert point_faces_plane(5.0, 4.0, TOL_MM) is False
    assert point_faces_plane(0.0, 0.0, TOL_MM) is False

    assert _positive_tol(None, TOL_MM) == TOL_MM
    assert _positive_tol(0.0, TOL_MM) == TOL_MM
    assert _positive_tol(-1.0, TOL_MM) == TOL_MM
    assert _positive_tol(0.001, TOL_MM) == 0.001

    class _FakeCurve(object):
        def PointAt(self, t):
            return None

    one = _FakeCurve()
    other = _FakeCurve()
    assert _as_curve_list(None) == []
    assert _as_curve_list(one) == [one]
    assert _as_curve_list([one, None, other]) == [one, other]

    class _FakeArray(object):
        def __iter__(self):
            yield one
            yield None
            yield other

    assert _as_curve_list(_FakeArray()) == [one, other]
    assert _unwrap([one]) is one
    assert _unwrap([one, other]) == [one, other]

    a = object()
    b = object()
    assert _input_curves(None) is None
    assert _input_curves([]) is None
    assert _input_curves(a) == [a]
    assert _input_curves([a, None, b]) == [a, b]
    assert _input_distances(None, OFFSET_MM) == [(1000.0, True)]
    assert _input_distances([], OFFSET_MM) == [(1000.0, True)]
    assert _input_distances(500.0, OFFSET_MM) == [(500.0, True)]
    assert _input_distances([100.0, -200.0], OFFSET_MM) == [(100.0, True), (200.0, False)]
    assert _input_distances([0.0], OFFSET_MM) == [(1000.0, True)]

    spec1 = (10.0, True)
    spec2 = (20.0, True)
    spec3 = (30.0, False)
    one_curve = [a]
    three_dist = [spec1, spec2, spec3]
    pairs_one_many = longest_list_pairs(one_curve, three_dist)
    assert len(pairs_one_many) == 3
    assert pairs_one_many[0] == (a, spec1)
    assert pairs_one_many[1] == (a, spec2)
    assert pairs_one_many[2] == (a, spec3)

    inward = (500.0, True)
    pairs_many_one = longest_list_pairs([a, b], [inward])
    assert pairs_many_one == [(a, inward), (b, inward)]

    pairs_zip = longest_list_pairs([a, b], [spec1, spec2])
    assert pairs_zip == [(a, spec1), (b, spec2)]

    pairs_repeat_dist = longest_list_pairs([a, b, a], [spec1, spec2])
    assert pairs_repeat_dist == [(a, spec1), (b, spec2), (a, spec2)]


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global OFFSET_MM, TOL_MM
    OFFSET_MM = OFFSET_MM * scale
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(curve, point, dist):
    _apply_document_mm_defaults()
    if _empty(curve) or _empty(point):
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    return offset_toward_point_list(curve, point, dist, _model_tolerance())


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _curve = curve  # noqa: F821
        _point = point  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        out_crv = None
    else:
        # dist is optional. A component that only has curve and point still offsets.
        try:
            _dist = dist  # noqa: F821
        except NameError:
            _dist = None
        out_crv = _run_ghpython(_curve, _point, _dist)
elif __name__ == "__main__":
    _self_check_offset_toward_point()
    print("self-check passed")
