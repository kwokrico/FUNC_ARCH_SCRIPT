# -*- coding: utf-8 -*-
"""90 degree double-loaded carpark stalls inside a closed boundary curve.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

One single-loaded row sits against the boundary (backs to the wall, noses
inward) and follows each edge, including slants. The perimeter road
(road_width) is inside that row. Inside the road, columns and rows of parking
blocks are separated by drive aisles, with double-loaded bays in each block.
Aligns to the boundary long edge and to +90 deg, and keeps the angle with
more stalls.
angle_step is accepted so the component pin can stay; the grid is not rotated
off those two axes. Turning radius sets a minimum aisle width; road_width can
be wider.

Empty length wires use millimetre defaults scaled to the Rhino document.
Wired lengths and the boundary stay in document units. Defaults use *_MM names.

Inputs (rename in the component; Type Hint / Access):
  boundary        Curve / Item   - closed planar outline (required)
  entrances       Point / List   - gap centre on boundary (optional)
  columns         Point / List   - column centres to avoid (optional)
  stall_width     float / Item   - bay width along aisle (default STALL_WIDTH_MM)
  stall_depth     float / Item   - bay depth perpendicular to aisle (default STALL_DEPTH_MM)
  road_width      float / Item   - aisle width between facing rows (default ROAD_WIDTH_MM)
  turn_radius     float / Item   - design turning radius (default TURN_RADIUS_MM)
  column_radius   float / Item   - clearance around each column (default COLUMN_RADIUS_MM)
  entrance_width  float / Item   - opening width at each entrance (default road_width)
  setback         float / Item   - inset from boundary before packing (default SETBACK_MM)
  angle_step      float / Item   - unused; grid stays on the boundary axes
  module_cols     int / Item     - parking blocks across width (0 = auto, typical 3)
  module_rows     int / Item     - parking blocks across depth (0 = auto, typical 2)
  plane           Plane / Item   - working plane (default from boundary)

Outputs (rename in the component):
  stalls          - closed rectangular curves, one per bay (alias: out)
  aisles          - pack region, circulation, drive aisles
  boundary_open   - boundary polyline with entrance gaps
  count           - integer stall count
  angle_deg       - best aisle angle in degrees on the working plane
  report          - count, angle, and any warnings

If your first output is named out, the script sets out = stalls automatically.

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry as rg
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


STALL_WIDTH_MM = 2500.0
STALL_DEPTH_MM = 5000.0
ROAD_WIDTH_MM = 6000.0
TURN_RADIUS_MM = 6000.0
COLUMN_RADIUS_MM = 300.0
ENTRANCE_WIDTH_MM = 6000.0
SETBACK_MM = 3000.0
ANGLE_STEP_DEG = 5.0
TOL_MM = 0.01
POINT_ON_EDGE_TOL = 1e-9
# Boundary sample along the curve; large sites use a longer step (see _sample_boundary_uv).
SAMPLE_SPACING_MM = 100.0
# Packing and point-in-polygon use a decimated ring so cost stays O(angles * stalls * max_pack),
# not O(angles * stalls * boundary_sample_count).
MAX_PACK_VERTICES = 128
MAX_MODULE_COLS = 8
MAX_MODULE_ROWS = 6

_INPUT_NAMES = (
    "boundary, entrances, columns, stall_width, stall_depth, road_width, "
    "turn_radius, column_radius, entrance_width, setback, angle_step, "
    "module_cols, module_rows, plane"
)


def _empty(value):
    return value is None or value == []


def _positive_length(value, default_mm, name):
    if _empty(value):
        value = default_mm
    value = float(value)
    if value <= 0.0:
        raise ValueError("{0} must be > 0, got {1}".format(name, value))
    return value


def _non_negative_length(value, default_mm, name):
    if _empty(value):
        value = default_mm
    value = float(value)
    if value < 0.0:
        raise ValueError("{0} must be >= 0, got {1}".format(name, value))
    return value


def _is_guid(value):
    """True for System.Guid (referenced Rhino object in GhPython)."""
    try:
        import System
    except ImportError:
        return False
    return isinstance(value, System.Guid)


def _guid_empty(value):
    if not _is_guid(value):
        return False
    try:
        import System
        return value == System.Guid.Empty
    except Exception:
        return False


def _attr(value, name):
    try:
        return getattr(value, name, None)
    except Exception:
        return None


def _geometry_from_guid(guid):
    """Geometry for a referenced Rhino object id."""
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
    """Unwrap Grasshopper wrappers and document Guids to Rhino geometry."""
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
        if _guid_empty(value):
            return None
        geometry = _geometry_from_guid(value)
        if geometry is None:
            raise ValueError(
                "No geometry for this object id. "
                "Set boundary Type Hint to Curve / Item."
            )
        return geometry
    return value


def _as_curve(value, name):
    """Curve from geometry or a referenced Rhino object Guid."""
    if value is None or _guid_empty(value):
        return None
    if hasattr(value, "PointAt") and hasattr(value, "Domain"):
        return value
    coerced = _coerce_geometry(value)
    if coerced is None:
        return None
    if hasattr(coerced, "PointAt") and hasattr(coerced, "Domain"):
        return coerced
    if hasattr(coerced, "From") and hasattr(coerced, "To"):
        return rg.LineCurve(coerced.From, coerced.To)
    print("{0} must be a curve. Set Type Hint to Curve / Item.".format(name))
    return None


def _as_point(value):
    """Point3d from a point or a referenced Rhino object Guid."""
    if value is None or _guid_empty(value):
        return None
    if hasattr(value, "PointAt") and hasattr(value, "Domain"):
        return None
    if hasattr(value, "X") and hasattr(value, "Y") and hasattr(value, "Z"):
        return value
    coerced = _coerce_geometry(value)
    if coerced is None:
        return None
    if hasattr(coerced, "PointAt") and hasattr(coerced, "Domain"):
        return None
    if hasattr(coerced, "X") and hasattr(coerced, "Y") and hasattr(coerced, "Z"):
        return coerced
    return None


def _input_points(points):
    if _empty(points):
        return []
    if isinstance(points, (list, tuple)):
        out = []
        for p in points:
            if p is None:
                continue
            pt = _as_point(p)
            if pt is not None:
                out.append(pt)
        return out
    pt = _as_point(points)
    if pt is None:
        return []
    return [pt]


def _on_segment(px, py, ax, ay, bx, by):
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > POINT_ON_EDGE_TOL:
        return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    if dot < -POINT_ON_EDGE_TOL:
        return False
    length_sq = (bx - ax) * (bx - ax) + (by - ay) * (by - ay)
    if dot - length_sq > POINT_ON_EDGE_TOL:
        return False
    return True


def _ring_points(polygon):
    """Open ring vertex list (no repeated closing point)."""
    points = list(polygon)
    if len(points) >= 2 and points[0] == points[-1]:
        points = points[:-1]
    if len(points) < 3:
        raise ValueError("polygon needs at least 3 points")
    return points


def point_in_polygon(x, y, polygon):
    """True when (x, y) is inside the ring or on its boundary."""
    return _PolygonHitTest(polygon).contains(x, y)


class _PolygonHitTest(object):
    """Cached edge loop for many contains / distance queries."""

    def __init__(self, polygon):
        points = _ring_points(polygon)
        self.n = len(points)
        self.ax = []
        self.ay = []
        self.bx = []
        self.by = []
        for index in range(self.n):
            ax, ay = points[index]
            bx, by = points[(index + 1) % self.n]
            self.ax.append(float(ax))
            self.ay.append(float(ay))
            self.bx.append(float(bx))
            self.by.append(float(by))

    def contains(self, x, y):
        x = float(x)
        y = float(y)
        count = self.n
        for index in range(count):
            if _on_segment(
                x, y, self.ax[index], self.ay[index], self.bx[index], self.by[index]
            ):
                return True
        inside = False
        previous = count - 1
        for index in range(count):
            xi = self.ax[index]
            yi = self.ay[index]
            xj = self.ax[previous]
            yj = self.ay[previous]
            crosses = (yi > y) != (yj > y)
            if crosses:
                denom = yj - yi
                if denom != 0.0:
                    x_hit = (xj - xi) * (y - yi) / denom + xi
                    if x < x_hit:
                        inside = not inside
            previous = index
        return inside

    def min_distance(self, x, y):
        x = float(x)
        y = float(y)
        best = None
        for index in range(self.n):
            dist = _dist_point_segment(
                x, y, self.ax[index], self.ay[index], self.bx[index], self.by[index]
            )
            if best is None or dist < best:
                best = dist
        return best if best is not None else 0.0


def _decimate_closed_ring(polygon, max_vertices):
    """Uniform subsample of a closed ring for fast packing (shape preserved coarsely)."""
    points = _ring_points(polygon)
    count = len(points)
    cap = int(max_vertices)
    if cap < 3:
        cap = 3
    if count <= cap:
        return list(points)
    step = float(count) / float(cap)
    out = []
    index = 0.0
    while len(out) < cap:
        out.append(points[int(index) % count])
        index += step
    return out


def _sample_spacing_for_length(length, spacing, max_vertices):
    """Longer boundaries use a coarser sample so vertex count stays bounded."""
    length = float(length)
    spacing = max(float(spacing), TOL_MM)
    if length <= 0.0:
        return spacing
    cap = int(max_vertices)
    if cap < 3:
        cap = 3
    min_spacing = length / float(cap)
    if min_spacing > spacing:
        return min_spacing
    return spacing


def polygon_centroid(polygon):
    """Area-weighted centroid of a simple polygon. Falls back to average."""
    points = list(polygon)
    if len(points) >= 2 and points[0] == points[-1]:
        points = points[:-1]
    n = len(points)
    if n == 0:
        return 0.0, 0.0
    signed = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x0, y0 = float(points[i][0]), float(points[i][1])
        x1, y1 = float(points[(i + 1) % n][0]), float(points[(i + 1) % n][1])
        cross = x0 * y1 - x1 * y0
        signed += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(signed) < 1e-12:
        sx = 0.0
        sy = 0.0
        for x0, y0 in points:
            sx += float(x0)
            sy += float(y0)
        return sx / n, sy / n
    signed *= 0.5
    cx /= 6.0 * signed
    cy /= 6.0 * signed
    return cx, cy


def _rotate_about(x, y, origin_x, origin_y, cos_a, sin_a):
    dx = x - origin_x
    dy = y - origin_y
    rx = dx * cos_a - dy * sin_a
    ry = dx * sin_a + dy * cos_a
    return origin_x + rx, origin_y + ry


def _inverse_rotate_about(x, y, origin_x, origin_y, cos_a, sin_a):
    """Undo _rotate_about. cos_a/sin_a are the forward angle, not its negative."""
    dx = x - origin_x
    dy = y - origin_y
    rx = dx * cos_a - dy * sin_a
    ry = dx * sin_a + dy * cos_a
    return origin_x + rx, origin_y + ry


def min_aisle_90deg(stall_depth, stall_width, turn_radius):
    """Conservative minimum aisle width for 90 deg bays (document units)."""
    d = float(stall_depth)
    w = float(stall_width)
    r = float(turn_radius)
    if r <= 0.0:
        return w * 2.0
    inner = r - d
    outer = r + w * 0.5
    if inner <= 0.0:
        return max(2.0 * outer, w * 2.0)
    term = outer * outer - inner * inner
    if term <= 0.0:
        return w * 2.0
    aisle = 2.0 * math.sqrt(term) - 2.0 * r + w
    return max(aisle, w * 1.2)


def _dist_point_segment(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= 1e-18:
        ex = px - ax
        ey = py - ay
        return math.sqrt(ex * ex + ey * ey)
    t = ((px - ax) * dx + (py - ay) * dy) / length_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    qx = ax + t * dx
    qy = ay + t * dy
    ex = px - qx
    ey = py - qy
    return math.sqrt(ex * ex + ey * ey)


def min_distance_to_polygon(x, y, polygon):
    """Minimum distance from point to polygon edges."""
    return _PolygonHitTest(polygon).min_distance(x, y)


def _rect_corners(u0, v0, u1, v1):
    return (
        (u0, v0),
        (u1, v0),
        (u1, v1),
        (u0, v1),
    )


def rect_inside_polygon(u0, v0, u1, v1, hit_test):
    """All corners and centre must lie inside the polygon.

    A point within TOL_MM of the boundary counts as inside. A 90 deg rotation
    leaves an edge bay a fraction of a millimetre off the ring, and the raw
    cross-product test rejects that bay.
    """
    cu = (u0 + u1) * 0.5
    cv = (v0 + v1) * 0.5
    for x, y in _rect_corners(u0, v0, u1, v1) + ((cu, cv),):
        if hit_test.contains(x, y):
            continue
        if hit_test.min_distance(x, y) <= TOL_MM:
            continue
        return False
    return True


def rect_clear_perimeter(u0, v0, u1, v1, hit_test, min_clear):
    """Reject stalls too close to the boundary for edge turns."""
    if min_clear <= 0.0:
        return True
    for x, y in _rect_corners(u0, v0, u1, v1):
        if hit_test.min_distance(x, y) < min_clear:
            return False
    return True


def rect_hits_column(u0, v0, u1, v1, columns, column_radius):
    """True when a column clearance circle hits the stall rectangle."""
    if not columns or column_radius <= 0.0:
        return False
    ru0 = min(u0, u1)
    ru1 = max(u0, u1)
    rv0 = min(v0, v1)
    rv1 = max(v0, v1)
    r = float(column_radius)
    for cx, cy in columns:
        cx = float(cx)
        cy = float(cy)
        closest_u = cx
        if closest_u < ru0:
            closest_u = ru0
        elif closest_u > ru1:
            closest_u = ru1
        closest_v = cy
        if closest_v < rv0:
            closest_v = rv0
        elif closest_v > rv1:
            closest_v = rv1
        du = cx - closest_u
        dv = cy - closest_v
        if du * du + dv * dv <= r * r + 1e-9:
            return True
    return False


def _bbox(polygon):
    us = [float(p[0]) for p in polygon]
    vs = [float(p[1]) for p in polygon]
    return min(us), max(us), min(vs), max(vs)


def _site_span(polygon):
    min_u, max_u, min_v, max_v = _bbox(polygon)
    return max(max_u - min_u, max_v - min_v)


def _max_safe_inset(polygon):
    """Largest uniform inset that keeps a non-degenerate packing region."""
    min_u, max_u, min_v, max_v = _bbox(polygon)
    width = max_u - min_u
    height = max_v - min_v
    limit = min(width, height) * 0.45
    if limit <= 0.0:
        return 0.0
    return limit


def _mm_unit_warnings(boundary_uv, stall_w, stall_d, road_w):
    """Warn when boundary size and mm inputs look inconsistent. Never rescales."""
    span = _site_span(boundary_uv)
    lines = ["units: document units (empty wires use millimetre defaults)"]
    if span <= 0.0:
        return lines
    if max(stall_w, stall_d) > span:
        lines.append(
            "stall size exceeds site span ({0:.0f} mm); enlarge boundary".format(span)
        )
    # 70 m edge should be ~70000 mm, not 70
    if span < 20000.0 and max(stall_w, stall_d) >= 2000.0:
        lines.append(
            "site span {0:.0f} mm is tiny; a 70 m plate should be ~70000 mm wide".format(
                span
            )
        )
    if road_w < 2000.0:
        lines.append(
            "road_width {0:.0f} mm is very narrow; typical one-way aisle ~6000 mm".format(
                road_w
            )
        )
    return lines


def _principal_angle_deg(polygon):
    """Direction of the longest boundary edge (degrees, plane UV)."""
    points = _ring_points(polygon)
    best_len = 0.0
    angle = 0.0
    count = len(points)
    for index in range(count):
        x0, y0 = float(points[index][0]), float(points[index][1])
        x1, y1 = float(points[(index + 1) % count][0]), float(points[(index + 1) % count][1])
        dx = x1 - x0
        dy = y1 - y0
        length_sq = dx * dx + dy * dy
        if length_sq > best_len:
            best_len = length_sq
            angle = math.degrees(math.atan2(dy, dx))
    return angle


def _normalize_angle_deg(angle):
    """0 <= angle < 180."""
    angle = float(angle) % 180.0
    if angle < 0.0:
        angle += 180.0
    return angle


def _intervals_minus(span0, span1, cuts):
    """Closed span with cut intervals removed. Touching edges are kept."""
    gaps = [(float(span0), float(span1))]
    ordered = sorted(cuts, key=lambda item: item[0])
    for cut0, cut1 in ordered:
        nxt = []
        for gap0, gap1 in gaps:
            if cut1 <= gap0 + TOL_MM or cut0 >= gap1 - TOL_MM:
                nxt.append((gap0, gap1))
                continue
            if cut0 > gap0 + TOL_MM:
                nxt.append((gap0, cut0))
            if cut1 < gap1 - TOL_MM:
                nxt.append((cut1, gap1))
        gaps = nxt
    return gaps


def _width_slots(origin, limit, slot):
    """Non-overlapping [start, end] pieces of `slot` that fit in [origin, limit]."""
    slots = []
    cursor = float(origin)
    end = float(limit)
    slot = float(slot)
    if slot <= 0.0 or end <= cursor:
        return slots
    while cursor + slot <= end + TOL_MM:
        slots.append((cursor, cursor + slot))
        cursor += slot
    return slots


def _stall_in_entrance_gap(
    u0, v0, u1, v1, entrances, gap_width, outward, boundary_offset
):
    """True when this perimeter bay sits across an entrance opening."""
    if not entrances or gap_width <= 0.0:
        return False
    cu = (float(u0) + float(u1)) * 0.5
    cv = (float(v0) + float(v1)) * 0.5
    ox = float(outward[0])
    oy = float(outward[1])
    ax = -oy
    ay = ox
    half_along = abs((float(u1) - float(u0)) * ax + (float(v1) - float(v0)) * ay) * 0.5
    reach = float(boundary_offset) + max(abs(float(u1) - float(u0)), abs(float(v1) - float(v0)))
    half_gap = float(gap_width) * 0.5
    for entrance in entrances:
        vx = float(entrance[0]) - cu
        vy = float(entrance[1]) - cv
        outward_dist = vx * ox + vy * oy
        if outward_dist < -TOL_MM or outward_dist > reach + TOL_MM:
            continue
        along = abs(vx * ax + vy * ay)
        if along <= half_gap + half_along:
            return True
    return False


def _kept_rects(
    slots,
    origin_cross,
    depth,
    along_is_u,
    hit_test,
    columns,
    column_radius,
    entrances,
    gap_width,
    outward,
    boundary_offset,
    check_entrance,
):
    """Bays that sit inside the polygon, clear of columns, and off entrance gaps."""
    kept = []
    far = float(origin_cross) + float(depth)
    near = float(origin_cross)
    for slot0, slot1 in slots:
        if along_is_u:
            u0, v0, u1, v1 = slot0, near, slot1, far
        else:
            u0, v0, u1, v1 = near, slot0, far, slot1
        if not rect_inside_polygon(u0, v0, u1, v1, hit_test):
            continue
        if rect_hits_column(u0, v0, u1, v1, columns, column_radius):
            continue
        if check_entrance and _stall_in_entrance_gap(
            u0, v0, u1, v1, entrances, gap_width, outward, boundary_offset
        ):
            continue
        kept.append((u0, v0, u1, v1))
    return kept


def _span_along(rects, along_is_u):
    """Min and max of the aisle-parallel axis over kept bays."""
    values = []
    for u0, v0, u1, v1 in rects:
        if along_is_u:
            values.append(u0)
            values.append(u1)
        else:
            values.append(v0)
            values.append(v1)
    return min(values), max(values)


def _pack_bays(
    u0,
    v0,
    u1,
    v1,
    stall_width,
    stall_depth,
    aisle,
    depth_is_v,
    road_low,
    road_high,
    hit_test,
    columns,
    column_radius,
):
    """Double-loaded bands, then one single-loaded row facing a drive aisle.

    depth_is_v True: aisle runs along U. depth_is_v False: aisle runs along V.
    road_low / road_high mark cell edges that open onto a drive aisle.
    """
    if depth_is_v:
        slots = _width_slots(u0, u1, stall_width)
        cross0 = float(v0)
        cross1 = float(v1)
    else:
        slots = _width_slots(v0, v1, stall_width)
        cross0 = float(u0)
        cross1 = float(u1)
    stalls = []
    aisles = []
    if not slots:
        return stalls, aisles
    pitch = float(stall_depth) * 2.0 + float(aisle)
    cross = cross0
    while cross + pitch <= cross1 + TOL_MM:
        south = _kept_rects(
            slots, cross, stall_depth, depth_is_v,
            hit_test, columns, column_radius,
            None, 0.0, (0.0, 0.0), 0.0, False,
        )
        north_at = cross + float(stall_depth) + float(aisle)
        north = _kept_rects(
            slots, north_at, stall_depth, depth_is_v,
            hit_test, columns, column_radius,
            None, 0.0, (0.0, 0.0), 0.0, False,
        )
        band = south + north
        if band:
            stalls.extend(band)
            span0, span1 = _span_along(band, depth_is_v)
            aisle_near = cross + float(stall_depth)
            aisle_far = aisle_near + float(aisle)
            if depth_is_v:
                aisles.append((span0, aisle_near, span1, aisle_far))
            else:
                aisles.append((aisle_near, span0, aisle_far, span1))
        cross += pitch
    if cross + float(stall_depth) <= cross1 + TOL_MM:
        pitched = cross > cross0 + TOL_MM
        row_at = None
        if road_high and (pitched or not road_low):
            candidate = cross1 - float(stall_depth)
            if candidate >= cross - TOL_MM:
                row_at = candidate
        elif road_low and not pitched:
            row_at = cross
        if row_at is not None:
            stalls.extend(
                _kept_rects(
                    slots, row_at, stall_depth, depth_is_v,
                    hit_test, columns, column_radius,
                    None, 0.0, (0.0, 0.0), 0.0, False,
                )
            )
    return stalls, aisles


def _pack_cell(
    u0, v0, u1, v1,
    stall_width, stall_depth, aisle,
    road_u_low, road_u_high, road_v_low, road_v_high,
    hit_test, columns, column_radius,
):
    """Fill one module. Aisle direction is whichever fits more bays.

    A tie keeps the aisle parallel to the cell's long side.
    """
    along_v = _pack_bays(
        u0, v0, u1, v1,
        stall_width, stall_depth, aisle,
        True, road_v_low, road_v_high,
        hit_test, columns, column_radius,
    )
    along_u = _pack_bays(
        u0, v0, u1, v1,
        stall_width, stall_depth, aisle,
        False, road_u_low, road_u_high,
        hit_test, columns, column_radius,
    )
    if len(along_u[0]) > len(along_v[0]):
        return along_u
    if len(along_v[0]) > len(along_u[0]):
        return along_v
    if (float(v1) - float(v0)) >= (float(u1) - float(u0)):
        return along_u
    return along_v


def _no_sides():
    return {"left": False, "right": False, "bottom": False, "top": False}


def _core_box(min_u, max_u, min_v, max_v, sides, stall_depth, road_width):
    """Module field inside the wall bays and the perimeter road."""
    def pad(enabled):
        if not enabled:
            return 0.0
        return float(stall_depth) + float(road_width)

    u0 = float(min_u) + pad(sides["left"])
    u1 = float(max_u) - pad(sides["right"])
    v0 = float(min_v) + pad(sides["bottom"])
    v1 = float(max_v) - pad(sides["top"])
    return u0, v0, u1, v1


def _stall_inner_face(min_u, max_u, min_v, max_v, sides, stall_depth):
    """Rectangle just inside the wall bays. Includes the perimeter road."""
    u0 = float(min_u) + (float(stall_depth) if sides["left"] else 0.0)
    u1 = float(max_u) - (float(stall_depth) if sides["right"] else 0.0)
    v0 = float(min_v) + (float(stall_depth) if sides["bottom"] else 0.0)
    v1 = float(max_v) - (float(stall_depth) if sides["top"] else 0.0)
    return u0, v0, u1, v1


def _cell_size(width, height, aisle, ncol, nrow):
    """Module cell size after inter-module roads, or None if the roads do not fit."""
    vert = (int(ncol) - 1) * float(aisle)
    horiz = (int(nrow) - 1) * float(aisle)
    if float(width) <= vert + TOL_MM or float(height) <= horiz + TOL_MM:
        return None
    cell_w = (float(width) - vert) / float(ncol)
    cell_h = (float(height) - horiz) / float(nrow)
    if cell_w <= TOL_MM or cell_h <= TOL_MM:
        return None
    return cell_w, cell_h


def _cell_fits_double(cell_w, cell_h, stall_width, stall_depth, aisle):
    """True when a double-loaded band fits with the aisle along either axis."""
    pitch = float(stall_depth) * 2.0 + float(aisle)
    along_v = cell_w + TOL_MM >= float(stall_width) and cell_h + TOL_MM >= pitch
    along_u = cell_h + TOL_MM >= float(stall_width) and cell_w + TOL_MM >= pitch
    return along_v or along_u


def _cell_holds_bay(cell_w, cell_h, stall_width, stall_depth):
    """True when at least one bay rectangle fits in the cell."""
    wide = (
        cell_w + TOL_MM >= float(stall_width)
        and cell_h + TOL_MM >= float(stall_depth)
    )
    tall = (
        cell_h + TOL_MM >= float(stall_width)
        and cell_w + TOL_MM >= float(stall_depth)
    )
    return wide or tall


def _clamp_modules(ncol, nrow):
    ncol = int(ncol)
    nrow = int(nrow)
    if ncol < 1:
        ncol = 1
    if nrow < 1:
        nrow = 1
    if ncol > MAX_MODULE_COLS:
        ncol = MAX_MODULE_COLS
    if nrow > MAX_MODULE_ROWS:
        nrow = MAX_MODULE_ROWS
    return ncol, nrow


def _fit_module_grid(width, height, stall_width, stall_depth, aisle, ncol, nrow):
    """Drop columns or rows until a cell can hold one double-loaded band."""
    ncol, nrow = _clamp_modules(ncol, nrow)
    while True:
        size = _cell_size(width, height, aisle, ncol, nrow)
        if size is not None and _cell_fits_double(
            size[0], size[1], stall_width, stall_depth, aisle
        ):
            return ncol, nrow
        if ncol > 1 and ncol >= nrow:
            ncol -= 1
        elif nrow > 1:
            nrow -= 1
        elif ncol > 1:
            ncol -= 1
        else:
            return 1, 1


def _choose_perimeter_sides(
    min_u, max_u, min_v, max_v,
    stall_width, stall_depth, aisle, ncol, nrow,
):
    """Add a perimeter bay row on each side that still leaves a module bay."""
    width = float(max_u) - float(min_u)
    height = float(max_v) - float(min_v)
    sides = _no_sides()
    if height >= width:
        order = ("bottom", "top", "left", "right")
    else:
        order = ("left", "right", "bottom", "top")
    for name in order:
        trial = {
            "left": sides["left"],
            "right": sides["right"],
            "bottom": sides["bottom"],
            "top": sides["top"],
        }
        trial[name] = True
        u0, v0, u1, v1 = _core_box(
            min_u, max_u, min_v, max_v, trial, stall_depth, aisle
        )
        core_w = u1 - u0
        core_h = v1 - v0
        if core_w <= TOL_MM or core_h <= TOL_MM:
            continue
        fit_c, fit_r = _fit_module_grid(
            core_w, core_h, stall_width, stall_depth, aisle, ncol, nrow
        )
        size = _cell_size(core_w, core_h, aisle, fit_c, fit_r)
        if size is None:
            continue
        if _cell_holds_bay(size[0], size[1], stall_width, stall_depth):
            sides = trial
    return sides


def _perimeter_stalls(
    min_u, min_v, max_u, max_v,
    sides, stall_width, stall_depth,
    vert_roads, horiz_roads,
    hit_test, columns, column_radius,
    entrances, entrance_width, boundary_offset,
):
    """Wall bays: backs on the boundary, noses toward the inner road.

    Corners belong to the long sides. Module aisles do not cut this row.
    """
    stalls = []

    def add_run(slots, cross, along_is_u, outward):
        stalls.extend(
            _kept_rects(
                slots, cross, stall_depth, along_is_u,
                hit_test, columns, column_radius,
                entrances, entrance_width, outward, boundary_offset,
                True,
            )
        )

    if sides["bottom"]:
        for seg0, seg1 in _intervals_minus(min_u, max_u, vert_roads):
            add_run(
                _width_slots(seg0, seg1, stall_width),
                min_v, True, (0.0, -1.0),
            )
    if sides["top"]:
        for seg0, seg1 in _intervals_minus(min_u, max_u, vert_roads):
            add_run(
                _width_slots(seg0, seg1, stall_width),
                max_v - float(stall_depth), True, (0.0, 1.0),
            )
    v0 = float(min_v) + (float(stall_depth) if sides["bottom"] else 0.0)
    v1 = float(max_v) - (float(stall_depth) if sides["top"] else 0.0)
    if sides["left"] and v1 > v0 + TOL_MM:
        for seg0, seg1 in _intervals_minus(v0, v1, horiz_roads):
            add_run(
                _width_slots(seg0, seg1, stall_width),
                min_u, False, (-1.0, 0.0),
            )
    if sides["right"] and v1 > v0 + TOL_MM:
        for seg0, seg1 in _intervals_minus(v0, v1, horiz_roads):
            add_run(
                _width_slots(seg0, seg1, stall_width),
                max_u - float(stall_depth), False, (1.0, 0.0),
            )
    return stalls


def _signed_area(points):
    """Shoelace area. Positive when the ring is counter-clockwise."""
    total = 0.0
    count = len(points)
    for index in range(count):
        x0, y0 = float(points[index][0]), float(points[index][1])
        x1, y1 = float(points[(index + 1) % count][0]), float(points[(index + 1) % count][1])
        total += x0 * y1 - x1 * y0
    return total * 0.5


def _turn_deg(prev_pt, point, next_pt):
    """Absolute turn at point, in degrees. None when a leg has no length."""
    ax = float(point[0]) - float(prev_pt[0])
    ay = float(point[1]) - float(prev_pt[1])
    bx = float(next_pt[0]) - float(point[0])
    by = float(next_pt[1]) - float(point[1])
    la = math.sqrt(ax * ax + ay * ay)
    lb = math.sqrt(bx * bx + by * by)
    if la <= TOL_MM or lb <= TOL_MM:
        return None
    cross = ax * by - ay * bx
    dot = ax * bx + ay * by
    return abs(math.degrees(math.atan2(cross, dot)))


def _merge_colinear_ring(polygon, max_turn_deg=5.0):
    """Drop vertices that sit on a straight run. Corners stay."""
    original = [(float(p[0]), float(p[1])) for p in _ring_points(polygon)]
    points = list(original)
    guard = 0
    limit = len(points) + 2
    while len(points) > 3 and guard < limit:
        guard += 1
        count = len(points)
        drop_at = None
        for index in range(count):
            turn = _turn_deg(
                points[(index - 1) % count],
                points[index],
                points[(index + 1) % count],
            )
            if turn is None or turn <= float(max_turn_deg):
                drop_at = index
                break
        if drop_at is None:
            break
        del points[drop_at]
    if len(points) < 3:
        return original
    return points


def _is_axis_aligned_rect(polygon):
    """True for a 4-corner rectangle whose edges are parallel to U and V."""
    points = _ring_points(polygon)
    if len(points) != 4:
        return False
    for index in range(4):
        x0, y0 = float(points[index][0]), float(points[index][1])
        x1, y1 = float(points[(index + 1) % 4][0]), float(points[(index + 1) % 4][1])
        du = abs(x1 - x0)
        dv = abs(y1 - y0)
        if du <= TOL_MM and dv <= TOL_MM:
            return False
        if du > TOL_MM and dv > TOL_MM:
            return False
    return True


def _intersect_lines(px, py, dx, dy, qx, qy, ex, ey):
    """Intersection of p + t*d and q + s*e, or None when the lines are parallel."""
    det = dx * ey - dy * ex
    if abs(det) < 1e-9:
        return None
    t = ((qx - px) * ey - (qy - py) * ex) / det
    return px + t * dx, py + t * dy


def _offset_ring(polygon, distance):
    """Inward parallel offset. None when a corner falls outside the ring."""
    points = [(float(p[0]), float(p[1])) for p in _ring_points(polygon)]
    count = len(points)
    if count < 3 or float(distance) <= 0.0:
        return None
    ccw = _signed_area(points) > 0.0
    origins = []
    tangents = []
    for index in range(count):
        x0, y0 = points[index]
        x1, y1 = points[(index + 1) % count]
        dx = x1 - x0
        dy = y1 - y0
        length = math.sqrt(dx * dx + dy * dy)
        if length <= TOL_MM:
            return None
        tx = dx / length
        ty = dy / length
        if ccw:
            nx, ny = -ty, tx
        else:
            nx, ny = ty, -tx
        dist = float(distance)
        origins.append((x0 + nx * dist, y0 + ny * dist))
        tangents.append((tx, ty))
    offset = []
    hit = _PolygonHitTest(points)
    for index in range(count):
        prev = (index - 1) % count
        point = _intersect_lines(
            origins[index][0], origins[index][1],
            tangents[index][0], tangents[index][1],
            origins[prev][0], origins[prev][1],
            tangents[prev][0], tangents[prev][1],
        )
        if point is None:
            point = origins[index]
        if not hit.contains(point[0], point[1]):
            if hit.min_distance(point[0], point[1]) > 1.0:
                return None
        offset.append(point)
    if _signed_area(offset) * _signed_area(points) <= 0.0:
        return None
    if abs(_signed_area(offset)) >= abs(_signed_area(points)) - 1.0:
        return None
    return offset


def _point_near_ring(hit_test, x, y, tol):
    if hit_test.contains(x, y):
        return True
    return hit_test.min_distance(x, y) <= float(tol)


def _quad_hits_column(quad, columns, column_radius):
    """True when a column clearance circle hits a convex stall quad."""
    if not columns or column_radius <= 0.0:
        return False
    radius = float(column_radius)
    count = len(quad)
    for cx, cy in columns:
        cx = float(cx)
        cy = float(cy)
        inside = True
        sign = 0.0
        for index in range(count):
            x0, y0 = float(quad[index][0]), float(quad[index][1])
            x1, y1 = float(quad[(index + 1) % count][0]), float(quad[(index + 1) % count][1])
            cross = (x1 - x0) * (cy - y0) - (y1 - y0) * (cx - x0)
            if abs(cross) <= 1e-6:
                continue
            if sign == 0.0:
                sign = cross
            elif cross * sign < 0.0:
                inside = False
                break
        if inside:
            return True
        for index in range(count):
            x0, y0 = float(quad[index][0]), float(quad[index][1])
            x1, y1 = float(quad[(index + 1) % count][0]), float(quad[(index + 1) % count][1])
            if _dist_point_segment(cx, cy, x0, y0, x1, y1) <= radius + 1e-6:
                return True
    return False


def _entrance_blocks_edge_stall(
    ax, ay, tx, ty, nx, ny, s0, s1, depth,
    entrances, gap_width, boundary_offset,
):
    """True when this wall bay sits across an entrance on the same edge."""
    if not entrances or gap_width <= 0.0:
        return False
    smid = (float(s0) + float(s1)) * 0.5
    half_stall = abs(float(s1) - float(s0)) * 0.5
    cx = float(ax) + float(tx) * smid + float(nx) * float(depth) * 0.5
    cy = float(ay) + float(ty) * smid + float(ny) * float(depth) * 0.5
    reach = float(boundary_offset) + max(abs(float(s1) - float(s0)), float(depth))
    half_gap = float(gap_width) * 0.5
    for entrance in entrances:
        vx = float(entrance[0]) - cx
        vy = float(entrance[1]) - cy
        outward = vx * (-float(nx)) + vy * (-float(ny))
        if outward < -TOL_MM or outward > reach + TOL_MM:
            continue
        along = abs(vx * float(tx) + vy * float(ty))
        if along <= half_gap + half_stall:
            return True
    return False


def _clip_polygon(subject, clip):
    """Sutherland-Hodgman clip. The clip ring is treated as counter-clockwise."""
    if not subject or not clip:
        return []
    ring = [(float(p[0]), float(p[1])) for p in _ring_points(clip)]
    if _signed_area(ring) < 0.0:
        ring.reverse()
    output = [(float(p[0]), float(p[1])) for p in subject]
    count = len(ring)
    for index in range(count):
        if len(output) < 3:
            return []
        ax, ay = ring[index]
        bx, by = ring[(index + 1) % count]
        incoming = output
        output = []
        sx, sy = incoming[-1]
        for ex, ey in incoming:
            def _inside(px, py):
                cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                return cross >= -0.01

            start_in = _inside(sx, sy)
            end_in = _inside(ex, ey)
            if end_in:
                if not start_in:
                    hit = _intersect_lines(sx, sy, ex - sx, ey - sy, ax, ay, bx - ax, by - ay)
                    if hit is not None:
                        output.append(hit)
                output.append((ex, ey))
            elif start_in:
                hit = _intersect_lines(sx, sy, ex - sx, ey - sy, ax, ay, bx - ax, by - ay)
                if hit is not None:
                    output.append(hit)
            sx, sy = ex, ey
    return output


def _rect_quad(u0, v0, u1, v1):
    return [
        (float(u0), float(v0)),
        (float(u1), float(v0)),
        (float(u1), float(v1)),
        (float(u0), float(v1)),
    ]


def _layout_edged_plate(
    ring,
    columns_rot,
    entrances_rot,
    entrance_width,
    boundary_offset,
    stall_width,
    stall_depth,
    effective_aisle,
    column_radius,
    ncol,
    nrow,
):
    """Wall bays and a perimeter road on every edge, then the module grid inside.

    Returns None when the inward offset collapses, so the caller can keep the
    rectangular plate layout.
    """
    points = [(float(p[0]), float(p[1])) for p in _ring_points(ring)]
    depth = float(stall_depth)
    road = float(effective_aisle)
    nose = _offset_ring(points, depth)
    core = _offset_ring(points, depth + road)
    if nose is None or core is None:
        return None
    hit = _PolygonHitTest(points)
    ccw = _signed_area(points) > 0.0
    stalls = []
    aisles = []
    count = len(points)
    for index in range(count):
        x0, y0 = points[index]
        x1, y1 = points[(index + 1) % count]
        dx = x1 - x0
        dy = y1 - y0
        length = math.sqrt(dx * dx + dy * dy)
        if length <= TOL_MM:
            continue
        tx = dx / length
        ty = dy / length
        if ccw:
            nx, ny = -ty, tx
        else:
            nx, ny = ty, -tx
        t0 = (nose[index][0] - x0) * tx + (nose[index][1] - y0) * ty
        t1 = (nose[(index + 1) % count][0] - x0) * tx + (nose[(index + 1) % count][1] - y0) * ty
        if t1 < t0:
            t0, t1 = t1, t0
        if t0 < 0.0:
            t0 = 0.0
        if t1 > length:
            t1 = length
        road_quad = [
            nose[index],
            nose[(index + 1) % count],
            core[(index + 1) % count],
            core[index],
        ]
        if abs(_signed_area(road_quad)) > 1.0:
            inside_road = True
            for px, py in road_quad:
                if not _point_near_ring(hit, px, py, 1.0):
                    inside_road = False
                    break
            if inside_road:
                aisles.append(road_quad)
        for s0, s1 in _width_slots(t0, t1, stall_width):
            quad = [
                (x0 + tx * s0, y0 + ty * s0),
                (x0 + tx * s1, y0 + ty * s1),
                (x0 + tx * s1 + nx * depth, y0 + ty * s1 + ny * depth),
                (x0 + tx * s0 + nx * depth, y0 + ty * s0 + ny * depth),
            ]
            if not all(_point_near_ring(hit, px, py, 1.0) for px, py in quad):
                continue
            if _quad_hits_column(quad, columns_rot, column_radius):
                continue
            if _entrance_blocks_edge_stall(
                x0, y0, tx, ty, nx, ny, s0, s1, depth,
                entrances_rot, entrance_width, boundary_offset,
            ):
                continue
            stalls.append(quad)

    core_u0, core_u1, core_v0, core_v1 = _bbox(core)
    core_w = core_u1 - core_u0
    core_h = core_v1 - core_v0
    ncol, nrow = _fit_module_grid(
        core_w, core_h, stall_width, stall_depth, road, ncol, nrow
    )
    size = _cell_size(core_w, core_h, road, ncol, nrow)
    if size is None:
        return stalls, aisles, 1, 1
    cell_w, cell_h = size
    core_hit = _PolygonHitTest(core)
    col_spans = []
    u_cursor = core_u0
    for col_index in range(ncol):
        col_spans.append((u_cursor, u_cursor + cell_w))
        u_cursor = u_cursor + cell_w
        if col_index < ncol - 1:
            road0 = u_cursor
            road1 = u_cursor + road
            clipped = _clip_polygon(_rect_quad(road0, core_v0, road1, core_v1), core)
            if len(clipped) >= 3 and abs(_signed_area(clipped)) > 1.0:
                aisles.append(clipped)
            u_cursor = road1
    row_spans = []
    v_cursor = core_v0
    for row_index in range(nrow):
        row_spans.append((v_cursor, v_cursor + cell_h))
        v_cursor = v_cursor + cell_h
        if row_index < nrow - 1:
            road0 = v_cursor
            road1 = v_cursor + road
            clipped = _clip_polygon(_rect_quad(core_u0, road0, core_u1, road1), core)
            if len(clipped) >= 3 and abs(_signed_area(clipped)) > 1.0:
                aisles.append(clipped)
            v_cursor = road1

    for cu0, cu1 in col_spans:
        for rv0, rv1 in row_spans:
            cell_stalls, cell_aisles = _pack_cell(
                cu0, rv0, cu1, rv1,
                stall_width, stall_depth, effective_aisle,
                True, True, True, True,
                core_hit, columns_rot, column_radius,
            )
            for rect in cell_stalls:
                stalls.append(_rect_quad(rect[0], rect[1], rect[2], rect[3]))
            for rect in cell_aisles:
                clipped = _clip_polygon(
                    _rect_quad(rect[0], rect[1], rect[2], rect[3]), core
                )
                if len(clipped) >= 3 and abs(_signed_area(clipped)) > 1.0:
                    aisles.append(clipped)
    return stalls, aisles, ncol, nrow


def layout_plate_rotated(
    polygon_rot,
    columns_rot,
    entrances_rot,
    entrance_width,
    boundary_offset,
    stall_width,
    stall_depth,
    effective_aisle,
    column_radius,
    ncol,
    nrow,
):
    """Wall bay rows, perimeter road, then a tiled module grid.

    A rectangle keeps axis-aligned rows. Any other outline puts the wall row
    on each edge, noses inward, with the module grid inside that road.
    """
    ring = _merge_colinear_ring(polygon_rot)
    if not _is_axis_aligned_rect(ring):
        edged = _layout_edged_plate(
            ring,
            columns_rot,
            entrances_rot,
            entrance_width,
            boundary_offset,
            stall_width,
            stall_depth,
            effective_aisle,
            column_radius,
            ncol,
            nrow,
        )
        if edged is not None:
            return edged

    min_u, max_u, min_v, max_v = _bbox(polygon_rot)
    width = max_u - min_u
    height = max_v - min_v
    ncol, nrow = _clamp_modules(ncol, nrow)
    if width <= 0.0 or height <= 0.0:
        return [], [], ncol, nrow

    sides = _choose_perimeter_sides(
        min_u, max_u, min_v, max_v,
        stall_width, stall_depth, effective_aisle, ncol, nrow,
    )
    core_u0, core_v0, core_u1, core_v1 = _core_box(
        min_u, max_u, min_v, max_v, sides, stall_depth, effective_aisle
    )
    core_w = core_u1 - core_u0
    core_h = core_v1 - core_v0
    if core_w <= TOL_MM or core_h <= TOL_MM:
        sides = _no_sides()
        core_u0, core_v0, core_u1, core_v1 = min_u, min_v, max_u, max_v
        core_w = width
        core_h = height
    ncol, nrow = _fit_module_grid(
        core_w, core_h, stall_width, stall_depth, effective_aisle, ncol, nrow
    )
    size = _cell_size(core_w, core_h, effective_aisle, ncol, nrow)
    if size is None:
        ncol, nrow = 1, 1
        size = _cell_size(core_w, core_h, effective_aisle, ncol, nrow)
    if size is None:
        return [], [], 1, 1
    cell_w, cell_h = size

    face_u0, face_v0, face_u1, face_v1 = _stall_inner_face(
        min_u, max_u, min_v, max_v, sides, stall_depth
    )
    stalls = []
    aisles = []
    hit_test = _PolygonHitTest(polygon_rot)
    road = float(effective_aisle)
    depth = float(stall_depth)
    if sides["bottom"]:
        aisles.append((face_u0, min_v + depth, face_u1, min_v + depth + road))
    if sides["top"]:
        aisles.append((face_u0, max_v - depth - road, face_u1, max_v - depth))
    if sides["left"]:
        aisles.append((min_u + depth, face_v0, min_u + depth + road, face_v1))
    if sides["right"]:
        aisles.append((max_u - depth - road, face_v0, max_u - depth, face_v1))

    col_spans = []
    u_cursor = core_u0
    for col_index in range(ncol):
        col_spans.append((u_cursor, u_cursor + cell_w))
        u_cursor = u_cursor + cell_w
        if col_index < ncol - 1:
            road0 = u_cursor
            road1 = u_cursor + road
            aisles.append((road0, face_v0, road1, face_v1))
            u_cursor = road1
    row_spans = []
    v_cursor = core_v0
    for row_index in range(nrow):
        row_spans.append((v_cursor, v_cursor + cell_h))
        v_cursor = v_cursor + cell_h
        if row_index < nrow - 1:
            road0 = v_cursor
            road1 = v_cursor + road
            aisles.append((face_u0, road0, face_u1, road1))
            v_cursor = road1

    for col_index in range(ncol):
        cu0, cu1 = col_spans[col_index]
        road_u_low = col_index > 0 or sides["left"]
        road_u_high = col_index < ncol - 1 or sides["right"]
        for row_index in range(nrow):
            rv0, rv1 = row_spans[row_index]
            road_v_low = row_index > 0 or sides["bottom"]
            road_v_high = row_index < nrow - 1 or sides["top"]
            cell_stalls, cell_aisles = _pack_cell(
                cu0, rv0, cu1, rv1,
                stall_width, stall_depth, effective_aisle,
                road_u_low, road_u_high, road_v_low, road_v_high,
                hit_test, columns_rot, column_radius,
            )
            stalls.extend(cell_stalls)
            aisles.extend(cell_aisles)

    stalls.extend(
        _perimeter_stalls(
            min_u, min_v, max_u, max_v,
            sides, stall_width, stall_depth,
            [], [],
            hit_test, columns_rot, column_radius,
            entrances_rot, entrance_width, boundary_offset,
        )
    )
    stall_quads = [_rect_quad(u0, v0, u1, v1) for u0, v0, u1, v1 in stalls]
    aisle_quads = [_rect_quad(u0, v0, u1, v1) for u0, v0, u1, v1 in aisles]
    return stall_quads, aisle_quads, ncol, nrow


def _suggested_module_grid(polygon):
    """Typical basement plate: three blocks x two rows (see module grid in brief)."""
    min_u, max_u, min_v, max_v = _bbox(polygon)
    width = max_u - min_u
    height = max_v - min_v
    if width <= 0.0 or height <= 0.0:
        return 1, 1
    if height >= width:
        return 3, 2
    return 3, 2


def _start_module_grid(polygon, module_cols, module_rows):
    """Requested grid, or the sketch-style 3x2 when either count is auto."""
    if module_cols > 0 and module_rows > 0:
        return _clamp_modules(module_cols, module_rows)
    return _suggested_module_grid(polygon)


def _polys_to_world(polys, origin_x, origin_y, cos_back, sin_back):
    """Rotate each ring from the layout frame back to world UV."""
    world = []
    for poly in polys:
        corners = []
        for x, y in poly:
            wx, wy = _inverse_rotate_about(
                x, y, origin_x, origin_y, cos_back, sin_back
            )
            corners.append((wx, wy))
        world.append(corners)
    return world


def layout_at_angle(
    polygon,
    columns,
    stall_width,
    stall_depth,
    effective_aisle,
    column_radius,
    angle_deg,
    origin_x,
    origin_y,
    ncol,
    nrow,
    entrances,
    entrance_width,
    boundary_offset,
):
    """Layout in world UV, rotated so the trial axis lies along U."""
    angle_rad = math.radians(float(angle_deg))
    cos_a = math.cos(-angle_rad)
    sin_a = math.sin(-angle_rad)
    cos_back = math.cos(angle_rad)
    sin_back = math.sin(angle_rad)

    def to_rot(pt):
        return _rotate_about(pt[0], pt[1], origin_x, origin_y, cos_a, sin_a)

    poly_rot = [to_rot(p) for p in polygon]
    cols_rot = [to_rot(c) for c in columns]
    if entrances:
        ent_rot = [to_rot(p) for p in entrances]
    else:
        ent_rot = []
    stalls_rot, aisles_rot, used_cols, used_rows = layout_plate_rotated(
        poly_rot,
        cols_rot,
        ent_rot,
        entrance_width,
        boundary_offset,
        stall_width,
        stall_depth,
        effective_aisle,
        column_radius,
        ncol,
        nrow,
    )

    stalls = _polys_to_world(stalls_rot, origin_x, origin_y, cos_back, sin_back)
    aisles = _polys_to_world(aisles_rot, origin_x, origin_y, cos_back, sin_back)
    return stalls, aisles, used_cols, used_rows


def best_layout_angle(
    polygon,
    columns,
    stall_width,
    stall_depth,
    road_width,
    turn_radius,
    column_radius,
    angle_step_deg,
    module_cols,
    module_rows,
    perimeter_clear_override=None,
    entrances=None,
    entrance_width=0.0,
    boundary_offset=None,
):
    """Pick the boundary axis (long edge or +90 deg) that fits more stalls.

    angle_step_deg and perimeter_clear_override stay in the signature so existing
    callers keep working. Wall bays sit on the pack polygon; the perimeter road
    is inside them. Diagonal angles are not searched.
    """
    min_aisle = min_aisle_90deg(stall_depth, stall_width, turn_radius)
    warnings = []
    effective_aisle = road_width
    if road_width < min_aisle:
        warnings.append(
            "road_width ({0:.0f}) < min aisle for turn ({1:.0f}); using min for row pitch".format(
                road_width, min_aisle
            )
        )
        effective_aisle = min_aisle
    if entrances is None:
        entrances = []
    if boundary_offset is None:
        offset = float(effective_aisle)
    else:
        offset = float(boundary_offset)
    gap = float(entrance_width)

    origin_x, origin_y = polygon_centroid(polygon)
    base = _normalize_angle_deg(_principal_angle_deg(polygon))
    trial_angles = [base, _normalize_angle_deg(base + 90.0)]
    ncol0, nrow0 = _start_module_grid(polygon, module_cols, module_rows)
    best_count = 0
    best_angle = base
    best_stalls = []
    best_aisles = []
    best_ncol = ncol0
    best_nrow = nrow0

    for angle in trial_angles:
        stalls, aisles, used_cols, used_rows = layout_at_angle(
            polygon,
            columns,
            stall_width,
            stall_depth,
            effective_aisle,
            column_radius,
            angle,
            origin_x,
            origin_y,
            ncol0,
            nrow0,
            entrances,
            gap,
            offset,
        )
        count = len(stalls)
        if count > best_count or (count == best_count and angle < best_angle):
            best_count = count
            best_angle = angle
            best_stalls = stalls
            best_aisles = aisles
            best_ncol = used_cols
            best_nrow = used_rows
    warnings.append(
        "modules: {0} cols x {1} rows (perimeter bays + grid aisles)".format(
            best_ncol, best_nrow
        )
    )
    warnings.append("outer row: follows boundary edges, aisle inside")
    return best_stalls, best_aisles, best_angle, warnings, best_count


def _inset_bbox_ring(min_u, max_u, min_v, max_v, distance):
    """Perimeter road inset for axis-aligned rectangles (matches hand sketch)."""
    d = float(distance)
    if max_u - min_u <= 2.0 * d or max_v - min_v <= 2.0 * d:
        return None
    return [
        (min_u + d, min_v + d),
        (max_u - d, min_v + d),
        (max_u - d, max_v - d),
        (min_u + d, max_v - d),
    ]


def inset_polygon(polygon, distance):
    """Inset inward by distance. Rectangles use edge offset; other rings use a parallel inset."""
    if distance <= 0.0:
        return list(polygon)
    points = _ring_points(polygon)
    min_u, max_u, min_v, max_v = _bbox(points)
    short_side = min(max_u - min_u, max_v - min_v)
    if _is_axis_aligned_rect(points):
        rect = _inset_bbox_ring(min_u, max_u, min_v, max_v, distance)
        if rect is not None:
            return rect
        return list(points)
    offset = _offset_ring(points, distance)
    if offset is not None:
        return offset
    if distance >= short_side * 0.35:
        return list(points)
    cx, cy = polygon_centroid(points)
    out = []
    for x, y in points:
        dx = cx - float(x)
        dy = cy - float(y)
        length = math.sqrt(dx * dx + dy * dy)
        if length <= 1e-12:
            out.append((float(x), float(y)))
            continue
        scale = (length - distance) / length
        if scale < 0.0:
            scale = 0.0
        out.append((float(x) + dx * scale, float(y) + dy * scale))
    return out


def _polyline_arc_lengths(polygon):
    points = list(polygon)
    if len(points) >= 2 and points[0] == points[-1]:
        points = points[:-1]
    lengths = [0.0]
    total = 0.0
    n = len(points)
    for i in range(n):
        x0, y0 = float(points[i][0]), float(points[i][1])
        x1, y1 = float(points[(i + 1) % n][0]), float(points[(i + 1) % n][1])
        dx = x1 - x0
        dy = y1 - y0
        seg = math.sqrt(dx * dx + dy * dy)
        total += seg
        lengths.append(total)
    return points, lengths, total


def _point_on_loop(points, lengths, total_length, s):
    """Point at arc length s on closed polyline."""
    if total_length <= 0.0:
        return float(points[0][0]), float(points[0][1])
    s = s % total_length
    n = len(points)
    acc = 0.0
    for i in range(n):
        x0, y0 = float(points[i][0]), float(points[i][1])
        x1, y1 = float(points[(i + 1) % n][0]), float(points[(i + 1) % n][1])
        dx = x1 - x0
        dy = y1 - y0
        seg = math.sqrt(dx * dx + dy * dy)
        if seg <= 1e-18:
            continue
        if acc + seg >= s - 1e-9:
            t = (s - acc) / seg
            return x0 + t * dx, y0 + t * dy
        acc += seg
    return float(points[0][0]), float(points[0][1])


def closest_arc_length(px, py, polygon):
    """Arc length at closest point on closed polyline to (px, py)."""
    points, lengths, total = _polyline_arc_lengths(polygon)
    n = len(points)
    best_dist = None
    best_s = 0.0
    for i in range(n):
        ax, ay = float(points[i][0]), float(points[i][1])
        bx, by = float(points[(i + 1) % n][0]), float(points[(i + 1) % n][1])
        dx = bx - ax
        dy = by - ay
        length_sq = dx * dx + dy * dy
        if length_sq <= 1e-18:
            continue
        t = ((px - ax) * dx + (py - ay) * dy) / length_sq
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        qx = ax + t * dx
        qy = ay + t * dy
        ex = px - qx
        ey = py - qy
        dist = math.sqrt(ex * ex + ey * ey)
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_s = lengths[i] + t * math.sqrt(length_sq)
    return best_s, total


def boundary_with_gaps(polygon, entrance_uvs, gap_width):
    """Polyline vertices with entrance arcs removed (gaps as skipped segments)."""
    if not entrance_uvs or gap_width <= 0.0:
        return list(polygon)
    points, _lengths, total = _polyline_arc_lengths(polygon)
    if total <= 0.0:
        return list(polygon)
    half = gap_width * 0.5
    intervals = []
    for ux, uy in entrance_uvs:
        s, _total = closest_arc_length(float(ux), float(uy), polygon)
        a = s - half
        b = s + half
        intervals.append((a, b))
    intervals.sort(key=lambda item: item[0])

    merged = []
    for a, b in intervals:
        if not merged:
            merged.append([a, b])
            continue
        if a <= merged[-1][1]:
            if b > merged[-1][1]:
                merged[-1][1] = b
        else:
            merged.append([a, b])

    gap_spans = [(a, b) for a, b in merged]
    segments = []
    sample_count = max(int(total / max(gap_width * 0.25, SAMPLE_SPACING_MM)), 64)
    step = total / float(sample_count)
    s = 0.0
    current = []
    gap_index = 0
    while s <= total + 1e-9:
        in_gap = False
        while gap_index < len(gap_spans) and s > gap_spans[gap_index][1]:
            gap_index += 1
        if gap_index < len(gap_spans):
            a, b = gap_spans[gap_index]
            if a <= s <= b:
                in_gap = True
        x, y = _point_on_loop(points, _lengths, total, s)
        if in_gap:
            if len(current) >= 2:
                segments.append(current)
            current = []
        else:
            if not current:
                current.append((x, y))
            else:
                last = current[-1]
                dx = x - last[0]
                dy = y - last[1]
                if dx * dx + dy * dy > TOL_MM * TOL_MM:
                    current.append((x, y))
        s += step
    if len(current) >= 2:
        segments.append(current)
    if not segments:
        return list(polygon)
    if len(segments) == 1:
        return segments[0]
    out = segments[0][:]
    for seg in segments[1:]:
        if seg:
            if out and seg[0] != out[-1]:
                out.extend(seg)
            else:
                out.extend(seg[1:])
    return out


def _self_check_carpark_layout():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    square = [(0.0, 0.0), (30000.0, 0.0), (30000.0, 20000.0), (0.0, 20000.0)]
    assert point_in_polygon(15000.0, 10000.0, square)
    assert not point_in_polygon(-1.0, 10000.0, square)

    shallow = min_aisle_90deg(4000.0, 2500.0, 6000.0)
    deep = min_aisle_90deg(6000.0, 2500.0, 6000.0)
    assert deep >= shallow
    assert min_aisle_90deg(5000.0, 2500.0, 6000.0) > 0.0

    assert rect_hits_column(0.0, 0.0, 2500.0, 5000.0, [(1250.0, 2500.0)], 100.0)
    assert not rect_hits_column(0.0, 0.0, 2500.0, 5000.0, [(10000.0, 10000.0)], 300.0)

    lot = [(0.0, 0.0), (80000.0, 0.0), (80000.0, 60000.0), (0.0, 60000.0)]
    stalls, _aisles, angle, _warn, count = best_layout_angle(
        lot,
        [],
        2500.0,
        5000.0,
        6000.0,
        6000.0,
        300.0,
        15.0,
        0,
        0,
    )
    assert count == len(stalls)
    assert count >= 20
    assert 0.0 <= angle <= 90.0

    lot2 = [(0.0, 0.0), (30000.0, 0.0), (30000.0, 20000.0), (0.0, 20000.0)]
    angled_stalls, _a, ang2, _w2, _c2 = best_layout_angle(
        lot2, [], 2500.0, 5000.0, 6000.0, 6000.0, 300.0, 15.0, 0, 0
    )
    if angled_stalls and ang2 not in (0.0, 90.0):
        expected = 2500.0 * 5000.0
        for quad in angled_stalls[:5]:
            area = _quad_area_uv(quad)
            assert abs(area - expected) / expected < 0.02

    tiny = [(0.0, 0.0), (70.0, 0.0), (70.0, 100.0), (0.0, 100.0)]
    warn_tiny = _mm_unit_warnings(tiny, 2500.0, 5000.0, 2000.0)
    assert any("70000" in line for line in warn_tiny)

    rect = [(0.0, 0.0), (70000.0, 0.0), (70000.0, 100000.0), (0.0, 100000.0)]
    warn_ok = _mm_unit_warnings(rect, 2500.0, 5000.0, 6000.0)
    assert warn_ok[0].startswith("units: document units")
    inner = inset_polygon(rect, 6000.0)
    min_u, max_u, min_v, max_v = _bbox(inner)
    assert abs((max_u - min_u) - 58000.0) < 1.0
    assert abs((max_v - min_v) - 88000.0) < 1.0

    plate_min_u, plate_max_u, plate_min_v, plate_max_v = _bbox(rect)
    plate_stalls, plate_aisles, plate_angle, plate_warn, plate_count = best_layout_angle(
        rect,
        [],
        2500.0,
        5000.0,
        6000.0,
        6000.0,
        300.0,
        5.0,
        0,
        0,
    )
    assert plate_count == len(plate_stalls)
    assert plate_count >= 80
    plate_ang = _normalize_angle_deg(plate_angle)
    assert plate_ang < 1e-6 or abs(plate_ang - 90.0) < 1e-6
    assert any(line.startswith("outer row:") for line in plate_warn)
    expected_area = 2500.0 * 5000.0
    centres_u = []
    centres_v = []
    boxes = []
    corner_min_u = None
    corner_max_u = None
    corner_min_v = None
    corner_max_v = None
    for quad in plate_stalls:
        area = _quad_area_uv(quad)
        assert abs(area - expected_area) / expected_area < 0.02
        us = [float(p[0]) for p in quad]
        vs = [float(p[1]) for p in quad]
        centres_u.append(sum(us) / float(len(us)))
        centres_v.append(sum(vs) / float(len(vs)))
        boxes.append((min(us), max(us), min(vs), max(vs)))
        if corner_min_u is None or min(us) < corner_min_u:
            corner_min_u = min(us)
        if corner_max_u is None or max(us) > corner_max_u:
            corner_max_u = max(us)
        if corner_min_v is None or min(vs) < corner_min_v:
            corner_min_v = min(vs)
        if corner_max_v is None or max(vs) > corner_max_v:
            corner_max_v = max(vs)
    assert corner_min_u <= plate_min_u + 1.0
    assert corner_max_u >= plate_max_u - 1.0
    assert corner_min_v <= plate_min_v + 1.0
    assert corner_max_v >= plate_max_v - 1.0
    plate_w = plate_max_u - plate_min_u
    plate_h = plate_max_v - plate_min_v
    assert max(centres_u) - min(centres_u) >= 0.70 * plate_w
    assert max(centres_v) - min(centres_v) >= 0.70 * plate_h
    mid_u = (plate_min_u + plate_max_u) * 0.5
    mid_v = (plate_min_v + plate_max_v) * 0.5
    separated = False
    for quad in plate_aisles:
        us = [float(p[0]) for p in quad]
        vs = [float(p[1]) for p in quad]
        u0 = min(us)
        u1 = max(us)
        v0 = min(vs)
        v1 = max(vs)
        thin = u1 - u0
        if v1 - v0 < thin:
            thin = v1 - v0
        long = u1 - u0
        if v1 - v0 > long:
            long = v1 - v0
        if abs(thin - 6000.0) > 1.0:
            continue
        if long < 0.5 * max(plate_w, plate_h):
            continue
        if u0 - 1.0 > mid_u or u1 + 1.0 < mid_u:
            continue
        if v0 - 1.0 > mid_v or v1 + 1.0 < mid_v:
            continue
        horizontal = (v1 - v0) <= (u1 - u0)
        low = 0
        high = 0
        inside = 0
        for cu, cv in zip(centres_u, centres_v):
            if horizontal:
                if cv < v0 - 1.0:
                    low += 1
                elif cv > v1 + 1.0:
                    high += 1
                elif u0 < cu < u1 and v0 < cv < v1:
                    inside += 1
            else:
                if cu < u0 - 1.0:
                    low += 1
                elif cu > u1 + 1.0:
                    high += 1
                elif u0 < cu < u1 and v0 < cv < v1:
                    inside += 1
        if low > 0 and high > 0 and inside == 0:
            separated = True
            break
    assert separated
    box_count = len(boxes)
    for index in range(box_count):
        box_a = boxes[index]
        other = index + 1
        while other < box_count:
            box_b = boxes[other]
            separated_u = box_a[1] <= box_b[0] + 1.0 or box_b[1] <= box_a[0] + 1.0
            separated_v = box_a[3] <= box_b[2] + 1.0 or box_b[3] <= box_a[2] + 1.0
            if not separated_u and not separated_v:
                raise AssertionError("stalls overlap")
            other += 1

    gapped, _ga, _gang, _gw, _gc = best_layout_angle(
        rect,
        [],
        2500.0,
        5000.0,
        6000.0,
        6000.0,
        300.0,
        5.0,
        0,
        0,
        entrances=[(35000.0, 0.0)],
        entrance_width=8000.0,
        boundary_offset=0.0,
    )
    blocked = 0
    kept_bottom = 0
    for quad in gapped:
        us = [float(p[0]) for p in quad]
        vs = [float(p[1]) for p in quad]
        cu = sum(us) / float(len(us))
        cv = sum(vs) / float(len(vs))
        if cv >= plate_min_v + 5000.0:
            continue
        if abs(cu - 35000.0) <= 3000.0:
            blocked += 1
        else:
            kept_bottom += 1
    assert blocked == 0
    assert kept_bottom > 0

    chamfer = [
        (0.0, 0.0),
        (70000.0, 0.0),
        (70000.0, 55000.0),
        (40000.0, 100000.0),
        (0.0, 100000.0),
    ]
    slant_inset = inset_polygon(chamfer, 5000.0)
    slant_mid_u = (70000.0 + 40000.0) * 0.5
    slant_mid_v = (55000.0 + 100000.0) * 0.5
    assert not point_in_polygon(slant_mid_u, slant_mid_v, slant_inset)
    edge_stalls, _edge_aisles, _edge_ang, edge_warn, edge_count = best_layout_angle(
        chamfer, [], 2500.0, 5000.0, 6000.0, 6000.0, 300.0, 5.0, 0, 0
    )
    assert edge_count == len(edge_stalls)
    assert edge_count >= 80
    assert any(line.startswith("outer row:") for line in edge_warn)
    sax, say = 70000.0, 55000.0
    sbx, sby = 40000.0, 100000.0
    sdx = sbx - sax
    sdy = sby - say
    slen = math.sqrt(sdx * sdx + sdy * sdy)
    stx = sdx / slen
    sty = sdy / slen
    snx = -sty
    sny = stx
    slant_bays = 0
    for quad in edge_stalls:
        area = _quad_area_uv(quad)
        assert abs(area - 2500.0 * 5000.0) / (2500.0 * 5000.0) < 0.02
        cu = sum(float(p[0]) for p in quad) / float(len(quad))
        cv = sum(float(p[1]) for p in quad) / float(len(quad))
        assert point_in_polygon(cu, cv, chamfer)
        along = (cu - sax) * stx + (cv - say) * sty
        inward = (cu - sax) * snx + (cv - say) * sny
        if 0.0 <= along <= slen and inward < 10500.0:
            assert inward < 4500.0
        corner_count = len(quad)
        for index in range(corner_count):
            x0, y0 = float(quad[index][0]), float(quad[index][1])
            x1, y1 = float(quad[(index + 1) % corner_count][0]), float(quad[(index + 1) % corner_count][1])
            d0 = abs((x0 - sax) * snx + (y0 - say) * sny)
            d1 = abs((x1 - sax) * snx + (y1 - say) * sny)
            span = math.sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0))
            tmid = ((x0 + x1) * 0.5 - sax) * stx + ((y0 + y1) * 0.5 - say) * sty
            if d0 < 20.0 and d1 < 20.0 and 2000.0 < span < 3000.0 and -50.0 <= tmid <= slen + 50.0:
                slant_bays += 1
                break
    assert slant_bays >= 8
    assert any(min(float(p[0]) for p in quad) <= 1.0 for quad in edge_stalls)
    assert any(min(float(p[1]) for p in quad) <= 1.0 for quad in edge_stalls)
    assert any(max(float(p[1]) for p in quad) >= 99999.0 for quad in edge_stalls)

    dense = [(float(i), 0.0) for i in range(500)]
    dec = _decimate_closed_ring(dense, 32)
    assert len(dec) <= 32

    loop = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    open_pts = boundary_with_gaps(loop, [(50.0, 0.0)], 20.0)
    assert len(open_pts) >= 2
    arc_len, total = closest_arc_length(50.0, 0.0, loop)
    assert abs(arc_len - 50.0) < 2.0
    assert total > 0.0


def _uv_from_point(point, plane):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    local = plane.RemapToPlaneSpace(point)
    if local[0]:
        return local[1].X, local[1].Y
    return point.X, point.Y


def _point_from_uv(u, v, plane):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    return plane.PointAt(float(u), float(v))


def _quad_area_uv(quad):
    """Absolute area of a quad in UV (four (u, v) corners in order)."""
    if len(quad) < 3:
        return 0.0
    signed = 0.0
    n = len(quad)
    for i in range(n):
        x0, y0 = quad[i]
        x1, y1 = quad[(i + 1) % n]
        signed += float(x0) * float(y1) - float(x1) * float(y0)
    return abs(signed) * 0.5


def _uv_quad_to_curve(quad, plane):
    """Closed polyline from four plane UV corners (rotated bay or aisle strip)."""
    if len(quad) < 3:
        raise ValueError("quad needs at least 3 corners")
    pts = [_point_from_uv(u, v, plane) for u, v in quad]
    pts.append(pts[0])
    return rg.PolylineCurve(pts)


def _boundary_uv_from_curve(curve, plane, spacing):
    """UV ring from an exact polyline when possible (rectangular sites stay true size)."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    ok, polyline = curve.TryGetPolyline()
    if ok and polyline.Count >= 4:
        uv = []
        for index in range(polyline.Count):
            pt = polyline[index]
            uv.append(_uv_from_point(pt, plane))
        if len(uv) >= 2 and uv[0] != uv[-1]:
            uv.append(uv[0])
        if len(uv) >= 4:
            return uv
    return _sample_boundary_uv(curve, plane, spacing)


