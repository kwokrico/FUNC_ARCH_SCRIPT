# -*- coding: utf-8 -*-
"""Part of a target curve lying between two other curves.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The two curves may be polylines. Each one must cross the target once. The
result is the target piece between those crossings, in the target direction.

Inputs (rename in the component; Type Hint / Access):
  lines    Curve / List  - exactly 2 curves
  target   Curve / Item  - curve to cut

Outputs (rename in the component):
  between  - target piece between the two curves

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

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


# Gap still counted as a hit, and the shortest curve accepted.
TOL_MM = 0.01
_INPUT_NAMES = "lines, target"


def _as_list(value):
    """Flat items. None means the wire is missing."""
    if value is None:
        return None
    if value == []:
        return []
    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]
    branches = getattr(value, "Branches", None)
    if branches is not None and not hasattr(value, "PointAt"):
        items = []
        for branch in branches:
            for item in branch:
                if item is not None:
                    items.append(item)
        return items
    return [value]


def _require_two(items):
    """Exactly two cutters. None means the wire is missing."""
    if items is None:
        return None
    count = len(items)
    if count != 2:
        raise ValueError("lines must be 2, got {0}".format(count))
    return items


def _between_parameters(t_a, t_b, domain_start, domain_end, length_mm, tol_mm):
    """Ordered parameters on the target domain.

    Both hits must lie on the finite curve. A gap of tol_mm still counts.
    """
    if length_mm <= tol_mm:
        raise ValueError("target length must be > {0} mm".format(tol_mm))
    span = abs(domain_end - domain_start)
    if span <= 0.0:
        raise ValueError("target domain is empty")
    tol_t = tol_mm / length_mm * span
    lo = min(domain_start, domain_end)
    hi = max(domain_start, domain_end)
    for t in (t_a, t_b):
        if t < lo - tol_t or t > hi + tol_t:
            raise ValueError("target does not intersect both lines")
    a = min(hi, max(lo, float(t_a)))
    b = min(hi, max(lo, float(t_b)))
    if abs(a - b) / span * length_mm <= tol_mm:
        raise ValueError("the two lines meet the target at the same point")
    if a <= b:
        return a, b
    return b, a


def _self_check_line_between_two_lines():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    assert _require_two(["a", "b"]) == ["a", "b"]
    assert _require_two(None) is None

    def _raises(call):
        try:
            call()
        except ValueError:
            return
        raise AssertionError("expected ValueError")

    _raises(lambda: _require_two([]))
    _raises(lambda: _require_two(["only"]))
    _raises(lambda: _require_two(["a", "b", "c"]))

    assert _between_parameters(0.2, 0.8, 0.0, 1.0, 100.0, TOL_MM) == (0.2, 0.8)
    assert _between_parameters(0.8, 0.2, 0.0, 1.0, 100.0, TOL_MM) == (0.2, 0.8)
    # 0.01 mm past the start of a 100 mm curve is still a hit.
    assert _between_parameters(-0.00005, 0.5, 0.0, 1.0, 100.0, TOL_MM) == (0.0, 0.5)
    _raises(lambda: _between_parameters(-0.5, 0.5, 0.0, 1.0, 100.0, TOL_MM))
    _raises(lambda: _between_parameters(0.5, 1.5, 0.0, 1.0, 100.0, TOL_MM))
    _raises(lambda: _between_parameters(0.5, 0.5, 0.0, 1.0, 100.0, TOL_MM))
    _raises(lambda: _between_parameters(0.2, 0.8, 0.0, 1.0, TOL_MM, TOL_MM))
    assert _between_parameters(10.0, 30.0, 0.0, 100.0, 100.0, TOL_MM) == (10.0, 30.0)


def _curve_length_mm(curve):
    """Length of a curve. GetLength may return a number or (success, length)."""
    length = curve.GetLength()
    if isinstance(length, tuple):
        length = length[-1]
    return float(length)


def _as_curve(curve, label, tol_mm):
    """Curve, or a line wrapped as a line curve."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    if curve is None:
        raise ValueError("{0} is missing".format(label))
    curve = _unwrap(curve, label)
    if hasattr(curve, "From") and hasattr(curve, "To") and not hasattr(curve, "PointAtStart"):
        curve = rg.LineCurve(curve.From, curve.To)
    if not (hasattr(curve, "PointAt") and hasattr(curve, "Domain")):
        raise ValueError(
            "{0} must be a curve, got {1}. Set Type Hint to Curve.".format(
                label, type(curve).__name__
            )
        )
    if _curve_length_mm(curve) <= tol_mm:
        raise ValueError("{0} length must be > {1} mm".format(label, tol_mm))
    return curve


