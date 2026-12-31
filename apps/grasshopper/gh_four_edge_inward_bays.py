# -*- coding: utf-8 -*-
"""Offset four clockwise edges inward and split each band into equal bays.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each curve is one edge of a closed plan shape, wired in clockwise order.
off1..off4 pull those edges inward. 0, an empty wire, or a missing number
does not offset that edge and draws no bays on it. width1..width4 are the
target bay lengths along each inner offset. The bay count is
floor(inner length / that edge's width), and at least 1 when that inner
edge is long enough to draw.

Bays are rectangles. The cut is perpendicular to the inner offset, and the
bays stop before the corner. The inner and outer edges still run corner to
corner and meet the next edge.

On each edge the first bay is a start and the last bay is an end. The bays
between them are typical. One bay on an edge is a start only, so that
rectangle is not also an end. Two bays are a start and an end. A kinked
edge is still one edge: the first bay along it is the start, the last is
the end.

Inputs (rename in the component; Type Hint / Access):
  crv1    Curve / Item  - edge 1, clockwise
  crv2    Curve / Item  - edge 2
  crv3    Curve / Item  - edge 3
  crv4    Curve / Item  - edge 4
  off1    float / Item  - inward offset of edge 1, mm. 0 skips the edge
  off2    float / Item  - inward offset of edge 2, mm. 0 skips the edge
  off3    float / Item  - inward offset of edge 3, mm. 0 skips the edge
  off4    float / Item  - inward offset of edge 4, mm. 0 skips the edge
  width1  float / Item  - target bay length on edge 1, mm (default WIDTH_MM)
  width2  float / Item  - target bay length on edge 2, mm (default WIDTH_MM)
  width3  float / Item  - target bay length on edge 3, mm (default WIDTH_MM)
  width4  float / Item  - target bay length on edge 4, mm (default WIDTH_MM)

A float with nothing wired arrives as 0. For an offset, that means skip.
For a width, 0 uses WIDTH_MM.

Outputs (rename in the component; Access List):
  start    - first bay of each edge that has bays, edge 1 then 2 then 3 then 4
  end      - last bay of each edge that has two or more bays
  typical  - bays between the start and the end on each edge
  inner    - inner offset edge, from corner to corner
  outer    - original edge, from corner to corner, for each offset run
  counts   - bay count of each input edge (4 numbers)

Access has to be List. Item access turns a list into null and raises no error.

Empty length wires use millimetre defaults scaled to the document. Do not copy this file into the Rhino 7 Editor scripts folder.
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


WIDTH_MM = 2500.0
CORNER_MAX_MM = 1000000.0
MIN_SEG_MM = 1.0
CLOSE_TOL_MM = 1.0
WARN_GAP_MM = 50.0
COLINEAR_DEG = 0.1
DEDUPE_MM = 0.0001
_INPUT_NAMES = (
    "crv1, crv2, crv3, crv4, off1, off2, off3, off4, "
    "width1, width2, width3, width4"
)


def resolve_length(value, default_mm):
    """Document units. None, [], and <= 0 are an empty float wire."""
    if value is None or value == []:
        return float(default_mm)
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return float(default_mm)
        value = value[0]
    number = float(value)
    if number <= 0.0:
        return float(default_mm)
    return number


def offset_mm(value):
    """Inward offset. None, [], and <= 0 mean do not offset this edge."""
    if value is None or value == []:
        return 0.0
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return 0.0
        value = value[0]
    number = float(value)
    if number <= 0.0:
        return 0.0
    return number


def bay_count(length_mm, width_mm):
    """How many equal bays fit. floor(length / width), and at least 1."""
    if width_mm <= 0.0 or length_mm <= 0.0:
        return 1
    count = int(math.floor(length_mm / width_mm + 1e-9))
    if count < 1:
        return 1
    return count


def _dist(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    dz = a[2] - b[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _unit2(dx, dy):
    length = math.sqrt(dx * dx + dy * dy)
    if length < 1e-12:
        return None, 0.0
    return (dx / length, dy / length), length


def _signed_area(vertices):
    """Shoelace. Negative means clockwise in plan (Y up)."""
    area = 0.0
    count = len(vertices)
    for i in range(count):
        j = (i + 1) % count
        area += vertices[i][0] * vertices[j][1]
        area -= vertices[j][0] * vertices[i][1]
    return area * 0.5


def _poly_area(points):
    return abs(_signed_area(points))


def _shift(point, normal, distance):
    return (
        point[0] + normal[0] * distance,
        point[1] + normal[1] * distance,
        point[2],
    )


def _inward_normal(direction, clockwise):
    """Unit plan normal into the shape. Clockwise travel: the right side."""
    dx, dy = direction
    if clockwise:
        return (dy, -dx)
    return (-dy, dx)


def _intersect_xy(a0, a1, b0, b1):
    """Infinite lines through each pair, in plan. None when they are parallel."""
    dax = a1[0] - a0[0]
    day = a1[1] - a0[1]
    dbx = b1[0] - b0[0]
    dby = b1[1] - b0[1]
    len_a = math.sqrt(dax * dax + day * day)
    len_b = math.sqrt(dbx * dbx + dby * dby)
    if len_a < 1e-12 or len_b < 1e-12:
        return None
    det = dax * dby - day * dbx
    if abs(det) <= 1e-12 * len_a * len_b:
        return None
    rx = b0[0] - a0[0]
    ry = b0[1] - a0[1]
    t = (rx * dby - ry * dbx) / det
    return (a0[0] + dax * t, a0[1] + day * t)


def _mid(a, b):
    return ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5)


def _outer_corner(a0, a1, b0, b1):
    """Where edge A meets edge B. Straight edges are extended in plan."""
    hit = _intersect_xy(a0, a1, b0, b1)
    z = (a1[2] + b0[2]) * 0.5
    if hit is None:
        return _mid(a1, b0)
    corner = (hit[0], hit[1], z)
    if _dist(corner, a1) > CORNER_MAX_MM and _dist(corner, b0) > CORNER_MAX_MM:
        return _mid(a1, b0)
    return corner


def _inner_corner(corner, dir_prev, n_prev, off_prev, dir_next, n_next, off_next):
    """Plan point where the two inward offset lines meet."""
    if n_next is None:
        return corner
    fallback = _shift(corner, n_next, off_next)
    if dir_prev is None or dir_next is None or n_prev is None:
        return fallback
    p_prev = _shift(corner, n_prev, off_prev)
    p_next = fallback
    hit = _intersect_xy(
        p_prev, (p_prev[0] + dir_prev[0], p_prev[1] + dir_prev[1], p_prev[2]),
        p_next, (p_next[0] + dir_next[0], p_next[1] + dir_next[1], p_next[2]),
    )
    if hit is None:
        return fallback
    miter = (hit[0], hit[1], corner[2])
    if _dist(miter, corner) > CORNER_MAX_MM:
        return fallback
    return miter


def _reversed_pts(points):
    out = []
    for i in range(len(points) - 1, -1, -1):
        out.append(points[i])
    return out


def _orient_polylines(polylines):
    """Point lists in input order, each running the same way around the loop.

    Returns the oriented lists and the largest gap between consecutive ends.
    """
    best = None
    for flip0 in (False, True):
        flips = [flip0]
        gap = 0.0
        max_gap = 0.0
        current = _reversed_pts(polylines[0]) if flip0 else polylines[0]
        end = current[-1]
        for i in range(1, len(polylines)):
            forward = polylines[i]
            backward = _reversed_pts(polylines[i])
            d_forward = _dist(end, forward[0])
            d_back = _dist(end, backward[0])
            if d_back < d_forward:
                chosen = backward
                join = d_back
                flips.append(True)
            else:
                chosen = forward
                join = d_forward
                flips.append(False)
            if join > max_gap:
                max_gap = join
            gap += join
            end = chosen[-1]
        start = current[0]
        close_gap = _dist(end, start)
        if close_gap > max_gap:
            max_gap = close_gap
        gap += close_gap
        if best is None or gap < best[0]:
            best = (gap, flips, max_gap)
    flips = best[1]
    oriented = []
    for points, flip in zip(polylines, flips):
        oriented.append(_reversed_pts(points) if flip else list(points))
    return oriented, best[2]


def _strip_closed(points):
    if len(points) >= 2 and _dist(points[0], points[-1]) <= CLOSE_TOL_MM:
        return points[:-1]
    return points


def _segments(oriented, offsets):
    """(start, end, offset, edge index) for every straight run."""
    segments = []
    for edge_index, points in enumerate(oriented):
        cleaned = _strip_closed(points)
        for i in range(len(cleaned) - 1):
            if _dist(cleaned[i], cleaned[i + 1]) < MIN_SEG_MM:
                continue
            segments.append((
                cleaned[i], cleaned[i + 1], offsets[edge_index], edge_index,
            ))
    return segments


def _nearly_colinear(a0, a1, b0, b1):
    dax = a1[0] - a0[0]
    day = a1[1] - a0[1]
    dbx = b1[0] - b0[0]
    dby = b1[1] - b0[1]
    len_a = math.sqrt(dax * dax + day * day)
    len_b = math.sqrt(dbx * dbx + dby * dby)
    if len_a < 1e-12 or len_b < 1e-12:
        return False
    cross = dax * dby - day * dbx
    if abs(cross) > math.radians(COLINEAR_DEG) * len_a * len_b:
        return False
    return dax * dbx + day * dby > 0.0


def _merge_colinear(segments):
    """One straight run is one division, even if the curve had an extra point."""
    if not segments:
        return []
    merged = [segments[0]]
    for seg in segments[1:]:
        prev = merged[-1]
        same_edge = prev[3] == seg[3] and abs(prev[2] - seg[2]) <= 1e-6
        joined = _dist(prev[1], seg[0]) <= CLOSE_TOL_MM
        if same_edge and joined and _nearly_colinear(prev[0], prev[1], seg[0], seg[1]):
            merged[-1] = (prev[0], seg[1], prev[2], prev[3])
        else:
            merged.append(seg)
    return merged


def _outer_vertices(segments):
    vertices = []
    for i in range(len(segments)):
        prev = segments[i - 1]
        cur = segments[i]
        vertices.append(_outer_corner(prev[0], prev[1], cur[0], cur[1]))
    return vertices


def _s_of(origin, direction):
    ox = origin[0]
    oy = origin[1]
    dx, dy = direction

    def s_at(point):
        return (point[0] - ox) * dx + (point[1] - oy) * dy

    return s_at


def _at_s(origin, direction, distance):
    return (
        origin[0] + direction[0] * distance,
        origin[1] + direction[1] * distance,
        origin[2],
    )


def _rects_on_inner(v0, direction, length, normal, offset, m0, m1, width_mm):
    """Rectangles on the inner offset. Nothing is drawn in the corner.

    The span is the part of the inner offset that still faces this edge.
    Cuts are perpendicular to that offset. Corner wedges are left out.
    """
    if offset <= 0.0 or direction is None or normal is None:
        return [], None, None
    s_at = _s_of(v0, direction)
    s0 = s_at(m0)
    s1 = s_at(m1)
    if s1 < s0:
        s0, s1 = s1, s0
    lo = s0
    if lo < 0.0:
        lo = 0.0
    hi = s1
    if hi > length:
        hi = length
    span = hi - lo
    bays = []
    if span >= MIN_SEG_MM:
        count = bay_count(span, width_mm)
        for k in range(count):
            a = lo + span * k / float(count)
            b = lo + span * (k + 1) / float(count)
            outer_a = _at_s(v0, direction, a)
            outer_b = _at_s(v0, direction, b)
            inner_a = _shift(outer_a, normal, offset)
            inner_b = _shift(outer_b, normal, offset)
            bays.append([outer_a, outer_b, inner_b, inner_a])
    # Bays stop at the corner. The two edges run through it.
    outer_line = (v0, _at_s(v0, direction, length))
    inner_line = (m0, m1)
    return bays, inner_line, outer_line


def _classify_bays(per_edge):
    """Split each edge into start, end, and typical. One bay is a start only."""
    start = []
    end = []
    typical = []
    for edge_bays in per_edge:
        if not edge_bays:
            continue
        start.append(edge_bays[0])
        if len(edge_bays) >= 2:
            end.append(edge_bays[-1])
        if len(edge_bays) > 2:
            typical.extend(edge_bays[1:-1])
    return start, end, typical


def layout_inward_bays(polylines, offsets, widths):
    """Four polylines, four inward offsets, and four bay widths.

    Returns (start, end, typical, inner lines, outer lines, counts, max gap)
    or None. A bay is a list of plan points. An edge line is (start, end).
    counts has one integer per input edge. A kinked edge uses one width.
    """
    if len(polylines) != 4 or len(offsets) != 4 or len(widths) != 4:
        return None
    for points in polylines:
        if points is None or len(points) < 2:
            return None
    oriented, max_gap = _orient_polylines(polylines)
    segments = _merge_colinear(_segments(oriented, offsets))
    hit = [False, False, False, False]
    for seg in segments:
        hit[seg[3]] = True
    if not all(hit):
        return None
    vertices = _outer_vertices(segments)
    clockwise = _signed_area(vertices) < 0.0
    directions = []
    lengths = []
    normals = []
    for i in range(len(vertices)):
        nxt = vertices[(i + 1) % len(vertices)]
        direction, length = _unit2(
            nxt[0] - vertices[i][0], nxt[1] - vertices[i][1],
        )
        directions.append(direction)
        lengths.append(length)
        if direction is None:
            normals.append(None)
        else:
            normals.append(_inward_normal(direction, clockwise))
    miters = []
    count = len(vertices)
    for i in range(count):
        prev = i - 1
        miters.append(_inner_corner(
            vertices[i],
            directions[prev], normals[prev], segments[prev][2],
            directions[i], normals[i], segments[i][2],
        ))
    per_edge = [[], [], [], []]
    inner_lines = []
    outer_lines = []
    counts = [0, 0, 0, 0]
    for i in range(count):
        if directions[i] is None or lengths[i] < MIN_SEG_MM:
            continue
        v0 = vertices[i]
        m0 = miters[i]
        m1 = miters[(i + 1) % count]
        bay_polys, inner_line, outer_line = _rects_on_inner(
            v0, directions[i], lengths[i], normals[i], segments[i][2],
            m0, m1, widths[segments[i][3]],
        )
        edge_index = segments[i][3]
        counts[edge_index] += len(bay_polys)
        per_edge[edge_index].extend(bay_polys)
        if inner_line is not None and _dist(inner_line[0], inner_line[1]) >= MIN_SEG_MM:
            inner_lines.append(inner_line)
        if outer_line is not None and _dist(outer_line[0], outer_line[1]) >= MIN_SEG_MM:
            outer_lines.append(outer_line)
    start, end, typical = _classify_bays(per_edge)
    return start, end, typical, inner_lines, outer_lines, counts, max_gap


def _has_point(poly, point, tol):
    for item in poly:
        if _dist(item, point) <= tol:
            return True
    return False


def _self_check_inward_bays():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Square band, unequal offsets, a kink, and a reversed edge."""
    assert offset_mm(None) == 0.0
    assert offset_mm([]) == 0.0
    assert offset_mm(0) == 0.0
    assert offset_mm(0.0) == 0.0
    assert offset_mm(-5.0) == 0.0
    assert offset_mm(5000.0) == 5000.0
    assert resolve_length(0.0, WIDTH_MM) == WIDTH_MM
    assert resolve_length(-5.0, WIDTH_MM) == WIDTH_MM
    assert resolve_length(12.5, WIDTH_MM) == 12.5
    assert bay_count(10000.0, 3000.0) == 3
    assert bay_count(10000.0, 2500.0) == 4
    assert bay_count(900.0, 1000.0) == 1
    assert bay_count(2000.0, 1000.0) == 2
    assert bay_count(1999.999, 1000.0) == 1

    # Clockwise square, 1000 mm sides. Inward is to the right of travel.
    square = [
        [(0.0, 0.0, 0.0), (0.0, 1000.0, 0.0)],
        [(0.0, 1000.0, 0.0), (1000.0, 1000.0, 0.0)],
        [(1000.0, 1000.0, 0.0), (1000.0, 0.0, 0.0)],
        [(1000.0, 0.0, 0.0), (0.0, 0.0, 0.0)],
    ]
    even_width = [250.0, 250.0, 250.0, 250.0]
    start, end, typical, inner, outer, counts, gap = layout_inward_bays(
        square, [100.0, 100.0, 100.0, 100.0], even_width,
    )
    assert gap == 0.0
    # Inner run is 800 mm, so floor(800 / 250) is 3. Corners are not bays.
    assert counts == [3, 3, 3, 3]
    assert len(start) == 4
    assert len(end) == 4
    assert len(typical) == 4
    assert len(inner) == 4
    assert len(outer) == 4
    assert _dist(inner[0][0], (100.0, 100.0, 0.0)) < 1e-4
    assert _dist(inner[0][1], (100.0, 900.0, 0.0)) < 1e-4
    assert _dist(outer[0][0], (0.0, 0.0, 0.0)) < 1e-4
    assert _dist(outer[0][1], (0.0, 1000.0, 0.0)) < 1e-4
    assert not _has_point(start[0], (0.0, 0.0, 0.0), 1e-4)
    assert not _has_point(start[0], (0.0, 1000.0, 0.0), 1e-4)
    step = 800.0 / 3.0
    assert _has_point(start[0], (0.0, 100.0, 0.0), 1e-4)
    assert _has_point(start[0], (0.0, 100.0 + step, 0.0), 1e-4)
    assert _has_point(start[0], (100.0, 100.0 + step, 0.0), 1e-4)
    assert _has_point(start[0], (100.0, 100.0, 0.0), 1e-4)
    assert _has_point(typical[0], (0.0, 100.0 + step, 0.0), 1e-4)
    assert _has_point(typical[0], (0.0, 100.0 + 2.0 * step, 0.0), 1e-4)
    assert _has_point(end[0], (0.0, 100.0 + 2.0 * step, 0.0), 1e-4)
    assert _has_point(end[0], (0.0, 900.0, 0.0), 1e-4)
    rung = (start[0][3][0] - start[0][0][0], start[0][3][1] - start[0][0][1])
    assert abs(rung[1]) < 1e-4
    assert abs(rung[0] - 100.0) < 1e-4
    band = 0.0
    for bay in start + end + typical:
        band += _poly_area(bay)
    assert abs(band - 320000.0) < 0.1

    # Different offset on each edge. Bays stay perpendicular to that offset.
    start_u, _end_u, _typical_u, inner_u, _outer_u, counts_u, gap_u = layout_inward_bays(
        square, [100.0, 50.0, 100.0, 50.0], even_width,
    )
    assert gap_u == 0.0
    assert counts_u == [3, 3, 3, 3]
    assert _dist(inner_u[0][0], (100.0, 50.0, 0.0)) < 1e-4
    assert _dist(inner_u[0][1], (100.0, 950.0, 0.0)) < 1e-4
    assert not _has_point(start_u[0], (0.0, 0.0, 0.0), 1e-4)
    assert _has_point(start_u[0], (100.0, 50.0, 0.0), 1e-4)
    assert _has_point(start_u[0], (0.0, 50.0, 0.0), 1e-4)

    # Offset 0 leaves that edge alone.
    start_s, end_s, typical_s, inner_s, outer_s, counts_s, gap_s = layout_inward_bays(
        square, [100.0, 0.0, 100.0, 0.0], even_width,
    )
    assert gap_s == 0.0
    assert counts_s == [4, 0, 4, 0]
    assert len(inner_s) == 2
    assert len(outer_s) == 2
    assert len(start_s) == 2
    assert len(end_s) == 2
    assert len(typical_s) == 4
    assert _dist(outer_s[0][0], (0.0, 0.0, 0.0)) < 1e-4
    assert _dist(outer_s[0][1], (0.0, 1000.0, 0.0)) < 1e-4
    assert _dist(inner_s[0][0], (100.0, 0.0, 0.0)) < 1e-4
    assert _dist(inner_s[0][1], (100.0, 1000.0, 0.0)) < 1e-4

    # Edge 2 is drawn backwards. The loop is still the same square.
    flipped = [
        square[0],
        [square[1][1], square[1][0]],
        square[2],
        square[3],
    ]
    start_f, end_f, typical_f, _inner_f, _outer_f, counts_f, gap_f = layout_inward_bays(
        flipped, [100.0, 100.0, 100.0, 100.0], even_width,
    )
    assert gap_f == 0.0
    assert counts_f == [3, 3, 3, 3]
    assert abs(sum(_poly_area(bay) for bay in start_f + end_f + typical_f) - 320000.0) < 0.1

    # One input edge has a kink. That edge keeps two runs and one offset.
    kinked = [
        [(0.0, 0.0, 0.0), (5000.0, 0.0, 0.0)],
        [(5000.0, 0.0, 0.0), (5000.0, 3000.0, 0.0)],
        [(5000.0, 3000.0, 0.0), (0.0, 3000.0, 0.0)],
        [(0.0, 3000.0, 0.0), (-800.0, 1500.0, 0.0), (0.0, 0.0, 0.0)],
    ]
    start_k, end_k, typical_k, inner_k, outer_k, counts_k, gap_k = layout_inward_bays(
        kinked, [500.0, 400.0, 300.0, 200.0], [1000.0, 1000.0, 1000.0, 1000.0],
    )
    assert gap_k == 0.0
    assert len(inner_k) == 5
    assert len(outer_k) == 5
    assert len(start_k) + len(end_k) + len(typical_k) == sum(counts_k)
    assert counts_k[3] == 2
    for bay in start_k + end_k + typical_k:
        assert len(bay) == 4

    # Grasshopper list access arrives as a .NET list, not a Python list.
    # Dropping that wrapper used to clear every output.
    class _Pt(object):
        def __init__(self, x, y, z):
            self.X = x
            self.Y = y
            self.Z = z

    class _Crv(object):
        def __init__(self, a, b):
            self.PointAtStart = _Pt(a[0], a[1], a[2])
            self.PointAtEnd = _Pt(b[0], b[1], b[2])

    class _NetList(object):
        def __init__(self, items):
            self._items = list(items)
            self.Count = len(self._items)

        def __getitem__(self, index):
            return self._items[index]

    wrapped = [
        _NetList([_Crv((0.0, 0.0, 0.0), (0.0, 1000.0, 0.0))]),
        _NetList([_Crv((0.0, 1000.0, 0.0), (1000.0, 1000.0, 0.0))]),
        [_Crv((1000.0, 1000.0, 0.0), (1000.0, 0.0, 0.0))],
        _Crv((1000.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ]
    read = [_edge_points(item) for item in wrapped]
    start_w, end_w, typical_w, _inner_w, _outer_w, counts_w, gap_w = layout_inward_bays(
        read, [100.0, 100.0, 100.0, 100.0], even_width,
    )
    # Inner span is 800 mm. Each edge keeps its own bay width.
    # floor(800/400)=2, floor(800/250)=3, floor(800/800)=1, floor(800/200)=4.
    # One bay is a start only. Two bays are a start and an end.
    start_d, end_d, typical_d, _inner_d, _outer_d, counts_d, gap_d = layout_inward_bays(
        square, [100.0, 100.0, 100.0, 100.0], [400.0, 250.0, 800.0, 200.0],
    )
    assert gap_d == 0.0
    assert counts_d == [2, 3, 1, 4]
    assert len(start_d) == 4
    assert len(end_d) == 3
    assert len(typical_d) == 3
    assert gap_w == 0.0
    assert counts_w == [3, 3, 3, 3]
    assert len(start_w) == 4
    assert len(end_w) == 4
    assert len(typical_w) == 4


def _is_curve(value):
    return (
        value is not None
        and hasattr(value, "PointAtStart")
        and hasattr(value, "PointAtEnd")
    )


def _is_line(value):
    return type(value).__name__ == "Line"


def _is_polyline(value):
    return type(value).__name__ == "Polyline"


def _geo_from_guid(guid):
    """Rhino object id. scriptcontext exists in Grasshopper, not in the self-check."""
    try:
        import scriptcontext
    except ImportError:
        return None
    doc = scriptcontext.doc
    if doc is None:
        return None
    obj = doc.Objects.Find(guid)
    if obj is None:
        return None
    return obj.Geometry


def _unwrap_one(value):
    """GH goo, object reference, or Guid down to a curve, line, or polyline."""
    for _ in range(6):
        if value is None:
            return None
        if _is_curve(value) or _is_line(value) or _is_polyline(value):
            return value
        if type(value).__name__ == "Guid":
            return _geo_from_guid(value)
        if hasattr(value, "Value"):
            inner = value.Value
            if inner is None or inner is value:
                return value
            value = inner
            continue
        getter = getattr(value, "Geometry", None)
        if callable(getter):
            try:
                geo = getter()
            except (TypeError, AttributeError, ValueError):
                return value
            if geo is None or geo is value:
                return value
            value = geo
            continue
        return value
    return value


def _as_sequence(value):
    """Python list or a Grasshopper/.NET list. None when value is one object."""
    if isinstance(value, (list, tuple)):
        return list(value)
    if hasattr(value, "Count") and hasattr(value, "__getitem__"):
        try:
            count = int(value.Count)
        except (TypeError, ValueError):
            return None
        try:
            return [value[i] for i in range(count)]
        except (TypeError, AttributeError, ValueError, IndexError):
            return None
    return None


def _flatten_input(value):
    """One edge may arrive as an item, a list, or a tree."""
    if value is None or value == []:
        return []
    if hasattr(value, "Branches") and not _is_curve(value):
        items = []
        for branch in value.Branches:
            for item in branch:
                items.extend(_flatten_input(item))
        return items
    unwrapped = _unwrap_one(value)
    if _is_curve(unwrapped) or _is_line(unwrapped) or _is_polyline(unwrapped):
        return [unwrapped]
    seq = _as_sequence(value)
    if seq is None:
        seq = _as_sequence(unwrapped)
    if seq is not None:
        items = []
        for item in seq:
            items.extend(_flatten_input(item))
        return items
    if unwrapped is None:
        return []
    return [unwrapped]


def _coerce_curve(value):
    if _is_curve(value) or _is_line(value) or _is_polyline(value):
        return value
    try:
        import rhinoscriptsyntax as rs
    except ImportError:
        return None
    try:
        coerced = rs.coercecurve(value)
    except (TypeError, AttributeError, ValueError):
        return None
    return coerced


def _xyz(point):
    return (point.X, point.Y, point.Z)


def _polyline_points(curve):
    try:
        result = curve.TryGetPolyline()
    except (TypeError, AttributeError, ValueError):
        return None
    poly = None
    if isinstance(result, tuple) and len(result) >= 2 and result[0]:
        poly = result[1]
    if poly is None:
        return None
    try:
        count = int(poly.Count)
        if count < 2:
            return None
        return [_xyz(poly[i]) for i in range(count)]
    except (TypeError, AttributeError, ValueError, IndexError):
        return None


def _curve_points(curve):
    """Polyline vertices, or the two ends when the curve is a single line."""
    if curve is None:
        return None
    if _is_line(curve):
        return [_xyz(curve.From), _xyz(curve.To)]
    if _is_polyline(curve):
        try:
            count = int(curve.Count)
        except (TypeError, ValueError):
            return None
        if count < 2:
            return None
        return [_xyz(curve[i]) for i in range(count)]
    if not _is_curve(curve):
        curve = _coerce_curve(curve)
        if curve is None or not (_is_curve(curve) or _is_line(curve) or _is_polyline(curve)):
            return None
        if not _is_curve(curve):
            return _curve_points(curve)
    points = _polyline_points(curve)
    if points is not None and len(points) >= 2:
        return points
    try:
        pieces = list(curve.DuplicateSegments())
    except (TypeError, AttributeError, ValueError):
        pieces = []
    if len(pieces) >= 2:
        points = [_xyz(pieces[0].PointAtStart)]
        for piece in pieces:
            points.append(_xyz(piece.PointAtEnd))
        return points
    return [_xyz(curve.PointAtStart), _xyz(curve.PointAtEnd)]


def _edge_points(value):
    """Points of one edge, including a list or tree of curves on that input."""
    items = _flatten_input(value)
    points = []
    for item in items:
        part = _curve_points(item)
        if part is None or len(part) < 2:
            continue
        if not points:
            points.extend(part)
            continue
        if _dist(points[-1], part[0]) <= CLOSE_TOL_MM:
            points.extend(part[1:])
        elif _dist(points[-1], part[-1]) <= CLOSE_TOL_MM:
            flipped = _reversed_pts(part)
            points.extend(flipped[1:])
        else:
            points.extend(part)
    return points


def _closed_curve(points):
    pl = Rhino.Geometry.Polyline()
    for point in points:
        pl.Add(Rhino.Geometry.Point3d(point[0], point[1], point[2]))
    if pl.Count >= 3 and _dist(points[0], points[-1]) > DEDUPE_MM:
        pl.Add(Rhino.Geometry.Point3d(points[0][0], points[0][1], points[0][2]))
    return pl.ToPolylineCurve()


def _line_curve(a, b):
    return Rhino.Geometry.LineCurve(
        Rhino.Geometry.Point3d(a[0], a[1], a[2]),
        Rhino.Geometry.Point3d(b[0], b[1], b[2]),
    )


def _bay_curves(bay_pts):
    curves = []
    for points in bay_pts:
        curve = _closed_curve(points)
        if curve is not None:
            curves.append(curve)
    return curves


def _type_name(value):
    if value is None:
        return "empty"
    return type(value).__name__


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global WIDTH_MM, CORNER_MAX_MM, MIN_SEG_MM, CLOSE_TOL_MM, WARN_GAP_MM, DEDUPE_MM
    WIDTH_MM = WIDTH_MM * scale
    CORNER_MAX_MM = CORNER_MAX_MM * scale
    MIN_SEG_MM = MIN_SEG_MM * scale
    CLOSE_TOL_MM = CLOSE_TOL_MM * scale
    WARN_GAP_MM = WARN_GAP_MM * scale
    DEDUPE_MM = DEDUPE_MM * scale
    return scale


def _run_ghpython(
    crv1, crv2, crv3, crv4, off1, off2, off3, off4,
    width1, width2, width3, width4,
):
    _apply_document_mm_defaults()
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    raw = [crv1, crv2, crv3, crv4]
    polylines = []
    for index, value in enumerate(raw):
        points = _edge_points(value)
        if len(points) < 2:
            print(
                "crv{0} is {1}. Use Type Hint Curve and Access Item.".format(
                    index + 1, _type_name(value),
                )
            )
            return [], [], [], [], [], []
        polylines.append(points)
    offsets = [
        offset_mm(off1),
        offset_mm(off2),
        offset_mm(off3),
        offset_mm(off4),
    ]
    widths = [
        resolve_length(width1, WIDTH_MM),
        resolve_length(width2, WIDTH_MM),
        resolve_length(width3, WIDTH_MM),
        resolve_length(width4, WIDTH_MM),
    ]
    laid = layout_inward_bays(polylines, offsets, widths)
    if laid is None:
        print("Each of crv1..crv4 needs a curve with two ends, in clockwise order.")
        return [], [], [], [], [], []
    start_pts, end_pts, typical_pts, inner_pts, outer_pts, counts, max_gap = laid
    if max_gap > WARN_GAP_MM:
        print("Edges were extended to meet. Largest gap was {0:.0f} mm.".format(max_gap))
    start = _bay_curves(start_pts)
    end = _bay_curves(end_pts)
    typical = _bay_curves(typical_pts)
    inner = []
    for a, b in inner_pts:
        curve = _line_curve(a, b)
        if curve is not None:
            inner.append(curve)
    outer = []
    for a, b in outer_pts:
        curve = _line_curve(a, b)
        if curve is not None:
            outer.append(curve)
    if not start and not end and not typical:
        print("No bays. Check that the four curves form a closed loop.")
    return start, end, typical, inner, outer, counts


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _c1 = crv1  # noqa: F821
        _c2 = crv2  # noqa: F821
        _c3 = crv3  # noqa: F821
        _c4 = crv4  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        start = []
        end = []
        typical = []
        inner = []
        outer = []
        counts = []
    else:
        # A missing offset is 0, which does not offset that edge.
        try:
            _o1 = off1  # noqa: F821
        except NameError:
            _o1 = None
        try:
            _o2 = off2  # noqa: F821
        except NameError:
            _o2 = None
        try:
            _o3 = off3  # noqa: F821
        except NameError:
            _o3 = None
        try:
            _o4 = off4  # noqa: F821
        except NameError:
            _o4 = None
        try:
            _w1 = width1  # noqa: F821
        except NameError:
            _w1 = None
        try:
            _w2 = width2  # noqa: F821
        except NameError:
            _w2 = None
        try:
            _w3 = width3  # noqa: F821
        except NameError:
            _w3 = None
        try:
            _w4 = width4  # noqa: F821
        except NameError:
            _w4 = None
        start, end, typical, inner, outer, counts = _run_ghpython(
            _c1, _c2, _c3, _c4, _o1, _o2, _o3, _o4, _w1, _w2, _w3, _w4,
        )
elif __name__ == "__main__":
    _self_check_inward_bays()
    print("self-check passed")
