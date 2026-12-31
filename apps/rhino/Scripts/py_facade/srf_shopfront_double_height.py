# -*- coding: utf-8 -*-
"""Double-height shopfront from one vertical face, flat or curved. Rhino 7 Python Editor (IronPython 2.7). Does not delete the input."""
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



TEXT_MARGIN_MM = 100.0
CLADDING_THICKNESS_MM = 100.0
GLASS_THICKNESS_MM = 12.0
CUTTER_OVERLAP_MM = 1.0
SPLIT_HEIGHT_MM = 3000.0
TOP_GAP_MM = 600.0
SIDE_OFFSET_MM = 1000.0
BOTTOM_GAP_MM = 300.0
WINDOW_WIDTH_MM = 1500.0
PIER_MM = 400.0
BAND_HEIGHT_MM = 400.0
TEXT_DEPTH_MM = 50.0
TEXT_HEIGHT_MM = 400.0
GLASS_PUSH_MM = 0.0
TRIM_DEPTH_MM = 100.0
TRIM_WIDTH_MM = 50.0
SIGNAGE_TEXT = "BRAND"
SIGNAGE_FONT = "Times New Roman"
DOOR_LEAF_WIDTH_MM = 900.0
DOOR_PAIR_GAP_MM = 10.0
DOOR_STILE_MM = 45.0
DOOR_OPEN_DEG = 90.0
HANDLE_LENGTH_MM = 800.0
HANDLE_WIDTH_MM = 30.0
HANDLE_OFFSET_MM = 50.0
HINGE_SIZE_MM = 70.0
HINGE_OFFSET_MM = 18.0

def wall_depth(cladding, glass_push):
    """Inward wall thickness. A positive push is the recess depth."""
    if cladding <= 0.0:
        return None
    if glass_push <= 0.0:
        return cladding
    if glass_push < cladding:
        return cladding
    return glass_push


def glass_span(glass_push, glass_th):
    """(street, back) inward from the shopfront face. None if the pane cannot exist."""
    if glass_push < 0.0 or glass_th <= 0.0:
        return None
    return (glass_push, glass_push + glass_th)


def fit_uniform(nat_w, nat_h, max_w, max_h):
    """Scale to apply to natural text outlines. Never scales up. None if unfit."""
    if nat_w <= 0.0 or nat_h <= 0.0 or max_w <= 0.0 or max_h <= 0.0:
        return None
    return min(max_w / nat_w, max_h / nat_h, 1.0)


def trim_rects(u0, u1, v0, v1, trim_w, face_u0, face_u1, face_v1, with_sill):
    """Frame bars around an opening, clipped to the face."""
    if trim_w <= 0.0 or u1 <= u0 or v1 <= v0:
        return None
    bars = [
        (u0 - trim_w, u0, v0, v1),
        (u1, u1 + trim_w, v0, v1),
        (u0 - trim_w, u1 + trim_w, v1, v1 + trim_w),
    ]
    if with_sill:
        if v1 - v0 <= trim_w:
            return None
        bars.append((u0 - trim_w, u1 + trim_w, v0, v0 + trim_w))
    clipped = []
    for a0, a1, b0, b1 in bars:
        a0 = max(a0, face_u0)
        a1 = min(a1, face_u1)
        b0 = max(b0, 0.0)
        b1 = min(b1, face_v1)
        if a1 - a0 > 1e-6 and b1 - b0 > 1e-6:
            clipped.append((a0, a1, b0, b1))
    if len(clipped) != len(bars):
        return None
    return clipped


def window_glass_rect(u0, u1, v0, v1, trim_w):
    """Show-window glass, stopped above the sill. None if the sill fills the opening."""
    if u1 <= u0 or v1 - v0 <= trim_w:
        return None
    return (u0, u1, v0 + trim_w, v1)


def door_layout(u0, u1, v0, v1, leaf_w, gap, paired):
    """Centered door leaves and the sidelight rects beside them.

    A pair when paired is set and the opening can hold two leaves. Otherwise one leaf.
    None when the opening cannot hold a leaf.
    """
    clear_w = u1 - u0
    clear_h = v1 - v0
    if clear_w <= gap or clear_h <= gap or leaf_w <= gap:
        return None
    pair_w = 2.0 * leaf_w + gap
    if paired and clear_w + 1.0e-9 >= pair_w:
        origin = u0 + (clear_w - pair_w) / 2.0
        leaves = [
            (origin, origin + leaf_w, v0, v1),
            (origin + leaf_w + gap, origin + pair_w, v0, v1),
        ]
    else:
        leaf = min(leaf_w, clear_w)
        origin = u0 + (clear_w - leaf) / 2.0
        leaves = [(origin, origin + leaf, v0, v1)]
    sidelights = []
    span0 = leaves[0][0]
    span1 = leaves[-1][1]
    if span0 - u0 > gap:
        sidelights.append((u0, span0, v0, v1))
    if u1 - span1 > gap:
        sidelights.append((span1, u1, v0, v1))
    return leaves, sidelights


def leaf_hinge(u0, u1, latch_right):
    """Hinge edge and swing sign. +1 swings the low-u leaf inward in the face frame."""
    if latch_right:
        return (u0, 1.0)
    return (u1, -1.0)


def _inset_box(u0, u1, v0, v1, margin):
    """Rectangle inset on every side, or None when nothing is left."""
    a0 = u0 + margin
    a1 = u1 - margin
    b0 = v0 + margin
    b1 = v1 - margin
    if a1 <= a0 or b1 <= b0:
        return None
    return (a0, a1, b0, b1)


def _double_height(width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin):
    """(layout or None, None or 'pair' or 'fit')."""
    if (width <= 0.0 or height <= 0.0 or window <= 0.0 or split <= 0.0 or band <= 0.0
            or leaf_w <= 0.0 or gap <= 0.0 or side < 0.0 or pier < 0.0 or top < 0.0
            or bottom < 0.0 or margin < 0.0):
        return None, "Shopfront does not fit"
    left = (side, side + window)
    right = (width - side - window, width - side)
    door_u0 = left[1] + pier
    door_u1 = right[0] - pier
    door_w = door_u1 - door_u0
    if door_w <= 0.0:
        return None, "Door opening is not positive"
    if door_w + 1.0e-9 < 2.0 * leaf_w + gap:
        return None, "pair"
    column_top = height - top
    lower_v0 = bottom + band
    lower_v1 = split
    upper_v0 = split + band
    upper_v1 = column_top - band
    if column_top <= bottom:
        return None, "Top gap and bottom gap do not leave a column"
    if lower_v1 <= lower_v0:
        return None, "Split height does not leave a lower pane"
    if upper_v1 <= upper_v0:
        return None, "Band height does not leave an upper pane"
    if right[0] < left[1]:
        return None, "Door opening is not positive"
    lowers = [
        (left[0], left[1], lower_v0, lower_v1),
        (right[0], right[1], lower_v0, lower_v1),
    ]
    uppers = [
        (left[0], left[1], upper_v0, upper_v1),
        (right[0], right[1], upper_v0, upper_v1),
    ]
    mids = [
        (left[0], left[1], split, split + band),
        (right[0], right[1], split, split + band),
    ]
    laid = {
        "left_u": left,
        "right_u": right,
        "door": (door_u0, door_u1, 0.0, split),
        "lowers": lowers,
        "uppers": uppers,
        "mids": mids,
        "large_box": _inset_box(left[1], right[0], upper_v0, upper_v1, margin),
        "mid_boxes": [_inset_box(rect[0], rect[1], rect[2], rect[3], margin) for rect in mids],
    }
    return laid, None


