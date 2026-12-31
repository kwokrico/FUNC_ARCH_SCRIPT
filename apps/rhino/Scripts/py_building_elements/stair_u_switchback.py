# -*- coding: utf-8 -*-
"""U/switchback stair solids and balustrade edge curves from a base point.

Rhino 7 Python Editor (IronPython 2.7). Straight runs only (no curved stair).
Builds tread and landing boxes plus inner/outer polylines for a later
balustrade script. Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

XY_TOL = 1e-9


def riser_height(floor_to_floor, step_counts):
    """Uniform riser from floor-to-floor height and riser counts per run."""
    total = 0
    for n in step_counts:
        total += int(n)
    if floor_to_floor <= 0.0 or total < 1:
        return None
    return floor_to_floor / float(total)


def total_risers(floor_to_floor, max_riser):
    """Minimum riser count so actual riser <= max_riser (ceil F2F / max)."""
    if floor_to_floor <= 0.0 or max_riser <= 0.0:
        return None
    n = int(math.ceil(floor_to_floor / float(max_riser) - 1e-12))
    if n < 1:
        return 1
    return n


def split_steps_even(total_steps, n_runs):
    """Even split of total_steps across n_runs; remainder on the last runs."""
    total_steps = int(total_steps)
    n_runs = int(n_runs)
    if total_steps < 1 or n_runs < 1:
        return []
    base = total_steps // n_runs
    rem = total_steps % n_runs
    # First (n_runs - rem) runs get base; last rem runs get base + 1.
    counts = []
    for i in range(n_runs):
        if i >= n_runs - rem:
            counts.append(base + 1)
        else:
            counts.append(base)
    return counts


def _box_aabb(x0, y0, z0, x1, y1, z1):
    """Axis-aligned box as (xmin, ymin, zmin, xmax, ymax, zmax)."""
    return (
        min(x0, x1), min(y0, y1), min(z0, z1),
        max(x0, x1), max(y0, y1), max(z0, z1),
    )


def _append_unique(pts, pt):
    """Append pt if it differs from the last point."""
    if not pts:
        pts.append(pt)
        return
    last = pts[-1]
    if (abs(last[0] - pt[0]) > XY_TOL
            or abs(last[1] - pt[1]) > XY_TOL
            or abs(last[2] - pt[2]) > XY_TOL):
        pts.append(pt)


def layout_stair(
        step_counts,
        riser,
        tread_depth,
        width,
        thickness,
        landing_depth,
        gap):
    """Local-frame U-stair layout with base at origin, first run +X.

    Returns dict with keys: treads, landings, outer_pts, inner_pts.
    Each tread/landing is an AABB tuple (xmin, ymin, zmin, xmax, ymax, zmax).
    Top of each tread/landing is at the cumulative riser Z; thickness goes down.
    """
    treads = []
    landings = []
    outer_pts = []
    inner_pts = []

    if riser is None or riser <= 0.0:
        return {
            "treads": treads,
            "landings": landings,
            "outer_pts": outer_pts,
            "inner_pts": inner_pts,
        }
    if tread_depth <= 0.0 or width <= 0.0 or thickness <= 0.0:
        return {
            "treads": treads,
            "landings": landings,
            "outer_pts": outer_pts,
            "inner_pts": inner_pts,
        }
    if landing_depth <= 0.0 or gap < 0.0:
        return {
            "treads": treads,
            "landings": landings,
            "outer_pts": outer_pts,
            "inner_pts": inner_pts,
        }

    y_max = 2.0 * width + gap
    y_outer_odd = 0.0
    y_inner_odd = width
    y_inner_even = width + gap
    y_outer_even = y_max

    start_x = 0.0
    cum_steps = 0
    n_runs = len(step_counts)

    _append_unique(outer_pts, (0.0, y_outer_odd, 0.0))
    _append_unique(inner_pts, (0.0, y_inner_odd, 0.0))

    for run_i, n_steps in enumerate(step_counts):
        n_steps = int(n_steps)
        if n_steps < 1:
            continue
        going_plus = (run_i % 2 == 0)
        y0 = 0.0 if going_plus else (width + gap)
        y1 = y0 + width
        y_outer = y_outer_odd if going_plus else y_outer_even
        y_inner = y_inner_odd if going_plus else y_inner_even

        for s in range(1, n_steps + 1):
            cum_steps += 1
            z_top = cum_steps * riser
            z_bot = z_top - thickness
            if going_plus:
                x_a = start_x + (s - 1) * tread_depth
                x_b = start_x + s * tread_depth
            else:
                x_a = start_x - s * tread_depth
                x_b = start_x - (s - 1) * tread_depth
            treads.append(_box_aabb(x_a, y0, z_bot, x_b, y1, z_top))
            _append_unique(outer_pts, (x_b if going_plus else x_a, y_outer, z_top))
            _append_unique(inner_pts, (x_b if going_plus else x_a, y_inner, z_top))

        if going_plus:
            end_x = start_x + n_steps * tread_depth
        else:
            end_x = start_x - n_steps * tread_depth
        z_run = cum_steps * riser

        if run_i < n_runs - 1:
            if landing_depth <= 0.0:
                start_x = end_x
                continue
            z_bot = z_run - thickness
            if going_plus:
                lx0, lx1 = end_x, end_x + landing_depth
                landings.append(_box_aabb(lx0, 0.0, z_bot, lx1, y_max, z_run))
                # Outer around far end of landing toward return run.
                _append_unique(outer_pts, (lx1, y_outer_odd, z_run))
                _append_unique(outer_pts, (lx1, y_outer_even, z_run))
                _append_unique(outer_pts, (end_x, y_outer_even, z_run))
                # Inner: cross the well at the run/landing junction.
                _append_unique(inner_pts, (end_x, y_inner_odd, z_run))
                _append_unique(inner_pts, (end_x, y_inner_even, z_run))
            else:
                lx0, lx1 = end_x - landing_depth, end_x
                landings.append(_box_aabb(lx0, 0.0, z_bot, lx1, y_max, z_run))
                _append_unique(outer_pts, (lx0, y_outer_even, z_run))
                _append_unique(outer_pts, (lx0, y_outer_odd, z_run))
                _append_unique(outer_pts, (end_x, y_outer_odd, z_run))
                _append_unique(inner_pts, (end_x, y_inner_even, z_run))
                _append_unique(inner_pts, (end_x, y_inner_odd, z_run))
            start_x = end_x
        else:
            start_x = end_x

    return {
        "treads": treads,
        "landings": landings,
        "outer_pts": outer_pts,
        "inner_pts": inner_pts,
    }


def _self_check_stair_layout():
    """1-landing and 2-landing U layouts: riser, counts, polyline continuity."""
    f2f = 3300.0
    max_riser = 165.0
    assert total_risers(f2f, max_riser) == 20
    assert total_risers(0.0, max_riser) is None
    assert total_risers(f2f, 0.0) is None
    assert split_steps_even(20, 2) == [10, 10]
    assert split_steps_even(20, 3) == [6, 7, 7]
    assert sum(split_steps_even(20, 3)) == 20
    assert split_steps_even(0, 2) == []
    assert split_steps_even(5, 0) == []

    steps_1 = split_steps_even(total_risers(f2f, max_riser), 2)
    r = riser_height(f2f, steps_1)
    assert r is not None
    assert abs(r - 165.0) < 1e-9
    assert riser_height(0.0, steps_1) is None
    assert riser_height(f2f, []) is None

    tread = 275.0
    width = 1200.0
    thickness = 165.0
    landing_depth = 1200.0
    gap = 100.0
    layout = layout_stair(
        steps_1, r, tread, width, thickness, landing_depth, gap)
    assert len(layout["treads"]) == 20
    assert len(layout["landings"]) == 1
    assert len(layout["outer_pts"]) >= 2
    assert len(layout["inner_pts"]) >= 2

    land = layout["landings"][0]
    # Landing after first run at x = 10 * 275 = 2750 .. 3950, full Y span.
    assert abs(land[0] - 2750.0) < 1e-9
    assert abs(land[3] - 3950.0) < 1e-9
    assert abs(land[1] - 0.0) < 1e-9
    assert abs(land[4] - (2.0 * width + gap)) < 1e-9
    assert abs(land[5] - 10.0 * r) < 1e-9

    first = layout["treads"][0]
    assert abs(first[5] - r) < 1e-9
    assert abs(first[2] - (r - thickness)) < 1e-9
    assert abs(first[0] - 0.0) < 1e-9
    assert abs(first[3] - tread) < 1e-9

    last = layout["treads"][-1]
    assert abs(last[5] - f2f) < 1e-9
    # Return run ends near x = 0.
    assert abs(last[0] - 0.0) < 1e-9

    # Outer path reaches return-run outer Y after landing.
    outer_ys = [p[1] for p in layout["outer_pts"]]
    assert min(outer_ys) < XY_TOL
    assert abs(max(outer_ys) - (2.0 * width + gap)) < 1e-9

    # Consecutive polyline points share an edge (axis-aligned or same point).
    for key in ("outer_pts", "inner_pts"):
        pts = layout[key]
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            same_x = abs(a[0] - b[0]) < 1e-6
            same_y = abs(a[1] - b[1]) < 1e-6
            same_z = abs(a[2] - b[2]) < 1e-6
            assert same_x or same_y
            # Z only changes along a run (same Y), not across landing corners alone.
            if not same_z:
                assert same_y

    steps_2 = split_steps_even(total_risers(f2f, max_riser), 3)
    assert steps_2 == [6, 7, 7]
    r2 = riser_height(f2f, steps_2)
    assert r2 is not None
    assert abs(r2 - 165.0) < 1e-9
    layout2 = layout_stair(
        steps_2, r2, tread, width, thickness, landing_depth, gap)
    assert len(layout2["treads"]) == 20
    assert len(layout2["landings"]) == 2
    assert abs(layout2["treads"][-1][5] - f2f) < 1e-9


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _aabb_corners(box, origin):
        """Eight corners of an AABB translated by origin."""
        x0, y0, z0, x1, y1, z1 = box
        ox, oy, oz = origin[0], origin[1], origin[2]
        x0, y0, z0 = x0 + ox, y0 + oy, z0 + oz
        x1, y1, z1 = x1 + ox, y1 + oy, z1 + oz
        return [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        ]

    def _add_box(box, origin, layer):
        corners = _aabb_corners(box, origin)
        obj_id = rs.AddBox(corners)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def _add_polyline(points, origin, layer):
        if len(points) < 2:
            return None
        world = [
            (p[0] + origin[0], p[1] + origin[1], p[2] + origin[2])
            for p in points
        ]
        obj_id = rs.AddPolyline(world)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for stair params and build solids + balustrade curves."""
        base = rs.GetPoint("Base point (bottom of first riser / start of first run)")
        if base is None:
            return

        FLOOR_TO_FLOOR_MM = 3300.0
        MAX_RISER_MM = 165.0
        TREAD_DEPTH_MM = 275.0
        WIDTH_MM = 1200.0
        TREAD_THICKNESS_MM = 165.0
        LANDING_DEPTH_MM = 1200.0
        RUN_GAP_MM = 100.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())  # 2 = millimetres

        floor_to_floor = rs.GetReal(
            "Floor to floor height", FLOOR_TO_FLOOR_MM * unit_scale)
        if floor_to_floor is None or floor_to_floor <= 0.0:
            return

        max_riser = rs.GetReal("Max riser height", MAX_RISER_MM * unit_scale)
        if max_riser is None or max_riser <= 0.0:
            return

        suggested_total = total_risers(floor_to_floor, max_riser)
        if suggested_total is None:
            print("Invalid floor-to-floor or max riser")
            return
        suggested_riser = floor_to_floor / float(suggested_total)
        print(
            "Suggested {0} risers (riser={1:.3f} from max {2:.3f})".format(
                suggested_total, suggested_riser, max_riser))

        extra = rs.GetString("Extra landings needed?", "No", ["Yes", "No"])
        if extra is None:
            return
        landing_count = 1
        if extra.strip().lower() in ("yes", "y"):
            landing_count = rs.GetInteger("Number of landings", 2, 1)
            if landing_count is None or landing_count < 1:
                return

        n_runs = landing_count + 1
        defaults = split_steps_even(suggested_total, n_runs)
        if not defaults or len(defaults) != n_runs or min(defaults) < 1:
            print(
                "Need at least {0} risers for {1} runs "
                "(got suggested {2})".format(
                    n_runs, n_runs, suggested_total))
            return

        step_counts = []
        for i in range(n_runs):
            n = rs.GetInteger(
                "Steps (risers) in run {0}".format(i + 1),
                defaults[i],
                1)
            if n is None or n < 1:
                return
            step_counts.append(n)

        entered_total = sum(step_counts)
        if entered_total != suggested_total:
            print(
                "Entered {0} risers (suggested {1}); "
                "riser recalculated from floor-to-floor".format(
                    entered_total, suggested_total))

        tread_depth = rs.GetReal("Tread depth", TREAD_DEPTH_MM * unit_scale)
        if tread_depth is None or tread_depth <= 0.0:
            return
        width = rs.GetReal("Stair width", WIDTH_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        thickness = rs.GetReal(
            "Tread / landing thickness", TREAD_THICKNESS_MM * unit_scale)
        if thickness is None or thickness <= 0.0:
            return
        landing_depth = rs.GetReal(
            "Landing depth", LANDING_DEPTH_MM * unit_scale)
        if landing_depth is None or landing_depth <= 0.0:
            return
        gap = rs.GetReal("Gap between parallel runs", RUN_GAP_MM * unit_scale)
        if gap is None or gap < 0.0:
            return

        riser = riser_height(floor_to_floor, step_counts)
        if riser is None:
            print("Invalid floor-to-floor or step counts")
            return

        layout = layout_stair(
            step_counts,
            riser,
            tread_depth,
            width,
            thickness,
            landing_depth,
            gap,
        )
        origin = (base[0], base[1], base[2])

        layer_treads = "Stair_Treads"
        layer_landings = "Stair_Landings"
        layer_crv = "Stair_BalustradeCrv"
        ensure_layer(layer_treads)
        ensure_layer(layer_landings)
        ensure_layer(layer_crv)

        rs.EnableRedraw(False)
        try:
            for box in layout["treads"]:
                _add_box(box, origin, layer_treads)
            for box in layout["landings"]:
                _add_box(box, origin, layer_landings)
            _add_polyline(layout["outer_pts"], origin, layer_crv)
            _add_polyline(layout["inner_pts"], origin, layer_crv)
        finally:
            rs.EnableRedraw(True)

        total_steps = sum(step_counts)
        print(
            "U-stair: {0} risers, riser={1:.3f}, "
            "{2} treads, {3} landings, inner+outer balustrade curves".format(
                total_steps,
                riser,
                len(layout["treads"]),
                len(layout["landings"]),
            )
        )


def main():
    _self_check_stair_layout()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
