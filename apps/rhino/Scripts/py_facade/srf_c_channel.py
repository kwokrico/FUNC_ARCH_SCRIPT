# -*- coding: utf-8 -*-
"""Solid C-channel along selected surface or polysurface edges.

Rhino 7 Python Editor (IronPython 2.7). Contiguous edges join into one rail.
The C opens off the panel (exterior reveal); the web sits toward the face.
Does not delete the input.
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

XY_TOL = 1e-12


def rotate_xy(x, y, deg):
    """Rotate (x, y) counter-clockwise by deg degrees."""
    rad = math.radians(deg)
    c = math.cos(rad)
    s = math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def flush_profile(pts):
    """Shift so min y is 0: C sits on the exterior side of the surface."""
    min_y = min(p[1] for p in pts)
    return [(p[0], p[1] - min_y) for p in pts]


def c_profile_points(web, flange, thickness, rotation_deg=0.0, flush=False):
    """2D C corners: +x is exterior (off the face), y along the surface normal.

    Origin is the edge. rotation_deg is CCW in that plane (0 = unrotated).
    flush=True sits the nearest face on y=0 (original surface).
    Empty if any size is non-positive or the slot vanishes (web <= 2 * thickness).
    """
    if web <= 0.0 or flange <= 0.0 or thickness <= 0.0:
        return []
    if web <= 2.0 * thickness:
        return []
    hw = web / 2.0
    t = thickness
    f = flange
    pts = [
        (-t, -hw),
        (f, -hw),
        (f, -hw + t),
        (0.0, -hw + t),
        (0.0, hw - t),
        (f, hw - t),
        (f, hw),
        (-t, hw),
    ]
    if abs(rotation_deg) >= XY_TOL:
        pts = [rotate_xy(x, y, rotation_deg) for x, y in pts]
    if flush:
        pts = flush_profile(pts)
    return pts


def _self_check_c_profile():
    """Default cap: 8 pts, centered on y=0, slot opens +x (exterior); reject vanished slot."""
    rx, ry = rotate_xy(1.0, 0.0, 90.0)
    assert abs(rx) < 1e-9 and abs(ry - 1.0) < 1e-9
    pts = c_profile_points(20.0, 25.0, 3.0)
    assert len(pts) == 8
    ys = [p[1] for p in pts]
    assert abs(min(ys) + 10.0) < 1e-9
    assert abs(max(ys) - 10.0) < 1e-9
    xs = [p[0] for p in pts]
    assert abs(min(xs) + 3.0) < 1e-9
    assert abs(max(xs) - 25.0) < 1e-9
    assert abs(pts[3][0]) < 1e-9 and abs(pts[4][0]) < 1e-9
    assert pts[3][0] < pts[1][0]
    assert c_profile_points(20.0, 25.0, 3.0, 0.0) == pts
    pts90 = c_profile_points(20.0, 25.0, 3.0, 90.0)
    assert len(pts90) == 8
    assert pts90 != pts
    flushed = c_profile_points(20.0, 25.0, 3.0, 0.0, True)
    ys_f = [p[1] for p in flushed]
    assert abs(min(ys_f)) < 1e-9
    assert abs(max(ys_f) - 20.0) < 1e-9
    pts90_flush = c_profile_points(20.0, 25.0, 3.0, 90.0, True)
    assert all(p[1] >= -1e-9 for p in pts90_flush)
    assert c_profile_points(20.0, 25.0, 10.0) == []
    assert c_profile_points(0.0, 25.0, 3.0) == []
    assert c_profile_points(20.0, 0.0, 3.0) == []
    assert c_profile_points(20.0, 25.0, 0.0) == []


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _as_ids(result):
        if not result:
            return []
        if isinstance(result, list):
            return result
        return [result]

    def _delete_edge_curves(picked):
        for item in picked:
            rs.DeleteObject(item[0])

    def _point_on_face(face, world_pt, tol):
        p = Rhino.Geometry.Point3d(world_pt[0], world_pt[1], world_pt[2])
        ok, u, v = face.ClosestPoint(p)
        if not ok:
            return False
        if p.DistanceTo(face.PointAt(u, v)) > tol:
            return False
        rel = face.IsPointOnFace(u, v)
        return rel != Rhino.Geometry.PointFaceRelation.Exterior

    def _closest_edge(brep, start_pt):
        pt = Rhino.Geometry.Point3d(start_pt[0], start_pt[1], start_pt[2])
        best_edge = None
        best_d = 1.0e99
        for edge in brep.Edges:
            ok, t = edge.ClosestPoint(pt)
            if not ok:
                continue
            d = pt.DistanceTo(edge.PointAt(t))
            if d < best_d:
                best_d = d
                best_edge = edge
        return best_edge

    def _inward_and_normal(face, start_pt, tangent, eps, tol):
        p = Rhino.Geometry.Point3d(start_pt[0], start_pt[1], start_pt[2])
        ok, u, v = face.ClosestPoint(p)
        if not ok:
            return None, None
        n = face.NormalAt(u, v)
        if n.Length < XY_TOL:
            return None, None
        n.Unitize()
        normal = (n.X, n.Y, n.Z)
        cross = rs.VectorCrossProduct(tangent, normal)
        if rs.VectorLength(cross) < XY_TOL:
            return None, None
        cross = rs.VectorUnitize(cross)

        def step(vec, s):
            return (
                start_pt[0] + vec[0] * s,
                start_pt[1] + vec[1] * s,
                start_pt[2] + vec[2] * s,
            )

        if _point_on_face(face, step(cross, eps), tol):
            return cross, normal
        if _point_on_face(face, step(cross, -eps), tol):
            return rs.VectorScale(cross, -1.0), normal
        return None, None

    def edge_frame(parent_id, curve_id, eps, tol):
        """Origin, inward (face), and normal at the curve start. None if unusable."""
        start_pt = rs.CurveStartPoint(curve_id)
        tangent = rs.CurveTangent(curve_id, rs.CurveDomain(curve_id)[0])
        tangent = rs.VectorUnitize(tangent)
        if not tangent:
            return None
        brep = rs.coercebrep(parent_id)
        if brep is None:
            return None
        edge = _closest_edge(brep, start_pt)
        if edge is None:
            return None
        indices = edge.AdjacentFaces()
        if indices is None or len(indices) < 1:
            return None
        for fi in indices:
            inward, normal = _inward_and_normal(
                brep.Faces[fi], start_pt, tangent, eps, tol)
            if inward:
                return (start_pt, inward, normal)
        return None

    def add_c_profile(origin, outward, normal, web, flange, thickness, rotation_deg,
                      flush):
        """Closed C polyline in the outward-normal plane. Slot opens off the face at 0 deg."""
        pts2d = c_profile_points(web, flange, thickness, rotation_deg, flush)
        if not pts2d:
            return None
        pts = []
        for x, y in pts2d:
            pts.append((
                origin[0] + outward[0] * x + normal[0] * y,
                origin[1] + outward[1] * x + normal[1] * y,
                origin[2] + outward[2] * x + normal[2] * y,
            ))
        pts.append(pts[0])
        return rs.AddPolyline(pts)

    def _joined_rails(curve_ids):
        """Join contiguous edge curves into as few rails as possible."""
        if len(curve_ids) == 1:
            return curve_ids
        joined = rs.JoinCurves(curve_ids, delete_input=True)
        ids = _as_ids(joined)
        if ids:
            return ids
        return curve_ids

    def sweep_c_channel(path_id, parent_id, web, flange, thickness, rotation_deg,
                        flush, layer, eps, tol):
        frame = edge_frame(parent_id, path_id, eps, tol)
        if not frame:
            return
        origin, inward, normal = frame
        outward = rs.VectorScale(inward, -1.0)
        profile = add_c_profile(
            origin, outward, normal, web, flange, thickness, rotation_deg, flush)
        if not profile:
            return
        if rs.IsCurveClosed(path_id):
            sweep = rs.AddSweep1(path_id, [profile], closed=True)
            if not sweep:
                sweep = rs.AddSweep1(path_id, [profile])
        else:
            sweep = rs.AddSweep1(path_id, [profile])
        rs.DeleteObject(profile)
        sweep_ids = _as_ids(sweep)
        if len(sweep_ids) > 1:
            joined_breps = rs.JoinBreps(sweep_ids, tol)
            if joined_breps:
                sweep_ids = _as_ids(joined_breps)
        for obj_id in sweep_ids:
            rs.ObjectLayer(obj_id, layer)

    def generate():
        picked = rs.GetEdgeCurves("Select edge(s) of a surface or polysurface")
        if not picked:
            return

        WEB_MM = 20.0
        FLANGE_MM = 25.0
        THICKNESS_MM = 3.0
        ROTATION_DEG = 90.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        web = rs.GetReal("C web (overall across faces)", WEB_MM * unit_scale)
        if web is None or web <= 0.0:
            _delete_edge_curves(picked)
            return
        flange = rs.GetReal("C flange (onto each face)", FLANGE_MM * unit_scale)
        if flange is None or flange <= 0.0:
            _delete_edge_curves(picked)
            return
        thickness = rs.GetReal("C thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            _delete_edge_curves(picked)
            return
        if web <= 2.0 * thickness:
            print("Web must be greater than twice the thickness.")
            _delete_edge_curves(picked)
            return
        rotation_deg = rs.GetReal("C rotation (degrees)", ROTATION_DEG)
        if rotation_deg is None:
            _delete_edge_curves(picked)
            return
        flush_s = rs.GetString("Flush with original surface", "No", ["Yes", "No"])
        if flush_s is None:
            _delete_edge_curves(picked)
            return
        flush = flush_s.lower() == "yes"

        ensure_layer("C_Channel")
        eps = unit_scale
        tol = sc.doc.ModelAbsoluteTolerance
        parent_id = picked[0][1]
        curve_ids = [item[0] for item in picked]
        rs.EnableRedraw(False)
        for path_id in _joined_rails(curve_ids):
            sweep_c_channel(
                path_id, parent_id, web, flange, thickness, rotation_deg,
                flush, "C_Channel", eps, tol)
            rs.DeleteObject(path_id)
        rs.EnableRedraw(True)
        print("C-channel finished. Layer: C_Channel")


def main():
    _self_check_c_profile()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
