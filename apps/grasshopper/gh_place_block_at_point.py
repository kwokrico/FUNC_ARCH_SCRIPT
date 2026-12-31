# -*- coding: utf-8 -*-
"""Place an eleFront block so its base point sits on a point or plane.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

The block definition's origin is its base point. The transform is the same
one eleFront Insert Block uses: ChangeBasis(placement plane, World XY).
That maps the base point onto the placement origin and the block axes onto
the placement axes. Set the block input hint to No Type Hint. The hint
"ghdoc Object when geometry" copies geometry into Grasshopper's stand-in
document and raises __InternalAdd(Arc) when the block contains an arc.
A definition name or a Rhino block instance is also accepted when that
definition is already in the active document.

With no plane, the block keeps its current base-plane axes and the base
point moves to the point. A plane replaces those axes. If a point is also
wired, the plane keeps its axes and its origin moves to the point. Rotation
is degrees, right-hand about that plane's Z, applied before the offset.
offset_x and offset_y then shift along the rotated X and Y. One block and
many points places that block on every point. One point and many blocks
places every block on that point.

Inputs (rename in the component; Type Hint / Access):
  block      No Type Hint / List  - eleFront block, definition, or name
  point      Point / List    - where the base point goes. Empty: plane origin
  rotation   float / Item    - degrees about placement Z (default 0)
  offset_x   float / Item    - shift along placement X (default 0)
  offset_y   float / Item    - shift along placement Y (default 0)
  plane      Plane / Item    - placement axes. Empty: keep the block axes

Outputs (rename in the component):
  placed  - eleFront block, base point on the placement origin
  frame   - plane actually used
  base    - point where the base point lands

Offsets are in document units. Empty offset wires stay 0.
Plug placed into an eleFront Bake component. This script does not bake.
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


ROTATION_DEG = 0.0
OFFSET_X_MM = 0.0
OFFSET_Y_MM = 0.0
AXIS_TOL = 1e-12
WORLD_ORIGIN = (0.0, 0.0, 0.0)
WORLD_X = (1.0, 0.0, 0.0)
WORLD_Y = (0.0, 1.0, 0.0)
_INPUTS = "block, point, rotation, offset_x, offset_y, plane"
_XFORM_NAMES = ("xForm", "Xform", "InstanceXform")


def _as_text(value):
    """Strip a text value. Empty text and non-text return None."""
    try:
        text_types = (str, unicode)  # noqa: F821
    except NameError:
        text_types = (str,)
    if isinstance(value, text_types) or type(value).__name__ == "String":
        text = str(value).strip()
        if text == "":
            return None
        return text
    return None


def _is_guid(value):
    return value is not None and type(value).__name__ == "Guid"


def _is_xyz(value):
    """True for a 3-number tuple or list. A block list is not a point."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return False
    if isinstance(value[0], bool):
        return False
    try:
        float(value[0])
        float(value[1])
        float(value[2])
    except (TypeError, ValueError):
        return False
    return True


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(vector, factor):
    return (vector[0] * factor, vector[1] * factor, vector[2] * factor)


def _length(vector):
    return math.sqrt(_dot(vector, vector))


def _unit(vector):
    """Unit vector. Raises if the vector is shorter than AXIS_TOL."""
    length = _length(vector)
    if length <= AXIS_TOL:
        raise ValueError("plane axis length must be > 0")
    return _scale(vector, 1.0 / length)


def _rotate_about(vector, axis, degrees):
    """Right-hand rotation of vector about a unit axis, in degrees."""
    axis_unit = _unit(axis)
    radians = math.radians(float(degrees))
    cos_angle = math.cos(radians)
    sin_angle = math.sin(radians)
    parallel = _dot(axis_unit, vector) * (1.0 - cos_angle)
    return _add(
        _add(_scale(vector, cos_angle), _scale(_cross(axis_unit, vector), sin_angle)),
        _scale(axis_unit, parallel),
    )


