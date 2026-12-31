# -*- coding: utf-8 -*-
"""Trim open lines where they cross and join them into one closed curve.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Four open lines are split into two pairs. The first pair is the two lines
closest in direction. The other two lines are the second pair. In the
sketch those pairs are line 1 with line 3, and line 2 with line 4.

The polygon corners are only the four crossings between the pairs:
line 1 with line 2, line 2 with line 3, line 3 with line 4, and line 4
with line 1. The crossing inside a pair is not a corner, so line 2 with
line 4 is ignored. If one of the four crossings is not on the drawn line,
that line is extended to the crossing and then trimmed between its two
corners.

Three lines are closed on their three crossings. Lengths are document
units (millimetres when the Rhino file is millimetres). tol must stay
smaller than the shortest edge.

Inputs (rename in the component; Type Hint / Access):
  lines    Curve / List  - four open lines, in two direction pairs (three lines close as a triangle)
  extend   float / Item  - extra length past each open end (default 0)
  tol      float / Item  - distance that counts as the same point (default 0.01)

Outputs (rename in the component):
  closed    - one closed curve, the polygon of the four pair crossings
  segments  - trimmed pieces of that closed curve, in loop order
  trimmed   - one curve per line, cut between its two corners; a short line is extended to those corners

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


EXTEND_MM = 0.0
GAP_REACH_MM = 1000.0
TOL_MM = 0.01
DEGENERATE_MM = 1e-9
PARALLEL_EPS = 1e-12


def _as_float(value, name):
    """Float from a Grasshopper number. Rejects booleans."""
    if isinstance(value, bool):
        raise ValueError("{0} must be a number, got {1}".format(name, value))
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("{0} must be a number, got {1}".format(name, value))


def _extend_length(extend, default_mm):
    """Extra length at each open end. Empty wire uses default_mm. 0 is allowed."""
    if extend is None or extend == []:
        extend = default_mm
    extend = _as_float(extend, "extend")
    if extend < 0.0:
        raise ValueError("extend must be >= 0, got {0}".format(extend))
    return extend


def _tolerance(tol, default_mm):
    """Join distance. Empty wire uses default_mm. Must be > 0."""
    if tol is None or tol == []:
        tol = default_mm
    tol = _as_float(tol, "tol")
    if tol <= 0.0:
        raise ValueError("tol must be > 0, got {0}".format(tol))
    return tol


def _length(a, b):
    """Distance between two (x, y, z) points."""
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    dz = b[2] - a[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _near(a, b, tol):
    """True when two points are within tol."""
    return _length(a, b) <= tol


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(a, factor):
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def _midpoint(a, b):
    return ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5)


def _point_beyond(before, end, dist):
    """Point past `end`, moving away from `before` by dist."""
    direction = _sub(end, before)
    span = math.sqrt(_dot(direction, direction))
    if span <= DEGENERATE_MM:
        return (end[0], end[1], end[2])
    return _add(end, _scale(direction, dist / span))


def _is_closed_ring(pts, tol):
    """Polyline that already ends on its start. Needs at least 3 corners."""
    return len(pts) >= 4 and _near(pts[0], pts[-1], tol)


def _extend_polyline(pts, dist):
    """Straight extension of the first and last segment. Closed rings stay put."""
    if dist <= 0.0 or len(pts) < 2:
        return [tuple(point) for point in pts]
    start = _point_beyond(pts[1], pts[0], dist)
    end = _point_beyond(pts[-2], pts[-1], dist)
    middle = [tuple(point) for point in pts[1:-1]]
    return [start] + middle + [end]


def _unit_away(before, end):
    """Unit vector from before toward end, or None when the span is degenerate."""
    direction = _sub(end, before)
    span = math.sqrt(_dot(direction, direction))
    if span <= DEGENERATE_MM:
        return None
    return _scale(direction, 1.0 / span)


def _near_polyline(point, pts, tol):
    """True when point lies within tol of a segment of pts."""
    if not pts:
        return False
    for index in range(len(pts) - 1):
        if _closest_on_segment(point, pts[index], pts[index + 1], tol) is not None:
            return True
    return False


def _nearest_forward_hit(origin, direction, polylines, skip, reach, tol):
    """(distance, point) of the first line the ray meets, or None.

    direction is a unit vector. Hits at the ray origin are ignored.
    """
    best = None
    probe_end = _add(origin, _scale(direction, reach))
    for index, pts in enumerate(polylines):
        if index == skip or len(pts) < 2:
            continue
        for seg_index in range(len(pts) - 1):
            hit = _segment_hit(origin, probe_end, pts[seg_index], pts[seg_index + 1], tol)
            if hit is None:
                continue
            t_param, _u_param, point = hit
            if t_param <= 0.0:
                continue
            dist = t_param * reach
            if dist <= tol:
                continue
            if best is None or dist < best[0]:
                best = (dist, point)
    return best


def _end_on_other(point, polylines, skip, tol):
    """True when point already lies within tol of some other polyline."""
    for index, pts in enumerate(polylines):
        if index == skip:
            continue
        if _near_polyline(point, pts, tol):
            return True
    return False


def _extend_ends_toward_lines(polylines, reach, tol):
    """Grow an open end forward until it meets a line, at most reach.

    Ends that already lie on a line stay put. The search uses the lines
    as they were passed in, so two gaps that need both sides to grow do
    not meet here.
    """
    if reach <= 0.0:
        return [list(pts) for pts in polylines]
    extended = []
    for index, pts in enumerate(polylines):
        if _is_closed_ring(pts, tol) or len(pts) < 2:
            extended.append(list(pts))
            continue
        grown = list(pts)
        start_dir = _unit_away(grown[1], grown[0])
        end_dir = _unit_away(grown[-2], grown[-1])
        if start_dir is not None and not _end_on_other(grown[0], polylines, index, tol):
            hit = _nearest_forward_hit(grown[0], start_dir, polylines, index, reach, tol)
            if hit is not None:
                grown[0] = hit[1]
        if end_dir is not None and not _end_on_other(grown[-1], polylines, index, tol):
            hit = _nearest_forward_hit(grown[-1], end_dir, polylines, index, reach, tol)
            if hit is not None:
                grown[-1] = hit[1]
        extended.append(grown)
    return extended


def _piece_length(pts):
    total = 0.0
    for index in range(len(pts) - 1):
        total += _length(pts[index], pts[index + 1])
    return total


def _polygon_area(points):
    """3D polygon area (Newell). Works for a plan or a section."""
    count = len(points)
    if count < 3:
        return 0.0
    nx = 0.0
    ny = 0.0
    nz = 0.0
    for index in range(count):
        nxt = (index + 1) % count
        a = points[index]
        b = points[nxt]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)


def _segment_hit(p, q, r, s, tol):
    """Intersection of segments p-q and r-s.

    Returns (t, u, point) when the closest points lie within tol of both
    segments. t and u are 0 at the start and 1 at the end. Parallel overlaps
    return None. Skew lines farther than tol return None.
    """
    direction_a = _sub(q, p)
    direction_b = _sub(s, r)
    length_a = math.sqrt(_dot(direction_a, direction_a))
    length_b = math.sqrt(_dot(direction_b, direction_b))
    if length_a <= DEGENERATE_MM or length_b <= DEGENERATE_MM:
        return None
    offset = _sub(p, r)
    a_coef = _dot(direction_a, direction_a)
    b_coef = _dot(direction_a, direction_b)
    c_coef = _dot(direction_b, direction_b)
    d_coef = _dot(direction_a, offset)
    e_coef = _dot(direction_b, offset)
    denom = a_coef * c_coef - b_coef * b_coef
    if abs(denom) <= PARALLEL_EPS * a_coef * c_coef:
        return None
    t_param = (b_coef * e_coef - c_coef * d_coef) / denom
    u_param = (a_coef * e_coef - b_coef * d_coef) / denom
    margin_t = tol / length_a
    margin_u = tol / length_b
    if t_param < -margin_t or t_param > 1.0 + margin_t:
        return None
    if u_param < -margin_u or u_param > 1.0 + margin_u:
        return None
    t_clamped = min(1.0, max(0.0, t_param))
    u_clamped = min(1.0, max(0.0, u_param))
    point_a = _add(p, _scale(direction_a, t_clamped))
    point_b = _add(r, _scale(direction_b, u_clamped))
    if _length(point_a, point_b) > tol:
        return None
    return t_param, u_param, _midpoint(point_a, point_b)


def _locate_cut(seg_index, param, point, tol, p, q, seg_count):
    """Classify a hit on one segment.

    Returns (kind, seg_index, param, point). kind is 'cut' or 'end'.
    'end' is the global start or end of the polyline. None means the hit
    is too close to a segment end to trust, same as skipping that cut.
    """
    span = _length(p, q)
    if span <= DEGENERATE_MM:
        return None
    margin = tol / span
    if param <= 0.5 and param <= margin:
        if seg_index == 0:
            return ("end", 0, 0.0, (p[0], p[1], p[2]))
        return ("cut", seg_index, 0.0, (p[0], p[1], p[2]))
    if param > 0.5 and param >= 1.0 - margin:
        if seg_index >= seg_count - 1:
            return ("end", seg_index, 1.0, (q[0], q[1], q[2]))
        return ("cut", seg_index, 1.0, (q[0], q[1], q[2]))
    if param <= margin or param >= 1.0 - margin:
        return None
    return ("cut", seg_index, param, point)


def _arc_dist(pts, seg_index, param):
    """Distance along the polyline to a segment parameter."""
    dist = 0.0
    for index in range(seg_index):
        dist += _length(pts[index], pts[index + 1])
    span = _length(pts[seg_index], pts[seg_index + 1])
    clipped = min(1.0, max(0.0, param))
    return dist + clipped * span


def _take_pair_id(hits_a, hits_b, index_b, index_a, dist_a, dist_b, pair_counter, tol):
    """Reuse the pair id when this crossing was already recorded."""
    for hit in hits_a:
        if hit["partner"] == index_b and abs(hit["dist"] - dist_a) <= tol:
            return hit["pair_id"]
    for hit in hits_b:
        if hit["partner"] == index_a and abs(hit["dist"] - dist_b) <= tol:
            return hit["pair_id"]
    pair_id = pair_counter[0]
    pair_counter[0] += 1
    return pair_id


def _record_line_hit(hits, partner, dist, point, kind, pair_id, where, tol, param=None):
    """Append one crossing on one line. A repeat within tol is ignored.

    where is (seg_index, param, point) when this hit splits a polyline.
    param is the curve parameter when this hit splits a Rhino curve.
    """
    for hit in hits:
        if hit["partner"] == partner and abs(hit["dist"] - dist) <= tol:
            if where is not None and hit.get("where") is None:
                hit["where"] = where
                hit["kind"] = "cut"
            if param is not None and hit.get("param") is None:
                hit["param"] = param
                hit["kind"] = "cut"
            return
    recorded = {
        "partner": partner,
        "dist": dist,
        "point": point,
        "kind": kind,
        "pair_id": pair_id,
    }
    if where is not None:
        recorded["where"] = where
    if param is not None:
        recorded["param"] = param
    hits.append(recorded)


def _closest_on_segment(point, start, end, tol):
    """(param, point) when point lies within tol of segment start-end.

    param is 0 at start and 1 at end. None when the closest point falls
    outside the segment or farther than tol.
    """
    direction = _sub(end, start)
    span2 = _dot(direction, direction)
    if span2 <= DEGENERATE_MM * DEGENERATE_MM:
        return None
    param = _dot(_sub(point, start), direction) / span2
    if param < 0.0 or param > 1.0:
        return None
    closest = _add(start, _scale(direction, param))
    if _length(point, closest) > tol:
        return None
    return param, closest


def _touch_open_ends(
    pts_from, pts_onto, hits_from, hits_onto, index_from, index_onto, pair_counter, tol
):
    """Record an open end of pts_from that lands on pts_onto."""
    if len(pts_from) < 2 or len(pts_onto) < 2:
        return
    ends = ((0.0, pts_from[0]), (_piece_length(pts_from), pts_from[-1]))
    seg_count = len(pts_onto) - 1
    for dist_from, end_point in ends:
        for seg_index in range(seg_count):
            onto_start = pts_onto[seg_index]
            onto_end = pts_onto[seg_index + 1]
            landed = _closest_on_segment(end_point, onto_start, onto_end, tol)
            if landed is None:
                continue
            param, point = landed
            located = _locate_cut(
                seg_index, param, point, tol, onto_start, onto_end, seg_count
            )
            if located is None:
                continue
            kind_onto, seg_onto, param_onto, point_onto = located
            dist_onto = _arc_dist(pts_onto, seg_onto, param_onto)
            pair_id = _take_pair_id(
                hits_from,
                hits_onto,
                index_onto,
                index_from,
                dist_from,
                dist_onto,
                pair_counter,
                tol,
            )
            where_onto = None
            if kind_onto == "cut":
                where_onto = (seg_onto, param_onto, point_onto)
            _record_line_hit(
                hits_from, index_onto, dist_from, point, "end", pair_id, None, tol
            )
            _record_line_hit(
                hits_onto, index_from, dist_onto, point, kind_onto, pair_id,
                where_onto, tol,
            )
            break


def _collect_endpoint_touches(
    pts_a, pts_b, hits_a, hits_b, index_a, index_b, pair_counter, tol
):
    """Open ends that lie on the other polyline. A T-junction stays a corner."""
    if not _is_closed_ring(pts_a, tol):
        _touch_open_ends(
            pts_a, pts_b, hits_a, hits_b, index_a, index_b, pair_counter, tol
        )
    if not _is_closed_ring(pts_b, tol):
        _touch_open_ends(
            pts_b, pts_a, hits_b, hits_a, index_b, index_a, pair_counter, tol
        )


def _collect_cuts(pts_a, pts_b, hits_a, hits_b, index_a, index_b, pair_counter, tol):
    """Pairwise segment hits between two polylines, stored on both hit lists."""
    seg_count_a = len(pts_a) - 1
    seg_count_b = len(pts_b) - 1
    for index_seg_a in range(seg_count_a):
        a0 = pts_a[index_seg_a]
        a1 = pts_a[index_seg_a + 1]
        if _length(a0, a1) <= DEGENERATE_MM:
            continue
        for index_seg_b in range(seg_count_b):
            b0 = pts_b[index_seg_b]
            b1 = pts_b[index_seg_b + 1]
            if _length(b0, b1) <= DEGENERATE_MM:
                continue
            hit = _segment_hit(a0, a1, b0, b1, tol)
            if hit is None:
                continue
            t_param, u_param, point = hit
            located_a = _locate_cut(
                index_seg_a, t_param, point, tol, a0, a1, seg_count_a
            )
            located_b = _locate_cut(
                index_seg_b, u_param, point, tol, b0, b1, seg_count_b
            )
            if located_a is None or located_b is None:
                continue
            kind_a, seg_a, param_a, point_a = located_a
            kind_b, seg_b, param_b, point_b = located_b
            dist_a = _arc_dist(pts_a, seg_a, param_a)
            dist_b = _arc_dist(pts_b, seg_b, param_b)
            pair_id = _take_pair_id(
                hits_a, hits_b, index_b, index_a, dist_a, dist_b, pair_counter, tol
            )
            where_a = (seg_a, param_a, point_a) if kind_a == "cut" else None
            where_b = (seg_b, param_b, point_b) if kind_b == "cut" else None
            _record_line_hit(
                hits_a, index_b, dist_a, point, kind_a, pair_id, where_a, tol
            )
            _record_line_hit(
                hits_b, index_a, dist_b, point, kind_b, pair_id, where_b, tol
            )
    _collect_endpoint_touches(
        pts_a, pts_b, hits_a, hits_b, index_a, index_b, pair_counter, tol
    )


def _split_polyline(pts, cuts, tol):
    """Split a polyline at cut tuples (segment_index, t, point)."""
    grouped = [[] for _ in range(max(0, len(pts) - 1))]
    for seg_index, param, point in cuts:
        if 0 <= seg_index < len(grouped):
            grouped[seg_index].append((param, point))
    pieces = []
    current = [pts[0]]

    def _emit(path):
        if _piece_length(path) > tol:
            pieces.append(path)

    for seg_index in range(len(pts) - 1):
        grouped[seg_index].sort(key=lambda item: item[0])
        end_point = pts[seg_index + 1]
        broke_at_end = False
        for param, point in grouped[seg_index]:
            if param <= 0.0:
                _emit(current)
                current = [pts[seg_index]]
                continue
            current.append(point)
            _emit(current)
            current = [point]
            if param >= 1.0:
                broke_at_end = True
        if not _near(current[-1], end_point, DEGENERATE_MM):
            current.append(end_point)
        if broke_at_end:
            _emit(current)
            current = [end_point]
    _emit(current)
    return pieces


def _clean_polylines(polylines, tol):
    """List of polylines as (x, y, z) tuples. None if the wire is empty."""
    if polylines is None or polylines == []:
        return None
    cleaned = []
    for polyline in polylines:
        if polyline is None:
            continue
        points = []
        for point in polyline:
            if len(point) >= 3:
                xyz = (float(point[0]), float(point[1]), float(point[2]))
            else:
                xyz = (float(point[0]), float(point[1]), 0.0)
            if points and _near(points[-1], xyz, DEGENERATE_MM):
                continue
            points.append(xyz)
        if len(points) >= 2 and _piece_length(points) > tol:
            cleaned.append(points)
    return cleaned


def _overshoot_pair_ids(per_line, closed_flags, tol):
    """Crossings to leave out of the split. None are left out.

    A corner is often the last hit on both lines. Deleting those hits also
    deletes a real edge when another line ends on one side, and the outline
    falls back to a triangle. The region that uses the most input lines is
    chosen later, so two sides that meet past a fourth line are not the outline.
    """
    del per_line, closed_flags, tol
    return set()


def _blocked_end_joins(per_line, drop):
    """Endpoint pairs that must not share a vertex.

    Each item is (source_a, source_b, point) with source_a < source_b.
    """
    by_pair = {}
    for line_index, hits in enumerate(per_line):
        for hit in hits:
            if hit["pair_id"] not in drop:
                continue
            by_pair.setdefault(hit["pair_id"], []).append((line_index, hit))
    blocked = []
    for entries in by_pair.values():
        if len(entries) != 2:
            continue
        if entries[0][1]["kind"] != "end" or entries[1][1]["kind"] != "end":
            continue
        line_a = entries[0][0]
        line_b = entries[1][0]
        if line_a > line_b:
            line_a, line_b = line_b, line_a
        blocked.append((line_a, line_b, entries[0][1]["point"]))
    return blocked


def _kept_cuts(hits, drop, pts, tol):
    """Interior cuts that are not overshoot crossings."""
    cuts = []
    for hit in hits:
        if hit["kind"] != "cut" or hit["pair_id"] in drop:
            continue
        where = hit.get("where")
        if where is None:
            continue
        seg_index, param, point = where
        if seg_index < 0 or seg_index >= len(pts) - 1:
            continue
        span = _length(pts[seg_index], pts[seg_index + 1])
        margin = tol / span if span > DEGENERATE_MM else 0.0
        limit = max(margin, DEGENERATE_MM)
        duplicate = False
        for existing in cuts:
            if existing[0] == seg_index and abs(existing[1] - param) <= limit:
                duplicate = True
                break
        if not duplicate:
            cuts.append((seg_index, param, point))
    return cuts


def _pieces_from_polylines(polylines, tol):
    """Split every polyline where it hits another. Each piece keeps its source index.

    Returns (pieces, blocked_end_joins). An open end that lands on another
    line is a hit, so that end becomes a corner.
    """
    hits = [[] for _ in polylines]
    pair_counter = [0]
    count = len(polylines)
    for index_a in range(count):
        for index_b in range(index_a + 1, count):
            _collect_cuts(
                polylines[index_a],
                polylines[index_b],
                hits[index_a],
                hits[index_b],
                index_a,
                index_b,
                pair_counter,
                tol,
            )
    closed_flags = [_is_closed_ring(pts, tol) for pts in polylines]
    drop = _overshoot_pair_ids(hits, closed_flags, tol)
    blocked = _blocked_end_joins(hits, drop)
    pieces = []
    for source, pts in enumerate(polylines):
        for part in _split_polyline(pts, _kept_cuts(hits[source], drop, pts, tol), tol):
            pieces.append({"pts": part, "source": source})
    return pieces, blocked


def _join_blocked(source, other_sources, point, blocked, tol):
    """True when source must not share a cluster with one of other_sources here."""
    for other in other_sources:
        if other == source:
            continue
        if source < other:
            lo = source
            hi = other
        else:
            lo = other
            hi = source
        for blocked_lo, blocked_hi, blocked_point in blocked:
            if blocked_lo == lo and blocked_hi == hi and _near(point, blocked_point, tol):
                return True
    return False


def _cluster_ids(points, tol, sources=None, blocked=None):
    """Greedy clusters. Returns (id per point, center per cluster).

    blocked is (source_a, source_b, point) pairs that must not meet.
    """
    ids = []
    centers = []
    member_sources = []
    for index, point in enumerate(points):
        source = None
        if sources is not None:
            source = sources[index]
        found = None
        for cluster_index, center in enumerate(centers):
            if not _near(point, center, tol):
                continue
            if blocked and source is not None and _join_blocked(
                source, member_sources[cluster_index], point, blocked, tol
            ):
                continue
            found = cluster_index
            break
        if found is None:
            ids.append(len(centers))
            centers.append(point)
            if source is None:
                member_sources.append([])
            else:
                member_sources.append([source])
        else:
            ids.append(found)
            if source is not None and source not in member_sources[found]:
                member_sources[found].append(source)
    return ids, centers


def _endpoint_clusters(pieces, tol, blocked=None):
    """Cluster id pair for each piece, plus the center point of each cluster."""
    points = []
    sources = []
    for piece in pieces:
        points.append(piece["pts"][0])
        points.append(piece["pts"][-1])
        sources.append(piece["source"])
        sources.append(piece["source"])
    ids, centers = _cluster_ids(points, tol, sources, blocked)
    ends = []
    for index in range(len(pieces)):
        ends.append((ids[index * 2], ids[index * 2 + 1]))
    return ends, centers


def _best_plane(points):
    """Axis plane that faces the points: drop the flattest axis."""
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    zs = [point[2] for point in points]
    rx = max(xs) - min(xs)
    ry = max(ys) - min(ys)
    rz = max(zs) - min(zs)
    if rx <= ry and rx <= rz:
        return "yz"
    if ry <= rx and ry <= rz:
        return "xz"
    return "xy"


def _project_point(point, plane):
    if plane == "xz":
        return (point[0], point[2])
    if plane == "yz":
        return (point[1], point[2])
    return (point[0], point[1])


def _departure_angle(pts, at_start, plane):
    """Angle of the segment that leaves this end, in the chosen plane."""
    if at_start:
        origin, target = pts[0], pts[1]
    else:
        origin, target = pts[-1], pts[-2]
    flat_origin = _project_point(origin, plane)
    flat_target = _project_point(target, plane)
    return math.atan2(
        flat_target[1] - flat_origin[1],
        flat_target[0] - flat_origin[0],
    )


def _orient_points(pts, start_point, tol):
    """Copy of pts that begins near start_point."""
    if _near(pts[0], start_point, tol):
        return list(pts)
    if _near(pts[-1], start_point, tol):
        return list(reversed(pts))
    return list(pts)


def _chain_face(pieces, face, centers, tol):
    """Walk face (piece_index, from_vertex) into one point list, without repeating the join."""
    points = []
    for piece_index, from_vertex in face:
        oriented = _orient_points(pieces[piece_index]["pts"], centers[from_vertex], tol)
        if not points:
            points.extend(oriented)
        elif _near(points[-1], oriented[0], tol):
            points.extend(oriented[1:])
        else:
            points.extend(oriented)
    if len(points) >= 2 and _near(points[0], points[-1], tol):
        points = points[:-1]
    return points


def _trace_faces(pieces, ends, alive, centers, plane):
    """Closed faces. At each vertex the next edge is the next one counter-clockwise.

    That walk keeps the interior on the left, so a line across the middle
    becomes its own region and the outer outline is a separate face.
    """
    incident = {}
    for piece_index in alive:
        start_id, end_id = ends[piece_index]
        incident.setdefault(start_id, []).append(piece_index)
        incident.setdefault(end_id, []).append(piece_index)

    def _angle_at(piece_index, vertex):
        start_id, end_id = ends[piece_index]
        at_start = vertex == start_id
        return _departure_angle(pieces[piece_index]["pts"], at_start, plane)

    ordered = {}
    for vertex, plist in incident.items():
        ordered[vertex] = sorted(plist, key=lambda index: _angle_at(index, vertex))

    def _next_piece(vertex, arrival_piece):
        plist = ordered[vertex]
        position = plist.index(arrival_piece)
        return plist[(position + 1) % len(plist)]

    def _other(piece_index, vertex):
        start_id, end_id = ends[piece_index]
        if vertex == start_id:
            return end_id
        return start_id

    used = set()
    failed = set()
    faces = []
    max_steps = len(alive) + 2
    for vertex, plist in ordered.items():
        for piece_index in plist:
            start_token = (piece_index, vertex)
            if start_token in used or start_token in failed:
                continue
            face = []
            local_used = []
            cur_piece = piece_index
            cur_vertex = vertex
            closed = False
            guard = 0
            while guard <= max_steps:
                token = (cur_piece, cur_vertex)
                if token in local_used or token in used:
                    break
                local_used.append(token)
                face.append(token)
                next_vertex = _other(cur_piece, cur_vertex)
                next_piece = _next_piece(next_vertex, cur_piece)
                cur_vertex = next_vertex
                cur_piece = next_piece
                guard += 1
                if cur_piece == piece_index and cur_vertex == vertex:
                    closed = True
                    break
            if closed and len(face) >= 3:
                for token in local_used:
                    used.add(token)
                faces.append(face)
            else:
                failed.add(start_token)
    return faces


def _without_dangling(ends):
    """Piece indices that remain after every loose end is removed.

    ends[i] is the cluster-id pair of piece i. A loose end has degree 1.
    """
    alive = set()
    for index, pair in enumerate(ends):
        if pair[0] != pair[1]:
            alive.add(index)
    while alive:
        degree = {}
        for index in alive:
            start_id, end_id = ends[index]
            degree[start_id] = degree.get(start_id, 0) + 1
            degree[end_id] = degree.get(end_id, 0) + 1
        remove = []
        for index in alive:
            start_id, end_id = ends[index]
            if degree.get(start_id, 0) <= 1 or degree.get(end_id, 0) <= 1:
                remove.append(index)
        if not remove:
            break
        for index in remove:
            alive.discard(index)
    return alive


def _loops_from_open_pieces(pieces, open_ids, tol, blocked=None):
    """Closed loops from open pieces. Largest area is not chosen here."""
    subset = [pieces[index] for index in open_ids]
    ends, centers = _endpoint_clusters(subset, tol, blocked)
    alive = _without_dangling(ends)
    if len(alive) < 3:
        return []
    cloud = []
    for index in alive:
        cloud.extend(subset[index]["pts"])
    plane = _best_plane(cloud)
    faces = _trace_faces(subset, ends, alive, centers, plane)
    loops = []
    for face in faces:
        points = _chain_face(subset, face, centers, tol)
        if len(points) < 3:
            continue
        area = _polygon_area(points)
        if area <= tol * tol:
            continue
        indices = []
        sources = []
        starts = []
        for piece_index, from_vertex in face:
            indices.append(open_ids[piece_index])
            starts.append(centers[from_vertex])
            source = pieces[open_ids[piece_index]]["source"]
            if source not in sources:
                sources.append(source)
        loops.append({
            "area": area,
            "points": points,
            "indices": indices,
            "starts": starts,
            "sources": sources,
        })
    return loops


def closed_loops_from_pieces(pieces, tol, blocked=None):
    """Closed loops. The one that uses the most input lines is first.

    Ties go to the larger area. Each loop has area, points, indices,
    starts, and sources. points does not repeat the first corner.
    blocked keeps overshoot endpoints from joining.
    """
    loops = []
    open_ids = []
    for index, piece in enumerate(pieces):
        pts = piece["pts"]
        if _is_closed_ring(pts, tol):
            ring = list(pts[:-1])
            area = _polygon_area(ring)
            if area > tol * tol:
                loops.append({
                    "area": area,
                    "points": ring,
                    "indices": [index],
                    "starts": [ring[0]],
                    "sources": [piece["source"]],
                })
        elif len(pts) >= 2 and _piece_length(pts) > tol:
            open_ids.append(index)
    if open_ids:
        loops.extend(_loops_from_open_pieces(pieces, open_ids, tol, blocked))
    loops = _sort_loops(loops)
    return loops


def _chains_for_source(pieces, indices, tol):
    """Join pieces of one input line. Does not touch any other line.

    Returns chains of {points, indices, source}. A split line becomes one
    curve again. Two parts that do not meet stay as two chains.
    """
    source = pieces[indices[0]]["source"]
    if len(indices) == 1:
        return [{
            "points": list(pieces[indices[0]]["pts"]),
            "indices": [indices[0]],
            "source": source,
        }]
    subset = [pieces[index] for index in indices]
    ends, centers = _endpoint_clusters(subset, tol)
    incident = {}
    for local, pair in enumerate(ends):
        incident.setdefault(pair[0], []).append(local)
        if pair[1] != pair[0]:
            incident.setdefault(pair[1], []).append(local)
    used = set()
    chains = []

    def _walk(start_local, start_vertex):
        points = []
        walked = []
        local = start_local
        vertex = start_vertex
        while local is not None and local not in used:
            used.add(local)
            walked.append(indices[local])
            oriented = _orient_points(subset[local]["pts"], centers[vertex], tol)
            if not points:
                points.extend(oriented)
            elif _near(points[-1], oriented[0], tol):
                points.extend(oriented[1:])
            else:
                points.extend(oriented)
            if ends[local][0] == vertex:
                next_vertex = ends[local][1]
            else:
                next_vertex = ends[local][0]
            next_local = None
            for candidate in incident.get(next_vertex, []):
                if candidate not in used:
                    next_local = candidate
                    break
            vertex = next_vertex
            local = next_local
        return points, walked

    starters = []
    for vertex, locals_ in incident.items():
        if len(locals_) == 1:
            starters.append((locals_[0], vertex))
    starters.sort(key=lambda item: indices[item[0]])
    for local, vertex in starters:
        if local in used:
            continue
        points, walked = _walk(local, vertex)
        if _piece_length(points) > tol:
            chains.append({
                "points": points,
                "indices": walked,
                "source": source,
            })
    for local in range(len(subset)):
        if local in used:
            continue
        points, walked = _walk(local, ends[local][0])
        if _piece_length(points) > tol:
            chains.append({
                "points": points,
                "indices": walked,
                "source": source,
            })
    return chains


def _sort_loops(loops):
    """Most input lines first. A closed input curve stays ahead of cuts across it.

    A one-line closed outline is a subset of the regions a crossing line makes.
    That outline stays first. Open lines use the region that includes the most
    of them, so two long sides meeting past a fourth line do not replace it.
    """
    source_sets = []
    for loop in loops:
        source_sets.append(set(loop["sources"]))
    decorated = []
    for index, loop in enumerate(loops):
        sources = source_sets[index]
        outline = False
        if len(sources) == 1:
            for other in source_sets:
                if sources < other:
                    outline = True
                    break
        decorated.append((
            1 if outline else 0,
            len(sources),
            loop["area"],
            index,
            loop,
        ))
    decorated.sort(reverse=True)
    ordered = []
    for item in decorated:
        ordered.append(item[4])
    return ordered


def _anchors_of_loop(pieces, best_loop):
    """Corners of the chosen region, including each edge end."""
    anchors = list(best_loop["points"])
    for index in best_loop["indices"]:
        pts = pieces[index]["pts"]
        if not pts:
            continue
        anchors.append(pts[0])
        anchors.append(pts[-1])
    return anchors


def _trimmed_ids_for_loop(pieces, best_loop, tol):
    """Edges of the chosen region, plus a line that crosses only that region.

    A tail past the region, such as two long sides meeting outside it, is left out.
    """
    chosen = set(best_loop["indices"])
    anchors = _anchors_of_loop(pieces, best_loop)
    kept = []
    for index, piece in enumerate(pieces):
        pts = piece["pts"]
        if index in chosen:
            kept.append(index)
            continue
        if len(pts) < 2 or _is_closed_ring(pts, tol):
            continue
        if _has_near(anchors, pts[0], tol) and _has_near(anchors, pts[-1], tol):
            kept.append(index)
    return kept


def trimmed_chains_from_pieces(pieces, tol, blocked=None, best_loop=None):
    """Each input line with loose ends removed. Lines are not joined together.

    When best_loop is set, only that region's edges are kept, plus a line
    that crosses the region and stops on it. A side that runs past the region
    is cut there. Order follows the input.
    blocked keeps overshoot endpoints from joining.
    """
    if best_loop:
        surviving = _trimmed_ids_for_loop(pieces, best_loop, tol)
    else:
        open_ids = []
        closed_ids = []
        for index, piece in enumerate(pieces):
            pts = piece["pts"]
            if _is_closed_ring(pts, tol):
                closed_ids.append(index)
            elif len(pts) >= 2 and _piece_length(pts) > tol:
                open_ids.append(index)
        surviving = list(closed_ids)
        if open_ids:
            subset = [pieces[index] for index in open_ids]
            ends, _centers = _endpoint_clusters(subset, tol, blocked)
            for local_index in sorted(_without_dangling(ends)):
                surviving.append(open_ids[local_index])
    by_source = {}
    for index in surviving:
        source = pieces[index]["source"]
        by_source.setdefault(source, []).append(index)
    chains = []
    for source in sorted(by_source.keys()):
        chains.extend(_chains_for_source(pieces, by_source[source], tol))
    return chains


def _prepare_pieces(polylines, extend_mm, tol):
    """Extended, split polylines. None when fewer than 3 lines are usable.

    Returns (pieces, tol, blocked_end_joins).
    """
    extend_mm = _extend_length(extend_mm, EXTEND_MM)
    tol = _tolerance(tol, TOL_MM)
    cleaned = _clean_polylines(polylines, tol)
    if not cleaned or len(cleaned) < 3:
        return None, tol, []
    extended = []
    for pts in cleaned:
        if _is_closed_ring(pts, tol):
            extended.append(list(pts))
        else:
            extended.append(_extend_polyline(pts, extend_mm))
    extended = _extend_ends_toward_lines(extended, max(extend_mm, GAP_REACH_MM), tol)
    pieces, blocked = _pieces_from_polylines(extended, tol)
    return pieces, tol, blocked


def _line_direction(pts):
    """Direction of the longest segment. A kinked tail does not steer the pair."""
    best = None
    best_len = -1.0
    for index in range(len(pts) - 1):
        direction = _sub(pts[index + 1], pts[index])
        span = math.sqrt(_dot(direction, direction))
        if span > best_len:
            best_len = span
            best = direction
    return best


def _undirected_angle(direction_a, direction_b):
    """Angle between two undirected lines, from 0 (parallel) to pi/2."""
    if direction_a is None or direction_b is None:
        return math.pi * 0.5
    length_a = math.sqrt(_dot(direction_a, direction_a))
    length_b = math.sqrt(_dot(direction_b, direction_b))
    if length_a <= DEGENERATE_MM or length_b <= DEGENERATE_MM:
        return math.pi * 0.5
    cosine = abs(_dot(direction_a, direction_b)) / (length_a * length_b)
    cosine = min(1.0, max(0.0, cosine))
    return math.acos(cosine)


def _pair_indices(polylines):
    """(pair_a, pair_b) index tuples.

    pair_a is the two lines closest in direction. pair_b is the other two.
    """
    directions = [_line_direction(pts) for pts in polylines]
    best = None
    count = len(polylines)
    for index_a in range(count):
        for index_b in range(index_a + 1, count):
            diff = _undirected_angle(directions[index_a], directions[index_b])
            if best is None or diff < best[0]:
                best = (diff, index_a, index_b)
    first = best[1]
    second = best[2]
    rest = []
    for index in range(count):
        if index != first and index != second:
            rest.append(index)
    return (first, second), (rest[0], rest[1])


def _infinite_hit(p, q, r, s, tol):
    """Intersection of infinite lines through p-q and r-s.

    Returns (t, u, point). t and u are 0 at the segment start and 1 at the
    end, and may fall outside that range. Parallel or skew lines return None.
    """
    direction_a = _sub(q, p)
    direction_b = _sub(s, r)
    length_a = math.sqrt(_dot(direction_a, direction_a))
    length_b = math.sqrt(_dot(direction_b, direction_b))
    if length_a <= DEGENERATE_MM or length_b <= DEGENERATE_MM:
        return None
    offset = _sub(p, r)
    a_coef = _dot(direction_a, direction_a)
    b_coef = _dot(direction_a, direction_b)
    c_coef = _dot(direction_b, direction_b)
    d_coef = _dot(direction_a, offset)
    e_coef = _dot(direction_b, offset)
    denom = a_coef * c_coef - b_coef * b_coef
    if abs(denom) <= PARALLEL_EPS * a_coef * c_coef:
        return None
    t_param = (b_coef * e_coef - c_coef * d_coef) / denom
    u_param = (a_coef * e_coef - b_coef * d_coef) / denom
    point_a = _add(p, _scale(direction_a, t_param))
    point_b = _add(r, _scale(direction_b, u_param))
    if _length(point_a, point_b) > max(tol, DEGENERATE_MM):
        return None
    return t_param, u_param, _midpoint(point_a, point_b)


def _extension_distance(param, length):
    """How far param sits outside the segment, in length units."""
    if param < 0.0:
        return -param * length
    if param > 1.0:
        return (param - 1.0) * length
    return 0.0


def _canon_station(seg_index, param, seg_count):
    """Move a parameter of 1 onto the next segment so kinks stay in order."""
    if seg_index < seg_count - 1 and param >= 1.0 - 1e-8:
        return seg_index + 1, 0.0
    return seg_index, param


def _station_before(seg_a, param_a, seg_b, param_b):
    if seg_a != seg_b:
        return seg_a < seg_b
    return param_a <= param_b


def _dedupe_chain(points, tol):
    cleaned = []
    for point in points:
        if cleaned and _near(cleaned[-1], point, tol):
            continue
        cleaned.append(point)
    return cleaned


def _span_points(pts, seg_a, param_a, point_a, seg_b, param_b, point_b, tol):
    """Polyline from one station to the other, including a kink between them."""
    seg_count = len(pts) - 1
    seg_a, param_a = _canon_station(seg_a, param_a, seg_count)
    seg_b, param_b = _canon_station(seg_b, param_b, seg_count)
    if not _station_before(seg_a, param_a, seg_b, param_b):
        seg_a, param_a, point_a, seg_b, param_b, point_b = (
            seg_b, param_b, point_b, seg_a, param_a, point_a
        )
    if seg_a == seg_b:
        return _dedupe_chain([point_a, point_b], tol)
    points = [point_a]
    if param_a < 0.0:
        points.append(pts[seg_a])
    for index in range(seg_a + 1, seg_b + 1):
        points.append(pts[index])
    if param_b > 1.0:
        points.append(pts[seg_b + 1])
    points.append(point_b)
    return _dedupe_chain(points, tol)


def _cross_lines(pts_a, pts_b, tol):
    """Best crossing of two polylines, extending either line when needed.

    The crossing that needs the least extension wins. A real overlap of the
    drawn segments needs none. Returns stations on both polylines, or None
    when the lines are parallel.
    """
    best = None
    for index_a in range(len(pts_a) - 1):
        start_a = pts_a[index_a]
        end_a = pts_a[index_a + 1]
        length_a = _length(start_a, end_a)
        for index_b in range(len(pts_b) - 1):
            start_b = pts_b[index_b]
            end_b = pts_b[index_b + 1]
            length_b = _length(start_b, end_b)
            hit = _infinite_hit(start_a, end_a, start_b, end_b, tol)
            if hit is None:
                continue
            param_a, param_b, point = hit
            extra = _extension_distance(param_a, length_a)
            extra += _extension_distance(param_b, length_b)
            if best is None or extra < best[0]:
                best = (extra, point, index_a, param_a, index_b, param_b)
    if best is None:
        return None
    return {
        "point": best[1],
        "a_seg": best[2],
        "a_t": best[3],
        "b_seg": best[4],
        "b_t": best[5],
    }


def _orient_span(points, start_point, tol):
    if not points:
        return points
    if _near(points[0], start_point, tol):
        return points
    if _near(points[-1], start_point, tol):
        return list(reversed(points))
    return points


def _chain_edges(edges, tol):
    points = []
    for edge in edges:
        if not edge:
            continue
        if not points:
            points.extend(edge)
            continue
        if _near(points[-1], edge[0], tol):
            points.extend(edge[1:])
        elif _near(points[-1], edge[-1], tol):
            points.extend(list(reversed(edge))[1:])
        else:
            points.extend(edge)
    if len(points) >= 2 and _near(points[0], points[-1], tol):
        points = points[:-1]
    return points


def _loop_from_edges(edges, sources, trimmed, tol):
    points = _chain_edges(edges, tol)
    if len(points) < 3:
        return None
    area = _polygon_area(points)
    if area <= tol * tol:
        return None
    return {
        "area": area,
        "points": points,
        "sources": list(sources),
        "edges": edges,
        "trimmed": trimmed,
    }


def _triangle_loop(polylines, tol):
    """Three lines closed on their three crossings. Empty when one pair is parallel."""
    crossings = []
    for index_a, index_b in ((0, 1), (1, 2), (2, 0)):
        hit = _cross_lines(polylines[index_a], polylines[index_b], tol)
        if hit is None:
            return None
        crossings.append(hit)
    ab_hit, bc_hit, ca_hit = crossings
    edge_a = _orient_span(
        _span_points(
            polylines[0], ab_hit["a_seg"], ab_hit["a_t"], ab_hit["point"],
            ca_hit["b_seg"], ca_hit["b_t"], ca_hit["point"], tol,
        ),
        ca_hit["point"],
        tol,
    )
    edge_b = _orient_span(
        _span_points(
            polylines[1], ab_hit["b_seg"], ab_hit["b_t"], ab_hit["point"],
            bc_hit["a_seg"], bc_hit["a_t"], bc_hit["point"], tol,
        ),
        ab_hit["point"],
        tol,
    )
    edge_c = _orient_span(
        _span_points(
            polylines[2], bc_hit["b_seg"], bc_hit["b_t"], bc_hit["point"],
            ca_hit["a_seg"], ca_hit["a_t"], ca_hit["point"], tol,
        ),
        bc_hit["point"],
        tol,
    )
    trimmed = [edge_a, edge_b, edge_c]
    return _loop_from_edges([edge_b, edge_c, edge_a], [1, 2, 0], trimmed, tol)


def _paired_quad(polylines, tol):
    """Quad from the four crossings between two direction pairs.

    The crossing of the two lines inside a pair is not used.
    """
    pair_a, pair_b = _pair_indices(polylines)
    p0, p1 = pair_a
    q0, q1 = pair_b
    c00 = _cross_lines(polylines[p0], polylines[q0], tol)
    c01 = _cross_lines(polylines[p0], polylines[q1], tol)
    c10 = _cross_lines(polylines[p1], polylines[q0], tol)
    c11 = _cross_lines(polylines[p1], polylines[q1], tol)
    if c00 is None or c01 is None or c10 is None or c11 is None:
        return None
    edge_p0 = _orient_span(
        _span_points(
            polylines[p0], c00["a_seg"], c00["a_t"], c00["point"],
            c01["a_seg"], c01["a_t"], c01["point"], tol,
        ),
        c00["point"],
        tol,
    )
    edge_q1 = _orient_span(
        _span_points(
            polylines[q1], c01["b_seg"], c01["b_t"], c01["point"],
            c11["b_seg"], c11["b_t"], c11["point"], tol,
        ),
        c01["point"],
        tol,
    )
    edge_p1 = _orient_span(
        _span_points(
            polylines[p1], c11["a_seg"], c11["a_t"], c11["point"],
            c10["a_seg"], c10["a_t"], c10["point"], tol,
        ),
        c11["point"],
        tol,
    )
    edge_q0 = _orient_span(
        _span_points(
            polylines[q0], c10["b_seg"], c10["b_t"], c10["point"],
            c00["b_seg"], c00["b_t"], c00["point"], tol,
        ),
        c10["point"],
        tol,
    )
    edges = [edge_p0, edge_q1, edge_p1, edge_q0]
    trimmed = [None, None, None, None]
    trimmed[p0] = edge_p0
    trimmed[p1] = edge_p1
    trimmed[q0] = edge_q0
    trimmed[q1] = edge_q1
    loop = _loop_from_edges(edges, [p0, q1, p1, q0], trimmed, tol)
    if loop is None:
        return None
    loop["pairs"] = (pair_a, pair_b)
    return loop


def _ring_loop(polylines, tol):
    """First closed ring, when the input is not exactly four open lines."""
    for index, pts in enumerate(polylines):
        if not _is_closed_ring(pts, tol):
            continue
        ring = list(pts[:-1])
        area = _polygon_area(ring)
        if area <= tol * tol:
            continue
        return {
            "area": area,
            "points": ring,
            "sources": [index],
            "edges": [ring],
            "trimmed": [ring],
        }
    return None


def trim_polylines_to_closed(polylines, extend_mm, tol):
    """Closed polygon from two pairs of lines. Empty if none.

    A polyline is a list of (x, y, z) points. Lines have two points.
    extend_mm is accepted so the component input stays valid. A missing
    crossing is extended to the infinite line either way.
    """
    _extend_length(extend_mm, EXTEND_MM)
    tol = _tolerance(tol, TOL_MM)
    cleaned = _clean_polylines(polylines, tol)
    if not cleaned:
        return []
    if len(cleaned) != 4:
        ring = _ring_loop(cleaned, tol)
        if ring is not None:
            return [ring]
    if len(cleaned) == 3:
        loop = _triangle_loop(cleaned, tol)
        return [loop] if loop else []
    if len(cleaned) == 4:
        loop = _paired_quad(cleaned, tol)
        return [loop] if loop else []
    print("Need 4 lines, in two pairs, got {0}.".format(len(cleaned)))
    return []


def trimmed_polylines(polylines, extend_mm, tol):
    """Point lists of each trimmed line. Lines are not joined together.

    Each line runs between its two polygon corners. A side that used to
    run past a corner stops there. A side that stopped short is extended.
    """
    loops = trim_polylines_to_closed(polylines, extend_mm, tol)
    if not loops:
        return []
    trimmed = loops[0].get("trimmed") or []
    chains = []
    for chain in trimmed:
        if chain and len(chain) >= 2:
            chains.append(chain)
    return chains


def _has_near(points, target, tol):
    for point in points:
        if _near(point, target, tol):
            return True
    return False


def _matches_segment(chain, start, end, tol):
    """True when the chain runs from start to end, either direction."""
    if len(chain) < 2:
        return False
    forward = _near(chain[0], start, tol) and _near(chain[-1], end, tol)
    backward = _near(chain[0], end, tol) and _near(chain[-1], start, tol)
    return forward or backward


def _side(start, end, extra):
    """One edge extended past both corners by extra."""
    return [
        _point_beyond(end, start, extra),
        _point_beyond(start, end, extra),
    ]


def _self_check_trim_lines_closed():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Overshoot, gap, section, concave outline, a crossing line, and long sides."""
    tol = 0.01
    corners = (
        (0.0, 0.0, 0.0),
        (100.0, 0.0, 0.0),
        (100.0, 100.0, 0.0),
        (0.0, 100.0, 0.0),
    )
    extra = 20.0
    overshoot = [
        _side(corners[0], corners[1], extra),
        _side(corners[1], corners[2], extra),
        _side(corners[2], corners[3], extra),
        _side(corners[3], corners[0], extra),
    ]
    loops = trim_polylines_to_closed(overshoot, 0.0, tol)
    assert loops, "overshoot square produced no loop"
    assert abs(loops[0]["area"] - 10000.0) < 1e-3
    assert set(loops[0]["sources"]) == set([0, 1, 2, 3])
    assert len(loops[0]["points"]) == 4
    for corner in corners:
        assert _has_near(loops[0]["points"], corner, 1e-4)
    trimmed = trimmed_polylines(overshoot, 0.0, tol)
    assert len(trimmed) == 4
    for index in range(4):
        start = corners[index]
        end = corners[(index + 1) % 4]
        assert _matches_segment(trimmed[index], start, end, 1e-4)
        assert not _near(trimmed[index][0], trimmed[index][-1], tol)

    exact = [
        [corners[0], corners[1]],
        [corners[1], corners[2]],
        [corners[2], corners[3]],
        [corners[3], corners[0]],
    ]
    exact_loops = trim_polylines_to_closed(exact, 0.0, tol)
    assert exact_loops and abs(exact_loops[0]["area"] - 10000.0) < 1e-3

    gap = [
        [(10.0, 0.0, 0.0), (90.0, 0.0, 0.0)],
        [(100.0, 10.0, 0.0), (100.0, 90.0, 0.0)],
        [(90.0, 100.0, 0.0), (10.0, 100.0, 0.0)],
        [(0.0, 90.0, 0.0), (0.0, 10.0, 0.0)],
    ]
    gap_loops = trim_polylines_to_closed(gap, 0.0, tol)
    assert gap_loops and abs(gap_loops[0]["area"] - 10000.0) < 1e-3
    for corner in corners:
        assert _has_near(gap_loops[0]["points"], corner, 1e-4)

    section = [
        _side((0.0, 0.0, 0.0), (100.0, 0.0, 0.0), extra),
        _side((100.0, 0.0, 0.0), (100.0, 0.0, 100.0), extra),
        _side((100.0, 0.0, 100.0), (0.0, 0.0, 100.0), extra),
        _side((0.0, 0.0, 100.0), (0.0, 0.0, 0.0), extra),
    ]
    section_loops = trim_polylines_to_closed(section, 0.0, tol)
    assert section_loops and abs(section_loops[0]["area"] - 10000.0) < 1e-3

    # Line 1 with line 3 are the shallow pair. Line 2 with line 4 are the
    # other pair. Line 3 stops short of both. The polygon is the four
    # crossings 1^2, 2^3, 3^4, 4^1. Line 2 with line 4 is not a corner.
    labeled = [
        [(0.0, 100.0, 0.0), (160.0, 108.0, 0.0)],
        [(100.0, 140.0, 0.0), (100.0, -80.0, 0.0)],
        [(30.0, 50.0, 0.0), (70.0, 52.0, 0.0)],
        [(10.0, 130.0, 0.0), (140.0, -80.0, 0.0)],
    ]
    labeled_loops = trim_polylines_to_closed(labeled, 0.0, tol)
    assert labeled_loops, "labeled pairs produced no loop"
    assert labeled_loops[0]["pairs"] == ((0, 2), (1, 3)), labeled_loops[0]["pairs"]
    assert len(labeled_loops[0]["points"]) == 4
    assert set(labeled_loops[0]["sources"]) == set([0, 1, 2, 3])
    labeled_tip = _cross_lines(labeled[1], labeled[3], tol)["point"]
    assert not _has_near(labeled_loops[0]["points"], labeled_tip, 0.1)
    labeled_trimmed = trimmed_polylines(labeled, 0.0, tol)
    assert len(labeled_trimmed) == 4
    assert any(_has_near(chain, (100.0, 53.5, 0.0), 0.05) for chain in labeled_trimmed)
    for chain in labeled_trimmed:
        assert not _has_near(chain, labeled_tip, 0.1)

    kinked = [
        [(-10.0, 0.0, 0.0), (0.0, 0.0, 0.0), (50.0, 10.0, 0.0), (100.0, 0.0, 0.0), (110.0, 0.0, 0.0)],
        _side((100.0, 0.0, 0.0), (50.0, 80.0, 0.0), extra),
        _side((50.0, 80.0, 0.0), (0.0, 0.0, 0.0), extra),
    ]
    kink_loops = trim_polylines_to_closed(kinked, 0.0, tol)
    assert kink_loops
    assert _has_near(kink_loops[0]["points"], (50.0, 10.0, 0.0), 1e-4)
    assert abs(kink_loops[0]["area"] - 3500.0) < 1e-2
    kink_trimmed = trimmed_polylines(kinked, 0.0, tol)
    assert len(kink_trimmed) == 3
    assert any(_has_near(chain, (50.0, 10.0, 0.0), 1e-4) for chain in kink_trimmed)

    # Two side lines run past the cross line and meet at a tip. That tip is
    # not a corner: each side is cut at the cross line instead.
    long_sides = [
        [(-30.0, 100.0, 0.0), (140.0, 100.0, 0.0)],
        [(100.0, 130.0, 0.0), (100.0, -250.0, 0.0)],
        [(-5.0, 115.0, 0.0), (120.0, -260.0, 0.0)],
        [(-10.0, 40.0, 0.0), (140.0, 40.0, 0.0)],
    ]
    long_loops = trim_polylines_to_closed(long_sides, 0.0, tol)
    assert long_loops, "long sides produced no loop"
    assert abs(long_loops[0]["area"] - 5400.0) < 1e-2, long_loops[0]["area"]
    assert not _has_near(long_loops[0]["points"], (100.0, -200.0, 0.0), 0.1)
    assert _has_near(long_loops[0]["points"], (20.0, 40.0, 0.0), 1e-3)
    assert _has_near(long_loops[0]["points"], (100.0, 40.0, 0.0), 1e-3)
    assert set(long_loops[0]["sources"]) == set([0, 1, 2, 3])
    long_trimmed = trimmed_polylines(long_sides, 0.0, tol)
    assert len(long_trimmed) >= 4
    for chain in long_trimmed:
        assert not _has_near(chain, (100.0, -200.0, 0.0), 0.1)
    triangle = long_sides[:3]
    tri_loops = trim_polylines_to_closed(triangle, 0.0, tol)
    assert tri_loops and abs(tri_loops[0]["area"] - 15000.0) < 1e-2, tri_loops[0]["area"]
    assert _has_near(tri_loops[0]["points"], (100.0, -200.0, 0.0), 1e-3)
    ending = [
        [(0.0, 100.0, 0.0), (100.0, 100.0, 0.0)],
        [(100.0, 100.0, 0.0), (100.0, -200.0, 0.0)],
        [(0.0, 100.0, 0.0), (100.0, -200.0, 0.0)],
        [(20.0, 40.0, 0.0), (100.0, 40.0, 0.0)],
    ]
    end_loops = trim_polylines_to_closed(ending, 0.0, tol)
    assert end_loops and abs(end_loops[0]["area"] - 5400.0) < 1e-2, end_loops[0]["area"]
    assert not _has_near(end_loops[0]["points"], (100.0, -200.0, 0.0), 0.1)
    end_trimmed = trimmed_polylines(ending, 0.0, tol)
    assert len(end_trimmed) >= 4
    for chain in end_trimmed:
        assert not _has_near(chain, (100.0, -200.0, 0.0), 0.1)

    # The two long sides still meet at the tip in the graph. The region that
    # uses all 4 lines is kept, and trimmed does not follow the sides to the tip.
    spike_pieces = [
        {"pts": [(0.0, 100.0, 0.0), (100.0, 100.0, 0.0)], "source": 0},
        {"pts": [(100.0, 100.0, 0.0), (100.0, 40.0, 0.0)], "source": 1},
        {"pts": [(100.0, 40.0, 0.0), (100.0, -200.0, 0.0)], "source": 1},
        {"pts": [(0.0, 100.0, 0.0), (20.0, 40.0, 0.0)], "source": 2},
        {"pts": [(20.0, 40.0, 0.0), (100.0, -200.0, 0.0)], "source": 2},
        {"pts": [(20.0, 40.0, 0.0), (100.0, 40.0, 0.0)], "source": 3},
    ]
    spike_loops = closed_loops_from_pieces(spike_pieces, tol)
    assert spike_loops and len(spike_loops[0]["sources"]) == 4
    assert abs(spike_loops[0]["area"] - 5400.0) < 1e-2, spike_loops[0]["area"]
    spike_chains = trimmed_chains_from_pieces(spike_pieces, tol, None, spike_loops[0])
    assert len(spike_chains) >= 4
    for chain in spike_chains:
        assert not _has_near(chain["points"], (100.0, -200.0, 0.0), 0.1)

    # The short line starts on one side and crosses the vertical. A stub
    # ends on the third side. That end is a corner, so the outline has
    # four edges. The far meeting of the two long sides is not a corner.
    side_b = [(10.0, 190.0, 0.0), (150.0, 20.0, 0.0)]
    side_c = [(-30.0, 134.4, 0.0), (180.0, 159.6, 0.0)]
    side_v = [(100.0, 0.0, 0.0), (100.0, 200.0, 0.0)]
    hit_bc = _segment_hit(side_b[0], side_b[1], side_c[0], side_c[1], tol)
    hit_bv = _segment_hit(side_b[0], side_b[1], side_v[0], side_v[1], tol)
    hit_cv = _segment_hit(side_c[0], side_c[1], side_v[0], side_v[1], tol)
    assert hit_bc and hit_bv and hit_cv
    point_bc = hit_bc[2]
    point_bv = hit_bv[2]
    point_cv = hit_cv[2]
    point_db = _midpoint(point_bc, point_bv)
    point_dv = (100.0, (point_cv[1] + point_bv[1]) * 0.5, 0.0)
    short_end = (
        point_dv[0] + (point_dv[0] - point_db[0]),
        point_dv[1] + (point_dv[1] - point_db[1]),
        0.0,
    )
    touch = [side_v, side_b, side_c, [point_db, short_end]]
    touch_loops = trim_polylines_to_closed(touch, 0.0, tol)
    assert touch_loops, "line ending on a side produced no loop"
    assert len(touch_loops[0]["sources"]) == 4
    assert len(touch_loops[0]["points"]) == 4, len(touch_loops[0]["points"])
    assert not _has_near(touch_loops[0]["points"], point_bv, 0.1)
    assert _has_near(touch_loops[0]["points"], point_db, 0.05)
    assert _has_near(touch_loops[0]["points"], point_dv, 0.05)
    assert _has_near(touch_loops[0]["points"], point_bc, 0.05)
    assert _has_near(touch_loops[0]["points"], point_cv, 0.05)
    touch_trimmed = trimmed_polylines(touch, 0.0, tol)
    assert len(touch_trimmed) >= 4
    for chain in touch_trimmed:
        assert not _has_near(chain, point_bv, 0.1)
    # The short line stops just short of the side, still within tol.
    gap = tol * 0.4
    short_gap = _length(point_db, short_end)
    gap_start = (
        point_db[0] + (short_end[0] - point_db[0]) * (gap / short_gap),
        point_db[1] + (short_end[1] - point_db[1]) * (gap / short_gap),
        0.0,
    )
    gap_touch = [side_v, side_b, side_c, [gap_start, short_end]]
    gap_loops = trim_polylines_to_closed(gap_touch, 0.0, tol)
    assert gap_loops and len(gap_loops[0]["sources"]) == 4
    assert len(gap_loops[0]["points"]) == 4
    assert not _has_near(gap_loops[0]["points"], point_bv, 0.1)

    # The left side stops short of the bottom line. extend is 0, and the
    # end still grows forward until it meets that line.
    short_stop = [
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        [(100.0, 0.0, 0.0), (100.0, 100.0, 0.0)],
        [(100.0, 100.0, 0.0), (0.0, 100.0, 0.0)],
        [(0.0, 100.0, 0.0), (0.0, 10.0, 0.0)],
    ]
    short_loops = trim_polylines_to_closed(short_stop, 0.0, tol)
    assert short_loops, "short end produced no loop"
    assert abs(short_loops[0]["area"] - 10000.0) < 1e-2, short_loops[0]["area"]
    assert _has_near(short_loops[0]["points"], (0.0, 0.0, 0.0), 0.05)
    short_trimmed = trimmed_polylines(short_stop, 0.0, tol)
    assert any(_has_near(chain, (0.0, 0.0, 0.0), 0.05) for chain in short_trimmed)
    # Farther than the drawn segment, the same line is still extended to the crossings.
    far_stop = [
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        [(100.0, 0.0, 0.0), (100.0, 100.0, 0.0)],
        [(100.0, 100.0, 0.0), (0.0, 100.0, 0.0)],
        [(0.0, GAP_REACH_MM + 80.0, 0.0), (0.0, GAP_REACH_MM + 20.0, 0.0)],
    ]
    far_loops = trim_polylines_to_closed(far_stop, 0.0, tol)
    assert far_loops and abs(far_loops[0]["area"] - 10000.0) < 1e-2, far_loops[0]["area"]

    open_u = [
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)],
        [(0.0, 10.0, 0.0), (100.0, 10.0, 0.0)],
        [(0.0, 0.0, 0.0), (0.0, 10.0, 0.0)],
    ]
    assert trim_polylines_to_closed(open_u, 0.0, tol) == []
    assert trim_polylines_to_closed(None, 0.0, tol) == []
    assert trim_polylines_to_closed([], None, None) == []
    assert _extend_length(None, EXTEND_MM) == 0.0
    assert _extend_length([], EXTEND_MM) == 0.0
    assert _tolerance(None, TOL_MM) == TOL_MM
    try:
        _extend_length(-1.0, EXTEND_MM)
        raise AssertionError("negative extend should fail")
    except ValueError:
        pass
    try:
        _tolerance(0.0, TOL_MM)
        raise AssertionError("zero tol should fail")
    except ValueError:
        pass


