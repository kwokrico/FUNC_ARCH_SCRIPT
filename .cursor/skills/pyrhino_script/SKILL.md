---
name: pyrhino_script
description: >-
  Use when the user asks to create, generate, or update a Rhino 7 Python Editor
  3D script (rhinoscriptsyntax, crv_/srf_ generators), types /pyrhino_script,
  or needs a finished .py copied into the Rhino 7 scripts folder.
  Not Grasshopper or GhPython (that is pygrasshopper_script).
---

# pyrhino_script

Write Rhino 7 Python Editor scripts. You should make the input dimensions as variable if possible.

Resolve the Rhino 7 scripts folder from project-root `.env` key `RHINO_SCRIPTS_PATH`. If missing or empty, use:

`C:\Users\Rico\AppData\Roaming\McNeel\Rhinoceros\7.0\scripts`

Whenever this skill runs, sync the whole repo `apps/rhino/Scripts/` tree into that resolved path (missing copies plus content-stale overwrites, relative paths kept). Repo files are the source of truth.

House style lives in `apps/rhino/Scripts/` (`py_facade/srf_curtain_wall.py`, `py_facade/srf_louvre.py`, `py_facade/srf_planar_panel_grid.py`, `py_building_elements/crv_glass_balustrade.py`). Grasshopper Python is pygrasshopper_script, not this skill.

## Workflow

1. Write/update the `.py` in the matching purpose folder under `apps/rhino/Scripts/`. The folder is the purpose, not the input type. The filename prefix still records the input (`crv_*`, `srf_*`, `furniture_*`, `stair_*`, `mass_*`).
   - `py_facade/` for facade and envelope scripts (curtain wall, louvre, panel grid, pleats, edge channels)
   - `py_massing/` for massing, floor levels, and area matching
   - `py_building_elements/` for stairs, balustrades, skirting, and similar built parts
   - `py_furniture/` for `furniture_*`
2. Run `python path/to/script.py` so `_self_check_*` passes outside Rhino.
3. Always run the folder sync (after writing/updating if this turn produced a script, so the new file is included):

```powershell
python scripts/sync_rhino_scripts.py
```

That helper reads `RHINO_SCRIPTS_PATH` from `.env` (fallback default above), copies missing `.py` files with their relative path, and replaces dest files whose bytes differ. It deletes a known retired-name list from the Rhino scripts root, deletes a root copy when that filename now lives in a category subfolder, and removes retired category folders (`curve`, `surface`, `furniture`, `stair`, `massing`, `py_curve`, `py_surface`, `py_stair`) when the repo no longer has them. It does not delete unrelated extras on the PC (McNeel `samples\`, other scripts).

4. Tell the user the repo path, the resolved Rhino scripts path, and the sync summary. They can RunScript the filename in Rhino 7.

Do not write only to the Rhino folder.

## Dimensions

Put every length/width/height/thickness/spacing in a named `*_MM` (or degree) variable near the top of the generate function. No magic numbers in geometry code.

```python
GLASS_HEIGHT_MM = 1100.0
GLASS_THICKNESS_MM = 12.0

unit_scale = rs.UnitScale(2, rs.UnitSystem())  # 2 = millimetres
height = rs.GetReal("Glass height", GLASS_HEIGHT_MM * unit_scale)
if height is None or height <= 0.0:
    return
```

- Scale with `rs.UnitScale(2, rs.UnitSystem())`.
- Prompt with `rs.GetReal` / `rs.GetString` using that variable as the default when the user should pick at run time.
- Derived sizes (half-thickness, etc.) come from the named variable.
- Abort if Get* returns `None`.

## IronPython 2.7

- `from __future__ import absolute_import, division, print_function`
- No f-strings — use `.format()`
- `HAS_RHINO` try/except so CPython can run `_self_check_*` without Rhino
- `rhinoscriptsyntax` plus `Rhino` / `scriptcontext` only when needed
- One `_self_check_*` for the pure-Python geometry math

## Naming and geometry

- `crv_*` if the input is a curve; `srf_*` if it is a surface/polysurface
- Freestanding furniture (closets, shelves, towers, cabinets, etc.) must be named `furniture_<short_name>.py` and saved in `Scripts/py_furniture/` (e.g. `furniture_std_closet_3bay_2400_a.py`, `furniture_std_shoe_cabinet_3bay.py`)
- Pick with `rs.GetObjects`; do **not** delete the input
- Named layers; `rs.EnableRedraw(False)` while building

## Skeleton

```python
# -*- coding: utf-8 -*-
"""One-line purpose. Rhino 7 Python Editor (IronPython 2.7). Does not delete the input."""
from __future__ import absolute_import, division, print_function

try:
    import rhinoscriptsyntax as rs
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None


def _self_check():
    assert True  # geometry math only; no Rhino calls


if HAS_RHINO:

    def generate():
        obj_ids = rs.GetObjects("Select curve(s)", rs.filter.curve)
        if not obj_ids:
            return
        HEIGHT_MM = 1100.0
        unit_scale = rs.UnitScale(2, rs.UnitSystem())
        height = rs.GetReal("Height", HEIGHT_MM * unit_scale)
        if height is None or height <= 0.0:
            return
        # build geometry from height; named layers; do not delete input


def main():
    _self_check()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
```

## Common mistakes

- Hardcoding `1500` inside a loop instead of a `*_MM` variable
- Writing only to the Rhino scripts folder (repo file is the source)
- Hardcoding the Rhino scripts folder instead of reading `RHINO_SCRIPTS_PATH` from `.env`
- f-strings (IronPython 2.7)
- Skipping `sync_rhino_scripts.py` after the script is complete
- Omitting the `furniture_` prefix on furniture scripts, or using `shelf_` / `closet_` as the primary prefix
- Writing a GhPython component here (use pygrasshopper_script; do not put it in `Scripts/` or sync it)
