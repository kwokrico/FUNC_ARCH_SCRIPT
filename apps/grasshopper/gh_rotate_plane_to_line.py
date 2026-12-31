# -*- coding: utf-8 -*-
"""Rotate a plane so one axis follows a line on that plane.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The line direction is start to end. The plane origin does not move.
X or Y spins the plane about its normal until that axis matches the line.
Z tilts the plane until its normal matches the line. X stays as close as
it can. The result stays right-handed: X cross Y = Z.

Inputs (rename in the component; Type Hint / Access):
  plane  Plane / Item  - plane to rotate
  line   Line / Item   - direction on that plane. A line curve is also ok.
  axis   str / Item    - X, Y, or Z (default X). Empty wire uses X.

Outputs (rename in the component):
  aligned  - rotated plane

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


# Shorter than this is not a direction. TOL_MM is a millimetre default.
TOL_MM = 0.001
DEFAULT_AXIS = "X"


def _empty(value):
    return value is None or value == []


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    """Right-handed cross product. X cross Y is Z."""
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a, factor):
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(vector, tol_mm):
    """Unit vector, or None when the vector is shorter than tol_mm."""
    span = _length(vector)
    if span <= tol_mm:
        return None
    return (vector[0] / span, vector[1] / span, vector[2] / span)


def _reject(vector, unit_along):
    """vector with its part along unit_along removed."""
    return _sub(vector, _scale(unit_along, _dot(vector, unit_along)))


def _close(a, b, tol_mm):
    return _length(_sub(a, b)) <= tol_mm


def _axis_name(axis):
    """X, Y, or Z. None, [], and "" use DEFAULT_AXIS."""
    if _empty(axis):
        return DEFAULT_AXIS
    if isinstance(axis, (list, tuple)):
        if len(axis) == 0:
            return DEFAULT_AXIS
        axis = axis[0]
        if _empty(axis):
            return DEFAULT_AXIS
    try:
        text_types = (str, unicode)  # noqa: F821
    except NameError:
        text_types = (str,)
    if isinstance(axis, text_types) and axis.strip() == "":
        return DEFAULT_AXIS
    text = str(axis).strip().upper()
    if text not in ("X", "Y", "Z"):
        raise ValueError("axis must be X, Y, or Z, got {0}".format(axis))
    return text


def _unwrap(value):
    """GH_Plane / GH_Line / GH_Curve store the geometry on .Value."""
    if _empty(value):
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _unwrap(item)
            if found is not None:
                return found
        return None
    type_name = type(value).__name__
    if type_name.startswith("GH_") and hasattr(value, "Value"):
        return _unwrap(value.Value)
    return value


def align_plane_axes(x_axis, y_axis, z_axis, direction, axis, tol_mm):
    """Unit (x, y, z) with `axis` along `direction`.

    X and Y drop any part of the line that leaves the plane, then spin
    about Z. Z uses the line direction as the new normal.
    """
    axis = _axis_name(axis)
    x_axis = _unit(x_axis, tol_mm)
    y_axis = _unit(y_axis, tol_mm)
    z_axis = _unit(z_axis, tol_mm)
    direction = _unit(direction, tol_mm)
    if x_axis is None or y_axis is None or z_axis is None:
        raise ValueError("plane axes are too short")
    if direction is None:
        raise ValueError("line is too short to define an axis")

    if axis == "X":
        new_x = _unit(_reject(direction, z_axis), tol_mm)
        if new_x is None:
            raise ValueError("line is parallel to Z, so it cannot be axis X")
        new_z = z_axis
        new_y = _unit(_cross(new_z, new_x), tol_mm)
        return new_x, new_y, new_z

    if axis == "Y":
        new_y = _unit(_reject(direction, z_axis), tol_mm)
        if new_y is None:
            raise ValueError("line is parallel to Z, so it cannot be axis Y")
        new_z = z_axis
        new_x = _unit(_cross(new_y, new_z), tol_mm)
        return new_x, new_y, new_z

    new_z = direction
    new_x = _unit(_reject(x_axis, new_z), tol_mm)
    if new_x is None:
        new_x = _unit(_reject(y_axis, new_z), tol_mm)
    if new_x is None:
        raise ValueError("line does not define a new X axis")
    new_y = _unit(_cross(new_z, new_x), tol_mm)
    return new_x, new_y, new_z


def _line_direction(line):
    """Start-to-end vector of a line or a line curve."""
    line = _unwrap(line)
    if line is None:
        return None
    if hasattr(line, "From") and hasattr(line, "To"):
        start = line.From
        end = line.To
        return (end.X - start.X, end.Y - start.Y, end.Z - start.Z)
    if hasattr(line, "PointAtStart") and hasattr(line, "PointAtEnd"):
        start = line.PointAtStart
        end = line.PointAtEnd
        return (end.X - start.X, end.Y - start.Y, end.Z - start.Z)
    raise TypeError("line must be a line. Set Type Hint to Line.")


def _plane_parts(plane):
    """Origin and unit-ready X, Y, Z from a Rhino plane."""
    plane = _unwrap(plane)
    if plane is None:
        return None
    if not (hasattr(plane, "Origin") and hasattr(plane, "XAxis")):
        raise TypeError("plane must be a plane. Set Type Hint to Plane.")
    origin = plane.Origin
    return (
        (origin.X, origin.Y, origin.Z),
        (plane.XAxis.X, plane.XAxis.Y, plane.XAxis.Z),
        (plane.YAxis.X, plane.YAxis.Y, plane.YAxis.Z),
        (plane.ZAxis.X, plane.ZAxis.Y, plane.ZAxis.Z),
    )


def _rhino_plane(origin, x_axis, y_axis):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    geometry = Rhino.Geometry
    return geometry.Plane(
        geometry.Point3d(origin[0], origin[1], origin[2]),
        geometry.Vector3d(x_axis[0], x_axis[1], x_axis[2]),
        geometry.Vector3d(y_axis[0], y_axis[1], y_axis[2]),
    )


def _self_check_rotate_plane():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """World XY. A line along Y becomes X, and Z tilts onto X."""
    x_axis = (1.0, 0.0, 0.0)
    y_axis = (0.0, 1.0, 0.0)
    z_axis = (0.0, 0.0, 1.0)
    tol_mm = 1.0e-9

    def _frame(nx, ny, nz):
        assert _close(_cross(nx, ny), nz, tol_mm)
        assert _close(_unit(nx, tol_mm), nx, tol_mm)
        assert _close(_unit(ny, tol_mm), ny, tol_mm)
        assert _close(_unit(nz, tol_mm), nz, tol_mm)

    nx, ny, nz = align_plane_axes(x_axis, y_axis, z_axis, (0.0, 4.0, 0.0), "X", tol_mm)
    assert _close(nx, (0.0, 1.0, 0.0), tol_mm)
    assert _close(ny, (-1.0, 0.0, 0.0), tol_mm)
    assert _close(nz, z_axis, tol_mm)
    _frame(nx, ny, nz)

    # A little tilt off the plane is ignored for X and Y.
    nx, ny, nz = align_plane_axes(
        x_axis, y_axis, z_axis, (0.0, 4.0, 0.2), "X", tol_mm
    )
    assert _close(nx, (0.0, 1.0, 0.0), 1.0e-9)
    assert _close(nz, z_axis, tol_mm)

    nx, ny, nz = align_plane_axes(x_axis, y_axis, z_axis, (0.0, 5.0, 0.0), "y", tol_mm)
    assert _close(nx, x_axis, tol_mm)
    assert _close(ny, y_axis, tol_mm)
    assert _close(nz, z_axis, tol_mm)
    _frame(nx, ny, nz)

    nx, ny, nz = align_plane_axes(x_axis, y_axis, z_axis, (3.0, 0.0, 0.0), "Z", tol_mm)
    assert _close(nz, x_axis, tol_mm)
    _frame(nx, ny, nz)

    nx, ny, nz = align_plane_axes(x_axis, y_axis, z_axis, (0.0, 2.0, 0.0), "Z", tol_mm)
    assert _close(nx, x_axis, tol_mm)
    assert _close(nz, y_axis, tol_mm)
    assert _close(ny, (0.0, 0.0, -1.0), tol_mm)
    _frame(nx, ny, nz)

    assert _axis_name(None) == "X"
    assert _axis_name([]) == "X"
    assert _axis_name("") == "X"
    assert _axis_name(" z ") == "Z"
    assert _unit((0.0, 0.0, 0.0), TOL_MM) is None

    try:
        align_plane_axes(x_axis, y_axis, z_axis, (0.0, 0.0, 1.0), "X", tol_mm)
    except ValueError:
        pass
    else:
        raise AssertionError("line parallel to Z must not become axis X")


def _missing():
    print("Name inputs: plane, line, axis")
    return None


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TOL_MM
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(plane, line, axis):
    _apply_document_mm_defaults()
    parts = _plane_parts(plane)
    direction = _line_direction(line)
    if parts is None or direction is None:
        return _missing()
    origin, x_axis, y_axis, z_axis = parts
    new_x, new_y, _new_z = align_plane_axes(
        x_axis, y_axis, z_axis, direction, axis, TOL_MM
    )
    return _rhino_plane(origin, new_x, new_y)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _plane = plane  # noqa: F821
        _line = line  # noqa: F821
    except NameError:
        aligned = _missing()
    else:
        # axis is optional. A component with only plane and line uses X.
        try:
            _axis = axis  # noqa: F821
        except NameError:
            _axis = None
        aligned = _run_ghpython(_plane, _line, _axis)
elif __name__ == "__main__":
    _self_check_rotate_plane()
    print("self-check passed")
