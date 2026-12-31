# -*- coding: utf-8 -*-
"""Align a curve to a reference curve or surface edge.

Rhino 7 Python Editor (IronPython 2.7). Picks a reference curve or
surface/polysurface edge first, then the target curve; moves and rotates
the target so its start matches the reference start and its start tangent
matches the reference start tangent. No scale. Loops until Escape. Does
not delete either input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    import Rhino
    import Rhino.Input.Custom as ric
    import Rhino.DocObjects as rd
    import scriptcontext as sc
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None
    Rhino = None
    ric = None
    rd = None
    sc = None

XY_TOL = 1e-9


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


def _vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vec_unit(v, tol=XY_TOL):
    length = _vec_len(v)
    if length <= tol:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def curve_direction(start, end, tol=XY_TOL):
    """Unit chord from start to end, or None if too short."""
    return _vec_unit(_vec_sub(end, start), tol)


def orthonormal_frame(direction, up_hint=(0.0, 0.0, 1.0), tol=XY_TOL):
    """Right-handed frame with X along direction. Returns (x, y, z) or None."""
    x_axis = _vec_unit(direction, tol)
    if x_axis is None:
        return None

    up = _vec_unit(up_hint, tol)
    if up is None:
        up = (0.0, 0.0, 1.0)

    z_axis = _vec_unit(_vec_cross(x_axis, up), tol)
    if z_axis is None:
        # direction nearly parallel to up — fall back to world X then Y
        alt = (1.0, 0.0, 0.0)
        z_axis = _vec_unit(_vec_cross(x_axis, alt), tol)
        if z_axis is None:
            alt = (0.0, 1.0, 0.0)
            z_axis = _vec_unit(_vec_cross(x_axis, alt), tol)
        if z_axis is None:
            return None

    y_axis = _vec_cross(z_axis, x_axis)
    y_axis = _vec_unit(y_axis, tol)
    if y_axis is None:
        return None
    return (x_axis, y_axis, z_axis)


def point_in_frame(point, origin, frame):
    """Local coords of point in frame (x, y, z) rooted at origin."""
    delta = _vec_sub(point, origin)
    x_axis, y_axis, z_axis = frame
    return (
        _vec_dot(delta, x_axis),
        _vec_dot(delta, y_axis),
        _vec_dot(delta, z_axis),
    )


def point_from_frame(local, origin, frame):
    """World point from local frame coords."""
    x_axis, y_axis, z_axis = frame
    return _vec_add(
        origin,
        _vec_add(
            _vec_scale(x_axis, local[0]),
            _vec_add(_vec_scale(y_axis, local[1]), _vec_scale(z_axis, local[2])),
        ),
    )


def align_point(point, src_origin, src_dir, dst_origin, dst_dir, tol=XY_TOL):
    """Map point from source frame into destination frame (no scale)."""
    src_frame = orthonormal_frame(src_dir, tol=tol)
    dst_frame = orthonormal_frame(dst_dir, tol=tol)
    if src_frame is None or dst_frame is None:
        return None
    local = point_in_frame(point, src_origin, src_frame)
    return point_from_frame(local, dst_origin, dst_frame)


def align_points(points, src_origin, src_dir, dst_origin, dst_dir, tol=XY_TOL):
    """Align a list of points; None if any frame fails."""
    out = []
    for p in points:
        q = align_point(p, src_origin, src_dir, dst_origin, dst_dir, tol=tol)
        if q is None:
            return None
        out.append(q)
    return out


def _self_check_align():
    """Horizontal line onto a vertical reference: start and end map correctly."""
    src_o = (0.0, 0.0, 0.0)
    src_e = (10.0, 0.0, 0.0)
    dst_o = (5.0, 5.0, 0.0)
    dst_e = (5.0, 15.0, 0.0)
    src_dir = curve_direction(src_o, src_e)
    dst_dir = curve_direction(dst_o, dst_e)
    assert src_dir is not None
    assert dst_dir is not None

    mapped = align_points(
        [src_o, src_e, (5.0, 2.0, 0.0)],
        src_o,
        src_dir,
        dst_o,
        dst_dir,
    )
    assert mapped is not None
    assert abs(mapped[0][0] - 5.0) < 1e-9
    assert abs(mapped[0][1] - 5.0) < 1e-9
    assert abs(mapped[0][2] - 0.0) < 1e-9
    assert abs(mapped[1][0] - 5.0) < 1e-9
    assert abs(mapped[1][1] - 15.0) < 1e-9
    assert abs(mapped[1][2] - 0.0) < 1e-9
    # midpoint-ish off-axis point: local (5, 2, 0) -> world (5-2, 5+5, 0) = (3, 10, 0)
    assert abs(mapped[2][0] - 3.0) < 1e-9
    assert abs(mapped[2][1] - 10.0) < 1e-9
    assert abs(mapped[2][2] - 0.0) < 1e-9

    # degenerate source direction rejected
    assert curve_direction((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)) is None


if HAS_RHINO:

    def _pt3(p):
        return (float(p.X), float(p.Y), float(p.Z))

    def _vec3(v):
        return (float(v.X), float(v.Y), float(v.Z))

    def _geom_curve_start_direction(curve):
        """Start point and unit start-tangent from Rhino.Geometry.Curve."""
        if curve is None:
            return None, None
        domain = curve.Domain
        start = _pt3(curve.PointAtStart)
        tangent = curve.TangentAt(domain.T0)
        direction = _vec_unit(_vec3(tangent))
        if direction is None:
            end = _pt3(curve.PointAtEnd)
            direction = curve_direction(start, end)
        if direction is None:
            return None, None
        return start, direction

    def _curve_id_start_direction(curve_id):
        """Start / direction for a document curve object id."""
        start = rs.CurveStartPoint(curve_id)
        if start is None:
            return None, None
        domain = rs.CurveDomain(curve_id)
        tangent = None
        if domain is not None:
            tangent = rs.CurveTangent(curve_id, domain[0])
        direction = _vec_unit(tangent) if tangent is not None else None
        if direction is None:
            end = rs.CurveEndPoint(curve_id)
            if end is None:
                return None, None
            direction = curve_direction(start, end)
        if direction is None:
            return None, None
        return start, direction

    def _plane_from_origin_dir(origin, direction):
        frame = orthonormal_frame(direction)
        if frame is None:
            return None
        x_axis, y_axis, _z_axis = frame
        return Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(origin[0], origin[1], origin[2]),
            Rhino.Geometry.Vector3d(x_axis[0], x_axis[1], x_axis[2]),
            Rhino.Geometry.Vector3d(y_axis[0], y_axis[1], y_axis[2]),
        )

    def _get_reference_curve(prompt):
        """Pick a free curve or a surface/polysurface edge.

        Returns (curve, cancelled). cancelled True on Esc. curve None means
        retry (e.g. whole surface picked instead of an edge).
        """
        go = ric.GetObject()
        go.SetCommandPrompt(prompt)
        go.GeometryFilter = (
            rd.ObjectType.Curve
            | rd.ObjectType.Surface
            | rd.ObjectType.Brep
            | rd.ObjectType.Extrusion
        )
        go.SubObjectSelect = True
        go.EnablePreSelect(False, True)
        go.Get()
        if go.CommandResult() != Rhino.Commands.Result.Success:
            return None, True

        obj_ref = go.Object(0)
        if obj_ref is None:
            return None, True

        # Edge / curve: Curve() returns the (trimmed) edge or free curve.
        curve = obj_ref.Curve()
        if curve is not None:
            return curve.DuplicateCurve(), False

        print("Pick a curve or a surface edge (not the whole surface).")
        return None, False

    def _align_curve_to_reference(target_id, reference_curve):
        src_origin, src_dir = _curve_id_start_direction(target_id)
        dst_origin, dst_dir = _geom_curve_start_direction(reference_curve)
        if src_origin is None or dst_origin is None:
            print("Could not read curve start / direction.")
            return False

        src_plane = _plane_from_origin_dir(src_origin, src_dir)
        dst_plane = _plane_from_origin_dir(dst_origin, dst_dir)
        if src_plane is None or dst_plane is None:
            print("Could not build alignment frames.")
            return False

        xform = Rhino.Geometry.Transform.PlaneToPlane(src_plane, dst_plane)
        if not rs.TransformObject(target_id, xform):
            obj = sc.doc.Objects.Find(target_id)
            if obj is None or not obj.Geometry.Transform(xform):
                print("Transform failed.")
                return False
            obj.CommitChanges()
            sc.doc.Views.Redraw()
        return True

    def generate():
        """Repeat align until Escape on either pick."""
        print("Align curve to curve or surface edge. Press Esc to stop.")
        while True:
            reference_curve, cancelled = _get_reference_curve(
                "Select reference curve or surface edge (Esc to exit)"
            )
            if cancelled:
                break
            if reference_curve is None:
                continue

            target_id = rs.GetObject(
                "Select curve to align (Esc to exit)",
                rs.filter.curve,
                preselect=False,
                select=False,
            )
            if not target_id:
                break

            rs.EnableRedraw(False)
            try:
                ok = _align_curve_to_reference(target_id, reference_curve)
            finally:
                rs.EnableRedraw(True)

            if ok:
                print("Aligned.")
            # loop again for the next pair


def main():
    _self_check_align()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
