---
name: rhino3dm_furniture_to_revit
description: >-
  Import furniture .3dm into a Revit Family Editor document as FreeForm solids
  via Rhino.Inside.Revit (one generic pyRevit button). Use when the user has
  RiR, provides a .3dm furniture model, asks for fewer Revit clicks than AABB
  rebuild, types /rhino3dm_furniture_to_revit, or needs 3dm-to-family import.
---

# rhino3dm_furniture_to_revit

Default path: one reusable Family Editor button that loads a furniture `.3dm` through **Rhino.Inside.Revit** and creates **FreeForm** solids in the **active family document**. User Save As `.rfa` / load into the project themselves.

Spec: `docs/revit/furniture-3dm-import.md`.

Legacy AABB extrusions (no RiR): [reference.md](reference.md).

This skill is **standalone** — it embeds pyRevit packaging rules. Do not require `/pyrevit_script`.

## Fits this skill

- User has Rhino.Inside.Revit and a furniture `.3dm`
- One generic import button (not per-furniture codegen)
- FreeForm solids from Rhino Breps / extrusions / simple meshes

Do not use for: project-side DirectShape placement; parametric ref planes/dims/types; façade-from-surface (`/pyrhino_script`); general non-furniture pyRevit tools (use `/pyrevit_script`). Offline AABB bake only when RiR is unavailable (legacy below).

## Workflow

Copy this checklist:

```
Task Progress:
- [ ] 1. Confirm FurnitureImport_3dm.pushbutton exists (or write/fix it)
- [ ] 2. Self-check + sync
- [ ] 3. Tell user how to run in Family Editor with RiR
```

Do **not** run `inspect_3dm.py` or generate `FurnitureRebuild_<Name>` for the default path.

### 1. Generic pushbutton

Repo path (source of truth):

`apps/revit/AedasTools.extension/Aedas_RK.tab/Automation.panel/FurnitureImport_3dm.pushbutton/`

- `script.py` required — **IronPython** (no `#! python3`) so `RhinoInside.Revit` CLR convert works
- `bundle.yaml` with `title` + `tooltip`
- `icon.png` only if asked
- Do not invent another `.tab` / `.panel`
- Do not create per-furniture `FurnitureRebuild_*` buttons unless the user asks for the legacy AABB path

Resolve pyRevit extensions parent from project-root `.env` key `PYREVIT_EXTENSIONS_PATH`. If missing or empty, use:

`D:\pyRevit_Extensions`

That value is the pyRevit **Custom Extension Folders** entry (parent of `AedasTools.extension`).

### 2. Self-check + sync

```powershell
python apps/revit/AedasTools.extension/Aedas_RK.tab/Automation.panel/FurnitureImport_3dm.pushbutton/script.py
python scripts/sync_pyrevit_scripts.py
```

Tell the user the repo path, **resolved** dest path, and sync summary. New/changed buttons need pyRevit Reload. First-time: Settings → Custom Extension Folders → add the **resolved parent** (not the `.extension` folder).

Do not write only to the resolved dest. Do not write only to the repo. Do not drop a loose `.py` in `Scripts/`.

### 3. User run

1. Start Revit with **Rhino.Inside.Revit** enabled.
2. Open or create a Furniture (or compatible) family in the Family Editor.
3. pyRevit **Reload** if the button is new or just synced.
4. Click **Import 3DM** → pick the furniture `.3dm`.
5. Save As `.rfa` → load into the project when ready.

**Manual RiR fallback (no button):** Family Editor → Rhino.Inside Rhino viewport → open/import `.3dm` → convert selected geometry into the family with RiR family/form tools → Save As `.rfa`.

## Script contract (IronPython + RiR)

- **No** `#! python3` (IronPython default for CLR / RiR)
- `from pyrevit import revit, DB, forms` + `TaskDialog` OK under IronPython
- `HAS_REVIT` / `HAS_RIR` try/except; gate on those, not `if __name__`
- Abort if `not revit.doc.IsFamilyDocument`
- Abort with clear dialog if Rhino.Inside.Revit is not loaded
- File picker for `*.3dm`; `Rhino.FileIO.File3dm.Read`
- One `with revit.Transaction(...):`; one `FamilyCreate.NewFreeFormElement(solid)` per convertible object
- Unit scale via `RhinoMath.UnitScale(model units → Feet)` into RiR `ToSolid`
- Geometry only — no ref planes, labeled dims, or types
- `_self_check` is a no-op / trivial outside Revit; print that RiR is required at runtime
- `TaskDialog` summary: created count + skipped count

## Legacy / no-RiR fallback (AABB)

Only when the user cannot use Rhino.Inside: offline `scripts/inspect_3dm.py` → map parts → `FurnitureRebuild_<ShortName>.pushbutton` with CPython 3 + `NewExtrusion` AABBs. See [reference.md](reference.md). Keep existing `FurnitureRebuild_CenterShelf` as an example; do not delete unless asked.

Legacy checklist:

```
Task Progress:
- [ ] 1. Inspect .3dm
- [ ] 2. Map parts + normalize origin
- [ ] 3. Write FurnitureRebuild_*.pushbutton (#! python3)
- [ ] 4. Self-check + sync
- [ ] 5. Tell user how to run in Family Editor
```

## Common mistakes

- Generating a new `FurnitureRebuild_*` when `FurnitureImport_3dm` already covers the file
- Running the import in a **project** document instead of Family Editor
- Expecting the button to work without Rhino.Inside.Revit enabled
- Adding `#! python3` to the RiR importer (breaks CLR / RiR)
- Project-side DirectShape when the deliverable is an `.rfa`
- Writing only to the extensions folder or only to the repo
- Skipping `sync_pyrevit_scripts.py`
- Adding the `.extension` folder in Settings instead of the resolved parent