def _sample_boundary_uv(curve, plane, spacing):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    length = curve.GetLength()
    tol = _sample_spacing_for_length(length, spacing, MAX_PACK_VERTICES)
    params = curve.DivideByLength(tol, True)
    if params is None or len(params) == 0:
        params = curve.DivideByCount(64, True)
    if params is None:
        raise ValueError("could not sample boundary curve")
    uv = []
    for t in params:
        pt = curve.PointAt(t)
        uv.append(_uv_from_point(pt, plane))
    if len(uv) >= 2 and uv[0] != uv[-1]:
        uv.append(uv[0])
    return uv


def _plane_from_boundary(curve):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    ok, plane = curve.TryGetPlane()
    if ok:
        return plane
    bbox = curve.GetBoundingBox(True)
    centre = bbox.Center
    return rg.Plane(centre, rg.Vector3d.ZAxis)


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global STALL_WIDTH_MM, STALL_DEPTH_MM, ROAD_WIDTH_MM, TURN_RADIUS_MM, COLUMN_RADIUS_MM, ENTRANCE_WIDTH_MM, SETBACK_MM, TOL_MM, SAMPLE_SPACING_MM
    STALL_WIDTH_MM = STALL_WIDTH_MM * scale
    STALL_DEPTH_MM = STALL_DEPTH_MM * scale
    ROAD_WIDTH_MM = ROAD_WIDTH_MM * scale
    TURN_RADIUS_MM = TURN_RADIUS_MM * scale
    COLUMN_RADIUS_MM = COLUMN_RADIUS_MM * scale
    ENTRANCE_WIDTH_MM = ENTRANCE_WIDTH_MM * scale
    SETBACK_MM = SETBACK_MM * scale
    TOL_MM = TOL_MM * scale
    SAMPLE_SPACING_MM = SAMPLE_SPACING_MM * scale
    return scale


