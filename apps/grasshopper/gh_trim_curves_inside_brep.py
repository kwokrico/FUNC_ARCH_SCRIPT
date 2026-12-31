# -*- coding: utf-8 -*-
"""Trim the part of each curve that lies on a planar brep.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

A piece is overlap when it lies on the brep plane, within tolerance, and on
the face (interior or boundary). That piece is removed. Pieces outside the
face, pieces across a hole, and curves that are not on the plane stay.
A line that crosses the face comes back as separate pieces, in the original
direction. A curve that lies fully on the face is dropped, including when it
never meets the boundary.

Inputs (rename in the component; Type Hint / Access):
  curves   Curve / List  - lines or curves to trim
  brep     Brep / Item   - one planar brep (holes are not overlap)
  tol      float / Item  - plane and sliver tolerance (default TOL_MM).
                           Empty wire or 0 uses TOL_MM. A float input with
                           nothing wired arrives as 0.

Outputs (rename in the component):
  trimmed  - curve pieces with the on-face overlap removed

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

def unit_scale_from_mm():
    """Document units per millimetre. CPython self-check uses 1.0."""
    if not HAS_RHINO:
        return 1.0
    import Rhino
    import scriptcontext
    return Rhino.RhinoMath.UnitScale(
        Rhino.UnitSystem.Millimeters,
        scriptcontext.doc.ModelUnitSystem,
    )


try:
    _INTEGER_TYPES = (int, long)  # noqa: F821
except NameError:
    _INTEGER_TYPES = (int,)

TOL_MM = 0.1
PARAM_EPS = 1e-9
PARALLEL_EPS = 1e-10
PLANE_ANGLE_DEG = 0.01
INSIDE_SAMPLE_COUNT = 5
_INPUT_NAMES = "curves, brep, tol"


def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def _dist2(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return math.sqrt(dx * dx + dy * dy)


def _cross2(ax, ay, bx, by):
    return ax * by - ay * bx


def _lerp2(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _open_ring(ring):
    """Corner list without a repeated closing point."""
    pts = [(float(point[0]), float(point[1])) for point in ring]
    if len(pts) >= 2 and _dist2(pts[0], pts[-1]) <= PARAM_EPS:
        pts = pts[:-1]
    return pts


def _tolerance(tol, default_mm):
    """Positive length. None, [], or a value <= 0 uses default_mm.

    Grasshopper gives a float input 0 when the wire is empty.
    """
    if tol is None or tol == []:
        return float(default_mm)
    if isinstance(tol, (list, tuple)):
        if len(tol) == 0:
            return float(default_mm)
        tol = tol[0]
        if tol is None:
            return float(default_mm)
    number = float(tol)
    if number <= 0.0:
        return float(default_mm)
    return number


def is_overlap(distance_to_plane, face_label, tol_mm):
    """True when this piece lies on the face and should be removed.

    face_label is 'interior', 'boundary', 'exterior', or 'unset'.
    A piece farther than tol_mm from the plane is kept. On the plane,
    interior and boundary are the overlap. Exterior (including a hole) stays.
    """
    if distance_to_plane > float(tol_mm):
        return False
    return face_label == "interior" or face_label == "boundary"


def fully_inside(sample_labels):
    """True when every sample lies on the face, so the whole curve is deleted.

    An empty list is not inside. One exterior sample keeps the curve.
    Boundary counts as on the face.
    """
    if not sample_labels:
        return False
    for label in sample_labels:
        if label != "interior" and label != "boundary":
            return False
    return True


def merge_face_label(first, second):
    """Interior wins, then boundary. Otherwise the point is exterior."""
    if first == "interior" or second == "interior":
        return "interior"
    if first == "boundary" or second == "boundary":
        return "boundary"
    return "exterior"


def lengths_cover(overlap_length, curve_length, tol_mm):
    """True when one overlap is as long as the curve, within tol_mm."""
    if curve_length <= 0.0:
        return False
    return float(overlap_length) + float(tol_mm) >= float(curve_length)


def overlap_covers_curve(intervals, domain_min, domain_max, tol_param):
    """True when the parameter intervals cover the whole domain.

    Gaps larger than tol_param mean some of the curve is not overlap.
    """
    span = domain_max - domain_min
    if span <= 0.0 or not intervals:
        return False
    merged = []
    for start, end in intervals:
        lo = min(start, end)
        hi = max(start, end)
        if hi < domain_min or lo > domain_max:
            continue
        lo = max(lo, domain_min)
        hi = min(hi, domain_max)
        merged.append((lo, hi))
    if not merged:
        return False
    merged.sort()
    cursor = domain_min
    for lo, hi in merged:
        if lo > cursor + tol_param:
            return False
        if hi > cursor:
            cursor = hi
    return cursor >= domain_max - tol_param


def sample_params(domain_min, domain_max, count, closed):
    """Parameters along a domain. A closed domain does not repeat the seam."""
    span = domain_max - domain_min
    count = int(count)
    if span <= 0.0 or count < 1:
        return []
    if closed:
        return [
            domain_min + span * (index / float(count))
            for index in range(count)
        ]
    if count == 1:
        return [domain_min + span * 0.5]
    return [
        domain_min + span * (index / float(count - 1))
        for index in range(count)
    ]


def drop_whole_curve(sample_labels, covered):
    """True when this curve is removed instead of trimmed.

    `covered` is True when the on-face overlap already spans the curve.
    """
    if fully_inside(sample_labels):
        return True
    return bool(covered)


def _dist_point_segment(point, start, end):
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length2 = dx * dx + dy * dy
    if length2 <= 0.0:
        return _dist2(point, start)
    t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length2
    t = _clamp(t, 0.0, 1.0)
    proj = (start[0] + dx * t, start[1] + dy * t)
    return _dist2(point, proj)


def _on_ring_boundary(point, ring, tol_mm):
    count = len(ring)
    for index in range(count):
        if _dist_point_segment(point, ring[index], ring[(index + 1) % count]) <= tol_mm:
            return True
    return False


def _point_in_ring(point, ring):
    """Even-odd test. The caller checks the boundary first."""
    x = point[0]
    y = point[1]
    inside = False
    count = len(ring)
    prev = count - 1
    for index in range(count):
        xi, yi = ring[index]
        xj, yj = ring[prev]
        crosses = (yi > y) != (yj > y)
        if crosses:
            x_hit = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_hit:
                inside = not inside
        prev = index
    return inside


def point_on_face_label(point, outer, holes, tol_mm):
    """'interior', 'boundary', or 'exterior' for one planar face.

    A hole is exterior: the curve there does not lie on the surface.
    """
    if holes is None:
        holes = []
    rings = [outer]
    rings.extend(holes)
    for ring in rings:
        if _on_ring_boundary(point, ring, tol_mm):
            return "boundary"
    if not _point_in_ring(point, outer):
        return "exterior"
    for hole in holes:
        if _point_in_ring(point, hole):
            return "exterior"
    return "interior"


def _in_unit(value):
    return -PARAM_EPS <= value <= 1.0 + PARAM_EPS


def _split_params_on_ring(start, end, ring, tol_mm):
    """Parameters on start→end where it crosses or runs along the ring."""
    ax, ay = start
    bx, by = end
    abx = bx - ax
    aby = by - ay
    ab_len2 = abx * abx + aby * aby
    ab_len = math.sqrt(ab_len2)
    params = []
    count = len(ring)
    for index in range(count):
        cx, cy = ring[index]
        dx, dy = ring[(index + 1) % count]
        cdx = dx - cx
        cdy = dy - cy
        denom = _cross2(abx, aby, cdx, cdy)
        acx = cx - ax
        acy = cy - ay
        scale = max(1.0, ab_len * math.sqrt(cdx * cdx + cdy * cdy))
        if abs(denom) <= PARALLEL_EPS * scale:
            if ab_len <= tol_mm:
                continue
            if abs(_cross2(acx, acy, abx, aby)) > PARALLEL_EPS * scale:
                continue
            t_c = (acx * abx + acy * aby) / ab_len2
            t_d = ((dx - ax) * abx + (dy - ay) * aby) / ab_len2
            lo = max(min(t_c, t_d), 0.0)
            hi = min(max(t_c, t_d), 1.0)
            if (hi - lo) * ab_len > tol_mm:
                params.append(lo)
                params.append(hi)
            continue
        t = _cross2(acx, acy, cdx, cdy) / denom
        u = _cross2(acx, acy, abx, aby) / denom
        if _in_unit(t) and _in_unit(u):
            params.append(_clamp(t, 0.0, 1.0))
    return params


def _unique_params(params):
    """Sorted parameters on [0, 1], always including both ends."""
    ordered = [0.0, 1.0]
    ordered.extend(params)
    ordered.sort()
    kept = []
    for t in ordered:
        if t < -PARAM_EPS or t > 1.0 + PARAM_EPS:
            continue
        t = _clamp(t, 0.0, 1.0)
        if kept and abs(t - kept[-1]) <= PARAM_EPS:
            continue
        kept.append(t)
    return kept


def trim_segment_outside(start, end, outer, holes, tol_mm):
    """Straight segment with the on-face portion removed.

    Returns a list of ((x, y), (x, y)) in the segment direction.
    `holes` are rings that are not surface. None means no holes.
    """
    if holes is None:
        holes = []
    start = (float(start[0]), float(start[1]))
    end = (float(end[0]), float(end[1]))
    outer_ring = _open_ring(outer)
    hole_rings = [_open_ring(hole) for hole in holes]
    if len(outer_ring) < 3:
        raise ValueError(
            "brep outline needs at least 3 corners, got {0}".format(len(outer_ring))
        )
    if _dist2(start, end) <= tol_mm:
        return []
    params = _split_params_on_ring(start, end, outer_ring, tol_mm)
    for hole in hole_rings:
        params.extend(_split_params_on_ring(start, end, hole, tol_mm))
    pieces = []
    stops = _unique_params(params)
    for index in range(len(stops) - 1):
        t0 = stops[index]
        t1 = stops[index + 1]
        if t1 - t0 <= PARAM_EPS:
            continue
        a = _lerp2(start, end, t0)
        b = _lerp2(start, end, t1)
        if _dist2(a, b) <= tol_mm:
            continue
        mid = _lerp2(start, end, (t0 + t1) * 0.5)
        label = point_on_face_label(mid, outer_ring, hole_rings, tol_mm)
        if is_overlap(0.0, label, tol_mm):
            continue
        pieces.append((a, b))
    return pieces


def _near2(a, b, tol):
    return _dist2(a, b) <= tol


def _self_check_trim_curves():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Line vs square, hole, and the on-plane overlap rule. No Rhino calls."""
    tol = 1e-6
    square = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    assert point_on_face_label((0.5, 0.5), square, [], tol) == "interior"
    assert point_on_face_label((0.5, 0.0), square, [], tol) == "boundary"
    assert point_on_face_label((2.0, 0.5), square, [], tol) == "exterior"
    assert is_overlap(0.0, "interior", 0.1) is True
    assert is_overlap(0.0, "boundary", 0.1) is True
    assert is_overlap(0.0, "exterior", 0.1) is False
    assert is_overlap(0.2, "interior", 0.1) is False
    assert is_overlap(0.1, "interior", 0.1) is True
    assert fully_inside(["interior", "interior", "boundary"]) is True
    assert fully_inside(["interior", "exterior"]) is False
    assert fully_inside([]) is False
    assert merge_face_label("exterior", "interior") == "interior"
    assert merge_face_label("exterior", "boundary") == "boundary"
    assert merge_face_label("exterior", "exterior") == "exterior"
    assert lengths_cover(10.0, 10.0, 0.1) is True
    assert lengths_cover(9.95, 10.0, 0.1) is True
    assert lengths_cover(5.0, 10.0, 0.1) is False
    assert overlap_covers_curve([(0.0, 1.0)], 0.0, 1.0, 1e-6) is True
    assert overlap_covers_curve([(0.0, 0.4), (0.4, 1.0)], 0.0, 1.0, 1e-6) is True
    assert overlap_covers_curve([(0.2, 0.8)], 0.0, 1.0, 1e-6) is False
    assert overlap_covers_curve([], 0.0, 1.0, 1e-6) is False
    assert overlap_covers_curve([(0.0, 0.5), (0.6, 1.0)], 0.0, 1.0, 1e-6) is False
    open_params = sample_params(0.0, 10.0, 5, False)
    assert open_params[0] == 0.0 and open_params[-1] == 10.0 and len(open_params) == 5
    closed_params = sample_params(0.0, 10.0, 4, True)
    assert closed_params[0] == 0.0 and abs(closed_params[-1] - 7.5) < 1e-9
    assert drop_whole_curve(["interior", "interior"], False) is True
    assert drop_whole_curve(["interior", "exterior"], False) is False
    assert drop_whole_curve(["exterior"], True) is True
    assert _tolerance(None, TOL_MM) == TOL_MM
    assert _tolerance([], TOL_MM) == TOL_MM
    assert _tolerance(0.0, TOL_MM) == TOL_MM
    assert _tolerance(0.25, TOL_MM) == 0.25
    assert _tolerance([0.5], TOL_MM) == 0.5

    pieces = trim_segment_outside((-1.0, 0.5), (2.0, 0.5), square, [], tol)
    assert len(pieces) == 2
    assert _near2(pieces[0][0], (-1.0, 0.5), tol)
    assert _near2(pieces[0][1], (0.0, 0.5), tol)
    assert _near2(pieces[1][0], (1.0, 0.5), tol)
    assert _near2(pieces[1][1], (2.0, 0.5), tol)

    started_inside = trim_segment_outside((0.5, 0.5), (2.0, 0.5), square, [], tol)
    assert len(started_inside) == 1
    assert _near2(started_inside[0][0], (1.0, 0.5), tol)
    assert _near2(started_inside[0][1], (2.0, 0.5), tol)

    assert trim_segment_outside((0.2, 0.2), (0.8, 0.8), square, [], tol) == []

    outside = trim_segment_outside((2.0, 2.0), (3.0, 2.0), square, [], tol)
    assert len(outside) == 1
    assert _near2(outside[0][0], (2.0, 2.0), tol)
    assert _near2(outside[0][1], (3.0, 2.0), tol)

    along = trim_segment_outside((-1.0, 0.0), (2.0, 0.0), square, [], tol)
    assert len(along) == 2
    assert _near2(along[0][0], (-1.0, 0.0), tol)
    assert _near2(along[0][1], (0.0, 0.0), tol)
    assert _near2(along[1][0], (1.0, 0.0), tol)
    assert _near2(along[1][1], (2.0, 0.0), tol)

    diagonal = trim_segment_outside((-1.0, -1.0), (2.0, 2.0), square, [], tol)
    assert len(diagonal) == 2
    assert _near2(diagonal[0][1], (0.0, 0.0), tol)
    assert _near2(diagonal[1][0], (1.0, 1.0), tol)

    outer = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    hole = [(4.0, 4.0), (6.0, 4.0), (6.0, 6.0), (4.0, 6.0)]
    assert point_on_face_label((5.0, 5.0), outer, [hole], tol) == "exterior"
    assert point_on_face_label((1.0, 1.0), outer, [hole], tol) == "interior"
    assert point_on_face_label((5.0, 4.0), outer, [hole], tol) == "boundary"
    through_hole = trim_segment_outside((-1.0, 5.0), (11.0, 5.0), outer, [hole], tol)
    assert len(through_hole) == 3
    assert _near2(through_hole[0][0], (-1.0, 5.0), tol)
    assert _near2(through_hole[0][1], (0.0, 5.0), tol)
    assert _near2(through_hole[1][0], (4.0, 5.0), tol)
    assert _near2(through_hole[1][1], (6.0, 5.0), tol)
    assert _near2(through_hole[2][0], (10.0, 5.0), tol)
    assert _near2(through_hole[2][1], (11.0, 5.0), tol)
    only_hole = trim_segment_outside((4.5, 5.0), (5.5, 5.0), outer, [hole], tol)
    assert len(only_hole) == 1
    assert _near2(only_hole[0][0], (4.5, 5.0), tol)
    assert _near2(only_hole[0][1], (5.5, 5.0), tol)

    class _DocId(object):
        pass

    class _FakeBrep(object):
        def __init__(self):
            self.Faces = []

    class _FakeSurface(object):
        def ToBrep(self):
            return _FakeBrep()

    assert _brep_kind(_DocId()) == "other"
    assert _brep_kind(_FakeBrep()) == "brep"
    assert _brep_kind(_FakeSurface()) == "surface"
    assert _is_guid(_DocId()) is False


