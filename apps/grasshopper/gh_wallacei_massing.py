# -*- coding: utf-8 -*-
"""Wallacei 3D massing from a site boundary and per-control-floor genes.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Same footprint rules as gh_wallacei_footprint.py: the site polygon is split
into (sides * divisions) control points, each moved by an X gene and a Y gene
in the working plane, then rotated about the center axis. Points that fall
outside the site are pulled back along the ray from the center axis.

Control floors are spaced evenly from the ground to the roof. Each one has
its own X list, Y list, rotation, and separate X and Y sizes. A second X and Y, one value per
control floor, slides that floor's center off the axis. center_scale
multiplies those -1..1 genes. Floors between controls morph from a
straight join (smooth 0) to a curve through the controls (smooth 1). Sizes may
differ. One extra scale about the center axis is solved so the sum of the
occupiable floor areas equals gfa. No floor exceeds coverage times the site
area. The roof outline shapes the top of the facade and is not a floor area.

Gene order is bottom control first. Each outline block has
(sides * divisions) values, in the same clockwise-from-+X order as
gh_wallacei_footprint.py. A 4-sided site, divisions 3, and 5 control floors
needs 60 outline X genes, 60 outline Y genes, 5 rotations, 5 size X genes,
5 size Y genes, 5 center X genes, and 5 center Y genes.

Inputs (rename in the component; Type Hint / Access):
  axis            Curve / Item   - center axis (rotation and scale pivot)
  plane           Plane / Item   - working plane (offset XY, +X, and up)
  boundary        Curve / Item   - closed site polygon (one segment per side)
  x_offset        float / List   - X genes, -1 to 1, bottom control first
  y_offset        float / List   - Y genes, -1 to 1, bottom control first
  offset_scale    float / Item   - multiplies each X and Y gene (default 1)
  rotation        float / List   - degrees per control floor, bottom first
  size_x          float / List   - plane-X scale per control floor, bottom first (default 1)
  size_y          float / List   - plane-Y scale per control floor, bottom first (default 1)
  center_x        float / List   - center shift genes, -1 to 1, one per control floor (default 0)
  center_y        float / List   - center shift genes, -1 to 1, one per control floor (default 0)
  center_scale    float / Item   - multiplies each center X and Y gene (default 1)
  gfa             float / Item   - target total floor area (document units^2)
  coverage        float / Item   - max site coverage, fraction 0 to 1 or percent 1 to 100
  floors          int / Item     - occupiable floor count
  floor_height    float / Item   - storey height (default 4000 document units)
  control_floors  int / Item     - vertical controls, including ground and roof
  divisions       int / Item     - equal segments on each side
  smooth          float / Item  - 0 straight between controls, 1 curved (default 0)
  interp          bool / Item   - True builds control curves with InterpCrv (default False)
  interp_degree   int / Item    - InterpCrv degree (default 3)

Outputs (rename in the component):
  floorplates     - one closed curve per occupiable floor, ground upward
  area_per_floor  - area of each floorplate, same order
  total_area      - sum of area_per_floor (matches gfa when the site allows it)
  facade          - mesh of the vertical faces only
  control_curves  - one closed curve per control floor, ground upward. Polyline, or InterpCrv when interp is True

Positive rotation is counter-clockwise about the plane Z axis.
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


DEFAULT_OFFSET_SCALE = 1.0
DEFAULT_FLOOR_HEIGHT_MM = 4000.0
DEFAULT_INTERP_DEGREE = 3
SCALE_FIT_MAX = 64.0
SCALE_FIT_STEPS = 40
COVERAGE_TOL = 1e-4
FULL_TURN_RAD = 2.0 * math.pi
TOL_MM = 1e-6
SMOOTH_STEPS = 4


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, scale):
    return (a[0] * scale, a[1] * scale, a[2] * scale)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(vector):
    length = _length(vector)
    if length <= TOL_MM:
        raise ValueError("plane axis has zero length")
    return _mul(vector, 1.0 / length)


def _near(a, b):
    return _length(_sub(a, b)) <= TOL_MM


def _flatten_floats(values):
    """Float list. Unwraps a Grasshopper tree via .Branches."""
    if values is None:
        return []
    branches = getattr(values, "Branches", None)
    if branches is not None and not isinstance(values, (list, tuple, str)):
        out = []
        for branch in branches:
            out.extend(_flatten_floats(list(branch)))
        return out
    if isinstance(values, (list, tuple)):
        out = []
        for item in values:
            out.extend(_flatten_floats(item))
        return out
    return [float(values)]


def _as_whole(value, name):
    """Integer >= 1. Empty wire is missing."""
    if value is None or value == []:
        return None
    number = float(value)
    whole = int(round(number))
    if abs(number - whole) > TOL_MM or whole < 1:
        raise ValueError("{0} must be an integer >= 1, got {1}".format(name, value))
    return whole


def _control_sizes(values, control_floors, name):
    """Positive scale per control floor. Empty wire uses 1. One value is repeated."""
    if values is None or values == []:
        return [1.0] * control_floors
    scales = _flatten_floats(values)
    if len(scales) == 1 and control_floors > 1:
        scales = scales * control_floors
    if len(scales) != control_floors:
        raise ValueError(
            "{0} count ({1}) must equal control floors ({2})".format(
                name, len(scales), control_floors
            )
        )
    for scale in scales:
        if scale <= 0.0:
            raise ValueError("{0} must be > 0, got {1}".format(name, scale))
    return scales


def _center_shifts(values, control_floors, name):
    """One -1..1 gene per control floor. Empty wire is no shift. One value is repeated."""
    if values is None or values == []:
        return [0.0] * control_floors
    shifts = _flatten_floats(values)
    if len(shifts) == 1 and control_floors > 1:
        shifts = shifts * control_floors
    if len(shifts) != control_floors:
        raise ValueError(
            "{0} count ({1}) must equal control floors ({2})".format(
                name, len(shifts), control_floors
            )
        )
    return shifts


def _offset_scale(value):
    """Multiplier for the -1..1 X/Y genes. Empty wire uses DEFAULT_OFFSET_SCALE."""
    if value is None or value == []:
        return DEFAULT_OFFSET_SCALE
    return float(value)


def _as_gfa(value):
    """Target total floor area. Empty wire is missing."""
    if value is None or value == []:
        return None
    number = float(value)
    if number <= 0.0:
        raise ValueError("gfa must be > 0, got {0}".format(value))
    return number


def _coverage_ratio(value):
    """Max fraction of the site area on one floor. 0.4 and 40 both mean 40 percent."""
    if value is None or value == []:
        return None
    number = float(value)
    if number > 1.0 and number <= 100.0:
        number = number / 100.0
    if number <= 0.0 or number > 1.0:
        raise ValueError(
            "coverage must be a fraction from 0 to 1, or a percent from 1 to 100, got {0}".format(
                value
            )
        )
    return number


def _floor_height_mm(value):
    """Storey height in document units. Empty wire uses DEFAULT_FLOOR_HEIGHT_MM."""
    if value is None or value == []:
        return DEFAULT_FLOOR_HEIGHT_MM
    number = float(value)
    if number <= 0.0:
        raise ValueError("floor_height must be > 0, got {0}".format(value))
    return number


def _plane_uv(point, origin, x_axis, y_axis):
    delta = _sub(point, origin)
    return (_dot(delta, x_axis), _dot(delta, y_axis))


def _signed_area(points, origin, x_axis, y_axis):
    """Shoelace in the working plane. Positive is counter-clockwise."""
    area = 0.0
    count = len(points)
    for i in range(count):
        u1, v1 = _plane_uv(points[i], origin, x_axis, y_axis)
        u2, v2 = _plane_uv(points[(i + 1) % count], origin, x_axis, y_axis)
        area += u1 * v2 - u2 * v1
    return 0.5 * area


def _open_ring(points):
    """Drop a repeated closing corner. Need 3 corners."""
    corners = [(float(p[0]), float(p[1]), float(p[2])) for p in points]
    if len(corners) >= 2 and _near(corners[0], corners[-1]):
        corners = corners[:-1]
    if len(corners) < 3:
        raise ValueError(
            "site boundary needs at least 3 corners, got {0}".format(len(corners))
        )
    return corners


def _clockwise_corners(corners, origin, x_axis, y_axis):
    """Walk the boundary clockwise in the working plane."""
    if _signed_area(corners, origin, x_axis, y_axis) > 0.0:
        corners = list(reversed(corners))
    if abs(_signed_area(corners, origin, x_axis, y_axis)) <= TOL_MM:
        raise ValueError("site boundary area is zero in the working plane")
    return corners


def _divide_sides(corners, divisions):
    """`divisions` points per side, including the start corner and not the end."""
    points = []
    count = len(corners)
    for i in range(count):
        start = corners[i]
        end = corners[(i + 1) % count]
        side = _sub(end, start)
        if _length(side) <= TOL_MM:
            raise ValueError("site boundary has a zero-length side at corner {0}".format(i))
        for step in range(divisions):
            t = float(step) / float(divisions)
            points.append(_add(start, _mul(side, t)))
    return points


def _start_clockwise_from_x(points, pivot, x_axis, y_axis):
    """Cyclic shift. Index 0 is the first point clockwise from plane +X."""
    best_i = 0
    best_key = None
    for i, point in enumerate(points):
        u, v = _plane_uv(point, pivot, x_axis, y_axis)
        clockwise = (-math.atan2(v, u)) % FULL_TURN_RAD
        if best_key is None or clockwise < best_key:
            best_key = clockwise
            best_i = i
    return points[best_i:] + points[:best_i]


def _axis_pivot(axis_a, axis_b, origin, normal):
    """Intersection of the infinite center axis with the working plane.

    A axis parallel to the plane uses the axis midpoint projected onto the plane.
    """
    direction = _sub(axis_b, axis_a)
    if _length(direction) <= TOL_MM:
        raise ValueError("center axis has zero length")
    denom = _dot(direction, normal)
    if abs(denom) <= TOL_MM:
        mid = _mul(_add(axis_a, axis_b), 0.5)
        dist = _dot(_sub(mid, origin), normal)
        return _sub(mid, _mul(normal, dist))
    t = _dot(_sub(origin, axis_a), normal) / denom
    return _add(axis_a, _mul(direction, t))


def _to_uvw(point, origin, x_axis, y_axis, z_axis):
    delta = _sub(point, origin)
    return (_dot(delta, x_axis), _dot(delta, y_axis), _dot(delta, z_axis))


def _from_uvw(uvw, origin, x_axis, y_axis, z_axis):
    return _add(
        origin,
        _add(_add(_mul(x_axis, uvw[0]), _mul(y_axis, uvw[1])), _mul(z_axis, uvw[2])),
    )


def _closest_on_ring(point, ring):
    """Closest point on the site ring. Used when the center ray misses the boundary."""
    best = ring[0]
    best_d = None
    count = len(ring)
    for i in range(count):
        a = ring[i]
        b = ring[(i + 1) % count]
        sx = b[0] - a[0]
        sy = b[1] - a[1]
        denom = sx * sx + sy * sy
        t = 0.0
        if denom > TOL_MM:
            t = ((point[0] - a[0]) * sx + (point[1] - a[1]) * sy) / denom
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        hit = (a[0] + t * sx, a[1] + t * sy, a[2] + t * (b[2] - a[2]))
        dist = (hit[0] - point[0]) ** 2 + (hit[1] - point[1]) ** 2
        if best_d is None or dist < best_d:
            best_d = dist
            best = hit
    return best


def _clamp_to_ray(point, pivot, site):
    """Keep point, or the site hit on the ray from the pivot toward that point."""
    dx = point[0] - pivot[0]
    dy = point[1] - pivot[1]
    dw = point[2] - pivot[2]
    if dx * dx + dy * dy <= TOL_MM * TOL_MM:
        return point
    best_t = None
    count = len(site)
    for i in range(count):
        a = site[i]
        b = site[(i + 1) % count]
        sx = b[0] - a[0]
        sy = b[1] - a[1]
        denom = dx * sy - dy * sx
        if abs(denom) <= TOL_MM:
            continue
        t = ((a[0] - pivot[0]) * sy - (a[1] - pivot[1]) * sx) / denom
        s = ((a[0] - pivot[0]) * dy - (a[1] - pivot[1]) * dx) / denom
        if t > TOL_MM and -TOL_MM <= s <= 1.0 + TOL_MM:
            if best_t is None or t < best_t:
                best_t = t
    if best_t is None:
        return _closest_on_ring(point, site)
    if best_t >= 1.0:
        return point
    return (pivot[0] + best_t * dx, pivot[1] + best_t * dy, pivot[2] + best_t * dw)


def _clamp_to_site(points, site, pivot, origin, x_axis, y_axis, z_axis):
    """One output point per control point. Outside points stop on the site boundary."""
    site_uv = [_to_uvw(point, origin, x_axis, y_axis, z_axis) for point in site]
    pivot_uv = _to_uvw(pivot, origin, x_axis, y_axis, z_axis)
    clamped = []
    for point in points:
        uv = _to_uvw(point, origin, x_axis, y_axis, z_axis)
        hit = _clamp_to_ray(uv, pivot_uv, site_uv)
        clamped.append(_from_uvw(hit, origin, x_axis, y_axis, z_axis))
    return clamped


def _offset_xy(point, dx, dy, x_axis, y_axis):
    return _add(point, _add(_mul(x_axis, dx), _mul(y_axis, dy)))


def _rotate_scale(point, pivot, x_axis, y_axis, z_axis, rotation_deg, scale, scale_y=None):
    """In-plane rotation (CCW degrees) and plane-X / plane-Y scale about the pivot."""
    if scale_y is None:
        scale_y = scale
    delta = _sub(point, pivot)
    u = _dot(delta, x_axis)
    v = _dot(delta, y_axis)
    w = _dot(delta, z_axis)
    rad = math.radians(rotation_deg)
    c = math.cos(rad)
    s = math.sin(rad)
    u2 = (c * u - s * v) * scale
    v2 = (s * u + c * v) * scale_y
    return _add(pivot, _add(_add(_mul(x_axis, u2), _mul(y_axis, v2)), _mul(z_axis, w)))


def _control_genes(x_offsets, y_offsets, rotations, control_floors, divisions, side_count):
    """Split flat gene lists into one block per control floor, bottom first."""
    x_list = _flatten_floats(x_offsets)
    y_list = _flatten_floats(y_offsets)
    rotation_list = _flatten_floats(rotations)
    if len(rotation_list) != control_floors:
        raise ValueError(
            "rotation count ({0}) must equal control floors ({1})".format(
                len(rotation_list), control_floors
            )
        )
    bad = []
    if control_floors == 0 or len(x_list) % control_floors != 0:
        bad.append("X offset count ({0})".format(len(x_list)))
    if control_floors == 0 or len(y_list) % control_floors != 0:
        bad.append("Y offset count ({0})".format(len(y_list)))
    if bad:
        raise ValueError(
            "{0} cannot be divided by control floors ({1})".format(
                " and ".join(bad), control_floors
            )
        )
    x_per = len(x_list) // control_floors
    y_per = len(y_list) // control_floors
    bad = []
    if divisions == 0 or x_per % divisions != 0:
        bad.append("X offset count ({0})".format(len(x_list)))
    if divisions == 0 or y_per % divisions != 0:
        bad.append("Y offset count ({0})".format(len(y_list)))
    if bad:
        raise ValueError(
            "{0} cannot be divided by divisions per side ({1})".format(
                " and ".join(bad), divisions
            )
        )
    point_count = side_count * divisions
    if x_per != point_count or y_per != point_count:
        raise ValueError(
            "X offset count ({0}) and Y offset count ({1}) must equal "
            "control floors * control points ({2} = {3} controls * {4} sides * {5} divisions)".format(
                len(x_list), len(y_list), control_floors * point_count,
                control_floors, side_count, divisions,
            )
        )
    x_blocks = []
    y_blocks = []
    for index in range(control_floors):
        start = index * point_count
        end = start + point_count
        x_blocks.append(x_list[start:end])
        y_blocks.append(y_list[start:end])
    return x_blocks, y_blocks, rotation_list


def _sample_parameters(floors, control_floors):
    """Heights as 0 at the ground and 1 at the roof. Floors, roof, and controls."""
    tagged = []
    for index in range(floors):
        tagged.append((float(index) / float(floors), "floor"))
    tagged.append((1.0, "roof"))
    span = control_floors - 1
    if span < 1:
        span = 1
    for index in range(control_floors):
        tagged.append((float(index) / float(span), "control"))
    tagged.sort(key=lambda item: item[0])
    merged = []
    for param, kind in tagged:
        if merged and abs(merged[-1][0] - param) <= 1e-9:
            merged[-1][1].append(kind)
        else:
            merged.append([param, [kind]])
    return merged


def _smooth_amount(value):
    """0 is a straight morph, 1 is a curve through the controls. Empty wire is 0."""
    if value is None or value == []:
        return 0.0
    number = float(value)
    if number < 0.0 or number > 1.0:
        raise ValueError("smooth must be from 0 to 1, got {0}".format(value))
    return number


def _segment_index(controls, param):
    """Segment and fraction along control outlines. param 0 is the bottom."""
    count = len(controls)
    if count == 1 or param <= 0.0:
        return 0, 0.0, True
    if param >= 1.0:
        return count - 1, 0.0, True
    pos = param * float(count - 1)
    index = int(pos)
    if index >= count - 1:
        return count - 1, 0.0, True
    return index, pos - float(index), False


def _ring_linear(controls, param):
    index, frac, pinned = _segment_index(controls, param)
    if pinned:
        return controls[index]
    start = controls[index]
    end = controls[index + 1]
    return [
        _add(_mul(a, 1.0 - frac), _mul(b, frac))
        for a, b in zip(start, end)
    ]


def _catmull_point(p0, p1, p2, p3, frac):
    """Catmull-Rom point. The curve passes through p1 and p2."""
    frac2 = frac * frac
    frac3 = frac2 * frac
    point = []
    for i in range(3):
        point.append(0.5 * (
            (2.0 * p1[i])
            + (-p0[i] + p2[i]) * frac
            + (2.0 * p0[i] - 5.0 * p1[i] + 4.0 * p2[i] - p3[i]) * frac2
            + (-p0[i] + 3.0 * p1[i] - 3.0 * p2[i] + p3[i]) * frac3
        ))
    return (point[0], point[1], point[2])


def _ring_curve(controls, param):
    index, frac, pinned = _segment_index(controls, param)
    if pinned:
        return controls[index]
    count = len(controls)
    i0 = index - 1
    if i0 < 0:
        i0 = 0
    i3 = index + 2
    if i3 > count - 1:
        i3 = count - 1
    return [
        _catmull_point(
            controls[i0][vertex], controls[index][vertex],
            controls[index + 1][vertex], controls[i3][vertex], frac,
        )
        for vertex in range(len(controls[0]))
    ]


def _ring_at(controls, param, smooth):
    """Morph between control outlines. smooth 0 is straight, 1 is Catmull-Rom."""
    linear = _ring_linear(controls, param)
    if smooth <= 0.0:
        return linear
    curved = _ring_curve(controls, param)
    if smooth >= 1.0:
        return curved
    keep = 1.0 - smooth
    return [
        _add(_mul(a, keep), _mul(b, smooth))
        for a, b in zip(linear, curved)
    ]


def _facade_parameters(params, smooth):
    """Four extra outlines in each gap when the facade is curved."""
    if smooth <= 0.0 or len(params) < 2:
        return params
    dense = []
    steps = SMOOTH_STEPS + 1
    for index in range(len(params) - 1):
        t0 = params[index][0]
        t1 = params[index + 1][0]
        dense.append(params[index])
        for step in range(1, SMOOTH_STEPS + 1):
            frac = float(step) / float(steps)
            dense.append([t0 + (t1 - t0) * frac, ["mesh"]])
    dense.append(params[-1])
    return dense


def _section_at(raw_controls, param, scale, site, pivot, origin, x_axis, y_axis, z_axis, smooth):
    """Scale a morphed outline about the pivot, then clip it to the site."""
    ring = _ring_at(raw_controls, param, smooth)
    scaled = [
        _rotate_scale(point, pivot, x_axis, y_axis, z_axis, 0.0, scale)
        for point in ring
    ]
    return _clamp_to_site(scaled, site, pivot, origin, x_axis, y_axis, z_axis)


def _mass_at_scale(
    raw_controls, params, scale, site, pivot, origin, x_axis, y_axis, z_axis, smooth,
):
    """Clipped sections, total floor area, and the largest single floor."""
    sections = []
    total = 0.0
    largest = 0.0
    for param, kinds in params:
        section = _section_at(
            raw_controls, param, scale, site, pivot, origin, x_axis, y_axis, z_axis, smooth,
        )
        sections.append(section)
        if "floor" in kinds:
            area = abs(_signed_area(section, origin, x_axis, y_axis))
            total += area
            if area > largest:
                largest = area
    return sections, total, largest


def _fit_gfa(
    raw_controls, params, site, pivot, origin, x_axis, y_axis, z_axis, gfa, floor_cap, smooth,
):
    """Binary-search the scale whose floor areas sum to gfa and stay under floor_cap."""
    tol = max(COVERAGE_TOL * gfa, TOL_MM)
    cap_tol = max(COVERAGE_TOL * floor_cap, TOL_MM)

    def at_scale(scale):
        return _mass_at_scale(
            raw_controls, params, scale, site, pivot, origin, x_axis, y_axis, z_axis, smooth,
        )

    def over_cap(largest):
        return largest > floor_cap + cap_tol

    lo = 0.0
    hi = 1.0
    sections, total, largest = at_scale(hi)
    expands = 0
    while (
        total < gfa - tol
        and not over_cap(largest)
        and hi < SCALE_FIT_MAX
        and expands < 16
    ):
        lo = hi
        hi = min(hi * 2.0, SCALE_FIT_MAX)
        sections, total, largest = at_scale(hi)
        expands += 1
    if total < gfa - tol and over_cap(largest):
        raise ValueError(
            "this massing cannot reach GFA {0} without a floor exceeding "
            "site coverage. Largest floor is {1}, cap is {2}".format(
                gfa, largest, floor_cap
            )
        )
    if total < gfa - tol:
        raise ValueError(
            "this massing cannot reach GFA {0}. Largest total floor area is {1}".format(
                gfa, total
            )
        )
    if abs(total - gfa) <= tol and not over_cap(largest) and expands == 0 and hi == 1.0:
        return sections, total, hi
    best = sections
    best_total = total
    best_scale = hi
    for _ in range(SCALE_FIT_STEPS):
        mid = 0.5 * (lo + hi)
        sections, total, largest = at_scale(mid)
        best = sections
        best_total = total
        best_scale = mid
        if abs(total - gfa) <= tol and not over_cap(largest):
            break
        if total < gfa and not over_cap(largest):
            lo = mid
        else:
            hi = mid
    if over_cap(largest) or best_total < gfa - tol:
        raise ValueError(
            "this massing cannot reach GFA {0} without a floor exceeding "
            "site coverage. Largest floor is {1}, cap is {2}".format(
                gfa, largest, floor_cap
            )
        )
    return best, best_total, best_scale


def _lift_section(section, height, pivot, x_axis, y_axis, z_axis):
    """Park a clipped outline on a plane parallel to the working plane."""
    lifted = []
    for point in section:
        u, v, _w = _to_uvw(point, pivot, x_axis, y_axis, z_axis)
        lifted.append(_from_uvw((u, v, height), pivot, x_axis, y_axis, z_axis))
    return lifted


def _outward_quad(a, b, c, d, pivot, z_axis):
    """Quad around a storey edge. Normal points away from the center axis."""
    ab = _sub(b, a)
    ad = _sub(d, a)
    normal = _cross(ab, ad)
    if _length(normal) <= TOL_MM:
        return None
    mid = _mul(_add(a, b), 0.5)
    hint = _sub(mid, pivot)
    along = _dot(hint, z_axis)
    hint = _sub(hint, _mul(z_axis, along))
    if _length(hint) <= TOL_MM:
        hint = _sub(mid, pivot)
    if _dot(normal, hint) < 0.0:
        return (a, d, c, b)
    return (a, b, c, d)


def _facade_faces(sections, pivot, z_axis):
    """Vertical quads between consecutive outlines. Caps are omitted."""
    if len(sections) < 2:
        return [], []
    count = len(sections[0])
    verts = []
    for section in sections:
        if len(section) != count:
            raise ValueError("facade sections do not share a vertex count")
        verts.extend(section)
    faces = []
    levels = len(sections)
    for level in range(levels - 1):
        base = level * count
        above = (level + 1) * count
        for i in range(count):
            j = (i + 1) % count
            quad = _outward_quad(
                verts[base + i], verts[base + j], verts[above + j], verts[above + i],
                pivot, z_axis,
            )
            if quad is None:
                continue
            faces.append((base + i, base + j, above + j, above + i) if quad[1] == verts[base + j] else (
                base + i, above + i, above + j, base + j
            ))
    return verts, faces


def build_massing(
    corners, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
    x_offsets, y_offsets, rotations, offset_scale,
    gfa, floors, floor_height, control_floors, divisions, coverage=None,
    size_x=None, size_y=None, center_x=None, center_y=None, center_scale=None,
    smooth=None,
):
    """Floor plates, areas, and facade vertices. Raises if genes do not match.

    Plates are occupiable floors only. Facade vertices include the roof and
    any control section that falls between floors.
    """
    x_axis = _unit(x_axis)
    y_axis = _unit(y_axis)
    z_axis = _unit(z_axis)
    divisions = _as_whole(divisions, "divisions per side")
    floors = _as_whole(floors, "floors")
    control_floors = _as_whole(control_floors, "control floors")
    if divisions is None:
        raise ValueError("divisions per side is missing")
    if floors is None:
        raise ValueError("floors is missing")
    if control_floors is None:
        raise ValueError("control floors is missing")
    gfa = _as_gfa(gfa)
    if gfa is None:
        raise ValueError("gfa is missing")
    coverage = _coverage_ratio(1.0 if coverage is None else coverage)
    floor_height = _floor_height_mm(floor_height)
    offset_scale = _offset_scale(offset_scale)
    center_scale = _offset_scale(center_scale)
    smooth = _smooth_amount(smooth)

    ring = _clockwise_corners(_open_ring(corners), origin, x_axis, y_axis)
    x_blocks, y_blocks, rotation_list = _control_genes(
        x_offsets, y_offsets, rotations, control_floors, divisions, len(ring),
    )
    base = _divide_sides(ring, divisions)
    pivot = _axis_pivot(axis_a, axis_b, origin, z_axis)
    ordered = _start_clockwise_from_x(base, pivot, x_axis, y_axis)

    sizes_x = _control_sizes(size_x, control_floors, "size_x")
    sizes_y = _control_sizes(size_y, control_floors, "size_y")
    center_xs = _center_shifts(center_x, control_floors, "center_x")
    center_ys = _center_shifts(center_y, control_floors, "center_y")
    raw_controls = []
    for x_block, y_block, rotation, slab_x, slab_y, cx, cy in zip(
        x_blocks, y_blocks, rotation_list, sizes_x, sizes_y, center_xs, center_ys
    ):
        points = []
        for point, dx, dy in zip(ordered, x_block, y_block):
            moved = _offset_xy(point, dx * offset_scale, dy * offset_scale, x_axis, y_axis)
            placed = _rotate_scale(
                moved, pivot, x_axis, y_axis, z_axis, rotation, slab_x, slab_y
            )
            points.append(
                _offset_xy(placed, cx * center_scale, cy * center_scale, x_axis, y_axis)
            )
        raw_controls.append(points)

    params = _sample_parameters(floors, control_floors)
    site_area = abs(_signed_area(ring, origin, x_axis, y_axis))
    floor_cap = coverage * site_area
    if gfa > float(floors) * floor_cap + max(COVERAGE_TOL * gfa, TOL_MM):
        raise ValueError(
            "gfa {0} exceeds floors ({1}) times the site-coverage cap ({2})".format(
                gfa, floors, floor_cap
            )
        )
    sections, total, used_scale = _fit_gfa(
        raw_controls, params, ring, pivot, origin, x_axis, y_axis, z_axis,
        gfa, floor_cap, smooth,
    )
    building_height = float(floors) * floor_height
    plates = []
    areas = []
    controls = []
    for section, (param, kinds) in zip(sections, params):
        lifted = _lift_section(
            section, param * building_height, pivot, x_axis, y_axis, z_axis,
        )
        if "control" in kinds:
            controls.append(lifted)
        if "floor" in kinds:
            plates.append(lifted)
            areas.append(abs(_signed_area(section, origin, x_axis, y_axis)))
    facade_params = _facade_parameters(params, smooth)
    facade_sections = []
    for param, kinds in facade_params:
        if kinds == ["mesh"]:
            section = _section_at(
                raw_controls, param, used_scale, ring, pivot, origin,
                x_axis, y_axis, z_axis, smooth,
            )
            lifted = _lift_section(
                section, param * building_height, pivot, x_axis, y_axis, z_axis,
            )
        else:
            lifted = None
            for fitted, (fitted_param, _fitted_kinds) in zip(sections, params):
                if abs(fitted_param - param) <= 1e-9:
                    lifted = _lift_section(
                        fitted, param * building_height, pivot, x_axis, y_axis, z_axis,
                    )
                    break
        facade_sections.append(lifted)
    verts, faces = _facade_faces(facade_sections, pivot, z_axis)
    return plates, areas, total, verts, faces, controls


def _self_check_wallacei_massing():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """GFA fit, gene blocking, control-height crease, and the 2D footprint match."""
    origin = (0.0, 0.0, 0.0)
    x_axis = (1.0, 0.0, 0.0)
    y_axis = (0.0, 1.0, 0.0)
    z_axis = (0.0, 0.0, 1.0)
    square = [
        (0.0, 0.0, 0.0), (10.0, 0.0, 0.0),
        (10.0, 10.0, 0.0), (0.0, 10.0, 0.0),
    ]
    axis_a = (5.0, 5.0, -1.0)
    axis_b = (5.0, 5.0, 1.0)
    zeros = [0.0] * 8
    plates, areas, total, verts, faces , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], None,
        100.0, 1, 4.0, 1, 2,
    )
    assert abs(total - 100.0) < 0.02
    assert abs(areas[0] - 100.0) < 0.02
    assert len(plates) == 1
    assert _near(plates[0][0], (10.0, 5.0, 0.0))
    assert len(faces) == 8
    assert abs(verts[-1][2] - 4.0) < 1e-6

    stacked, stacked_areas, stacked_total, _sv, _sf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], None,
        200.0, 4, 3.0, 1, 2,
    )
    assert len(stacked) == 4
    assert abs(stacked_total - 200.0) < 0.05
    assert all(abs(area - 50.0) < 0.05 for area in stacked_areas)
    assert abs(stacked[1][0][2] - 3.0) < 1e-6
    assert abs(stacked[3][0][2] - 9.0) < 1e-6
    assert all(0.0 - 1e-4 <= p[0] <= 10.0 + 1e-4 for plate in stacked for p in plate)
    assert all(0.0 - 1e-4 <= p[1] <= 10.0 + 1e-4 for plate in stacked for p in plate)

    bumped = ([2.0] + [0.0] * 7) * 2
    clipped, _ca, clipped_total, _cv, _cf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        bumped, zeros * 2, [0.0, 0.0], 1.0,
        150.0, 2, 10.0, 2, 2,
    )
    assert abs(clipped_total - 150.0) < 0.02
    assert all(p[0] <= 10.0 + 1e-4 for plate in clipped for p in plate)

    wide = [
        (0.0, 0.0, 0.0), (20.0, 0.0, 0.0),
        (20.0, 10.0, 0.0), (0.0, 10.0, 0.0),
    ]
    wide_axis_a = (10.0, 5.0, 0.0)
    wide_axis_b = (10.0, 5.0, 10.0)
    taper, taper_areas, taper_total, taper_verts, taper_faces , _ctl = build_massing(
        wide, wide_axis_a, wide_axis_b, origin, x_axis, y_axis, z_axis,
        [0.0] * 8, [0.0] * 8, [0.0, 90.0], None,
        180.0, 2, 12.0, 2, 1,
    )
    assert abs(taper_total - 180.0) < 0.05
    assert abs(taper_areas[0] - taper_areas[1]) > 1.0
    assert all(0.0 - 1e-3 <= p[0] <= 20.0 + 1e-3 for plate in taper for p in plate)
    assert all(0.0 - 1e-3 <= p[1] <= 10.0 + 1e-3 for plate in taper for p in plate)
    assert abs(taper[0][0][2]) < 1e-6
    assert abs(taper_verts[-1][2] - 24.0) < 1e-6
    pivot = (10.0, 5.0, 0.0)
    for face in taper_faces:
        a = taper_verts[face[0]]
        b = taper_verts[face[1]]
        d = taper_verts[face[3]]
        normal = _cross(_sub(b, a), _sub(d, a))
        mid = _mul(_add(a, b), 0.5)
        assert _dot(normal, _sub(mid, pivot)) > 0.0

    creased, _cra, _crt, creased_verts, creased_faces, creased_controls = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [0.0] * 32, [0.0] * 32, [0.0, 0.0, 0.0, 0.0], None,
        200.0, 2, 9.0, 4, 2,
    )
    assert len(creased) == 2
    assert len(creased_controls) == 4
    assert abs(creased_controls[0][0][2]) < 1e-6
    assert abs(creased_controls[-1][0][2] - 18.0) < 1e-6
    crease_z = (1.0 / 3.0) * 18.0
    assert any(abs(point[2] - crease_z) < 1e-6 for point in creased_verts)
    assert not any(abs(plate[0][2] - crease_z) < 1e-4 for plate in creased)
    assert len(creased_faces) == 4 * 8

    try:
        build_massing(
            square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            [0.0] * 8, [0.0] * 8, [0.0, 0.0], 0.0,
            50.0, 1, 4.0, 2, 2,
        )
        raise AssertionError("expected a control-floor division error")
    except ValueError as exc:
        assert "control floors" in str(exc)

    try:
        build_massing(
            square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            [0.0] * 4, [0.0] * 4, [0.0], 0.0,
            50.0, 1, 4.0, 1, 3,
        )
        raise AssertionError("expected a division error")
    except ValueError as exc:
        assert "cannot be divided" in str(exc)

    try:
        build_massing(
            square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            zeros, zeros, [0.0], 0.0,
            500.0, 1, 4.0, 1, 2,
        )
        raise AssertionError("expected a GFA reach error")
    except ValueError as exc:
        assert "cap" in str(exc)

    try:
        build_massing(
            square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
            zeros, zeros, [0.0], 0.0,
            200.0, 4, 3.0, 1, 2, 0.4,
        )
        raise AssertionError("expected a coverage cap error")
    except ValueError as exc:
        assert "cap" in str(exc)

    held, held_areas, held_total, _hv, _hf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], 0.0,
        200.0, 4, 3.0, 1, 2, 60,
    )
    assert abs(held_total - 200.0) < 0.05
    assert all(area <= 60.0 + 0.1 for area in held_areas)
    assert _coverage_ratio(0.4) == 0.4
    assert _coverage_ratio(40) == 0.4

    tapered, tapered_areas, tapered_total, _tv, _tf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0, 0.0], 0.0,
        30.0, 2, 4.0, 2, 1, 1.0, [1.0, 0.5], [1.0, 0.5],
    )
    assert abs(tapered_total - 30.0) < 0.05
    assert tapered_areas[0] > tapered_areas[1] * 1.5
    assert _control_sizes(None, 5, "size_x") == [1.0, 1.0, 1.0, 1.0, 1.0]
    assert _control_sizes([0.5], 3, "size_y") == [0.5, 0.5, 0.5]
    assert _center_shifts(None, 5, "center_x") == [0.0, 0.0, 0.0, 0.0, 0.0]

    still, _sa, _st, _sv, _sf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], 0.0,
        25.0, 1, 4.0, 1, 2, 1.0,
    )
    slid, _lda, slid_total, _lv, _lf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], 0.0,
        25.0, 1, 4.0, 1, 2, 1.0, None, None, [1.0], [0.0], 4.0,
    )
    assert abs(slid_total - 25.0) < 0.05
    still_x = sum(point[0] for point in still[0]) / float(len(still[0]))
    slid_x = sum(point[0] for point in slid[0]) / float(len(slid[0]))
    assert slid_x > still_x + 0.2

    wide, _wa, wide_total, _wv, _wf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        zeros, zeros, [0.0], 0.0,
        25.0, 1, 4.0, 1, 2, 1.0, [0.5], [1.0],
    )
    assert abs(wide_total - 25.0) < 0.05
    span_x = max(point[0] for point in wide[0]) - min(point[0] for point in wide[0])
    span_y = max(point[1] for point in wide[0]) - min(point[1] for point in wide[0])
    assert span_x < span_y * 0.7

    outer = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0), (0.0, 10.0, 0.0)]
    inner = [(2.0, 2.0, 0.0), (8.0, 2.0, 0.0), (8.0, 8.0, 0.0), (2.0, 8.0, 0.0)]
    bows = [outer, inner, outer]
    assert all(_near(a, b) for a, b in zip(_ring_at(bows, 0.5, 1.0), inner))
    straight = _ring_at(bows, 0.25, 0.0)[0]
    curved = _ring_at(bows, 0.25, 1.0)[0]
    assert not _near(straight, curved)
    straight_mass, _sma, straight_total, straight_verts, _ssf, _ssc = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [0.0] * 12, [0.0] * 12, [0.0, 0.0, 0.0], 0.0,
        80.0, 4, 10.0, 3, 1, 1.0, [1.0, 0.4, 1.0], [1.0, 0.4, 1.0],
        None, None, None, 0.0,
    )
    curved_mass, _cma, curved_total, curved_verts, _csf, curved_controls = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [0.0] * 12, [0.0] * 12, [0.0, 0.0, 0.0], 0.0,
        80.0, 4, 10.0, 3, 1, 1.0, [1.0, 0.4, 1.0], [1.0, 0.4, 1.0],
        None, None, None, 1.0,
    )
    assert abs(straight_total - 80.0) < 0.05
    assert abs(curved_total - 80.0) < 0.05
    assert not _near(straight_mass[1][0], curved_mass[1][0])
    assert len(curved_controls) == 3
    assert any(abs(point[2] - 2.0) < 1e-6 for point in curved_verts)
    assert not any(abs(point[2] - 2.0) < 1e-4 for point in straight_verts)
    assert _smooth_amount(None) == 0.0
    assert _smooth_amount([]) == 0.0
    assert _as_bool(None) is False
    assert _as_bool([]) is False
    assert _as_bool(True) is True
    assert _as_bool(0) is False
    assert _interp_degree(None) == 3
    assert _interp_degree([]) == 3
    assert _interp_degree(2) == 2

    from gh_wallacei_footprint import build_footprint
    ref, ref_area = build_footprint(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [-1.0] + [0.0] * 7, [0.0] * 8, 15.0, 0.8, 2, 2.0,
    )
    match, match_areas, match_total, _mv, _mf , _ctl = build_massing(
        square, axis_a, axis_b, origin, x_axis, y_axis, z_axis,
        [-1.0] + [0.0] * 7, [0.0] * 8, [15.0], 2.0,
        ref_area, 1, None, 1, 2,
    )
    assert abs(match_total - ref_area) < 0.05
    assert abs(match_areas[0] - ref_area) < 0.05
    count = len(ref)
    assert len(match[0]) == count
    assert any(
        all(_near(match[0][i], ref[(i + shift) % count]) for i in range(count))
        for shift in range(count)
    )
    assert _floor_height_mm(None) == DEFAULT_FLOOR_HEIGHT_MM
    assert _floor_height_mm([]) == DEFAULT_FLOOR_HEIGHT_MM
    assert _offset_scale(None) == 1.0


def _plane_frame(plane):
    origin = (plane.Origin.X, plane.Origin.Y, plane.Origin.Z)
    return (
        origin,
        (plane.XAxis.X, plane.XAxis.Y, plane.XAxis.Z),
        (plane.YAxis.X, plane.YAxis.Y, plane.YAxis.Z),
        (plane.ZAxis.X, plane.ZAxis.Y, plane.ZAxis.Z),
    )


def _as_curve(value, name):
    """Curve geometry. A referenced Rhino object arrives as a Guid when the Type Hint is not Curve."""
    if hasattr(value, "PointAtStart"):
        return value
    curve = None
    try:
        import rhinoscriptsyntax as rs
        curve = rs.coercecurve(value)
    except ImportError:
        curve = None
    if curve is None or not hasattr(curve, "PointAtStart"):
        raise ValueError(
            "{0} must be a curve. Set the input Type Hint to Curve.".format(name)
        )
    return curve


def _boundary_corners(curve):
    if not curve.IsClosed:
        raise ValueError("site boundary must be a closed curve")
    success, polyline = curve.TryGetPolyline()
    if not success:
        raise ValueError("site boundary must be a polygon (one segment per side)")
    return [(point.X, point.Y, point.Z) for point in polyline]


def _axis_ends(axis):
    start = axis.PointAtStart
    end = axis.PointAtEnd
    return (start.X, start.Y, start.Z), (end.X, end.Y, end.Z)


def _as_bool(value):
    """Grasshopper bool. Empty wire is False."""
    if value is None or value == []:
        return False
    if value == True:
        return True
    if value == False:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in ("true", "yes", "1"):
        return True
    if text in ("false", "no", "0"):
        return False
    raise ValueError("interp must be true or false, got {0}".format(value))


def _to_polyline(points):
    """Closed PolyCurve. A Python list cannot construct a PolylineCurve in GhPython."""
    curve = Rhino.Geometry.PolyCurve()
    count = len(points)
    for i in range(count):
        a = points[i]
        b = points[(i + 1) % count]
        segment = Rhino.Geometry.LineCurve(
            Rhino.Geometry.Point3d(a[0], a[1], a[2]),
            Rhino.Geometry.Point3d(b[0], b[1], b[2]),
        )
        if segment.GetLength() <= TOL_MM:
            continue
        curve.Append(segment)
    return curve


def _interp_degree(value):
    """InterpCrv degree. Empty wire uses DEFAULT_INTERP_DEGREE."""
    if value is None or value == []:
        return DEFAULT_INTERP_DEGREE
    number = float(value)
    degree = int(round(number))
    if abs(number - degree) > TOL_MM or degree < 1:
        raise ValueError("interp_degree must be an integer >= 1, got {0}".format(value))
    return degree


def _to_interp_curve(points, degree):
    """Closed interpolated curve through the outline points. Falls back to a polyline."""
    count = len(points)
    # ponytail: degree is capped by the point count; a higher request needs more divisions
    used = degree if degree < count else count - 1
    if used < 1:
        return _to_polyline(points)
    rhino_points = [Rhino.Geometry.Point3d(point[0], point[1], point[2]) for point in points]
    rhino_points.append(rhino_points[0])
    curve = Rhino.Geometry.Curve.CreateInterpolatedCurve(
        rhino_points, used, Rhino.Geometry.CurveKnotStyle.Chord,
    )
    if curve is None:
        return _to_polyline(points)
    return curve


def _to_mesh(verts, faces):
    mesh = Rhino.Geometry.Mesh()
    for point in verts:
        mesh.Vertices.Add(point[0], point[1], point[2])
    for face in faces:
        mesh.Faces.AddFace(face[0], face[1], face[2], face[3])
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _missing(*values):
    for value in values:
        if value is None or value == []:
            return True
    return False


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global DEFAULT_FLOOR_HEIGHT_MM, TOL_MM
    DEFAULT_FLOOR_HEIGHT_MM = DEFAULT_FLOOR_HEIGHT_MM * scale
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(
    axis, plane, boundary, x_offset, y_offset, offset_scale, rotation, size_x, size_y,
    center_x, center_y, center_scale,
    gfa, coverage, floors, floor_height, control_floors, divisions, smooth, interp,
    interp_degree,
):
    _apply_document_mm_defaults()
    if _missing(
        axis, plane, boundary, x_offset, y_offset, rotation,
        gfa, coverage, floors, control_floors, divisions,
    ):
        print(
            "Name inputs: axis, plane, boundary, x_offset, y_offset, offset_scale, "
            "rotation, gfa, coverage, floors, floor_height, control_floors, divisions"
        )
        return None, None, None, None, None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    origin, x_axis, y_axis, z_axis = _plane_frame(plane)
    axis_a, axis_b = _axis_ends(_as_curve(axis, "axis"))
    plates, areas, total, verts, faces, controls = build_massing(
        _boundary_corners(_as_curve(boundary, "boundary")), axis_a, axis_b,
        origin, x_axis, y_axis, z_axis,
        x_offset, y_offset, rotation, offset_scale,
        gfa, floors, floor_height, control_floors, divisions, coverage, size_x, size_y,
        center_x, center_y, center_scale, smooth,
    )
    if _as_bool(interp):
        degree = _interp_degree(interp_degree)
        control_curves = [_to_interp_curve(curve, degree) for curve in controls]
    else:
        control_curves = [_to_polyline(curve) for curve in controls]
    return (
        [_to_polyline(plate) for plate in plates],
        areas,
        total,
        _to_mesh(verts, faces),
        control_curves,
    )


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        size_x  # noqa: F821
    except NameError:
        size_x = None
    try:
        size_y  # noqa: F821
    except NameError:
        size_y = None
    try:
        center_x  # noqa: F821
    except NameError:
        center_x = None
    try:
        center_y  # noqa: F821
    except NameError:
        center_y = None
    try:
        center_scale  # noqa: F821
    except NameError:
        center_scale = None
    try:
        smooth  # noqa: F821
    except NameError:
        smooth = None
    try:
        interp  # noqa: F821
    except NameError:
        interp = None
    try:
        interp_degree  # noqa: F821
    except NameError:
        interp_degree = None
    try:
        floorplates, area_per_floor, total_area, facade, control_curves = _run_ghpython(  # noqa: F821
            axis, plane, boundary, x_offset, y_offset, offset_scale, rotation, size_x, size_y,
            center_x, center_y, center_scale,
            gfa, coverage, floors, floor_height, control_floors, divisions, smooth, interp,
            interp_degree,
        )
    except NameError:
        print(
            "Name inputs: axis, plane, boundary, x_offset, y_offset, offset_scale, "
            "rotation, gfa, coverage, floors, floor_height, control_floors, divisions"
        )
        floorplates = None
        area_per_floor = None
        total_area = None
        facade = None
        control_curves = None
elif __name__ == "__main__":
    _self_check_wallacei_massing()
    print("self-check passed")
