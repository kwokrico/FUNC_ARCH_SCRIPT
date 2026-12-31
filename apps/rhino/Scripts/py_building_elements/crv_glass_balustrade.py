# -*- coding: utf-8 -*-
"""Frameless glass balustrade from a line, polyline, or curve.

Rhino 7 Python Editor (IronPython 2.7). Glass is always split into equal
panels no wider than the max panel width. Subdivide into line segments
makes those panels planar chords. Otherwise each panel is a solid swept
along its own part of the input curve, not one solid for the whole curve.
Optional square top rail, middle rail at half the glass height, and bottom
rail (user height and width). Does not delete the input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

XY_TOL = 1e-12


def panel_count_for_length(length, max_width):
    """How many equal panes fit a run of this length."""
    if length < XY_TOL:
        return 0
    if max_width <= 0.0:
        return 1
    return max(1, int(math.ceil((length - 1e-9) / max_width)))


def panel_intervals(params, t0, t1, closed):
    """Domains for equal panels. Drops empty slices at the domain ends.

    Closed curves: DivideByCount may omit the end parameter (same point as
    the start). The end is added so the last panel reaches the seam.
    """
    span = abs(t1 - t0)
    tol = span * 1e-9 if span > XY_TOL else XY_TOL
    ordered = sorted(params)
    unique = []
    for t in ordered:
        if not unique or abs(t - unique[-1]) > tol:
            unique.append(t)
    if not unique:
        return [(t0, t1)] if span > tol else []
    if abs(unique[0] - t0) > tol:
        unique.insert(0, t0)
    if abs(unique[-1] - t1) > tol:
        unique.append(t1)
    intervals = []
    for i in range(len(unique) - 1):
        a = unique[i]
        b = unique[i + 1]
        if abs(b - a) > tol:
            intervals.append((a, b))
    if closed and not intervals and span > tol:
        return [(t0, t1)]
    return intervals


def split_segment(p0, p1, max_width):
    """Equal 3D interpolations so each piece is <= max_width.

    Exact multiples do not pick up an extra pane. Empty if the segment
    has no 3D length.
    """
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dz = p1[2] - p0[2]
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    n = panel_count_for_length(length, max_width)
    if n < 1:
        return []
    pts = []
    for i in range(n + 1):
        t = i / float(n)
        pts.append((p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t))
    return [(pts[i], pts[i + 1]) for i in range(n)]


def pane_geometry(p0, p1, height, thickness):
    """Corners of a vertical glass pane centered on segment p0-p1.

    Offset is horizontal (XY), so thickness stays plumb. Returns None if the
    segment has no XY length. Keys: p0n, p1n, p0p, p1p, xy_length.
    """
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    xy_len = math.sqrt(dx * dx + dy * dy)
    if xy_len < XY_TOL:
        return None
    nx = -dy / xy_len
    ny = dx / xy_len
    ht = thickness / 2.0

    def offset(p, s):
        return (p[0] + nx * s, p[1] + ny * s, p[2])

    return {
        "p0n": offset(p0, -ht),
        "p1n": offset(p1, -ht),
        "p0p": offset(p0, ht),
        "p1p": offset(p1, ht),
        "xy_length": xy_len,
        "height": height,
    }


def panes_from_points(points, height, thickness, max_width):
    """One pane per equal-width subsegment with XY length."""
    panes = []
    for i in range(len(points) - 1):
        for pa, pb in split_segment(points[i], points[i + 1], max_width):
            geom = pane_geometry(pa, pb, height, thickness)
            if geom:
                panes.append(geom)
    return panes


def _self_check_panes():
    """Two-segment polyline -> two panes of height H, no leftover third."""
    pts = [(0.0, 0.0, 0.0), (1000.0, 0.0, 0.0), (1000.0, 1000.0, 0.0)]
    height = 1100.0
    thickness = 12.0
    max_width = 1500.0
    panes = panes_from_points(pts, height, thickness, max_width)
    assert len(panes) == 2
    assert abs(panes[0]["xy_length"] - 1000.0) < 1e-9
    assert abs(panes[1]["xy_length"] - 1000.0) < 1e-9
    assert abs(panes[0]["height"] - height) < 1e-9
    assert abs(panes[0]["p0n"][1] + 6.0) < 1e-9
    assert abs(panes[0]["p0p"][1] - 6.0) < 1e-9
    degenerate = panes_from_points(
        [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        height, thickness, max_width)
    assert len(degenerate) == 1


def _self_check_split():
    """Equal split: exact multiple, remainder distributed, short segment."""
    height = 1100.0
    thickness = 12.0
    max_width = 1500.0
    two = panes_from_points(
        [(0.0, 0.0, 0.0), (3000.0, 0.0, 0.0)],
        height, thickness, max_width)
    assert len(two) == 2
    assert abs(two[0]["xy_length"] - 1500.0) < 1e-9
    assert abs(two[1]["xy_length"] - 1500.0) < 1e-9
    three = panes_from_points(
        [(0.0, 0.0, 0.0), (3500.0, 0.0, 0.0)],
        height, thickness, max_width)
    assert len(three) == 3
    expected = 3500.0 / 3.0
    for pane in three:
        assert abs(pane["xy_length"] - expected) < 1e-9
    one = panes_from_points(
        [(0.0, 0.0, 0.0), (1000.0, 0.0, 0.0)],
        height, thickness, max_width)
    assert len(one) == 1
    assert abs(one[0]["xy_length"] - 1000.0) < 1e-9


def _self_check_panel_count():
    """Arc-length pane count matches equal-split rule."""
    assert panel_count_for_length(3500.0, 1500.0) == 3
    assert panel_count_for_length(3000.0, 1500.0) == 2
    assert panel_count_for_length(1000.0, 1500.0) == 1
    assert panel_count_for_length(0.0, 1500.0) == 0


def _self_check_panel_intervals():
    """Open curve yields two panels; closed curve still closes the loop."""
    open_iv = panel_intervals([0.0, 0.5, 1.0], 0.0, 1.0, False)
    assert open_iv == [(0.0, 0.5), (0.5, 1.0)]
    closed_iv = panel_intervals([0.0, 0.25, 0.5, 0.75], 0.0, 1.0, True)
    assert len(closed_iv) == 4
    assert abs(closed_iv[0][0] - 0.0) < 1e-12
    assert abs(closed_iv[-1][1] - 1.0) < 1e-12
    both_ends = panel_intervals([0.0, 0.25, 0.5, 0.75, 1.0], 0.0, 1.0, True)
    assert len(both_ends) == 4


def section_origin(start, x_axis, y_axis, width, vertical, anchor):
    """Corner of a sweep rectangle on the path.

    'center' straddles the path in both axes (top rail, middle handrail).
    'base' centers the width and sits the bottom of the section on the path
    (glass and bottom rail extend along +y_axis).
    """
    x_shift = width / 2.0
    y_shift = vertical / 2.0 if anchor == "center" else 0.0
    return (
        start[0] - x_axis[0] * x_shift - y_axis[0] * y_shift,
        start[1] - x_axis[1] * x_shift - y_axis[1] * y_shift,
        start[2] - x_axis[2] * x_shift - y_axis[2] * y_shift,
    )


def middle_rail_lift(glass_height):
    """Middle handrail centerline, halfway up the glass."""
    return glass_height / 2.0


def _self_check_section_origin():
    """Centered rail straddles the path; base section sits on it."""
    start = (0.0, 0.0, 10.0)
    x_axis = (0.0, 1.0, 0.0)
    y_axis = (0.0, 0.0, 1.0)
    base = section_origin(start, x_axis, y_axis, 12.0, 1100.0, "base")
    assert abs(base[0] - 0.0) < 1e-9
    assert abs(base[1] - (-6.0)) < 1e-9
    assert abs(base[2] - 10.0) < 1e-9
    centered = section_origin(start, x_axis, y_axis, 50.0, 50.0, "center")
    assert abs(centered[1] - (-25.0)) < 1e-9
    assert abs(centered[2] - (10.0 - 25.0)) < 1e-9
    assert abs(middle_rail_lift(1100.0) - 550.0) < 1e-9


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

    def polyline_points(curve_id):
        """Vertex list; closed polylines repeat the start at the end."""
        pts = rs.PolylineVertices(curve_id)
        if not pts:
            return []
        points = [(p[0], p[1], p[2]) for p in pts]
        if rs.IsCurveClosed(curve_id):
            if abs(points[0][0] - points[-1][0]) > XY_TOL or abs(
                    points[0][1] - points[-1][1]) > XY_TOL or abs(
                    points[0][2] - points[-1][2]) > XY_TOL:
                points.append(points[0])
        return points

    def divide_curve_points(curve_id, max_width):
        """Equal arc-length samples; n panes, each chord <= max_width."""
        length = rs.CurveLength(curve_id)
        if not length:
            return []
        n = panel_count_for_length(length, max_width)
        if n < 1:
            return []
        pts = rs.DivideCurve(curve_id, n, False)
        if not pts:
            return []
        points = [(p[0], p[1], p[2]) for p in pts]
        if rs.IsCurveClosed(curve_id):
            p0 = points[0]
            p1 = points[-1]
            if abs(p0[0] - p1[0]) > XY_TOL or abs(p0[1] - p1[1]) > XY_TOL or abs(
                    p0[2] - p1[2]) > XY_TOL:
                points.append(p0)
        return points

    def add_glass_pane(p0, p1, height, thickness, layer):
        """Planar glass solid: face at -half thick, extruded by thickness."""
        geom = pane_geometry(p0, p1, height, thickness)
        if not geom:
            return None
        p0n = geom["p0n"]
        p1n = geom["p1n"]
        p0p = geom["p0p"]
        top_n0 = (p0n[0], p0n[1], p0n[2] + height)
        top_n1 = (p1n[0], p1n[1], p1n[2] + height)
        srf = rs.AddSrfPt([p0n, p1n, top_n1, top_n0])
        if not srf:
            return None
        path = rs.AddLine(p0n, p0p)
        if not path:
            rs.DeleteObject(srf)
            return None
        solid = rs.ExtrudeSurface(srf, path, True)
        rs.DeleteObject(srf)
        rs.DeleteObject(path)
        ids = _as_ids(solid)
        for obj_id in ids:
            rs.ObjectLayer(obj_id, layer)
        return ids

    def add_rect_sweep(path_id, width, vertical, layer, anchor):
        """Sweep a width-by-vertical rectangle along path_id. Leaves the path."""
        if not path_id:
            return []
        start_pt = rs.CurveStartPoint(path_id)
        domain = rs.CurveDomain(path_id)
        if not start_pt or not domain:
            return []
        tangent = rs.VectorUnitize(rs.CurveTangent(path_id, domain[0]))
        if not tangent:
            return []
        z_axis = (0.0, 0.0, 1.0)
        x_axis = rs.VectorCrossProduct(tangent, z_axis)
        if rs.VectorLength(x_axis) < XY_TOL:
            x_axis = (1.0, 0.0, 0.0)
        else:
            x_axis = rs.VectorUnitize(x_axis)
        y_axis = rs.VectorUnitize(rs.VectorCrossProduct(x_axis, tangent))
        if not y_axis:
            return []
        origin = section_origin(start_pt, x_axis, y_axis, width, vertical, anchor)
        plane = rs.PlaneFromFrame(origin, x_axis, y_axis)
        profile = rs.AddRectangle(plane, width, vertical)
        if not profile:
            return []
        if rs.IsCurveClosed(path_id):
            sweep = rs.AddSweep1(path_id, [profile], closed=True)
            if not sweep:
                sweep = rs.AddSweep1(path_id, [profile])
        else:
            sweep = rs.AddSweep1(path_id, [profile])
        rs.DeleteObject(profile)
        ids = _as_ids(sweep)
        for obj_id in ids:
            rs.ObjectLayer(obj_id, layer)
        return ids

    def lifted_copy(curve_id, z_lift):
        """Copy of curve_id on CRV, shifted up in world Z. Input is kept."""
        path_id = rs.CopyObject(curve_id)
        if not path_id:
            return None
        if abs(z_lift) > XY_TOL:
            if not rs.MoveObject(path_id, (0.0, 0.0, z_lift)):
                rs.DeleteObject(path_id)
                return None
        rs.ObjectLayer(path_id, "CRV")
        return path_id

    def add_rail_on_points(points, z_lift, width, vertical, layer, anchor):
        """Rectangle swept along a polyline of points, lifted in world Z."""
        if len(points) < 2:
            return
        path_pts = [(p[0], p[1], p[2] + z_lift) for p in points]
        path_id = rs.AddPolyline(path_pts)
        if not path_id:
            return
        rs.ObjectLayer(path_id, "CRV")
        add_rect_sweep(path_id, width, vertical, layer, anchor)

    def add_rail_on_curve(curve_id, z_lift, width, vertical, layer, anchor):
        """Rectangle swept along a copy of the input curve."""
        path_id = lifted_copy(curve_id, z_lift)
        if not path_id:
            return
        add_rect_sweep(path_id, width, vertical, layer, anchor)

    def curve_panel_ids(curve_id, max_width):
        """Equal arc-length pieces of curve_id. Does not delete the input."""
        length = rs.CurveLength(curve_id)
        n = panel_count_for_length(length, max_width)
        if n < 1:
            return []
        if n == 1:
            dup = rs.CopyObject(curve_id)
            return [dup] if dup else []
        domain = rs.CurveDomain(curve_id)
        if not domain:
            return []
        params = rs.DivideCurve(curve_id, n, False, False)
        if not params:
            return []
        closed = rs.IsCurveClosed(curve_id)
        intervals = panel_intervals(
            [float(t) for t in params], float(domain[0]), float(domain[1]), closed)
        pieces = []
        for t_a, t_b in intervals:
            dup = rs.CopyObject(curve_id)
            if not dup:
                continue
            piece = rs.TrimCurve(dup, (t_a, t_b), True)
            if piece:
                pieces.append(piece)
            else:
                rs.DeleteObject(dup)
        return pieces

    def add_curved_panes(curve_id, height, thickness, max_width, layer):
        """One swept glass solid per arc-length panel. Construction curves are deleted."""
        pieces = curve_panel_ids(curve_id, max_width)
        if not pieces:
            return 0
        count = 0
        for piece_id in pieces:
            ids = add_rect_sweep(piece_id, thickness, height, layer, "base")
            rs.DeleteObject(piece_id)
            if ids:
                count += 1
        return count

    def generate_glass_balustrade():
        obj_ids = rs.GetObjects(
            "Select curve(s) for glass balustrade",
            rs.filter.curve)
        if not obj_ids:
            return

        GLASS_HEIGHT_MM = 1100.0
        GLASS_THICKNESS_MM = 12.0
        PANEL_WIDTH_MM = 1500.0
        RAIL_WIDTH_MM = 50.0
        RAIL_DEPTH_MM = 50.0
        BOTTOM_RAIL_HEIGHT_MM = 100.0
        BOTTOM_RAIL_WIDTH_MM = 50.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        subdivide_choice = rs.GetString(
            "Subdivide into line segments?", "Yes", ["Yes", "No"])
        if subdivide_choice is None:
            return
        subdivide = subdivide_choice.lower() == "yes"
        rail_choice = rs.GetString("Add top rail?", "Yes", ["Yes", "No"])
        if rail_choice is None:
            return
        add_rail = rail_choice.lower() == "yes"
        middle_choice = rs.GetString("Add middle rail?", "No", ["Yes", "No"])
        if middle_choice is None:
            return
        add_middle = middle_choice.lower() == "yes"
        bottom_choice = rs.GetString("Add bottom rail?", "No", ["Yes", "No"])
        if bottom_choice is None:
            return
        add_bottom = bottom_choice.lower() == "yes"
        height = rs.GetReal("Glass height", GLASS_HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        thickness = rs.GetReal("Glass thickness", GLASS_THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        max_width = rs.GetReal("Max panel width", PANEL_WIDTH_MM * unit_scale)
        if max_width is None or max_width <= 0.0:
            return
        bottom_h = 0.0
        bottom_w = 0.0
        if add_bottom:
            bottom_h = rs.GetReal(
                "Bottom rail height (vertical)",
                BOTTOM_RAIL_HEIGHT_MM * unit_scale)
            if bottom_h is None or bottom_h <= 0.0:
                return
            bottom_w = rs.GetReal(
                "Bottom rail width (across path)",
                BOTTOM_RAIL_WIDTH_MM * unit_scale)
            if bottom_w is None or bottom_w <= 0.0:
                return
        rail_w = RAIL_WIDTH_MM * unit_scale
        rail_d = RAIL_DEPTH_MM * unit_scale
        middle_z = middle_rail_lift(height)

        ensure_layer("Glass")
        ensure_layer("Rail")
        ensure_layer("CRV")

        def add_rails(points, curve_id):
            specs = []
            if add_rail:
                specs.append((height, rail_w, rail_d, "center"))
            if add_bottom:
                specs.append((0.0, bottom_w, bottom_h, "base"))
            if add_middle:
                specs.append((middle_z, rail_w, rail_d, "center"))
            for z_lift, width, vertical, anchor in specs:
                if points is not None:
                    add_rail_on_points(
                        points, z_lift, width, vertical, "Rail", anchor)
                else:
                    add_rail_on_curve(
                        curve_id, z_lift, width, vertical, "Rail", anchor)

        rs.EnableRedraw(False)
        pane_count = 0
        for obj_id in obj_ids:
            if not subdivide:
                added = add_curved_panes(
                    obj_id, height, thickness, max_width, "Glass")
                if not added:
                    print("Skipped: could not divide curve into glass panels")
                    continue
                pane_count += added
                add_rails(None, obj_id)
                continue
            if rs.IsPolyline(obj_id):
                points = polyline_points(obj_id)
                if len(points) < 2:
                    print("Skipped: need a line or polyline with at least one segment")
                    continue
                pairs = []
                for i in range(len(points) - 1):
                    pairs.extend(
                        split_segment(points[i], points[i + 1], max_width))
            else:
                points = divide_curve_points(obj_id, max_width)
                if len(points) < 2:
                    print("Skipped: could not divide curve")
                    continue
                pairs = [
                    (points[i], points[i + 1])
                    for i in range(len(points) - 1)
                ]
            for pa, pb in pairs:
                added = add_glass_pane(
                    pa, pb, height, thickness, "Glass")
                if added:
                    pane_count += 1
            add_rails(points, obj_id)

        rs.EnableRedraw(True)
        if subdivide:
            print("Balustrade finished – {} pane(s).".format(pane_count))
        else:
            print("Balustrade finished – {} curved pane(s).".format(pane_count))
        print("Layers: Glass | Rail | CRV")


def main():
    _self_check_panes()
    _self_check_split()
    _self_check_panel_count()
    _self_check_panel_intervals()
    _self_check_section_origin()
    print("pane_geometry self-check passed")
    if HAS_RHINO:
        generate_glass_balustrade()


if __name__ == "__main__":
    main()
