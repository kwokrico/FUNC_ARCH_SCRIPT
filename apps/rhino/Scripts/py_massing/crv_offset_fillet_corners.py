# -*- coding: utf-8 -*-
"""Offset a closed curve, then fillet every sharp corner.

Rhino 7 Python Editor (IronPython 2.7). Offset distance and corner radius
default to 5000 mm. If the requested radius will not fit, uses the largest
uniform radius that does. Does not delete the input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    import Rhino
    import scriptcontext as sc
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None
    Rhino = None
    sc = None

XY_TOL = 1e-9
ANGLE_TOL = 1e-9
LAYER_NAME = "CRV_OFFSET_FILLET"


def _vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vec_len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vec_unit(v, tol=XY_TOL):
    length = _vec_len(v)
    if length <= tol:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def _vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def closed_polyline_edge_data(points):
    """Edge lengths and turn angles for a closed polyline.

    points may repeat the start at the end. Returns (edge_lengths, turn_angles)
    or None when the ring is invalid. turn_angles[i] is the absolute
    deflection at vertex i (0 = straight, pi = hairpin).
    """
    if not points or len(points) < 3:
        return None
    ring = list(points)
    if _vec_len(_vec_sub(ring[0], ring[-1])) <= XY_TOL:
        ring = ring[:-1]
    n = len(ring)
    if n < 3:
        return None

    edges = []
    dirs = []
    for i in range(n):
        nxt = ring[(i + 1) % n]
        delta = _vec_sub(nxt, ring[i])
        length = _vec_len(delta)
        if length <= XY_TOL:
            return None
        edges.append(length)
        dirs.append((delta[0] / length, delta[1] / length, delta[2] / length))

    turns = []
    for i in range(n):
        prev_dir = dirs[(i - 1) % n]
        cur_dir = dirs[i]
        dot = max(-1.0, min(1.0, _vec_dot(prev_dir, cur_dir)))
        turns.append(math.acos(dot))
    return edges, turns


def max_uniform_fillet_radius(edge_lengths, turn_angles):
    """Largest single radius that fillets every corner of a closed polyline.

    At corner i the cutback along each adjacent edge is r * tan(turn/2).
    Each edge must cover the cutbacks from both of its ends.
    """
    n = len(edge_lengths)
    if n < 3 or len(turn_angles) != n:
        return 0.0
    r_max = None
    for i in range(n):
        turn_a = turn_angles[i]
        turn_b = turn_angles[(i + 1) % n]
        # Nearly straight corners need no cutback.
        tan_a = math.tan(0.5 * turn_a) if turn_a > ANGLE_TOL else 0.0
        tan_b = math.tan(0.5 * turn_b) if turn_b > ANGLE_TOL else 0.0
        denom = tan_a + tan_b
        if denom <= XY_TOL:
            continue
        r_edge = edge_lengths[i] / denom
        if r_max is None or r_edge < r_max:
            r_max = r_edge
    if r_max is None:
        return 0.0
    return max(0.0, r_max)


def clamp_fillet_radius(requested, edge_lengths, turn_angles):
    """Use requested radius when it fits; otherwise the largest that does."""
    if requested is None or requested <= 0.0:
        return 0.0
    fit = max_uniform_fillet_radius(edge_lengths, turn_angles)
    if fit <= 0.0:
        return 0.0
    if requested <= fit:
        return requested
    return fit


def _self_check_fillet_radius():
    """Square: r_max is half the side. Oversize request clamps down."""
    side = 20000.0
    edges = [side, side, side, side]
    turns = [0.5 * math.pi] * 4
    assert abs(max_uniform_fillet_radius(edges, turns) - 10000.0) < 1e-6
    assert abs(clamp_fillet_radius(5000.0, edges, turns) - 5000.0) < 1e-6
    assert abs(clamp_fillet_radius(15000.0, edges, turns) - 10000.0) < 1e-6
    assert clamp_fillet_radius(0.0, edges, turns) == 0.0
    assert clamp_fillet_radius(-1.0, edges, turns) == 0.0
    assert abs(10.0 * 0.001 - 0.01) < 1e-12

    # Rectangle 10000 x 4000 -> limiting edges are the short sides.
    edges_r = [10000.0, 4000.0, 10000.0, 4000.0]
    assert abs(max_uniform_fillet_radius(edges_r, turns) - 2000.0) < 1e-6
    assert abs(clamp_fillet_radius(5000.0, edges_r, turns) - 2000.0) < 1e-6

    data = closed_polyline_edge_data([
        (0.0, 0.0, 0.0),
        (10000.0, 0.0, 0.0),
        (10000.0, 10000.0, 0.0),
        (0.0, 10000.0, 0.0),
        (0.0, 0.0, 0.0),
    ])
    assert data is not None
    e2, t2 = data
    assert abs(max_uniform_fillet_radius(e2, t2) - 5000.0) < 1e-6


if HAS_RHINO:

    def ensure_layer(name):
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _as_ids(result):
        if not result:
            return []
        if isinstance(result, list):
            return result
        return [result]

    def _delete_ids(ids):
        for obj_id in ids:
            if obj_id and rs.IsObject(obj_id):
                rs.DeleteObject(obj_id)

    def _point_tuple(point):
        return (point.X, point.Y, point.Z)

    def _curve_plane_normal(curve_id):
        """Best-effort plane normal for a planar curve; World Z fallback."""
        if rs.IsCurvePlanar(curve_id):
            plane = rs.CurvePlane(curve_id)
            if plane:
                return plane.ZAxis
        return Rhino.Geometry.Vector3d(0.0, 0.0, 1.0)

    def _curve_centroid(curve_id):
        curve = rs.coercecurve(curve_id)
        if curve is None:
            return None
        props = Rhino.Geometry.AreaMassProperties.Compute(curve)
        if props is None:
            return None
        return _point_tuple(props.Centroid)

    def _offset_direction_point(curve_id, outward):
        """A point on the Out or In side of a closed planar curve."""
        centroid = _curve_centroid(curve_id)
        if centroid is None:
            return None
        domain = rs.CurveDomain(curve_id)
        if not domain:
            return None
        t = domain[0] + 0.25 * (domain[1] - domain[0])
        on_crv = rs.EvaluateCurve(curve_id, t)
        if not on_crv:
            return None
        outward_vec = _vec_unit(_vec_sub(on_crv, centroid))
        if outward_vec is None:
            # Degenerate: nudge along World X from the sample point.
            outward_vec = (1.0, 0.0, 0.0)
        # Small step relative to model; OffsetCurve only needs a side hint.
        step = 10.0 * rs.UnitScale(2, rs.UnitSystem())
        if outward:
            return (
                on_crv[0] + outward_vec[0] * step,
                on_crv[1] + outward_vec[1] * step,
                on_crv[2] + outward_vec[2] * step,
            )
        return (
            on_crv[0] - outward_vec[0] * step,
            on_crv[1] - outward_vec[1] * step,
            on_crv[2] - outward_vec[2] * step,
        )

    def _polyline_points_from_curve(curve_id):
        """Vertex list for fillet-radius clamp; empty if not a polyline."""
        pts = rs.PolylineVertices(curve_id)
        if not pts:
            return []
        return [(p[0], p[1], p[2]) for p in pts]

    def _fillet_radius_for_curve(curve_id, requested):
        """Clamp requested radius using polyline corner geometry when possible."""
        points = _polyline_points_from_curve(curve_id)
        if len(points) >= 3:
            data = closed_polyline_edge_data(points)
            if data:
                return clamp_fillet_radius(requested, data[0], data[1])
        return requested

    def _add_filleted_curve(curve_id, radius):
        """Fillet every corner; returns new object id or None."""
        if radius <= XY_TOL:
            dup = rs.CopyObject(curve_id)
            return dup
        curve = rs.coercecurve(curve_id)
        if curve is None:
            return None
        tol = sc.doc.ModelAbsoluteTolerance
        ang_tol = sc.doc.ModelAngleToleranceRadians
        filleted = Rhino.Geometry.Curve.CreateFilletCornersCurve(
            curve, radius, tol, ang_tol)
        if filleted is None:
            return None
        return sc.doc.Objects.AddCurve(filleted)

    def _fillet_as_much_as_possible(curve_id, requested):
        """Try requested radius, then clamped max, then binary search."""
        trial = _fillet_radius_for_curve(curve_id, requested)
        result_id = _add_filleted_curve(curve_id, trial)
        if result_id:
            return result_id, trial

        # Non-polyline / API reject: binary search down from trial.
        lo = 0.0
        hi = max(0.0, trial)
        best_id = None
        best_r = 0.0
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            if mid <= XY_TOL:
                break
            cand = _add_filleted_curve(curve_id, mid)
            if cand:
                if best_id and rs.IsObject(best_id):
                    rs.DeleteObject(best_id)
                best_id = cand
                best_r = mid
                lo = mid
            else:
                hi = mid
        if best_id:
            return best_id, best_r
        # Give up on fillet; keep a copy of the offset.
        return rs.CopyObject(curve_id), 0.0

    def offset_and_fillet(curve_id, distance, corner_radius, outward, layer):
        """Offset one closed curve, fillet corners, layer the result."""
        if not rs.IsCurve(curve_id):
            print("Skipped (not a curve)")
            return False
        if not rs.IsCurveClosed(curve_id):
            print("Skipped (curve is not closed)")
            return False

        dir_pt = _offset_direction_point(curve_id, outward)
        if dir_pt is None:
            print("Skipped (could not resolve offset side)")
            return False

        normal = _curve_plane_normal(curve_id)
        offset = rs.OffsetCurve(curve_id, dir_pt, distance, normal)
        offset_ids = _as_ids(offset)
        if len(offset_ids) != 1:
            print("Skipped (offset failed or split into multiple curves)")
            _delete_ids(offset_ids)
            return False

        result_id, used_r = _fillet_as_much_as_possible(
            offset_ids[0], corner_radius)
        _delete_ids(offset_ids)
        if not result_id:
            print("Skipped (fillet failed)")
            return False

        rs.ObjectLayer(result_id, layer)
        if abs(used_r - corner_radius) > XY_TOL:
            print(
                "Corner radius clamped to {0:.3f} (requested {1:.3f})".format(
                    used_r, corner_radius))
        return True

    def generate():
        obj_ids = rs.GetObjects("Select closed curve(s)", rs.filter.curve)
        if not obj_ids:
            return

        OFFSET_MM = 5000.0
        CORNER_RADIUS_MM = 5000.0
        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        distance = rs.GetReal("Offset distance", OFFSET_MM * unit_scale)
        if distance is None or distance <= 0.0:
            return

        corner_radius = rs.GetReal(
            "Corner fillet radius", CORNER_RADIUS_MM * unit_scale)
        if corner_radius is None or corner_radius < 0.0:
            return

        side = rs.GetString("Offset side", "Out", ["Out", "In"])
        if side is None:
            return
        outward = side.lower() != "in"

        ensure_layer(LAYER_NAME)
        rs.EnableRedraw(False)
        try:
            ok = 0
            for curve_id in obj_ids:
                if offset_and_fillet(
                        curve_id, distance, corner_radius, outward, LAYER_NAME):
                    ok += 1
            print("Offset + fillet: {0} of {1} curve(s)".format(ok, len(obj_ids)))
        finally:
            rs.EnableRedraw(True)


def main():
    _self_check_fillet_radius()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
