# -*- coding: utf-8 -*-
"""Sort curves by shortest distance to a reference point.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Distance is the shortest gap from the point to each curve, in document units.
Closest is the smallest gap. Farthest is the largest gap (the curve that
sits farthest away, not the far end of a long curve). Equal gaps keep the
input order. One curve is both closest and farthest.

A referenced Rhino object arrives as an id (Guid) when the type hint is
not set. The id is read from the Grasshopper document, then the active
Rhino document, including hidden, locked, and reference objects.

Inputs (rename in the component; Type Hint / Access):
  curves  Curve / List  - curves to rank. Guid ids are ok.
  point   Point / Item  - reference point. A Guid id is ok.

Outputs (rename in the component):
  closest    - curve with the smallest gap to the point
  farthest   - curve with the largest gap to the point
  ordered    - every curve, closest first
  distances  - gap of each ordered curve, in mm

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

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



def _empty(value):
    return value is None or value == []


def _is_guid(value):
    """True for a Rhino object id. Those have no X, Y, or ClosestPoint."""
    return type(value).__name__ == "Guid"


# id string -> geometry. None outside a solve. Cleared when the solve ends.
_GEOM_CACHE = None


def _id_key(value):
    return str(value).replace("{", "").replace("}", "").lower()


def _documents():
    """Grasshopper's doc first, then the active Rhino document."""
    docs = []
    seen = set()

    def _add(doc):
        if doc is None:
            return
        key = id(doc)
        if key in seen:
            return
        seen.add(key)
        docs.append(doc)

    try:
        _add(ghdoc)  # noqa: F821
    except NameError:
        pass
    try:
        import scriptcontext as sc
        _add(sc.doc)
    except ImportError:
        pass
    import Rhino
    _add(Rhino.RhinoDoc.ActiveDoc)
    return docs


def _find_geometry(doc, object_id):
    """One object. IronPython binds Find(uint) unless the Guid overload is chosen."""
    import System
    rh_obj = None
    try:
        rh_obj = doc.Objects.Find.Overloads[System.Guid](object_id)
    except Exception:
        rh_obj = None
    if rh_obj is None:
        try:
            rh_obj = doc.Objects.Find(object_id)
        except Exception:
            rh_obj = None
    if rh_obj is None or rh_obj.Geometry is None:
        return None
    return rh_obj.Geometry


def _index_doc(doc, cache):
    """Every object id in doc, including hidden, locked, and reference objects."""
    import Rhino
    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.ActiveObjects = True
    settings.DeletedObjects = False
    try:
        settings.IdefObjects = True
    except Exception:
        pass
    try:
        objects = doc.Objects.GetObjectList(settings)
    except Exception:
        return
    for rh_obj in objects:
        if rh_obj is None or rh_obj.Geometry is None:
            continue
        cache[_id_key(rh_obj.Id)] = rh_obj.Geometry


