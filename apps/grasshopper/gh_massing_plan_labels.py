# -*- coding: utf-8 -*-
"""Draw named Grasshopper inputs as plan text beside a massing option.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each extra input you add is one row. The row label is that input's nickname.
A list is comma-separated on the same row: Size: 1, 0.80, 1.20

Inputs (rename in the component; Type Hint / Access):
  massing      Geometry / List  - breps, meshes, or curves of this option
  plane        Plane / Item     - plan the text lies on (default World XY)
  text_height  float / Item     - letter height (default TEXT_HEIGHT_MM)
  gap          float / Item     - distance from the massing to the text (default GAP_MM)
  decimals     int / Item       - rounding for numbers (default 2)

Add further inputs after decimals. Any type, List access. Empty wires are skipped.
Nickname order is row order.

Outputs (rename in the component):
  labels  - text curves on the plan, one row per named input
  text    - the same lines as one string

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


TEXT_HEIGHT_MM = 2000.0
GAP_MM = 5000.0
DEFAULT_DECIMALS = 2
LINE_SPACING = 1.5
FONT_NAME = "Arial"
TEXT_TOL_MM = 0.01
_FIXED_INPUTS = ("massing", "plane", "text_height", "gap", "decimals")
_INPUT_NAMES = (
    "massing, plane, text_height, gap, decimals, then one named input per row"
)


def _empty(value):
    return value is None or value == []


def _positive_length(value, default_mm, name):
    """Length in document units. Empty wire uses default_mm."""
    if _empty(value):
        value = default_mm
    value = float(value)
    if value <= 0.0:
        raise ValueError("{0} must be > 0, got {1}".format(name, value))
    return value


def _decimals(value):
    """Rounding places. Empty wire uses DEFAULT_DECIMALS."""
    if _empty(value):
        return DEFAULT_DECIMALS
    number = int(value)
    if number < 0:
        raise ValueError("decimals must be >= 0, got {0}".format(number))
    return number


def _number_kind(value):
    """'int', 'float', or None. Bool is not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    type_name = type(value).__name__
    if type_name in ("Int32", "Int64", "Int16", "UInt32", "UInt64", "Byte"):
        return "int"
    if type_name in ("Double", "Single", "Decimal"):
        return "float"
    return None


def format_scalar(value, decimals):
    """One value. Whole numbers stay whole. Other numbers use decimals places."""
    if isinstance(value, bool):
        return "True" if value else "False"
    kind = _number_kind(value)
    if kind == "int":
        return str(int(value))
    if kind == "float":
        number = float(value)
        as_int = int(number)
        if number == as_int and abs(number) < 1e15:
            return str(as_int)
        spec = "{0:." + str(int(decimals)) + "f}"
        return spec.format(number)
    return str(value)


def format_row(name, values, decimals):
    """One line: NAME: Value. A list is comma-separated on that line."""
    if not isinstance(values, (list, tuple)):
        values = [values]
    rendered = ", ".join(format_scalar(value, decimals) for value in values)
    return "{0}: {1}".format(name, rendered)


def join_rows(rows):
    """Rows as one string, top row first."""
    return "\n".join(rows)


def label_origin_xy(min_pt, max_pt, gap_mm):
    """World-XY anchor: +X side of the box, at min Y and the base Z."""
    return (max_pt[0] + gap_mm, min_pt[1], min_pt[2])


def row_drop_mm(index, text_height_mm):
    """How far row index sits below the first row, in the plane -Y direction."""
    return index * text_height_mm * LINE_SPACING


def _as_geometry_list(value):
    if _empty(value):
        return []
    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]
    if hasattr(value, "Branches"):
        items = []
        for branch in value.Branches:
            for item in branch:
                if item is not None:
                    items.append(item)
        return items
    return [value]


def _volatile_values(param):
    data = param.VolatileData
    if data is None:
        return []
    values = []
    for branch in data.Branches:
        for item in branch:
            if item is None:
                continue
            value = item.ScriptVariable() if hasattr(item, "ScriptVariable") else item
            if value is None:
                continue
            values.append(value)
    return values


def _is_fixed_input(param):
    nick = param.NickName
    name = param.Name
    return nick in _FIXED_INPUTS or name in _FIXED_INPUTS


def rows_from_component(component, decimals):
    """One formatted row per extra input that has a value."""
    rows = []
    for param in component.Params.Input:
        if _is_fixed_input(param):
            continue
        values = _volatile_values(param)
        if not values:
            continue
        rows.append(format_row(param.NickName, values, decimals))
    return rows


