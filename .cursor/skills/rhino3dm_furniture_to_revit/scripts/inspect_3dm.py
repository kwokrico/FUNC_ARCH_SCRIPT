# -*- coding: utf-8 -*-
"""Dump furniture .3dm object layers, names, and AABBs in millimetres as JSON.

Requires: pip install rhino3dm
Usage: python inspect_3dm.py path/to/furniture.3dm
       python inspect_3dm.py --self-check
"""
from __future__ import absolute_import, division, print_function

import argparse
import json
import sys
from typing import Any, Dict, List, Optional, Tuple

# Millimetres per one model unit (Rhino UnitSystem name -> factor).
_MM_PER_UNIT = {
    "None": 1.0,
    "Microns": 0.001,
    "Millimeters": 1.0,
    "Centimeters": 10.0,
    "Meters": 1000.0,
    "Kilometers": 1_000_000.0,
    "Microinches": 0.0000254,
    "Mils": 0.0254,
    "Inches": 25.4,
    "Feet": 304.8,
    "Miles": 1_609_344.0,
    "Unset": 1.0,
}


def unit_system_name(unit_system: Any) -> str:
    """Return a stable string name for a rhino3dm UnitSystem value."""
    if unit_system is None:
        return "Unset"
    name = getattr(unit_system, "name", None)
    if isinstance(name, str) and name:
        return name
    text = str(unit_system)
    if "." in text:
        text = text.rsplit(".", 1)[-1]
    return text or "Unset"


def mm_per_model_unit(unit_system: Any) -> float:
    """Scale factor: model_length * factor = millimetres."""
    name = unit_system_name(unit_system)
    if name not in _MM_PER_UNIT:
        raise ValueError("Unsupported UnitSystem: {0}".format(name))
    return _MM_PER_UNIT[name]


def scale_bbox_to_mm(
    bbox: Tuple[float, float, float, float, float, float],
    scale: float,
) -> Dict[str, float]:
    """Scale (xmin, ymin, zmin, xmax, ymax, zmax) model units to millimetres."""
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    return {
        "xmin": xmin * scale,
        "ymin": ymin * scale,
        "zmin": zmin * scale,
        "xmax": xmax * scale,
        "ymax": ymax * scale,
        "zmax": zmax * scale,
    }


def _self_check() -> None:
    """Pure math checks; no rhino3dm and no .3dm required."""
    assert abs(mm_per_model_unit("Millimeters") - 1.0) < 1e-12
    assert abs(mm_per_model_unit("Meters") - 1000.0) < 1e-9
    assert abs(mm_per_model_unit("Inches") - 25.4) < 1e-9
    assert abs(mm_per_model_unit("Feet") - 304.8) < 1e-9
    box = scale_bbox_to_mm((0.0, 0.0, 0.0, 1.0, 0.5, 0.25), 1000.0)
    assert abs(box["xmax"] - 1000.0) < 1e-6
    assert abs(box["ymax"] - 500.0) < 1e-6
    assert abs(box["zmax"] - 250.0) < 1e-6


def _geom_type_name(geometry: Any) -> str:
    if geometry is None:
        return "None"
    return type(geometry).__name__


def _bbox_tuple(geometry: Any) -> Optional[Tuple[float, float, float, float, float, float]]:
    if geometry is None:
        return None
    try:
        bbox = geometry.GetBoundingBox()
    except (AttributeError, TypeError, ValueError, RuntimeError) as exc:
        sys.stderr.write("GetBoundingBox failed: {0}\n".format(exc))
        return None
    if bbox is None:
        return None
    # rhino3dm BoundingBox: Min/Max are Point3d
    try:
        mn = bbox.Min
        mx = bbox.Max
        if getattr(bbox, "IsValid", True) is False:
            return None
        return (float(mn.X), float(mn.Y), float(mn.Z), float(mx.X), float(mx.Y), float(mx.Z))
    except (AttributeError, TypeError, ValueError) as exc:
        sys.stderr.write("Invalid bounding box: {0}\n".format(exc))
        return None


def inspect_3dm(path: str) -> Dict[str, Any]:
    """Read a .3dm and return unit + object AABB data in millimetres."""
    try:
        import rhino3dm  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "rhino3dm is required. Install with: pip install rhino3dm\n{0}".format(exc)
        )

    model = rhino3dm.File3dm.Read(path)
    if model is None:
        raise SystemExit("Could not read 3dm: {0}".format(path))

    unit = model.Settings.ModelUnitSystem
    unit_name = unit_system_name(unit)
    try:
        scale = mm_per_model_unit(unit)
    except ValueError as exc:
        raise SystemExit(str(exc))

    layers = list(model.Layers)
    objects: List[Dict[str, Any]] = []

    for index, obj in enumerate(model.Objects):
        geometry = obj.Geometry
        attrs = obj.Attributes
        bbox = _bbox_tuple(geometry)
        if bbox is None:
            sys.stderr.write(
                "Skipping object {0}: no valid bounding box ({1})\n".format(
                    index, _geom_type_name(geometry)
                )
            )
            continue
        xmin, ymin, zmin, xmax, ymax, zmax = bbox
        if xmax < xmin or ymax < ymin or zmax < zmin:
            sys.stderr.write("Skipping object {0}: empty bbox\n".format(index))
            continue

        layer_name = ""
        layer_index = getattr(attrs, "LayerIndex", -1)
        if 0 <= layer_index < len(layers):
            layer_name = layers[layer_index].Name or ""

        name = getattr(attrs, "Name", None) or ""
        objects.append(
            {
                "id": index,
                "layer": layer_name,
                "name": name,
                "bbox_mm": scale_bbox_to_mm(bbox, scale),
                "geom_type": _geom_type_name(geometry),
            }
        )

    return {
        "path": path,
        "unit_system": unit_name,
        "mm_per_unit": scale,
        "objects": objects,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect a Rhino .3dm and print object AABBs in millimetres as JSON."
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="Path to a .3dm file",
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Run unit-conversion asserts and exit (no .3dm needed)",
    )
    args = parser.parse_args(argv)

    if args.self_check:
        _self_check()
        print("self-check passed")
        return 0

    if not args.path:
        parser.error("path is required unless --self-check is set")

    _self_check()
    payload = inspect_3dm(args.path)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
