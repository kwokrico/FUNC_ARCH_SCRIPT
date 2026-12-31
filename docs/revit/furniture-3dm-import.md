# Rhino 3DM → Revit Furniture (Family Editor)

**Date:** 2026-09-15  
**Updated:** 2026-09-15 (RiR FreeForm default)  
**Skill:** `/rhino3dm_furniture_to_revit` (`.cursor/skills/rhino3dm_furniture_to_revit/SKILL.md`)  
**Scope:** One generic Family Editor button that imports a furniture `.3dm` as FreeForm solids via Rhino.Inside.Revit. Not project DirectShape placement, not parametric family types. Offline AABB bake is legacy only.

## Purpose

User provides a Rhino furniture `.3dm` and has **Rhino.Inside.Revit**. They open a Furniture family, click **Import 3DM**, pick the file, and get FreeForm solids in the active family document. Save As `.rfa` and load into a project themselves.

## Locked decisions

| Choice | Decision |
| --- | --- |
| Rebuild target | Native Furniture family geometry (Family Editor) |
| Session host | Active family document only (`doc.IsFamilyDocument`) |
| Geometry | Rhino.Inside convert → `FamilyCreate.NewFreeFormElement` |
| Runtime | Rhino.Inside.Revit required when the button runs |
| Packaging | One generic `FurnitureImport_3dm.pushbutton` (not per-furniture codegen) |
| Engine | IronPython (no `#! python3`) for CLR / RiR |
| Inspect / AABB | Legacy only when RiR is unavailable |

## Pipeline

1. Confirm / maintain `FurnitureImport_3dm.pushbutton` under `Aedas_RK.tab` / `Automation.panel`.
2. Self-check outside Revit (print-only); sync via `scripts/sync_pyrevit_scripts.py`.
3. User: Revit + RiR → open Furniture family → **Import 3DM** → pick `.3dm` → Save As `.rfa`.

Manual fallback: Family Editor → RiR Rhino viewport → open/import `.3dm` → convert with RiR family/form tools.

## pyRevit output contract

- Path: `apps/revit/AedasTools.extension/Aedas_RK.tab/Automation.panel/FurnitureImport_3dm.pushbutton/`
- `bundle.yaml` with `title` + `tooltip`
- IronPython; `HAS_REVIT` / `HAS_RIR` gates; `pyrevit.forms` OK under IronPython
- Abort with `TaskDialog` if not a family document or RiR missing
- One `revit.Transaction`; `NewFreeFormElement` per convertible solid
- Geometry only — no ref planes, labeled dimensions, or family types
- `TaskDialog` summary: created + skipped counts
- Resolve extensions parent from `.env` `PYREVIT_EXTENSIONS_PATH`, fallback `D:\pyRevit_Extensions`

## Out of scope

- Project-side DirectShape / load / place automation
- Parametric family (ref planes, labeled dims, types)
- Agent inspect + per-furniture `PARTS_MM` pushbutton codegen (default)
- Composing with `/pyrevit_script` (rules are duplicated here by design)

## Legacy (no RiR)

Offline `rhino3dm` inspect → named AABB `NewExtrusion` buttons (`FurnitureRebuild_<ShortName>`). API notes: `.cursor/skills/rhino3dm_furniture_to_revit/reference.md`. Example left in tree: `FurnitureRebuild_CenterShelf.pushbutton`.

## Related

- House pyRevit patterns: `.cursor/skills/pyrevit_script/SKILL.md`
- Family Editor gate examples: `FamilyUnitsMm`, `FamilyRound5mm`
- RiR convert pattern: McNeel `brep.ToSolid()` / `Convert.Geometry` guides
- Legacy AABB recipe: `.cursor/skills/rhino3dm_furniture_to_revit/reference.md`
