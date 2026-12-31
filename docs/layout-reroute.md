# FUNC_ARCH_SCRIPT layout reroute

Use this file in later sessions before changing callers in other projects.
The new package contract is `func_arch_script`. Host script and folder paths changed.

## What stayed the same

- Distribution name: `func-arch-script`
- Import name: `func_arch_script`
- Editable install: `pip install -e ../FUNC_ARCH_SCRIPT`
- Public imports, including:
  - `import func_arch_script`

Host fallbacks stayed the same: `RHINO_SCRIPTS_PATH` and `PYREVIT_EXTENSIONS_PATH`.

## What moved

| Old path | New path |
| --- | --- |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Rhino_Grasshopper/Scripts/` | `apps/rhino/Scripts/` |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Rhino_Grasshopper/Archive/` | `apps/rhino/Archive/` |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Rhino_Grasshopper/Grasshopper/` | `apps/grasshopper/` |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Rhino_Grasshopper/sync_rhino_scripts.py` | `scripts/sync_rhino_scripts.py` |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Revit/Scripts/AedasTools.extension/` | `apps/revit/AedasTools.extension/` |
| `Aedas_AI_Testing/AI_Group/WorkPlan/Revit/sync_pyrevit_scripts.py` | `scripts/sync_pyrevit_scripts.py` |
| `Aedas_AI_Testing/.cursor/skills/pyrhino_script/` | `.cursor/skills/pyrhino_script/` |
| `Aedas_AI_Testing/.cursor/skills/pygrasshopper_script/` | `.cursor/skills/pygrasshopper_script/` |
| `Aedas_AI_Testing/.cursor/skills/pyrevit_script/` | `.cursor/skills/pyrevit_script/` |
| `Aedas_AI_Testing/.cursor/skills/rhino3dm_furniture_to_revit/` | `.cursor/skills/rhino3dm_furniture_to_revit/` |
| `Aedas_AI_Testing/.cursor/skills/revit-family-office-review/` | `.cursor/skills/revit-family-office-review/` |
| `Aedas_AI_Testing/.cursor/skills/revit-room-qa/` | `.cursor/skills/revit-room-qa/` |
| `AdamArch_Grasshopper_Build_Plan.md` | `docs/grasshopper/adamarch-build-plan.md` |
| `AdamArch_Named_Family_Spec.md` | `docs/grasshopper/adamarch-named-family-spec.md` |
| `pyRevit_Usage_And_Scripting.md` | `docs/revit/pyrevit-usage.md` |
| `docs/superpowers/specs/2026-09-10-pyrevit-script-capability-design.md` | `docs/revit/pyrevit-capability.md` |
| `docs/superpowers/specs/2026-09-15-rhino3dm-furniture-to-revit-design.md` | `docs/revit/furniture-3dm-import.md` |
| `docs/superpowers/specs/2026-09-10-crv-wall-skirting-design.md` | `docs/rhino/wall-skirting.md` |
| `docs/superpowers/specs/2026-12-07-double-height-shopfront-design.md` | `docs/rhino/shopfront-double-height/design.md` |
| `docs/superpowers/plans/2026-12-07-double-height-shopfront.md` | `docs/rhino/shopfront-double-height/plan.md` |
| `Archive/Scripts/README.md` | `docs/rhino/archive.md` |

`docs/` holds notes. `output/` is local run output and is gitignored. `dist/` remains ignored build output.

Voidcreate stayed in Aedas_AI_Testing:

- `AI_Group/WorkPlan/Rhino_Grasshopper/Voidcreate/`
- `AI_Group/WorkPlan/Rhino_Grasshopper/Scripts/voidcreate_compile_unit.py`
- `AI_Group/WorkPlan/Rhino_Grasshopper/Scripts/voidcreate_show_labels.py`
- `AI_Group/WorkPlan/Rhino_Grasshopper/sync_rhino_scripts.py`

## Compatibility status

- Wrappers removed. Callers must use the new `apps/` and `scripts/` paths.
- Aedas_AI_Testing keeps pointer notes and the leftover Voidcreate files.

## Consumer checklist

### Aedas_AI_Testing

- Open `C:\Pycharm Projects\FUNC_ARCH_SCRIPT` for Rhino, Grasshopper, and Revit catalog work.
- Keep Voidcreate files and docs in Aedas_AI_Testing until that project is split.
- Do not run the old catalog sync paths after this split.

### Cursor skills

Update hardcoded launcher paths only when the user asks. Until then, list the old path and the new path:

- `AI_Group/WorkPlan/Rhino_Grasshopper/Scripts/` -> `apps/rhino/Scripts/`
- `AI_Group/WorkPlan/Rhino_Grasshopper/Grasshopper/` -> `apps/grasshopper/`
- `AI_Group/WorkPlan/Revit/Scripts/AedasTools.extension/` -> `apps/revit/AedasTools.extension/`
- `AI_Group/WorkPlan/Rhino_Grasshopper/sync_rhino_scripts.py` -> `scripts/sync_rhino_scripts.py`
- `AI_Group/WorkPlan/Revit/sync_pyrevit_scripts.py` -> `scripts/sync_pyrevit_scripts.py`

Known skill files:

- `.cursor/skills/pyrhino_script/SKILL.md`
- `.cursor/skills/pygrasshopper_script/SKILL.md`
- `.cursor/skills/pyrevit_script/SKILL.md`
- `.cursor/skills/rhino3dm_furniture_to_revit/SKILL.md`

## Verification

1. In FUNC_ARCH_SCRIPT: `python scripts/verify.py`
2. After `pip install -e .`:
   `python -c "import func_arch_script"`
3. One new-path launcher:
   `python scripts/sync_rhino_scripts.py --self-check-only`
