# -*- coding: utf-8 -*-
"""Louvre blades from a surface or polysurface.

Rhino 7 Python Editor (IronPython 2.7). Pick faces; intersect with World-Z
or plumb cutting planes; sweep a rectangular blade along each contour.
Skips nearly horizontal faces. Does not delete the input.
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
SPACING_MM = 150.0
DEPTH_MM = 150.0
THICKNESS_MM = 20.0


def spaced_values(v_min, v_max, spacing):
    """Inclusive start, step spacing, last value <= v_max."""
    if spacing <= 0.0 or v_max < v_min:
        return []
    vals = []
    n = int(math.floor((v_max - v_min) / float(spacing))) + 1
    for i in range(n):
        v = v_min + i * spacing
        if v > v_max + 1e-9:
            break
        vals.append(v)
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


def _self_check_louvre_helpers():
    """Spacing, facade direction, and bbox projection."""
    zs = spaced_values(0.0, 1000.0, 150.0)
    assert zs[0] == 0.0
    assert abs(zs[1] - 150.0) < 1e-9
    assert abs(zs[-1] - 900.0) < 1e-9 or abs(zs[-1] - 1000.0) < 1e-9
    assert all(z <= 1000.0 + 1e-9 for z in zs)
    assert spaced_values(0.0, 10.0, 0.0) == []
    assert abs(SPACING_MM * 0.001 - 0.15) < 1e-12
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

    def _as_ids(result):
        if not result:
            return []
        if isinstance(result, list):
            return result
        return [result]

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

    def create_louvre_profile(curve, surface, thickness, depth, tilt_deg):
        """Rectangle centered on the path; depth along the surface normal."""
        start_pt = rs.CurveStartPoint(curve)
        tangent = rs.CurveTangent(curve, rs.CurveDomain(curve)[0])
        tangent = rs.VectorUnitize(tangent)
        if not tangent:
            return None
        param = rs.SurfaceClosestPoint(surface, start_pt)
        srf_normal = rs.SurfaceNormal(surface, param)
        x_axis = rs.VectorUnitize(rs.VectorCrossProduct(tangent, srf_normal))
        if not x_axis:
            return None
        y_axis = rs.VectorUnitize(rs.VectorCrossProduct(x_axis, tangent))
        if abs(tilt_deg) > 1e-9:
            x_axis = rs.VectorRotate(x_axis, tilt_deg, tangent)
            y_axis = rs.VectorRotate(y_axis, tilt_deg, tangent)
        origin = (
            start_pt[0] - x_axis[0] * (thickness / 2.0) - y_axis[0] * (depth / 2.0),
            start_pt[1] - x_axis[1] * (thickness / 2.0) - y_axis[1] * (depth / 2.0),
            start_pt[2] - x_axis[2] * (thickness / 2.0) - y_axis[2] * (depth / 2.0),
        )
        plane = rs.PlaneFromFrame(origin, x_axis, y_axis)
        return rs.AddRectangle(plane, thickness, depth)

    def sweep_blade(path_id, surface_id, thickness, depth, tilt_deg, layer):
        rs.ObjectLayer(path_id, "CRV")
        profile = create_louvre_profile(
            path_id, surface_id, thickness, depth, tilt_deg)
        if not profile:
            return
        sweep = rs.AddSweep1(path_id, [profile])
        rs.DeleteObject(profile)
        for obj_id in _as_ids(sweep):
            rs.ObjectLayer(obj_id, layer)

    def generate_louvre():
        obj_ids = rs.GetObjects(
            "Select surface(s) or polysurface(s) for louvres",
            rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        direction = rs.GetString(
            "Blade direction", "Horizontal", ["Horizontal", "Vertical"])
        if direction is None:
            return
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        spacing = rs.GetReal("Blade spacing", SPACING_MM * unit_scale)
        if spacing is None or spacing <= 0.0:
            return
        depth = rs.GetReal("Blade depth", DEPTH_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        thickness = rs.GetReal("Blade thickness", THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        tilt_deg = rs.GetReal("Blade tilt (degrees)", 0.0)
        if tilt_deg is None:
            return

        ensure_layer("Louvre")
        ensure_layer("CRV")
        rs.EnableRedraw(False)
        blade_count = 0
        vertical = direction.lower() == "vertical"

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
                planes = []
                if vertical:
                    t_min, t_max = t_range_from_corners(corners, fd)
                    for t in spaced_values(t_min, t_max, spacing):
                        origin = (fd[0] * t, fd[1] * t, 0.0)
                        planes.append((origin, fd))
                else:
                    z_min, z_max = face_z_range(srf_id)
                    if z_min is None:
                        continue
                    for z in spaced_values(z_min, z_max, spacing):
                        planes.append(((0.0, 0.0, z), (0.0, 0.0, 1.0)))

                for origin, normal in planes:
                    for crv in contour_curves_on_plane(brep, origin, normal):
                        path_id = sc.doc.Objects.AddCurve(crv)
                        if not path_id:
                            continue
                        sweep_blade(
                            path_id, srf_id, thickness, depth, tilt_deg, "Louvre")
                        blade_count += 1

        rs.EnableRedraw(True)
        print("Louvre finished – {} blade path(s).".format(blade_count))
        print("Layers: Louvre | CRV")


def main():
    _self_check_louvre_helpers()
    print("louvre helpers self-check passed")
    if HAS_RHINO:
        generate_louvre()


if __name__ == "__main__":
    main()
