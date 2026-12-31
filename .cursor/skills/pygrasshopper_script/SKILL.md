---
name: pygrasshopper_script
description: >-
  Use when the user asks for a Grasshopper Python script, a GhPython component,
  a Python Script component, or types /pygrasshopper_script. Not the Rhino
  Python Editor and not pyRevit.
---

# pygrasshopper_script

Write Rhino 7 Grasshopper Python Script components (GhPython / IronPython 2.7). Save one copy in the repo. The user pastes that file into the component. Do not write a `.gh` file. Do not copy the file into the Rhino Editor scripts folder and do not run `sync_rhino_scripts.py`.

New scripts go in `apps/grasshopper/`, not in `apps/rhino/Scripts/`. Rhino viewport scripts stay on `pyrhino_script`. pyRevit stays on `pyrevit_script`.

## House style

Read these three files before writing or editing a script. Match their docstring, imports, `*_MM` defaults, `_self_check_*`, and `ghenv` gate. These are the only style references. Do not list, search, or open any other script in this repo to check style.

- `apps/grasshopper/gh_effective_sunlit_area.py`
- `apps/grasshopper/gh_sqmm_to_sqm.py`
- `apps/grasshopper/gh_massing_plan_labels.py`

## Workflow

1. Read the three files under House style. Do not open any other `gh_*.py` for style.
2. Write or update `apps/grasshopper/gh_<plain_words>.py`.
3. Run `python path/to/script.py` so `_self_check_*` passes outside Rhino. That run is CPython. It does not compile the file as IronPython.
4. When Grasshopper reports `SyntaxErrorException`, compile the repo file with Rhino 7's IronPython before editing it. See IronPython 2.7. Do not leave the probe in the Grasshopper folder.
5. Do not run `sync_rhino_scripts.py`.
6. End the chat reply with the paste block below. The module docstring repeats the same inputs and outputs.

Filename is `gh_` plus readable snake_case (`gh_offset_curve_list.py`). No `script.py`, `test.py`, or a name that needs a glossary.

## Reply

End every answer with this block. Fill every line. Order matches the component parameters.

```
File: apps/grasshopper/gh_<name>.py
Paste the whole file into a GhPython component (Maths > Script > Python Script). Do not RunScript it in the Rhino editor.
After pasting, scroll to the bottom. The last line must be print("self-check passed").

Inputs (add these, in this order):
- name — Type Hint / Access — meaning — default if the wire is empty

Outputs (add these, in this order):
- name — meaning
```

Type Hint is Grasshopper’s hint (Curve, Mesh, float, int, bool, Point, Brep, and so on). Access is Item, List, or Tree.

## Dimensions

Named `*_MM` defaults are millimetres. Scale those defaults, tolerances, and millimetre thresholds to the Rhino document with `Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Millimeters, scriptcontext.doc.ModelUnitSystem)`. If the file is millimetres the scale is 1. If the file is metres, 900 mm becomes 0.9. Say "mm" when naming a default. Do not ask which unit the model uses.

Put every length, width, height, thickness, spacing, or angle in a named `*_MM` (or degree) variable at the top of the function that uses it. No magic numbers in geometry code.

A length the user should change is a component input. The named constant is the default when that input is `None`, `[]`, or `<= 0`. A Grasshopper float with nothing wired arrives as `0`, not `None`, because a float cannot be null. `0` and "empty" are the same wire. An empty wire uses the millimetre default times the document scale. A wired length is already in document units; do not scale it again. Picked geometry stays in document units.

CPython `_self_check_*` stays in millimetres with scale `1.0`. Import `Rhino` and `scriptcontext` only on the Grasshopper run path.

## IronPython 2.7

Rhino 7 GhPython is IronPython 2.7.9. A syntax failure in the component is `SyntaxErrorException`. The same text is `SyntaxError` on CPython. The component compiles the editor buffer as statements, and the message says `File ""`. That buffer is not the repo file. A line number in the message is a line in the buffer.

- `from __future__ import absolute_import, division, print_function` so `/` is true division and `print` is a function.
- No f-strings. Use `.format()`.
- No type annotations. They are a syntax error on 2.7.
- `"""` docstrings are valid, including multi-line ones. Keep them. UTF-8, no BOM. ASCII is enough. CRLF is fine.
- `try: import Rhino.Geometry` sets `HAS_RHINO`. Geometry helpers that need a mesh or curve raise if Rhino is missing.
- Import `System` or `clr` inside the function that needs them. The CPython self-check must not import them.
- An optional input that is not on the component raises `NameError`. Catch it and use the default.
- `ghenv` name-check sets `_IN_GHPYTHON`. Inside Grasshopper, call the run function with the input names. On `python file.py`, run the self-check and print `self-check passed`.
- One `_self_check_*` for the pure-Python math. No Rhino calls inside it.
- Return values on the outputs. Do not `rs.Add*`, bake, or delete unless the user asked to bake.
- A missing required input prints the expected input names and assigns `None` to each output.