def frame_clearance(pier, band, top, trim_w):
    """None when trim stays on solid. Otherwise the edge that the frame crosses."""
    if pier < trim_w:
        return "Pier width is narrower than the trim"
    if trim_w > band + top:
        return "Top gap does not hold the upper head"
    if band < trim_w:
        return "Band height is shorter than the trim"
    return None


def double_height_problem(width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin):
    """None when the elevation fits, 'pair' when the door is too narrow, else 'fit'."""
    _laid, code = _double_height(
        width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin)
    return code


def double_height_layout(width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin):
    """Column layout, or None when the elevation does not fit."""
    laid, code = _double_height(
        width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin)
    if code is not None:
        return None
    return laid


def lookup_table(table, key):
    """Interpolate a sorted (key, value) table. Clamps outside the ends. None if empty."""
    if not table:
        return None
    if key <= table[0][0]:
        return table[0][1]
    last = table[-1]
    if key >= last[0]:
        return last[1]
    for i in range(len(table) - 1):
        a0, p0 = table[i]
        a1, p1 = table[i + 1]
        if key <= a1:
            span = a1 - a0
            if span <= 1.0e-12:
                return p0
            return p0 + (p1 - p0) * ((key - a0) / span)
    return last[1]


def z_trend(zs):
    """1 if Z rises, -1 if it falls, 0 if it turns back or does not move."""
    if len(zs) < 2:
        return 0
    span = max(zs) - min(zs)
    if span <= 0.0:
        return 0
    tol = span * 1.0e-3
    rises = 0
    falls = 0
    for i in range(len(zs) - 1):
        delta = zs[i + 1] - zs[i]
        if delta > tol:
            rises += 1
        elif delta < -tol:
            falls += 1
    if rises > 0 and falls > 0:
        return 0
    if falls > 0:
        return -1
    return 1


def leaf_glass_rect(u0, u1, v0, v1, stile):
    """Glass inside a door leaf. None if the stiles consume the leaf."""
    if u1 - u0 <= 2.0 * stile or v1 - v0 <= 2.0 * stile:
        return None
    return (u0 + stile, u1 - stile, v0 + stile, v1 - stile)


def leaf_frame_bars(u0, u1, v0, v1, stile):
    """Stiles and rails of one door leaf."""
    if leaf_glass_rect(u0, u1, v0, v1, stile) is None:
        return None
    return [
        (u0, u0 + stile, v0, v1),
        (u1 - stile, u1, v0, v1),
        (u0, u1, v1 - stile, v1),
        (u0, u1, v0, v0 + stile),
    ]


def _handle_rect(u0, u1, v0, v1, stile, handle_w, handle_len, latch_right):
    """Vertical pull on the meeting stile. None if the leaf is too short."""
    mid_u = (u1 - stile / 2.0) if latch_right else (u0 + stile / 2.0)
    span = v1 - v0
    length = min(handle_len, span - 2.0 * stile)
    if length <= handle_w:
        return None
    mid_v = (v0 + v1) / 2.0
    return (
        mid_u - handle_w / 2.0,
        mid_u + handle_w / 2.0,
        mid_v - length / 2.0,
        mid_v + length / 2.0,
    )


def _hinge_rects(u0, u1, v0, v1, stile, hinge_size, latch_right):
    """Three hinge plates on the hanging stile."""
    mid_u = (u0 + stile / 2.0) if latch_right else (u1 - stile / 2.0)
    span = v1 - v0
    size = min(hinge_size, span / 6.0)
    if size <= 0.0:
        return []
    rects = []
    for i in (1, 2, 3):
        center = v0 + span * (i / 4.0)
        rects.append((
            mid_u - size / 2.0,
            mid_u + size / 2.0,
            center - size / 2.0,
            center + size / 2.0,
        ))
    return rects


def opening_solids(u0, u1, v0, v1, kind, trim_w, face_u0, face_u1, face_v1,
                   leaf_w, gap, stile, handle_len, handle_w, hinge_size, paired):
    """Tagged rectangles for one portal. None if the portal frame does not fit.

    Tags: trim, glass, leaf, leaf_glass, handle, hinge.
    A show window frames the glass on four sides. An entrance has a three-sided
    frame and plain side glass, with no sill across the opening.
    """
    show = kind != "entrance"
    bars = trim_rects(u0, u1, v0, v1, trim_w, face_u0, face_u1, face_v1, show)
    if not bars:
        return None
    items = [("trim", bar, None) for bar in bars]
    if show:
        glass = window_glass_rect(u0, u1, v0, v1, trim_w)
        if glass is None:
            return None
        items.append(("glass", glass, None))
        return items
    laid = door_layout(u0, u1, v0, v1, leaf_w, gap, paired)
    if laid is None:
        return None
    leaves, sidelights = laid
    for index, leaf in enumerate(leaves):
        latch_right = index == 0
        frame = leaf_frame_bars(leaf[0], leaf[1], leaf[2], leaf[3], stile)
        pane = leaf_glass_rect(leaf[0], leaf[1], leaf[2], leaf[3], stile)
        if frame is None or pane is None:
            return None
        hinge = leaf_hinge(leaf[0], leaf[1], latch_right)
        for bar in frame:
            items.append(("leaf", bar, hinge))
        items.append(("leaf_glass", pane, hinge))
        handle = _handle_rect(
            leaf[0], leaf[1], leaf[2], leaf[3], stile, handle_w, handle_len, latch_right)
        if handle is not None:
            items.append(("handle", handle, hinge))
        for plate in _hinge_rects(
                leaf[0], leaf[1], leaf[2], leaf[3], stile, hinge_size, latch_right):
            items.append(("hinge", plate, None))
    for side in sidelights:
        items.append(("glass", side, None))
    return items



