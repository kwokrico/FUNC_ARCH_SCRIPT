"""Sync helpers resolve host sources from the repo apps tree."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def load_script(module_name: str, relative_path: str) -> ModuleType:
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rhino_sync_reads_apps_scripts() -> None:
    module = load_script("sync_rhino_scripts", "scripts/sync_rhino_scripts.py")
    assert module.REPO_ROOT == ROOT
    assert module.REPO_SCRIPTS == ROOT / "apps" / "rhino" / "Scripts"
    assert module.REPO_SCRIPTS.is_dir()


def test_pyrevit_sync_reads_apps_extension() -> None:
    module = load_script("sync_pyrevit_scripts", "scripts/sync_pyrevit_scripts.py")
    assert module.REPO_ROOT == ROOT
    assert module.REPO_EXTENSION == ROOT / "apps" / "revit" / "AedasTools.extension"
    assert module.REPO_EXTENSION.is_dir()
