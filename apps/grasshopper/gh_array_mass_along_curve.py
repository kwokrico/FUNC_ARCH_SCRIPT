# -*- coding: utf-8 -*-
"""Array one mass along a curve so a copy sits on the start and the end.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The mass is measured on its world-axis bounding box. World X is the side
that runs along the curve, world Y is the depth, and the base is the
minimum Z. Copies stay upright and turn in plan to follow the curve.
The face at minimum world Y lies on the curve. The body sits entirely on
one side: left of the travel direction, or the other side when flip is set.
On a gentle bend the mass follows the tangent at its center. On a sharp
corner it rotates to the straighter road under its length.

On an open curve one mass starts at the curve start and one mass ends at
the curve end. Every clear opening between masses is the same length.
Count is rounded up or down from the requested gap so that one opening
absorbs the leftover length. The opening does not have to match the input.
A bend does not leave one short gap and one long gap. A closed curve keeps
one mass on the seam and uses that same equal opening around the loop.

Inputs (rename in the component; Type Hint / Access):
  mass   Brep / Item   - mass to copy (world X runs along the curve)
  curve  Curve / Item  - open or closed path, or a polycurve
  gap    float / Item  - requested clear gap (default GAP_MM)
  flip   bool / Item   - True puts the mass on the other side (default False)

Outputs (rename in the component):
  breps  - copied masses, start to end
  count  - number of copied masses

Empty gap uses a millimetre default scaled to the document. Do not copy this file into
the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry as RG
    HAS_RHINO = True
except ImportError:
    RG = None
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


GAP_MM = 6000.0
FIT_TOL_MM = 0.01
JOIN_TOL_MM = 0.01
TANGENT_NUDGE_MM = 1.0
CURVE_SAMPLE_MM = 50.0
GAP_EQUAL_TOL_MM = 1.0
RELAX_PASSES = 80
COUNT_EPS = 1e-6
GAP_ERR_EPS = 1e-6
TANGENT_XY_MIN = 1e-8
KINK_DEGREES = 1.0
SHARP_TURN_DEGREES = 45.0
_INPUT_NAMES = "mass, curve, gap, flip"
_WORLD_X = (1.0, 0.0, 0.0)
_WORLD_Y = (0.0, 1.0, 0.0)


def _unwrap_item(value):
    """Single item, or the only entry of a one-item list."""
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return None
        if len(value) == 1:
            return value[0]
    return value


def _empty(value):
    return value is None or value == []


def side_sign(flip):
    """+1 keeps the mass left of travel. -1 mirrors it to the other side.

    An empty wire is +1.
    """
    flip = _unwrap_item(flip)
    if _empty(flip):
        return 1.0
    if isinstance(flip, bool):
        return -1.0 if flip else 1.0
    if isinstance(flip, (int, float)):
        return -1.0 if float(flip) != 0.0 else 1.0
    return -1.0 if bool(flip) else 1.0


def center_offset_from_curve(y_min, y_max, flip):
    """Signed distance from the curve to the box center, along frame Y.

    The minimum-Y face stays on the curve. The offset is half the depth,
    so the box does not straddle the curve.
    """
    y_min = float(y_min)
    y_max = float(y_max)
    depth = y_max - y_min
    if depth <= 0.0:
        raise ValueError("mass depth must be > 0, got {0}".format(depth))
    return side_sign(flip) * 0.5 * depth


def gap_width(value, default_mm):
    """Clear gap. Empty wire uses default_mm. Zero keeps the masses touching."""
    value = _unwrap_item(value)
    if _empty(value):
        value = default_mm
    value = float(value)
    if value < 0.0:
        raise ValueError("gap must be >= 0, got {0}".format(value))
    return value


def _center_stations(count, mass_width, actual_gap):
    """Arc-length stations of each mass center, measured from the curve start."""
    pitch = float(mass_width) + float(actual_gap)
    start = 0.5 * float(mass_width)
    stations = []
    for index in range(int(count)):
        stations.append(start + index * pitch)
    return stations


def _candidate_counts(n_ideal, low_limit, high_limit):
    """Floor of the ideal count, plus the neighbors, clamped into range."""
    if high_limit < low_limit:
        raise ValueError(
            "count limits are reversed: {0} > {1}".format(low_limit, high_limit)
        )
    rounded = int(math.floor(float(n_ideal) + COUNT_EPS))
    picked = []
    for count in (rounded - 1, rounded, rounded + 1):
        if count < low_limit:
            count = low_limit
        elif count > high_limit:
            count = high_limit
        if count not in picked:
            picked.append(count)
    return picked


def _closest_count(candidates, gap_at_count, requested_gap):
    """Count whose gap is closest to the request. A tie keeps the smaller count."""
    best_count = None
    best_gap = None
    best_error = None
    for count in candidates:
        actual_gap = float(gap_at_count(count))
        error = abs(actual_gap - float(requested_gap))
        if best_count is None or error + GAP_ERR_EPS < best_error:
            best_count = count
            best_gap = actual_gap
            best_error = error
    return best_count, best_gap


def _fit_open(length, mass_width, gap, max_count):
    """Uniform gap with the first mass flush to the start and the last flush to the end."""
    if max_count < 2:
        return 1, 0.0
    n_ideal = (float(length) + float(gap)) / (float(mass_width) + float(gap))
    candidates = _candidate_counts(n_ideal, 2, max_count)

    def gap_at_count(count):
        return (float(length) - count * float(mass_width)) / (count - 1)

    return _closest_count(candidates, gap_at_count, gap)


def _fit_closed(length, mass_width, gap, max_count):
    """Uniform gap around a loop. One mass sits on the shared start and end."""
    n_ideal = float(length) / (float(mass_width) + float(gap))
    candidates = _candidate_counts(n_ideal, 1, max_count)

    def gap_at_count(count):
        return float(length) / count - float(mass_width)

    return _closest_count(candidates, gap_at_count, gap)


def array_stations(length, mass_width, gap, closed):
    """Return count, fitted gap, and center stations along an open or closed path.

    Stations are distances from the start. On an open path with two or more
    masses, the first center is half a mass width in from the start and the
    last center is half a mass width in from the end.
    """
    length = float(length)
    mass_width = float(mass_width)
    gap = float(gap)
    if mass_width <= 0.0:
        raise ValueError("mass width must be > 0, got {0}".format(mass_width))
    if gap < 0.0:
        raise ValueError("gap must be >= 0, got {0}".format(gap))
    if length <= 0.0:
        raise ValueError("curve length must be > 0, got {0}".format(length))
    if length + FIT_TOL_MM < mass_width:
        raise ValueError(
            "curve length {0} is shorter than the mass width {1}".format(
                length, mass_width
            )
        )
    max_count = int(math.floor(length / mass_width + COUNT_EPS))
    if max_count < 1:
        max_count = 1
    if closed:
        count, actual_gap = _fit_closed(length, mass_width, gap, max_count)
    else:
        count, actual_gap = _fit_open(length, mass_width, gap, max_count)
    stations = _center_stations(count, mass_width, actual_gap)
    return count, actual_gap, stations


def uniform_gap(length, mass_width, count, closed):
    """One gap used between every mass when count copies fill the curve.

    An open curve puts the first mass on the start and the last mass on the
    end. A count of one has no gap.
    """
    count = int(count)
    length = float(length)
    mass_width = float(mass_width)
    if count < 1:
        raise ValueError("count must be >= 1, got {0}".format(count))
    if count == 1:
        return 0.0
    if closed:
        return length / count - mass_width
    return (length - count * mass_width) / (count - 1)


def ranked_uniform_counts(length, mass_width, requested_gap, closed):
    """(count, gap) pairs with a non-negative equal gap, closest request first.

    A tie keeps the smaller count. An open curve that can hold two masses
    starts at two, so the start and the end each receive a mass.
    """
    length = float(length)
    mass_width = float(mass_width)
    requested_gap = float(requested_gap)
    max_count = int(math.floor(length / mass_width + COUNT_EPS))
    if max_count < 1:
        max_count = 1
    low = 2 if (not closed and max_count >= 2) else 1
    ranked = []
    for count in range(low, max_count + 1):
        gap = uniform_gap(length, mass_width, count, closed)
        if gap < -FIT_TOL_MM:
            continue
        if gap < 0.0:
            gap = 0.0
        ranked.append((abs(gap - requested_gap), count, gap))
    ranked.sort()
    return [(count, gap) for _error, count, gap in ranked]


def any_footprints_overlap(corner_sets):
    """True when any pair of convex footprints intersects in plan."""
    count = len(corner_sets)
    for index in range(count):
        for other in range(index + 1, count):
            if not footprints_clear(corner_sets[index], corner_sets[other], 0.0):
                return True
    return False


def heading_angle_degrees(a, b):
    """Smallest angle in degrees between two plan directions, from 0 to 180."""
    a_len = math.sqrt(a[0] * a[0] + a[1] * a[1])
    b_len = math.sqrt(b[0] * b[0] + b[1] * b[1])
    if a_len <= 0.0 or b_len <= 0.0:
        raise ValueError("heading vectors must be non-zero")
    dot = (a[0] * b[0] + a[1] * b[1]) / (a_len * b_len)
    if dot > 1.0:
        dot = 1.0
    elif dot < -1.0:
        dot = -1.0
    return math.degrees(math.acos(dot))


def _clamp_length(distance, length):
    """Keep an arc length inside the curve."""
    distance = float(distance)
    length = float(length)
    if distance < 0.0:
        return 0.0
    if distance > length:
        return length
    return distance


def travel_sample_distance(station, half_width, length, start_turn, end_turn, sharp):
    """Arc length where this mass reads the road direction.

    A gentle stretch uses the mass center. A sharp corner uses the outer end
    of the half that turns less, on the straighter road. An equal turn keeps
    the incoming end.
    """
    station = float(station)
    half_width = float(half_width)
    length = float(length)
    if half_width < 0.0:
        raise ValueError("half width must be >= 0, got {0}".format(half_width))
    if length <= 0.0:
        raise ValueError("curve length must be > 0, got {0}".format(length))
    if not sharp:
        sample = station
    elif float(start_turn) <= float(end_turn):
        sample = station - half_width
    else:
        sample = station + half_width
    return _clamp_length(sample, length)


def _distance_on_path(distance, length, closed):
    """Arc length on an open curve, or wrapped onto a closed loop."""
    if closed:
        length = float(length)
        if length <= 0.0:
            return 0.0
        distance = float(distance) % length
        if distance < 0.0:
            distance += length
        return distance
    return _clamp_length(distance, length)


def _dist3(a, b):
    dx = float(b[0]) - float(a[0])
    dy = float(b[1]) - float(a[1])
    az = float(a[2]) if len(a) > 2 else 0.0
    bz = float(b[2]) if len(b) > 2 else 0.0
    dz = bz - az
    return math.sqrt(dx * dx + dy * dy + dz * dz)


class PolyPath(object):
    """Polyline samples of a curve, addressed by arc length."""

    def __init__(self, distances, points, closed):
        if len(distances) != len(points) or len(points) < 2:
            raise ValueError("curve sample needs two points")
        self.distances = [float(item) for item in distances]
        self.points = [_point3(item) for item in points]
        self.closed = bool(closed)
        self.length = float(self.distances[-1])
        if self.length <= 0.0:
            raise ValueError("curve length must be > 0, got {0}".format(self.length))

    def _segment_index(self, distance):
        """Last sample at or before distance. Never the final point."""
        lo = 0
        hi = len(self.distances) - 2
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.distances[mid] <= distance:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def point_at(self, distance):
        """Point on the sampled curve. distance is arc length from the start."""
        distance = _clamp_length(distance, self.length)
        index = self._segment_index(distance)
        start = self.distances[index]
        end = self.distances[index + 1]
        span = end - start
        if span <= 0.0:
            return self.points[index]
        t = (distance - start) / span
        a = self.points[index]
        b = self.points[index + 1]
        return (
            a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t,
        )

    def _plan_tangent(self, index):
        """Unit plan tangent of one segment. None when the segment is vertical."""
        a = self.points[index]
        b = self.points[index + 1]
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        plan = math.sqrt(dx * dx + dy * dy)
        if plan < TANGENT_XY_MIN:
            return None
        return (dx / plan, dy / plan)

    def _is_kink(self, vertex_index):
        """True when the plan heading turns at an interior vertex."""
        if vertex_index <= 0 or vertex_index >= len(self.points) - 1:
            return False
        incoming = self._plan_tangent(vertex_index - 1)
        outgoing = self._plan_tangent(vertex_index)
        if incoming is None or outgoing is None:
            return False
        return heading_angle_degrees(incoming, outgoing) >= KINK_DEGREES

    def _seam_is_kink(self):
        if not self.closed:
            return False
        incoming = self._plan_tangent(len(self.points) - 2)
        outgoing = self._plan_tangent(0)
        if incoming is None or outgoing is None:
            return False
        return heading_angle_degrees(incoming, outgoing) >= KINK_DEGREES

    def tangent_at(self, distance):
        """Unit plan tangent. None exactly on a kink so the caller can step off it."""
        if self.closed:
            distance = _distance_on_path(distance, self.length, True)
        else:
            distance = _clamp_length(distance, self.length)
        if distance <= FIT_TOL_MM or abs(distance - self.length) <= FIT_TOL_MM:
            if self._seam_is_kink():
                return None
            if distance <= FIT_TOL_MM:
                return self._plan_tangent(0)
            return self._plan_tangent(len(self.points) - 2)
        index = self._segment_index(distance)
        start = self.distances[index]
        end = self.distances[index + 1]
        if abs(distance - start) <= 1e-6 and self._is_kink(index):
            return None
        if abs(distance - end) <= 1e-6 and self._is_kink(index + 1):
            return None
        return self._plan_tangent(index)


def _point3(point):
    z = float(point[2]) if len(point) > 2 else 0.0
    return (float(point[0]), float(point[1]), z)


def path_from_points(points, closed=False):
    """Build a path from vertices. A closed path repeats the start at the end."""
    if points is None or len(points) < 2:
        raise ValueError("curve sample needs two points")
    raw = [_point3(point) for point in points]
    if closed and _dist3(raw[0], raw[-1]) > FIT_TOL_MM:
        raw.append(raw[0])
    distances = [0.0]
    clean = [raw[0]]
    for point in raw[1:]:
        step = _dist3(clean[-1], point)
        if step <= FIT_TOL_MM:
            continue
        distances.append(distances[-1] + step)
        clean.append(point)
    if len(clean) < 2:
        raise ValueError("curve sample needs two points")
    return PolyPath(distances, clean, closed)


def _nudged_tangent(path, distance, length):
    """Plan tangent, stepping 1 mm off a kink."""
    for delta in (0.0, TANGENT_NUDGE_MM, -TANGENT_NUDGE_MM):
        sample = _distance_on_path(float(distance) + delta, length, path.closed)
        tangent = path.tangent_at(sample)
        if tangent is not None:
            return tangent
    return None


def travel_x_axis(path, station, half_width, length):
    """Plan X that follows the road. Sharp corners use the straighter side."""
    start_distance = _distance_on_path(station - half_width, length, path.closed)
    end_distance = _distance_on_path(station + half_width, length, path.closed)
    axes_start = _nudged_tangent(path, start_distance, length)
    axes_end = _nudged_tangent(path, end_distance, length)
    axes_mid = _nudged_tangent(path, station, length)
    sharp = False
    start_turn = 0.0
    end_turn = 1.0
    if axes_start is not None and axes_end is not None:
        opening = heading_angle_degrees(axes_start, axes_end)
        if opening >= SHARP_TURN_DEGREES:
            sharp = True
            if axes_mid is not None:
                start_turn = heading_angle_degrees(axes_start, axes_mid)
                end_turn = heading_angle_degrees(axes_end, axes_mid)
    elif axes_mid is None:
        sharp = True
    if sharp:
        if float(start_turn) <= float(end_turn):
            sample = float(station) - float(half_width)
        else:
            sample = float(station) + float(half_width)
        sample = _distance_on_path(sample, length, path.closed)
        axes = _nudged_tangent(path, sample, length)
        if axes is None:
            axes = axes_start if start_turn <= end_turn else axes_end
    else:
        axes = axes_mid
        if axes is not None and axes_start is not None:
            if heading_angle_degrees(axes, axes_start) >= SHARP_TURN_DEGREES:
                axes = axes_start
        if axes is None:
            axes = axes_start if axes_start is not None else axes_end
    return axes


def frame_at(path, station, half_width, length):
    """Curve point and plan X for a mass centered at station."""
    if path.closed:
        station = _distance_on_path(station, length, True)
    else:
        station = _clamp_length(station, length)
    point = path.point_at(station)
    axis = travel_x_axis(path, station, half_width, length)
    if axis is None:
        axis = (1.0, 0.0)
    return point, axis


def _street_ends(point, axis, half_width):
    """Back and front points of the edge that lies along the road."""
    half_width = float(half_width)
    back = (
        point[0] - axis[0] * half_width,
        point[1] - axis[1] * half_width,
        point[2],
    )
    front = (
        point[0] + axis[0] * half_width,
        point[1] + axis[1] * half_width,
        point[2],
    )
    return back, front


def signed_facing_gap(path, station_a, station_b, width, length):
    """Clear opening from the front of A to the back of B.

    Positive when B is ahead of A. Negative when the street edges overlap.
    On a straight run this matches the arc-length gap.
    """
    half_width = 0.5 * float(width)
    point_a, axis_a = frame_at(path, station_a, half_width, length)
    point_b, axis_b = frame_at(path, station_b, half_width, length)
    _back_a, front_a = _street_ends(point_a, axis_a, half_width)
    back_b, _front_b = _street_ends(point_b, axis_b, half_width)
    vx = back_b[0] - front_a[0]
    vy = back_b[1] - front_a[1]
    vz = back_b[2] - front_a[2]
    dist = math.sqrt(vx * vx + vy * vy + vz * vz)
    dot = vx * axis_a[0] + vy * axis_a[1]
    if dot < 0.0:
        return -dist
    return dist


def facing_gaps(path, stations, width, length, closed):
    """Clear opening between each consecutive pair. A loop includes the seam."""
    gaps = []
    count = len(stations)
    for index in range(count - 1):
        gaps.append(
            signed_facing_gap(path, stations[index], stations[index + 1], width, length)
        )
    if closed and count >= 2:
        gaps.append(
            signed_facing_gap(path, stations[-1], stations[0], width, length)
        )
    return gaps


def _balanced_between(path, left_station, right_station, width, length):
    """Station between two neighbors whose clear openings match."""
    lo = float(left_station)
    hi = float(right_station)
    if hi - lo <= FIT_TOL_MM:
        return 0.5 * (lo + hi)
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        left_gap = signed_facing_gap(path, left_station, mid, width, length)
        right_gap = signed_facing_gap(path, mid, right_station, width, length)
        if left_gap < right_gap:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _balanced_before_seam(path, previous, first, width, length):
    """Last center on a loop, with the same opening behind it and across the seam."""
    lo = float(previous)
    hi = float(length)
    if hi - lo <= FIT_TOL_MM:
        result = 0.5 * (lo + hi)
    else:
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            left_gap = signed_facing_gap(path, previous, mid, width, length)
            wrap_gap = signed_facing_gap(path, mid, first, width, length)
            if left_gap < wrap_gap:
                lo = mid
            else:
                hi = mid
        result = 0.5 * (lo + hi)
    if result >= length:
        result = length - FIT_TOL_MM
    if result <= previous:
        result = previous + FIT_TOL_MM
    return result


def relax_equal_gaps(path, stations, width, length, closed):
    """Move interior centers until every clear opening is the same.

    An open curve keeps the first center half a mass in from the start and the
    last center half a mass in from the end. Returns the stations with the
    smallest opening spread seen.
    """
    stations = [float(item) for item in stations]
    count = len(stations)
    half_width = 0.5 * float(width)
    if count < 2:
        return stations
    if not closed and count >= 2:
        stations[0] = half_width
        stations[-1] = float(length) - half_width
    if count == 2 and not closed:
        return stations
    best = list(stations)
    gaps = facing_gaps(path, stations, width, length, closed)
    if not gaps:
        return best
    best_spread = max(gaps) - min(gaps)
    if best_spread <= FIT_TOL_MM:
        return best
    for _pass in range(RELAX_PASSES):
        updated = list(stations)
        stop = count - 1
        for index in range(1, stop):
            updated[index] = _balanced_between(
                path, updated[index - 1], stations[index + 1], width, length
            )
        if closed:
            previous = updated[count - 2] if count > 2 else updated[0]
            updated[count - 1] = _balanced_before_seam(
                path, previous, updated[0], width, length
            )
        else:
            updated[0] = half_width
            updated[-1] = float(length) - half_width
        for index in range(1, count):
            if updated[index] <= updated[index - 1] + FIT_TOL_MM:
                updated[index] = updated[index - 1] + FIT_TOL_MM
            if updated[index] >= length:
                updated[index] = length - FIT_TOL_MM
        stations = updated
        gaps = facing_gaps(path, stations, width, length, closed)
        if not gaps:
            break
        spread = max(gaps) - min(gaps)
        if spread < best_spread:
            best_spread = spread
            best = list(stations)
        if spread <= FIT_TOL_MM:
            break
    return best


def _fit_opening(path, width, count, length, closed):
    """One clear opening, with a mass on the start and the end of an open curve."""
    count = int(count)
    width = float(width)
    length = float(length)
    if count < 1:
        return None
    if count == 1:
        return 0.0, [0.5 * width]
    arc_gap = uniform_gap(length, width, count, closed)
    if arc_gap < -FIT_TOL_MM:
        return None
    if arc_gap < 0.0:
        arc_gap = 0.0
    stations = relax_equal_gaps(
        path, _center_stations(count, width, arc_gap), width, length, closed
    )
    if not closed and count >= 2:
        stations[0] = 0.5 * width
        stations[-1] = length - 0.5 * width
    gaps = facing_gaps(path, stations, width, length, closed)
    if not gaps or min(gaps) < -FIT_TOL_MM:
        return None
    if max(gaps) - min(gaps) > GAP_EQUAL_TOL_MM:
        return None
    actual = sum(gaps) / float(len(gaps))
    if actual < 0.0:
        actual = 0.0
    return actual, stations


def _clamp_count(count, low, high):
    if count < low:
        return low
    if count > high:
        return high
    return count


def _rounded_counts(length, width, requested, closed, max_count):
    """Counts on either side of the request, so the opening can grow or shrink.

    Floor and ceil cover a request that does not divide the curve. When those
    two are the same number, the neighbors are included too. A bend can make
    that exact count leave one opening long, and the neighbor absorbs it.
    An open curve that can hold two masses stays at two or more.
    """
    if closed:
        ideal = float(length) / (float(width) + float(requested))
        low = 1
    else:
        ideal = (float(length) + float(requested)) / (float(width) + float(requested))
        low = 2 if max_count >= 2 else 1
    high = max_count if max_count >= 1 else 1
    if low > high:
        low = high
    down = int(math.floor(float(ideal) + COUNT_EPS))
    up = int(math.ceil(float(ideal) - COUNT_EPS))
    base = []
    for count in (down, up):
        count = _clamp_count(count, low, high)
        if count not in base:
            base.append(count)
    counts = list(base)
    for count in base:
        for neighbor in (count - 1, count + 1):
            neighbor = _clamp_count(neighbor, low, high)
            if neighbor not in counts:
                counts.append(neighbor)
    return counts


def equal_gap_candidates(path, width, requested, closed):
    """Layouts whose clear openings are equal, closest to the request first.

    An open curve that can hold two masses uses at least two, so the start and
    the end each receive a mass. A tie keeps the smaller count.
    """
    length = float(path.length)
    width = float(width)
    requested = float(requested)
    max_count = int(math.floor(length / width + COUNT_EPS))
    if max_count < 1:
        max_count = 1
    ranked = []
    for count in _rounded_counts(length, width, requested, closed, max_count):
        fitted = _fit_opening(path, width, count, length, closed)
        if fitted is None:
            continue
        gap, stations = fitted
        ranked.append((abs(float(gap) - requested), count, float(gap), stations))
    if not ranked:
        fallback = None
        for count, gap in ranked_uniform_counts(length, width, requested, closed):
            stations = _center_stations(count, width, gap)
            openings = facing_gaps(path, stations, width, length, closed)
            if not openings:
                continue
            spread = max(openings) - min(openings)
            actual = sum(openings) / float(len(openings))
            if actual < 0.0:
                actual = 0.0
            candidate = (
                spread,
                abs(actual - requested),
                count,
                actual,
                stations,
            )
            if fallback is None or candidate < fallback:
                fallback = candidate
        if fallback is not None:
            ranked.append((fallback[1], fallback[2], fallback[3], fallback[4]))
    ranked.sort()
    return [(count, gap, stations) for _error, count, gap, stations in ranked]


def projection_gap(a0, a1, b0, b1):
    """Signed gap between two 1D intervals. Negative when they overlap."""
    if a1 <= b0:
        return b0 - a1
    if b1 <= a0:
        return a0 - b1
    return -(min(a1, b1) - max(a0, b0))


def _edge_normals(corners):
    """Unit edge normals of a polygon. Zero-length edges are skipped."""
    normals = []
    count = len(corners)
    for index in range(count):
        start = corners[index]
        end = corners[(index + 1) % count]
        edge_x = end[0] - start[0]
        edge_y = end[1] - start[1]
        edge_length = math.sqrt(edge_x * edge_x + edge_y * edge_y)
        if edge_length <= 0.0:
            continue
        normals.append((-edge_y / edge_length, edge_x / edge_length))
    return normals


def _project_interval(corners, axis):
    """Min and max dot product of polygon corners onto a unit axis."""
    best_min = None
    best_max = None
    for corner in corners:
        dotted = corner[0] * axis[0] + corner[1] * axis[1]
        if best_min is None or dotted < best_min:
            best_min = dotted
        if best_max is None or dotted > best_max:
            best_max = dotted
    return best_min, best_max


def footprints_clear(corners_a, corners_b, min_gap):
    """True when two convex footprints are at least min_gap apart in plan.

    The test uses edge normals. A passing pair is at least min_gap apart.
    An overlapping pair fails, including when min_gap is 0.
    """
    axes = _edge_normals(corners_a)
    axes.extend(_edge_normals(corners_b))
    if not axes:
        return False
    best = None
    for axis in axes:
        a0, a1 = _project_interval(corners_a, axis)
        b0, b1 = _project_interval(corners_b, axis)
        gap = projection_gap(a0, a1, b0, b1)
        if best is None or gap > best:
            best = gap
    return best + FIT_TOL_MM >= float(min_gap)


def mass_footprint(origin, x_axis, width, depth, side):
    """Plan corners of one mass. origin is the center of the edge on the curve.

    side +1 extends the depth to the left of x_axis. side -1 extends it to
    the right. width runs along x_axis, centered on origin.
    """
    half_width = 0.5 * float(width)
    depth = float(depth)
    side = 1.0 if float(side) >= 0.0 else -1.0
    y_axis = (side * -x_axis[1], side * x_axis[0])
    corners = []
    for along, across in (
        (-half_width, 0.0),
        (half_width, 0.0),
        (half_width, depth),
        (-half_width, depth),
    ):
        corners.append((
            origin[0] + along * x_axis[0] + across * y_axis[0],
            origin[1] + along * x_axis[1] + across * y_axis[1],
        ))
    return corners


def _require_rhino():
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")


def _as_brep(mass):
    """One brep. A one-item list is unwrapped. An extrusion is converted."""
    _require_rhino()
    mass = _unwrap_item(mass)
    if mass is None:
        return None
    if isinstance(mass, (list, tuple)):
        raise ValueError("wire one brep; join the mass first")
    if hasattr(mass, "DuplicateBrep"):
        return mass
    to_brep = getattr(mass, "ToBrep", None)
    if callable(to_brep):
        brep = to_brep()
        if brep is not None:
            return brep
    raise ValueError("mass must be a brep")


def _as_curve(curve):
    """One curve. A list of segments is joined into one polycurve."""
    _require_rhino()
    if curve is None:
        return None
    if isinstance(curve, (list, tuple)):
        segments = []
        for item in curve:
            if item is not None:
                segments.append(item)
        if len(segments) == 0:
            return None
        if len(segments) == 1:
            return segments[0]
        joined = RG.Curve.JoinCurves(segments, JOIN_TOL_MM)
        if joined is None or len(joined) != 1:
            raise ValueError("curve segments did not join into one curve")
        return joined[0]
    return curve


def _mass_box(brep):
    """World-axis bounding box. Width is the world-X size."""
    _require_rhino()
    box = brep.GetBoundingBox(True)
    if box is None or not box.IsValid:
        raise ValueError("mass bounding box is invalid")
    width = float(box.Max.X) - float(box.Min.X)
    depth = float(box.Max.Y) - float(box.Min.Y)
    if width <= FIT_TOL_MM:
        raise ValueError(
            "mass world-X size must be > 0, got {0}. Align the along-curve side with world X.".format(
                width
            )
        )
    if depth <= FIT_TOL_MM:
        raise ValueError(
            "mass world-Y size must be > 0, got {0}. World Y is the depth off the curve.".format(
                depth
            )
        )
    return box, width


def _push_sample(points, distances, point, distance):
    """Append a sample. Skip a point that repeats the previous one."""
    point = _point3(point)
    distance = float(distance)
    if not points:
        points.append(point)
        distances.append(0.0)
        return
    if distance <= distances[-1] + FIT_TOL_MM and _dist3(points[-1], point) <= FIT_TOL_MM:
        return
    if distance <= distances[-1]:
        return
    points.append(point)
    distances.append(distance)


def _path_from_curve(curve):
    """Sample the curve so gap fitting can run on arc length."""
    _require_rhino()
    closed = bool(curve.IsClosed)
    if curve.IsPolyline():
        success, polyline = curve.TryGetPolyline()
        if success and polyline is not None and polyline.Count >= 2:
            raw = []
            for index in range(polyline.Count):
                raw.append(_point_tuple(polyline[index]))
            return path_from_points(raw, closed)
    segments = curve.DuplicateSegments()
    if not segments:
        segments = [curve]
    points = []
    distances = []
    cursor = 0.0
    for segment in segments:
        seg_len = float(segment.GetLength())
        if seg_len <= FIT_TOL_MM:
            continue
        is_linear = getattr(segment, "IsLinear", None)
        linear = bool(is_linear()) if callable(is_linear) else False
        if linear:
            if not points:
                _push_sample(
                    points, distances, _point_tuple(segment.PointAtStart), cursor
                )
            _push_sample(
                points,
                distances,
                _point_tuple(segment.PointAtEnd),
                cursor + seg_len,
            )
        else:
            steps = int(math.ceil(seg_len / CURVE_SAMPLE_MM))
            if steps < 1:
                steps = 1
            for step in range(steps + 1):
                dist_on_seg = seg_len * float(step) / float(steps)
                if step == 0 and points:
                    continue
                parameter = _parameter_at_length(segment, dist_on_seg, seg_len)
                _push_sample(
                    points,
                    distances,
                    _point_tuple(segment.PointAt(parameter)),
                    cursor + dist_on_seg,
                )
        cursor += seg_len
    if len(points) < 2:
        raise ValueError("curve sample needs two points")
    return PolyPath(distances, points, closed)


def _point_tuple(point):
    return (float(point.X), float(point.Y), float(point.Z))


def _parameter_at_length(curve, distance, length):
    """Curve parameter at an arc length measured from the start."""
    if distance <= FIT_TOL_MM:
        return curve.Domain.T0
    if distance >= length - FIT_TOL_MM:
        return curve.Domain.T1
    found, parameter = curve.LengthParameter(distance)
    if not found:
        raise ValueError("no curve parameter at distance {0}".format(distance))
    return parameter


def _orient_brep(brep, box, point, axes):
    """Copy the mass so its minimum-Y face lies on the curve and world X follows the tangent."""
    _require_rhino()
    center_x = 0.5 * (float(box.Min.X) + float(box.Max.X))
    edge_y = float(box.Min.Y)
    base_z = float(box.Min.Z)
    source = RG.Plane(
        RG.Point3d(center_x, edge_y, base_z),
        RG.Vector3d(_WORLD_X[0], _WORLD_X[1], _WORLD_X[2]),
        RG.Vector3d(_WORLD_Y[0], _WORLD_Y[1], _WORLD_Y[2]),
    )
    x_axis, y_axis = axes
    target = RG.Plane(
        RG.Point3d(float(point.X), float(point.Y), float(point.Z)),
        RG.Vector3d(x_axis[0], x_axis[1], x_axis[2]),
        RG.Vector3d(y_axis[0], y_axis[1], y_axis[2]),
    )
    if not source.IsValid or not target.IsValid:
        raise ValueError("could not build a placement plane")
    xform = RG.Transform.PlaneToPlane(source, target)
    copy = brep.DuplicateBrep()
    if copy is None:
        raise ValueError("could not duplicate the mass")
    if not copy.Transform(xform):
        raise ValueError("could not place the mass")
    return copy


def _mirror_across_edge(brep, point, x_axis):
    """Reflect the mass across the vertical plane along the curve tangent."""
    _require_rhino()
    origin = RG.Point3d(float(point.X), float(point.Y), float(point.Z))
    along = RG.Vector3d(x_axis[0], x_axis[1], x_axis[2])
    up = RG.Vector3d(0.0, 0.0, 1.0)
    mirror_plane = RG.Plane(origin, along, up)
    if not mirror_plane.IsValid:
        raise ValueError("could not build the flip plane")
    if not brep.Transform(RG.Transform.Mirror(mirror_plane)):
        raise ValueError("could not flip the mass")
    return brep


def array_mass_along_curve(mass, curve, gap, flip):
    """Copy the mass along the curve. Returns breps, count, and the equal gap."""
    _require_rhino()
    brep = _as_brep(mass)
    path = _as_curve(curve)
    if brep is None or path is None:
        raise ValueError("mass and curve are required")
    requested = gap_width(gap, GAP_MM)
    side = side_sign(flip)
    on_other_side = side < 0.0
    box, width = _mass_box(brep)
    depth = float(box.Max.Y) - float(box.Min.Y)
    guide = _path_from_curve(path)
    length = float(guide.length)
    closed = bool(path.IsClosed)
    guide.closed = closed
    ranked = equal_gap_candidates(guide, width, requested, closed)
    if not ranked:
        raise ValueError("curve cannot hold the mass")
    chosen = None
    actual_gap = None
    closest_frames = None
    closest_gap = None
    half_width = 0.5 * width
    for index in range(len(ranked)):
        _count, gap_value, stations = ranked[index]
        frames = []
        corners = []
        for station in stations:
            point, axis = frame_at(guide, station, half_width, length)
            frames.append((station, point, axis))
            corners.append(
                mass_footprint((point[0], point[1]), axis, width, depth, side)
            )
        if index == 0:
            closest_frames = frames
            closest_gap = gap_value
        if not any_footprints_overlap(corners):
            chosen = frames
            actual_gap = gap_value
            break
    if chosen is None:
        chosen = closest_frames
        actual_gap = closest_gap
        print(
            "The closest equal gaps still let some masses meet. Gap {0:.3f} mm.".format(
                actual_gap
            )
        )
    copies = []
    for _station, point, axis in chosen:
        x_axis = (axis[0], axis[1], 0.0)
        y_axis = (-axis[1], axis[0], 0.0)
        point3d = RG.Point3d(float(point[0]), float(point[1]), float(point[2]))
        copy = _orient_brep(brep, box, point3d, (x_axis, y_axis))
        if on_other_side:
            copy = _mirror_across_edge(copy, point3d, x_axis)
        copies.append(copy)
    end_open = (not closed) and len(chosen) < 2 and (
        chosen[-1][0] + half_width < length - FIT_TOL_MM
    )
    return (
        copies,
        len(copies),
        actual_gap,
        width,
        requested,
        length,
        closed,
        on_other_side,
        end_open,
    )


def _fail(message):
    print(message)
    print("Name inputs: {0}".format(_INPUT_NAMES))
    return None, None


def _self_check_array_mass_along_curve():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Gap fitting: ends stay occupied, and the gap is the closest feasible value."""
    assert gap_width(None, 6000.0) == 6000.0
    assert gap_width([], 6000.0) == 6000.0
    assert gap_width(12.5, 6000.0) == 12.5
    assert gap_width([0.0], 6000.0) == 0.0
    assert side_sign(None) == 1.0
    assert side_sign([]) == 1.0
    assert side_sign(False) == 1.0
    assert side_sign(True) == -1.0
    assert side_sign(0) == 1.0
    assert side_sign(1) == -1.0
    assert abs(center_offset_from_curve(0.0, 10.0, False) - 5.0) < 1e-9
    assert abs(center_offset_from_curve(0.0, 10.0, True) + 5.0) < 1e-9
    assert abs(center_offset_from_curve(0.0, 10.0, None) - 5.0) < 1e-9
    assert abs(heading_angle_degrees((1.0, 0.0), (1.0, 0.0))) < 1e-9
    assert abs(heading_angle_degrees((1.0, 0.0), (0.0, 1.0)) - 90.0) < 1e-6
    assert abs(heading_angle_degrees((1.0, 0.0), (-1.0, 0.0)) - 180.0) < 1e-6
    assert abs(heading_angle_degrees((1.0, 0.0), (1.0, 1.0)) - 45.0) < 1e-6
    assert travel_sample_distance(50.0, 10.0, 100.0, 0.0, 0.0, False) == 50.0
    assert travel_sample_distance(50.0, 10.0, 100.0, 10.0, 80.0, True) == 40.0
    assert travel_sample_distance(50.0, 10.0, 100.0, 80.0, 10.0, True) == 60.0
    assert travel_sample_distance(50.0, 10.0, 100.0, 45.0, 45.0, True) == 40.0
    assert travel_sample_distance(5.0, 10.0, 100.0, 10.0, 80.0, True) == 0.0
    assert travel_sample_distance(95.0, 10.0, 100.0, 80.0, 10.0, True) == 100.0
    assert abs(uniform_gap(100.0, 20.0, 3, False) - 20.0) < 1e-9
    assert abs(uniform_gap(100.0, 20.0, 4, False) - (20.0 / 3.0)) < 1e-9
    assert uniform_gap(50.0, 40.0, 1, False) == 0.0
    ranked = ranked_uniform_counts(100.0, 20.0, 10.0, False)
    assert ranked[0][0] == 4
    assert abs(ranked[0][1] - (20.0 / 3.0)) < 1e-9
    assert [count for count, _gap in ranked] == [4, 3, 5, 2]
    stations = _center_stations(ranked[0][0], 20.0, ranked[0][1])
    assert abs(stations[0] - 10.0) < 1e-6
    assert abs(stations[-1] - 90.0) < 1e-6
    gaps = []
    for index in range(len(stations) - 1):
        gaps.append((stations[index + 1] - stations[index]) - 20.0)
    assert abs(gaps[0] - gaps[1]) < 1e-6
    assert abs(gaps[1] - gaps[2]) < 1e-6
    straight_a = mass_footprint((0.0, 0.0), (1.0, 0.0), 20.0, 10.0, 1.0)
    straight_b = mass_footprint((30.0, 0.0), (1.0, 0.0), 20.0, 10.0, 1.0)
    assert footprints_clear(straight_a, straight_b, 10.0)
    assert not footprints_clear(straight_a, straight_b, 10.2)
    overlap_b = mass_footprint((15.0, 0.0), (1.0, 0.0), 20.0, 10.0, 1.0)
    assert not footprints_clear(straight_a, overlap_b, 0.0)
    assert any_footprints_overlap([straight_a, overlap_b])
    assert not any_footprints_overlap([straight_a, straight_b])
    corner_hit = mass_footprint((12.0, 0.0), (0.0, 1.0), 20.0, 10.0, 1.0)
    assert not footprints_clear(straight_a, corner_hit, 0.0)
    corner_clear = mass_footprint((40.0, 0.0), (0.0, 1.0), 20.0, 10.0, 1.0)
    assert footprints_clear(straight_a, corner_clear, 10.0)
    assert not footprints_clear(straight_a, corner_clear, 25.0)
    assert abs(projection_gap(0.0, 10.0, 16.0, 26.0) - 6.0) < 1e-9
    assert projection_gap(0.0, 10.0, 4.0, 12.0) < 0.0
    try:
        center_offset_from_curve(3.0, 3.0, False)
    except ValueError:
        pass
    else:
        raise AssertionError("zero depth should fail")
    try:
        gap_width(-1.0, 6000.0)
    except ValueError:
        pass
    else:
        raise AssertionError("negative gap should fail")

    count, actual, stations = array_stations(100.0, 20.0, 20.0, False)
    assert count == 3
    assert abs(actual - 20.0) < 1e-6
    assert abs(stations[0] - 10.0) < 1e-6
    assert abs(stations[-1] - 90.0) < 1e-6
    assert abs((stations[-1] + 10.0) - 100.0) < 1e-6

    # Requested 10. Three masses leave 16.75; four leave 4.5. Four is closer.
    count, actual, stations = array_stations(93.5, 20.0, 10.0, False)
    assert count == 4
    assert abs(actual - 4.5) < 1e-6
    assert abs(stations[0] - 10.0) < 1e-6
    assert abs((stations[-1] + 10.0) - 93.5) < 1e-6

    # Equal gap error keeps the smaller count: 16 and 4 are both 6 away from 10.
    count, actual, stations = array_stations(92.0, 20.0, 10.0, False)
    assert count == 3
    assert abs(actual - 16.0) < 1e-6

    count, actual, stations = array_stations(100.0, 25.0, 0.0, False)
    assert count == 4
    assert abs(actual) < 1e-6
    assert abs(stations[0] - 12.5) < 1e-6
    assert abs(stations[-1] - 87.5) < 1e-6

    # Requested gap is larger than the curve can hold, so two masses take the leftover.
    count, actual, stations = array_stations(100.0, 20.0, 1000.0, False)
    assert count == 2
    assert abs(actual - 60.0) < 1e-6
    assert abs(stations[0] - 10.0) < 1e-6
    assert abs(stations[-1] - 90.0) < 1e-6

    # Gap of 0 cannot pack a fourth 30-wide mass into 100, so three masses leave 5.
    count, actual, _stations = array_stations(100.0, 30.0, 0.0, False)
    assert count == 3
    assert abs(actual - 5.0) < 1e-6

    count, actual, stations = array_stations(50.0, 40.0, 5.0, False)
    assert count == 1
    assert abs(actual) < 1e-6
    assert abs(stations[0] - 20.0) < 1e-6

    try:
        array_stations(10.0, 20.0, 5.0, False)
    except ValueError:
        pass
    else:
        raise AssertionError("short curve should fail")

    count, actual, stations = array_stations(100.0, 25.0, 0.0, True)
    assert count == 4
    assert abs(actual) < 1e-6
    assert len(stations) == 4
    assert abs(stations[0] - 12.5) < 1e-6
    assert abs(stations[-1] - 87.5) < 1e-6

    # Closed loop: three masses leave 13.333, four leave 5. Three is closer to 10.
    count, actual, stations = array_stations(100.0, 20.0, 10.0, True)
    assert count == 3
    assert abs(actual - (100.0 / 3.0 - 20.0)) < 1e-6
    assert abs(stations[0] - 10.0) < 1e-6
    pitch = 20.0 + actual
    assert abs((stations[-1] + 10.0 + actual) - 100.0) < 1e-6
    assert abs(stations[1] - (stations[0] + pitch)) < 1e-6

    straight = path_from_points([(0.0, 0.0, 0.0), (100.0, 0.0, 0.0)])
    fitted = equal_gap_candidates(straight, 20.0, 10.0, False)
    assert fitted[0][0] == 4
    assert abs(fitted[0][1] - (20.0 / 3.0)) < GAP_EQUAL_TOL_MM
    assert abs(fitted[0][2][0] - 10.0) < GAP_EQUAL_TOL_MM
    assert abs(fitted[0][2][-1] - 90.0) < GAP_EQUAL_TOL_MM
    straight_gaps = facing_gaps(straight, fitted[0][2], 20.0, straight.length, False)
    assert max(straight_gaps) - min(straight_gaps) < GAP_EQUAL_TOL_MM

    fitted = equal_gap_candidates(straight, 20.0, 1000.0, False)
    assert fitted[0][0] == 2
    assert abs(fitted[0][2][0] - 10.0) < GAP_EQUAL_TOL_MM
    assert abs(fitted[0][2][-1] - 90.0) < GAP_EQUAL_TOL_MM

    short = path_from_points([(0.0, 0.0, 0.0), (93.5, 0.0, 0.0)])
    fitted = equal_gap_candidates(short, 20.0, 10.0, False)
    assert fitted[0][0] == 4
    assert abs(fitted[0][1] - 4.5) < GAP_EQUAL_TOL_MM
    assert abs(fitted[0][2][-1] - (93.5 - 10.0)) < GAP_EQUAL_TOL_MM

    tie = path_from_points([(0.0, 0.0, 0.0), (92.0, 0.0, 0.0)])
    fitted = equal_gap_candidates(tie, 20.0, 10.0, False)
    assert fitted[0][0] == 3
    assert abs(fitted[0][1] - 16.0) < GAP_EQUAL_TOL_MM

    elbow = path_from_points(
        [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0)]
    )
    arc_gap = uniform_gap(elbow.length, 20.0, 7, False)
    arc_stations = _center_stations(7, 20.0, arc_gap)
    arc_openings = facing_gaps(elbow, arc_stations, 20.0, elbow.length, False)
    arc_spread = max(arc_openings) - min(arc_openings)
    assert arc_spread > 5.0
    fitted = equal_gap_candidates(elbow, 20.0, 10.0, False)
    assert fitted[0][0] == 8
    assert abs(fitted[0][1] - 10.0) > 1.0
    assert abs(fitted[0][2][0] - 10.0) < GAP_EQUAL_TOL_MM
    assert abs(fitted[0][2][-1] - (elbow.length - 10.0)) < GAP_EQUAL_TOL_MM
    elbow_gaps = facing_gaps(elbow, fitted[0][2], 20.0, elbow.length, False)
    elbow_spread = max(elbow_gaps) - min(elbow_gaps)
    assert elbow_spread < GAP_EQUAL_TOL_MM
    assert elbow_spread < arc_spread
    for opening in elbow_gaps:
        assert abs(opening - fitted[0][1]) < GAP_EQUAL_TOL_MM

    square = path_from_points(
        [
            (0.0, 0.0, 0.0),
            (40.0, 0.0, 0.0),
            (40.0, 40.0, 0.0),
            (0.0, 40.0, 0.0),
        ],
        closed=True,
    )
    fitted = equal_gap_candidates(square, 20.0, 0.0, True)
    assert fitted[0][0] == 8
    assert abs(fitted[0][1]) < GAP_EQUAL_TOL_MM
    loop_gaps = facing_gaps(square, fitted[0][2], 20.0, square.length, True)
    assert len(loop_gaps) == 8
    assert max(loop_gaps) - min(loop_gaps) < GAP_EQUAL_TOL_MM


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global GAP_MM, FIT_TOL_MM, JOIN_TOL_MM, TANGENT_NUDGE_MM, CURVE_SAMPLE_MM
    GAP_MM = GAP_MM * scale
    FIT_TOL_MM = FIT_TOL_MM * scale
    JOIN_TOL_MM = JOIN_TOL_MM * scale
    TANGENT_NUDGE_MM = TANGENT_NUDGE_MM * scale
    CURVE_SAMPLE_MM = CURVE_SAMPLE_MM * scale
    return scale


