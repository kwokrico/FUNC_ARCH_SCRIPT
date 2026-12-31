# FUNC_ARCH_SCRIPT

Office Rhino, Grasshopper, and Revit host scripts. This repo is the source of truth. Host folders on disk are synced copies.

Voidcreate is a separate project and is not in this repo.

## Layout

- `src/func_arch_script/` — installable CPython package
- `apps/rhino/Scripts/` — Rhino 7 Python Editor scripts
- `apps/rhino/Archive/` — retired Rhino scripts, not synced
- `apps/grasshopper/` — GhPython paste files
- `apps/revit/AedasTools.extension/` — pyRevit ribbon buttons
- `scripts/` — sync CLIs and `verify.py`
- `docs/` — notes, specs, and plans
- `output/` and `dist/` — local run output and build artifacts, both gitignored

## Install

```powershell
uv sync --extra dev
```

Copy `.env.example` to `.env` and set `RHINO_SCRIPTS_PATH` and `PYREVIT_EXTENSIONS_PATH` for this PC.

## Sync

```powershell
python scripts/sync_rhino_scripts.py
python scripts/sync_pyrevit_scripts.py
```

Grasshopper files are pasted into a Python Script component. They are not copied into the Rhino Editor scripts folder.

## Verify

```powershell
uv run python scripts/verify.py
```