def _orthonormal(xaxis, yaxis):
    """Right-handed axes. X is kept, Y is squared up, Z = X cross Y."""
    x_axis = _unit(xaxis)
    z_axis = _unit(_cross(x_axis, yaxis))
    y_axis = _unit(_cross(z_axis, x_axis))
    return x_axis, y_axis, z_axis


def placement_frame(origin, xaxis, yaxis, rotation_deg, offset_x, offset_y):
    """Origin after rotation about Z, then offset along the rotated X and Y.

    Returns (origin, x_axis, y_axis). Axes are unit length.
    """
    x_axis, y_axis, z_axis = _orthonormal(xaxis, yaxis)
    x_axis = _unit(_rotate_about(x_axis, z_axis, rotation_deg))
    y_axis = _unit(_cross(z_axis, x_axis))
    moved = _add(origin, _add(_scale(x_axis, offset_x), _scale(y_axis, offset_y)))
    return moved, x_axis, y_axis


def _xyz(point):
    """(x, y, z) from a point, a GH_Point, or a 3-number sequence."""
    if _is_xyz(point):
        return (float(point[0]), float(point[1]), float(point[2]))
    value = getattr(point, "Value", None)
    if value is not None and hasattr(value, "X") and not hasattr(point, "X"):
        point = value
    if hasattr(point, "Location") and not hasattr(point, "X"):
        point = point.Location
    if hasattr(point, "X") and hasattr(point, "Y") and hasattr(point, "Z"):
        return (float(point.X), float(point.Y), float(point.Z))
    raise ValueError("point must be a Point3d, got {0}".format(type(point).__name__))


def _plane_parts(plane):
    """Origin and X/Y axes. None means World XY."""
    if plane is None:
        return WORLD_ORIGIN, WORLD_X, WORLD_Y
    value = getattr(plane, "Value", None)
    if value is not None and hasattr(value, "Origin") and not hasattr(plane, "Origin"):
        plane = value
    if not hasattr(plane, "Origin") or not hasattr(plane, "XAxis"):
        raise ValueError("plane must be a Plane, got {0}".format(type(plane).__name__))
    return _xyz(plane.Origin), _xyz(plane.XAxis), _xyz(plane.YAxis)


def target_frame(point, plane, rotation_deg, offset_x, offset_y, source_x, source_y):
    """Placement frame for one block.

    No plane: keep source_x and source_y, origin from the point.
    A plane: use its axes. A point replaces the plane origin.
    Returns None when both the point and the plane are missing.
    """
    if point is None and plane is None:
        return None
    if plane is None:
        origin = _xyz(point)
        xaxis = source_x
        yaxis = source_y
    else:
        origin, xaxis, yaxis = _plane_parts(plane)
        if point is not None:
            origin = _xyz(point)
    return placement_frame(
        origin, xaxis, yaxis, float(rotation_deg), float(offset_x), float(offset_y)
    )


def _flatten(value):
    """One level of lists, tuples, and Grasshopper trees. Text stays one item."""
    if value is None:
        return []
    if _as_text(value) is not None or _is_guid(value) or _is_xyz(value):
        return [value]
    if hasattr(value, "Branches"):
        items = []
        for branch in value.Branches:
            for item in branch:
                if item is None:
                    continue
                items.extend(_flatten(item))
        return items
    if isinstance(value, (list, tuple)):
        items = []
        for item in value:
            items.extend(_flatten(item))
        return items
    return [value]


def _broadcast_count(lengths, names):
    """Longest list wins. 0 means 'not provided'. Any other length is 1 or that max."""
    count = 0
    for length in lengths:
        if length > count:
            count = length
    if count == 0:
        return 0
    for length, name in zip(lengths, names):
        if length > 1 and length != count:
            raise ValueError(
                "{0} count ({1}) must be 1 or {2}".format(name, length, count)
            )
    return count


def _expand(values, count):
    """Repeat a single item. An empty list becomes count Nones."""
    if len(values) == 0:
        return [None] * count
    if len(values) == 1:
        return [values[0]] * count
    return list(values)