def _flatten_curves(curves):
    """One curve, a list, or a Grasshopper tree, flattened. None if empty."""
    if curves is None or curves == []:
        return None
    branches = getattr(curves, "Branches", None)
    if branches is not None and not isinstance(curves, (list, tuple, str)):
        flat = []
        for branch in branches:
            for item in branch:
                if item is not None:
                    flat.append(item)
        return flat or None
    if isinstance(curves, (list, tuple)):
        flat = []
        for item in curves:
            if item is None:
                continue
            if isinstance(item, (list, tuple)):
                for sub in item:
                    if sub is not None:
                        flat.append(sub)
            else:
                flat.append(item)
        return flat or None
    return [curves]


def _curve_length(curve):
    """GetLength as a float. IronPython may return (ok, length)."""
    length = curve.GetLength()
    if isinstance(length, tuple):
        if not length[0]:
            return 0.0
        return float(length[1])
    return float(length)


def _as_rhino_curve(item, rg):
    if isinstance(item, rg.Curve):
        return item
    if isinstance(item, rg.Line):
        return rg.LineCurve(item)
    if isinstance(item, rg.Polyline):
        return item.ToNurbsCurve()
    return None


def _extend_rhino_curve(curve, extend_mm, rg):
    if extend_mm <= 0.0 or curve.IsClosed:
        return curve
    extended = curve.Extend(
        rg.CurveEnd.Both,
        float(extend_mm),
        rg.CurveExtensionStyle.Line,
    )
    if extended is None:
        return curve
    return extended


