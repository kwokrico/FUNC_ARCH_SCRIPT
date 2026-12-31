# -*- coding: utf-8 -*-
"""Rigid planar panel grid on a surface or polysurface.

Rhino 7 Python Editor (IronPython 2.7). Splits faces with World-Z and plumb
cutting planes (not UV iso-curves), then flattens each piece to a best-fit
plane. Gaps on curved faces are the glass joint. Skips nearly horizontal
faces. Does not delete the input.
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
PANEL_WIDTH_MM = 1500.0
PANEL_HEIGHT_MM = 4200.0
MIN_AREA_MM2 = 1.0


def interior_splits(v_min, v_max, step):
    """Cut values strictly between v_min and v_max, spaced by step."""
    if step <= 0.0 or v_max <= v_min:
        return []
    vals = []
    v = v_min + step
    while v < v_max - 1e-9:
        vals.append(v)
        v += step
    return vals


def facade_dir_from_normal(nx, ny, nz):
    """Unit vector along the facade (World Z cross normal). None if too flat."""
    if abs(nz) > HORIZONTAL_DOT_MAX:
        return None
    fx = -ny
    fy = nx
    length = math.sqrt(fx * fx + fy * fy)
    if length < XY_TOL:
        return None
    return (fx / length, fy / length, 0.0)


def project_t(point, direction, origin=(0.0, 0.0, 0.0)):
    """Scalar projection of point onto direction from origin."""
    return ((point[0] - origin[0]) * direction[0]
            + (point[1] - origin[1]) * direction[1]
            + (point[2] - origin[2]) * direction[2])


def t_range_from_corners(corners, direction):
    """Min/max projection of bbox corners onto direction."""
    ts = [project_t(p, direction) for p in corners]
    return min(ts), max(ts)


def _self_check_panel_grid():
    """Interior splits for 4200 x 1500 panels; facade dir on a wall normal."""
    zs = interior_splits(0.0, 10000.0, 4200.0)
    assert zs == [4200.0, 8400.0]
    ts = interior_splits(0.0, 4500.0, 1500.0)
    assert ts == [1500.0, 3000.0]
    assert interior_splits(0.0, 1000.0, 1500.0) == []
    assert abs(PANEL_WIDTH_MM * 0.001 - 1.5) < 1e-12
    assert abs(PANEL_HEIGHT_MM * 0.001 - 4.2) < 1e-12
    assert facade_dir_from_normal(0.0, 0.0, 1.0) is None
    fd = facade_dir_from_normal(1.0, 0.0, 0.0)
    assert fd is not None
    assert abs(fd[0]) < 1e-9 and abs(fd[1] - 1.0) < 1e-9
    corners = [
        (0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 4.0, 0.0), (10.0, 4.0, 0.0),
        (0.0, 0.0, 8.0), (10.0, 0.0, 8.0), (0.0, 4.0, 8.0), (10.0, 4.0, 8.0),
    ]
    t0, t1 = t_range_from_corners(corners, (0.0, 1.0, 0.0))
    assert abs(t0 - 0.0) < 1e-9 and abs(t1 - 4.0) < 1e-9


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def face_z_range(srf_id):
        """World-Z extent from the axis-aligned bounding box."""
        bbox = rs.BoundingBox(srf_id)
        if not bbox:
            return None, None
        zs = [pt[2] for pt in bbox]
        return min(zs), max(zs)

    def face_mid_normal(srf_id):
        du = rs.SurfaceDomain(srf_id, 0)
        dv = rs.SurfaceDomain(srf_id, 1)
        u = (du[0] + du[1]) * 0.5
        v = (dv[0] + dv[1]) * 0.5
        n = rs.SurfaceNormal(srf_id, (u, v))
        if not n:
            return None
        return rs.VectorUnitize(n)

    def contour_curves_on_plane(brep, origin, normal):
        """Intersection curves of brep with a plane."""
        plane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(origin[0], origin[1], origin[2]),
            Rhino.Geometry.Vector3d(normal[0], normal[1], normal[2]))
        crvs = Rhino.Geometry.Brep.CreateContourCurves(brep, plane)
        if not crvs:
            return []
        return list(crvs)

    def split_brep_with_curves(brep, curves, tol):
        """Successive Face.Split; pieces that a curve misses are kept."""
        pieces = [brep.Duplicate()]
        for crv in curves:
            if crv is None:
                continue
            splitter = crv.DuplicateCurve()
            next_pieces = []
            for piece in pieces:
                if piece is None or piece.Faces.Count == 0:
                    continue
                split = piece.Faces[0].Split([splitter], tol)
                if split is not None and split.Faces.Count > 1:
                    for i in range(split.Faces.Count):
                        dup = split.Faces[i].DuplicateFace(False)
                        if dup:
                            next_pieces.append(dup)
                else:
                    next_pieces.append(piece)
            pieces = next_pieces
        return pieces

    def flatten_piece(piece, min_area, tol):
        """Best-fit planar breps from a split face. None if too small."""
        amp = Rhino.Geometry.AreaMassProperties.Compute(piece)
        if amp is None or amp.Area < min_area:
            return None
        pts = []
        for i in range(piece.Vertices.Count):
            loc = piece.Vertices[i].Location
            pts.append((loc.X, loc.Y, loc.Z))
        if len(pts) < 3:
            return None
        plane = rs.PlaneFitFromPoints(pts)
        if not plane:
            return None
        rh_plane = rs.coerceplane(plane)
        borders = piece.DuplicateNakedEdgeCurves(True, True)
        if not borders:
            return None
        joined = Rhino.Geometry.Curve.JoinCurves(borders, tol)
        if not joined:
            joined = borders
        projected = []
        for crv in joined:
            proj = Rhino.Geometry.Curve.ProjectToPlane(crv, rh_plane)
            if proj:
                projected.append(proj)
        if not projected:
            return None
        planar = Rhino.Geometry.Brep.CreatePlanarBreps(projected, tol)
        if not planar:
            return None
        return list(planar)

    def generate_planar_panel_grid():
        obj_ids = rs.GetObjects(
            "Select surface(s) or polysurface(s) for planar panel grid",
            rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        panel_w = rs.GetReal("Panel width", PANEL_WIDTH_MM * unit_scale)
        if panel_w is None or panel_w <= 0.0:
            return
        panel_h = rs.GetReal("Panel height", PANEL_HEIGHT_MM * unit_scale)
        if panel_h is None or panel_h <= 0.0:
            return

        ensure_layer("Panel")
        ensure_layer("CRV")
        rs.EnableRedraw(False)
        tol = sc.doc.ModelAbsoluteTolerance
        min_area = MIN_AREA_MM2 * unit_scale * unit_scale
        panel_count = 0

        for obj_id in obj_ids:
            is_polysrf = rs.IsPolysurface(obj_id)
            face_ids = rs.ExplodePolysurfaces(obj_id) if is_polysrf else [obj_id]
            for srf_id in face_ids:
                n = face_mid_normal(srf_id)
                if not n:
                    continue
                fd = facade_dir_from_normal(n[0], n[1], n[2])
                if fd is None:
                    print("Skipped nearly horizontal face")
                    continue
                brep = rs.coercebrep(srf_id)
                if not brep or brep.Faces.Count == 0:
                    continue
                bbox = rs.BoundingBox(srf_id)
                if not bbox:
                    continue
                corners = [(p[0], p[1], p[2]) for p in bbox]
                z_min, z_max = face_z_range(srf_id)
                if z_min is None or z_max - z_min <= tol:
                    continue
                t_min, t_max = t_range_from_corners(corners, fd)

                splitter_crvs = []
                for z in interior_splits(z_min, z_max, panel_h):
                    for crv in contour_curves_on_plane(
                            brep, (0.0, 0.0, z), (0.0, 0.0, 1.0)):
                        path_id = sc.doc.Objects.AddCurve(crv)
                        if path_id:
                            rs.ObjectLayer(path_id, "CRV")
                        splitter_crvs.append(crv)
                for t in interior_splits(t_min, t_max, panel_w):
                    origin = (fd[0] * t, fd[1] * t, 0.0)
                    for crv in contour_curves_on_plane(brep, origin, fd):
                        path_id = sc.doc.Objects.AddCurve(crv)
                        if path_id:
                            rs.ObjectLayer(path_id, "CRV")
                        splitter_crvs.append(crv)

                pieces = split_brep_with_curves(brep, splitter_crvs, tol)
                for piece in pieces:
                    planar_breps = flatten_piece(piece, min_area, tol)
                    if not planar_breps:
                        continue
                    for planar in planar_breps:
                        obj = sc.doc.Objects.AddBrep(planar)
                        if obj:
                            rs.ObjectLayer(obj, "Panel")
                            panel_count += 1

        rs.EnableRedraw(True)
        print("Planar panel grid finished – {} pane(s).".format(panel_count))
        print("Layers: Panel | CRV")


def main():
    _self_check_panel_grid()
    print("panel grid self-check passed")
    if HAS_RHINO:
        generate_planar_panel_grid()


if __name__ == "__main__":
    main()