def _floats(values, count, default):
    """Broadcast numbers. An empty list uses default for every row."""
    if len(values) == 0:
        values = [default]
    expanded = _expand(values, count)
    numbers = []
    for item in expanded:
        if item is None or item == []:
            numbers.append(float(default))
        else:
            numbers.append(float(item))
    return numbers


def _read_xform(block):
    """Instance transform, or None. eleFront stores it as xForm."""
    if block is None:
        return None
    for name in _XFORM_NAMES:
        value = getattr(block, name, None)
        if value is None or callable(value) or not hasattr(value, "M00"):
            continue
        if hasattr(value, "IsValid") and not value.IsValid:
            continue
        return value
    return None


def _is_definition(value):
    """True for an eleFront block definition (not a placed instance)."""
    if value is None or _as_text(value) is not None or _is_guid(value):
        return False
    if type(value).__name__ == "EleFrontInstanceDefinition":
        return True
    return (
        hasattr(value, "identityBlock")
        and hasattr(value, "SyncToDocument")
        and _read_xform(value) is None
    )


def _unwrap_goo(block):
    """One step from a Grasshopper wrapper to the block it holds."""
    if block is None:
        return None
    if (
        _is_definition(block)
        or _read_xform(block) is not None
        or _as_text(block) is not None
        or _is_guid(block)
        or getattr(block, "ParentIdefId", None) is not None
        or getattr(block, "EleFrontInstanceDefinition", None) is not None
    ):
        return block
    method = getattr(block, "ScriptVariable", None)
    if callable(method):
        try:
            inner = method()
        except Exception:
            inner = None
        if inner is not None and inner is not block:
            return inner
    value = getattr(block, "Value", None)
    if value is not None and not callable(value) and value is not block:
        return value
    return block


def _active_doc():
    import Rhino
    doc = Rhino.RhinoDoc.ActiveDoc
    if doc is None:
        raise RuntimeError("No active Rhino document")
    return doc


def _keep_goo(goo):
    """Drop a Grasshopper object wrapper. Keep an eleFront block as itself."""
    if goo is None:
        return None
    if type(goo).__name__ == "GH_ObjectWrapper":
        inner = getattr(goo, "Value", None)
        if inner is not None:
            return inner
    return goo


def _param_goos(nickname):
    """Original input objects, before GhPython calls ScriptVariable."""
    try:
        params = ghenv.Component.Params.Input  # noqa: F821
    except Exception:
        return None
    for param in params:
        if param.NickName != nickname:
            continue
        data = param.VolatileData
        if data is None:
            return []
        items = []
        for branch in data.Branches:
            for goo in branch:
                kept = _keep_goo(goo)
                if kept is not None:
                    items.append(kept)
        return items
    return None


def _plane_from_xform(xform):
    """Block base plane: definition origin and axes after the instance transform."""
    import Rhino.Geometry as rg
    if xform is None:
        return rg.Plane.WorldXY
    origin = rg.Point3d(0.0, 0.0, 0.0)
    x_axis = rg.Vector3d(1.0, 0.0, 0.0)
    y_axis = rg.Vector3d(0.0, 1.0, 0.0)
    origin.Transform(xform)
    x_axis.Transform(xform)
    y_axis.Transform(xform)
    return rg.Plane(origin, x_axis, y_axis)


def _load_elefront():
    """eleFront 5 types. The plugin is already loaded inside Grasshopper."""
    try:
        from EleFront.Types.Blocks import EleFrontBlock, EleFrontInstanceDefinition
    except ImportError:
        import clr
        clr.AddReference("eleFront5")
        from EleFront.Types.Blocks import EleFrontBlock, EleFrontInstanceDefinition
    return EleFrontBlock, EleFrontInstanceDefinition


def _set_private_id(obj, guid):
    """Write a definition id without loading the curves stored in the block."""
    import System
    flags = (
        System.Reflection.BindingFlags.Instance
        | System.Reflection.BindingFlags.Public
        | System.Reflection.BindingFlags.NonPublic
    )
    current = obj.GetType()
    while current is not None:
        field = current.GetField("<Id>k__BackingField", flags)
        if field is not None:
            field.SetValue(obj, guid)
            return
        current = current.BaseType
    raise ValueError("Block definition id could not be set")