def _interval_ends(interval):
    t0 = getattr(interval, "T0", None)
    t1 = getattr(interval, "T1", None)
    if t0 is None:
        return interval.Min, interval.Max
    return t0, t1


def _curve_param_distance(curve, param, rg):
    """Distance along the curve to param, from the parameter fraction.

    Line curves are constant speed, so fraction times length is the arc
    length. rg is unused; the curve domain supplies the fraction.
    """
    del rg
    domain = curve.Domain
    total = _curve_length(curve)
    t0 = domain.T0
    t1 = domain.T1
    if t1 <= t0:
        return 0.0
    fraction = (float(param) - t0) / (t1 - t0)
    if fraction <= 0.0:
        return 0.0
    if fraction >= 1.0:
        return total
    return total * fraction


def _curve_hit_kind(curve, param, tol):
    """'end' when param is within tol of either curve end, else 'cut'."""
    domain = curve.Domain
    length = _curve_length(curve)
    span = domain.T1 - domain.T0
    if length <= tol or span <= 0.0:
        return "end"
    t_tol = span * (tol / length)
    if param <= domain.T0 + t_tol or param >= domain.T1 - t_tol:
        return "end"
    return "cut"


def _intersection_events(curve, other, tol, rg):
    """(param_a, param_b, point) for each crossing, including overlap ends."""
    events = rg.Intersect.Intersection.CurveCurve(curve, other, tol, tol)
    if events is None:
        return []
    found = []
    for index in range(events.Count):
        event = events[index]
        if event.IsOverlap:
            a0, a1 = _interval_ends(event.OverlapA)
            b_interval = getattr(event, "OverlapB", None)
            if b_interval is None:
                b0 = event.ParameterB
                b1 = event.ParameterB
            else:
                b0, b1 = _interval_ends(b_interval)
            start = curve.PointAt(a0)
            end = curve.PointAt(a1)
            found.append((a0, b0, (start.X, start.Y, start.Z)))
            found.append((a1, b1, (end.X, end.Y, end.Z)))
        else:
            point = event.PointA
            found.append((
                event.ParameterA,
                event.ParameterB,
                (point.X, point.Y, point.Z),
            ))
    return found


