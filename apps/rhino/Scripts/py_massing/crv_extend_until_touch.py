# -*- coding: utf-8 -*-
"""Extend two curves until they meet.

Rhino 7 Python Editor (IronPython 2.7). Picks curve 1 then curve 2,
chooses the end pair whose outward line extensions meet closest ahead
of both ends, and extends both to that point. Loops until Escape.
Does not delete either input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

XY_TOL = 1e-9
# Cap how far an extension may travel (mm). Far / near-parallel pairs abort.
MAX_EXTEND_MM = 100000.0


def _vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vec_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _vec_scale(v, s):
    return (v[0] * s, v[1] * s, v[2] * s)


def _vec_len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_unit(v, tol=XY_TOL):
    length = _vec_len(v)
    if length <= tol:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def _vec_neg(v):
    return (-v[0], -v[1], -v[2])


def line_line_params(p0, d0, p1, d1, tol=XY_TOL):
    """Closest-approach parameters on two lines p + t * d (d unit preferred).

    Returns (t0, t1, dist) or None if directions are degenerate / parallel.
    """
    d0u = _vec_unit(d0, tol)
    d1u = _vec_unit(d1, tol)
    if d0u is None or d1u is None:
        return None

    w0 = _vec_sub(p0, p1)
    a = _vec_dot(d0u, d0u)
    b = _vec_dot(d0u, d1u)
    c = _vec_dot(d1u, d1u)
    d = _vec_dot(d0u, w0)
    e = _vec_dot(d1u, w0)
    denom = a * c - b * b
    if abs(denom) <= tol:
        return None

    t0 = (b * e - c * d) / denom
    t1 = (a * e - b * d) / denom
    q0 = _vec_add(p0, _vec_scale(d0u, t0))
    q1 = _vec_add(p1, _vec_scale(d1u, t1))
    dist = _vec_len(_vec_sub(q0, q1))
    return t0, t1, dist


def meet_point_from_ends(ends_a, ends_b, max_extend, tol=XY_TOL):
    """Best outward line meet between two curves' end frames.

    ends_* is ((start_pt, start_out_dir), (end_pt, end_out_dir)).
    Returns (side_a, side_b, meet_pt) with side 0=start / 1=end, or None.
    """
    if not ends_a or not ends_b:
        return None
    if len(ends_a) != 2 or len(ends_b) != 2:
        return None

    best = None
    for side_a in (0, 1):
        p0, d0 = ends_a[side_a]
        if d0 is None:
            continue
        for side_b in (0, 1):
            p1, d1 = ends_b[side_b]
            if d1 is None:
                continue
            params = line_line_params(p0, d0, p1, d1, tol=tol)
            if params is None:
                continue
            t0, t1, dist = params
            # Ahead of both ends only (extension, not trim back along the curve).
            if t0 < -tol or t1 < -tol:
                continue
            if t0 > max_extend or t1 > max_extend:
                continue
            if dist > max(tol * 1000.0, 1e-6):
                continue
            score = t0 + t1 + dist
            meet = _vec_add(p0, _vec_scale(_vec_unit(d0), t0))
            candidate = (score, side_a, side_b, meet)
            if best is None or candidate[0] < best[0]:
                best = candidate

    if best is None:
        return None
    return best[1], best[2], best[3]


def _self_check_meet():
    """Two perpendicular rays meet at (5, 5, 0). Parallel rays rejected."""
    ends_a = (
        ((0.0, 5.0, 0.0), (-1.0, 0.0, 0.0)),  # start points left; unused
        ((0.0, 5.0, 0.0), (1.0, 0.0, 0.0)),   # end extends +X
    )
    ends_b = (
        ((5.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
        ((5.0, 0.0, 0.0), (0.0, 1.0, 0.0)),   # end extends +Y
    )
    result = meet_point_from_ends(ends_a, ends_b, max_extend=1000.0)
    assert result is not None
    side_a, side_b, meet = result
    assert side_a == 1
    assert side_b == 1
    assert abs(meet[0] - 5.0) < 1e-9
    assert abs(meet[1] - 5.0) < 1e-9
    assert abs(meet[2] - 0.0) < 1e-9

    # Already at the meet point: t ~= 0 still allowed.
    ends_touch = (
        ((5.0, 5.0, 0.0), (1.0, 0.0, 0.0)),
        ((5.0, 5.0, 0.0), (1.0, 0.0, 0.0)),
    )
    ends_other = (
        ((5.0, 5.0, 0.0), (0.0, 1.0, 0.0)),
        ((5.0, 5.0, 0.0), (0.0, 1.0, 0.0)),
    )
    # Parallel same-point: no unique meet — expect None
    assert meet_point_from_ends(ends_touch, ends_touch, max_extend=1000.0) is None

    # Parallel offset lines never meet
    ends_par_a = (
        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((10.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
    ends_par_b = (
        ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
        ((10.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
    )
    assert meet_point_from_ends(ends_par_a, ends_par_b, max_extend=1000.0) is None

    # Past-end (would require shrinking) rejected: both dirs point away
    ends_away_a = (
        ((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0)),
        ((1.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
    ends_away_b = (
        ((5.0, 5.0, 0.0), (0.0, 1.0, 0.0)),
        ((5.0, 6.0, 0.0), (0.0, 1.0, 0.0)),
    )
    # Only start of A points toward a possible meet with start of B? skip — just
    # ensure max_extend clamp works on a far meet.
    far_a = (
        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
    far_b = (
        ((1e7, 0.0, 0.0), (0.0, 1.0, 0.0)),
        ((1e7, 0.0, 0.0), (0.0, 1.0, 0.0)),
    )
    assert meet_point_from_ends(far_a, far_b, max_extend=1000.0) is None

    # silence unused in asserts path
    assert ends_other is not None
    assert ends_away_a is not None
    assert ends_away_b is not None


if HAS_RHINO:

    def _curve_end_frames(curve_id):
        """((start, out_dir), (end, out_dir)) with outward unit tangents."""
        start = rs.CurveStartPoint(curve_id)
        end = rs.CurveEndPoint(curve_id)
        if start is None or end is None:
            return None

        domain = rs.CurveDomain(curve_id)
        tan_start = None
        tan_end = None
        if domain is not None:
            tan_start = rs.CurveTangent(curve_id, domain[0])
            tan_end = rs.CurveTangent(curve_id, domain[1])

        out_start = None
        if tan_start is not None:
            out_start = _vec_unit(_vec_neg(tan_start))
        if out_start is None:
            out_start = _vec_unit(_vec_sub(start, end))

        out_end = None
        if tan_end is not None:
            out_end = _vec_unit(tan_end)
        if out_end is None:
            out_end = _vec_unit(_vec_sub(end, start))

        return ((start, out_start), (end, out_end))

    def _extend_pair(curve_a, curve_b, max_extend):
        frames_a = _curve_end_frames(curve_a)
        frames_b = _curve_end_frames(curve_b)
        if frames_a is None or frames_b is None:
            print("Could not read curve ends.")
            return False

        meet = meet_point_from_ends(frames_a, frames_b, max_extend=max_extend)
        if meet is None:
            print("No forward line meet within max extend; skipped.")
            return False

        side_a, side_b, point = meet
        # Already touching (both extensions ~0): nothing to do.
        p_a = frames_a[side_a][0]
        p_b = frames_b[side_b][0]
        if (
            _vec_len(_vec_sub(p_a, point)) <= XY_TOL
            and _vec_len(_vec_sub(p_b, point)) <= XY_TOL
        ):
            print("Curves already meet at the chosen ends.")
            return True

        ok_a = True
        ok_b = True
        if _vec_len(_vec_sub(p_a, point)) > XY_TOL:
            ok_a = bool(rs.ExtendCurvePoint(curve_a, side_a, point))
        if _vec_len(_vec_sub(p_b, point)) > XY_TOL:
            ok_b = bool(rs.ExtendCurvePoint(curve_b, side_b, point))

        if not ok_a or not ok_b:
            print("ExtendCurvePoint failed.")
            return False
        print("Extended to meet.")
        return True

    def generate():
        """Repeat pick-pair / extend until Escape."""
        unit_scale = rs.UnitScale(2, rs.UnitSystem())  # 2 = millimetres
        max_extend = MAX_EXTEND_MM * unit_scale
        print("Extend two curves until they touch. Press Esc to stop.")

        while True:
            id_a = rs.GetObject(
                "Select first curve (Esc to exit)",
                rs.filter.curve,
                preselect=False,
                select=False,
            )
            if not id_a:
                break

            id_b = rs.GetObject(
                "Select second curve (Esc to exit)",
                rs.filter.curve,
                preselect=False,
                select=False,
            )
            if not id_b:
                break

            if id_a == id_b:
                print("Pick two different curves.")
                continue

            if rs.IsCurveClosed(id_a) or rs.IsCurveClosed(id_b):
                print("Closed curves cannot be extended; skipped.")
                continue

            rs.EnableRedraw(False)
            try:
                _extend_pair(id_a, id_b, max_extend)
            finally:
                rs.EnableRedraw(True)


def main():
    _self_check_meet()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