def _shell_definition(rhino_idef, instance_definition_cls):
    """eleFront definition that points at the Rhino block. Member curves stay put."""
    shell = instance_definition_cls()
    try:
        shell.Name = rhino_idef.Name
    except Exception:
        pass
    _set_private_id(shell, rhino_idef.Id)
    return shell


def _rhino_definition(block, doc):
    """Rhino block definition and the instance transform, if this object has one."""
    block = _unwrap_goo(block)
    name = _as_text(block)
    if name is not None:
        return doc.InstanceDefinitions.Find(name, True), None
    parent = getattr(block, "ParentIdefId", None)
    xform = _read_xform(block)
    if parent is not None:
        return doc.InstanceDefinitions.FindId(parent), xform
    if not _is_guid(block):
        return None, xform
    obj = doc.Objects.FindId(block)
    if obj is None:
        return doc.InstanceDefinitions.FindId(block), None
    xform = _read_xform(obj)
    geometry = getattr(obj, "Geometry", None)
    if xform is None:
        xform = _read_xform(geometry)
    parent = getattr(geometry, "ParentIdefId", None)
    if parent is None:
        return None, xform
    return doc.InstanceDefinitions.FindId(parent), xform


def _open_definition(block, classes):
    """Return (eleFront definition, instance transform). Does not copy arcs."""
    _block_cls, instance_definition_cls = classes
    block = _unwrap_goo(block)
    if _is_definition(block):
        return block, None
    definition = getattr(block, "EleFrontInstanceDefinition", None)
    if _is_definition(definition):
        return definition, _read_xform(block)
    rhino_idef, xform = _rhino_definition(block, _active_doc())
    if rhino_idef is None:
        raise ValueError(
            "Block definition not found. Wire the eleFront block, or a name already in the document."
        )
    return _shell_definition(rhino_idef, instance_definition_cls), xform


def _drop_ghdoc_hints():
    """Stop inputs from copying geometry into Grasshopper's stand-in document."""
    try:
        from GhPython.Component import NoChangeHint
    except ImportError:
        return
    try:
        params = ghenv.Component.Params.Input  # noqa: F821
    except Exception:
        return
    hint = NoChangeHint()
    for param in params:
        current = getattr(param, "TypeHint", None)
        if current is None:
            continue
        label = ""
        try:
            label = str(current.TypeName)
        except Exception:
            label = ""
        if type(current).__name__ != "GhDocGuidHint" and "ghdoc Object" not in label:
            continue
        param.TypeHint = hint
        print(
            "{0}: Type Hint is now No Type Hint. Recompute.".format(param.NickName)
        )


def _source_axes(xform):
    """X and Y of the block base plane. No transform means World XY."""
    if xform is None:
        return WORLD_X, WORLD_Y
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    import Rhino.Geometry as rg
    x_axis = rg.Vector3d(1.0, 0.0, 0.0)
    y_axis = rg.Vector3d(0.0, 1.0, 0.0)
    x_axis.Transform(xform)
    y_axis.Transform(xform)
    return (x_axis.X, x_axis.Y, x_axis.Z), (y_axis.X, y_axis.Y, y_axis.Z)


def _rhino_plane(origin, xaxis, yaxis):
    import Rhino.Geometry as rg
    return rg.Plane(
        rg.Point3d(origin[0], origin[1], origin[2]),
        rg.Vector3d(xaxis[0], xaxis[1], xaxis[2]),
        rg.Vector3d(yaxis[0], yaxis[1], yaxis[2]),
    )


def _insert_transform(frame):
    """Same transform as eleFront Insert Block. Base point maps to frame origin."""
    import Rhino.Geometry as rg
    xform = rg.Transform.ChangeBasis(frame, rg.Plane.WorldXY)
    if not xform.IsValid:
        raise ValueError("placement plane is invalid")
    return xform


def _missing(detail):
    print("Name inputs: {0}".format(_INPUTS))
    if detail:
        print(detail)
    return None, None, None


