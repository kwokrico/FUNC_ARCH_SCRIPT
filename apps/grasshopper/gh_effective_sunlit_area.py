# -*- coding: utf-8 -*-
"""Effective sunlit facade area from a Ladybug Sun Hours mesh.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  mesh       Mesh / Item   - Ladybug Sun Hours mesh
  hours      float / List  - Ladybug Sun Hours values (one per face)
  threshold  float / Item  - hours that count as effective (default 3)

Outputs (rename in the component):
  total    - sum of face areas where hours >= threshold
  areas    - those face areas (Cull Pattern list)
  pattern  - True/False per face

Comparison is >= (3 means 3+ hours). Area stays in document units squared.
Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

DEFAULT_THRESHOLD = 3.0


def _flatten_hours(hours):
    """List of floats. Unwraps a Ladybug-style object with .values."""
    if hours is None:
        return []
    values_attr = getattr(hours, "values", None)
    if values_attr is not None and not isinstance(hours, (list, tuple, str)):
        if not callable(values_attr):
            hours = values_attr
    if isinstance(hours, (list, tuple)):
        out = []
        for item in hours:
            out.extend(_flatten_hours(item))
        return out
    return [float(hours)]


def _triangle_area(a, b, c):
    """Area of triangle given three (x, y, z) points."""
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    cx = ab[1] * ac[2] - ab[2] * ac[1]
    cy = ab[2] * ac[0] - ab[0] * ac[2]
    cz = ab[0] * ac[1] - ab[1] * ac[0]
    return 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)


def _face_area_points(pts):
    """Face area from 3 or 4 points. Quad is two triangles 0-1-2 and 0-2-3."""
    n = len(pts)
    if n == 3:
        return _triangle_area(pts[0], pts[1], pts[2])
    if n == 4:
        return (
            _triangle_area(pts[0], pts[1], pts[2])
            + _triangle_area(pts[0], pts[2], pts[3])
        )
    raise ValueError("face must have 3 or 4 vertices, got {0}".format(n))


def effective_sunlit_area(face_areas, hours, threshold):
    """Sum face areas where hours[i] >= threshold. Returns total, areas, pattern."""
    if len(face_areas) != len(hours):
        raise ValueError(
            "face_areas ({0}) and hours ({1}) must be the same length".format(
                len(face_areas), len(hours)
            )
        )
    pattern = [h >= threshold for h in hours]
    areas = [a for a, passed in zip(face_areas, pattern) if passed]
    total = 0.0
    for a in areas:
        total += a
    return total, areas, pattern


def face_areas_from_mesh(mesh):
    """Per-face area list from a Rhino.Geometry.Mesh."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required for face_areas_from_mesh")
    areas = []
    verts = mesh.Vertices
    faces = mesh.Faces
    for i in range(faces.Count):
        f = faces[i]
        a = verts[f.A]
        b = verts[f.B]
        c = verts[f.C]
        if f.IsQuad:
            d = verts[f.D]
            pts = (
                (a.X, a.Y, a.Z),
                (b.X, b.Y, b.Z),
                (c.X, c.Y, c.Z),
                (d.X, d.Y, d.Z),
            )
        else:
            pts = (
                (a.X, a.Y, a.Z),
                (b.X, b.Y, b.Z),
                (c.X, c.Y, c.Z),
            )
        areas.append(_face_area_points(pts))
    return areas


def _self_check_effective_sunlit():
    """Filter/sum: 3+ hours keeps faces 2.0 and 4.0."""
    face_areas = [1.0, 2.0, 3.0, 4.0]
    hours = [0.0, 3.0, 2.9, 5.0]
    total, kept, pattern = effective_sunlit_area(face_areas, hours, 3.0)
    assert total == 6.0
    assert kept == [2.0, 4.0]
    assert pattern == [False, True, False, True]
    assert _flatten_hours(None) == []
    assert _flatten_hours(3) == [3.0]
    assert _flatten_hours([1, [2.5]]) == [1.0, 2.5]

    class _Values(object):
        def __init__(self):
            self.values = [0.0, 4.0]

    assert _flatten_hours(_Values()) == [0.0, 4.0]
    assert _triangle_area((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 2.0, 0.0)) == 2.0
    assert _face_area_points((
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
    )) == 1.0


def _run_ghpython(mesh, hours, threshold):
    """GHPython body. Prints and returns Nones on a face/value count mismatch."""
    if threshold is None or threshold == []:
        threshold = DEFAULT_THRESHOLD
    hour_list = _flatten_hours(hours)
    if mesh is None:
        print("mesh is missing")
        return None, None, None
    face_areas = face_areas_from_mesh(mesh)
    if len(hour_list) != len(face_areas):
        print(
            "hours count ({0}) != mesh face count ({1})".format(
                len(hour_list), len(face_areas)
            )
        )
        return None, None, None
    return effective_sunlit_area(face_areas, hour_list, float(threshold))


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        total, areas, pattern = _run_ghpython(mesh, hours, threshold)  # noqa: F821
    except NameError:
        print("Name inputs: mesh, hours, threshold")
        total = None
        areas = None
        pattern = None
elif __name__ == "__main__":
    _self_check_effective_sunlit()
    print("self-check passed")