def _closest_curve_param(curve, point):
    """Parameter of the closest point on curve, or None."""
    got = curve.ClosestPoint(point)
    if isinstance(got, tuple):
        if len(got) < 2 or not got[0]:
            return None
        return float(got[1])
    return None


def _record_curve_crossing(
    hits_a, hits_b, index_a, index_b, param_a, param_b, point,
    pair_counter, tol, rg, curve_a, curve_b,
):
    """Store one crossing on both curves. A repeat within tol is ignored."""
    kind_a = _curve_hit_kind(curve_a, param_a, tol)
    kind_b = _curve_hit_kind(curve_b, param_b, tol)
    dist_a = _curve_param_distance(curve_a, param_a, rg)
    dist_b = _curve_param_distance(curve_b, param_b, rg)
    pair_id = _take_pair_id(
        hits_a, hits_b, index_b, index_a, dist_a, dist_b, pair_counter, tol
    )
    cut_a = param_a if kind_a == "cut" else None
    cut_b = param_b if kind_b == "cut" else None
    _record_line_hit(
        hits_a, index_b, dist_a, point, kind_a, pair_id, None, tol, cut_a
    )
    _record_line_hit(
        hits_b, index_a, dist_b, point, kind_b, pair_id, None, tol, cut_b
    )


def _endpoint_curve_hits(
    curve, other, hits_curve, hits_other, index_curve, index_other,
    pair_counter, tol, rg,
):
    """Open ends of curve that land on other. A T-junction stays a corner."""
    if curve.IsClosed:
        return
    domain = curve.Domain
    ends = ((domain.T0, curve.PointAtStart), (domain.T1, curve.PointAtEnd))
    for param_curve, point in ends:
        param_other = _closest_curve_param(other, point)
        if param_other is None:
            continue
        closest = other.PointAt(param_other)
        if point.DistanceTo(closest) > tol:
            continue
        _record_curve_crossing(
            hits_curve,
            hits_other,
            index_curve,
            index_other,
            param_curve,
            param_other,
            (closest.X, closest.Y, closest.Z),
            pair_counter,
            tol,
            rg,
            curve,
            other,
        )