def _hit_parameter(target, cutter, tol_mm, label):
    """Parameter on target where cutter crosses it once."""
    events = rg.Intersect.Intersection.CurveCurve(target, cutter, tol_mm, tol_mm)
    params = []
    count = 0 if events is None else events.Count
    for index in range(count):
        event = events[index]
        if getattr(event, "IsOverlap", False):
            raise ValueError("{0} overlaps the target".format(label))
        params.append(float(event.ParameterA))
    if len(params) == 0:
        raise ValueError("target does not intersect both lines")
    if len(params) > 1:
        raise ValueError(
            "{0} crosses the target {1} times. One crossing is required.".format(
                label, len(params)
            )
        )
    return params[0]


def line_between_two_lines(lines, target, tol_mm):
    """Target piece between the two curves, or None when lines is missing."""
    pair = _require_two(_as_list(lines))
    if pair is None or target is None:
        return None
    if target == []:
        raise ValueError("target is missing")
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    cutter_a = _as_curve(pair[0], "lines[0]", tol_mm)
    cutter_b = _as_curve(pair[1], "lines[1]", tol_mm)
    target_curve = _as_curve(target, "target", tol_mm)
    t_a = _hit_parameter(target_curve, cutter_a, tol_mm, "lines[0]")
    t_b = _hit_parameter(target_curve, cutter_b, tol_mm, "lines[1]")
    domain = target_curve.Domain
    t0, t1 = _between_parameters(
        t_a, t_b, domain.T0, domain.T1, _curve_length_mm(target_curve), tol_mm
    )
    piece = target_curve.Trim(t0, t1)
    if piece is None:
        raise ValueError("target could not be trimmed between the two lines")
    return piece


def _is_guid(value):
    """True for a System.Guid. False outside Rhino, where System is absent."""
    try:
        import System
    except ImportError:
        return False
    return isinstance(value, System.Guid)


def _geometry_from_guid(guid):
    """Curve geometry for a referenced Rhino object, or None."""
    try:
        import Rhino
    except ImportError:
        return None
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
        objects = getattr(doc, "Objects", None)
        if objects is None:
            continue
        rh_obj = None
        finder = getattr(objects, "FindId", None)
        if callable(finder):
            try:
                rh_obj = finder(guid)
            except Exception:
                rh_obj = None
        if rh_obj is None:
            finder = getattr(objects, "Find", None)
            if callable(finder):
                try:
                    rh_obj = finder(guid)
                except Exception:
                    rh_obj = None
        geometry = getattr(rh_obj, "Geometry", None)
        if geometry is None:
            continue
        duplicate = getattr(geometry, "Duplicate", None)
        if callable(duplicate):
            try:
                copied = duplicate()
            except Exception:
                copied = None
            if copied is not None:
                return copied
        return geometry
    return None


def _unwrap(value, label, depth=0):
    """Grasshopper wrapper, then a document id, to Rhino geometry."""
    if value is None or depth > 5:
        return value
    script_var = getattr(value, "ScriptVariable", None)
    if callable(script_var):
        try:
            unwrapped = script_var()
        except Exception:
            unwrapped = None
        if unwrapped is not None and unwrapped is not value:
            return _unwrap(unwrapped, label, depth + 1)
    wrapped = getattr(value, "Value", None)
    if (
        wrapped is not None
        and not callable(wrapped)
        and wrapped is not value
        and (
            _is_guid(wrapped)
            or hasattr(wrapped, "PointAtStart")
            or (hasattr(wrapped, "From") and hasattr(wrapped, "To"))
        )
    ):
        return _unwrap(wrapped, label, depth + 1)
    if _is_guid(value):
        geometry = _geometry_from_guid(value)
        if geometry is None:
            raise ValueError(
                "{0} is a document id with no curve. "
                "Set lines to Curve / List and target to Curve / Item.".format(label)
            )
        return _unwrap(geometry, label, depth + 1)
    return value


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TOL_MM
    TOL_MM = TOL_MM * scale
    return scale


def _run_ghpython(lines, target):
    _apply_document_mm_defaults()
    if lines is None or target is None:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    return line_between_two_lines(lines, target, TOL_MM)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        between = _run_ghpython(lines, target)  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        between = None
elif __name__ == "__main__":
    _self_check_line_between_two_lines()
    print("self-check passed")