def _brep_kind(value):
    """'brep', 'surface', or 'other'. A Guid is 'other' and must not be built from."""
    if value is None:
        return "other"
    if hasattr(value, "Faces"):
        return "brep"
    if hasattr(value, "ToBrep"):
        return "surface"
    if hasattr(value, "ToNurbsSurface") and hasattr(value, "TryGetPlane"):
        return "surface"
    return "other"


def _is_guid(value):
    """True for a System.Guid. False outside Rhino, where System is absent."""
    try:
        import System
    except ImportError:
        return False
    return isinstance(value, System.Guid)


def _attr(value, name):
    try:
        return getattr(value, name, None)
    except Exception:
        return None


def _geometry_from_guid(guid):
    """Geometry for a referenced Rhino object. None when the id is not in the doc."""
    import Rhino
    docs = []
    try:
        import scriptcontext
        if scriptcontext.doc is not None:
            docs.append(scriptcontext.doc)
    except ImportError:
        pass
    active = Rhino.RhinoDoc.ActiveDoc
    if active is not None and active not in docs:
        docs.append(active)
    for doc in docs:
        objects = _attr(doc, "Objects")
        if objects is None:
            continue
        rh_obj = None
        finder = _attr(objects, "FindId")
        if callable(finder):
            try:
                rh_obj = finder(guid)
            except Exception:
                rh_obj = None
        if rh_obj is None:
            finder = _attr(objects, "Find")
            if callable(finder):
                try:
                    rh_obj = finder(guid)
                except Exception:
                    rh_obj = None
        geometry = _attr(rh_obj, "Geometry")
        if geometry is None:
            continue
        duplicate = _attr(geometry, "Duplicate")
        if callable(duplicate):
            try:
                copied = duplicate()
            except Exception:
                copied = None
            if copied is not None:
                return copied
        return geometry
    return None