def _run_ghpython(
    boundary,
    entrances,
    columns,
    stall_width,
    stall_depth,
    road_width,
    turn_radius,
    column_radius,
    entrance_width,
    setback,
    angle_step,
    module_cols,
    module_rows,
    plane,
):
    _apply_document_mm_defaults()
    if boundary is None:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None, None, None, None, None, None

    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")

    try:
        boundary = _as_curve(boundary, "boundary")
    except ValueError as err:
        print(str(err))
        return None, None, None, None, None, None
    if boundary is None:
        print("boundary is missing or not a curve")
        return None, None, None, None, None, None

    if not boundary.IsClosed:
        print("boundary must be a closed curve")
        return None, None, None, None, None, None

    work_plane = plane
    if not _empty(work_plane):
        if _is_guid(work_plane):
            work_plane = _coerce_geometry(work_plane)
        if hasattr(work_plane, "ScriptVariable"):
            work_plane = _coerce_geometry(work_plane)
    if _empty(work_plane):
        work_plane = _plane_from_boundary(boundary)

    stall_w = _positive_length(stall_width, STALL_WIDTH_MM, "stall_width")
    stall_d = _positive_length(stall_depth, STALL_DEPTH_MM, "stall_depth")
    road_w = _positive_length(road_width, ROAD_WIDTH_MM, "road_width")
    turn_r = _positive_length(turn_radius, TURN_RADIUS_MM, "turn_radius")
    col_r = _non_negative_length(column_radius, COLUMN_RADIUS_MM, "column_radius")
    if _empty(entrance_width):
        ent_w = road_w
    else:
        ent_w = _positive_length(entrance_width, ENTRANCE_WIDTH_MM, "entrance_width")
    set_back = _non_negative_length(setback, SETBACK_MM, "setback")
    if _empty(angle_step):
        step = ANGLE_STEP_DEG
    else:
        step = float(angle_step)
        if step <= 0.0:
            raise ValueError("angle_step must be > 0, got {0}".format(step))
    if _empty(module_cols):
        mod_cols = 0
    else:
        mod_cols = int(module_cols)
        if mod_cols < 0:
            raise ValueError("module_cols must be >= 0, got {0}".format(mod_cols))
    if _empty(module_rows):
        mod_rows = 0
    else:
        mod_rows = int(module_rows)
        if mod_rows < 0:
            raise ValueError("module_rows must be >= 0, got {0}".format(mod_rows))

    boundary_uv = _boundary_uv_from_curve(
        boundary, work_plane, SAMPLE_SPACING_MM
    )
    if len(boundary_uv) < 4:
        print("boundary sampling failed")
        return None, None, None, None, None, None

    unit_warnings = _mm_unit_warnings(boundary_uv, stall_w, stall_d, road_w)

    entrance_pts = _input_points(entrances)
    entrance_uvs = [_uv_from_point(pt, work_plane) for pt in entrance_pts]
    column_pts = _input_points(columns)
    columns_uv = [_uv_from_point(pt, work_plane) for pt in column_pts]

    perimeter_inset = set_back
    safe_inset = _max_safe_inset(boundary_uv)
    if perimeter_inset > safe_inset:
        unit_warnings.append(
            "perimeter inset clamped from {0:.0f} to {1:.0f} mm (site too small)".format(
                perimeter_inset, safe_inset
            )
        )
        perimeter_inset = safe_inset
    inner_field = inset_polygon(boundary_uv, perimeter_inset)
    if len(inner_field) < 3:
        inner_field = inset_polygon(boundary_uv, road_w)
    if len(inner_field) < 3:
        inner_field = boundary_uv
    pack_poly = _decimate_closed_ring(inner_field, MAX_PACK_VERTICES)

    stalls_uv, aisles_uv, best_angle, warnings, count = best_layout_angle(
        pack_poly,
        columns_uv,
        stall_w,
        stall_d,
        road_w,
        turn_r,
        col_r,
        step,
        mod_cols,
        mod_rows,
        entrances=entrance_uvs,
        entrance_width=ent_w,
        boundary_offset=set_back,
    )
    if count == 0:
        unit_warnings.append("retry: full boundary")
        pack_full = _decimate_closed_ring(boundary_uv, MAX_PACK_VERTICES)
        stalls_uv, aisles_uv, best_angle, warnings_retry, count = best_layout_angle(
            pack_full,
            columns_uv,
            stall_w,
            stall_d,
            road_w,
            turn_r,
            col_r,
            step,
            mod_cols,
            mod_rows,
            entrances=entrance_uvs,
            entrance_width=ent_w,
            boundary_offset=0.0,
        )
        warnings = warnings_retry

    stall_curves = []
    for quad in stalls_uv:
        stall_curves.append(_uv_quad_to_curve(quad, work_plane))

    aisle_curves = []
    pack_ring = list(_ring_points(pack_poly))
    if len(pack_ring) >= 3:
        pack_ring.append(pack_ring[0])
        pack_pts = [_point_from_uv(u, v, work_plane) for u, v in pack_ring]
        aisle_curves.append(rg.PolylineCurve(pack_pts))
    inner_ring = list(_ring_points(inner_field))
    if len(inner_ring) >= 3 and perimeter_inset > TOL_MM:
        inner_ring.append(inner_ring[0])
        inner_pts = [_point_from_uv(u, v, work_plane) for u, v in inner_ring]
        aisle_curves.append(rg.PolylineCurve(inner_pts))
    for quad in aisles_uv:
        aisle_curves.append(_uv_quad_to_curve(quad, work_plane))

    open_uv = boundary_with_gaps(boundary_uv, entrance_uvs, ent_w)
    open_pts = [_point_from_uv(u, v, work_plane) for u, v in open_uv]
    boundary_open = rg.PolylineCurve(open_pts) if len(open_pts) >= 2 else boundary

    sample_count = len(_ring_points(boundary_uv))
    pack_count = len(_ring_points(pack_poly))
    report_lines = [
        "stalls: {0}".format(count),
        "angle_deg: {0:.2f}".format(best_angle),
        "site_span_mm: {0:.0f}".format(_site_span(boundary_uv)),
        "stall_mm: {0:.0f} x {1:.0f}  road_mm: {2:.0f}".format(
            stall_w, stall_d, road_w
        ),
        "pack_vertices: {0} (boundary sample {1})".format(pack_count, sample_count),
    ]
    for line in unit_warnings:
        report_lines.append(line)
    for line in warnings:
        report_lines.append(line)
    if count == 0:
        report_lines.append(
            "No stalls: boundary must be in mm (70 m = 70000) and road_width ~6000 mm."
        )
    report = "\n".join(report_lines)
    print(report)

    return stall_curves, aisle_curves, boundary_open, count, best_angle, report


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _boundary = boundary  # noqa: F821
    except NameError:
        print("Name inputs: boundary (required)")
        stalls = []
        out = []
        aisles = []
        boundary_open = None
        count = 0
        angle_deg = 0.0
        report = "missing boundary input"
    else:
        try:
            _entrances = entrances  # noqa: F821
        except NameError:
            _entrances = None
        try:
            _columns = columns  # noqa: F821
        except NameError:
            _columns = None
        try:
            _stall_width = stall_width  # noqa: F821
        except NameError:
            _stall_width = None
        try:
            _stall_depth = stall_depth  # noqa: F821
        except NameError:
            _stall_depth = None
        try:
            _road_width = road_width  # noqa: F821
        except NameError:
            _road_width = None
        try:
            _turn_radius = turn_radius  # noqa: F821
        except NameError:
            _turn_radius = None
        try:
            _column_radius = column_radius  # noqa: F821
        except NameError:
            _column_radius = None
        try:
            _entrance_width = entrance_width  # noqa: F821
        except NameError:
            _entrance_width = None
        try:
            _setback = setback  # noqa: F821
        except NameError:
            _setback = None
        try:
            _angle_step = angle_step  # noqa: F821
        except NameError:
            _angle_step = None
        try:
            _module_cols = module_cols  # noqa: F821
        except NameError:
            _module_cols = None
        try:
            _module_rows = module_rows  # noqa: F821
        except NameError:
            _module_rows = None
        try:
            _plane = plane  # noqa: F821
        except NameError:
            _plane = None

        _result = _run_ghpython(
            _boundary,
            _entrances,
            _columns,
            _stall_width,
            _stall_depth,
            _road_width,
            _turn_radius,
            _column_radius,
            _entrance_width,
            _setback,
            _angle_step,
            _module_cols,
            _module_rows,
            _plane,
        )
        if _result[0] is None:
            stalls = []
            aisles = []
            boundary_open = None
            count = 0
            angle_deg = 0.0
            report = "layout failed; see Rhino command line"
        else:
            stalls, aisles, boundary_open, count, angle_deg, report = _result
        if stalls is None:
            stalls = []
        out = stalls
elif __name__ == "__main__":
    _self_check_carpark_layout()
    print("self-check passed")
