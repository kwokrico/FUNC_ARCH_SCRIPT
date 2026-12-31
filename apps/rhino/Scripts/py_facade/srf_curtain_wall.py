# -*- coding: utf-8 -*-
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


def world_z_bands(z_min, z_max, max_glass_h, spandrel_h):
    """Stack vision + spandrel along World Z.

    Returns (transom_zs, bands):
    - transom_zs: interior Z values (not z_min / z_max)
    - bands: list of (z0, z1, kind) with kind 'Glass' or 'Spandrel'
      Spandrel sits at the top of each floor module.
    """
    height = z_max - z_min
    if height <= 0.0:
        return [], []

    module_h = max_glass_h + spandrel_h
    n_floors = max(1, int(math.ceil(height / module_h)))
    actual_module_h = height / float(n_floors)
    actual_spandrel = min(spandrel_h, actual_module_h * 0.95)
    actual_vision = actual_module_h - actual_spandrel
    v_div_per_floor = max(1, int(math.ceil(actual_vision / max_glass_h)))
    vision_step = actual_vision / float(v_div_per_floor)

    transom_zs = []
    bands = []
    for f in range(n_floors):
        z_bot = z_min + f * actual_module_h
        z_top = z_min + (f + 1) * actual_module_h
        z_spandrel = z_top - actual_spandrel

        for j in range(v_div_per_floor):
            t0 = z_bot + j * vision_step
            t1 = z_bot + (j + 1) * vision_step
            bands.append((t0, t1, "Glass"))
            if j > 0:
                transom_zs.append(t0)

        bands.append((z_spandrel, z_top, "Spandrel"))
        transom_zs.append(z_spandrel)
        if f < n_floors - 1:
            transom_zs.append(z_top)

    return transom_zs, bands


def _self_check_world_z_bands():
    """Assert two-floor stacking: spandrel at module top, no end transoms."""
    z_min = 0.0
    z_max = 10000.0
    max_glass_h = 4200.0
    spandrel_h = 800.0
    transoms, bands = world_z_bands(z_min, z_max, max_glass_h, spandrel_h)

    def almost(a, b):
        return abs(a - b) < 1e-9

    assert z_min not in transoms
    assert z_max not in transoms
    assert not any(almost(z, z_min) or almost(z, z_max) for z in transoms)

    glass = [b for b in bands if b[2] == "Glass"]
    spandrel = [b for b in bands if b[2] == "Spandrel"]
    assert len(spandrel) == 2
    assert len(glass) == 2

    # Floor 0: vision 0-4200, spandrel 4200-5000 (top of module)
    assert almost(glass[0][0], 0.0) and almost(glass[0][1], 4200.0)
    assert almost(spandrel[0][0], 4200.0) and almost(spandrel[0][1], 5000.0)
    # Floor 1: vision 5000-9200, spandrel 9200-10000
    assert almost(glass[1][0], 5000.0) and almost(glass[1][1], 9200.0)
    assert almost(spandrel[1][0], 9200.0) and almost(spandrel[1][1], 10000.0)

    assert any(almost(z, 4200.0) for z in transoms)
    assert any(almost(z, 5000.0) for z in transoms)
    assert any(almost(z, 9200.0) for z in transoms)

    assert classify_panel_z(2100.0, bands) == "Glass"
    assert classify_panel_z(4600.0, bands) == "Spandrel"
    assert classify_panel_z(7100.0, bands) == "Glass"
    assert classify_panel_z(9600.0, bands) == "Spandrel"


def unique_sorted_zs(values, tol):
    """Drop duplicate Z values within tol."""
    if not values:
        return []
    ordered = sorted(values)
    out = [ordered[0]]
    for z in ordered[1:]:
        if abs(z - out[-1]) > tol:
            out.append(z)
    return out


def classify_panel_z(z_c, bands):
    """Return 'Glass' or 'Spandrel' for a centroid Z, or None if outside."""
    for z0, z1, kind in bands:
        lo = min(z0, z1)
        hi = max(z0, z1)
        if lo <= z_c <= hi:
            return kind
    return None