def _coerce_geometry(value, depth=0):
    """Unwrap a Grasshopper wrapper, then a document Guid, to Rhino geometry."""
    if value is None or depth > 5:
        return value
    script_var = _attr(value, "ScriptVariable")
    if callable(script_var):
        try:
            unwrapped = script_var()
        except Exception:
            unwrapped = None
        if unwrapped is not None and unwrapped is not value:
            return _coerce_geometry(unwrapped, depth + 1)
    wrapped = _attr(value, "Value")
    if wrapped is not None and not callable(wrapped) and wrapped is not value:
        return _coerce_geometry(wrapped, depth + 1)
    if _is_guid(value):
        geometry = _geometry_from_guid(value)
        if geometry is None:
            raise ValueError(
                "No geometry for this object id. "
                "Set curves to Curve / List and brep to Brep / Item."
            )
        return geometry
    return value


def _net_items(value):
    """Items from a Python list or a .NET array. A point stays one item."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]
    if hasattr(value, "X") and hasattr(value, "Y") and hasattr(value, "Z"):
        return [value]
    length = getattr(value, "Length", None)
    if isinstance(length, _INTEGER_TYPES):
        return [value[index] for index in range(length) if value[index] is not None]
    count = getattr(value, "Count", None)
    if isinstance(count, _INTEGER_TYPES) and not hasattr(value, "From"):
        return [value[index] for index in range(count) if value[index] is not None]
    return [value]


def _flatten_curves(value):
    """Curves from an item, a list, or a tree. None and [] are empty."""
    if value is None or value == []:
        return []
    if hasattr(value, "Branches"):
        curves = []
        for branch in value.Branches:
            for item in branch:
                curves.extend(_flatten_curves(item))
        return curves
    if isinstance(value, (list, tuple)):
        curves = []
        for item in value:
            curves.extend(_flatten_curves(item))
        return curves
    return [_coerce_geometry(value)]


def _as_curve(item):
    """Curve, or a line wrapped as a line curve. None when it is not either."""
    item = _coerce_geometry(item)
    if item is None:
        return None
    if hasattr(item, "Faces"):
        return None
    if hasattr(item, "PointAt") and hasattr(item, "Domain"):
        return item
    if hasattr(item, "From") and hasattr(item, "To"):
        return Rhino.Geometry.LineCurve(item.From, item.To)
    return None


def _as_brep(value):
    """One brep. A surface is converted. A document id is looked up first."""
    if isinstance(value, (list, tuple)):
        items = []
        for item in value:
            if item is None:
                continue
            items.append(_coerce_geometry(item))
        if len(items) == 0:
            return None
        if len(items) > 1:
            raise ValueError(
                "brep must be one planar brep, got {0}".format(len(items))
            )
        value = items[0]
    else:
        value = _coerce_geometry(value)
    if value is None:
        return None
    kind = _brep_kind(value)
    if kind == "brep":
        return value
    if kind == "surface":
        if hasattr(value, "ToBrep"):
            brep = value.ToBrep()
            if brep is not None:
                return brep
        return Rhino.Geometry.Brep.CreateFromSurface(value)
    raise ValueError(
        "brep must be a planar brep or surface, got {0}".format(type(value).__name__)
    )


def _try_plane(face, tol_mm):
    try:
        success, plane = face.TryGetPlane(tol_mm)
    except TypeError:
        success, plane = face.TryGetPlane()
    return success, plane


def _dot_vector(a, b):
    return a.X * b.X + a.Y * b.Y + a.Z * b.Z


def _planes_match(plane_a, plane_b, tol_mm, angle_deg):
    limit = math.cos(float(angle_deg) * math.pi / 180.0)
    if abs(_dot_vector(plane_a.Normal, plane_b.Normal)) < limit:
        return False
    if abs(plane_a.DistanceTo(plane_b.Origin)) > tol_mm:
        return False
    return True


def _require_plane(brep, tol_mm, angle_deg):
    """Plane of a planar brep. Raises ValueError when a face is not on that plane."""
    faces = brep.Faces
    if faces is None or faces.Count == 0:
        raise ValueError("brep has no faces")
    plane = None
    for index in range(faces.Count):
        success, face_plane = _try_plane(faces[index], tol_mm)
        if not success:
            raise ValueError("brep must be planar")
        if plane is None:
            plane = face_plane
            continue
        if not _planes_match(plane, face_plane, tol_mm, angle_deg):
            raise ValueError("brep must be planar")
    return plane


def _param_at(curve, point, tol_mm):
    found, t = curve.ClosestPoint(point)
    if not found:
        return None
    if curve.PointAt(t).DistanceTo(point) > tol_mm:
        return None
    return t


def _clean_split_params(curve, raw, tol_mm):
    """Parameters strictly inside the domain, separated by at least tol_mm."""
    domain = curve.Domain
    span = domain.Max - domain.Min
    length = curve.GetLength()
    if span <= 0.0 or length <= 0.0:
        return []
    dt = tol_mm / length * span
    if dt < PARAM_EPS:
        dt = PARAM_EPS
    kept = []
    for t in sorted(raw):
        if t <= domain.Min + dt or t >= domain.Max - dt:
            continue
        if kept and abs(t - kept[-1]) <= dt:
            continue
        kept.append(t)
    return kept


def _curve_brep_hits(curve, brep, tol_mm):
    """Overlap curves and intersection points. Empty when the curve misses the brep."""
    try:
        found, overlaps, points = Rhino.Geometry.Intersect.Intersection.CurveBrep(
            curve, brep, tol_mm
        )
    except Exception:
        return [], []
    if not found:
        return [], []
    return _net_items(overlaps), _net_items(points)


def _overlap_intervals(curve, overlaps, tol_mm):
    intervals = []
    for overlap in overlaps:
        if overlap is None:
            continue
        start = _param_at(curve, overlap.PointAtStart, tol_mm)
        end = _param_at(curve, overlap.PointAtEnd, tol_mm)
        if start is None or end is None:
            continue
        intervals.append((start, end))
    return intervals


def _overlap_covers(curve, overlaps, tol_mm):
    """True when the on-face overlap spans this curve, so the curve is deleted."""
    length = curve.GetLength()
    for overlap in overlaps:
        if overlap is None or not hasattr(overlap, "GetLength"):
            continue
        if lengths_cover(overlap.GetLength(), length, tol_mm):
            return True
    if length <= 0.0:
        return False
    domain = curve.Domain
    span = domain.Max - domain.Min
    if span <= 0.0:
        return False
    tol_param = tol_mm / length * span
    if tol_param < PARAM_EPS:
        tol_param = PARAM_EPS
    return overlap_covers_curve(
        _overlap_intervals(curve, overlaps, tol_mm),
        domain.Min,
        domain.Max,
        tol_param,
    )


def _params_from_hits(curve, overlaps, points, tol_mm):
    raw = []
    for point in points:
        t = _param_at(curve, point, tol_mm)
        if t is not None:
            raw.append(t)
    for overlap in overlaps:
        if overlap is None:
            continue
        for point in (overlap.PointAtStart, overlap.PointAtEnd):
            t = _param_at(curve, point, tol_mm)
            if t is not None:
                raw.append(t)
    return _clean_split_params(curve, raw, tol_mm)


def _double_array(params):
    """System.Double array. IronPython does not pass a Python list to Split."""
    import System
    array = System.Array.CreateInstance(System.Double, len(params))
    for index, value in enumerate(params):
        array[index] = float(value)
    return array


def _split_curve(curve, params):
    if params:
        pieces = _net_items(curve.Split(_double_array(params)))
        if pieces:
            return pieces
    duplicate = curve.DuplicateCurve()
    if duplicate is None:
        return [curve]
    return [duplicate]


def _loop_curve(loop):
    if loop is None:
        return None
    try:
        return loop.To3dCurve()
    except Exception:
        return None


def _face_outlines(brep):
    """(outer curve, hole curves) for each face. Holes are inner loops."""
    outlines = []
    faces = brep.Faces
    inner = Rhino.Geometry.BrepLoopType.Inner
    for index in range(faces.Count):
        face = faces[index]
        outer = _loop_curve(face.OuterLoop)
        holes = []
        loops = face.Loops
        for loop_index in range(loops.Count):
            loop = loops[loop_index]
            if loop.LoopType != inner:
                continue
            hole = _loop_curve(loop)
            if hole is not None:
                holes.append(hole)
        outlines.append((outer, holes))
    return outlines


def _contains_label(curve, point, plane, tol_mm):
    if curve is None:
        return "exterior"
    try:
        relation = curve.Contains(point, plane, tol_mm)
    except Exception:
        return "exterior"
    if relation == Rhino.Geometry.PointContainment.Inside:
        return "interior"
    if relation == Rhino.Geometry.PointContainment.Coincident:
        return "boundary"
    return "exterior"


def _label_by_outlines(point, plane, tol_mm, outlines):
    """Inside the outer loop and outside every hole. A hole is not face."""
    saw_boundary = False
    for outer, holes in outlines:
        outer_label = _contains_label(outer, point, plane, tol_mm)
        if outer_label == "exterior":
            continue
        if outer_label == "boundary":
            saw_boundary = True
            continue
        in_hole = False
        on_hole = False
        for hole in holes:
            hole_label = _contains_label(hole, point, plane, tol_mm)
            if hole_label == "interior":
                in_hole = True
                break
            if hole_label == "boundary":
                on_hole = True
        if in_hole:
            continue
        if on_hole:
            saw_boundary = True
            continue
        return "interior"
    if saw_boundary:
        return "boundary"
    return "exterior"


def _label_by_closest_face(point, brep, tol_mm):
    saw_boundary = False
    faces = brep.Faces
    for index in range(faces.Count):
        face = faces[index]
        found, u, v = face.ClosestPoint(point)
        if not found:
            continue
        if face.PointAt(u, v).DistanceTo(point) > tol_mm:
            continue
        relation = face.IsPointOnFace(u, v)
        if relation == Rhino.Geometry.PointFaceRelation.Interior:
            return "interior"
        if relation == Rhino.Geometry.PointFaceRelation.Boundary:
            saw_boundary = True
    if saw_boundary:
        return "boundary"
    return "exterior"


def _face_label(point, brep, plane, tol_mm, outlines):
    """Face label at a point pulled onto the brep plane."""
    on_plane = plane.ClosestPoint(point)
    by_face = _label_by_closest_face(on_plane, brep, tol_mm)
    by_loop = _label_by_outlines(on_plane, plane, tol_mm, outlines)
    return merge_face_label(by_face, by_loop)


def _sample_labels(curve, brep, plane, tol_mm, outlines):
    domain = curve.Domain
    labels = []
    params = sample_params(
        domain.Min, domain.Max, INSIDE_SAMPLE_COUNT, bool(curve.IsClosed),
    )
    for t in params:
        point = curve.PointAt(t)
        if abs(plane.DistanceTo(point)) > tol_mm:
            labels.append("exterior")
            continue
        labels.append(_face_label(point, brep, plane, tol_mm, outlines))
    return labels


def _trim_one(curve, brep, plane, tol_mm, outlines):
    if curve is None or (hasattr(curve, "IsValid") and not curve.IsValid):
        return []
    overlaps, points = _curve_brep_hits(curve, brep, tol_mm)
    labels = _sample_labels(curve, brep, plane, tol_mm, outlines)
    if drop_whole_curve(labels, _overlap_covers(curve, overlaps, tol_mm)):
        return []
    params = _params_from_hits(curve, overlaps, points, tol_mm)
    kept = []
    for piece in _split_curve(curve, params):
        if piece is None:
            continue
        length = piece.GetLength()
        if length <= tol_mm:
            continue
        piece_labels = _sample_labels(piece, brep, plane, tol_mm, outlines)
        if fully_inside(piece_labels):
            continue
        kept.append(piece)
    return kept


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TOL_MM
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(curves, brep, tol):
    _apply_document_mm_defaults()
    if curves is None or curves == [] or brep is None or brep == []:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    tolerance = _tolerance(tol, TOL_MM)
    try:
        brep_geo = _as_brep(brep)
    except ValueError as err:
        print(str(err))
        return None
    if brep_geo is None:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    try:
        plane = _require_plane(brep_geo, tolerance, PLANE_ANGLE_DEG)
    except ValueError as err:
        print(str(err))
        return None
    items = _flatten_curves(curves)
    if not items:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    outlines = _face_outlines(brep_geo)
    trimmed = []
    found_curve = False
    for item in items:
        curve = _as_curve(item)
        if curve is None:
            continue
        found_curve = True
        trimmed.extend(_trim_one(curve, brep_geo, plane, tolerance, outlines))
    if not found_curve:
        print("curves must be lines or curves")
        return None
    return trimmed


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _curves = curves  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        trimmed = None
    else:
        try:
            _brep = brep  # noqa: F821
        except NameError:
            _brep = None
        try:
            _tol = tol  # noqa: F821
        except NameError:
            _tol = None
        trimmed = _run_ghpython(_curves, _brep, _tol)
elif __name__ == "__main__":
    _self_check_trim_curves()
    print("self-check passed")
