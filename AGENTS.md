# Repository guidance

Installable package code lives in `src/func_arch_script/`.
Rhino Editor scripts live in `apps/rhino/Scripts/`.
Grasshopper paste files live in `apps/grasshopper/`.
pyRevit buttons live in `apps/revit/AedasTools.extension/`.
CLI tools live in `scripts/`.
Notes, specs, and plans live in `docs/`. See `docs/README.md`.
Path handoff from Aedas_AI_Testing is in `docs/layout-reroute.md`.
Voidcreate is not in this repo.

CPython checks cover `src/`, `scripts/`, and `tests/` only. Do not rewrite `apps/` with those checks.

## Verification

Run `uv run python scripts/verify.py`. Report the exit code and remaining limits.
Do not load `.env` or production data for tests. Do not weaken checks to hide failures.
Live Rhino or pyRevit folder sync is not the verify gate.
