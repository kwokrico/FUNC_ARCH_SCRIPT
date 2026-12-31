# -*- coding: utf-8 -*-
"""Gross floor area of closed massings on one Rhino layer.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Reads the open Rhino document. layer accepts a short name, a full path
(Parent::Child), or an Elefront layer id (a Guid). The chosen layer and every
nested layer under it are measured: SF includes Townhouse_Mid, Apt::LowRise,
Mall::Phase1, Office, and the other programme layers. A leaf such as
Townhouse_Mid counts only itself. The component does not watch the document.
Wire a Button or a Boolean Toggle to update. The model is read only while
that input is True. A Button press reads once and keeps the last result
after it releases.

One closed solid is one building. Height is the world-Z span of that solid.
Footprint is the flat bottom (courtyard holes subtracted). Storeys are how
many whole floor heights fit in that height. GFA is footprint area times
those storeys, in document units squared. A setback solid uses the ground
footprint for every storey.

A vertical solid extrusion is measured from its bottom profile, without
building a brep. Other closed solids use the flat bottom face. A mass whose
bounding box misses the region is left unmeasured.

A mass inside a block is counted when that mass's own layer is in the chosen
branch. Each placed copy is measured in world space, including a copy nested
inside other blocks. The block instance's layer is not used.

Inputs (rename in the component; Type Hint / Access):
  layer         str or Guid / Item - layer name, full path, or Elefront layer id
  floor_height  float / Item       - storey height (default FLOOR_HEIGHT_MM)
  region        Curve or Guid / Item - optional closed curve; empty Guid counts every mass
  update        bool / Item        - Button or Toggle; True reads the model (default off)

Outputs (rename in the component):
  total_gfa       - sum of building GFA, document units squared
  building_count  - closed masses that passed the layer and region filters
  data            - JSON string of the same totals plus one record per building
  contours        - closed footprint curves of the counted masses, outer rings and holes

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import json
import math

try:
    import Rhino
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    Rhino = None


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

FLOOR_HEIGHT_MM = 4200.0
DOWN_NORMAL_Z = -0.996
BOTTOM_Z_TOL_FACTOR = 50.0
CONTOUR_LIFT_FACTOR = 2.0
MIN_CUT_MM = 1e-6
FLOOR_RATIO_EPS = 1e-9
POINT_ON_EDGE_TOL = 1e-9
AREA_EPS = 1e-12
BLOCK_DEPTH_MAX = 8
_INPUT_NAMES = "layer, floor_height, region, update"
_BUILDING_KEYS = (
    "index",
    "name",
    "object_id",
    "footprint_area",
    "height",
    "floors",
    "gfa",
    "centroid",
    "layer",
)
_RECORD_KEYS = (
    "layer",
    "floor_height",
    "total_gfa",
    "building_count",
    "buildings",
    "by_layer",
    "skipped",
)
_EMPTY_GUID = "00000000-0000-0000-0000-000000000000"
_GUID_PART_LENGTHS = (8, 4, 4, 4, 12)


def _empty(value):
    return value is None or value == []


def _text_types():
    try:
        return (str, unicode)  # IronPython / Python 2
    except NameError:
        return (str,)


def _unwrap_item(value):
    """First item when Grasshopper passed a one-element list or .NET list."""
    if isinstance(value, _text_types()) or isinstance(value, bool):
        return value
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return None
        return value[0]
    count = getattr(value, "Count", None)
    if isinstance(count, int) and count >= 0 and hasattr(value, "__getitem__"):
        if count == 0:
            return None
        try:
            return value[0]
        except Exception:
            return value
    return value


def _is_guid_text(text):
    parts = str(text).strip().split("-")
    if len(parts) != 5:
        return False
    for part, length in zip(parts, _GUID_PART_LENGTHS):
        if len(part) != length:
            return False
        for char in part:
            if char not in "0123456789abcdefABCDEF":
                return False
    return True


def _guid_key(value):
    """Lowercase guid text, '' for an empty Guid, or None when value is not a guid."""
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None
    type_name = type(value).__name__
    if type_name in ("Guid", "GH_Guid"):
        nested = getattr(value, "Value", None)
        if type(nested).__name__ == "Guid":
            value = nested
        text = str(value).strip().lower()
        if not _is_guid_text(text):
            return None
        if text == _EMPTY_GUID:
            return ""
        return text
    if isinstance(value, _text_types()) and _is_guid_text(str(value).strip()):
        text = str(value).strip().lower()
        if text == _EMPTY_GUID:
            return ""
        return text
    return None


def _is_blank(value):
    """Empty wire, empty string, or Guid.Empty."""
    if _empty(value):
        return True
    if _guid_key(value) == "":
        return True
    if isinstance(value, _text_types()) and str(value).strip() == "":
        return True
    return False


def _fail(message):
    print(message)
    print("Name inputs: {0}".format(_INPUT_NAMES))
    return None, None, None, []


def floor_height_mm(value, default_mm):
    """Storey height. Empty wire uses default_mm."""
    if _empty(value):
        value = default_mm
    value = float(value)
    if value <= 0.0:
        raise ValueError("floor_height must be > 0, got {0}".format(value))
    return value


def update_requested(value):
    """True when a Button is pressed or a Toggle is on. An empty wire is off."""
    value = _unwrap_item(value)
    if _empty(value):
        return False
    if isinstance(value, bool):
        return value
    nested = getattr(value, "Value", None)
    if isinstance(nested, bool):
        return nested
    if isinstance(value, (int, float)):
        return float(value) != 0.0
    return False


def mass_height(z_min, z_max):
    """World-Z span. The base does not have to sit at Z = 0."""
    height = float(z_max) - float(z_min)
    if height < 0.0:
        raise ValueError("height is negative")
    return height


def whole_floors(height, floor_height):
    """Whole storeys that fit. A leftover shorter than one storey is not a floor."""
    height = float(height)
    floor_height = float(floor_height)
    if floor_height <= 0.0:
        raise ValueError("floor_height must be > 0, got {0}".format(floor_height))
    if height <= 0.0:
        return 0
    return int(math.floor(height / floor_height + FLOOR_RATIO_EPS))


def gfa_from_footprint(footprint_area, floors):
    """Footprint area times whole storeys."""
    area = float(footprint_area)
    count = int(floors)
    if area < 0.0:
        raise ValueError("footprint_area must be >= 0, got {0}".format(area))
    if count < 0:
        raise ValueError("floors must be >= 0, got {0}".format(count))
    return area * count


def net_footprint_area(outer_area, hole_areas):
    """Outer contour area minus courtyard holes."""
    total = float(outer_area)
    if total < 0.0:
        raise ValueError("outer area must be >= 0, got {0}".format(total))
    if hole_areas:
        for hole in hole_areas:
            hole = float(hole)
            if hole < 0.0:
                raise ValueError("hole area must be >= 0, got {0}".format(hole))
            total -= hole
    if total < 0.0:
        raise ValueError("footprint area is negative")
    return total


def weighted_centroid(parts):
    """Area-weighted centroid. parts is (area, (x, y, z)); a hole area is negative."""
    total = 0.0
    sum_x = 0.0
    sum_y = 0.0
    sum_z = 0.0
    for area, xyz in parts:
        area = float(area)
        total += area
        sum_x += area * float(xyz[0])
        sum_y += area * float(xyz[1])
        sum_z += area * float(xyz[2])
    if abs(total) <= AREA_EPS:
        raise ValueError("footprint area is 0")
    return (sum_x / total, sum_y / total, sum_z / total)


def _layer_key(text):
    """Case-folded layer path. Spaces around '::' are ignored."""
    parts = [part.strip().lower() for part in str(text).split("::")]
    return "::".join(parts)


def matching_layer_paths(layers, query):
    """Full paths that match query.

    layers is (full_path, short_name) pairs. A query that contains '::' matches
    the full path only. Any other query matches the short name only, not child
    layers. Comparison is case-insensitive.
    """
    if query is None:
        return []
    key = _layer_key(query)
    if key == "":
        return []
    found = []
    if "::" in key:
        for full_path, _name in layers:
            if _layer_key(full_path) == key:
                found.append(full_path)
        return found
    for full_path, name in layers:
        if _layer_key(name) == key:
            found.append(full_path)
    return found


def branch_paths(layers, target_path):
    """target_path plus every nested layer. layers is (full_path, short_name)."""
    key = _layer_key(target_path)
    if key == "":
        return []
    prefix = key + "::"
    found = []
    for full_path, _name in layers:
        folded = _layer_key(full_path)
        if folded == key or folded.startswith(prefix):
            found.append(full_path)
    return found


def select_layer_path(layers, query):
    """Return (full_path, error). layers is (full_path, short_name, guid_text).

    A guid selects that layer id. Any other query matches a short name or a
    full path. The caller expands nested layers with branch_paths.
    """
    if _is_blank(query):
        return None, "layer is missing"
    guid = _guid_key(query)
    if guid is not None:
        for full_path, _name, layer_id in layers:
            if str(layer_id).strip().lower() == guid:
                return full_path, None
        return None, "Layer not found: {0}".format(query)
    pairs = [(full_path, name) for full_path, name, _layer_id in layers]
    matches = matching_layer_paths(pairs, query)
    if not matches:
        return None, "Layer not found: {0}".format(query)
    if len(matches) > 1:
        return None, (
            "Layer name matches more than one layer: {0}. Use a full path."
        ).format(", ".join(matches))
    return matches[0], None


def _on_segment(px, py, ax, ay, bx, by):
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > POINT_ON_EDGE_TOL:
        return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    if dot < -POINT_ON_EDGE_TOL:
        return False
    length_sq = (bx - ax) * (bx - ax) + (by - ay) * (by - ay)
    if dot - length_sq > POINT_ON_EDGE_TOL:
        return False
    return True


def point_in_polygon(x, y, polygon):
    """True when (x, y) is inside the ring or on its boundary."""
    points = list(polygon)
    if len(points) >= 2 and points[0] == points[-1]:
        points = points[:-1]
    count = len(points)
    if count < 3:
        raise ValueError("region needs at least 3 points")
    x = float(x)
    y = float(y)
    for index in range(count):
        ax, ay = points[index]
        bx, by = points[(index + 1) % count]
        if _on_segment(x, y, float(ax), float(ay), float(bx), float(by)):
            return True
    inside = False
    previous = count - 1
    for index in range(count):
        xi = float(points[index][0])
        yi = float(points[index][1])
        xj = float(points[previous][0])
        yj = float(points[previous][1])
        crosses = (yi > y) != (yj > y)
        if crosses:
            denom = yj - yi
            if denom != 0.0:
                x_hit = (xj - xi) * (y - yi) / denom + xi
                if x < x_hit:
                    inside = not inside
        previous = index
    return inside


def keep_mass(x, y, region_polygon):
    """Empty region counts the mass. Otherwise the point must be inside or on the boundary."""
    if region_polygon is None or region_polygon == []:
        return True
    return point_in_polygon(x, y, region_polygon)


def ring_area_centroid(points):
    """Signed shoelace area and XY centroid. A repeated closing point is dropped.

    Returns (signed_area, (cx, cy)). signed_area is 0 and the centroid is None
    when the ring has fewer than 3 points or the area is 0.
    """
    pts = []
    for point in points:
        pts.append((float(point[0]), float(point[1])))
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    count = len(pts)
    if count < 3:
        return 0.0, None
    twice = 0.0
    sum_x = 0.0
    sum_y = 0.0
    for index in range(count):
        x0, y0 = pts[index]
        x1, y1 = pts[(index + 1) % count]
        cross = x0 * y1 - x1 * y0
        twice += cross
        sum_x += (x0 + x1) * cross
        sum_y += (y0 + y1) * cross
    if abs(twice) <= AREA_EPS:
        return 0.0, None
    return 0.5 * twice, (sum_x / (3.0 * twice), sum_y / (3.0 * twice))


def boxes_miss(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1):
    """True when two XY boxes do not touch. A shared edge still counts as a hit."""
    return (
        float(ax1) < float(bx0)
        or float(bx1) < float(ax0)
        or float(ay1) < float(by0)
        or float(by1) < float(ay0)
    )


def segment_is_plumb(dx, dy, dz):
    """True when a segment is within the bottom-face tilt limit of world Z."""
    dx = float(dx)
    dy = float(dy)
    dz = float(dz)
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length <= AREA_EPS:
        return False
    return abs(dz) / length >= -DOWN_NORMAL_Z


def normal_is_level(z_component):
    """True when a unit normal is within the bottom-face tilt limit of world Z."""
    return abs(float(z_component)) >= -DOWN_NORMAL_Z


def face_sits_on_base(z0, z1, base_z, z_tolerance):
    """True when a face is flat and lies on the base within z_tolerance."""
    z0 = float(z0)
    z1 = float(z1)
    if z1 < z0:
        z0, z1 = z1, z0
    if z1 - z0 > float(z_tolerance):
        return False
    return abs(z0 - float(base_z)) <= float(z_tolerance)


def block_member_id(member_id, instance_ids):
    """Object id. Placed block ids are appended, outer block first."""
    member = "" if member_id is None else str(member_id)
    if not instance_ids:
        return member
    parts = [member]
    for item in instance_ids:
        parts.append("" if item is None else str(item))
    return "@".join(parts)


def layers_overlap(definition_layers, selected_layers):
    """True when a block definition contains an object on a selected layer."""
    for index in definition_layers:
        if index in selected_layers:
            return True
    return False


def building_record(
    index, name, object_id, footprint_area, height, floors, centroid, layer_path="",
):
    """One building. An empty name becomes Building 01, Building 02, and so on."""
    index = int(index)
    if name is None or str(name).strip() == "":
        name = "Building {0:02d}".format(index)
    else:
        name = str(name)
    floors = int(floors)
    gfa = gfa_from_footprint(footprint_area, floors)
    return {
        "index": index,
        "name": name,
        "object_id": "" if object_id is None else str(object_id),
        "footprint_area": float(footprint_area),
        "height": float(height),
        "floors": floors,
        "gfa": gfa,
        "centroid": [float(centroid[0]), float(centroid[1]), float(centroid[2])],
        "layer": "" if layer_path is None else str(layer_path),
    }


def by_layer(buildings):
    """GFA and building count grouped by layer path, in first-seen order."""
    order = []
    totals = {}
    counts = {}
    for building in buildings:
        path = building.get("layer", "")
        if path not in totals:
            order.append(path)
            totals[path] = 0.0
            counts[path] = 0
        totals[path] += float(building["gfa"])
        counts[path] += 1
    summary = []
    for path in order:
        summary.append({
            "layer": path,
            "building_count": counts[path],
            "gfa": totals[path],
        })
    return summary


def gfa_record(layer, floor_height, buildings, skipped):
    """Totals plus the building list. Areas stay in document units squared."""
    total = 0.0
    for building in buildings:
        total += float(building["gfa"])
    return {
        "layer": layer,
        "floor_height": float(floor_height),
        "total_gfa": total,
        "building_count": len(buildings),
        "buildings": list(buildings),
        "by_layer": by_layer(buildings),
        "skipped": int(skipped),
    }


def record_json(record):
    """JSON text for a later label script. Keys match gfa_record."""
    return json.dumps(record)


def _self_check_massing_gfa():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Floor count, GFA, region filter, fast-path gates, block ids, layer match, and JSON keys. No Rhino."""
    assert floor_height_mm(None, FLOOR_HEIGHT_MM) == FLOOR_HEIGHT_MM
    assert floor_height_mm([], FLOOR_HEIGHT_MM) == FLOOR_HEIGHT_MM
    assert floor_height_mm(3500.0, FLOOR_HEIGHT_MM) == 3500.0
    try:
        floor_height_mm(0.0, FLOOR_HEIGHT_MM)
        raised = False
    except ValueError:
        raised = True
    assert raised
    assert update_requested(None) is False
    assert update_requested([]) is False
    assert update_requested(False) is False
    assert update_requested(True) is True
    assert update_requested(0) is False
    assert update_requested(1) is True

    class _Flag(object):
        def __init__(self, value):
            self.Value = value

    assert update_requested(_Flag(True)) is True
    assert update_requested(_Flag(False)) is False

    assert mass_height(5000.0, 53000.0) == 48000.0
    assert whole_floors(12000.0, 4000.0) == 3
    assert whole_floors(4000.0, 4000.0) == 1
    assert whole_floors(3999.0, 4000.0) == 0
    assert whole_floors(11999.0, 4000.0) == 2
    assert whole_floors(0.0, 4000.0) == 0
    assert gfa_from_footprint(100.0, 3) == 300.0
    assert gfa_from_footprint(80.0, 0) == 0.0
    assert net_footprint_area(100.0, [10.0, 5.0]) == 85.0
    centroid = weighted_centroid([
        (100.0, (0.0, 0.0, 0.0)),
        (-25.0, (0.0, 0.0, 0.0)),
    ])
    assert abs(centroid[0]) < 1e-9
    assert abs(centroid[1]) < 1e-9

    assert keep_mass(100.0, 100.0, None) is True
    assert keep_mass(100.0, 100.0, []) is True
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert keep_mass(5.0, 5.0, square) is True
    assert keep_mass(15.0, 5.0, square) is False
    assert keep_mass(0.0, 5.0, square) is True
    assert keep_mass(0.0, 0.0, square) is True

    area, centroid_xy = ring_area_centroid(
        [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    )
    assert abs(area - 100.0) < 1e-9
    assert abs(centroid_xy[0] - 5.0) < 1e-9
    assert abs(centroid_xy[1] - 5.0) < 1e-9
    area_cw, centroid_cw = ring_area_centroid(
        [(0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0), (0.0, 0.0)]
    )
    assert abs(area_cw + 100.0) < 1e-9
    assert abs(centroid_cw[0] - 5.0) < 1e-9
    assert abs(centroid_cw[1] - 5.0) < 1e-9
    empty_area, empty_centroid = ring_area_centroid([(0.0, 0.0), (1.0, 0.0)])
    assert empty_area == 0.0
    assert empty_centroid is None

    assert segment_is_plumb(0.0, 0.0, 12.0) is True
    assert segment_is_plumb(1.0, 0.0, 1.0) is False
    assert segment_is_plumb(0.0, 0.0, 0.0) is False
    assert normal_is_level(-1.0) is True
    assert normal_is_level(0.996) is True
    assert normal_is_level(0.9) is False
    assert face_sits_on_base(0.0, 0.0, 0.0, 0.5) is True
    assert face_sits_on_base(0.0, 10.0, 0.0, 0.5) is False
    assert face_sits_on_base(5.0, 5.0, 0.0, 0.5) is False
    assert boxes_miss(0.0, 0.0, 1.0, 1.0, 2.0, 2.0, 3.0, 3.0) is True
    assert boxes_miss(0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 2.0, 1.0) is False
    assert boxes_miss(0.0, 0.0, 2.0, 2.0, 1.0, 1.0, 1.5, 1.5) is False
    assert block_member_id("abc", []) == "abc"
    assert block_member_id("abc", ["outer"]) == "abc@outer"
    assert block_member_id("abc", ["outer", "inner"]) == "abc@outer@inner"
    assert block_member_id(None, ["outer"]) == "@outer"
    selected_layers = set([2, 3])
    assert layers_overlap([1, 2], selected_layers) is True
    assert layers_overlap([1], selected_layers) is False
    assert layers_overlap([], selected_layers) is False

    layers = [
        ("Site::Massing", "Massing"),
        ("Site::Massing::Tower", "Tower"),
        ("Other::Massing", "Massing"),
    ]
    assert matching_layer_paths(layers, "Tower") == ["Site::Massing::Tower"]
    assert matching_layer_paths(layers, "Site") == []
    assert matching_layer_paths(layers, "site::massing") == ["Site::Massing"]
    assert matching_layer_paths(layers, "Site :: Massing") == ["Site::Massing"]
    assert matching_layer_paths(layers, "Massing") == [
        "Site::Massing",
        "Other::Massing",
    ]

    sketch = [
        ("Massing Sketch", "Massing Sketch", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
        ("Massing Sketch::Option 1", "Option 1", ""),
        ("Massing Sketch::SF", "SF", "11111111-2222-3333-4444-555555555555"),
        ("Massing Sketch::SF::Townhouse_Mid", "Townhouse_Mid", ""),
        ("Massing Sketch::SF::Townhouse_End", "Townhouse_End", ""),
        ("Massing Sketch::SF::Apt", "Apt", ""),
        ("Massing Sketch::SF::Apt::LowRise", "LowRise", ""),
        ("Massing Sketch::SF::Apt::MidRise", "MidRise", ""),
        ("Massing Sketch::SF::Mall", "Mall", ""),
        ("Massing Sketch::SF::Mall::Phase1", "Phase1", ""),
        ("Massing Sketch::SF::Office", "Office", ""),
    ]
    pairs = [(path, name) for path, name, _layer_id in sketch]
    selected, error = select_layer_path(sketch, "SF")
    assert error is None
    assert selected == "Massing Sketch::SF"
    assert branch_paths(pairs, selected) == [
        "Massing Sketch::SF",
        "Massing Sketch::SF::Townhouse_Mid",
        "Massing Sketch::SF::Townhouse_End",
        "Massing Sketch::SF::Apt",
        "Massing Sketch::SF::Apt::LowRise",
        "Massing Sketch::SF::Apt::MidRise",
        "Massing Sketch::SF::Mall",
        "Massing Sketch::SF::Mall::Phase1",
        "Massing Sketch::SF::Office",
    ]
    apt, error = select_layer_path(sketch, "Massing Sketch::SF::Apt")
    assert error is None
    assert branch_paths(pairs, apt) == [
        "Massing Sketch::SF::Apt",
        "Massing Sketch::SF::Apt::LowRise",
        "Massing Sketch::SF::Apt::MidRise",
    ]
    mid, error = select_layer_path(sketch, "Townhouse_Mid")
    assert error is None
    assert branch_paths(pairs, mid) == ["Massing Sketch::SF::Townhouse_Mid"]
    by_id, error = select_layer_path(sketch, "11111111-2222-3333-4444-555555555555")
    assert error is None
    assert by_id == "Massing Sketch::SF"
    assert select_layer_path(sketch, _EMPTY_GUID)[1] == "layer is missing"

    class Guid(object):
        def __str__(self):
            return _EMPTY_GUID

    assert _guid_key(Guid()) == ""
    assert _is_blank(Guid()) is True

    building = building_record(
        1, "", "abc", 100.0, 12000.0, 3, (1.0, 2.0, 3.0),
        "Massing Sketch::SF::Townhouse_Mid",
    )
    assert building["name"] == "Building 01"
    assert building["gfa"] == 300.0
    assert building["floors"] == 3
    assert building["layer"] == "Massing Sketch::SF::Townhouse_Mid"
    named = building_record(
        2, "Tower A", None, 50.0, 8000.0, 2, (4.0, 5.0, 6.0),
        "Massing Sketch::SF::Apt::LowRise",
    )
    assert named["name"] == "Tower A"
    assert named["object_id"] == ""
    record = gfa_record("Massing Sketch::SF", 4000.0, [building, named], 2)
    assert record["total_gfa"] == 400.0
    assert record["building_count"] == 2
    assert record["skipped"] == 2
    assert record["by_layer"] == [
        {
            "layer": "Massing Sketch::SF::Townhouse_Mid",
            "building_count": 1,
            "gfa": 300.0,
        },
        {
            "layer": "Massing Sketch::SF::Apt::LowRise",
            "building_count": 1,
            "gfa": 100.0,
        },
    ]
    parsed = json.loads(record_json(record))
    for key in _RECORD_KEYS:
        assert key in parsed
    for key in _BUILDING_KEYS:
        assert key in parsed["buildings"][0]
    assert parsed["buildings"][0]["centroid"] == [1.0, 2.0, 3.0]


def _require_rhino():
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")


def _model_tolerance(doc):
    tolerance = float(doc.ModelAbsoluteTolerance)
    if tolerance <= 0.0:
        return MIN_CUT_MM
    return tolerance


def _bottom_z_tolerance(tolerance):
    return float(tolerance) * BOTTOM_Z_TOL_FACTOR


def _try_plane(curve, tolerance):
    """(True, plane) when the curve is planar within tolerance."""
    result = curve.TryGetPlane(float(tolerance))
    if isinstance(result, tuple):
        if len(result) >= 2 and result[0]:
            return True, result[1]
        return False, None
    if result:
        return True, result
    return False, None


def _face_normal(face):
    domain_u = face.Domain(0)
    domain_v = face.Domain(1)
    normal = face.NormalAt(domain_u.Mid, domain_v.Mid)
    if isinstance(normal, tuple):
        if len(normal) == 0:
            return None
        normal = normal[-1]
    return normal


def _is_bottom_normal(normal, inward):
    if normal is None or normal.Length <= AREA_EPS:
        return False
    normal.Unitize()
    if inward:
        return normal.Z >= -DOWN_NORMAL_Z
    return normal.Z <= DOWN_NORMAL_Z


def _dispose(geometry):
    """Release a curve or brep this script created. Document objects are not passed in."""
    if geometry is None:
        return
    dispose = getattr(geometry, "Dispose", None)
    if not callable(dispose):
        return
    try:
        dispose()
    except Exception:
        return


def _dispose_many(geometries):
    seen = set()
    for geometry in geometries:
        if geometry is None:
            continue
        key = id(geometry)
        if key in seen:
            continue
        seen.add(key)
        _dispose(geometry)


def _points_metrics(points):
    """Positive area and centroid from a ring. None when the area is 0."""
    signed, xy = ring_area_centroid(points)
    area = abs(signed)
    if xy is None or area <= AREA_EPS:
        return None
    return area, (xy[0], xy[1], float(points[0][2]))


def _polyline_xyz(curve):
    """World points when the curve is a polyline. None otherwise."""
    getter = getattr(curve, "TryGetPolyline", None)
    if not callable(getter):
        return None
    result = getter()
    poly = None
    if isinstance(result, tuple):
        if len(result) >= 2 and result[0]:
            poly = result[1]
    elif result:
        poly = result
    if poly is None:
        return None
    count = getattr(poly, "Count", None)
    if not isinstance(count, int) or count < 2:
        return None
    points = []
    for index in range(count):
        point = poly[index]
        points.append((float(point.X), float(point.Y), float(point.Z)))
    return points


def _curve_metrics(curve):
    """Positive area and centroid. Polyline rings stay in Python."""
    points = _polyline_xyz(curve)
    if points is not None:
        return _points_metrics(points)
    props = Rhino.Geometry.AreaMassProperties.Compute(curve)
    if props is None or props.Area <= AREA_EPS:
        return None
    centroid = props.Centroid
    return (
        float(props.Area),
        (float(centroid.X), float(centroid.Y), float(centroid.Z)),
    )


def _metrics_from_parts(parts, z_min, z_max, centroid_z=None):
    """Footprint dict from signed area parts. None when the net area is not positive."""
    if not parts:
        return None
    try:
        centroid = weighted_centroid(parts)
    except ValueError:
        return None
    area = 0.0
    for part_area, _xyz in parts:
        area += part_area
    if area <= 0.0:
        return None
    z_value = centroid[2] if centroid_z is None else float(centroid_z)
    return {
        "footprint_area": area,
        "height": mass_height(z_min, z_max),
        "centroid": (centroid[0], centroid[1], z_value),
    }


def _outer_loop_z_span(face):
    """World-Z span of the outer-loop vertices. None when the loop has no vertices."""
    loop = face.OuterLoop
    if loop is None:
        return None
    trims = loop.Trims
    z_min = None
    z_max = None
    for index in range(trims.Count):
        edge = trims[index].Edge
        if edge is None:
            continue
        for vertex in (edge.StartVertex, edge.EndVertex):
            if vertex is None:
                continue
            z_value = float(vertex.Location.Z)
            if z_min is None or z_value < z_min:
                z_min = z_value
            if z_max is None or z_value > z_max:
                z_max = z_value
    if z_min is None:
        return None
    return z_min, z_max


def _face_is_bottom(face, inward, tolerance):
    try:
        ok, plane = _try_plane(face, tolerance)
    except Exception:
        ok = False
        plane = None
    if ok and plane is not None:
        return _is_bottom_normal(plane.ZAxis, inward)
    return _is_bottom_normal(_face_normal(face), inward)


def _linear_loop_points(loop, tolerance):
    """Loop corners when every edge is a line. None when any edge is curved."""
    trims = loop.Trims
    count = trims.Count
    if count < 3:
        return None
    points = []
    for index in range(count):
        trim = trims[index]
        edge = trim.Edge
        if edge is None or not edge.IsLinear(float(tolerance)):
            return None
        vertex = edge.EndVertex if trim.IsReversed() else edge.StartVertex
        if vertex is None:
            return None
        point = vertex.Location
        points.append((float(point.X), float(point.Y), float(point.Z)))
    return points


def _loop_metrics(loop, tolerance):
    """Positive area of one loop. The caller applies the hole sign."""
    points = None
    try:
        points = _linear_loop_points(loop, tolerance)
    except Exception:
        points = None
    owned = None
    if points is None:
        to_curve = getattr(loop, "To3dCurve", None)
        if not callable(to_curve):
            return None
        owned = to_curve()
        if owned is None:
            return None
    try:
        if points is not None:
            return _points_metrics(points)
        return _curve_metrics(owned)
    finally:
        _dispose(owned)


def _loop_sign(loop):
    kind = loop.LoopType
    if kind == Rhino.Geometry.BrepLoopType.Outer:
        return 1.0
    if kind == Rhino.Geometry.BrepLoopType.Inner:
        return -1.0
    return 0.0


def _duplicate_face_parts(face):
    """One trimmed-face area. Used when a loop cannot be measured on its own."""
    duplicate = face.DuplicateFace(False)
    if duplicate is None:
        return None
    try:
        props = Rhino.Geometry.AreaMassProperties.Compute(duplicate)
        if props is None or props.Area <= AREA_EPS:
            return None
        centroid = props.Centroid
        return [(
            float(props.Area),
            (float(centroid.X), float(centroid.Y), float(centroid.Z)),
        )]
    finally:
        _dispose(duplicate)


def _face_area_parts(face, tolerance):
    loops = face.Loops
    parts = []
    for index in range(loops.Count):
        loop = loops[index]
        sign = _loop_sign(loop)
        if sign == 0.0:
            continue
        metrics = _loop_metrics(loop, tolerance)
        if metrics is None:
            return _duplicate_face_parts(face)
        area, xyz = metrics
        parts.append((sign * area, xyz))
    if not parts:
        return _duplicate_face_parts(face)
    return parts


def _closed_polyline_curve(points):
    """Closed polyline through points. The first point is repeated when it is open."""
    _require_rhino()
    if points is None or len(points) < 3:
        return None
    pts = []
    for point in points:
        pts.append(Rhino.Geometry.Point3d(
            float(point[0]), float(point[1]), float(point[2]),
        ))
    if pts[0].DistanceTo(pts[-1]) > MIN_CUT_MM:
        pts.append(Rhino.Geometry.Point3d(pts[0]))
    if len(pts) < 4:
        return None
    curve = Rhino.Geometry.PolylineCurve(pts)
    if curve is None or not curve.IsClosed:
        _dispose(curve)
        return None
    return curve


def _loop_curve(loop, tolerance):
    """Closed curve of one face loop. None when the loop cannot be drawn."""
    points = None
    try:
        points = _linear_loop_points(loop, tolerance)
    except Exception:
        points = None
    if points is not None:
        return _closed_polyline_curve(points)
    to_curve = getattr(loop, "To3dCurve", None)
    if not callable(to_curve):
        return None
    curve = to_curve()
    if curve is None or not curve.IsClosed:
        _dispose(curve)
        return None
    return curve


def _face_contour_curves(face, tolerance):
    """Outer ring and courtyard holes of one bottom face."""
    curves = []
    loops = face.Loops
    for index in range(loops.Count):
        if _loop_sign(loops[index]) == 0.0:
            continue
        curve = _loop_curve(loops[index], tolerance)
        if curve is None:
            continue
        curves.append(curve)
    return curves


def _bottom_parts(brep, z_min, z_tolerance, tolerance, curves_out=None):
    """Flat faces at the base. Walls and roofs are rejected from their vertex Z."""
    _require_rhino()
    inward = brep.SolidOrientation == Rhino.Geometry.BrepSolidOrientation.Inward
    parts = []
    faces = brep.Faces
    for index in range(faces.Count):
        face = faces[index]
        span = _outer_loop_z_span(face)
        if span is not None and not face_sits_on_base(span[0], span[1], z_min, z_tolerance):
            continue
        if not _face_is_bottom(face, inward, tolerance):
            continue
        face_parts = _face_area_parts(face, tolerance)
        if not face_parts:
            continue
        if span is None:
            kept = []
            for area, xyz in face_parts:
                if abs(xyz[2] - z_min) <= z_tolerance:
                    kept.append((area, xyz))
            face_parts = kept
        if face_parts:
            parts.extend(face_parts)
            if curves_out is not None:
                curves_out.extend(_face_contour_curves(face, tolerance))
    return parts


def _curve_contains(curve, xyz, tolerance):
    point = Rhino.Geometry.Point3d(float(xyz[0]), float(xyz[1]), float(xyz[2]))
    ok, plane = _try_plane(curve, max(float(tolerance) * 10.0, MIN_CUT_MM))
    if not ok:
        plane = Rhino.Geometry.Plane.WorldXY
        plane.Origin = Rhino.Geometry.Point3d(0.0, 0.0, float(xyz[2]))
    containment = curve.Contains(point, plane, float(tolerance))
    inside = Rhino.Geometry.PointContainment.Inside
    coincident = Rhino.Geometry.PointContainment.Coincident
    return containment == inside or containment == coincident


def _classify_contour_parts(measured, tolerance):
    """Signed areas. A curve whose centroid lies inside a larger curve is a hole."""
    ordered = sorted(measured, key=lambda item: item[0], reverse=True)
    parts = []
    for area, xyz, curve in ordered:
        hole = False
        for _larger_area, _larger_xyz, larger_curve in ordered:
            if larger_curve is curve:
                break
            if _curve_contains(larger_curve, xyz, tolerance):
                hole = True
                break
        signed = -area if hole else area
        parts.append((signed, xyz))
    return parts


def _contour_parts(brep, z_min, z_max, tolerance):
    """One horizontal slice just above the base when the solid has no flat bottom."""
    _require_rhino()
    tolerance = float(tolerance)
    height = float(z_max) - float(z_min)
    lift = max(tolerance * CONTOUR_LIFT_FACTOR, MIN_CUT_MM)
    if height > 0.0 and lift >= height:
        lift = height * 0.5
    cut_z = float(z_min) + lift
    step = max(tolerance, lift)
    start = Rhino.Geometry.Point3d(0.0, 0.0, cut_z)
    end = Rhino.Geometry.Point3d(0.0, 0.0, cut_z + step * 0.5)
    curves = Rhino.Geometry.Brep.CreateContourCurves(brep, start, end, step)
    if not curves:
        return [], []
    owned = list(curves)
    working = owned
    joined = Rhino.Geometry.Curve.JoinCurves(owned, tolerance)
    if joined:
        working = list(joined)
        owned = owned + working
    try:
        measured = []
        for curve in working:
            if curve is None or not curve.IsClosed:
                continue
            props = Rhino.Geometry.AreaMassProperties.Compute(curve)
            if props is None or props.Area <= tolerance:
                continue
            centroid = props.Centroid
            measured.append((props.Area, (centroid.X, centroid.Y, centroid.Z), curve))
        if not measured:
            return [], []
        kept = []
        for _area, _xyz, curve in measured:
            copy = curve.Duplicate()
            if copy is not None:
                kept.append(copy)
        return _classify_contour_parts(measured, tolerance), kept
    finally:
        _dispose_many(owned)


def _vertex_z_limits(brep):
    vertices = brep.Vertices
    count = vertices.Count
    if count == 0:
        return None
    z_min = float(vertices[0].Location.Z)
    z_max = z_min
    for index in range(1, count):
        z_value = float(vertices[index].Location.Z)
        if z_value < z_min:
            z_min = z_value
        elif z_value > z_max:
            z_max = z_value
    return z_min, z_max


def _box_is_valid(box):
    if box is None:
        return False
    return bool(getattr(box, "IsValid", False))


def _brep_z_limits(brep, tolerance):
    """World-Z span. The tight box is used only when the vertex span disagrees."""
    loose = brep.GetBoundingBox(False)
    vertex = _vertex_z_limits(brep)
    if vertex is None or not _box_is_valid(loose):
        box = brep.GetBoundingBox(True)
        return float(box.Min.Z), float(box.Max.Z)
    z_min, z_max = vertex
    if (
        abs(float(loose.Min.Z) - z_min) > float(tolerance)
        or abs(float(loose.Max.Z) - z_max) > float(tolerance)
    ):
        box = brep.GetBoundingBox(True)
        return float(box.Min.Z), float(box.Max.Z)
    return z_min, z_max


def measure_brep(brep, tolerance):
    """Footprint area, height, centroid, and footprint curves. None when the base cannot be measured."""
    _require_rhino()
    z_min, z_max = _brep_z_limits(brep, tolerance)
    curves = []
    parts = _bottom_parts(
        brep, z_min, _bottom_z_tolerance(tolerance), tolerance, curves,
    )
    if not parts:
        _dispose_many(curves)
        parts, curves = _contour_parts(brep, z_min, z_max, tolerance)
    measured = _metrics_from_parts(parts, z_min, z_max)
    if measured is None:
        _dispose_many(curves)
        return None
    measured["contours"] = curves
    return measured


def _extrusion_plane(extrusion, parameter):
    result = extrusion.GetProfilePlane(float(parameter))
    if isinstance(result, tuple):
        result = result[-1]
    if result is None or not getattr(result, "IsValid", False):
        return None
    return result


def _measure_vertical_extrusion(extrusion, tolerance):
    """Footprint of a plumb extrusion that is not mitered. None means use the brep path.

    Profile3d(index, 0) is the bottom profile. Index 0 is the outer ring.
    """
    if extrusion.ProfileCount < 1:
        return None
    if getattr(extrusion, "IsMiteredAtStart", False) or getattr(extrusion, "IsMiteredAtEnd", False):
        return None
    tangent = extrusion.PathTangent
    if not segment_is_plumb(tangent.X, tangent.Y, tangent.Z):
        return None
    plane = _extrusion_plane(extrusion, 0.0)
    if plane is None or not normal_is_level(plane.ZAxis.Z):
        return None
    z_start = float(extrusion.PathStart.Z)
    z_end = float(extrusion.PathEnd.Z)
    z_min = z_start if z_start <= z_end else z_end
    z_max = z_end if z_end >= z_start else z_start
    parts = []
    kept = []
    try:
        for index in range(extrusion.ProfileCount):
            try:
                curve = extrusion.Profile3d(index, 0.0)
            except TypeError:
                return None
            if curve is None:
                return None
            try:
                metrics = _curve_metrics(curve)
                if metrics is None:
                    return None
                copy = curve.Duplicate()
                if copy is not None:
                    kept.append(copy)
            finally:
                _dispose(curve)
            area, xyz = metrics
            sign = -1.0 if index > 0 else 1.0
            parts.append((sign * area, (xyz[0], xyz[1], z_min)))
        measured = _metrics_from_parts(parts, z_min, z_max, z_min)
        if measured is None:
            return None
        measured["contours"] = kept
        kept = []
        return measured
    finally:
        _dispose_many(kept)


def _extrusion_brep(extrusion):
    try:
        return extrusion.ToBrep()
    except TypeError:
        return extrusion.ToBrep(False)


def _measure_geometry(geometry, tolerance):
    """Measurement dict, or None when the object is not a measurable closed solid."""
    _require_rhino()
    if geometry is None:
        return None
    if isinstance(geometry, Rhino.Geometry.Extrusion):
        if not geometry.IsSolid:
            return None
        measured = _measure_vertical_extrusion(geometry, tolerance)
        if measured is not None:
            return measured
        brep = _extrusion_brep(geometry)
        try:
            if brep is None or not brep.IsSolid:
                return None
            return measure_brep(brep, tolerance)
        finally:
            _dispose(brep)
    if isinstance(geometry, Rhino.Geometry.Brep):
        if not geometry.IsSolid:
            return None
        return measure_brep(geometry, tolerance)
    return None


def _layer_entries(doc):
    entries = []
    layers = doc.Layers
    for index in range(layers.Count):
        layer = layers[index]
        if layer is None or layer.IsDeleted:
            continue
        entries.append((
            layer.FullPath,
            layer.Name,
            layer.Index,
            str(layer.Id).lower(),
        ))
    return entries


def _objects_on_layer(doc, layer_index):
    layer = doc.Layers[layer_index]
    return doc.Objects.FindByLayer(layer)


def _object_name(obj):
    attributes = obj.Attributes
    if attributes is None or not attributes.Name:
        return ""
    return attributes.Name


def _coerce_guid(value):
    """System.Guid for Rhino lookups. value is already known to be a guid."""
    _require_rhino()
    if type(value).__name__ == "Guid":
        return value
    nested = getattr(value, "Value", None)
    if type(nested).__name__ == "Guid":
        return nested
    import System
    return System.Guid(str(value).strip())


def _layer_path_for_guid(doc, guid_text):
    wanted = str(guid_text).strip().lower()
    layers = doc.Layers
    for index in range(layers.Count):
        layer = layers[index]
        if layer is None or layer.IsDeleted:
            continue
        if str(layer.Id).lower() == wanted:
            return layer.FullPath
    return None


def _owned_geometry(obj):
    """(geometry, owned). The caller disposes geometry when owned is True."""
    if obj is None:
        return None, False
    duplicate = getattr(obj, "DuplicateGeometry", None)
    if callable(duplicate):
        geometry = duplicate()
        if geometry is not None:
            return geometry, True
    return obj.Geometry, False


def _resolve_region(region, doc):
    """(curve or None, error or None, owned).

    owned is True when curve is a copy the caller must dispose. An empty wire
    or Guid.Empty means no filter.
    """
    region = _unwrap_item(region)
    if _is_blank(region):
        return None, None, False
    guid = _guid_key(region)
    if guid is not None:
        found = doc.Objects.FindId(_coerce_guid(region))
        geometry, owned = _owned_geometry(found)
        if isinstance(geometry, Rhino.Geometry.Curve):
            return geometry, None, owned
        if owned:
            _dispose(geometry)
        layer_path = _layer_path_for_guid(doc, guid)
        if layer_path is not None:
            return None, (
                "region received a layer id for {0}. "
                "Wire that into layer and leave region empty."
            ).format(layer_path), False
        return None, "region guid is not a curve in the document", False
    if isinstance(region, Rhino.Geometry.Curve):
        return region, None, False
    return None, "region must be a closed curve, got {0}".format(type(region).__name__), False


def _prepare_region(curve, tolerance):
    """Region test data. None when the curve is not planar. No curve means no filter."""
    info = {
        "polygon": None,
        "curve": None,
        "plane": None,
        "bounds": None,
        "tolerance": float(tolerance),
    }
    if curve is None:
        return info
    plane_tolerance = max(float(tolerance) * 10.0, MIN_CUT_MM)
    ok, plane = _try_plane(curve, plane_tolerance)
    if not ok or plane is None:
        return None
    points = _polyline_xyz(curve)
    if points is not None and len(points) >= 4:
        ring = [(point[0], point[1]) for point in points]
        info["polygon"] = ring
        min_x = ring[0][0]
        min_y = ring[0][1]
        max_x = min_x
        max_y = min_y
        for x_value, y_value in ring:
            if x_value < min_x:
                min_x = x_value
            elif x_value > max_x:
                max_x = x_value
            if y_value < min_y:
                min_y = y_value
            elif y_value > max_y:
                max_y = y_value
        info["bounds"] = (min_x, min_y, max_x, max_y)
        return info
    info["curve"] = curve
    info["plane"] = plane
    box = curve.GetBoundingBox(False)
    if not _box_is_valid(box):
        box = curve.GetBoundingBox(True)
    if _box_is_valid(box):
        info["bounds"] = (
            float(box.Min.X),
            float(box.Min.Y),
            float(box.Max.X),
            float(box.Max.Y),
        )
    return info


def _region_misses_box(info, box):
    bounds = info["bounds"]
    if bounds is None or not _box_is_valid(box):
        return False
    return boxes_miss(
        float(box.Min.X),
        float(box.Min.Y),
        float(box.Max.X),
        float(box.Max.Y),
        bounds[0],
        bounds[1],
        bounds[2],
        bounds[3],
    )


def _region_contains(info, x_value, y_value, z_value):
    polygon = info["polygon"]
    if polygon is not None:
        return point_in_polygon(x_value, y_value, polygon)
    curve = info["curve"]
    if curve is None:
        return True
    point = Rhino.Geometry.Point3d(float(x_value), float(y_value), float(z_value))
    containment = curve.Contains(point, info["plane"], info["tolerance"])
    inside = Rhino.Geometry.PointContainment.Inside
    coincident = Rhino.Geometry.PointContainment.Coincident
    return containment == inside or containment == coincident


def _object_is_mass(obj):
    kind = int(obj.ObjectType)
    brep = int(Rhino.DocObjects.ObjectType.Brep)
    extrusion = int(Rhino.DocObjects.ObjectType.Extrusion)
    return (kind & brep) != 0 or (kind & extrusion) != 0


def _object_is_closed_mass(obj):
    if not _object_is_mass(obj):
        return False
    solid = getattr(obj, "IsSolid", None)
    if isinstance(solid, bool):
        return solid
    return True


def _object_is_instance(obj):
    kind = int(obj.ObjectType)
    flag = int(Rhino.DocObjects.ObjectType.InstanceReference)
    return (kind & flag) != 0


def _object_layer_index(obj):
    attributes = getattr(obj, "Attributes", None)
    if attributes is None:
        return None
    return int(attributes.LayerIndex)


def _placed_instances(doc):
    """Block instances sitting in the model. Members stored only in a definition are excluded."""
    settings = Rhino.DocObjects.ObjectEnumeratorSettings()
    settings.ObjectTypeFilter = Rhino.DocObjects.ObjectType.InstanceReference
    settings.DeletedObjects = False
    settings.IncludeGrips = False
    settings.IncludeLights = False
    settings.NormalObjects = True
    settings.LockedObjects = True
    settings.HiddenObjects = True
    settings.ReferenceObjects = True
    if hasattr(settings, "IdefObjects"):
        settings.IdefObjects = False
    return doc.Objects.GetObjectList(settings)


def _definition_layer_indexes(idef, stack, cache):
    """Layer indexes used by objects in this definition, including nested blocks."""
    key = str(idef.Id)
    cached = cache.get(key)
    if cached is not None:
        return cached
    if key in stack:
        return []
    stack.append(key)
    found = []
    seen = {}
    try:
        objects = idef.GetObjects()
        if objects:
            for obj in objects:
                if obj is None:
                    continue
                if _object_is_instance(obj):
                    nested = obj.InstanceDefinition
                    if nested is None:
                        continue
                    for layer_index in _definition_layer_indexes(nested, stack, cache):
                        if layer_index not in seen:
                            seen[layer_index] = True
                            found.append(layer_index)
                    continue
                layer_index = _object_layer_index(obj)
                if layer_index is None or layer_index in seen:
                    continue
                seen[layer_index] = True
                found.append(layer_index)
    finally:
        stack.pop()
    cache[key] = found
    return found


def _consider_mass(
    obj, layer_path, xform, instance_ids, region_info, tolerance, storey, tally,
):
    """Measure one closed mass. xform is None for a mass that is not inside a block."""
    geometry, owned_geometry = _owned_geometry(obj)
    try:
        if geometry is None:
            tally["skipped"] += 1
            return
        if xform is not None:
            if not owned_geometry:
                duplicate = getattr(geometry, "Duplicate", None)
                geometry = duplicate() if callable(duplicate) else None
                owned_geometry = True
            if geometry is None or geometry.Transform(xform) is False:
                tally["skipped"] += 1
                return
        if geometry is not None and region_info["bounds"] is not None:
            world_box = geometry.GetBoundingBox(False)
            if _region_misses_box(region_info, world_box):
                return
        measured = _measure_geometry(geometry, tolerance)
    finally:
        if owned_geometry:
            _dispose(geometry)
    if measured is None:
        print("Could not measure footprint for object {0}".format(obj.Id))
        tally["skipped"] += 1
        return
    curves = measured.get("contours")
    if not curves:
        curves = []
    centroid = measured["centroid"]
    if not _region_contains(region_info, centroid[0], centroid[1], centroid[2]):
        _dispose_many(curves)
        return
    tally["index"] += 1
    floors = whole_floors(measured["height"], storey)
    tally["buildings"].append(
        building_record(
            tally["index"],
            _object_name(obj),
            block_member_id(obj.Id, instance_ids),
            measured["footprint_area"],
            measured["height"],
            floors,
            centroid,
            layer_path,
        )
    )
    tally["contours"].extend(curves)


def _walk_instance(
    instance, parent_xform, instance_ids, depth, stack, cache,
    selected_indexes, path_by_index, region_info, tolerance, storey, tally,
):
    """Measure closed masses in one placed block, then blocks nested inside it."""
    if depth >= BLOCK_DEPTH_MAX:
        return
    if instance is None or getattr(instance, "IsDeleted", False):
        return
    idef = instance.InstanceDefinition
    if idef is None:
        return
    key = str(idef.Id)
    if key in stack:
        return
    definition_layers = _definition_layer_indexes(idef, [], cache)
    if not layers_overlap(definition_layers, selected_indexes):
        return
    local = instance.InstanceXform
    if parent_xform is None:
        world = local
    else:
        world = Rhino.Geometry.Transform.Multiply(parent_xform, local)
    placed_ids = list(instance_ids)
    placed_ids.append(instance.Id)
    stack.append(key)
    try:
        objects = idef.GetObjects()
        if not objects:
            return
        for obj in objects:
            if obj is None or getattr(obj, "IsDeleted", False):
                continue
            if _object_is_instance(obj):
                _walk_instance(
                    obj, world, placed_ids, depth + 1, stack, cache,
                    selected_indexes, path_by_index, region_info, tolerance,
                    storey, tally,
                )
                continue
            layer_index = _object_layer_index(obj)
            if layer_index is None or layer_index not in selected_indexes:
                continue
            layer_path = path_by_index.get(layer_index)
            if layer_path is None:
                continue
            if not _object_is_closed_mass(obj):
                tally["skipped"] += 1
                continue
            _consider_mass(
                obj, layer_path, world, placed_ids, region_info, tolerance,
                storey, tally,
            )
    finally:
        stack.pop()


def _cache_key():
    """One cache slot per component, so two copies of this script do not share results."""
    try:
        return "gh_massing_gfa::{0}".format(ghenv.Component.InstanceGuid)  # noqa: F821
    except Exception:
        return "gh_massing_gfa"


def _read_cache():
    try:
        import scriptcontext
    except ImportError:
        return None
    return scriptcontext.sticky.get(_cache_key())


def _write_cache(result):
    try:
        import scriptcontext
    except ImportError:
        return
    key = _cache_key()
    previous = scriptcontext.sticky.get(key)
    scriptcontext.sticky[key] = result
    if previous is None or previous is result:
        return
    old_curves = previous[3] if len(previous) > 3 else None
    new_curves = result[3] if len(result) > 3 else None
    if not old_curves or old_curves is new_curves:
        return
    _dispose_many(old_curves)


def _held_result():
    """Last result while update is off. None when the model has not been read yet."""
    cached = _read_cache()
    if cached is None:
        print(
            "update is off. Wire a Button or a Boolean Toggle and turn it on to read the model."
        )
        return None
    return cached


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global FLOOR_HEIGHT_MM, MIN_CUT_MM
    FLOOR_HEIGHT_MM = FLOOR_HEIGHT_MM * scale
    MIN_CUT_MM = MIN_CUT_MM * scale
    return scale


def _run_ghpython(layer, floor_height, region, update):
    """Read one layer branch when update is True. Otherwise return the last result."""
    _apply_document_mm_defaults()
    if not update_requested(update):
        held = _held_result()
        if held is None:
            return None, None, None, []
        return held
    result = _compute_gfa(layer, floor_height, region)
    _write_cache(result)
    return result


def _compute_gfa(layer, floor_height, region):
    """Read one layer branch and measure each closed mass. Missing inputs return Nones."""
    _require_rhino()
    query = _unwrap_item(layer)
    if _is_blank(query):
        return _fail("layer is missing")
    try:
        storey = floor_height_mm(floor_height, FLOOR_HEIGHT_MM)
    except ValueError as err:
        return _fail(str(err))

    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is None:
        return _fail("No active Rhino document")
    tolerance = _model_tolerance(doc)

    curve = None
    owned_region = False
    try:
        curve, region_error, owned_region = _resolve_region(region, doc)
        if region_error:
            return _fail(region_error)
        if curve is not None and not curve.IsClosed:
            return _fail("region must be a closed curve")
        region_info = _prepare_region(curve, tolerance)
        if curve is not None and region_info is None:
            return _fail("region must be a planar closed curve")
        if owned_region and region_info["polygon"] is not None:
            _dispose(curve)
            curve = None
            owned_region = False

        entries = _layer_entries(doc)
        catalog = [(path, name, layer_id) for path, name, _index, layer_id in entries]
        selected, error = select_layer_path(catalog, query)
        if error:
            return _fail(error)
        pairs = [(path, name) for path, name, _layer_id in catalog]
        paths = branch_paths(pairs, selected)
        index_by_path = {}
        path_by_index = {}
        selected_indexes = set()
        for path, _name, index, _layer_id in entries:
            path_by_index[int(index)] = path
            index_by_path[path] = index
        for path in paths:
            layer_index = index_by_path.get(path)
            if layer_index is not None:
                selected_indexes.add(int(layer_index))

        tally = {"buildings": [], "skipped": 0, "index": 0, "contours": []}
        for path in paths:
            layer_index = index_by_path.get(path)
            if layer_index is None:
                continue
            found = _objects_on_layer(doc, layer_index)
            if not found:
                continue
            for obj in found:
                if getattr(obj, "IsInstanceDefinitionGeometry", False):
                    continue
                if _object_is_instance(obj):
                    continue
                if not _object_is_closed_mass(obj):
                    tally["skipped"] += 1
                    continue
                _consider_mass(
                    obj, path, None, None, region_info, tolerance, storey, tally,
                )

        definition_cache = {}
        for instance in _placed_instances(doc):
            if getattr(instance, "IsInstanceDefinitionGeometry", False):
                continue
            _walk_instance(
                instance, None, [], 0, [], definition_cache, selected_indexes,
                path_by_index, region_info, tolerance, storey, tally,
            )

        record = gfa_record(
            selected, storey, tally["buildings"], tally["skipped"],
        )
        return (
            record["total_gfa"],
            record["building_count"],
            record_json(record),
            tally["contours"],
        )
    finally:
        if owned_region:
            _dispose(curve)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        total_gfa, building_count, data, contours = _run_ghpython(  # noqa: F821
            layer, floor_height, region, update,
        )
    except NameError:
        print("Name inputs: {0}".format(_INPUT_NAMES))
        total_gfa = None
        building_count = None
        data = None
        contours = []
elif __name__ == "__main__":
    _self_check_massing_gfa()
    print("self-check passed")
