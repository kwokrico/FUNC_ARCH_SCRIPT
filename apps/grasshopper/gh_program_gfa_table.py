# -*- coding: utf-8 -*-
"""Draw a programme GFA table from JSON at a point.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The JSON is the object from gh_target_vs_provided.py: a programs list plus
totals. The table is the combined totals only. Every object is one value
column. The column title is that object's programme name (several names in
one object are joined with a comma). The first column is the metric label.
origin is the top-left corner. An empty origin uses the plane origin, or
the world origin when the plane wire is empty too.

A metric row is omitted when every value in that row is null. A null in
only some columns is written as null. A null target count leaves delta
count and delta count percent null. Provided count is still shown when
the programmes have one, including when the totals object left it null.
Positive deltas are prefixed with +.
Whole areas and counts drop the decimal part. Percentages keep decimals
places. A delta percentage above 5 or below -5 is bold and underlined.
Exactly 5 and -5 stay plain.
Empty length wires use millimetre defaults scaled to the document.

Each column is at least as wide as its widest lettering, plus padding.
col_width adds more width to every column. Each row is at least as tall
as the letters. row_height raises that height when the wire is set; a
smaller number is ignored so the letters still clear the grid.

Inputs (rename in the component; Type Hint / Access):
  data         str / List    - JSON text, one object or several
  origin       Point / Item  - top-left corner (default world origin)
  plane        Plane / Item  - plane the table lies on (default World XY)
  text_height  float / Item  - letter height (default TEXT_HEIGHT_MM)
  col_width    float / Item  - extra width added to every column (default 0)
  row_height   float / Item  - minimum row height (default: fit the letters)
  decimals     int / Item    - places for percentages and fractional numbers
                               (default 1)

Outputs (rename in the component):
  lines   - grid curves
  labels  - text outlines, one glyph set per cell
  bands   - filled header row (the programme names)
  text    - the same tables as plain text

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import json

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


TEXT_HEIGHT_MM = 1500.0
COL_EXTRA_MM = 0.0
TEXT_TOL_MM = 0.01
BAND_DROP_MM = 1.0
DEFAULT_DECIMALS = 1
# Used only when the font outlines cannot be measured. A full em per
# character stays wider than the glyphs, so a failed measure still clears.
CHAR_WIDTH_RATIO = 1.0
BOLD_WIDTH_RATIO = 1.0
PAD_X_RATIO = 0.65
PAD_Y_RATIO = 0.45
PERCENT_LIMIT = 5.0
UNDERLINE_GAP_RATIO = 0.12
FONT_NAME = "Courier New"
FONT_FALLBACK = "Arial"
EMPTY_TEXT = "null"
_INPUT_NAMES = "data, origin, plane, text_height, col_width, row_height, decimals"
_FONT_WARNED = False


def _column(key, header, kind, align, hide_if_empty, signed):
    return {
        "key": key,
        "header": header,
        "kind": kind,
        "align": align,
        "hide_if_empty": hide_if_empty,
        "signed": signed,
    }


COLUMNS = (
    _column("program_name", "Program", "text", "left", False, False),
    _column("targetGFA", "Target GFA", "number", "right", False, False),
    _column("providedGFA", "Provided GFA", "number", "right", False, False),
    _column("delta_GFA", "Delta GFA", "number", "right", False, True),
    _column("delta_percentage_GFA", "Delta GFA %", "percent", "right", True, True),
    _column("target_count", "Target Count", "number", "right", True, False),
    _column("provided_count", "Provided Count", "number", "right", True, False),
    _column("delta_count", "Delta Count", "number", "right", True, True),
    _column("delta_percentage_count", "Delta Count %", "percent", "right", True, True),
)


def _text_types():
    try:
        return (str, unicode)  # IronPython / Python 2
    except NameError:
        return (str,)


def _is_text(value):
    if isinstance(value, _text_types()):
        return True
    return type(value).__name__ in ("str", "unicode", "String")


def _empty(value):
    return value is None or value == []


def _is_missing(value):
    """Null, blank, or the word null. Zero is a real value."""
    if value is None or value == []:
        return True
    if isinstance(value, bool):
        return False
    if _is_text(value) and value.strip().lower() in ("", "null", "none"):
        return True
    return False


def _with_commas(text):
    """Group the integer part in thousands. text is a plain decimal."""
    sign = ""
    body = text
    if body.startswith("-"):
        sign = "-"
        body = body[1:]
    if "." in body:
        whole, frac = body.split(".", 1)
        frac = "." + frac
    else:
        whole = body
        frac = ""
    groups = []
    while len(whole) > 3:
        groups.append(whole[-3:])
        whole = whole[:-3]
    groups.append(whole)
    groups.reverse()
    return sign + ",".join(groups) + frac


def _is_whole(number):
    nearest = round(number)
    scale = abs(number)
    if scale < 1.0:
        scale = 1.0
    return abs(number - nearest) <= 1e-6 * scale


def format_number(value, decimals, percent, signed):
    """One cell. null stays the word null. Positive deltas gain a plus."""
    if isinstance(value, bool):
        return "True" if value else "False"
    if _is_missing(value):
        return EMPTY_TEXT
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "{0}".format(value)
    places = int(decimals)
    if percent or not _is_whole(number):
        spec = "{0:." + str(places) + "f}"
        text = spec.format(number)
        if not percent and "." in text:
            text = text.rstrip("0").rstrip(".")
    else:
        text = "{0:.0f}".format(number)
    text = _with_commas(text)
    if percent:
        text = "{0}%".format(text)
    if signed and number > 0.0:
        text = "+{0}".format(text)
    return text


def _format_cell(value, column, decimals):
    if column["kind"] == "text":
        if _is_missing(value):
            return EMPTY_TEXT
        return "{0}".format(value)
    return format_number(
        value, decimals, column["kind"] == "percent", column["signed"]
    )


def _flatten(value):
    """One JSON item, a list of them, or a Grasshopper tree."""
    if _empty(value):
        return []
    if isinstance(value, dict):
        return [value]
    branches = getattr(value, "Branches", None)
    if branches is not None and not _is_text(value):
        items = []
        for branch in branches:
            for item in branch:
                items.append(item)
        return items
    if _is_text(value):
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _as_payload(entry):
    if not isinstance(entry, dict):
        raise ValueError("each json item must be an object")
    if "programs" not in entry and "program_name" in entry:
        raise ValueError(
            "json needs a programs list. Pass the whole object, not one programme."
        )
    programs = entry.get("programs")
    if not isinstance(programs, list):
        raise ValueError("json needs a programs list")
    totals = entry.get("totals")
    if "totals" in entry and totals is not None and not isinstance(totals, dict):
        raise ValueError("totals must be an object")
    for index, program in enumerate(programs):
        if not isinstance(program, dict):
            raise ValueError("programs[{0}] must be an object".format(index))
    if len(programs) == 0 and totals is None:
        raise ValueError("programs is empty")
    return entry


def _payloads_from_item(item):
    if isinstance(item, dict):
        return [_as_payload(item)]
    if item is None:
        return []
    text = item if _is_text(item) else "{0}".format(item)
    text = text.strip()
    if text == "":
        return []
    try:
        parsed = json.loads(text)
    except ValueError as exc:
        raise ValueError("data is not valid json: {0}".format(exc))
    if isinstance(parsed, list):
        return [_as_payload(entry) for entry in parsed]
    if isinstance(parsed, dict):
        return [_as_payload(parsed)]
    raise ValueError("json must be an object or a list of objects")


def parse_table_data(data):
    """JSON objects in wire order. An empty wire is an empty list."""
    payloads = []
    for item in _flatten(data):
        payloads.extend(_payloads_from_item(item))
    return payloads


def _blank_cell(text, align, bold):
    return {
        "text": text,
        "align": align,
        "bold": bold,
        "underline": False,
        "x": 0.0,
        "y": 0.0,
    }


def _mark_percent(value, metric):
    """True when a signed percentage is past the 5 percent band."""
    if metric["kind"] != "percent" or not metric["signed"]:
        return False
    if isinstance(value, bool) or _is_missing(value):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return number > PERCENT_LIMIT or number < -PERCENT_LIMIT


def _program_label(program):
    name = program.get("program_name")
    if _is_missing(name):
        return EMPTY_TEXT
    return "{0}".format(name)


def _column_title(payload):
    """Programme names for this column, in list order."""
    names = []
    seen = {}
    for program in payload["programs"]:
        label = _program_label(program)
        if label in seen:
            continue
        seen[label] = True
        names.append(label)
    if len(names) == 0:
        return EMPTY_TEXT
    return ", ".join(names)


def _combined_record(payload):
    """Totals for this object. One programme and no totals uses that programme."""
    totals = payload.get("totals")
    if isinstance(totals, dict):
        return totals
    if len(payload["programs"]) == 1:
        return payload["programs"][0]
    return None


def _sum_program_numbers(payload, key):
    """Sum one numeric field across programmes. None when every value is null."""
    total = None
    for program in payload.get("programs") or []:
        if not isinstance(program, dict):
            continue
        value = program.get(key)
        if _is_missing(value) or isinstance(value, bool) or not _is_number(value):
            continue
        number = float(value)
        if total is None:
            total = number
        else:
            total = total + number
    return total


def _record_value(payload, key):
    """Combined metric. A null provided total falls back to the programmes."""
    record = _combined_record(payload)
    if record is None:
        return None
    value = record.get(key)
    if key == "provided_count" and _is_missing(value):
        summed = _sum_program_numbers(payload, key)
        if summed is not None:
            return summed
    return value


def _metric_all_missing(payloads, key):
    for payload in payloads:
        if not _is_missing(_record_value(payload, key)):
            return False
    return True


def _visible_metrics(payloads):
    visible = []
    for column in COLUMNS:
        if column["key"] == "program_name":
            continue
        if column["hide_if_empty"] and _metric_all_missing(payloads, column["key"]):
            continue
        visible.append(column)
    return visible


def _metric_row(label, values, metric, decimals):
    cells = [_blank_cell(label, "left", False)]
    for value in values:
        marked = _mark_percent(value, metric)
        cell = _blank_cell(
            _format_cell(value, metric, decimals), "right", marked
        )
        cell["underline"] = marked
        cells.append(cell)
    return cells


def _header_row(payloads):
    """Corner is blank. Each value column is titled with its programme name."""
    cells = [_blank_cell("", "left", True)]
    for payload in payloads:
        cells.append(_blank_cell(_column_title(payload), "right", True))
    return cells


def _ink_width(text, char_width_mm, bold):
    width = len(text) * char_width_mm
    if bold:
        width = width * BOLD_WIDTH_RATIO
    return width


def _assign_estimated_ink(rows, text_height_mm):
    """Fallback size used outside Rhino, before the real outlines are measured."""
    char_width_mm = text_height_mm * CHAR_WIDTH_RATIO
    for row in rows:
        for cell in row:
            if cell["text"] == "":
                cell["ink_w"] = 0.0
                cell["ink_h"] = 0.0
            else:
                cell["ink_w"] = _ink_width(cell["text"], char_width_mm, cell["bold"])
                cell["ink_h"] = text_height_mm
            cell["min_x"] = 0.0
            cell["min_y"] = 0.0


def _reflow(layout, col_extra_mm, row_height_mm):
    """Size every column from its widest ink, then add col_extra_mm.

    Row height clears the tallest ink. A larger row_height_mm wins.
    A smaller one does not, so letters cannot cross the grid.
    """
    pad_x_mm = layout["pad_x"]
    pad_y_mm = layout["pad_y"]
    rows = layout["rows"]
    widths = []
    column_count = len(rows[0])
    for index in range(column_count):
        longest = 0.0
        for row in rows:
            ink = row[index]["ink_w"]
            if ink > longest:
                longest = ink
        widths.append(longest + pad_x_mm + pad_x_mm + col_extra_mm)
    tallest = 0.0
    for row in rows:
        for cell in row:
            if cell["ink_h"] > tallest:
                tallest = cell["ink_h"]
    if tallest <= 0.0:
        tallest = layout["text_height"]
    fitted = tallest + pad_y_mm + pad_y_mm
    if row_height_mm is None or row_height_mm < fitted:
        row_height = fitted
    else:
        row_height = row_height_mm
    _place_cells(rows, widths, layout["top"], row_height, pad_x_mm)
    width = 0.0
    for col_width in widths:
        width = width + col_width
    layout["col_widths"] = widths
    layout["width"] = width
    layout["row_height"] = row_height
    layout["height"] = len(rows) * row_height


def _place_cells(rows, col_widths, top, row_height_mm, pad_x_mm):
    """Left ink starts after the pad. Right ink ends before the pad.

    min_x / min_y are the outline bounds relative to the text baseline
    origin, so a left side bearing does not stick out of the cell.
    """
    for row_index, row in enumerate(rows):
        row_top = top - row_index * row_height_mm
        row_bottom = row_top - row_height_mm
        cursor = 0.0
        for cell, col_width in zip(row, col_widths):
            ink_w = cell["ink_w"]
            ink_h = cell["ink_h"]
            free = row_height_mm - ink_h
            if free < 0.0:
                free = 0.0
            if cell["align"] == "right":
                cell["x"] = cursor + col_width - pad_x_mm - cell["min_x"] - ink_w
            else:
                cell["x"] = cursor + pad_x_mm - cell["min_x"]
            cell["y"] = row_bottom + (free / 2.0) - cell["min_y"]
            cursor = cursor + col_width


def _measure_rows(payloads, decimals):
    """Header of programme names, then one row per combined metric."""
    metrics = _visible_metrics(payloads)
    rows = [_header_row(payloads)]
    kinds = ["header"]
    for metric in metrics:
        values = []
        for payload in payloads:
            values.append(_record_value(payload, metric["key"]))
        rows.append(_metric_row(metric["header"], values, metric, decimals))
        kinds.append("metric")
    return rows, kinds


def layout_table(
    payloads, text_height_mm, decimals, col_width_mm=0.0, row_height_mm=None,
):
    """One table. +X right, +Y up, top-left at the local origin.

    col_width_mm is extra width on every column. row_height_mm raises the
    row when it is taller than the letters.
    """
    text_height_mm = float(text_height_mm)
    if text_height_mm <= 0.0:
        raise ValueError(
            "text_height must be > 0, got {0}".format(text_height_mm)
        )
    col_extra_mm = float(col_width_mm)
    if col_extra_mm < 0.0:
        raise ValueError("col_width must be >= 0, got {0}".format(col_extra_mm))
    if row_height_mm is not None:
        row_height_mm = float(row_height_mm)
        if row_height_mm <= 0.0:
            raise ValueError(
                "row_height must be > 0, got {0}".format(row_height_mm)
            )
    pad_x_mm = text_height_mm * PAD_X_RATIO
    pad_y_mm = text_height_mm * PAD_Y_RATIO
    rows, kinds = _measure_rows(payloads, decimals)
    _assign_estimated_ink(rows, text_height_mm)
    layout = {
        "rows": rows,
        "kinds": kinds,
        "pad_x": pad_x_mm,
        "pad_y": pad_y_mm,
        "text_height": text_height_mm,
        "char_width": text_height_mm * CHAR_WIDTH_RATIO,
        "top": 0.0,
    }
    _reflow(layout, col_extra_mm, row_height_mm)
    return layout


def table_lines(layout):
    """Grid segments in local coordinates, including the outer border."""
    top = layout["top"]
    width = layout["width"]
    row_height = layout["row_height"]
    row_count = len(layout["rows"])
    bottom = top - row_count * row_height
    lines = []
    for index in range(row_count + 1):
        y = top - index * row_height
        lines.append(((0.0, y), (width, y)))
    x_positions = [0.0]
    cursor = 0.0
    for col_width in layout["col_widths"]:
        cursor = cursor + col_width
        x_positions.append(cursor)
    for x_pos in x_positions:
        lines.append(((x_pos, top), (x_pos, bottom)))
    return lines


def table_bands(layout):
    """Filled header row, plus one band for each programme and the total."""
    top = layout["top"]
    width = layout["width"]
    row_height = layout["row_height"]
    bands = []
    for index, kind in enumerate(layout["kinds"]):
        if kind not in ("header", "section"):
            continue
        row_top = top - index * row_height
        bands.append([
            (0.0, row_top),
            (width, row_top),
            (width, row_top - row_height),
            (0.0, row_top - row_height),
        ])
    return bands


def _format_block(rows):
    widths = []
    column_count = len(rows[0])
    for index in range(column_count):
        width = 0
        for row in rows:
            size = len(row[index])
            if size > width:
                width = size
        widths.append(width)
    lines = []
    for row_index, row in enumerate(rows):
        parts = []
        for index, cell in enumerate(row):
            if index == 0:
                parts.append(cell.ljust(widths[index]))
            else:
                parts.append(cell.rjust(widths[index]))
        lines.append("  ".join(parts))
        if row_index == 0:
            lines.append("  ".join("-" * width for width in widths))
    return "\n".join(lines)


def plain_text(layout):
    """One monospace block. Value columns are right-aligned."""
    rows = []
    for row in layout["rows"]:
        rows.append([cell["text"] for cell in row])
    return _format_block(rows)


def _positive_length(value, default_mm, name):
    """Length in document units. Empty wire uses default_mm."""
    if _empty(value):
        value = default_mm
    value = float(value)
    if value <= 0.0:
        raise ValueError("{0} must be > 0, got {1}".format(name, value))
    return value


def _non_negative_length(value, default_mm, name):
    """Zero is allowed. Empty wire uses default_mm."""
    if _empty(value):
        value = default_mm
    value = float(value)
    if value < 0.0:
        raise ValueError("{0} must be >= 0, got {1}".format(name, value))
    return value


def _optional_row_height(value):
    """None fits the letters. A wired height must be > 0."""
    if _empty(value):
        return None
    value = float(value)
    if value <= 0.0:
        raise ValueError("row_height must be > 0, got {0}".format(value))
    return value


def _decimals(value):
    if _empty(value):
        return DEFAULT_DECIMALS
    number = int(value)
    if number < 0:
        raise ValueError("decimals must be >= 0, got {0}".format(number))
    return number


def _is_number(value):
    if isinstance(value, bool):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _xyz_from_sequence(value):
    """(x, y) or (x, y, z). A list of points is not a sequence of numbers."""
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    if not all(_is_number(item) for item in value[:3]):
        return None
    z_value = value[2] if len(value) > 2 else 0.0
    return (float(value[0]), float(value[1]), float(z_value))


def _origin_xyz(origin):
    """(x, y, z) or None when the wire is empty. A list uses the first point."""
    if _empty(origin):
        return None
    direct = _xyz_from_sequence(origin)
    if direct is not None:
        return direct
    if isinstance(origin, (list, tuple)):
        if len(origin) == 0:
            return None
        origin = origin[0]
        if origin is None:
            return None
        direct = _xyz_from_sequence(origin)
        if direct is not None:
            return direct
    if hasattr(origin, "X") and hasattr(origin, "Y"):
        z_value = getattr(origin, "Z", 0.0)
        return (float(origin.X), float(origin.Y), float(z_value))
    raise ValueError("origin must be a point")


def _unwrap_plane(plane):
    if _empty(plane):
        return None
    if isinstance(plane, (list, tuple)):
        if len(plane) == 0:
            return None
        plane = plane[0]
    if plane is None:
        return None
    if hasattr(plane, "IsValid") and not plane.IsValid:
        return None
    return plane


def _anchor_plane(origin, plane):
    import Rhino.Geometry as rg

    given_plane = _unwrap_plane(plane)
    point_xyz = _origin_xyz(origin)
    if given_plane is None and point_xyz is None:
        return rg.Plane.WorldXY
    if point_xyz is None:
        return given_plane
    point = rg.Point3d(point_xyz[0], point_xyz[1], point_xyz[2])
    if given_plane is None:
        return rg.Plane(point, rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    return rg.Plane(point, given_plane.XAxis, given_plane.YAxis)


def _warn_font():
    global _FONT_WARNED
    if _FONT_WARNED:
        return
    _FONT_WARNED = True
    print(
        "Text font failed. Grid is still drawn. Install {0} or {1}.".format(
            FONT_NAME, FONT_FALLBACK
        )
    )


def _capture_outlines(text, text_height_mm, bold):
    """Real letter bounds on World XY. Width is what the column must clear."""
    import Rhino.Geometry as rg

    if text == "":
        return {
            "width": 0.0,
            "height": 0.0,
            "min_x": 0.0,
            "min_y": 0.0,
            "curves": [],
        }
    curves = _text_curves(text, rg.Plane.WorldXY, text_height_mm, bold)
    if not curves:
        char_width_mm = text_height_mm * CHAR_WIDTH_RATIO
        return {
            "width": _ink_width(text, char_width_mm, bold),
            "height": text_height_mm,
            "min_x": 0.0,
            "min_y": 0.0,
            "curves": [],
        }
    bbox = None
    for curve in curves:
        box = curve.GetBoundingBox(True)
        if bbox is None:
            bbox = box
        else:
            bbox.Union(box)
    return {
        "width": bbox.Max.X - bbox.Min.X,
        "height": bbox.Max.Y - bbox.Min.Y,
        "min_x": bbox.Min.X,
        "min_y": bbox.Min.Y,
        "curves": curves,
    }


def fit_measured_text(layout, text_height_mm, col_extra_mm, row_height_mm):
    """Replace the estimated ink with measured outlines, then resize the grid."""
    cache = {}
    for row in layout["rows"]:
        for cell in row:
            key = (cell["text"], cell["bold"])
            if key not in cache:
                cache[key] = _capture_outlines(
                    cell["text"], text_height_mm, cell["bold"]
                )
            size = cache[key]
            cell["ink_w"] = size["width"]
            cell["ink_h"] = size["height"]
            cell["min_x"] = size["min_x"]
            cell["min_y"] = size["min_y"]
            cell["curves"] = size["curves"]
    _reflow(layout, col_extra_mm, row_height_mm)


def _move_curves(curves, anchor, x_pos, y_pos):
    """Copy outlines from World XY onto the cell baseline."""
    import Rhino.Geometry as rg

    source = rg.Plane.WorldXY
    dest = rg.Plane(
        anchor.PointAt(float(x_pos), float(y_pos)),
        anchor.XAxis,
        anchor.YAxis,
    )
    transform = rg.Transform.PlaneToPlane(source, dest)
    moved = []
    for curve in curves:
        copy = curve.DuplicateCurve()
        copy.Transform(transform)
        moved.append(copy)
    return moved


def _text_curves(text, plane, text_height_mm, bold):
    import Rhino.Geometry as rg

    style = 1 if bold else 0
    curves = rg.Curve.CreateTextOutlines(
        text, FONT_NAME, text_height_mm, style, True, plane, 0.0, TEXT_TOL_MM,
    )
    if curves is None:
        curves = rg.Curve.CreateTextOutlines(
            text, FONT_FALLBACK, text_height_mm, style, True, plane, 0.0, TEXT_TOL_MM,
        )
    if curves is None:
        _warn_font()
        return []
    return list(curves)


def _band_geometry(anchor, corners):
    """Surface dropped slightly along -Z so it does not flicker against the grid."""
    import Rhino.Geometry as rg

    axis = anchor.ZAxis
    points = []
    for x_pos, y_pos in corners:
        point = anchor.PointAt(float(x_pos), float(y_pos))
        points.append(rg.Point3d(
            point.X - axis.X * BAND_DROP_MM,
            point.Y - axis.Y * BAND_DROP_MM,
            point.Z - axis.Z * BAND_DROP_MM,
        ))
    points.append(points[0])
    curve = rg.Polyline(points).ToNurbsCurve()
    breps = rg.Brep.CreatePlanarBreps(curve)
    if not breps:
        return [curve]
    return list(breps)


def underline_segments(layout, text_height_mm):
    """A line under each marked percentage, just below its ink."""
    gap_mm = float(text_height_mm) * UNDERLINE_GAP_RATIO
    segments = []
    for row in layout["rows"]:
        for cell in row:
            if not cell.get("underline"):
                continue
            if cell["ink_w"] <= 0.0:
                continue
            x0 = cell["x"] + cell["min_x"]
            x1 = x0 + cell["ink_w"]
            y_pos = cell["y"] + cell["min_y"] - gap_mm
            segments.append(((x0, y_pos), (x1, y_pos)))
    return segments


def draw_table(layout, origin, plane, text_height_mm):
    import Rhino.Geometry as rg

    anchor = _anchor_plane(origin, plane)
    lines = []
    labels = []
    bands = []
    for start, end in table_lines(layout):
        lines.append(rg.LineCurve(
            anchor.PointAt(float(start[0]), float(start[1])),
            anchor.PointAt(float(end[0]), float(end[1])),
        ))
    for row in layout["rows"]:
        for cell in row:
            if cell["text"] == "":
                continue
            cached = cell.get("curves")
            if cached:
                labels.extend(_move_curves(cached, anchor, cell["x"], cell["y"]))
                continue
            text_plane = rg.Plane(
                anchor.PointAt(float(cell["x"]), float(cell["y"])),
                anchor.XAxis,
                anchor.YAxis,
            )
            labels.extend(_text_curves(
                cell["text"], text_plane, text_height_mm, cell["bold"],
            ))
    for start, end in underline_segments(layout, text_height_mm):
        labels.append(rg.LineCurve(
            anchor.PointAt(float(start[0]), float(start[1])),
            anchor.PointAt(float(end[0]), float(end[1])),
        ))
    for corners in table_bands(layout):
        bands.extend(_band_geometry(anchor, corners))
    return lines, labels, bands


def _missing_inputs():
    print("Name inputs: {0}".format(_INPUT_NAMES))
    return None, None, None, None


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global TEXT_HEIGHT_MM, COL_EXTRA_MM, TEXT_TOL_MM, BAND_DROP_MM
    TEXT_HEIGHT_MM = TEXT_HEIGHT_MM * scale
    COL_EXTRA_MM = COL_EXTRA_MM * scale
    TEXT_TOL_MM = TEXT_TOL_MM * scale
    BAND_DROP_MM = BAND_DROP_MM * scale
    return scale


def _run_ghpython(data, origin, plane, text_height, col_width, row_height, decimals):
    _apply_document_mm_defaults()
    if _empty(data):
        return _missing_inputs()
    height = _positive_length(text_height, TEXT_HEIGHT_MM, "text_height")
    col_extra = _non_negative_length(col_width, COL_EXTRA_MM, "col_width")
    row_min = _optional_row_height(row_height)
    places = _decimals(decimals)
    payloads = parse_table_data(data)
    if not payloads:
        return _missing_inputs()
    layout = layout_table(payloads, height, places, col_extra, row_min)
    text = plain_text(layout)
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    fit_measured_text(layout, height, col_extra, row_min)
    lines, labels, bands = draw_table(layout, origin, plane, height)
    return lines, labels, bands, text


def _sample_text():
    return """{
  "programs": [
    {
      "program_name": "Hospitality",
      "targetGFA": 22500.0,
      "providedGFA": 24800.0,
      "delta_GFA": 2300.0,
      "delta_percentage_GFA": 10.222222222222223,
      "target_count": null,
      "provided_count": null,
      "delta_count": null,
      "delta_percentage_count": null
    }
  ],
  "totals": {
    "targetGFA": 22500.0,
    "providedGFA": 24800.0,
    "delta_GFA": 2300.0,
    "delta_percentage_GFA": 10.222222222222223,
    "target_count": null,
    "provided_count": null,
    "delta_count": null,
    "delta_percentage_count": null
  }
}"""


def _count_sample():
    return {
        "programs": [
            {
                "program_name": "Office",
                "targetGFA": 1000.0,
                "providedGFA": 1100.0,
                "delta_GFA": 100.0,
                "delta_percentage_GFA": 10.0,
                "target_count": 10,
                "provided_count": 12,
                "delta_count": 2,
                "delta_percentage_count": 20.0,
            },
            {
                "program_name": "Retail",
                "targetGFA": 300.0,
                "providedGFA": 300.0,
                "delta_GFA": 0.0,
                "delta_percentage_GFA": 0.0,
                "target_count": None,
                "provided_count": None,
                "delta_count": None,
                "delta_percentage_count": None,
            },
        ],
        "totals": {
            "targetGFA": 1300.0,
            "providedGFA": 1400.0,
            "delta_GFA": 100.0,
            "delta_percentage_GFA": 7.6923076923076925,
            "target_count": 10,
            "provided_count": 12,
            "delta_count": 2,
            "delta_percentage_count": 20.0,
        },
    }


def _row_texts(layout):
    return [[cell["text"] for cell in row] for row in layout["rows"]]


def _self_check_program_gfa_table():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Combined totals only. Each column is titled with the programme name."""
    assert format_number(22500.0, 1, False, False) == "22,500"
    assert format_number(2300.0, 1, False, True) == "+2,300"
    assert format_number(10.222222222222223, 1, True, True) == "+10.2%"
    assert format_number(None, 1, False, False) == "null"
    assert format_number(-2, 1, False, True) == "-2"
    assert format_number(0, 1, True, True) == "0.0%"
    assert format_number(12.0, 1, False, False) == "12"
    assert format_number(10.5, 1, False, False) == "10.5"
    assert _with_commas("-1234567.5") == "-1,234,567.5"
    assert _with_commas("22500") == "22,500"
    assert _with_commas("500") == "500"

    assert parse_table_data(None) == []
    assert parse_table_data([]) == []
    assert parse_table_data("  ") == []
    assert _origin_xyz(None) is None
    assert _origin_xyz((1.0, 2.0, 3.0)) == (1.0, 2.0, 3.0)
    assert _positive_length(None, TEXT_HEIGHT_MM, "text_height") == TEXT_HEIGHT_MM
    assert _decimals(None) == DEFAULT_DECIMALS

    try:
        parse_table_data("not json")
        assert False, "invalid json should fail"
    except ValueError as exc:
        assert "json" in "{0}".format(exc).lower()
    try:
        parse_table_data('{"totals": {}}')
        assert False, "missing programs should fail"
    except ValueError as exc:
        assert "programs" in "{0}".format(exc)

    payloads = parse_table_data(_sample_text())
    assert len(payloads) == 1
    layout = layout_table(payloads, 1000.0, 1)
    rows = _row_texts(layout)
    assert rows[0] == ["", "Hospitality"]
    assert rows[1] == ["Target GFA", "22,500"]
    assert rows[2] == ["Provided GFA", "24,800"]
    assert rows[3] == ["Delta GFA", "+2,300"]
    assert rows[4] == ["Delta GFA %", "+10.2%"]
    assert layout["rows"][4][1]["bold"] is True
    assert layout["rows"][4][1]["underline"] is True
    assert layout["rows"][4][0]["underline"] is False
    assert layout["rows"][3][1]["underline"] is False
    marks = underline_segments(layout, 1000.0)
    assert len(marks) == 1
    marked = layout["rows"][4][1]
    gap_mm = 1000.0 * UNDERLINE_GAP_RATIO
    assert abs(marks[0][0][0] - (marked["x"] + marked["min_x"])) < 1e-6
    assert abs(marks[0][1][0] - (marked["x"] + marked["min_x"] + marked["ink_w"])) < 1e-6
    assert abs(marks[0][0][1] - (marked["y"] + marked["min_y"] - gap_mm)) < 1e-6
    assert layout["rows"][0][1]["bold"] is True
    assert layout["rows"][1][0]["bold"] is False
    assert layout["rows"][1][0]["align"] == "left"
    assert layout["rows"][1][1]["align"] == "right"
    assert layout["kinds"] == ["header", "metric", "metric", "metric", "metric"]
    assert abs(layout["top"]) < 1e-9
    assert len(layout["rows"]) == 5
    assert abs(layout["height"] - 5.0 * layout["row_height"]) < 1e-6

    label_cell = layout["rows"][1][0]
    assert abs(label_cell["x"] - layout["pad_x"]) < 1e-6
    title_cell = layout["rows"][0][1]
    assert abs(
        title_cell["y"]
        - (layout["top"] - layout["pad_y"] - layout["text_height"])
    ) < 1e-6
    assert abs((title_cell["y"] - label_cell["y"]) - layout["row_height"]) < 1e-6
    ink = _ink_width(title_cell["text"], layout["char_width"], True)
    right_edge = layout["col_widths"][0] + layout["col_widths"][1]
    assert abs((title_cell["x"] + ink) - (right_edge - layout["pad_x"])) < 1e-6

    lines = table_lines(layout)
    horizontal = [line for line in lines if line[0][1] == line[1][1]]
    vertical = [line for line in lines if line[0][0] == line[1][0]]
    assert len(horizontal) == 6
    assert len(vertical) == 3
    ys = [line[0][1] for line in horizontal]
    assert abs(max(ys) - layout["top"]) < 1e-6
    assert abs(min(ys) - (layout["top"] - layout["height"])) < 1e-6
    bands = table_bands(layout)
    assert len(bands) == 1
    assert bands[0][0] == (0.0, layout["top"])

    shown = plain_text(layout)
    assert "Hospitality" in shown.splitlines()[0]
    assert shown.count("Hospitality") == 1
    assert "+10.2%" in shown
    assert "Target Count" not in shown
    assert "Provided Count" not in shown
    assert "null" not in shown
    assert "\n\n" not in shown

    provided_only = {
        "programs": [
            {
                "program_name": "Hotel",
                "targetGFA": 1000.0,
                "providedGFA": 1100.0,
                "delta_GFA": 100.0,
                "delta_percentage_GFA": 10.0,
                "target_count": None,
                "provided_count": 4,
                "delta_count": None,
                "delta_percentage_count": None,
            },
            {
                "program_name": "Retail",
                "targetGFA": 200.0,
                "providedGFA": 200.0,
                "delta_GFA": 0.0,
                "delta_percentage_GFA": 0.0,
                "target_count": None,
                "provided_count": 6,
                "delta_count": None,
                "delta_percentage_count": None,
            },
        ],
        "totals": {
            "targetGFA": 1200.0,
            "providedGFA": 1300.0,
            "delta_GFA": 100.0,
            "delta_percentage_GFA": 8.333333333333334,
            "target_count": None,
            "provided_count": None,
            "delta_count": None,
            "delta_percentage_count": None,
        },
    }
    provided_layout = layout_table([provided_only], 1000.0, 1)
    provided_rows = _row_texts(provided_layout)
    provided_labels = [row[0] for row in provided_rows]
    assert "Provided Count" in provided_labels
    assert "Target Count" not in provided_labels
    assert "Delta Count" not in provided_labels
    assert "Delta Count %" not in provided_labels
    assert ["Provided Count", "10"] in provided_rows

    combined = layout_table(payloads + [_count_sample()], 1000.0, 1)
    combined_rows = _row_texts(combined)
    assert combined_rows[0] == ["", "Hospitality", "Office, Retail"]
    assert combined_rows[1] == ["Target GFA", "22,500", "1,300"]
    assert combined_rows[4] == ["Delta GFA %", "+10.2%", "+7.7%"]
    gfa_percent = None
    count_percent = None
    for row in combined["rows"]:
        if row[0]["text"] == "Delta GFA %":
            gfa_percent = row
        if row[0]["text"] == "Delta Count %":
            count_percent = row
    assert gfa_percent[1]["underline"] is True
    assert gfa_percent[2]["underline"] is True
    assert count_percent[0]["text"] == "Delta Count %"
    assert count_percent[1]["underline"] is False
    assert count_percent[2]["bold"] is True
    assert count_percent[2]["underline"] is True
    percent_metric = COLUMNS[4]
    number_metric = COLUMNS[3]
    assert _mark_percent(5.0, percent_metric) is False
    assert _mark_percent(-5.0, percent_metric) is False
    assert _mark_percent(5.01, percent_metric) is True
    assert _mark_percent(-5.01, percent_metric) is True
    assert _mark_percent(None, percent_metric) is False
    assert _mark_percent(12.0, number_metric) is False
    count_row = None
    for row in combined_rows:
        if row[0] == "Target Count":
            count_row = row
    assert count_row == ["Target Count", "null", "10"]
    assert "null" in plain_text(combined)
    assert len(parse_table_data(json.dumps(payloads + payloads))) == 2
    side_by_side = layout_table(
        parse_table_data(json.dumps(payloads + payloads)), 1000.0, 1
    )
    assert [cell["text"] for cell in side_by_side["rows"][0]] == [
        "", "Hospitality", "Hospitality",
    ]
    assert len(side_by_side["col_widths"]) == 3

    no_total = {
        "programs": [_count_sample()["programs"][0]],
    }
    bare = layout_table([no_total], 1000.0, 1)
    assert _row_texts(bare)[0] == ["", "Office"]
    assert _row_texts(bare)[1] == ["Target GFA", "1,000"]
    assert bare["kinds"][0] == "header"
    assert "section" not in bare["kinds"]
    assert len(table_bands(bare)) == 1

    wider = layout_table(payloads, 1000.0, 1, 500.0, None)
    assert abs(wider["col_widths"][0] - (layout["col_widths"][0] + 500.0)) < 1e-6
    assert abs(wider["col_widths"][1] - (layout["col_widths"][1] + 500.0)) < 1e-6
    taller = layout_table(payloads, 1000.0, 1, 0.0, 8000.0)
    assert abs(taller["row_height"] - 8000.0) < 1e-6
    cramped = layout_table(payloads, 1000.0, 1, 0.0, 10.0)
    assert cramped["row_height"] >= layout["row_height"] - 1e-6
    assert _non_negative_length(None, COL_EXTRA_MM, "col_width") == COL_EXTRA_MM
    assert _optional_row_height(None) is None
    assert _optional_row_height([]) is None


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        try:
            _col_width = col_width  # noqa: F821
        except NameError:
            _col_width = None
        try:
            _row_height = row_height  # noqa: F821
        except NameError:
            _row_height = None
        lines, labels, bands, text = _run_ghpython(  # noqa: F821
            data, origin, plane, text_height, _col_width, _row_height, decimals,
        )
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        lines = None
        labels = None
        bands = None
        text = None
elif __name__ == "__main__":
    _self_check_program_gfa_table()
    print("self-check passed")