### `EOF while scanning triple-quoted string`

This means a `"""` is still open at the end of the component buffer. The quoted line is inside that open string. The column can sit past the end of the line. The line number often does not match the repo file, because the paste was cut off.

Do not rewrite `"""` into `#` comments to get past this. A complete copy of the repo file compiles on IronPython 2.7.9. Tell the user to select all in the component, paste the whole file over it, and check that the last line is `print("self-check passed")`.

Confirm with Rhino 7 before editing the file:

- Engine folder: `C:\Program Files\Rhino 7\Plug-ins\IronPython\`
- Load together: `IronPython.dll`, `Microsoft.Scripting.dll`, `Microsoft.Dynamic.dll`, `Microsoft.Scripting.Metadata.dll`
- `C:\Program Files\Rhino 7\System\IronPython.dll` is not enough. `Microsoft.Scripting.dll` is not in `System`.
- There is no `ipy.exe` on this machine.
- Compile with `Python.CreateEngine().CreateScriptSourceFromString(code, "gh.py", SourceCodeKind.Statements).Compile()`. A good file also compiles as File and AutoDetect.
- If you hook `AssemblyResolve` to load those DLLs, ignore re-entrant calls. Name the handler parameters `$sender, $ev`. `$args` is an automatic PowerShell variable, so `$args.Name` is null.
- Delete the probe when it finishes. Do not save it next to `gh_*.py`.

## Skeleton

```python
# -*- coding: utf-8 -*-
"""One-line purpose.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  curve   Curve / Item  - curve to offset
  dist    float / Item  - offset distance (default OFFSET_MM)

Outputs (rename in the component):
  result  - offset curve

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

OFFSET_MM = 50.0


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


def offset_length(dist, default_mm, scale=1.0):
    """Offset distance. None, [], and <= 0 are an empty float wire."""
    if dist is None or dist == []:
        return float(default_mm) * float(scale)
    dist = float(dist)
    if dist <= 0.0:
        return float(default_mm) * float(scale)
    return dist


def _self_check_offset():
    assert offset_length(None, 50.0) == 50.0
    assert offset_length([], 50.0) == 50.0
    assert offset_length(0, 50.0) == 50.0
    assert offset_length(0.0, 50.0) == 50.0
    assert offset_length(-1.0, 50.0) == 50.0
    assert offset_length(12.5, 50.0) == 12.5
    assert offset_length(None, 50.0, 0.001) == 0.05
    assert offset_length(12.5, 50.0, 0.001) == 12.5


def _run_ghpython(curve, dist):
    if curve is None:
        print("Name inputs: curve, dist")
        return None
    distance = offset_length(dist, OFFSET_MM, unit_scale_from_mm())
    if not HAS_RHINO:
        raise RuntimeError("Rhino.Geometry is required")
    return curve  # replace with the real Rhino.Geometry call; distance is the offset


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        result = _run_ghpython(curve, dist)  # noqa: F821
    except NameError:
        print("Name inputs: curve, dist")
        result = None
elif __name__ == "__main__":
    _self_check_offset()
    print("self-check passed")
```

## Common mistakes

- Listing or reading every `gh_*.py` to check style. Read only the three files under House style.
- Saving under `apps/rhino/Scripts/` so `sync_rhino_scripts.py` copies it into the Rhino Editor folder
- Running `sync_rhino_scripts.py` for a Grasshopper file
- Writing a `.gh` file, or telling the user to RunScript the file in the Rhino editor
- Omitting the reply Inputs / Outputs block, or listing them in a different order than the component
- `script.py`, `test.py`, or a cryptic filename
- f-strings or type annotations (IronPython 2.7)
- Treating `EOF while scanning triple-quoted string` as a bad docstring and stripping `"""`. The component text was cut off. Check the last line before editing the file.
- Calling the script good because CPython printed `self-check passed` while Grasshopper still shows `SyntaxErrorException`. Compile that file with Rhino 7 IronPython.
- Loading IronPython from `Rhino 7\System`, or looking for `ipy.exe`. Use `Plug-ins\IronPython`.
- Leaving the compile probe in the Grasshopper folder.
- Treating an empty float wire as `None`. It arrives as `0`.
- Asking which document unit the model uses. Defaults are millimetres and scale to the document.
- Scaling a wired length that is already in document units.
- Hardcoding `1500` instead of a `*_MM` input default
- Baking with `rs.Add*` when the user asked for component outputs