if HAS_RHINO:

    def create_aligned_profile(curve, surface, width, depth):
        """Rectangular profile with depth perpendicular to the surface face."""
        start_pt = rs.CurveStartPoint(curve)
        tangent = rs.CurveTangent(curve, rs.CurveDomain(curve)[0])
        param = rs.SurfaceClosestPoint(surface, start_pt)
        srf_normal = rs.SurfaceNormal(surface, param)
        x_axis = rs.VectorUnitize(rs.VectorCrossProduct(tangent, srf_normal))
        y_axis = rs.VectorUnitize(rs.VectorCrossProduct(x_axis, tangent))
        plane = rs.PlaneFromFrame(start_pt, x_axis, y_axis)
        return rs.AddRectangle(plane, -width / 2.0, -depth / 2.0)

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def sweep_along(path_id, surface_id, width, depth, sweep_layer, closed=False):
        """Sweep a rectangular profile along a path curve already in the doc."""
        rs.ObjectLayer(path_id, "CRV")
        profile = create_aligned_profile(path_id, surface_id, width, depth)
        if not profile:
            return
        if closed:
            sweep = rs.AddSweep1(path_id, [profile], closed=True)
        else:
            sweep = rs.AddSweep1(path_id, [profile])
        if sweep:
            rs.ObjectLayer(sweep, sweep_layer)
        rs.DeleteObject(profile)

    def face_z_range(srf_id):
        """World-Z extent from the axis-aligned bounding box."""
        bbox = rs.BoundingBox(srf_id)
        if not bbox:
            return None, None
        zs = [pt[2] for pt in bbox]
        return min(zs), max(zs)

    def contour_curves_at_z(brep, z):
        """Intersection curves of brep with World XY at Z."""
        plane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(0.0, 0.0, z),
            Rhino.Geometry.Vector3d.ZAxis)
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

    def add_classified_panels(pieces, bands, min_area):
        """Add split faces as Glass / Spandrel from centroid Z."""
        for piece in pieces:
            amp = Rhino.Geometry.AreaMassProperties.Compute(piece)
            if amp is None or amp.Area < min_area:
                continue
            kind = classify_panel_z(amp.Centroid.Z, bands)
            if not kind:
                continue
            obj_id = sc.doc.Objects.AddBrep(piece)
            if obj_id:
                rs.ObjectLayer(obj_id, kind)

    def generate_curtain_wall_polysrf():
        obj_ids = rs.GetObjects("Select surface(s) or polysurface(s) for curtain wall",
                               rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        STANDARD_GLASS_W_MM = 1500.0
        STANDARD_GLASS_H_MM = 4200.0
        SPANDREL_H_MM = 800.0
        MULLION_W_MM = 100.0
        MULLION_D_MM = 200.0
        FRAME_W_MM = 200.0
        FRAME_D_MM = 300.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        max_glass_w = rs.GetReal("Max glass width", STANDARD_GLASS_W_MM * unit_scale)
        if max_glass_w is None or max_glass_w <= 0.0:
            return
        max_glass_h = rs.GetReal("Max glass height", STANDARD_GLASS_H_MM * unit_scale)
        if max_glass_h is None or max_glass_h <= 0.0:
            return
        spandrel_h = rs.GetReal("Spandrel height", SPANDREL_H_MM * unit_scale)
        if spandrel_h is None or spandrel_h <= 0.0:
            return

        mullion_w = MULLION_W_MM * unit_scale
        mullion_d = MULLION_D_MM * unit_scale
        frame_w = FRAME_W_MM * unit_scale
        frame_d = FRAME_D_MM * unit_scale

        ensure_layer("Frame")
        ensure_layer("Mullion")
        ensure_layer("Transom")
        ensure_layer("Glass")
        ensure_layer("Spandrel")
        ensure_layer("CRV")

        rs.EnableRedraw(False)
        tol = sc.doc.ModelAbsoluteTolerance
        min_area = 1.0 * unit_scale * unit_scale

        for obj_id in obj_ids:
            is_polysrf = rs.IsPolysurface(obj_id)
            face_ids = rs.ExplodePolysurfaces(obj_id) if is_polysrf else [obj_id]

            for srf_id in face_ids:
                brep = rs.coercebrep(srf_id)
                if not brep or brep.Faces.Count == 0:
                    continue

                face = brep.Faces[0]
                success, srf_width, srf_height = face.GetSurfaceSize()
                if not success:
                    srf_width = rs.SurfaceDomain(srf_id, 0)[1] - rs.SurfaceDomain(srf_id, 0)[0]
                    srf_height = rs.SurfaceDomain(srf_id, 1)[1] - rs.SurfaceDomain(srf_id, 1)[0]

                domain_u = rs.SurfaceDomain(srf_id, 0)
                domain_v = rs.SurfaceDomain(srf_id, 1)
                u_len = domain_u[1] - domain_u[0]
                v_len = domain_v[1] - domain_v[0]

                mid_v = (domain_v[0] + domain_v[1]) * 0.5
                mid_u = (domain_u[0] + domain_u[1]) * 0.5
                pt_u0 = rs.EvaluateSurface(srf_id, domain_u[0], mid_v)
                pt_u1 = rs.EvaluateSurface(srf_id, domain_u[1], mid_v)
                pt_v0 = rs.EvaluateSurface(srf_id, mid_u, domain_v[0])
                pt_v1 = rs.EvaluateSurface(srf_id, mid_u, domain_v[1])
                u_is_vertical = abs(pt_u1[2] - pt_u0[2]) > abs(pt_v1[2] - pt_v0[2])

                if u_is_vertical:
                    horiz_domain = domain_v
                    horiz_len = v_len
                    physical_width = srf_height
                else:
                    horiz_domain = domain_u
                    horiz_len = u_len
                    physical_width = srf_width

                z_min, z_max = face_z_range(srf_id)
                if z_min is None or z_max - z_min <= tol:
                    continue
                physical_height = z_max - z_min

                h_div = max(1, int(math.ceil(physical_width / max_glass_w)))
                horiz_step = horiz_len / float(h_div)

                transom_zs, bands = world_z_bands(
                    z_min, z_max, max_glass_h, spandrel_h)
                transom_zs = unique_sorted_zs(transom_zs, tol)
                n_floors = len([b for b in bands if b[2] == "Spandrel"])
                sp_bands = [b for b in bands if b[2] == "Spandrel"]
                actual_spandrel = (sp_bands[0][1] - sp_bands[0][0]) if sp_bands else 0.0
                # Floor vision height = first-floor glass span (may be several panes)
                first_sp = sp_bands[0][0] if sp_bands else z_max
                actual_vision = first_sp - z_min

                print("Face {:.1f} x {:.1f} | Floors: {} | Vision: {:.1f} | Spandrel: {:.1f}".format(
                    physical_width, physical_height,
                    n_floors, actual_vision, actual_spandrel))

                # 1. Outer Frame
                border_curves = rs.DuplicateSurfaceBorder(srf_id)
                if border_curves:
                    if len(border_curves) == 1:
                        joined_border = border_curves[0]
                    else:
                        joined = rs.JoinCurves(border_curves, delete_input=True)
                        joined_border = joined[0] if joined else None
                    if joined_border:
                        sweep_along(joined_border, srf_id, frame_w, frame_d, "Frame", closed=True)

                splitter_crvs = []

                # 2. Vertical Mullions (UV iso-curves in the width direction)
                for i in range(1, h_div):
                    t = horiz_domain[0] + i * horiz_step
                    if u_is_vertical:
                        iso = rs.ExtractIsoCurve(srf_id, [domain_u[0], t], 0)
                    else:
                        iso = rs.ExtractIsoCurve(srf_id, [t, domain_v[0]], 1)
                    if not iso:
                        continue
                    path_crv = iso[0]
                    sweep_along(path_crv, srf_id, mullion_w, mullion_d, "Mullion")
                    geom = rs.coercecurve(path_crv)
                    if geom:
                        splitter_crvs.append(geom)

                # 3. Transoms at constant World Z
                for z in transom_zs:
                    for crv in contour_curves_at_z(brep, z):
                        path_id = sc.doc.Objects.AddCurve(crv)
                        if not path_id:
                            continue
                        sweep_along(path_id, srf_id, mullion_w, mullion_d, "Transom")
                        splitter_crvs.append(crv)

                # 4. Glass / Spandrel from split faces, classified by centroid Z
                pieces = split_brep_with_curves(brep, splitter_crvs, tol)
                add_classified_panels(pieces, bands, min_area)

        rs.EnableRedraw(True)
        print("Curtain wall finished – horizontal divisions follow World Z.")
        print("Layers: Frame | Mullion | Transom | Glass | Spandrel | CRV")


def main():
    _self_check_world_z_bands()
    print("world_z_bands self-check passed")
    if HAS_RHINO:
        generate_curtain_wall_polysrf()


if __name__ == "__main__":
    main()
