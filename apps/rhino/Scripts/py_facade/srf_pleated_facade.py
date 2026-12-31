# -*- coding: utf-8 -*-
"""Folded rectangular-panel facade on a surface or polysurface.

Rhino 7 Python Editor (IronPython 2.7). Vertical 500 mm strips, height split
into five equal bands. Each rectangle folds its top or bottom edge outward
along the face normal so the diamond sits perpendicular to the wall. Fold
depth is 1 at the attraction point and 0 at the flat point. Adjacent strips
are phase-shifted. Skips nearly horizontal faces. Does not delete the input.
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
EDGE_TOL = 1e-9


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


def axis_param(point, attract, flat, tol=EDGE_TOL):
    """Unclamped parameter along attract→flat. 0 at attract, 1 at flat. None if too short."""
    dx = flat[0] - attract[0]
    dy = flat[1] - attract[1]
    dz = flat[2] - attract[2]
    length_sq = dx * dx + dy * dy + dz * dz
    if length_sq <= tol * tol:
        return None
    px = point[0] - attract[0]
    py = point[1] - attract[1]
    pz = point[2] - attract[2]
    return (px * dx + py * dy + pz * dz) / length_sq


def open_factor(point, attract, flat, tol=EDGE_TOL):
    """1 at attract, 0 at flat, clamped. 0 if the axis is degenerate."""
    t = axis_param(point, attract, flat, tol)
    if t is None:
        return 0.0
    if t < 0.0:
        return 1.0
    if t > 1.0:
        return 0.0
    return 1.0 - t


def station_out(strip_i, station_j):
    """True if that horizontal station on this strip folds outward."""
    return (strip_i + station_j) % 2 == 0


def station_depth(strip_i, station_j, midpoint, attract, flat, fold_depth):
    """Outward offset for one strip at one station. 0 if that edge stays on the face."""
    if not station_out(strip_i, station_j):
        return 0.0
    return fold_depth * open_factor(midpoint, attract, flat)


def strip_widths(total, strip_w, tol=EDGE_TOL):
    """Full strip_w runs plus a leftover last strip. Empty if nothing to cover."""
    if strip_w <= 0.0 or total <= tol:
        return []
    n_full = int(math.floor((total + tol) / strip_w))
    leftover = total - n_full * strip_w
    widths = [strip_w] * n_full
    if leftover > tol:
        widths.append(leftover)
    return widths


def strip_edge_ts(t_min, t_max, strip_w, tol=EDGE_TOL):
    """Column-edge t values from strip_widths."""
    widths = strip_widths(t_max - t_min, strip_w, tol)
    if not widths:
        return []
    ts = [t_min]
    for width in widths:
        ts.append(ts[-1] + width)
    return ts


def height_stations(z_min, z_max, n_rows):
    """Inclusive Z stations for n_rows equal bands. Level joints, no Z skew."""
    if n_rows < 1 or z_max <= z_min:
        return []
    step = (z_max - z_min) / float(n_rows)
    return [z_min + j * step for j in range(n_rows + 1)]


def _self_check_pleated_facade():
    """Checkerboard fold, leftover strip, level stations, attract/flat depth."""
    assert station_out(0, 0)
    assert not station_out(1, 0)
    assert not station_out(0, 1)
    assert station_out(1, 1)
    assert station_out(0, 0) != station_out(0, 1)
    assert station_out(0, 0) != station_out(1, 0)
    assert station_out(0, 1) != station_out(1, 1)

    attract = (0.0, 0.0, 0.0)
    flat = (0.0, 0.0, 10.0)
    assert abs(open_factor((0.0, 0.0, 0.0), attract, flat) - 1.0) < 1e-9
    assert abs(open_factor((0.0, 0.0, 5.0), attract, flat) - 0.5) < 1e-9
    assert abs(open_factor((0.0, 0.0, 10.0), attract, flat) - 0.0) < 1e-9
    assert abs(open_factor((0.0, 0.0, -2.0), attract, flat) - 1.0) < 1e-9
    assert abs(open_factor((0.0, 0.0, 12.0), attract, flat) - 0.0) < 1e-9
    assert axis_param(attract, attract, attract) is None
    fold_depth = 150.0
    mid = (0.0, 0.0, 0.0)
    assert abs(station_depth(0, 0, mid, attract, flat, fold_depth) - fold_depth) < 1e-9
    assert abs(station_depth(1, 0, mid, attract, flat, fold_depth) - 0.0) < 1e-9

    widths = strip_widths(2200.0, 500.0)
    assert widths == [500.0, 500.0, 500.0, 500.0, 200.0]
    ts = strip_edge_ts(0.0, 2200.0, 500.0)
    assert len(ts) == 6
    assert abs(ts[-2] - 2000.0) < 1e-9
    assert abs(ts[-1] - 2200.0) < 1e-9
    ts_exact = strip_edge_ts(0.0, 2000.0, 500.0)
    assert len(ts_exact) == 5
    assert abs(ts_exact[-1] - 2000.0) < 1e-9
    assert strip_widths(10.0, 0.0) == []
    assert strip_edge_ts(5.0, 5.0, 500.0) == []

    zs = height_stations(0.0, 10000.0, 5)
    assert len(zs) == 6
    assert abs(zs[0] - 0.0) < 1e-9
    assert abs(zs[1] - 2000.0) < 1e-9
    assert abs(zs[-1] - 10000.0) < 1e-9
    assert height_stations(0.0, 10.0, 0) == []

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

    def face_centroid(brep, bbox):
        """Face centroid, falling back to bbox centre."""
        props = Rhino.Geometry.AreaMassProperties.Compute(brep)
        if props is not None:
            return props.Centroid
        return Rhino.Geometry.Point3d(
            (bbox[0][0] + bbox[6][0]) * 0.5,
            (bbox[0][1] + bbox[6][1]) * 0.5,
            (bbox[0][2] + bbox[6][2]) * 0.5)

    def contour_curves_on_plane(brep, origin, normal):
        """Intersection curves of brep with a plane."""
        plane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(origin[0], origin[1], origin[2]),
            Rhino.Geometry.Vector3d(normal[0], normal[1], normal[2]))
        crvs = Rhino.Geometry.Brep.CreateContourCurves(brep, plane)
        if not crvs:
            return []
        return list(crvs)

    def point_on_curves_at_t(crvs, fd, t, mid, tol):
        """Point on Z-contours whose facade projection is t. Closest to mid if many."""
        vplane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(fd[0] * t, fd[1] * t, 0.0),
            Rhino.Geometry.Vector3d(fd[0], fd[1], 0.0))
        hits = []
        for crv in crvs:
            events = Rhino.Geometry.Intersect.Intersection.CurvePlane(
                crv, vplane, tol)
            if not events:
                continue
            for ev in events:
                hits.append(ev.PointA)
        if not hits:
            return None
        if len(hits) == 1:
            return hits[0]
        best = hits[0]
        best_d = best.DistanceTo(mid)
        for pt in hits[1:]:
            d = pt.DistanceTo(mid)
            if d < best_d:
                best = pt
                best_d = d
        return best

    def closest_on_face(brep, mid, fd, t, z):
        """Pull a (t, z) guess onto the face when a contour misses."""
        t_mid = project_t((mid.X, mid.Y, mid.Z), fd)
        dt = t - t_mid
        guess = Rhino.Geometry.Point3d(
            mid.X + fd[0] * dt,
            mid.Y + fd[1] * dt,
            z)
        return brep.ClosestPoint(guess)

    def sample_point(brep, crvs, mid, fd, t, z, tol):
        """World point on the face at facade t and World Z."""
        pt = point_on_curves_at_t(crvs, fd, t, mid, tol)
        if pt is not None:
            return pt
        return closest_on_face(brep, mid, fd, t, z)

    def offset_along_normal(pt, normal, dist):
        return (
            pt.X + normal[0] * dist,
            pt.Y + normal[1] * dist,
            pt.Z + normal[2] * dist,
        )

    def midpoint_xyz(a, b):
        """On-face midpoint of a horizontal panel edge."""
        return (
            (a.X + b.X) * 0.5,
            (a.Y + b.Y) * 0.5,
            (a.Z + b.Z) * 0.5,
        )

    def add_quad(a, b, c, d, layer):
        """Planar quad; skip if AddSrfPt fails."""
        obj_id = rs.AddSrfPt([a, b, c, d])
        if not obj_id:
            return False
        rs.ObjectLayer(obj_id, layer)
        return True

    def generate_pleated_facade():
        obj_ids = rs.GetObjects(
            "Select surface(s) or polysurface(s) for pleated facade",
            rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        attract = rs.GetPoint("Attraction point (most open)")
        if attract is None:
            return
        flat = rs.GetPoint("Flat point (most closed)")
        if flat is None:
            return
        attract = (attract[0], attract[1], attract[2])
        flat = (flat[0], flat[1], flat[2])
        if axis_param(attract, attract, flat) is None:
            print("Attraction and flat points are coincident")
            return

        STRIP_WIDTH_MM = 500.0
        FOLD_DEPTH_MM = 150.0
        ROW_COUNT = 5

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        strip_w = rs.GetReal("Strip width", STRIP_WIDTH_MM * unit_scale)
        if strip_w is None or strip_w <= 0.0:
            return
        fold_depth = rs.GetReal("Fold depth", FOLD_DEPTH_MM * unit_scale)
        if fold_depth is None or fold_depth < 0.0:
            return
        n_rows = rs.GetInteger("Height bands", ROW_COUNT, 1, 50)
        if n_rows is None or n_rows < 1:
            return

        layer = "FacadePleat"
        ensure_layer(layer)
        rs.EnableRedraw(False)
        tol = sc.doc.ModelAbsoluteTolerance
        panel_count = 0
        exploded = []

        try:
            for obj_id in obj_ids:
                is_polysrf = rs.IsPolysurface(obj_id)
                if is_polysrf:
                    face_ids = rs.ExplodePolysurfaces(obj_id, False)
                    if not face_ids:
                        continue
                    exploded.extend(face_ids)
                else:
                    face_ids = [obj_id]

                for srf_id in face_ids:
                    n_out = face_mid_normal(srf_id)
                    if not n_out:
                        continue
                    fd = facade_dir_from_normal(n_out[0], n_out[1], n_out[2])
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
                    ts = strip_edge_ts(t_min, t_max, strip_w, tol)
                    zs = height_stations(z_min, z_max, n_rows)
                    if len(ts) < 2 or len(zs) < 2:
                        continue

                    n_stations = len(zs)
                    n_edges = len(ts)
                    n_strips = n_edges - 1
                    mid = face_centroid(brep, bbox)
                    face_pt = [[None] * n_stations for _unused in ts]

                    for j, z in enumerate(zs):
                        crvs = contour_curves_on_plane(
                            brep, (0.0, 0.0, z), (0.0, 0.0, 1.0))
                        for e, t in enumerate(ts):
                            pt = sample_point(brep, crvs, mid, fd, t, z, tol)
                            if pt is not None:
                                face_pt[e][j] = pt

                    for i in range(n_strips):
                        for j in range(n_rows):
                            p00 = face_pt[i][j]
                            p10 = face_pt[i + 1][j]
                            p11 = face_pt[i + 1][j + 1]
                            p01 = face_pt[i][j + 1]
                            if None in (p00, p10, p11, p01):
                                continue
                            d0 = station_depth(
                                i, j, midpoint_xyz(p00, p10),
                                attract, flat, fold_depth)
                            d1 = station_depth(
                                i, j + 1, midpoint_xyz(p01, p11),
                                attract, flat, fold_depth)
                            left0 = offset_along_normal(p00, n_out, d0)
                            right0 = offset_along_normal(p10, n_out, d0)
                            right1 = offset_along_normal(p11, n_out, d1)
                            left1 = offset_along_normal(p01, n_out, d1)
                            if add_quad(left0, right0, right1, left1, layer):
                                panel_count += 1
        finally:
            if exploded:
                rs.DeleteObjects(exploded)
            rs.EnableRedraw(True)

        print("Pleated facade finished – {} panel(s).".format(panel_count))
        print("Layer: FacadePleat")


def main():
    _self_check_pleated_facade()
    print("pleated facade self-check passed")
    if HAS_RHINO:
        generate_pleated_facade()


if __name__ == "__main__":
    main()
