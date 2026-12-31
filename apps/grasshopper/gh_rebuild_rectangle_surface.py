# -*- coding: utf-8 -*-
"""Rebuild a rectangle so a split side is one edge again.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

A rectangular face lists 5 edges when a vertex sits in the middle of a
straight side. Vertices on that line are dropped and the face is rebuilt
from the 4 corners. A face that is not a rectangle is null. The others
still rebuild.

Inputs (rename in the component; Type Hint / Access):
  surfaces  Brep / List   - rectangular faces with a split edge
  tol       float / Item  - document units. Max distance from a point to a
                            side for it to count as a split, not a corner
                            (default TOL_MM, 0.01 mm). Empty wire or 0 uses
                            TOL_MM. A float input with nothing wired arrives as 0.

Outputs (rename in the component):
  rebuilt  - one four-edge face per input surface, same order.
             Null where that surface is not a rectangle.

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


# Millimetres. A point this close to a straight side is a split, not a corner.
TOL_MM = 0.01
RECTANGLE_CORNERS = 4


def _xyz(point):
    """(x, y, z) floats."""
    try:
        z = point[2]
    except (IndexError, TypeError):
        raise ValueError("point must have 3 coordinates")
    return (float(point[0]), float(point[1]), float(z))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _length(vector):
    return math.sqrt(_dot(vector, vector))


def _tolerance(tol, default_mm):
    """Distance in document units. None, [], or <= 0 uses default_mm."""
    if tol is None or tol == []:
        return float(default_mm)
    if isinstance(tol, (list, tuple)):
        if len(tol) == 0:
            return float(default_mm)
        tol = tol[0]
        if tol is None:
            return float(default_mm)
    distance = float(tol)
    if distance <= 0.0:
        return float(default_mm)
    return distance


def _point_line_distance(point, start, end):
    """Distance from point to the infinite line through start and end."""
    direction = _sub(end, start)
    span = _length(direction)
    if span <= 0.0:
        return _length(_sub(point, start))
    return _length(_cross(direction, _sub(point, start))) / span


def _on_segment(point, start, end, tol):
    """True when point projects onto segment start-end, with tol slack."""
    direction = _sub(end, start)
    span2 = _dot(direction, direction)
    if span2 <= 0.0:
        return _length(_sub(point, start)) <= tol
    t = _dot(_sub(point, start), direction) / span2
    slack = tol / math.sqrt(span2)
    return -slack <= t <= 1.0 + slack


def _is_split_vertex(prev_pt, curr, next_pt, tol):
    """True when curr sits on the straight side from prev_pt to next_pt."""
    if _point_line_distance(curr, prev_pt, next_pt) > tol:
        return False
    return _on_segment(curr, prev_pt, next_pt, tol)


def _dedupe_closed(points, tol):
    """Drop consecutive repeats, including the closing point of a closed loop."""
    if not points:
        return []
    cleaned = [_xyz(points[0])]
    for point in points[1:]:
        current = _xyz(point)
        if _length(_sub(current, cleaned[-1])) > tol:
            cleaned.append(current)
    if len(cleaned) > 1 and _length(_sub(cleaned[0], cleaned[-1])) <= tol:
        cleaned.pop()
    return cleaned


def simplify_closed_corners(points, tol):
    """Closed loop in order. Drops duplicates and points that lie on a side."""
    pts = _dedupe_closed(points, tol)
    if len(pts) < 3:
        return pts
    kept = []
    count = len(pts)
    for i in range(count):
        if _is_split_vertex(pts[(i - 1) % count], pts[i], pts[(i + 1) % count], tol):
            continue
        kept.append(pts[i])
    return kept


def rectangle_corners(points, tol):
    """4 corners of a closed rectangle. Split-edge vertices are removed."""
    corners = simplify_closed_corners(points, tol)
    if len(corners) != RECTANGLE_CORNERS:
        raise ValueError(
            "expected {0} corners after merging split edges, got {1}".format(
                RECTANGLE_CORNERS, len(corners)
            )
        )
    return corners


def rectangle_corner_sets(outlines, tol):
    """One 4-corner loop per outline, same order. None when it is not a rectangle."""
    results = []
    for points in outlines:
        try:
            results.append(rectangle_corners(points, tol))
        except ValueError:
            results.append(None)
    return results


def _surface_items(surfaces):
    """One surface, or a list. None and [] mean the wire is empty.

    A null inside the list is kept so the output stays in the same order.
    """
    if surfaces is None or surfaces == []:
        return None
    if isinstance(surfaces, (list, tuple)):
        return list(surfaces)
    return [surfaces]


def _as_brep(surface):
    """One Brep. A raw Surface is converted with ToBrep."""
    if hasattr(surface, "Faces"):
        return surface
    to_brep = getattr(surface, "ToBrep", None)
    if callable(to_brep):
        brep = to_brep()
        if brep is not None:
            return brep
    raise TypeError("surface must be a Brep. Set the input Type Hint to Brep.")


def _outer_loop(face, rg):
    """Outer loop, or the loop with the most trims when none is marked outer."""
    fallback = None
    fallback_count = -1
    loops = face.Loops
    for i in range(loops.Count):
        candidate = loops[i]
        count = candidate.Trims.Count
        if count > fallback_count:
            fallback = candidate
            fallback_count = count
        if candidate.LoopType == rg.BrepLoopType.Outer:
            return candidate
    return fallback


def _model_start_point(trim):
    """3D model point where this trim starts, in document units.

    BrepTrim.PointAt is the surface (u, v) parameter, not the model point.
    On a document-unit model that parameter is often 0-1, so a face built from
    it is a tiny copy of the rectangle.
    """
    vertex = trim.StartVertex
    if vertex is not None:
        point = vertex.Location
        return (point.X, point.Y, point.Z)
    edge = trim.Edge
    if edge is None:
        raise ValueError("trim has no 3D edge")
    if trim.IsReversed():
        point = edge.PointAtEnd
    else:
        point = edge.PointAtStart
    return (point.X, point.Y, point.Z)


def _boundary_points(brep, rg):
    """3D start point of each outer-loop trim, in loop order."""
    if brep.Faces.Count != 1:
        raise ValueError(
            "expected one face, got {0}".format(brep.Faces.Count)
        )
    loop = _outer_loop(brep.Faces[0], rg)
    if loop is None:
        raise ValueError("surface has no outer loop")
    points = []
    trims = loop.Trims
    for i in range(trims.Count):
        trim = trims[i]
        kind = trim.TrimType
        if kind == rg.BrepTrimType.Seam or kind == rg.BrepTrimType.Singular:
            continue
        points.append(_model_start_point(trim))
    return points


def _brep_from_corners(corners, tol, rg):
    """Untrimmed 4-edge brep. None when the corners are not a surface."""
    return rg.Brep.CreateFromCornerPoints(
        rg.Point3d(corners[0][0], corners[0][1], corners[0][2]),
        rg.Point3d(corners[1][0], corners[1][1], corners[1][2]),
        rg.Point3d(corners[2][0], corners[2][1], corners[2][2]),
        rg.Point3d(corners[3][0], corners[3][1], corners[3][2]),
        tol,
    )


def _one_rebuilt(item, tol, rg):
    """Four-edge brep, or None when this item is not a rectangle."""
    if item is None:
        return None
    try:
        corners = rectangle_corners(_boundary_points(_as_brep(item), rg), tol)
    except (ValueError, TypeError, AttributeError):
        return None
    return _brep_from_corners(corners, tol, rg)


def rebuild_rectangle_surfaces(surfaces, tol):
    """One four-edge brep per surface, same order. None when it is not a rectangle."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    import Rhino.Geometry as rg

    items = _surface_items(surfaces)
    if items is None:
        return None
    return [_one_rebuilt(item, tol, rg) for item in items]


