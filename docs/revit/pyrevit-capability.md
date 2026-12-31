# pyRevit skill capability map

**Date:** 2026-09-10  
**Skill:** `/pyrevit_script` (`.cursor/skills/pyrevit_script/SKILL.md`)  
**Scope:** What ribbon buttons fit CPython 3 + `TaskDialog` + named millimetre defaults. Not a new `.pushbutton`.

## Purpose

A useful script under this skill is **repeatable, millimetre-opinionated, and explainable in one dialog**. It is not a general BIM platform.

Rico uses this map to decide what to ask the agent to build. The agent uses the same patterns so `/pyrevit_script` requests stay in bounds.

Existing buttons that prove the sweet spot:

- `FamilyUnitsMm` — Family Editor, imperial length/area/volume display → mm / m² / m³
- `FamilyRound5mm` — Family Editor, writable length parameters → nearest 5 mm

Both: one click, millimetre rules, `TaskDialog` summary.

## Host and constraints

Host is pyRevit CPython 3:

- First line `#! python3`
- `from pyrevit import revit, DB`
- Messages: `Autodesk.Revit.UI.TaskDialog`
- Never `pyrevit.forms` (raises `PyRevitCPythonNotSupported`)
- Not Revit MCP, Dynamo, RevitPythonShell, or Rhino

Revit API lengths are **feet**. Defaults live in named `*_MM` (or degree) variables near the top of `generate`. Convert with `MM_TO_FT = 1.0 / 304.8`.

House path: `Aedas_RK.tab` / `Automation.panel`. New `.tab` / `.panel` only if the user names one.

## Decision

```
User asks for a Revit Python tool
  ├─ One-off chat query (no ribbon button) → Revit MCP / revit-room-qa
  └─ Clickable ribbon button
        ├─ Needs a form, number box, or Excel UI → IronPython + WPF later
        └─ Selection or PickObjects + named mm defaults → write a pyRevit pushbutton
              └─ Needs typed numbers at runtime → named constant in the script, or WPF later
```

## Four patterns that work

### 1. Family Editor batch

Walk `FamilyManager` types and parameters. Snap values, convert units, skip formula / reporting / read-only. One transaction. Summary dialog.

Shipped: `FamilyUnitsMm`, `FamilyRound5mm`.

### 2. Selection or PickObjects, then mutate

User picks walls, rooms, or families (pre-selection via `revit.get_selection()`, or `uidoc.Selection.PickObjects` — Revit API, not a form). Script applies hardcoded millimetre offsets, types, or parameter values. One `Transaction`. Summary dialog.

### 3. Read-only QA report

`FilteredElementCollector` on the active document or view. List unnamed rooms, imperial units, off-grid columns. `TaskDialog` text only. No transaction.

Complements MCP room QA with a ribbon click when Cursor is not connected.

### 4. Silent project standards write

Same collector as pattern 3, then a narrow reversible transaction (project units to mm, a known parameter on the selection). Keep the rule as rigid as Family Units mm so undo is obvious.

### Limited choice without forms

`TaskDialog` command links can offer 2–4 named options (for example “Round 5 mm” vs “Round 10 mm”). That is still in-skill. Free-text and arbitrary numbers are not.

## What does not fit

| Request | Use instead |
| --- | --- |
| Runtime number/string prompts, WPF, `pyrevit.forms` | Named `*_MM` constant, or IronPython/WPF later |
| Chat-driven one-off queries (“list rooms on L03”) | Revit MCP / `.cursor/skills/revit-room-qa` |
| Façade geometry from a surface | `/pyrhino_script` (Rhino 7) |
| Glyph-scale sheet packs, Excel round-trip, keynote managers | Paid plugins or a larger app. API can do pieces; this skill will not. |
| Delete/purge tools | Only if the user explicitly asks for a delete tool |
| New `.tab` / `.panel` | Only if the user names one. Default stays `Aedas_RK.tab` / `Automation.panel` |

## Illustrations (not a build queue)

These show the patterns. They are not tickets unless someone picks one later.

- Family: round angles to 1°, set family origin work plane names — pattern 1
- Project: round selected instance length params to 5 mm — pattern 2
- Project: unnamed / unnumbered rooms in the active view — pattern 3
- Project: selected walls’ top offset to a named `*_MM` — pattern 2
- Family or project: convert imperial length/area/volume display to mm / m² / m³ — pattern 1 or 4

## Skill patch

Add a short **Fits this skill** section to `.cursor/skills/pyrevit_script/SKILL.md`: the four patterns, the anti-patterns, and the TaskDialog command-link note. Keep the existing workflow, dimensions, CPython rules, skeleton, and common mistakes unchanged.

No new `.pushbutton` in this cycle.