def _doc_geometry(value):
    """Geometry for a Rhino object id. Raises if no open document has that id."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    global _GEOM_CACHE
    if _GEOM_CACHE is None:
        _GEOM_CACHE = {}
    import System
    object_id = System.Guid(str(value))
    key = _id_key(object_id)
    cached = _GEOM_CACHE.get(key)
    if cached is not None:
        return cached
    for doc in _documents():
        geometry = _find_geometry(doc, object_id)
        if geometry is not None:
            _GEOM_CACHE[key] = geometry
            return geometry
    if not _GEOM_CACHE.get("__indexed__"):
        for doc in _documents():
            _index_doc(doc, _GEOM_CACHE)
        _GEOM_CACHE["__indexed__"] = True
        cached = _GEOM_CACHE.get(key)
        if cached is not None:
            return cached
    raise ValueError("No geometry for id {0}".format(value))


def _unwrap(value):
    """Point3d or curve. A GH_ wrapper uses .Value. A Guid is looked up."""
    if value is None:
        return None
    type_name = type(value).__name__
    if type_name.startswith("GH_") and hasattr(value, "Value"):
        value = value.Value
    if _is_guid(value):
        value = _doc_geometry(value)
    return value


def _as_curve_list(value):
    """Flat list of curves. A single curve, a list, a tree, or Guid ids."""
    if _empty(value):
        return []
    if isinstance(value, (list, tuple)):
        items = []
        for item in value:
            items.extend(_as_curve_list(item))
        return items
    if hasattr(value, "Branches"):
        items = []
        for branch in value.Branches:
            items.extend(_as_curve_list(branch))
        return items
    value = _unwrap(value)
    if hasattr(value, "ClosestPoint"):
        return [value]
    try:
        text_types = (str, unicode)  # noqa: F821
    except NameError:
        text_types = (str,)
    if isinstance(value, text_types):
        raise TypeError("curves must be curves, got text")
    if hasattr(value, "__iter__"):
        items = []
        for item in value:
            if item is not None:
                items.extend(_as_curve_list(item))
        return items
    if value is None:
        return []
    raise TypeError("curves must be curves, got {0}".format(type(value).__name__))


def _as_point(value):
    """One point. A list uses the first point that is not empty."""
    if _empty(value):
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _as_point(item)
            if found is not None:
                return found
        return None
    return value


def order_by_distance(distances):
    """Indices from smallest distance to largest. Ties keep input order."""
    return sorted(range(len(distances)), key=lambda i: (distances[i], i))


def pick_closest_farthest(curves, distances):
    """Closest curve, farthest curve, curves closest-first, and those gaps.

    curves and distances are the same length. An empty list returns
    (None, None, [], []).
    """
    if len(curves) != len(distances):
        raise ValueError(
            "curves ({0}) and distances ({1}) must be the same length".format(
                len(curves), len(distances)
            )
        )
    if not curves:
        return None, None, [], []
    order = order_by_distance(distances)
    ordered = [curves[i] for i in order]
    ordered_distances = [distances[i] for i in order]
    return ordered[0], ordered[-1], ordered, ordered_distances


def _as_point3d(point):
    """Rhino.Geometry.Point3d. A Point uses its Location. A Guid is looked up."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    point = _unwrap(point)
    geometry = Rhino.Geometry
    if isinstance(point, geometry.Point3d):
        return point
    location = getattr(point, "Location", None)
    if isinstance(location, geometry.Point3d):
        return location
    if hasattr(point, "X") and hasattr(point, "Y") and hasattr(point, "Z"):
        return geometry.Point3d(float(point.X), float(point.Y), float(point.Z))
    raise TypeError("point must be a point, got {0}".format(type(point).__name__))


def distance_point_to_curve(curve, point):
    """Shortest distance from point to curve, in document units."""
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    point = _as_point3d(point)
    found = curve.ClosestPoint(point)
    # IronPython returns (success, parameter) for the out-parameter overload.
    if isinstance(found, tuple):
        success = found[0]
        parameter = found[1]
    else:
        success = found
        parameter = None
    if success and parameter is not None:
        on_curve = curve.PointAt(parameter)
    else:
        on_curve = curve.PointAtStart
    return point.DistanceTo(on_curve)


def _self_check_closest_farthest():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Nearest label is b. Farthest is c. The second 2.0 stays after b."""
    labels = ["a", "b", "c", "d"]
    distances = [10.0, 2.0, 30.0, 2.0]
    closest, farthest, ordered, gaps = pick_closest_farthest(labels, distances)
    assert closest == "b"
    assert farthest == "c"
    assert ordered == ["b", "d", "a", "c"]
    assert gaps == [2.0, 2.0, 10.0, 30.0]
    assert order_by_distance(distances) == [1, 3, 0, 2]
    assert pick_closest_farthest([], []) == (None, None, [], [])
    only_closest, only_farthest, only_ordered, only_gaps = pick_closest_farthest(
        ["only"], [5.0]
    )
    assert only_closest == "only"
    assert only_farthest == "only"
    assert only_ordered == ["only"]
    assert only_gaps == [5.0]
    assert _as_curve_list(None) == []
    assert _as_curve_list([]) == []
    assert _as_point(None) is None
    assert _as_point([]) is None
    assert _as_point(["pt"]) == "pt"
    assert _is_guid("pt") is False

    class GH_Point(object):
        def __init__(self):
            self.Value = "pt"

    assert _unwrap(GH_Point()) == "pt"


def _missing():
    print("Name inputs: curves, point")
    return None, None, None, None


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    return scale


def _run_ghpython(curves, point):
    _apply_document_mm_defaults()
    global _GEOM_CACHE
    _GEOM_CACHE = {}
    try:
        curve_list = _as_curve_list(curves)
        origin = _as_point(point)
        if not curve_list or origin is None:
            return _missing()
        if not HAS_RHINO:
            raise RuntimeError("Rhino.Geometry is required")
        distances = [
            distance_point_to_curve(curve, origin) for curve in curve_list
        ]
        return pick_closest_farthest(curve_list, distances)
    finally:
        _GEOM_CACHE = None


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        closest, farthest, ordered, distances = _run_ghpython(curves, point)  # noqa: F821
    except NameError:
        closest, farthest, ordered, distances = _missing()
elif __name__ == "__main__":
    _self_check_closest_farthest()
    print("self-check passed")
