# -*- coding: utf-8 -*-
"""Uniform 3D scale of object 2 so its area matches the total of input 1.

Rhino 7 Python Editor (IronPython 2.7). Input 1 is one or more closed
planar curves or surfaces / polysurfaces; their areas are summed. Input 2
is one closed planar curve or surface, scaled in place about its area
centroid. Does not delete the inputs.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    import Rhino
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None
    Rhino = None

# Skip the transform when the areas already agree to this relative tolerance.
REL_AREA_TOL = 1e-9


def total_area(areas):
    """Sum of areas. None when the list is empty or any area is not positive."""
    if not areas:
        return None
    total = 0.0
    for area in areas:
        if area is None or area <= 0.0:
            return None
        total += float(area)
    return total


def uniform_scale_to_match_area(area_target, area_source):
    """Linear XYZ scale so source area becomes area_target.

    Area scales with the square of a uniform scale. Returns None when
    either area is missing or not positive.
    """
    if area_target is None or area_source is None:
        return None
    if area_target <= 0.0 or area_source <= 0.0:
        return None
    return math.sqrt(area_target / float(area_source))


def _self_check_area_scale():
    """Scale factor is sqrt(target / source); area then matches."""
    summed = total_area([120.0, 80.0, 200.0])
    assert summed is not None
    assert abs(summed - 400.0) < 1e-12
    assert total_area([]) is None
    assert total_area([10.0, 0.0]) is None
    assert total_area([10.0, -1.0]) is None
    assert total_area([None]) is None

    scale_up = uniform_scale_to_match_area(summed, 100.0)
    assert scale_up is not None
    assert abs(scale_up - 2.0) < 1e-12
    assert abs(100.0 * scale_up * scale_up - 400.0) < 1e-9

    scale_down = uniform_scale_to_match_area(100.0, 400.0)
    assert scale_down is not None
    assert abs(scale_down - 0.5) < 1e-12
    assert abs(400.0 * scale_down * scale_down - 100.0) < 1e-9

    same = uniform_scale_to_match_area(9.0, 9.0)
    assert same is not None
    assert abs(same - 1.0) < 1e-12

    assert uniform_scale_to_match_area(0.0, 10.0) is None
    assert uniform_scale_to_match_area(10.0, 0.0) is None
    assert uniform_scale_to_match_area(-4.0, 10.0) is None
    assert uniform_scale_to_match_area(None, 10.0) is None
    assert uniform_scale_to_match_area(10.0, None) is None


if HAS_RHINO:

    def _kind_filter():
        filt = rs.filter.curve | rs.filter.surface | rs.filter.polysurface
        extrusion = getattr(rs.filter, "extrusion", 0)
        if extrusion:
            filt = filt | extrusion
        return filt

    def _point_tuple(point):
        return (point.X, point.Y, point.Z)

    def _bbox_center(obj_id):
        bbox = rs.BoundingBox(obj_id)
        if not bbox:
            return None
        xs = [pt[0] for pt in bbox]
        ys = [pt[1] for pt in bbox]
        zs = [pt[2] for pt in bbox]
        return (
            (min(xs) + max(xs)) * 0.5,
            (min(ys) + max(ys)) * 0.5,
            (min(zs) + max(zs)) * 0.5,
        )

    def _curve_area(obj_id):
        """Enclosed area of one closed planar curve, plus area centroid."""
        if not rs.IsCurveClosed(obj_id):
            return None, "Curve is not closed."
        if not rs.IsCurvePlanar(obj_id):
            return None, "Curve is not planar."
        curve = rs.coercecurve(obj_id)
        if curve is None:
            return None, "Could not read curve."
        props = Rhino.Geometry.AreaMassProperties.Compute(curve)
        if props is None or props.Area <= 0.0:
            return None, "Could not compute curve area."
        return props.Area, _point_tuple(props.Centroid)

    def _brep_area(obj_id):
        """Surface area of a surface, polysurface, or extrusion."""
        brep = rs.coercebrep(obj_id)
        if brep is None or brep.Faces.Count < 1:
            return None, "Could not read surface."
        props = Rhino.Geometry.AreaMassProperties.Compute(brep)
        if props is None or props.Area <= 0.0:
            return None, "Could not compute surface area."
        return props.Area, _point_tuple(props.Centroid)

    def object_area(obj_id):
        """(area, centroid) for a closed curve or a surface. Error string on failure."""
        if rs.IsCurve(obj_id) and not rs.IsSurface(obj_id):
            return _curve_area(obj_id)
        is_brep = getattr(rs, "IsBrep", None)
        is_extrusion = getattr(rs, "IsExtrusion", None)
        if (rs.IsSurface(obj_id) or rs.IsPolysurface(obj_id)
                or (is_brep and is_brep(obj_id))
                or (is_extrusion and is_extrusion(obj_id))):
            return _brep_area(obj_id)
        return None, "Pick a closed curve or a surface."

    def _unit_label():
        try:
            name = rs.UnitSystemName(False, True, True)
        except Exception:
            name = ""
        if not name:
            return "model units"
        return "{0}^2".format(name)

    def generate():
        kind = _kind_filter()
        target_ids = rs.GetObjects(
            "Select target area(s): closed curves or surfaces",
            kind)
        if not target_ids:
            return
        source_id = rs.GetObject(
            "Select object to scale: closed curve or surface",
            kind)
        if not source_id:
            return

        areas = []
        for target_id in target_ids:
            area, message = object_area(target_id)
            if area is None:
                print("Input 1: {0}".format(message))
                return
            areas.append(area)
        target_area = total_area(areas)
        if target_area is None:
            print("Input 1 area must be positive.")
            return
        source_area, source_centroid = object_area(source_id)
        if source_area is None:
            print("Input 2: {0}".format(source_centroid))
            return

        scale = uniform_scale_to_match_area(target_area, source_area)
        if scale is None:
            print("Area must be positive.")
            return

        origin = source_centroid
        if origin is None:
            origin = _bbox_center(source_id)
        if origin is None:
            print("Could not find a scale origin on input 2.")
            return

        units = _unit_label()
        matched = source_area * scale * scale
        if abs(scale - 1.0) <= REL_AREA_TOL:
            print(
                "Areas already match ({0:.6g} {1}). Scale 1.".format(
                    target_area, units))
            return

        rs.EnableRedraw(False)
        try:
            scaled_id = rs.ScaleObject(
                source_id, origin, (scale, scale, scale), False)
        finally:
            rs.EnableRedraw(True)

        if not scaled_id:
            print("Scale failed.")
            return

        print(
            "Input 1 objects: {0}\n"
            "Target area: {1:.6g} {2}\n"
            "Input 2 area: {3:.6g} {2}\n"
            "Uniform 3D scale: {4:.6g}\n"
            "Input 2 area after scale: {5:.6g} {2}".format(
                len(target_ids), target_area, units, source_area, scale, matched))


def main():
    _self_check_area_scale()
    print("area scale self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