def _plan_plane(plane):
    if _empty(plane):
        return Rhino.Geometry.Plane.WorldXY
    if isinstance(plane, (list, tuple)):
        plane = plane[0]
    return plane


def _union_box(geometries, plane):
    box = None
    for geo in geometries:
        if geo is None or not hasattr(geo, "GetBoundingBox"):
            continue
        item_box = geo.GetBoundingBox(plane)
        if not item_box.IsValid:
            continue
        if box is None:
            box = item_box
        else:
            box.Union(item_box)
    if box is None or not box.IsValid:
        raise ValueError("massing has no bounding box")
    return box


def _text_curves(row, plane, text_height_mm):
    curves = Rhino.Geometry.Curve.CreateTextOutlines(
        row,
        FONT_NAME,
        text_height_mm,
        0,
        True,
        plane,
        0.0,
        TEXT_TOL_MM,
    )
    if curves is None:
        return []
    return list(curves)


def _row_plane(plane, origin_u, origin_v, origin_w, index, text_height_mm):
    drop = row_drop_mm(index, text_height_mm)
    origin = plane.PointAt(origin_u, origin_v - drop, origin_w)
    return Rhino.Geometry.Plane(origin, plane.XAxis, plane.YAxis)


def _labels_on_plane(rows, geometries, plane, text_height_mm, gap_mm):
    box = _union_box(geometries, plane)
    origin_u = box.Max.X + gap_mm
    origin_v = box.Min.Y
    origin_w = box.Min.Z
    labels = []
    for index, row in enumerate(rows):
        row_plane = _row_plane(
            plane, origin_u, origin_v, origin_w, index, text_height_mm,
        )
        labels.extend(_text_curves(row, row_plane, text_height_mm))
    return labels


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TEXT_HEIGHT_MM, GAP_MM, TEXT_TOL_MM
    TEXT_HEIGHT_MM = TEXT_HEIGHT_MM * scale
    GAP_MM = GAP_MM * scale
    TEXT_TOL_MM = TEXT_TOL_MM * scale
    return scale


def _run_ghpython(massing, plane, text_height, gap, decimals):
    _apply_document_mm_defaults()
    if _empty(massing):
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None, None
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    geometries = _as_geometry_list(massing)
    if not geometries:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        return None, None
    height = _positive_length(text_height, TEXT_HEIGHT_MM, "text_height")
    gap_mm = _positive_length(gap, GAP_MM, "gap")
    places = _decimals(decimals)
    rows = rows_from_component(ghenv.Component, places)  # noqa: F821
    if not rows:
        print("Add named inputs after decimals. Each nickname becomes a row.")
        return [], ""
    plan = _plan_plane(plane)
    labels = _labels_on_plane(rows, geometries, plan, height, gap_mm)
    return labels, join_rows(rows)


def _self_check_plan_labels():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    assert format_row("GFA", [12500.5], 2) == "GFA: 12500.50"
    assert format_row("Floors", [12], 2) == "Floors: 12"
    assert format_row("Size", [1.0, 0.8, 1.2], 2) == "Size: 1, 0.80, 1.20"
    assert format_row("Name", "Tower A", 2) == "Name: Tower A"
    assert format_row("Flag", [True], 2) == "Flag: True"
    assert join_rows(["GFA: 12500", "Floors: 12"]) == "GFA: 12500\nFloors: 12"
    assert label_origin_xy(
        (0.0, 0.0, 0.0), (10000.0, 8000.0, 40000.0), 5000.0,
    ) == (15000.0, 0.0, 0.0)
    assert row_drop_mm(0, TEXT_HEIGHT_MM) == 0.0
    assert row_drop_mm(1, TEXT_HEIGHT_MM) == TEXT_HEIGHT_MM * LINE_SPACING
    assert _positive_length(None, TEXT_HEIGHT_MM, "text_height") == TEXT_HEIGHT_MM
    assert _positive_length([], GAP_MM, "gap") == GAP_MM
    assert _decimals(None) == DEFAULT_DECIMALS
    assert _decimals(0) == 0


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        labels, text = _run_ghpython(  # noqa: F821
            massing, plane, text_height, gap, decimals,
        )
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        labels = None
        text = None
elif __name__ == "__main__":
    _self_check_plan_labels()
    print("self-check passed")