def _kept_params(hits, drop):
    """Curve parameters of interior cuts that are not overshoot crossings."""
    params = []
    for hit in hits:
        if hit["kind"] != "cut" or hit["pair_id"] in drop:
            continue
        param = hit.get("param")
        if param is not None:
            params.append(param)
    return params


def _interior_params(curve, params, tol):
    domain = curve.Domain
    length = _curve_length(curve)
    span = domain.T1 - domain.T0
    if length <= tol or span <= 0.0:
        return []
    t_tol = span * (tol / length)
    kept = []
    for param in sorted(params):
        if param <= domain.T0 + t_tol or param >= domain.T1 - t_tol:
            continue
        if kept and abs(param - kept[-1]) <= t_tol:
            continue
        kept.append(param)
    return kept


def _split_curve(curve, params):
    if not params:
        return [curve]
    import System
    from System.Collections.Generic import List
    numbers = List[System.Double]()
    for param in params:
        numbers.Add(param)
    parts = curve.Split(numbers)
    if parts is None:
        return [curve]
    part_list = list(parts)
    if not part_list:
        return [curve]
    return part_list


def _curve_to_points(curve, rg):
    """Polyline vertices, or the two ends when the curve is not a polyline."""
    try:
        got = curve.TryGetPolyline()
    except Exception:
        got = None
    polyline = None
    if isinstance(got, tuple) and len(got) >= 2 and got[0]:
        polyline = got[1]
    elif got is not None and not isinstance(got, tuple) and not isinstance(got, bool):
        polyline = got
    if polyline is not None and getattr(polyline, "Count", 0) >= 2:
        return [
            (polyline[index].X, polyline[index].Y, polyline[index].Z)
            for index in range(polyline.Count)
        ]
    start = curve.PointAtStart
    end = curve.PointAtEnd
    return [
        (start.X, start.Y, start.Z),
        (end.X, end.Y, end.Z),
    ]


