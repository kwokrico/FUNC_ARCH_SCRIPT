# Wall skirting (`crv_wall_skirting`)

**Date:** 2026-09-10  
**Skill:** `/pyrhino_script`  
**Host:** Rhino 7 Python Editor (IronPython 2.7)

## Purpose

A RunScript tool that builds a rectangular skirting board along wall bases. Pick wall faces and/or floor-level curves. Thickness goes into the room. Height is World Z.

Not a moulding library, not Grasshopper, not a vertical-fin script (`srf_louvre` already has Horizontal/Vertical).

## User flow

1. Select curves and/or surfaces/polysurfaces (mixed).
2. If any curves were selected: pick one point toward the room. Abort on cancel.
3. Height (default 120 mm) and thickness (default 15 mm). Abort if cancel or `<= 0`.
4. Solids on layer `Skirting`. Extracted bottom rails on `CRV`. User input is not deleted.
5. Print a board count.

## Path extraction

**Surfaces:** Walk brep faces in memory. Do not explode copies into the document. Skip nearly horizontal faces (`|nz| > 0.9`). On each remaining face, take edges whose start and end sit at that face’s `z_min`, join contiguous edges into one rail. Offset direction is the face mid-normal flattened to World XY (interior face of a wall solid points into the room).

**Curves:** Use the picked curves as rails. One room point for all curves. Per curve, offset direction is World XY from the closest point on that curve toward the room point.

Skip a rail with no usable XY direction (vertical, zero length).

## Solid

Offset the rail by thickness in the World XY plane (`normal = World Z`). Cap the strip (open: end caps; closed: band between curve and offset). Extrude World `+Z` by height. Cap planar holes when that succeeds.

Failed offset: skip that run, print why, continue. Do not abort the whole command.

Construction geometry created by the script (offset, caps, joined outline) is deleted after the solid exists. Extracted surface rails stay on `CRV`. User curves stay.

## Defaults

- `HEIGHT_MM = 120.0`
- `THICKNESS_MM = 15.0`
- Scale with `rs.UnitScale(2, rs.UnitSystem())`.
- Layers: `Skirting`, `CRV`.

## Errors

- Empty selection → return.
- `GetPoint` / `GetReal` `None` → return.
- Height or thickness `<= 0` → return.
- Offset or planar join fails → skip that rail, print, continue.

## Self-check

Pure-Python helpers only (no Rhino): flatten+unitize XY normal, skip-horizontal, room-point offset direction, bottom-edge test, strip loop for open/closed polylines. `python crv_wall_skirting.py` prints that the self-check passed.

## v1 ceiling

Height is World Z, not along a ramp. Each rail offsets on its own; no global room boolean at corners. Profile is a rectangle, not a picked moulding.

## Files

- Source: `apps/rhino/Scripts/py_building_elements/crv_wall_skirting.py`
- Copy: `D:\Users\rico.kwok\AppData\Roaming\McNeel\Rhinoceros\7.0\scripts\py_building_elements\crv_wall_skirting.py`
