# -*- coding: utf-8 -*-
"""Sort curves by polar angle around a reference point in a plane.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each curve is placed by a representative point: closed curves use the area
centroid when available; otherwise the curve domain midpoint. List order
only; curve direction is not reversed.

A referenced Rhino object arrives as a Guid when the Type Hint is not Curve
or Point. Those ids are looked up in the active document.

Inputs (rename in the component; Type Hint / Access):
  crvs        Curve / List  - curves to reorder. Flatten this wire, or set Access to Tree.
                          A referenced Rhino object id is looked up.
  ref         Point / Item  - reference point (sort pivot; a document id is looked up)
  plane       Plane / Item  - plane for clockwise angle (default World XY)
  clockwise   bool / Item   - True sorts clockwise from plane +X toward -Y.
                            Unwired arrives as False and still sorts clockwise.
                            Wire False to sort the other way.

Outputs (rename in the component):
  ordered  - curves in polar order around ref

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


FULL_TURN_RAD = 2.0 * math.pi
AREA_TOL_MM = 0.01
_INPUT_NAMES = "crvs, ref, plane, clockwise"

try:
    _INTEGER_TYPES = (int, long)  # noqa: F821
except NameError:
    _INTEGER_TYPES = (int,)

_TEXT_TYPES = [str]
try:
    _TEXT_TYPES.append(unicode)  # noqa: F821
except NameError:
    pass
try:
    _TEXT_TYPES.append(bytes)
except NameError:
    pass
_TEXT_TYPES = tuple(_TEXT_TYPES)


def _empty(value):
    return value is None or value == []


def _clockwise_toggle(value, source_count=None):
    """True = clockwise sort. An unwired bool arrives as False and stays clockwise.

    source_count is the number of wires on the Grasshopper input.
    0 means unwired. A wired False sorts the other way.
    """
    if source_count == 0:
        return True
    if _empty(value):
        return True
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return True
        value = value[0]
    return bool(value)


def _has_usable_area(area, tol_mm):
    """True when |area| is large enough to trust the centroid.

    Rhino's curve area is signed. Clockwise curves are negative.
    """
    if area is None:
        return False
    return abs(float(area)) > tol_mm


def _is_guid(value):
    """True for a System.Guid. False outside Rhino, where System is absent."""
    try:
        import System
    except ImportError:
        return False
    return isinstance(value, System.Guid)


def _is_number(value):
    if isinstance(value, bool):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _attr(value, name):
    try:
        return getattr(value, name, None)
    except Exception:
        return None


def _geometry_from_docs(guid, docs):
    """Geometry copy for guid in docs. None when no document holds that id."""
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


def _open_docs():
    """Rhino documents that can resolve a referenced object id."""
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
    return docs


def _geometry_from_guid(guid):
    """Geometry for a referenced Rhino object. None when Rhino or the id is missing."""
    try:
        docs = _open_docs()
    except ImportError:
        return None
    return _geometry_from_docs(guid, docs)


def _unwrap(value, depth=0):
    """Grasshopper wrapper, then a document Guid, to Rhino geometry."""
    if value is None or depth > 5:
        return value
    script_var = _attr(value, "ScriptVariable")
    if callable(script_var):
        try:
            unwrapped = script_var()
        except Exception:
            unwrapped = None
        if unwrapped is not None and unwrapped is not value:
            return _unwrap(unwrapped, depth + 1)
    wrapped = _attr(value, "Value")
    if wrapped is not None and not callable(wrapped) and wrapped is not value:
        return _unwrap(wrapped, depth + 1)
    if _is_guid(value):
        geometry = _geometry_from_guid(value)
        if geometry is None:
            raise ValueError(
                "No geometry for object id {0}. "
                "Set crvs to Curve / List and ref to Point / Item.".format(value)
            )
        return _unwrap(geometry, depth + 1)
    return value


def _emit_step(stored_step, branch_count):
    """(emit, next_step). Emit only the first call when a tree runs once per branch."""
    if branch_count <= 1:
        return True, 0
    step = stored_step + 1
    emit = step == 1
    if step >= branch_count:
        step = 0
    return emit, step


def _input_items(value):
    """Python list, one item, a tree, or a .NET list. None means the wire is missing."""
    if value is None:
        return None
    if value == []:
        return []
    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]
    if _is_guid(value):
        return [value]
    branches = _attr(value, "Branches")
    if branches is not None and not hasattr(value, "PointAt"):
        items = []
        for branch in branches:
            for item in branch:
                if item is None:
                    continue
                nested = _input_items(item)
                if nested:
                    items.extend(nested)
        return items
    if hasattr(value, "PointAt") and hasattr(value, "Domain"):
        return [value]
    if hasattr(value, "X") and hasattr(value, "Y") and hasattr(value, "Z"):
        return [value]
    length = _attr(value, "Length")
    if isinstance(length, _INTEGER_TYPES) and not isinstance(value, _TEXT_TYPES):
        return [value[index] for index in range(length) if value[index] is not None]
    count = _attr(value, "Count")
    if isinstance(count, _INTEGER_TYPES) and not hasattr(value, "From"):
        return [value[index] for index in range(count) if value[index] is not None]
    return [value]


def _as_curve(item, index):
    """Curve, or a line wrapped as a line curve. A document id is looked up."""
    item = _unwrap(item)
    if hasattr(item, "PointAt") and hasattr(item, "Domain"):
        return item
    if hasattr(item, "From") and hasattr(item, "To"):
        if not HAS_RHINO:
            raise RuntimeError("Rhino.Geometry is required")
        return rg.LineCurve(item.From, item.To)
    raise ValueError(
        "crvs[{0}] must be a curve, got {1}. Set Type Hint to Curve / List.".format(
            index, type(item).__name__
        )
    )


def _as_curve_list(crvs):
    """Flat list of curves. None means missing input."""
    items = _input_items(crvs)
    if items is None:
        return None
    return [_as_curve(item, index) for index, item in enumerate(items)]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _point_tuple(point):
    """(x, y, z) from a Rhino point or a 3-number sequence."""
    if hasattr(point, "X"):
        return (float(point.X), float(point.Y), float(point.Z))
    if isinstance(point, (list, tuple)) and len(point) >= 3:
        return (float(point[0]), float(point[1]), float(point[2]))
    raise ValueError("ref must be a Point3d or a 3-number sequence")


def _as_ref_point(ref):
    """Point3d, a point object's Location, or a 3-number sequence.

    A document Guid is looked up. A non-sequence is never indexed.
    """
    if isinstance(ref, (list, tuple)):
        if len(ref) == 0:
            raise ValueError("ref is empty. Wire a Point / Item.")
        if len(ref) >= 3 and _is_number(ref[0]) and _is_number(ref[1]) and _is_number(ref[2]):
            return (float(ref[0]), float(ref[1]), float(ref[2]))
        if len(ref) == 1:
            ref = ref[0]
        else:
            raise ValueError(
                "ref must be one point. Set Type Hint to Point and Access to Item."
            )
    ref = _unwrap(ref)
    if isinstance(ref, (list, tuple)):
        return _as_ref_point(ref)
    if hasattr(ref, "X") and hasattr(ref, "Y") and hasattr(ref, "Z"):
        if not (hasattr(ref, "PointAt") and hasattr(ref, "Domain")):
            return ref
    location = _attr(ref, "Location")
    if (
        location is not None
        and hasattr(location, "X")
        and hasattr(location, "Y")
        and hasattr(location, "Z")
    ):
        return location
    raise ValueError(
        "ref must be a point, got {0}. Set Type Hint to Point / Item.".format(
            type(ref).__name__
        )
    )


def _axis_tuple(vector):
    if hasattr(vector, "X"):
        return (float(vector.X), float(vector.Y), float(vector.Z))
    if isinstance(vector, (list, tuple)) and len(vector) >= 3:
        return (float(vector[0]), float(vector[1]), float(vector[2]))
    raise ValueError("plane axis must be a Vector3d or a 3-number sequence")


def _plane_uv(point, origin, x_axis, y_axis):
    """UV of point relative to origin in the plane axes."""
    delta = _sub(point, origin)
    return (_dot(delta, x_axis), _dot(delta, y_axis))


def _sort_angle_key(u, v, clockwise):
    """Sort key from plane +X. Smaller key is earlier when clockwise is True."""
    if clockwise:
        return (-math.atan2(v, u)) % FULL_TURN_RAD
    return math.atan2(v, u) % FULL_TURN_RAD


def sort_indices_by_angle(uv_pairs, clockwise):
    """Stable sort by polar angle. uv_pairs are (u, v) offsets from ref."""
    decorated = []
    for index, (u, v) in enumerate(uv_pairs):
        key = _sort_angle_key(u, v, clockwise)
        decorated.append((key, index))
    decorated.sort()
    return [index for _, index in decorated]


def order_curve_indices(uv_pairs, clockwise):
    """Return indices that reorder curves around ref."""
    if not uv_pairs:
        return []
    return sort_indices_by_angle(uv_pairs, clockwise)


def _self_check_order_curves_by_ref():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    assert _clockwise_toggle(None) is True
    assert _clockwise_toggle([]) is True
    assert _clockwise_toggle(False) is False
    assert _clockwise_toggle(False, 0) is True
    assert _clockwise_toggle(False, 1) is False
    assert _clockwise_toggle(True, 1) is True
    assert _has_usable_area(12.0, AREA_TOL_MM) is True
    assert _has_usable_area(-12.0, AREA_TOL_MM) is True
    assert _has_usable_area(0.0, AREA_TOL_MM) is False

    origin = (0.0, 0.0, 0.0)
    x_axis = (1.0, 0.0, 0.0)
    y_axis = (0.0, 1.0, 0.0)
    assert _plane_uv((2.0, 0.0, 0.0), origin, x_axis, y_axis) == (2.0, 0.0)

    samples = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    uv = [_plane_uv(
        (u, v, 0.0), origin, x_axis, y_axis
    ) for u, v in samples]
    cw = sort_indices_by_angle(uv, True)
    assert cw == [0, 3, 2, 1]
    ccw = sort_indices_by_angle(uv, False)
    assert ccw == [0, 1, 2, 3]

    # Four edge midpoints around a center, in the screenshot order:
    # upper-left, lower-left, upper-right, lower-right.
    # Clockwise from +X is lower-right, lower-left, upper-left, upper-right.
    shot = [(-1.0, 1.0), (-1.0, -1.0), (1.0, 1.0), (1.0, -1.0)]
    shot_uv = [_plane_uv((u, v, 0.0), origin, x_axis, y_axis) for u, v in shot]
    assert sort_indices_by_angle(shot_uv, True) == [3, 1, 0, 2]

    assert _emit_step(0, 4) == (True, 1)
    assert _emit_step(1, 4) == (False, 2)
    assert _emit_step(2, 4) == (False, 3)
    assert _emit_step(3, 4) == (False, 0)
    assert _emit_step(0, 1) == (True, 0)

    tied = [(1.0, 0.0), (1.0, 0.0), (0.0, -1.0)]
    tied_uv = [_plane_uv((u, v, 0.0), origin, x_axis, y_axis) for u, v in tied]
    tied_order = sort_indices_by_angle(tied_uv, True)
    assert tied_order[0] == 0
    assert tied_order[1] == 1
    assert tied_order[0] < tied_order[1]

    class _BareId(object):
        """Stand-in for a document Guid: no coordinates and not a sequence."""

    def _expect_value_error(call):
        try:
            call()
        except ValueError:
            return
        except TypeError as err:
            raise AssertionError("indexed a non-sequence: {0}".format(err))
        raise AssertionError("expected ValueError")

    _expect_value_error(lambda: _as_ref_point(_BareId()))
    _expect_value_error(lambda: _as_ref_point([_BareId()]))
    assert _is_guid(_BareId()) is False

    class _Pt(object):
        def __init__(self, x, y, z):
            self.X = x
            self.Y = y
            self.Z = z

    assert _point_tuple(_as_ref_point(_Pt(1.0, 2.0, 3.0))) == (1.0, 2.0, 3.0)
    assert _point_tuple(_as_ref_point((4.0, 5.0, 6.0))) == (4.0, 5.0, 6.0)
    assert _point_tuple(_as_ref_point([_Pt(7.0, 8.0, 9.0)])) == (7.0, 8.0, 9.0)

    class _PointGeo(object):
        def __init__(self, point):
            self.Location = point

    assert _point_tuple(_as_ref_point(_PointGeo(_Pt(1.5, 2.5, 3.5)))) == (1.5, 2.5, 3.5)

    class _Goo(object):
        def __init__(self, value):
            self.Value = value

    assert _point_tuple(_as_ref_point(_Goo(_Pt(8.0, 7.0, 6.0)))) == (8.0, 7.0, 6.0)

    class _Scripted(object):
        def __init__(self, value):
            self._value = value

        def ScriptVariable(self):
            return self._value

    assert _point_tuple(_as_ref_point(_Scripted(_Pt(1.0, 0.0, 0.0)))) == (1.0, 0.0, 0.0)

    class _CurveLike(object):
        def PointAt(self, t):
            return None

        class Domain(object):
            Mid = 0.0

    assert _as_curve(_CurveLike(), 0).__class__ is _CurveLike
    assert _as_curve(_Goo(_CurveLike()), 1).__class__ is _CurveLike
    _expect_value_error(lambda: _as_curve(_BareId(), 0))

    class _Array(object):
        def __init__(self, items):
            self._items = list(items)
            self.Length = len(self._items)

        def __getitem__(self, index):
            return self._items[index]

    assert len(_as_curve_list(_Array([_CurveLike(), _CurveLike()]))) == 2

    class _Tree(object):
        def __init__(self):
            self.Branches = [[_CurveLike()], [_CurveLike(), _CurveLike()]]

    assert len(_as_curve_list(_Tree())) == 3

    class _Copy(object):
        def __init__(self, location):
            self.Location = location

    class _Geo(object):
        def __init__(self, location):
            self._location = location

        def Duplicate(self):
            return _Copy(self._location)

    class _RhObj(object):
        def __init__(self, geometry):
            self.Geometry = geometry

    class _Table(object):
        def __init__(self, found):
            self._found = found

        def FindId(self, guid):
            return self._found

    class _Doc(object):
        def __init__(self, found):
            self.Objects = _Table(found)

    located = _Pt(9.0, 8.0, 7.0)
    found = _geometry_from_docs("id", [_Doc(_RhObj(_Geo(located)))])
    assert _point_tuple(found.Location) == (9.0, 8.0, 7.0)
    assert _geometry_from_docs("id", [_Doc(None)]) is None

    class _TableFind(object):
        def FindId(self, guid):
            return None

        def Find(self, guid):
            return _RhObj(_Plain())

    class _Plain(object):
        pass

    class _DocFind(object):
        def __init__(self):
            self.Objects = _TableFind()

    assert _geometry_from_docs("id", [_DocFind()]).__class__ is _Plain


def _sort_plane(plane):
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    if _empty(plane):
        return rg.Plane.WorldXY
    if isinstance(plane, (list, tuple)):
        if len(plane) == 0:
            return rg.Plane.WorldXY
        plane = plane[0]
        if _empty(plane):
            return rg.Plane.WorldXY
    plane = _unwrap(plane)
    if hasattr(plane, "XAxis") and hasattr(plane, "YAxis"):
        return plane
    raise ValueError(
        "plane must be a Plane, got {0}. Set Type Hint to Plane / Item.".format(
            type(plane).__name__
        )
    )


def _representative_point(curve):
    """Centroid for a closed curve with area; otherwise domain midpoint.

    Area is signed, so a clockwise curve still uses its centroid.
    """
    if curve.IsClosed:
        props = rg.AreaMassProperties.Compute(curve)
        if props is not None and _has_usable_area(props.Area, AREA_TOL_MM):
            return props.Centroid
    return curve.PointAt(curve.Domain.Mid)


def _curve_uv_pairs(crvs, ref, plane):
    """One (u, v) per curve, relative to ref in plane axes."""
    origin = _point_tuple(ref)
    x_axis = _axis_tuple(plane.XAxis)
    y_axis = _axis_tuple(plane.YAxis)
    uv_pairs = []
    for index, curve in enumerate(crvs):
        if curve is None:
            raise ValueError("crvs[{0}] is None".format(index))
        sample = _representative_point(curve)
        sample_tuple = _point_tuple(sample)
        uv_pairs.append(_plane_uv(sample_tuple, origin, x_axis, y_axis))
    return uv_pairs


def order_curves_by_ref(crvs, ref, plane, clockwise):
    """Reorder crvs by angle around ref in plane. Returns a new list."""
    curve_list = _as_curve_list(crvs)
    if curve_list is None:
        return None
    if len(curve_list) == 0:
        return []
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    work_plane = _sort_plane(plane)
    ref_point = _as_ref_point(ref)
    uv_pairs = _curve_uv_pairs(curve_list, ref_point, work_plane)
    indices = order_curve_indices(uv_pairs, clockwise)
    return [curve_list[i] for i in indices]


def _find_input(nickname):
    """Component input parameter, or None outside Grasshopper."""
    try:
        component = ghenv.Component  # noqa: F821
    except NameError:
        return None
    try:
        inputs = component.Params.Input
    except Exception:
        return None
    for param in inputs:
        nick = getattr(param, "NickName", None)
        name = getattr(param, "Name", None)
        if nick == nickname or name == nickname:
            return param
    return None


def _input_source_count(nickname):
    """Wire count for one component input. None outside Grasshopper."""
    param = _find_input(nickname)
    if param is None:
        return None
    count = getattr(param, "SourceCount", None)
    if isinstance(count, _INTEGER_TYPES):
        return count
    return None


def _volatile_curves(nickname):
    """(items, branch_count) for the whole input tree. (None, 1) when unavailable."""
    param = _find_input(nickname)
    if param is None:
        return None, 1
    data = getattr(param, "VolatileData", None)
    if data is None:
        return None, 1
    branches = getattr(data, "Branches", None)
    if branches is None:
        return None, 1
    items = []
    branch_count = 0
    for branch in branches:
        branch_count += 1
        for item in branch:
            if item is not None:
                items.append(item)
    if branch_count == 0:
        return None, 1
    return items, branch_count


def _emit_this_solve(branch_count):
    """True on the first call of a solve. Later branch calls return False."""
    if branch_count <= 1:
        return True
    try:
        import scriptcontext as sc
        import System
        component = ghenv.Component  # noqa: F821
    except (ImportError, NameError):
        return True
    key = "gh_order_curves_by_ref::{0}".format(component.InstanceGuid)
    now = int(System.Environment.TickCount)
    try:
        stored_step, stored_tick = sc.sticky[key]
    except Exception:
        stored_step, stored_tick = 0, now
    if not isinstance(stored_step, _INTEGER_TYPES):
        stored_step = 0
    try:
        elapsed = abs(now - int(stored_tick))
    except (TypeError, ValueError):
        elapsed = 0
    # Branch calls in one solve are a few milliseconds apart.
    if elapsed > 500:
        stored_step = 0
    emit, step = _emit_step(stored_step, branch_count)
    sc.sticky[key] = (step, now)
    return emit


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global AREA_TOL_MM
    AREA_TOL_MM = AREA_TOL_MM * scale * scale
    return scale


def _run_ghpython(crvs, ref, plane, clockwise):
    _apply_document_mm_defaults()
    items, branch_count = _volatile_curves("crvs")
    if items is None:
        items = crvs
        branch_count = 1
    if items is None or ref is None:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None
    if not _emit_this_solve(branch_count):
        return []
    cw = _clockwise_toggle(clockwise, _input_source_count("clockwise"))
    return order_curves_by_ref(items, ref, plane, cw)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        ordered = _run_ghpython(crvs, ref, plane, clockwise)  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        ordered = None
elif __name__ == "__main__":
    _self_check_order_curves_by_ref()
    print("self-check passed")