def _xyz(point):
    return (point.X, point.Y, point.Z)


def _oriented_curve(curve, start_point, tol, rg):
    """Curve copy that starts near start_point."""
    if _near(_xyz(curve.PointAtStart), start_point, tol):
        return curve
    if _near(_xyz(curve.PointAtEnd), start_point, tol):
        copy = curve.DuplicateCurve()
        copy.Reverse()
        return copy
    return curve


def _curve_area(curve, rg):
    props = rg.AreaMassProperties.Compute(curve)
    if props is None:
        return 0.0
    return props.Area


def _join_closed(curves, loop_points, tol, rg):
    """Join trimmed pieces. Fall back to a closed polyline through the corners."""
    if curves:
        joined = rg.Curve.JoinCurves(curves, tol, False)
        if joined:
            best = None
            best_area = -1.0
            for curve in joined:
                if not curve.IsClosed:
                    continue
                area = _curve_area(curve, rg)
                if area >= best_area:
                    best = curve
                    best_area = area
            if best is not None:
                return best
    if not loop_points or len(loop_points) < 3:
        return None
    import System
    from System.Collections.Generic import List
    pts = List[rg.Point3d]()
    for point in loop_points:
        pts.Add(rg.Point3d(point[0], point[1], point[2]))
    first = loop_points[0]
    pts.Add(rg.Point3d(first[0], first[1], first[2]))
    polyline = rg.PolylineCurve(pts)
    if polyline is None or not polyline.IsClosed:
        return None
    return polyline