def _apply_document_mm_defaults():
    """Scale millimetre defaults and tolerances to the document. Self-check stays mm."""
    scale = unit_scale_from_mm()
    if abs(scale - 1.0) < 1e-15:
        return scale
    global OFFSET_X_MM, OFFSET_Y_MM
    OFFSET_X_MM = OFFSET_X_MM * scale
    OFFSET_Y_MM = OFFSET_Y_MM * scale
    return scale


def _run_ghpython(block, point, rotation, offset_x, offset_y, plane):
    """Build one eleFront block per placement. Returns placed, frame, base."""
    _apply_document_mm_defaults()
    rotation_default = ROTATION_DEG
    offset_x_default = OFFSET_X_MM
    offset_y_default = OFFSET_Y_MM

    raw_blocks = _param_goos("block")
    if raw_blocks:
        blocks = raw_blocks
    else:
        blocks = _flatten(block)
    if len(blocks) == 0:
        return _missing("block is required.")
    points = _flatten(point)
    planes = _flatten(plane)
    if len(points) == 0 and len(planes) == 0:
        return _missing("Give a point, or a plane, or both.")
    rotations = _flatten(rotation)
    offset_xs = _flatten(offset_x)
    offset_ys = _flatten(offset_y)
    try:
        count = _broadcast_count(
            [
                len(blocks),
                len(points),
                len(planes),
                len(rotations),
                len(offset_xs),
                len(offset_ys),
            ],
            ["block", "point", "plane", "rotation", "offset_x", "offset_y"],
        )
    except ValueError as exc:
        print(str(exc))
        return None, None, None

    blocks = _expand(blocks, count)
    points = _expand(points, count)
    planes = _expand(planes, count)
    rotations = _floats(rotations, count, rotation_default)
    offset_xs = _floats(offset_xs, count, offset_x_default)
    offset_ys = _floats(offset_ys, count, offset_y_default)

    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    try:
        classes = _load_elefront()
    except Exception as exc:
        print("eleFront 5 is required ({0})".format(exc))
        return None, None, None

    import Rhino.Geometry as rg
    placed = []
    frames = []
    bases = []
    elefront_block = classes[0]
    try:
        for index in range(count):
            definition, xform = _open_definition(blocks[index], classes)
            source_x, source_y = _source_axes(xform)
            frame_tuple = target_frame(
                points[index],
                planes[index],
                rotations[index],
                offset_xs[index],
                offset_ys[index],
                source_x,
                source_y,
            )
            if frame_tuple is None:
                raise ValueError("Give a point, or a plane, or both.")
            origin, x_axis, y_axis = frame_tuple
            frame = _rhino_plane(origin, x_axis, y_axis)
            placed.append(elefront_block(definition, _insert_transform(frame)))
            frames.append(frame)
            bases.append(rg.Point3d(origin[0], origin[1], origin[2]))
    except ValueError as exc:
        print(str(exc))
        return None, None, None
    except:
        import sys
        exc = sys.exc_info()[1]
        message = str(exc)
        if "InternalAdd" in message or "RuntimeBinder" in message:
            print(
                "Right-click the block input, choose Type hint, then No Type Hint. "
                "Do not use ghdoc Object when geometry."
            )
        print(message)
        return None, None, None
    return placed, frames, bases


