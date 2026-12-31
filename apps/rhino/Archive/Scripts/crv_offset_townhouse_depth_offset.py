# -*- coding: utf-8 -*-
"""Successive townhouse depth offsets of a curve or polycurve.

Rhino 7 Python Editor (IronPython 2.7). Each step offsets the previous
result by 25000 mm, 18000 mm, 25000 mm, 25000 mm, then 18000 mm
(25 m, 18 m, 25 m, 25 m, 18 m) in a millimetre model. The picked
point chooses the side. Does not delete the input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    import Rhino
    import scriptcontext as sc
    import System
    import System.Drawing
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None
    Rhino = None
    sc = None
    System = None

# Millimetres. Each value is the depth of that band, measured from the previous curve.
MM_PER_M = 1000.0
DEPTH_STEPS_MM = (25000.0, 18000.0, 25000.0, 25000.0, 18000.0)
PARENT_LAYER = "Townhouse_Offset"
XY_TOL = 1e-12
LAYER_COLORS = (
    (220, 80, 60),
    (230, 150, 40),
    (60, 140, 80),
    (40, 110, 180),
    (120, 70, 160),
)


def cumulative_offset_distances(steps):
    """Running sum of each positive step. Empty if any step is not positive."""
    if not steps:
        return []
    total = 0.0
    out = []
    for step in steps:
        if step <= 0.0:
            return []
        total += step
        out.append(total)
    return out


def plane_left_sign(tangent, to_pick, plane_normal):
    """+1 when to_pick is left of tangent about plane_normal, else -1.

    Left matches Rhino Curve.Offset: positive distance is left of the
    curve relative to the plane normal. None if the side cannot be told.
    """
    tx, ty, tz = tangent
    nx, ny, nz = plane_normal
    lx = ny * tz - nz * ty
    ly = nz * tx - nx * tz
    lz = nx * ty - ny * tx
    length = math.sqrt(lx * lx + ly * ly + lz * lz)
    if length < XY_TOL:
        return None
    dot = (lx * to_pick[0] + ly * to_pick[1] + lz * to_pick[2]) / length
    if abs(dot) < XY_TOL:
        return None
    if dot > 0.0:
        return 1.0
    return -1.0


def document_distance(distance_mm, unit_scale):
    """Millimetres times the document scale. Scale is 1 when the model is mm."""
    return distance_mm * unit_scale


def millimetres_from_document(distance_doc, unit_scale):
    """Inverse of document_distance. None when the scale is unusable."""
    if abs(unit_scale) < XY_TOL:
        return None
    return distance_doc / unit_scale


def format_metres_from_mm(distance_mm):
    """Short metre label for a millimetre length."""
    return "{0:.4g}".format(distance_mm / MM_PER_M)


def _self_check_townhouse_offsets():
    """Cumulative depths and which side of a tangent a point sits on."""
    cumulative = cumulative_offset_distances(DEPTH_STEPS_MM)
    assert cumulative == [25000.0, 43000.0, 68000.0, 93000.0, 111000.0]
    assert cumulative_offset_distances(()) == []
    assert cumulative_offset_distances((25000.0, 0.0)) == []
    assert cumulative_offset_distances((25000.0, -1.0)) == []
    # Millimetre model: UnitScale(mm, mm) is 1, so 25 m stays 25000.
    assert document_distance(25000.0, 1.0) == 25000.0
    assert document_distance(18000.0, 1.0) == 18000.0
    assert millimetres_from_document(25000.0, 1.0) == 25000.0
    assert format_metres_from_mm(25000.0) == "25"
    assert format_metres_from_mm(18000.0) == "18"
    assert format_metres_from_mm(111000.0) == "111"
    # World +Z, tangent +X: left is +Y.
    assert plane_left_sign((1.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 1.0)) == 1.0
    assert plane_left_sign((1.0, 0.0, 0.0), (0.0, -2.0, 0.0), (0.0, 0.0, 1.0)) == -1.0
    assert plane_left_sign((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)) is None
    assert plane_left_sign((1.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 0.0, 1.0)) is None
    assert millimetres_from_document(1.0, 0.0) is None


if HAS_RHINO:

    def _rgb(color):
        return System.Drawing.Color.FromArgb(int(color[0]), int(color[1]), int(color[2]))

    def _layer_index_by_path(full_path):
        return sc.doc.Layers.FindByFullPath(full_path, -1)

    def _matching_child_index(parent_layer, child_name):
        """Index of an existing child, or -1."""
        full = parent_layer.FullPath + "::" + child_name
        index = _layer_index_by_path(full)
        if index >= 0:
            return index
        for i in range(sc.doc.Layers.Count):
            layer = sc.doc.Layers[i]
            if layer is None or layer.IsDeleted:
                continue
            if layer.ParentLayerId == parent_layer.Id and layer.Name == child_name:
                return layer.Index
        return -1

    def ensure_child_layer(parent_name, child_name, color):
        """Create parent and child layers. Returns the child layer index, or None."""
        parent_index = _layer_index_by_path(parent_name)
        if parent_index < 0:
            parent = Rhino.DocObjects.Layer()
            parent.Name = parent_name
            parent.Color = _rgb((40, 40, 40))
            parent_index = sc.doc.Layers.Add(parent)
        if parent_index < 0:
            print("Could not create layer {0}".format(parent_name))
            return None
        parent_layer = sc.doc.Layers[parent_index]
        child_index = _matching_child_index(parent_layer, child_name)
        if child_index < 0:
            child = Rhino.DocObjects.Layer()
            child.Name = child_name
            child.ParentLayerId = parent_layer.Id
            child.Color = _rgb(color)
            child_index = sc.doc.Layers.Add(child)
        if child_index < 0:
            child_index = _matching_child_index(parent_layer, child_name)
        if child_index < 0:
            print("Could not create layer {0}::{1}".format(parent_layer.FullPath, child_name))
            return None
        return child_index

    def _offset_plane(curve, tol):
        """Curve plane, or World XY when the curve is not planar."""
        got = curve.TryGetPlane(tol)
        if got and got[0]:
            return got[1], True
        return Rhino.Geometry.Plane.WorldXY, False

    def _side_sign(curve, plane, pick_pt):
        """+1 / -1 for Offset from the picked side. None if the point is on the curve."""
        ok_cp, t = curve.ClosestPoint(pick_pt)
        if not ok_cp:
            return None
        on_crv = curve.PointAt(t)
        tangent = curve.TangentAt(t)
        to_pick = pick_pt - on_crv
        return plane_left_sign(
            (tangent.X, tangent.Y, tangent.Z),
            (to_pick.X, to_pick.Y, to_pick.Z),
            (plane.ZAxis.X, plane.ZAxis.Y, plane.ZAxis.Z),
        )

    def _offset_curves(curve, plane, signed_distance, tol):
        """Sharp planar offset. Joins splits when they still meet."""
        style = Rhino.Geometry.CurveOffsetCornerStyle.Sharp
        offsets = curve.Offset(plane, signed_distance, tol, style)
        if not offsets:
            return []
        curves = list(offsets)
        if len(curves) == 1:
            return curves
        joined = Rhino.Geometry.Curve.JoinCurves(curves, tol)
        if joined:
            return list(joined)
        return curves

    def _add_curve(curve, layer_index, name):
        """Add a curve already on its layer. Avoids a later layer-name lookup."""
        attr = Rhino.DocObjects.ObjectAttributes()
        attr.LayerIndex = layer_index
        attr.Name = name
        obj_id = sc.doc.Objects.AddCurve(curve, attr)
        if obj_id == System.Guid.Empty:
            return None
        return obj_id

    def _prompt_distances(unit_scale):
        """One distance per depth step, defaulting to DEPTH_STEPS_MM."""
        distances = []
        count = len(DEPTH_STEPS_MM)
        for index, depth_mm in enumerate(DEPTH_STEPS_MM):
            default = document_distance(depth_mm, unit_scale)
            metres = format_metres_from_mm(depth_mm)
            prompt = "Offset {0} of {1} distance ({2} m)".format(index + 1, count, metres)
            value = rs.GetReal(prompt, default, 0.0)
            if value is None or value <= 0.0:
                return None
            distances.append(value)
        return distances

    def generate():
        obj_ids = rs.GetObjects(
            "Select curve(s) or polycurve(s)",
            rs.filter.curve,
        )
        if not obj_ids:
            return

        pick = rs.GetPoint("Point on the offset side")
        if pick is None:
            return
        pick_pt = Rhino.Geometry.Point3d(pick[0], pick[1], pick[2])

        # 2 = millimetres. Scale is 1 when the model is already in mm.
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        if unit_scale is None or abs(unit_scale) < XY_TOL:
            print("Could not read document units")
            return
        if abs(unit_scale - 1.0) > 1e-6:
            print("Model is not in millimetres (mm scale {0}).".format(unit_scale))
        distances = _prompt_distances(unit_scale)
        if not distances:
            return

        tol = sc.doc.ModelAbsoluteTolerance
        if tol <= 0.0:
            tol = unit_scale

        created = []
        rs.EnableRedraw(False)
        try:
            for obj_id in obj_ids:
                if not rs.IsCurve(obj_id):
                    print("Skipped a non-curve")
                    continue
                source = rs.coercecurve(obj_id)
                if source is None:
                    print("Skipped a curve (no geometry)")
                    continue
                curve = source.DuplicateCurve()
                plane, planar = _offset_plane(curve, tol)
                if not planar:
                    print("Curve is not planar; offsetting in World XY")
                sign = _side_sign(curve, plane, pick_pt)
                if sign is None:
                    print("Skipped a curve (pick a point off the curve)")
                    continue

                current = [curve]
                for index, distance in enumerate(distances):
                    distance_mm = millimetres_from_document(distance, unit_scale)
                    label_m = format_metres_from_mm(distance_mm)
                    layer_name = "{0:02d}_{1}m".format(index + 1, label_m)
                    color = LAYER_COLORS[index % len(LAYER_COLORS)]
                    layer_index = ensure_child_layer(PARENT_LAYER, layer_name, color)
                    if layer_index is None:
                        break
                    signed = sign * distance
                    nxt = []
                    for piece in current:
                        nxt.extend(_offset_curves(piece, plane, signed, tol))
                    if not nxt:
                        print("Offset {0} failed; later steps skipped for this curve".format(
                            index + 1))
                        break
                    step_ids = []
                    for piece in nxt:
                        name = "depth_{0:02d}_{1}m".format(index + 1, label_m)
                        added = _add_curve(piece, layer_index, name)
                        if added:
                            step_ids.append(added)
                    if not step_ids:
                        print("Offset {0} failed to add; later steps skipped".format(index + 1))
                        break
                    created.extend(step_ids)
                    current = nxt
        finally:
            rs.EnableRedraw(True)

        if created:
            rs.UnselectAllObjects()
            rs.SelectObjects(created)
        step_mm = [millimetres_from_document(d, unit_scale) for d in distances]
        labels_mm = ["{0:.4g}".format(d) for d in step_mm]
        labels_m = [format_metres_from_mm(d) for d in step_mm]
        cumulative_mm = cumulative_offset_distances(step_mm)
        cumulative_m = [format_metres_from_mm(d) for d in cumulative_mm]
        print("Townhouse depth offset – {0} curve(s).".format(len(created)))
        print("Steps (mm): {0}".format(", ".join(labels_mm)))
        print("Steps (m): {0}".format(", ".join(labels_m)))
        print("Cumulative from input (m): {0}".format(", ".join(cumulative_m)))
        print("Layer: {0}".format(PARENT_LAYER))


def main():
    _self_check_townhouse_offsets()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