def _open_polyline(points, rg):
    """Open polyline through points. The first point is not repeated."""
    if not points or len(points) < 2:
        return None
    from System.Collections.Generic import List
    pts = List[rg.Point3d]()
    for point in points:
        pts.Add(rg.Point3d(point[0], point[1], point[2]))
    return rg.PolylineCurve(pts)


def _curves_from_chains(chains, piece_curves, tol, rg):
    """One curve per trimmed line. Pieces of the same line are joined; lines are not."""
    trimmed = []
    for chain in chains:
        curves = []
        for piece_index in chain["indices"]:
            if 0 <= piece_index < len(piece_curves):
                curves.append(piece_curves[piece_index])
        if len(curves) == 1:
            trimmed.append(curves[0])
            continue
        if len(curves) > 1:
            joined = rg.Curve.JoinCurves(curves, tol, False)
            joined_list = list(joined) if joined else []
            if joined_list:
                trimmed.extend(joined_list)
                continue
        fallback = _open_polyline(chain["points"], rg)
        if fallback is not None:
            trimmed.append(fallback)
    return trimmed


def _curve_outward(curve, at_start, rg):
    """(point, unit vector) leaving this open end, or None."""
    domain = curve.Domain
    if at_start:
        point = curve.PointAtStart
        tangent = curve.TangentAt(domain.T0)
        direction = rg.Vector3d(-tangent.X, -tangent.Y, -tangent.Z)
    else:
        point = curve.PointAtEnd
        tangent = curve.TangentAt(domain.T1)
        direction = rg.Vector3d(tangent.X, tangent.Y, tangent.Z)
    if not direction.Unitize():
        return None
    return point, direction


