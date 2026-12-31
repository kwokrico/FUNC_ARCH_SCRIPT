# -*- coding: utf-8 -*-
"""Twisted diagrid tower from a footprint centre point.

Rhino 7 Python Editor (IronPython 2.7). Builds podium, floor slabs, timber
diagrid pipes, and glass/timber diamond panels. Does not delete user input.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None

Z_TOL = 1e-9
XY_TOL = 1e-9


def rotate_xy(x, y, deg):
    """Rotate (x, y) about the origin by deg (CCW, degrees)."""
    rad = math.radians(deg)
    c = math.cos(rad)
    s = math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def floor_plate_corners(width, depth, z, yaw_deg, scale):
    """Four CCW corners of a centred rectangle, yawed and uniformly scaled."""
    if width <= 0.0 or depth <= 0.0 or scale <= 0.0:
        return []
    hx = 0.5 * width * scale
    hy = 0.5 * depth * scale
    local = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    corners = []
    for x, y in local:
        rx, ry = rotate_xy(x, y, yaw_deg)
        corners.append((rx, ry, z))
    return corners


def plate_zs(z_min, z_max, f2f, tol=Z_TOL):
    """Inclusive start, step f2f, always include z_max if not already on a step."""
    if f2f <= 0.0 or z_max < z_min:
        return []
    zs = []
    z = z_min
    while z < z_max - tol:
        zs.append(z)
        z += f2f
    if not zs or abs(zs[-1] - z_max) > tol:
        zs.append(z_max)
    return zs


def yaw_at(z, podium_z, tower_z, twist_deg):
    """Linear twist from 0 at podium roof to twist_deg at the crown."""
    rise = tower_z - podium_z
    if rise <= 0.0:
        return 0.0
    return twist_deg * (z - podium_z) / rise


def twisted_plates(width, depth, podium_z, tower_z, f2f, twist_deg, pulse_scale):
    """Plates from podium roof to crown. Odd rows use pulse_scale."""
    if pulse_scale <= 0.0:
        return []
    zs = plate_zs(podium_z, tower_z, f2f)
    plates = []
    for i, z in enumerate(zs):
        scale = 1.0 if i % 2 == 0 else pulse_scale
        yaw = yaw_at(z, podium_z, tower_z, twist_deg)
        corners = floor_plate_corners(width, depth, z, yaw, scale)
        if not corners:
            return []
        plates.append({
            "z": z,
            "yaw_deg": yaw,
            "scale": scale,
            "corners": corners,
        })
    return plates


def _lerp(a, b, t):
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def perimeter_nodes(corners, bays_u, bays_v):
    """Nodes around a 4-corner plate. bays_u on short (width) edges."""
    if len(corners) != 4 or bays_u < 1 or bays_v < 1:
        return []
    bays = [bays_u, bays_v, bays_u, bays_v]
    nodes = []
    for i in range(4):
        n = int(bays[i])
        c0 = corners[i]
        c1 = corners[(i + 1) % 4]
        for k in range(n):
            nodes.append(_lerp(c0, c1, k / float(n)))
    return nodes


def node_edge_index(i, bays_u, bays_v):
    """0 and 2 are short (width) edges; 1 and 3 are long (depth) edges."""
    n = 2 * bays_u + 2 * bays_v
    if n < 1:
        return 0
    i = i % n
    if i < bays_u:
        return 0
    if i < bays_u + bays_v:
        return 1
    if i < 2 * bays_u + bays_v:
        return 2
    return 3


def is_long_edge(edge):
    """Long faces are the depth (Y) sides."""
    return edge == 1 or edge == 3


def cell_kind(row_even_index, node_i, bays_u, bays_v):
    """Timber only on a checker of the two long faces."""
    if not is_long_edge(node_edge_index(node_i, bays_u, bays_v)):
        return "Glass"
    if (row_even_index + node_i) % 2 == 0:
        return "Timber"
    return "Glass"


def diagrid_node_rows(plates, bays_u, bays_v):
    """One perimeter node list per plate."""
    rows = []
    for plate in plates:
        nodes = perimeter_nodes(plate["corners"], bays_u, bays_v)
        if not nodes:
            return []
        rows.append(nodes)
    return rows


def diagrid_edges(node_rows):
    """Each node to the two neighbours on the plate above (X diagrid)."""
    edges = []
    if len(node_rows) < 2:
        return edges
    n = len(node_rows[0])
    if n < 2:
        return edges
    for r in range(len(node_rows) - 1):
        if len(node_rows[r]) != n or len(node_rows[r + 1]) != n:
            return []
        below = node_rows[r]
        above = node_rows[r + 1]
        for i in range(n):
            edges.append((below[i], above[(i + 1) % n]))
            edges.append((below[i], above[(i - 1) % n]))
    return edges


def diagrid_cells(node_rows, bays_u, bays_v):
    """Two-floor diamonds; leftover single band as glass quads."""
    cells = []
    n_rows = len(node_rows)
    if n_rows < 2:
        return cells
    n = len(node_rows[0])
    if n < 2:
        return cells
    for row in node_rows:
        if len(row) != n:
            return []

    for r in range(0, n_rows - 2, 2):
        below = node_rows[r]
        mid = node_rows[r + 1]
        above = node_rows[r + 2]
        diamond_row = r // 2
        for i in range(n):
            pts = [
                below[i],
                mid[(i + 1) % n],
                above[i],
                mid[(i - 1) % n],
            ]
            kind = cell_kind(diamond_row, i, bays_u, bays_v)
            cells.append((pts, kind))

    # Odd interval count leaves a single band above the last 2-floor diamond.
    if n_rows >= 2 and (n_rows - 1) % 2 == 1:
        leftover_r = n_rows - 2
        below = node_rows[leftover_r]
        above = node_rows[leftover_r + 1]
        for i in range(n):
            pts = [
                below[i],
                below[(i + 1) % n],
                above[(i + 1) % n],
                above[i],
            ]
            cells.append((pts, "Glass"))
    return cells


def slab_box_corners(plate_corners, thickness):
    """Eight AddBox corners: base then top, both CCW. Empty if invalid."""
    if len(plate_corners) != 4 or thickness <= 0.0:
        return []
    bottom = [
        (p[0], p[1], p[2] - thickness)
        for p in plate_corners
    ]
    return bottom + list(plate_corners)


def podium_box_corners(width, depth, height):
    """Unrotated AABB from z=0 to height, centred on origin."""
    if width <= 0.0 or depth <= 0.0 or height <= 0.0:
        return []
    hx = 0.5 * width
    hy = 0.5 * depth
    return [
        (-hx, -hy, 0.0), (hx, -hy, 0.0), (hx, hy, 0.0), (-hx, hy, 0.0),
        (-hx, -hy, height), (hx, -hy, height), (hx, hy, height), (-hx, hy, height),
    ]


def _self_check_diagrid_tower():
    """Extents, mid-height yaw, counts, and timber only on long-face checker."""
    width = 30000.0
    depth = 40000.0
    corners = floor_plate_corners(width, depth, 0.0, 0.0, 1.0)
    assert len(corners) == 4
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    assert abs(min(xs) + 15000.0) < 1e-6
    assert abs(max(xs) - 15000.0) < 1e-6
    assert abs(min(ys) + 20000.0) < 1e-6
    assert abs(max(ys) - 20000.0) < 1e-6

    rx, ry = rotate_xy(-15000.0, -20000.0, 90.0)
    assert abs(rx - 20000.0) < 1e-6
    assert abs(ry + 15000.0) < 1e-6

    podium_z = 12000.0
    tower_z = 64000.0
    f2f = 4000.0
    twist = 20.0
    pulse = 0.92
    assert abs(yaw_at(podium_z, podium_z, tower_z, twist) - 0.0) < 1e-9
    assert abs(yaw_at(tower_z, podium_z, tower_z, twist) - twist) < 1e-9
    mid_z = podium_z + 0.5 * (tower_z - podium_z)
    assert abs(yaw_at(mid_z, podium_z, tower_z, twist) - 0.5 * twist) < 1e-9

    plates = twisted_plates(
        width, depth, podium_z, tower_z, f2f, twist, pulse)
    assert len(plates) == 14
    assert abs(plates[0]["z"] - podium_z) < 1e-9
    assert abs(plates[-1]["z"] - tower_z) < 1e-9
    assert abs(plates[0]["yaw_deg"] - 0.0) < 1e-9
    assert abs(plates[-1]["yaw_deg"] - twist) < 1e-9
    assert abs(plates[0]["scale"] - 1.0) < 1e-9
    assert abs(plates[1]["scale"] - pulse) < 1e-9

    bays_u = 4
    bays_v = 5
    n_nodes = 2 * bays_u + 2 * bays_v
    assert n_nodes == 18
    node_rows = diagrid_node_rows(plates, bays_u, bays_v)
    assert len(node_rows) == 14
    assert all(len(row) == n_nodes for row in node_rows)

    edges = diagrid_edges(node_rows)
    assert len(edges) == 2 * n_nodes * (len(node_rows) - 1)

    cells = diagrid_cells(node_rows, bays_u, bays_v)
    n_diamond_rows = 6
    n_leftover = n_nodes  # odd interval count leaves one glass band
    assert len(cells) == n_diamond_rows * n_nodes + n_leftover

    timber = [c for c in cells if c[1] == "Timber"]
    glass = [c for c in cells if c[1] == "Glass"]
    assert timber
    assert glass
    for pts, kind in timber:
        assert kind == "Timber"
        # Bottom node of the diamond is pts[0]; it must sit on a long edge.
        # Find which node index that is on the even plate of this diamond.
        found = False
        for r in range(0, len(node_rows) - 2, 2):
            for i in range(n_nodes):
                p = node_rows[r][i]
                if (abs(p[0] - pts[0][0]) < 1e-6
                        and abs(p[1] - pts[0][1]) < 1e-6
                        and abs(p[2] - pts[0][2]) < 1e-6):
                    assert is_long_edge(node_edge_index(i, bays_u, bays_v))
                    found = True
                    break
            if found:
                break
        assert found

    for i in range(n_nodes):
        if is_long_edge(node_edge_index(i, bays_u, bays_v)):
            kinds = set()
            for diamond_row in range(n_diamond_rows):
                kinds.add(cell_kind(diamond_row, i, bays_u, bays_v))
            assert kinds == set(["Glass", "Timber"])
        else:
            for diamond_row in range(n_diamond_rows):
                assert cell_kind(diamond_row, i, bays_u, bays_v) == "Glass"

    pod = podium_box_corners(width, depth, podium_z)
    assert len(pod) == 8
    assert abs(pod[0][2] - 0.0) < 1e-9
    assert abs(pod[4][2] - podium_z) < 1e-9
    slab = slab_box_corners(plates[0]["corners"], 300.0)
    assert len(slab) == 8
    assert abs(slab[0][2] - (plates[0]["z"] - 300.0)) < 1e-9

    assert twisted_plates(width, depth, podium_z, tower_z, f2f, twist, 0.0) == []
    assert floor_plate_corners(0.0, depth, 0.0, 0.0, 1.0) == []
    assert plate_zs(0.0, 10.0, 0.0) == []
    assert perimeter_nodes(corners, 0, 5) == []
    assert diagrid_edges([]) == []
    assert diagrid_cells([], bays_u, bays_v) == []


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def _world(origin, pt):
        return (
            pt[0] + origin[0],
            pt[1] + origin[1],
            pt[2] + origin[2],
        )

    def _world_pts(origin, pts):
        return [_world(origin, p) for p in pts]

    def _add_box_corners(corners, origin, layer):
        world = _world_pts(origin, corners)
        obj_id = rs.AddBox(world)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def _add_pipe(p0, p1, origin, radius, layer):
        a = _world(origin, p0)
        b = _world(origin, p1)
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        dz = b[2] - a[2]
        if (dx * dx + dy * dy + dz * dz) < XY_TOL * XY_TOL:
            return None
        line_id = rs.AddLine(a, b)
        if not line_id:
            return None
        pipe = rs.AddPipe(line_id, [0.0], [radius])
        rs.DeleteObject(line_id)
        if not pipe:
            return None
        ids = pipe if isinstance(pipe, list) else [pipe]
        for obj_id in ids:
            if obj_id:
                rs.ObjectLayer(obj_id, layer)
        return ids

    def _add_panel(pts, origin, layer):
        if len(pts) < 3:
            return None
        world = _world_pts(origin, pts)
        obj_id = rs.AddSrfPt(world)
        if obj_id:
            rs.ObjectLayer(obj_id, layer)
        return obj_id

    def generate():
        """Prompt for tower params and build podium, slabs, diagrid, panels."""
        base = rs.GetPoint("Footprint centre (ground)")
        if base is None:
            return

        FOOTPRINT_X_MM = 30000.0
        FOOTPRINT_Y_MM = 40000.0
        TOWER_HEIGHT_MM = 64000.0
        PODIUM_HEIGHT_MM = 12000.0
        FLOOR_TO_FLOOR_MM = 4000.0
        TWIST_DEG = 20.0
        PULSE_SCALE = 0.92
        BAYS_SHORT = 4
        BAYS_LONG = 5
        TIMBER_W_MM = 400.0
        SLAB_THICKNESS_MM = 300.0

        unit_scale = rs.UnitScale(2, rs.UnitSystem())  # 2 = millimetres

        width = rs.GetReal("Footprint X (short side)", FOOTPRINT_X_MM * unit_scale)
        if width is None or width <= 0.0:
            return
        depth = rs.GetReal("Footprint Y (long side)", FOOTPRINT_Y_MM * unit_scale)
        if depth is None or depth <= 0.0:
            return
        tower_h = rs.GetReal("Total height", TOWER_HEIGHT_MM * unit_scale)
        if tower_h is None or tower_h <= 0.0:
            return
        podium_h = rs.GetReal("Podium height", PODIUM_HEIGHT_MM * unit_scale)
        if podium_h is None or podium_h <= 0.0:
            return
        if podium_h >= tower_h:
            print("Podium height must be less than total height")
            return
        f2f = rs.GetReal("Floor to floor height", FLOOR_TO_FLOOR_MM * unit_scale)
        if f2f is None or f2f <= 0.0:
            return
        twist_deg = rs.GetReal("Total twist (degrees)", TWIST_DEG)
        if twist_deg is None:
            return
        pulse = rs.GetReal("Odd-floor pulse scale", PULSE_SCALE)
        if pulse is None or pulse <= 0.0:
            return
        bays_u = rs.GetInteger("Bays on short side", BAYS_SHORT, 1)
        if bays_u is None or bays_u < 1:
            return
        bays_v = rs.GetInteger("Bays on long side", BAYS_LONG, 1)
        if bays_v is None or bays_v < 1:
            return
        timber_w = rs.GetReal("Diagrid member width", TIMBER_W_MM * unit_scale)
        if timber_w is None or timber_w <= 0.0:
            return
        slab_t = rs.GetReal("Slab thickness", SLAB_THICKNESS_MM * unit_scale)
        if slab_t is None or slab_t <= 0.0:
            return

        plates = twisted_plates(
            width, depth, podium_h, tower_h, f2f, twist_deg, pulse)
        if not plates:
            print("Invalid plate layout")
            return
        node_rows = diagrid_node_rows(plates, bays_u, bays_v)
        edges = diagrid_edges(node_rows)
        cells = diagrid_cells(node_rows, bays_u, bays_v)
        pod_corners = podium_box_corners(width, depth, podium_h)
        radius = 0.5 * timber_w

        layer_podium = "Tower_Podium"
        layer_slab = "Tower_Slab"
        layer_diagrid = "Tower_Diagrid"
        layer_glass = "Tower_Glass"
        layer_timber = "Tower_TimberPanel"
        ensure_layer(layer_podium)
        ensure_layer(layer_slab)
        ensure_layer(layer_diagrid)
        ensure_layer(layer_glass)
        ensure_layer(layer_timber)

        origin = (base[0], base[1], base[2])
        n_pipes = 0
        n_panels = 0

        rs.EnableRedraw(False)
        try:
            _add_box_corners(pod_corners, origin, layer_podium)
            for plate in plates:
                slab = slab_box_corners(plate["corners"], slab_t)
                if slab:
                    _add_box_corners(slab, origin, layer_slab)
            for p0, p1 in edges:
                ids = _add_pipe(p0, p1, origin, radius, layer_diagrid)
                if ids:
                    n_pipes += 1
            for pts, kind in cells:
                layer = layer_timber if kind == "Timber" else layer_glass
                if _add_panel(pts, origin, layer):
                    n_panels += 1
        finally:
            rs.EnableRedraw(True)

        print(
            "Diagrid tower: {0} plates, twist={1:.1f} deg, "
            "{2} members, {3} panels".format(
                len(plates), twist_deg, n_pipes, n_panels)
        )


def main():
    _self_check_diagrid_tower()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
