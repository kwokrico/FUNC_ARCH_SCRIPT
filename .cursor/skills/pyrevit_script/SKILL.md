---
name: pyrevit_script
description: >-
  Use when the user asks to create, generate, or update a pyRevit Revit Python
  script (Revit API, ribbon pushbutton, script.py), types /pyrevit_script,
  or needs a finished button synced into the pyRevit extensions folder.
---

# pyrevit_script

Write pyRevit CPython 3 ribbon buttons. Host is pyRevit (`from pyrevit import revit, DB` plus `TaskDialog` for messages), not Revit MCP, Dynamo, or RevitPythonShell. Never import `pyrevit.forms` under `#! python3`.

Resolve the pyRevit extensions folder from project-root `.env` key `PYREVIT_EXTENSIONS_PATH`. If missing or empty, use:

`D:\pyRevit_Extensions`

That value is the pyRevit **Custom Extension Folders** entry (parent of `AedasTools.extension`). Whenever this skill runs after writing/updating a button, sync the whole repo `AedasTools.extension` into that resolved path (missing copies plus content-stale overwrites). Repo files are the source of truth.

House style lives in `apps/revit/AedasTools.extension/` (`Aedas_RK.tab` / `Automation.panel`). New panels only if the user names one.

A useful button is repeatable, millimetre-opinionated, and explainable in one dialog. Full map: `docs/revit/pyrevit-capability.md`.

## Fits this skill

Four patterns:

1. **Family Editor batch** — walk `FamilyManager`; snap/convert; skip formula/read-only. Shipped: `FamilyUnitsMm`, `FamilyRound5mm`.
2. **Selection or PickObjects, then mutate** — apply named `*_MM` offsets/types/params. `PickObjects` is Revit API, not a form.
3. **Read-only QA report** — collector on the active doc/view; `TaskDialog` text; no transaction.
4. **Silent project standards write** — same collector, then a narrow reversible transaction (as rigid as Family Units mm).

`TaskDialog` command links may offer 2–4 named options. Free-text and arbitrary numbers are out.

Do not use this skill for: `pyrevit.forms` / WPF / runtime number prompts (named constant, or IronPython/WPF later); chat-only queries (Revit MCP / `revit-room-qa`); façade-from-surface (`/pyrhino_script`); Glyph-scale sheets, Excel round-trip, keynote managers; delete/purge unless the user asked; a new `.tab` / `.panel` unless the user named one.

## Workflow

1. Write/update under `apps/revit/AedasTools.extension/Aedas_RK.tab/Automation.panel/<ToolName>.pushbutton/` (`script.py` required; `bundle.yaml` with `title` + `tooltip` if yaml exists; `icon.png` 32x32 only if asked).
2. Run `python path/to/script.py` so `_self_check` passes outside Revit (`HAS_REVIT` is False).
3. Always run the folder sync (after writing/updating if this turn produced a button, so the new files are included):

```powershell
python scripts/sync_pyrevit_scripts.py
```

That helper reads `PYREVIT_EXTENSIONS_PATH` from `.env` (fallback default above), copies missing/outdated files under `AedasTools.extension`, and creates the dest tree if needed. It does not delete extras on the PC (other extensions in the same parent, old pushbuttons).

4. Tell the user the repo path, the **resolved** dest path, and the sync summary. First-time setup: pyRevit Settings → Custom Extension Folders → add the **resolved parent** (not the `.extension` folder), then Reload. New buttons need Reload. Edits to an existing `script.py` do not — re-click the button.

Do not write only to the resolved dest. Do not write only to the repo. Do not drop a loose `.py` in `Scripts/`. Do not invent another `.tab` / `.panel`.

## Dimensions

Put every length/width/height/thickness/spacing in a named `*_MM` (or degree) variable near the top of `generate`. No magic numbers in geometry code. Revit API lengths are **feet**.

```python
HEIGHT_MM = 1100.0
height_ft = HEIGHT_MM * MM_TO_FT
```

- Convert with `MM_TO_FT = 1.0 / 304.8`.
- Use the named `*_MM` default. Do not prompt with `pyrevit.forms` (unsupported on CPython). Runtime number prompts are a separate IronPython/WPF case.
- Derived sizes come from the named variable.

## CPython 3

- First line of every `script.py` must be `#! python3` (space, lowercase `p`). Missing hashbang → IronPython 2.7.
- f-strings and type hints OK. Do not copy pyrhino IronPython 2.7 bans.
- `HAS_REVIT` try/except so CPython can run `_self_check` without Revit.
- Never import `pyrevit.forms` — it raises `PyRevitCPythonNotSupported` on CPython. Messages: `TaskDialog.Show`.
- pyRevit sets `__name__ == "__main__"` — gate on `HAS_REVIT`, not `if __name__`.
- Model writes: `with revit.Transaction("Name"):`. Read-only scripts skip the transaction.
- Do **not** delete the selection unless the user asked for a delete tool.

## Skeleton

```python
#! python3
# -*- coding: utf-8 -*-
"""One-line purpose. pyRevit CPython 3. Does not delete the selection."""
from __future__ import absolute_import, division, print_function

try:
    from pyrevit import revit, DB
    from Autodesk.Revit.UI import TaskDialog
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = TaskDialog = None

MM_TO_FT = 1.0 / 304.8


def _self_check():
    assert abs(1100.0 * MM_TO_FT - 3.6089) < 1e-3  # geometry math only; no Revit calls


def generate():
    HEIGHT_MM = 1100.0
    height_ft = HEIGHT_MM * MM_TO_FT
    selection = revit.get_selection()
    if not selection:
        TaskDialog.Show("Tool name", "Select element(s) first.")
        return
    with revit.Transaction("Tool name"):
        pass  # build / mutate from height_ft


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed")
```

## Common mistakes

- Loose `foo.py` instead of `<Name>.pushbutton/script.py`
- Writing only to the repo or only to the resolved dest
- Hardcoding the extensions folder instead of reading `PYREVIT_EXTENSIONS_PATH` from `.env`
- Skipping `sync_pyrevit_scripts.py` after the button is complete
- Missing `#! python3` → silent IronPython
- Importing `pyrevit.forms` under CPython (`PyRevitCPythonNotSupported`)
- Hardcoding `1500` or treating API lengths as millimetres
- Model edits outside a Transaction
- Adding the `.extension` folder in Settings instead of the resolved parent
- Reloading Revit for a code edit (unnecessary)
- Copying pyrhino IronPython constraints, or inventing `Selection.panel`