def _point_on_other_curves(point, curves, skip, tol):
    """True when point lies within tol of a curve other than skip."""
    for index, curve in enumerate(curves):
        if index == skip or curve is None:
            continue
        param = _closest_curve_param(curve, point)
        if param is None:
            continue
        closest = curve.PointAt(param)
        if point.DistanceTo(closest) <= tol:
            return True
    return False


def _nearest_curve_ray(point, direction, curves, skip, reach, tol, rg):
    """Distance along direction to the first other curve, or None."""
    probe = rg.LineCurve(point, point + direction * float(reach))
    best = None
    for index, curve in enumerate(curves):
        if index == skip or curve is None:
            continue
        for _param_probe, _param_curve, hit in _intersection_events(probe, curve, tol, rg):
            dist = point.DistanceTo(rg.Point3d(hit[0], hit[1], hit[2]))
            if dist <= tol:
                continue
            if best is None or dist < best:
                best = dist
    return best


def _extend_curve_ends_toward_lines(curves, reach, tol, rg):
    """Grow an open end forward until it meets a curve, at most reach.

    Ends that already lie on a curve stay put.
    """
    if reach <= 0.0:
        return list(curves)
    extended = []
    for index, curve in enumerate(curves):
        if curve is None or curve.IsClosed:
            extended.append(curve)
            continue
        grown = curve
        for at_start in (True, False):
            outward = _curve_outward(grown, at_start, rg)
            if outward is None:
                continue
            point, direction = outward
            if _point_on_other_curves(point, curves, index, tol):
                continue
            dist = _nearest_curve_ray(point, direction, curves, index, reach, tol, rg)
            if dist is None:
                continue
            which = rg.CurveEnd.Start if at_start else rg.CurveEnd.End
            longer = grown.Extend(which, float(dist), rg.CurveExtensionStyle.Line)
            if longer is not None:
                grown = longer
        extended.append(grown)
    return extended


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global EXTEND_MM, GAP_REACH_MM, TOL_MM, DEGENERATE_MM
    EXTEND_MM = EXTEND_MM * scale
    GAP_REACH_MM = GAP_REACH_MM * scale
    TOL_MM = TOL_MM * scale
    DEGENERATE_MM = DEGENERATE_MM * scale
    return scale


def _run_ghpython(lines, extend, tol):
    """GHPython body. Prints the expected input names when lines is missing."""
    _apply_document_mm_defaults()
    extend_mm = _extend_length(extend, EXTEND_MM)
    tol_mm = _tolerance(tol, TOL_MM)
    curve_items = _flatten_curves(lines)
    if not curve_items:
        print("Name inputs: lines, extend, tol")
        return None, None, None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    import Rhino.Geometry as rg

    usable = []
    for index, item in enumerate(curve_items):
        curve = _as_rhino_curve(item, rg)
        if curve is None:
            print("lines[{0}] is not a curve; skipped".format(index))
            continue
        if _curve_length(curve) <= tol_mm:
            continue
        usable.append(curve)
    if len(usable) < 3:
        print("Need at least 3 lines to close a loop, got {0}".format(len(usable)))
        return None, None, None

    polylines = []
    for curve in usable:
        polylines.append(_curve_to_points(curve, rg))
    loops = trim_polylines_to_closed(polylines, extend_mm, tol_mm)
    trimmed_points = trimmed_polylines(polylines, extend_mm, tol_mm)
    trimmed = []
    for chain in trimmed_points:
        curve = _open_polyline(chain, rg)
        if curve is not None:
            trimmed.append(curve)
    if not trimmed:
        trimmed = None
    if not loops:
        print("No closed curve. Need the four crossings between the two pairs.")
        return None, None, trimmed
    best = loops[0]
    pairs = best.get("pairs")
    if pairs:
        print(
            "Direction pairs: lines {0} with {1}, and lines {2} with {3}.".format(
                pairs[0][0] + 1,
                pairs[0][1] + 1,
                pairs[1][0] + 1,
                pairs[1][1] + 1,
            )
        )
    segments = []
    for edge in best.get("edges") or []:
        curve = _open_polyline(edge, rg)
        if curve is not None:
            segments.append(curve)
    closed = _join_closed(segments, best["points"], tol_mm, rg)
    if closed is None:
        print("No closed curve. Need the four crossings between the two pairs.")
        return None, segments or None, trimmed
    return closed, segments, trimmed


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _lines = lines  # noqa: F821
    except NameError:
        print("Name inputs: lines, extend, tol")
        closed = None
        segments = None
        trimmed = None
    else:
        try:
            _extend = extend  # noqa: F821
        except NameError:
            _extend = None
        try:
            _tol = tol  # noqa: F821
        except NameError:
            _tol = None
        closed, segments, trimmed = _run_ghpython(_lines, _extend, _tol)
elif __name__ == "__main__":
    _self_check_trim_lines_closed()
    print("self-check passed")