def _self_check_double_height():
    assert glass_span(0.0, 12.0) == (0.0, 12.0)
    assert wall_depth(100.0, 0.0) == 100.0
    args = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*args) is None
    laid = double_height_layout(*args)
    assert laid["left_u"] == (1000.0, 2500.0)
    assert laid["right_u"] == (7500.0, 9000.0)
    assert laid["door"] == (2900.0, 7100.0, 0.0, 3000.0)
    assert laid["lowers"][0] == (1000.0, 2500.0, 700.0, 3000.0)
    assert laid["uppers"][0] == (1000.0, 2500.0, 3400.0, 7000.0)
    assert laid["mids"][0] == (1000.0, 2500.0, 3000.0, 3400.0)
    assert laid["mids"][1][0] == 7500.0
    assert laid["large_box"] == (2600.0, 7400.0, 3500.0, 6900.0)
    assert laid["mid_boxes"][0] == (1100.0, 2400.0, 3100.0, 3300.0)
    leaves, sides = door_layout(2900.0, 7100.0, 0.0, 3000.0, 900.0, 10.0, True)
    assert leaves[0] == (4095.0, 4995.0, 0.0, 3000.0)
    assert leaves[1] == (5005.0, 5905.0, 0.0, 3000.0)
    assert sides[0][0] == 2900.0 and sides[1][1] == 7100.0
    assert leaf_hinge(4095.0, 4995.0, True) == (4095.0, 1.0)
    assert leaf_hinge(5005.0, 5905.0, False) == (5905.0, -1.0)

    narrow = (10000.0, 8000.0, 1000.0, 2700.0, 400.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*narrow) == "pair"
    assert double_height_layout(*narrow) is None
    low = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 300.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*low) == "Split height does not leave a lower pane"
    gone = (10000.0, 8000.0, 1000.0, 4000.0, 400.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*gone) == "Door opening is not positive"
    upper = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 7000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*upper) == "Band height does not leave an upper pane"
    assert frame_clearance(0.0, 400.0, 600.0, 50.0) == "Pier width is narrower than the trim"
    assert frame_clearance(400.0, 40.0, 600.0, 50.0) == "Band height is shorter than the trim"
    assert frame_clearance(400.0, 40.0, 0.0, 50.0) == "Top gap does not hold the upper head"
    assert frame_clearance(400.0, 400.0, 600.0, 50.0) is None

    floor = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 0.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    on_floor = double_height_layout(*floor)
    assert on_floor["door"][2] == 0.0
    assert on_floor["lowers"][0][2] == 400.0

    thin = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 3000.0, 150.0, 900.0, 10.0, 100.0)
    band = double_height_layout(*thin)
    assert band is not None
    assert band["mid_boxes"] == [None, None]
    assert band["lowers"][0][2] == 450.0

    touch = (10000.0, 8000.0, 1000.0, 1500.0, 0.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    pier0 = double_height_layout(*touch)
    assert pier0["door"] == (2500.0, 7500.0, 0.0, 3000.0)
    assert SPLIT_HEIGHT_MM == 3000.0
    assert TOP_GAP_MM == 600.0
    assert SIDE_OFFSET_MM == 1000.0
    assert BOTTOM_GAP_MM == 300.0
    assert WINDOW_WIDTH_MM == 1500.0
    assert PIER_MM == 400.0
    assert BAND_HEIGHT_MM == 400.0
    assert TEXT_DEPTH_MM == 50.0
    assert TEXT_HEIGHT_MM == 400.0
    assert GLASS_PUSH_MM == 0.0
    assert TRIM_DEPTH_MM == 100.0
    assert TRIM_WIDTH_MM == 50.0
    assert DOOR_LEAF_WIDTH_MM == 900.0
    assert DOOR_PAIR_GAP_MM == 10.0
    assert DOOR_STILE_MM == 45.0
    assert DOOR_OPEN_DEG == 90.0
    assert TEXT_MARGIN_MM == 100.0
    assert CLADDING_THICKNESS_MM == 100.0
    assert GLASS_THICKNESS_MM == 12.0
    assert CUTTER_OVERLAP_MM == 1.0
    assert HANDLE_LENGTH_MM == 800.0
    assert HANDLE_WIDTH_MM == 30.0
    assert HANDLE_OFFSET_MM == 50.0
    assert HINGE_SIZE_MM == 70.0
    assert HINGE_OFFSET_MM == 18.0
    assert SIGNAGE_TEXT == "BRAND"
    assert SIGNAGE_FONT == "Times New Roman"



if HAS_RHINO:

    import System

    LAYER_CLADDING = "Shopfront_Cladding"
    LAYER_TRIM = "Shopfront_Trim"
    LAYER_GLASS = "Shopfront_Glass"
    LAYER_SIGNAGE = "Shopfront_Signage"
    CURVE_SAMPLES = 128
    CURVE_NORMAL_Z_MAX = 0.25

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def ensure_material(layer, rgb, transparency):
        """Layer color plus a layer material. Updates an existing material."""
        ensure_layer(layer)
        index = rs.LayerMaterialIndex(layer)
        if index < 0:
            index = rs.AddMaterialToLayer(layer)
        if index is None or index < 0:
            rs.LayerColor(layer, rgb)
            return
        rs.MaterialColor(index, rgb)
        rs.MaterialTransparency(index, transparency)
        rs.LayerColor(layer, rgb)

    def _as_brep(obj_id):
        """Brep for a surface or polysurface. None if Rhino cannot coerce it."""
        brep = rs.coercebrep(obj_id)
        if brep is None:
            print("Selected object has no brep")
        return brep

    def _face_sample(face):
        """Point and unit normal on the face. (None, None) if the face has no area."""
        amp = Rhino.Geometry.AreaMassProperties.Compute(face)
        if amp is None:
            return None, None
        ok, u, v = face.ClosestPoint(amp.Centroid)
        if not ok:
            u = face.Domain(0).Mid
            v = face.Domain(1).Mid
        normal = face.NormalAt(u, v)
        if not normal.Unitize():
            return None, None
        return face.PointAt(u, v), normal

    def _stands_up(face, tol):
        """True for a standing wall: flat, or curved with horizontal normals."""
        if face.IsPlanar(tol):
            _point, normal = _face_sample(face)
            return normal is not None and abs(normal.Z) <= 0.02
        for su in (0.2, 0.5, 0.8):
            for sv in (0.2, 0.5, 0.8):
                u = face.Domain(0).ParameterAt(su)
                v = face.Domain(1).ParameterAt(sv)
                normal = face.NormalAt(u, v)
                if not normal.Unitize() or abs(normal.Z) > CURVE_NORMAL_Z_MAX:
                    return False
        return True

    def largest_vertical_face(brep, tol):
        """Largest standing face, flat or curved. None if none."""
        best = None
        best_area = -1.0
        for face in brep.Faces:
            if not _stands_up(face, tol):
                continue
            amp = Rhino.Geometry.AreaMassProperties.Compute(face)
            if amp is None or amp.Area <= best_area:
                continue
            best_area = amp.Area
            best = face
        return best

    def loop_polyline(face):
        """Closed outer-boundary curve, or None."""
        loop = face.OuterLoop
        if loop is None:
            return None
        curve = loop.To3dCurve()
        if curve is None or not curve.IsClosed:
            return None
        return curve

    def _curve_points(curve):
        """Sample points on a closed curve, without the repeated end point."""
        rc, polyline = curve.TryGetPolyline()
        if rc:
            pts = [polyline[i] for i in range(polyline.Count)]
        else:
            pts = [curve.PointAt(t) for t in curve.DivideByCount(64, True)]
        tol = sc.doc.ModelAbsoluteTolerance
        if len(pts) >= 2 and pts[0].DistanceTo(pts[-1]) <= tol:
            pts = pts[:-1]
        return pts

    def _outward_vector(face, flip):
        """Unit face normal. Reversed when flip is set. None if the face has no normal."""
        _sample, normal = _face_sample(face)
        if normal is None:
            return None
        outward = Rhino.Geometry.Vector3d(normal)
        if flip:
            outward.Reverse()
        return outward

    def face_axes(face, flip):
        """Origin, axes, outward normal, width, height. None if the face cannot be framed.

        Origin is the minimum-u, minimum-v corner. u runs along the face, v runs up the face.
        The face occupies u in [0, width] and v in [0, height].
        Outward follows the face normal, reversed when flip is set.
        """
        curve = loop_polyline(face)
        if curve is None:
            print("Shopfront face boundary is not closed")
            return None
        sample, _normal = _face_sample(face)
        outward = _outward_vector(face, flip)
        if sample is None or outward is None:
            print("Face is not vertical")
            return None
        y_axis = Rhino.Geometry.Vector3d(0.0, 0.0, 1.0)
        y_axis -= outward * (y_axis * outward)
        if not y_axis.Unitize():
            print("Face is not vertical")
            return None
        x_axis = Rhino.Geometry.Vector3d.CrossProduct(y_axis, outward)
        if not x_axis.Unitize():
            print("Face is not vertical")
            return None
        pts = _curve_points(curve)
        if len(pts) < 3:
            print("Shopfront face boundary is not closed")
            return None
        us = []
        vs = []
        for pt in pts:
            rel = pt - sample
            us.append(rel * x_axis)
            vs.append(rel * y_axis)
        min_u = min(us)
        min_v = min(vs)
        origin = sample + x_axis * min_u + y_axis * min_v
        width = max(us) - min_u
        height = max(vs) - min_v
        if width <= 0.0 or height <= 0.0:
            print("Face is not vertical")
            return None
        return (origin, x_axis, y_axis, outward, width, height)

    def rect_curve(origin, x_axis, y_axis, u0, v0, u1, v1):
        """Closed rectangle in the face plane. Normal points outward."""

        def corner(u, v):
            return origin + x_axis * u + y_axis * v

        pts = [
            corner(u0, v0),
            corner(u1, v0),
            corner(u1, v1),
            corner(u0, v1),
            corner(u0, v0),
        ]
        return Rhino.Geometry.PolylineCurve(pts)

    def _extrude_face(face, vector):
        """Cap a face along vector. Rhino wants a path curve, not a Vector3d."""
        direction = Rhino.Geometry.Vector3d(vector)
        if direction.IsTiny():
            return None
        outer = face.OuterLoop.To3dCurve()
        if outer is None:
            return None
        start = outer.PointAtStart
        path = Rhino.Geometry.LineCurve(start, start + direction)
        try:
            extruded = face.CreateExtrusion(path, True)
        except Exception:
            return None
        if extruded is None:
            return None
        if isinstance(extruded, Rhino.Geometry.Brep):
            return extruded
        return extruded.ToBrep()

    def capped_extrusion(curve, vector):
        """Solid brep extruded along vector. None if the curve will not cap."""
        direction = Rhino.Geometry.Vector3d(vector)
        length = direction.Length
        if length <= 1e-9 or not direction.Unitize():
            return None
        work = curve.DuplicateCurve()
        rc, plane = work.TryGetPlane()
        if not rc:
            return None
        # Extrusion.Create travels along the curve plane normal.
        if plane.ZAxis * direction < 0.0:
            work.Reverse()
        extrusion = Rhino.Geometry.Extrusion.Create(work, length, True)
        if extrusion is not None:
            brep = extrusion.ToBrep()
            if brep is not None and brep.IsSolid:
                return brep
        surface = Rhino.Geometry.Surface.CreateExtrusion(curve, vector)
        if surface is None:
            return None
        brep = surface.ToBrep().CapPlanarHoles(sc.doc.ModelAbsoluteTolerance)
        if brep is not None and brep.IsSolid:
            return brep
        return None

    def _add_brep(brep, layer):
        """Add a brep on layer. None if Rhino rejects it."""
        if brep is None:
            return None
        obj_id = sc.doc.Objects.AddBrep(brep)
        if obj_id == System.Guid.Empty:
            return None
        rs.ObjectLayer(obj_id, layer)
        return obj_id

    def cut_portals(wall_brep, cutter_breps):
        """Boolean-subtract portal cutters. None and a message if the cut fails."""
        tol = sc.doc.ModelAbsoluteTolerance
        result = Rhino.Geometry.Brep.CreateBooleanDifference(
            [wall_brep], cutter_breps, tol)
        if result is None or len(result) == 0:
            print("Portal cut failed")
            return None
        return list(result)

    def _bbox_in_plane(breps, plane):
        """(min_u, max_u, min_v, max_v) of breps measured on plane axes."""
        us = []
        vs = []
        for brep in breps:
            for corner in brep.GetBoundingBox(True).GetCorners():
                rel = corner - plane.Origin
                us.append(rel * plane.XAxis)
                vs.append(rel * plane.YAxis)
        return min(us), max(us), min(vs), max(vs)

    def _text_outlines(text, font, height, plane, tol):
        """Named font, then Times New Roman, Georgia, and Arial."""
        names = []
        for name in (font, "Times New Roman", "Georgia", "Arial"):
            if name and name not in names:
                names.append(name)
        for name in names:
            curves = Rhino.Geometry.Curve.CreateTextOutlines(
                text, name, height, 0, True, plane, 1.0, tol)
            if curves:
                return curves
        return None

    def _letter_faces(text, height, plane, max_w, max_h, font):
        """Planar letter breps centered on plane.Origin. (faces, used_w, used_h) or None."""
        tol = sc.doc.ModelAbsoluteTolerance
        curves = _text_outlines(text, font, height, plane, tol)
        if not curves:
            return None
        breps = Rhino.Geometry.Brep.CreatePlanarBreps(list(curves), tol)
        if not breps:
            return None
        breps = list(breps)
        min_u, max_u, min_v, max_v = _bbox_in_plane(breps, plane)
        nat_w = max_u - min_u
        nat_h = max_v - min_v
        scale = fit_uniform(nat_w, nat_h, max_w, max_h)
        if scale is None:
            return None
        center = plane.Origin + plane.XAxis * ((min_u + max_u) / 2.0) + plane.YAxis * ((min_v + max_v) / 2.0)
        if scale < 1.0:
            xform_scale = Rhino.Geometry.Transform.Scale(center, scale)
            for brep in breps:
                brep.Transform(xform_scale)
        move = Rhino.Geometry.Transform.Translation(plane.Origin - center)
        for brep in breps:
            brep.Transform(move)
        return breps, nat_w * scale, nat_h * scale

    def _extrude_letters(breps, direction, depth):
        """Extrude planar letter faces. Counters stay open."""
        vec = Rhino.Geometry.Vector3d(direction)
        if not vec.Unitize():
            return []
        vec *= depth
        solids = []
        for brep in breps:
            for face in brep.Faces:
                solid = _extrude_face(face, vec)
                if solid is not None:
                    solids.append(solid)
        return solids

    def add_text_solid(text, height, plane, outward, depth, max_w, max_h, font):
        """Extrude the sign outward on a flat face. Skip letters if outlines fail."""
        made = _letter_faces(text, height, plane, max_w, max_h, font)
        if not made:
            print("Text outlines failed")
            return
        faces, _used_w, _used_h = made
        added = 0
        for solid in _extrude_letters(faces, outward, depth):
            if _add_brep(solid, LAYER_SIGNAGE):
                added += 1
        if added == 0:
            print("Text outlines failed")

    def _prompt_length(label, default_mm, unit_scale, allow_zero):
        """Document-unit length. None if cancelled or out of range."""
        value = rs.GetReal(label, default_mm * unit_scale)
        if value is None:
            return None
        if allow_zero:
            if value < 0.0:
                print("{0} must be zero or positive".format(label))
                return None
        elif value <= 0.0:
            print("{0} must be positive".format(label))
            return None
        return value

    def _setup_layers():
        ensure_material(LAYER_CLADDING, (40, 40, 42), 0.0)
        ensure_material(LAYER_TRIM, (25, 25, 25), 0.0)
        ensure_material(LAYER_GLASS, (190, 220, 225), 0.8)
        ensure_material(LAYER_SIGNAGE, (245, 245, 245), 0.0)

    def _extrude_rect(origin, x_axis, y_axis, u0, v0, u1, v1, vector):
        curve = rect_curve(origin, x_axis, y_axis, u0, v0, u1, v1)
        return capped_extrusion(curve, vector)

    def _clear_preview(ids):
        for obj_id in ids:
            sc.doc.Objects.Delete(obj_id, True)
        sc.doc.Views.Redraw()

    def _add_direction_arrow(origin, direction, length):
        """Red arrow along direction. Returns the preview object ids."""
        vec = Rhino.Geometry.Vector3d(direction)
        if not vec.Unitize() or length <= 0.0:
            return []
        height = length * 0.22
        radius = length * 0.07
        tip = origin + vec * length
        base = tip - vec * height
        plane = Rhino.Geometry.Plane(base, vec)
        cone = Rhino.Geometry.Cone(plane, height, radius)
        ids = []
        line_id = sc.doc.Objects.AddLine(origin, base)
        if line_id != System.Guid.Empty:
            ids.append(line_id)
        brep = cone.ToBrep(True)
        if brep is not None:
            cone_id = sc.doc.Objects.AddBrep(brep)
            if cone_id != System.Guid.Empty:
                ids.append(cone_id)
        for obj_id in ids:
            rs.ObjectColor(obj_id, (220, 40, 40))
        sc.doc.Views.Redraw()
        return ids

    def _pick_face_direction(obj_id):
        """Face-normal flip. Click the surface to flip, Enter to accept. None if cancelled."""
        brep = _as_brep(obj_id)
        if brep is None:
            return None
        face = largest_vertical_face(brep, sc.doc.ModelAbsoluteTolerance)
        if face is None:
            print("No vertical face")
            return None
        sample, normal = _face_sample(face)
        if sample is None or normal is None:
            print("Face is not vertical")
            return None
        bbox = face.GetBoundingBox(True)
        length = bbox.Diagonal.Length * 0.4
        if length <= 0.0:
            length = 1.0
        flipped = False
        ids = []
        gp = Rhino.Input.Custom.GetPoint()
        gp.SetCommandPrompt("Click the surface to flip the face. Enter to accept")
        gp.AcceptNothing(True)
        try:
            gp.Constrain(brep, -1, -1, True)
        except Exception:
            pass
        try:
            while True:
                _clear_preview(ids)
                vec = Rhino.Geometry.Vector3d(normal)
                if flipped:
                    vec.Reverse()
                ids = _add_direction_arrow(sample, vec, length)
                rc = gp.Get()
                if rc == Rhino.Input.GetResult.Cancel:
                    return None
                if rc == Rhino.Input.GetResult.Nothing:
                    return flipped
                if rc != Rhino.Input.GetResult.Point:
                    return None
                flipped = not flipped
        finally:
            _clear_preview(ids)

    def _abs_z(vec):
        if vec is None:
            return 0.0
        copy = Rhino.Geometry.Vector3d(vec)
        if not copy.Unitize():
            return 0.0
        return abs(copy.Z)

    def _partial(face, direction, u, v):
        """Finite-difference partial. direction 0 varies U, 1 varies V."""
        dom = face.Domain(direction)
        span = dom.Max - dom.Min
        eps = span * 1.0e-4
        if eps <= 0.0:
            return None
        if direction == 0:
            u2 = min(dom.Max, u + eps)
            u1 = max(dom.Min, u2 - eps)
            return face.PointAt(u2, v) - face.PointAt(u1, v)
        v2 = min(dom.Max, v + eps)
        v1 = max(dom.Min, v2 - eps)
        return face.PointAt(u, v2) - face.PointAt(u, v1)

    def _iso_along(face, along_dir, up_param):
        """Curve traveling along the shop. along_dir 0 means U runs along the shop."""
        if along_dir == 0:
            return face.IsoCurve(0, up_param)
        return face.IsoCurve(1, up_param)

    def _iso_up(face, along_dir, along_param):
        """Curve traveling up the shop."""
        if along_dir == 0:
            return face.IsoCurve(1, along_param)
        return face.IsoCurve(0, along_param)

    def _curve_rows(curve, count):
        """(arc-length table, Z samples) along a curve. None if it cannot be sampled."""
        ts = curve.DivideByCount(count, True)
        if not ts:
            return None
        arc = []
        zs = []
        prev = None
        acc = 0.0
        for t in ts:
            pt = curve.PointAt(t)
            if prev is not None:
                acc += prev.DistanceTo(pt)
            prev = pt
            arc.append((acc, t))
            zs.append((pt.Z, t))
        if len(arc) < 2:
            return None
        return arc, zs

    def _clean_z_table(samples):
        """(z, param) sorted by Z, with flat repeats dropped. None if not monotonic."""
        trend = z_trend([item[0] for item in samples])
        if trend == 0:
            return None
        ordered = sorted(samples, key=lambda item: item[0])
        span = ordered[-1][0] - ordered[0][0]
        if span <= 0.0:
            return None
        cleaned = [ordered[0]]
        gap = span * 1.0e-6
        for item in ordered[1:]:
            if item[0] > cleaned[-1][0] + gap:
                cleaned.append(item)
        if len(cleaned) < 2:
            return None
        return cleaned

    class ShopCurve(object):
        """Arc length at mid-height, and Z, for one standing curved face.

        ponytail: one arc length, taken at mid-height, is used at every level.
        A wall that flares in plan keeps that single width; sample each height
        if a flare has to size the openings differently.
        """

        def __init__(self, face, along_dir, arc_table, z_table, normal_sign):
            self.face = face
            self.along_dir = along_dir
            self.arc_table = arc_table
            self.z_table = z_table
            self.normal_sign = normal_sign
            self.width = arc_table[-1][0]
            self.z_min = z_table[0][0]
            self.height = z_table[-1][0] - z_table[0][0]
            self.up_increases = z_table[-1][1] >= z_table[0][1]

        def uv(self, u_mm, v_mm):
            """Face (u, v) parameters for a shop position in millimetres-or-doc-units."""
            along_p = lookup_table(self.arc_table, u_mm)
            up_p = lookup_table(self.z_table, self.z_min + v_mm)
            if self.along_dir == 0:
                return along_p, up_p
            return up_p, along_p

        def region_surface(self, u0, u1, v0, v1):
            """Trimmed surface of this shop region. Domain is the region, not the whole wall."""
            ua, va = self.uv(u0, v0)
            ub, vb = self.uv(u1, v1)
            u_interval = Rhino.Geometry.Interval(min(ua, ub), max(ua, ub))
            v_interval = Rhino.Geometry.Interval(min(va, vb), max(va, vb))
            if u_interval.Length <= 1.0e-9 or v_interval.Length <= 1.0e-9:
                return None
            underlying = self.face.UnderlyingSurface()
            if underlying is None:
                return None
            return underlying.Trim(u_interval, v_interval)

        def patch(self, u0, u1, v0, v1):
            """Brep of the face region, or None. Keep the brep alive while using its face."""
            trimmed = self.region_surface(u0, u1, v0, v1)
            if trimmed is None:
                return None
            brep = trimmed.ToBrep()
            if brep is None or brep.Faces.Count == 0:
                return None
            return brep

    def _normal_sign(face, flip):
        """+1 when outward follows the face normal. -1 when the face is flipped."""
        if _outward_vector(face, flip) is None:
            return None
        if flip:
            return -1.0
        return 1.0

    def _map_curve(face, flip, tol):
        """ShopCurve for a standing curved face. None, with a message, if it will not map."""
        u = face.Domain(0).Mid
        v = face.Domain(1).Mid
        du = _partial(face, 0, u, v)
        dv = _partial(face, 1, u, v)
        zu = _abs_z(du)
        zv = _abs_z(dv)
        if max(zu, zv) < 0.85:
            print("Face is not vertical")
            return None
        if zu >= zv:
            along_dir = 1
        else:
            along_dir = 0
        along_mid = face.Domain(along_dir).Mid
        up_curve = _iso_up(face, along_dir, along_mid)
        if up_curve is None or up_curve.GetLength() <= tol:
            print("Face is not vertical")
            return None
        up_rows = _curve_rows(up_curve, CURVE_SAMPLES)
        if up_rows is None:
            print("Face is not vertical")
            return None
        z_table = _clean_z_table(up_rows[1])
        if z_table is None:
            print("Face is not vertical")
            return None
        mid_z = (z_table[0][0] + z_table[-1][0]) / 2.0
        up_param = lookup_table(z_table, mid_z)
        along_curve = _iso_along(face, along_dir, up_param)
        if along_curve is None or along_curve.GetLength() <= tol:
            print("Face is not vertical")
            return None
        along_rows = _curve_rows(along_curve, CURVE_SAMPLES)
        if along_rows is None or along_rows[0][-1][0] <= tol:
            print("Face is not vertical")
            return None
        normal_sign = _normal_sign(face, flip)
        if normal_sign is None:
            print("Face is not vertical")
            return None
        return ShopCurve(face, along_dir, along_rows[0], z_table, normal_sign)

    def _brep_of(result):
        """First Brep from a Rhino call that may return a brep or an out-param tuple."""
        if result is None:
            return None
        if isinstance(result, Rhino.Geometry.Brep):
            return result
        try:
            items = list(result)
        except TypeError:
            return None
        breps = [item for item in items if isinstance(item, Rhino.Geometry.Brep)]
        if not breps:
            return None
        if len(breps) == 1:
            return breps[0]
        joined = Rhino.Geometry.Brep.JoinBreps(breps, sc.doc.ModelAbsoluteTolerance)
        if joined is not None and len(joined) > 0:
            return joined[0]
        return breps[0]

    def _offset_positive(face, distance, tol, solid):
        """Offset along the face normal. distance must be positive. Loose retry if the tight one fails."""
        if distance <= 1.0e-9:
            return None
        for offset_tol in (tol, 0.0):
            try:
                result = Rhino.Geometry.Brep.CreateFromOffsetFace(
                    face, distance, offset_tol, False, solid)
            except Exception:
                result = None
            brep = _brep_of(result)
            if brep is not None:
                return brep
        return None

    def _as_solid(brep, tol):
        if brep is None:
            return None
        if not brep.IsSolid:
            capped = brep.CapPlanarHoles(tol)
            if capped is not None and capped.IsSolid:
                return capped
            return None
        return brep

    def _solid_along_normal(face, distance, tol):
        """Solid from the face to a signed offset. Negative distances flip, then offset positive.

        CreateFromOffsetFace drops a curved face when the distance is negative, which is the
        outward side whenever the face normal already points that way.
        """
        if abs(distance) <= 1.0e-9:
            return None
        brep = face.DuplicateFace(True)
        dist = distance
        if dist < 0.0:
            brep.Flip()
            dist = -dist
        return _as_solid(_offset_positive(brep.Faces[0], dist, tol, True), tol)

    def _move_face(face, distance, tol):
        """Face shifted by a signed distance. The copy's normal matches the original."""
        if abs(distance) <= 1.0e-9:
            return None
        brep = face.DuplicateFace(True)
        dist = distance
        flipped = False
        if dist < 0.0:
            brep.Flip()
            dist = -dist
            flipped = True
        moved = _offset_positive(brep.Faces[0], dist, tol, False)
        if moved is None or moved.Faces.Count == 0:
            return None
        if flipped:
            moved.Flip()
        return moved

    def _thicken(face, outward_start, outward_end, normal_sign, tol):
        """Solid between two outward distances. Positive is toward the exterior."""
        d0 = normal_sign * outward_start
        d1 = normal_sign * outward_end
        if abs(d1 - d0) <= 1.0e-9:
            return None
        if abs(d0) <= 1.0e-9:
            return _solid_along_normal(face, d1, tol)
        moved = _move_face(face, d0, tol)
        if moved is None:
            return None
        return _solid_along_normal(moved.Faces[0], d1 - d0, tol)

    def _flat_rect_surface(width, height):
        hw = width / 2.0
        hh = height / 2.0
        return Rhino.Geometry.NurbsSurface.CreateFromCorners(
            Rhino.Geometry.Point3d(-hw, -hh, 0.0),
            Rhino.Geometry.Point3d(hw, -hh, 0.0),
            Rhino.Geometry.Point3d(hw, hh, 0.0),
            Rhino.Geometry.Point3d(-hw, hh, 0.0))

    def _surface_normal(srf):
        normal = srf.NormalAt(srf.Domain(0).Mid, srf.Domain(1).Mid)
        if not normal.Unitize():
            return None
        return normal

    def _oriented_target(srf, shop):
        """Nurbs surface whose U runs along the shop and whose V runs up."""
        if srf is None:
            return None
        if not isinstance(srf, Rhino.Geometry.NurbsSurface):
            srf = srf.ToNurbsSurface()
        else:
            srf = srf.Duplicate()
        if srf is None:
            return None
        if shop.along_dir == 1:
            srf.Transpose()
        if not shop.up_increases:
            srf.Reverse(1)
        return srf

    def _flow_text(text, text_height, text_depth, text_box, shop, outward, font):
        """Flow extruded letters onto the curved face, outward."""
        cx, cy, max_w, max_h = text_box
        made = _letter_faces(text, text_height, Rhino.Geometry.Plane.WorldXY, max_w, max_h, font)
        if not made:
            print("Text outlines failed")
            return
        faces, used_w, used_h = made
        target = _oriented_target(shop.region_surface(
            cx - used_w / 2.0, cx + used_w / 2.0,
            cy - used_h / 2.0, cy + used_h / 2.0), shop)
        base = _flat_rect_surface(used_w, used_h)
        if target is None or base is None:
            print("Text outlines failed")
            return
        normal = _surface_normal(target)
        sign = 1.0
        if normal is not None and outward is not None and outward * normal < 0.0:
            sign = -1.0
        solids = _extrude_letters(faces, Rhino.Geometry.Vector3d(0.0, 0.0, sign), text_depth)
        if not solids:
            print("Text outlines failed")
            return
        try:
            morph = Rhino.Geometry.Morphs.SporphSpaceMorph(base, target)
        except Exception:
            print("Text outlines failed")
            return
        added = 0
        for solid in solids:
            dup = solid.DuplicateBrep()
            try:
                ok = morph.Morph(dup)
            except Exception:
                ok = False
            if (ok is None or ok) and _add_brep(dup, LAYER_SIGNAGE):
                added += 1
        if added == 0:
            print("Text outlines failed")

    def _swing_open(brep, hinge_pt, swing_sign, tangent, inward):
        """Rotate a leaf inward about a vertical hinge. +swing_sign follows +tangent."""
        if brep is None or not swing_sign:
            return brep
        if tangent.Length <= 1.0e-9:
            return brep
        axis = Rhino.Geometry.Vector3d(0.0, 0.0, 1.0)
        toward = Rhino.Geometry.Vector3d.CrossProduct(axis, tangent)
        if toward.Length <= 1.0e-9:
            return brep
        hand = 1.0 if toward * inward >= 0.0 else -1.0
        angle = math.radians(DOOR_OPEN_DEG) * swing_sign * hand
        xform = Rhino.Geometry.Transform.Rotation(angle, axis, hinge_pt)
        brep.Transform(xform)
        return brep

    def _curved_hinge(shop, hinge_u, street_out):
        """Hinge point on the door face, tangent along the shop, and the inward vector."""
        along = min(max(hinge_u, 0.0), shop.width)
        su, sv = shop.uv(along, 0.0)
        pt = shop.face.PointAt(su, sv)
        step = max(shop.width * 1.0e-3, 1.0e-6)
        ahead = along + step if along + step <= shop.width else along - step
        su2, sv2 = shop.uv(ahead, 0.0)
        tangent = shop.face.PointAt(su2, sv2) - pt
        if ahead < along:
            tangent.Reverse()
        normal = shop.face.NormalAt(su, sv)
        if not normal.Unitize():
            return None
        pt = pt + normal * (shop.normal_sign * street_out)
        inward = Rhino.Geometry.Vector3d(normal)
        if shop.normal_sign > 0.0:
            inward.Reverse()
        return pt, tangent, inward

    def _flat_item(origin, x_axis, y_axis, outward, inward, rect, tag, hinge,
                   depth, glass_th, glass_push, trim_depth, door_th, handle_off, hinge_off):
        """Extrude one tagged rectangle on a flat face. Door leaves swing inward.

        Glass starts at the shopfront face, or glass_push inward from it.
        """
        a0, a1, b0, b1 = rect
        pane = glass_th if glass_th < door_th else door_th
        used = pane if tag == "leaf_glass" else glass_th
        if tag == "trim":
            base, vec, layer = origin, outward * trim_depth, LAYER_TRIM
        elif tag == "glass":
            base = origin + inward * glass_push
            vec, layer = inward * used, LAYER_GLASS
        elif tag == "leaf":
            base = origin + inward * glass_push
            vec, layer = inward * door_th, LAYER_TRIM
        elif tag == "leaf_glass":
            mid = glass_push + door_th / 2.0
            base = origin + inward * (mid - used / 2.0)
            vec, layer = inward * used, LAYER_GLASS
        elif tag == "handle":
            base = origin + inward * glass_push
            vec, layer = outward * handle_off, LAYER_TRIM
        elif tag == "hinge":
            base = origin + inward * glass_push
            vec, layer = outward * hinge_off, LAYER_TRIM
        else:
            return
        solid = _extrude_rect(base, x_axis, y_axis, a0, b0, a1, b1, vec)
        if hinge is not None and tag in ("leaf", "leaf_glass", "handle"):
            hinge_u, swing_sign = hinge
            hinge_pt = origin + x_axis * hinge_u + inward * glass_push
            solid = _swing_open(solid, hinge_pt, swing_sign, x_axis, inward)
        _add_brep(solid, layer)

    def _curved_item(shop, rect, tag, hinge, depth, glass_th, glass_push, trim_depth, door_th,
                     handle_off, hinge_off, tol):
        """Thicken one tagged rectangle on a curved face. Door leaves swing inward."""
        a0, a1, b0, b1 = rect
        patch = shop.patch(a0, a1, b0, b1)
        if patch is None:
            return
        face = patch.Faces[0]
        pane = glass_th if glass_th < door_th else door_th
        used = pane if tag == "leaf_glass" else glass_th
        sign = shop.normal_sign
        if tag == "trim":
            solid, layer = _thicken(face, 0.0, trim_depth, sign, tol), LAYER_TRIM
        elif tag == "glass":
            solid = _thicken(face, -glass_push, -(glass_push + used), sign, tol)
            layer = LAYER_GLASS
        elif tag == "leaf":
            solid = _thicken(face, -glass_push, -(glass_push + door_th), sign, tol)
            layer = LAYER_TRIM
        elif tag == "leaf_glass":
            mid = glass_push + door_th / 2.0
            half = used / 2.0
            solid = _thicken(face, -(mid - half), -(mid + half), sign, tol)
            layer = LAYER_GLASS
        elif tag == "handle":
            street = -glass_push
            solid = _thicken(face, street, street + handle_off, sign, tol)
            layer = LAYER_TRIM
        elif tag == "hinge":
            street = -glass_push
            solid = _thicken(face, street, street + hinge_off, sign, tol)
            layer = LAYER_TRIM
        else:
            return
        if hinge is not None and tag in ("leaf", "leaf_glass", "handle") and solid is not None:
            hinge_u, swing_sign = hinge
            framed = _curved_hinge(shop, hinge_u, -glass_push)
            if framed is not None:
                pt, tangent, inward_vec = framed
                solid = _swing_open(solid, pt, swing_sign, tangent, inward_vec)
        _add_brep(solid, layer)


    def _sign_parts(box):
        u0, u1, v0, v1 = box
        return (u0 + u1) / 2.0, (v0 + v1) / 2.0, u1 - u0, v1 - v0

    def _opening_items(u0, u1, v0, v1, kind, trim_width, face_u1, face_v1, unit_scale):
        return opening_solids(
            u0, u1, v0, v1, kind, trim_width, 0.0, face_u1, face_v1,
            DOOR_LEAF_WIDTH_MM * unit_scale,
            DOOR_PAIR_GAP_MM * unit_scale,
            DOOR_STILE_MM * unit_scale,
            HANDLE_LENGTH_MM * unit_scale,
            HANDLE_WIDTH_MM * unit_scale,
            HINGE_SIZE_MM * unit_scale,
            True)

    def _collect(rects, kind, trim_width, face_u1, face_v1, unit_scale):
        groups = []
        for u0, u1, v0, v1 in rects:
            items = _opening_items(u0, u1, v0, v1, kind, trim_width, face_u1, face_v1, unit_scale)
            if not items:
                return None
            groups.append(items)
        return groups

    def _layout_or_stop(width, height, side, window, pier, top, bottom, split, band, trim_width, unit_scale):
        args = (
            width, height, side, window, pier, top, bottom, split, band,
            DOOR_LEAF_WIDTH_MM * unit_scale,
            DOOR_PAIR_GAP_MM * unit_scale,
            TEXT_MARGIN_MM * unit_scale,
        )
        problem = double_height_problem(*args)
        if problem == "pair":
            print("Door opening is narrower than a pair")
            return None
        if problem:
            print(problem)
            return None
        blocked = frame_clearance(pier, band, top, trim_width)
        if blocked:
            print(blocked)
            return None
        return double_height_layout(*args)

    def _cut_wall(wall, cutters):
        pieces = cut_portals(wall, cutters)
        if not pieces:
            return False
        for piece in pieces:
            _add_brep(piece, LAYER_CLADDING)
        return True

    def _place_signs(text, text_height, text_depth, font, boxes, place):
        if not text:
            return
        for box in boxes:
            if box is not None:
                place(_sign_parts(box))

    def _build_flat(face, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
                    text_depth, text_height, font, trim_depth, trim_width, depth, glass_push):
        framed_face = face_axes(face, flip)
        if framed_face is None:
            return
        origin, x_axis, y_axis, outward, width, height = framed_face
        laid = _layout_or_stop(
            width, height, side, window, pier, top, bottom, split, band, trim_width, unit_scale)
        if laid is None:
            return
        panes = laid["lowers"] + laid["uppers"]
        holes = []
        for rect in panes:
            hole = window_glass_rect(rect[0], rect[1], rect[2], rect[3], trim_width)
            if hole is None:
                print("Portal frame does not fit")
                return
            holes.append(hole)
        window_groups = _collect(panes, "window", trim_width, width, height, unit_scale)
        door = laid["door"]
        door_items = _opening_items(
            door[0], door[1], door[2], door[3], "entrance", trim_width, width, height, unit_scale)
        if window_groups is None or not door_items:
            print("Portal frame does not fit")
            return
        _setup_layers()
        inward = Rhino.Geometry.Vector3d(outward)
        inward.Reverse()
        wall = _extrude_rect(origin, x_axis, y_axis, 0.0, 0.0, width, height, inward * depth)
        if wall is None:
            print("Wall extrusion failed")
            return
        overlap = CUTTER_OVERLAP_MM * unit_scale
        outer_origin = origin + outward * overlap
        cutter_vec = inward * (depth + 2.0 * overlap)
        cutters = []
        for hu0, hu1, hv0, hv1 in holes + [door]:
            cutter = _extrude_rect(outer_origin, x_axis, y_axis, hu0, hv0, hu1, hv1, cutter_vec)
            if cutter is None:
                print("Portal cut failed")
                return
            cutters.append(cutter)
        if not _cut_wall(wall, cutters):
            return
        glass_th = GLASS_THICKNESS_MM * unit_scale
        door_th = DOOR_STILE_MM * unit_scale
        handle_off = HANDLE_OFFSET_MM * unit_scale
        hinge_off = HINGE_OFFSET_MM * unit_scale
        groups = window_groups + [door_items]
        for items in groups:
            for tag, rect, hinge in items:
                _flat_item(
                    origin, x_axis, y_axis, outward, inward, rect, tag, hinge,
                    depth, glass_th, glass_push, trim_depth, door_th, handle_off, hinge_off)

        def place(parts):
            cx, cy, max_w, max_h = parts
            center = origin + x_axis * cx + y_axis * cy
            plane = Rhino.Geometry.Plane(center, x_axis, y_axis)
            add_text_solid(text, text_height, plane, outward, text_depth, max_w, max_h, font)

        _place_signs(
            text, text_height, text_depth, font,
            [laid["large_box"]] + laid["mid_boxes"], place)

    def _build_curved(face, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
                      text_depth, text_height, font, trim_depth, trim_width, depth, glass_push, tol):
        shop = _map_curve(face, flip, tol)
        if shop is None:
            return
        laid = _layout_or_stop(
            shop.width, shop.height, side, window, pier, top, bottom, split, band, trim_width, unit_scale)
        if laid is None:
            return
        panes = laid["lowers"] + laid["uppers"]
        holes = []
        for rect in panes:
            hole = window_glass_rect(rect[0], rect[1], rect[2], rect[3], trim_width)
            if hole is None:
                print("Portal frame does not fit")
                return
            holes.append(hole)
        window_groups = _collect(panes, "window", trim_width, shop.width, shop.height, unit_scale)
        door = laid["door"]
        door_items = _opening_items(
            door[0], door[1], door[2], door[3], "entrance",
            trim_width, shop.width, shop.height, unit_scale)
        if window_groups is None or not door_items:
            print("Portal frame does not fit")
            return
        outward = _outward_vector(face, flip)
        _setup_layers()
        wall = _thicken(face, 0.0, -depth, shop.normal_sign, tol)
        if wall is None:
            print("Wall extrusion failed")
            return
        overlap = CUTTER_OVERLAP_MM * unit_scale
        cutters = []
        for hu0, hu1, hv0, hv1 in holes + [door]:
            patch = shop.patch(hu0, hu1, hv0, hv1)
            if patch is None:
                print("Portal cut failed")
                return
            cutter = _thicken(
                patch.Faces[0], overlap, -(depth + overlap), shop.normal_sign, tol)
            if cutter is None:
                print("Portal cut failed")
                return
            cutters.append(cutter)
        if not _cut_wall(wall, cutters):
            return
        glass_th = GLASS_THICKNESS_MM * unit_scale
        door_th = DOOR_STILE_MM * unit_scale
        handle_off = HANDLE_OFFSET_MM * unit_scale
        hinge_off = HINGE_OFFSET_MM * unit_scale
        for items in window_groups + [door_items]:
            for tag, rect, hinge in items:
                _curved_item(
                    shop, rect, tag, hinge, depth, glass_th, glass_push, trim_depth,
                    door_th, handle_off, hinge_off, tol)

        def place(parts):
            _flow_text(text, text_height, text_depth, parts, shop, outward, font)

        _place_signs(
            text, text_height, text_depth, font,
            [laid["large_box"]] + laid["mid_boxes"], place)

    def _build(obj_id, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
               text_depth, text_height, font, glass_push, trim_depth, trim_width):
        brep = _as_brep(obj_id)
        if brep is None:
            return
        tol = sc.doc.ModelAbsoluteTolerance
        face = largest_vertical_face(brep, tol)
        if face is None:
            print("No vertical face")
            return
        depth = wall_depth(CLADDING_THICKNESS_MM * unit_scale, glass_push)
        if depth is None:
            return
        if face.IsPlanar(tol):
            _build_flat(
                face, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
                text_depth, text_height, font, trim_depth, trim_width, depth, glass_push)
            return
        _build_curved(
            face, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
            text_depth, text_height, font, trim_depth, trim_width, depth, glass_push, tol)

    def generate():
        """Prompt, then build the double-height entrance. Keeps the input."""
        obj_id = rs.GetObject(
            "Select shopfront surface or polysurface",
            rs.filter.surface | rs.filter.polysurface)
        if not obj_id:
            return
        flip = _pick_face_direction(obj_id)
        if flip is None:
            return
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        text = rs.GetString("Signage text", SIGNAGE_TEXT)
        if text is None:
            return
        text = text.strip()
        font = rs.GetString("Signage font", SIGNAGE_FONT)
        if font is None:
            return
        font = font.strip() or SIGNAGE_FONT
        split = _prompt_length("Split height", SPLIT_HEIGHT_MM, unit_scale, False)
        if split is None:
            return
        top = _prompt_length("Top gap", TOP_GAP_MM, unit_scale, True)
        if top is None:
            return
        side = _prompt_length("Side offset", SIDE_OFFSET_MM, unit_scale, True)
        if side is None:
            return
        bottom = _prompt_length("Bottom gap", BOTTOM_GAP_MM, unit_scale, True)
        if bottom is None:
            return
        window = _prompt_length("Window width", WINDOW_WIDTH_MM, unit_scale, False)
        if window is None:
            return
        pier = _prompt_length("Pier width", PIER_MM, unit_scale, True)
        if pier is None:
            return
        band = _prompt_length("Band height", BAND_HEIGHT_MM, unit_scale, False)
        if band is None:
            return
        text_depth = _prompt_length("Signage extrusion depth", TEXT_DEPTH_MM, unit_scale, False)
        if text_depth is None:
            return
        text_height = _prompt_length("Signage text height", TEXT_HEIGHT_MM, unit_scale, False)
        if text_height is None:
            return
        glass_push = _prompt_length("Glass push inward", GLASS_PUSH_MM, unit_scale, True)
        if glass_push is None:
            return
        trim_depth = _prompt_length("Portal trim extrusion", TRIM_DEPTH_MM, unit_scale, False)
        if trim_depth is None:
            return
        trim_width = _prompt_length("Portal trim width", TRIM_WIDTH_MM, unit_scale, False)
        if trim_width is None:
            return
        rs.EnableRedraw(False)
        try:
            _build(
                obj_id, flip, unit_scale, side, window, pier, top, bottom, split, band, text,
                text_depth, text_height, font, glass_push, trim_depth, trim_width)
        finally:
            rs.EnableRedraw(True)



def main():
    _self_check_double_height()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