def _run_ghpython(mass, curve, gap, flip):
    """GHPython body. Prints the fitted gap. Returns Nones when an input is missing."""
    _apply_document_mm_defaults()
    if _empty(mass) or _empty(curve):
        return _fail("mass and curve are required")
    try:
        (
            copies,
            count,
            actual_gap,
            width,
            requested,
            length,
            closed,
            on_other_side,
            end_open,
        ) = array_mass_along_curve(mass, curve, gap, flip)
    except ValueError as err:
        return _fail(str(err))
    side_name = "right" if on_other_side else "left"
    print(
        "Placed {0} masses on the {1} side of the curve. Mass width {2:.3f} mm. Curve length {3:.3f} mm. Gap {4:.3f} mm (requested {5:.3f} mm).".format(
            count, side_name, width, length, actual_gap, requested
        )
    )
    ends_occupied = closed or count >= 2 or abs(length - width) <= FIT_TOL_MM
    if not ends_occupied:
        print(
            "The curve fits one mass. A second mass would overlap, so the end is empty."
        )
    elif end_open:
        print("The curve end is open so neighboring masses keep a clear gap.")
    elif closed:
        print("Closed curve: one mass sits on the start, and the gap continues around the loop.")
    return copies, count


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        breps, count = _run_ghpython(mass, curve, gap, flip)  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        breps = None
        count = None
elif __name__ == "__main__":
    _self_check_array_mass_along_curve()
    print("self-check passed")