def _self_check_place_block():
    assert abs(1000.0 * 0.001 - 1000.0 / 1000.0) < 1e-12
    """Frame math: base moves to the point, rotation then X/Y offset."""

    def close(a, b, tol=1e-9):
        return abs(a - b) <= tol

    def close3(a, b, tol=1e-9):
        return close(a[0], b[0], tol) and close(a[1], b[1], tol) and close(a[2], b[2], tol)

    class _Vec(object):
        def __init__(self, x, y, z):
            self.X = x
            self.Y = y
            self.Z = z

    class _Plane(object):
        def __init__(self, origin, xaxis, yaxis):
            self.Origin = _Vec(origin[0], origin[1], origin[2])
            self.XAxis = _Vec(xaxis[0], xaxis[1], xaxis[2])
            self.YAxis = _Vec(yaxis[0], yaxis[1], yaxis[2])

    # Keep the block axes. Base point moves to the given point.
    origin, x_axis, y_axis = target_frame(
        (10.0, 20.0, 30.0), None, 0.0, 0.0, 0.0, (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)
    )
    assert close3(origin, (10.0, 20.0, 30.0))
    assert close3(x_axis, (0.0, 1.0, 0.0))
    assert close3(y_axis, (-1.0, 0.0, 0.0))

    # A plane replaces the axes. The point replaces the plane origin.
    world = _Plane((9.0, 9.0, 9.0), WORLD_X, WORLD_Y)
    origin, x_axis, y_axis = target_frame(
        (8.0, 0.0, 5.0), world, 0.0, 0.0, 0.0, (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)
    )
    assert close3(origin, (8.0, 0.0, 5.0))
    assert close3(x_axis, WORLD_X)
    assert close3(y_axis, WORLD_Y)

    # No point: the plane origin is the base point.
    origin, x_axis, y_axis = target_frame(
        None, world, 0.0, 0.0, 0.0, WORLD_X, WORLD_Y
    )
    assert close3(origin, (9.0, 9.0, 9.0))

    # 90 degrees about Z, then offset along the new X and Y.
    # New X is +Y, new Y is -X, so +1000 X and +200 Y land at (-200, 1000, 0).
    origin, x_axis, y_axis = target_frame(
        (0.0, 0.0, 0.0), None, 90.0, 1000.0, 200.0, WORLD_X, WORLD_Y
    )
    assert close3(origin, (-200.0, 1000.0, 0.0))
    assert close3(x_axis, (0.0, 1.0, 0.0))
    assert close3(y_axis, (-1.0, 0.0, 0.0))

    # Offset on an unrotated world frame.
    origin, x_axis, y_axis = placement_frame(
        (1000.0, 2000.0, 30.0), WORLD_X, WORLD_Y, 0.0, 5.0, -2.0
    )
    assert close3(origin, (1005.0, 1998.0, 30.0))

    assert target_frame(None, None, 0.0, 0.0, 0.0, WORLD_X, WORLD_Y) is None
    assert _flatten(None) == []
    assert _flatten("Door-01") == ["Door-01"]
    assert _flatten([(1.0, 2.0, 3.0), (4.0, 5.0, 6.0)]) == [
        (1.0, 2.0, 3.0),
        (4.0, 5.0, 6.0),
    ]
    assert _broadcast_count([1, 0, 4], ["block", "plane", "point"]) == 4
    assert _broadcast_count([0, 0], ["point", "plane"]) == 0
    assert _floats([], 3, 0.0) == [0.0, 0.0, 0.0]
    assert _floats([90.0], 2, 0.0) == [90.0, 90.0]
    try:
        _broadcast_count([2, 3], ["block", "point"])
    except ValueError:
        pass
    else:
        raise AssertionError("mismatched lists must fail")
    try:
        _orthonormal((1.0, 0.0, 0.0), (2.0, 0.0, 0.0))
    except ValueError:
        pass
    else:
        raise AssertionError("parallel axes must fail")


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    _drop_ghdoc_hints()
    try:
        _block = block  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_INPUTS))
        placed = None
        frame = None
        base = None
    else:
        try:
            _point = point  # noqa: F821
        except NameError:
            _point = None
        try:
            _rotation = rotation  # noqa: F821
        except NameError:
            _rotation = None
        try:
            _offset_x = offset_x  # noqa: F821
        except NameError:
            _offset_x = None
        try:
            _offset_y = offset_y  # noqa: F821
        except NameError:
            _offset_y = None
        try:
            _plane = plane  # noqa: F821
        except NameError:
            _plane = None
        placed, frame, base = _run_ghpython(
            _block, _point, _rotation, _offset_x, _offset_y, _plane
        )
elif __name__ == "__main__":
    _self_check_place_block()
    print("self-check passed")