def _self_check_rebuild_rectangle():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """A point on a straight side is removed. A real corner is kept."""
    corners = [
        (0.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (10.0, 5.0, 0.0),
        (0.0, 5.0, 0.0),
    ]
    split = [
        (0.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (10.0, 2.0, 0.0),
        (10.0, 5.0, 0.0),
        (0.0, 5.0, 0.0),
    ]
    two_splits = [
        (0.0, 0.0, 0.0),
        (3.0, 0.0, 0.0),
        (7.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (10.0, 5.0, 0.0),
        (0.0, 5.0, 0.0),
    ]
    near = [
        (0.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (10.0, 2.0, 0.005),
        (10.0, 5.0, 0.0),
        (0.0, 5.0, 0.0),
    ]
    notch = [
        (0.0, 0.0, 0.0),
        (10.0, 0.0, 0.0),
        (12.0, 2.0, 0.0),
        (10.0, 5.0, 0.0),
        (0.0, 5.0, 0.0),
    ]
    xz = [
        (0.0, 0.0, 0.0),
        (8.0, 0.0, 0.0),
        (8.0, 0.0, 4.0),
        (3.0, 0.0, 4.0),
        (0.0, 0.0, 4.0),
    ]
    assert _tolerance(None, TOL_MM) == TOL_MM
    assert _tolerance([], TOL_MM) == TOL_MM
    assert _tolerance(0.0, TOL_MM) == TOL_MM
    assert _tolerance(1.5, TOL_MM) == 1.5
    assert rectangle_corners(corners, TOL_MM) == corners
    assert rectangle_corners(split, TOL_MM) == corners
    assert rectangle_corners(split + [(0.0, 0.0, 0.0)], TOL_MM) == corners
    assert rectangle_corners(two_splits, TOL_MM) == corners
    assert rectangle_corners(near, 0.01) == corners
    assert len(simplify_closed_corners(near, 0.001)) == 5
    assert len(simplify_closed_corners(notch, TOL_MM)) == 5
    assert rectangle_corners(xz, TOL_MM) == [
        (0.0, 0.0, 0.0),
        (8.0, 0.0, 0.0),
        (8.0, 0.0, 4.0),
        (0.0, 0.0, 4.0),
    ]
    try:
        rectangle_corners(notch, TOL_MM)
    except ValueError:
        pass
    else:
        raise AssertionError("notch should not rebuild as a rectangle")
    xz_corners = [
        (0.0, 0.0, 0.0),
        (8.0, 0.0, 0.0),
        (8.0, 0.0, 4.0),
        (0.0, 0.0, 4.0),
    ]
    assert rectangle_corner_sets([split, notch, xz], TOL_MM) == [
        corners, None, xz_corners,
    ]
    assert rectangle_corner_sets([None], TOL_MM) == [None]
    assert _surface_items(None) is None
    assert _surface_items([]) is None
    assert _surface_items([split, None]) == [split, None]


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TOL_MM
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(surfaces, tol):
    _apply_document_mm_defaults()
    if surfaces is None or surfaces == []:
        print("Name inputs: surfaces, tol")
        return None
    return rebuild_rectangle_surfaces(surfaces, _tolerance(tol, TOL_MM))


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _surfaces = surfaces  # noqa: F821
    except NameError:
        print("Name inputs: surfaces, tol")
        rebuilt = None
    else:
        try:
            _tol = tol  # noqa: F821
        except NameError:
            _tol = None
        rebuilt = _run_ghpython(_surfaces, _tol)
elif __name__ == "__main__":
    _self_check_rebuild_rectangle()
    print("self-check passed")
