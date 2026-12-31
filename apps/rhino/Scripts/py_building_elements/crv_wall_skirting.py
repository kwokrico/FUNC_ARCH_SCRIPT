# -*- coding: utf-8 -*-
"""Rectangular wall skirting from wall faces and/or floor-level curves.

Rhino 7 Python Editor (IronPython 2.7). Thickness offsets into the room
(face mid-normal, or one point toward the room for curves). Height is
World Z. Does not delete the input.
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

HORIZONTAL_DOT_MAX = 0.9
XY_TOL = 1e-12


def flatten_xy_unit(nx, ny, nz, horizontal_dot_max=HORIZONTAL_DOT_MAX):
    """Unit XY direction from a 3D vector. None if too flat or too short."""
    if abs(nz) > horizontal_dot_max:
        return None
    length = math.sqrt(nx * nx + ny * ny)
    if length < XY_TOL:
        return None
    return (nx / length, ny / length, 0.0)


def room_offset_dir(curve_pt, room_pt):
    """Unit XY from a point on the rail toward the room point."""
    dx = room_pt[0] - curve_pt[0]
    dy = room_pt[1] - curve_pt[1]
    length = math.sqrt(dx * dx + dy * dy)
    if length < XY_TOL:
        return None
    return (dx / length, dy / length, 0.0)


def is_bottom_edge(z0, z1, z_min, tol):
    """True when both ends sit at the face lowest Z."""
    return abs(z0 - z_min) <= tol and abs(z1 - z_min) <= tol


def _same_pt(a, b, tol=1e-9):
    return (abs(a[0] - b[0]) <= tol
            and abs(a[1] - b[1]) <= tol
            and abs(a[2] - b[2]) <= tol)


def strip_loop_points(orig, offset, closed):
    """Closed loop (orig then reversed offset) for a planar strip.

    orig and offset must run the same way. Empty if either side is too short.
    """
    if not orig or not offset or len(orig) < 2 or len(offset) < 2:
        return []
    o = list(orig)
    off = list(offset)
    if closed:
        if len(o) > 1 and _same_pt(o[0], o[-1]):
            o = o[:-1]
        if len(off) > 1 and _same_pt(off[0], off[-1]):
            off = off[:-1]
        if len(o) < 2 or len(off) < 2:
            return []
    loop = o + list(reversed(off))
    if not loop:
        return []
    if not _same_pt(loop[0], loop[-1]):
        loop.append(loop[0])
    return loop


def _self_check_skirting_helpers():
    """XY flatten, room offset, bottom-edge test, and strip loops."""
    assert flatten_xy_unit(0.0, 0.0, 1.0) is None
    east = flatten_xy_unit(1.0, 0.0, 0.0)
    assert east is not None
    assert abs(east[0] - 1.0) < 1e-9 and abs(east[1]) < 1e-9
    d = flatten_xy_unit(3.0, 4.0, 0.0)
    assert d is not None
    assert abs(d[0] - 0.6) < 1e-9 and abs(d[1] - 0.8) < 1e-9
    rd = room_offset_dir((0.0, 0.0, 0.0), (10.0, 0.0, 5.0))
    assert rd is not None
    assert abs(rd[0] - 1.0) < 1e-9 and abs(rd[1]) < 1e-9
    assert room_offset_dir((0.0, 0.0, 0.0), (0.0, 0.0, 10.0)) is None
    assert is_bottom_edge(0.0, 0.0, 0.0, 1e-6)
    assert not is_bottom_edge(0.0, 3.0, 0.0, 1e-6)
    loop = strip_loop_points(
        [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)],
        [(0.0, 1.0, 0.0), (10.0, 1.0, 0.0)],
        False,
    )
    assert loop[0] == (0.0, 0.0, 0.0)
    assert loop[1] == (10.0, 0.0, 0.0)
    assert loop[2] == (10.0, 1.0, 0.0)
    assert loop[3] == (0.0, 1.0, 0.0)
    assert _same_pt(loop[0], loop[-1])
    loop_c = strip_loop_points(
        [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0),
         (0.0, 10.0, 0.0), (0.0, 0.0, 0.0)],
        [(1.0, 1.0, 0.0), (9.0, 1.0, 0.0), (9.0, 9.0, 0.0),
         (1.0, 9.0, 0.0), (1.0, 1.0, 0.0)],
        True,
    )
    assert len(loop_c) == 9
    assert _same_pt(loop_c[0], loop_c[-1])
    assert strip_loop_points([], [], False) == []
    assert strip_loop_points([(0.0, 0.0, 0.0)], [(0.0, 1.0, 0.0)], False) == []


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

    def _delete_ids(obj_ids):
        for obj_id in obj_ids:
            if obj_id and rs.IsObject(obj_id):
                rs.DeleteObject(obj_id)

    def _curve_mid_point(curve_id):
        domain = rs.CurveDomain(curve_id)
        if not domain:
            return None
        return rs.EvaluateCurve(curve_id, (domain[0] + domain[1]) * 0.5)

    def _curve_sample_points(curve_id):
        if rs.IsPolyline(curve_id):
            pts = rs.PolylineVertices(curve_id)
            if pts:
                return [(p[0], p[1], p[2]) for p in pts]
        pts = rs.DivideCurve(curve_id, 16)
        if not pts:
            return []
        out = [(p[0], p[1], p[2]) for p in pts]
        if rs.IsCurveClosed(curve_id) and out and not _same_pt(out[0], out[-1]):
            out.append(out[0])
        return out

    def _offset_dir_for_curve(curve_id, room_pt):
        param = rs.CurveClosestPoint(curve_id, room_pt)
        if param is None:
            pt = rs.CurveStartPoint(curve_id)
        else:
            pt = rs.EvaluateCurve(curve_id, param)
        if not pt:
            return None
        return room_offset_dir(pt, room_pt)

    def _dir_point(curve_id, direction):
        mid = _curve_mid_point(curve_id)
        if not mid:
            mid = rs.CurveStartPoint(curve_id)
        if not mid:
            return None
        return (mid[0] + direction[0], mid[1] + direction[1], mid[2])

    def _join_curve_geoms(geoms, tol):
        if not geoms:
            return []
        if len(geoms) == 1:
            return [geoms[0]]
        joined = Rhino.Geometry.Curve.JoinCurves(geoms, tol)
        if joined:
            return list(joined)
        return geoms

    def _face_mid_normal(face):
        du = face.Domain(0)
        dv = face.Domain(1)
        u = (du.T0 + du.T1) * 0.5
        v = (dv.T0 + dv.T1) * 0.5
        n = face.NormalAt(u, v)
        if n.Length < XY_TOL:
            return None
        n.Unitize()
        return (n.X, n.Y, n.Z)

    def _bottom_edge_geoms(brep, face, z_tol):
        bbox = face.GetBoundingBox(True)
        z_min = bbox.Min.Z
        geoms = []
        for ei in face.AdjacentEdges():
            edge = brep.Edges[ei]
            if edge is None or edge.GetLength() < XY_TOL:
                continue
            if is_bottom_edge(edge.PointAtStart.Z, edge.PointAtEnd.Z, z_min, z_tol):
                dup = edge.DuplicateCurve()
                if dup:
                    geoms.append(dup)
        return geoms

    def rails_from_surface(obj_id, z_tol):
        """(rail_id, xy_dir) pairs. rail_id is a new doc curve on the caller to layer."""
        brep = rs.coercebrep(obj_id)
        if brep is None:
            return []
        out = []
        for face in brep.Faces:
            n = _face_mid_normal(face)
            if not n:
                continue
            xy_dir = flatten_xy_unit(n[0], n[1], n[2])
            if xy_dir is None:
                print("Skipped nearly horizontal face")
                continue
            geoms = _bottom_edge_geoms(brep, face, z_tol)
            if not geoms:
                continue
            for geom in _join_curve_geoms(geoms, z_tol):
                rail_id = sc.doc.Objects.AddCurve(geom)
                if rail_id:
                    out.append((rail_id, xy_dir))
        return out

    def _add_skirting_solid(loop_pts, height, layer):
        if not loop_pts or len(loop_pts) < 4:
            return False
        poly_id = rs.AddPolyline(loop_pts)
        if not poly_id:
            return False
        start = loop_pts[0]
        path_id = rs.AddLine(
            start, (start[0], start[1], start[2] + height))
        if not path_id:
            rs.DeleteObject(poly_id)
            return False
        swept = rs.ExtrudeCurve(poly_id, path_id)
        rs.DeleteObject(path_id)
        rs.DeleteObject(poly_id)
        ok = False
        for obj_id in _as_ids(swept):
            rs.CapPlanarHoles(obj_id)
            rs.ObjectLayer(obj_id, layer)
            ok = True
        return ok

    def build_board(rail_id, direction, thickness, height, keep_rail, layer_solid, layer_crv):
        """Offset rail in World XY and extrude World +Z. False if skipped."""
        dir_pt = _dir_point(rail_id, direction)
        if not dir_pt:
            print("Skipped a run (no offset direction)")
            if keep_rail:
                rs.ObjectLayer(rail_id, layer_crv)
            return False
        offset = rs.OffsetCurve(rail_id, dir_pt, thickness, (0.0, 0.0, 1.0))
        offset_ids = _as_ids(offset)
        if len(offset_ids) != 1:
            print("Skipped a run (offset failed)")
            _delete_ids(offset_ids)
            if keep_rail:
                rs.ObjectLayer(rail_id, layer_crv)
            return False
        orig_pts = _curve_sample_points(rail_id)
        off_pts = _curve_sample_points(offset_ids[0])
        closed = rs.IsCurveClosed(rail_id)
        loop = strip_loop_points(orig_pts, off_pts, closed)
        _delete_ids(offset_ids)
        if keep_rail:
            rs.ObjectLayer(rail_id, layer_crv)
        if not loop:
            print("Skipped a run (could not build strip)")
            return False
        if not _add_skirting_solid(loop, height, layer_solid):
            print("Skipped a run (extrude failed)")
            return False
        return True

    def generate():
        obj_ids = rs.GetObjects(
            "Select wall face(s) and/or base curve(s)",
            rs.filter.curve | rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        curve_ids = []
        srf_ids = []
        for obj_id in obj_ids:
            if rs.IsCurve(obj_id):
                curve_ids.append(obj_id)
            elif rs.IsSurface(obj_id) or rs.IsPolysurface(obj_id):
                srf_ids.append(obj_id)

        room_pt = None
        if curve_ids:
            room_pt = rs.GetPoint("Point toward room")
            if room_pt is None:
                return

        HEIGHT_MM = 120.0
        THICKNESS_MM = 15.0
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        height = rs.GetReal("Skirting height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        thickness = rs.GetReal("Skirting thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return

        ensure_layer("Skirting")
        ensure_layer("CRV")
        z_tol = max(sc.doc.ModelAbsoluteTolerance, unit_scale)
        board_count = 0
        rs.EnableRedraw(False)

        for obj_id in srf_ids:
            for rail_id, xy_dir in rails_from_surface(obj_id, z_tol):
                if build_board(
                        rail_id, xy_dir, thickness, height, True,
                        "Skirting", "CRV"):
                    board_count += 1

        for curve_id in curve_ids:
            xy_dir = _offset_dir_for_curve(curve_id, room_pt)
            if xy_dir is None:
                print("Skipped a run (no XY offset toward room point)")
                continue
            if build_board(
                    curve_id, xy_dir, thickness, height, False,
                    "Skirting", "CRV"):
                board_count += 1

        rs.EnableRedraw(True)
        print("Skirting finished – {} board(s).".format(board_count))
        print("Layers: Skirting | CRV")


def main():
    _self_check_skirting_helpers()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
