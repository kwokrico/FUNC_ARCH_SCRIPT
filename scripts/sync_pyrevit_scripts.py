# -*- coding: utf-8 -*-
"""One-way copy of repo AedasTools.extension into this PC's pyRevit extensions folder."""
from __future__ import absolute_import, division, print_function

import hashlib
import shutil
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

FALLBACK_PYREVIT_EXTENSIONS_PATH = r"D:\pyRevit_Extensions"
ENV_KEY = "PYREVIT_EXTENSIONS_PATH"
EXTENSION_NAME = "AedasTools.extension"

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
REPO_EXTENSION = REPO_ROOT / "apps" / "revit" / EXTENSION_NAME


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_env_file(start: Path) -> Optional[Path]:
    for folder in [start] + list(start.parents):
        candidate = folder / ".env"
        if candidate.is_file():
            return candidate
    return None


def read_env_value(env_path: Path, key: str) -> str:
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise SystemExit("Cannot read {0}: {1}".format(env_path, exc))
    prefix = key + "="
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith(prefix):
            return line[len(prefix) :].strip().strip('"').strip("'")
    return ""


def resolve_extensions_parent() -> Path:
    env_path = find_env_file(HERE)
    dest = ""
    if env_path is not None:
        dest = read_env_value(env_path, ENV_KEY)
    if not dest:
        dest = FALLBACK_PYREVIT_EXTENSIONS_PATH
    return Path(dest)


def repo_files(src_dir: Path) -> List[Path]:
    return sorted(p for p in src_dir.rglob("*") if p.is_file())


def sync_extension(src_dir: Path, dest_dir: Path) -> Tuple[List[str], List[str], List[str]]:
    """Copy missing/outdated files under the extension tree.

    Returns (missing, outdated, matching) as paths relative to src_dir.
    Does not delete extras on disk.
    """
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SystemExit(
            "Cannot create pyRevit extensions folder {0}: {1}".format(dest_dir, exc)
        )
    missing: List[str] = []
    outdated: List[str] = []
    matching: List[str] = []
    for src_file in repo_files(src_dir):
        rel = src_file.relative_to(src_dir).as_posix()
        dest_file = dest_dir / src_file.relative_to(src_dir)
        try:
            dest_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SystemExit(
                "Cannot create {0}: {1}".format(dest_file.parent, exc)
            )
        if not dest_file.exists():
            shutil.copy2(str(src_file), str(dest_file))
            missing.append(rel)
            continue
        if file_digest(src_file) != file_digest(dest_file):
            shutil.copy2(str(src_file), str(dest_file))
            outdated.append(rel)
            continue
        matching.append(rel)
    return missing, outdated, matching


def _self_check_sync() -> None:
    src = Path(tempfile.mkdtemp(prefix="pyrevit_sync_src_"))
    dest = Path(tempfile.mkdtemp(prefix="pyrevit_sync_dest_"))
    try:
        nested = src / "Aedas_RK.tab" / "Automation.panel" / "Tool.pushbutton"
        nested.mkdir(parents=True)
        (nested / "script.py").write_text("alpha\n", encoding="utf-8")
        (nested / "bundle.yaml").write_text("title: Tool\n", encoding="utf-8")
        (src / "root.txt").write_text("root\n", encoding="utf-8")

        dest_nested = dest / "Aedas_RK.tab" / "Automation.panel" / "Tool.pushbutton"
        dest_nested.mkdir(parents=True)
        (dest_nested / "bundle.yaml").write_text("title: stale\n", encoding="utf-8")
        (dest / "keep_extra.py").write_text("leave me\n", encoding="utf-8")

        missing, outdated, matching = sync_extension(src, dest)

        assert "root.txt" in missing, missing
        assert "Aedas_RK.tab/Automation.panel/Tool.pushbutton/script.py" in missing, missing
        assert "Aedas_RK.tab/Automation.panel/Tool.pushbutton/bundle.yaml" in outdated, outdated
        assert matching == [], matching
        assert (dest / "root.txt").read_text(encoding="utf-8") == "root\n"
        assert (dest_nested / "script.py").read_text(encoding="utf-8") == "alpha\n"
        assert (dest_nested / "bundle.yaml").read_text(encoding="utf-8") == "title: Tool\n"
        assert (dest / "keep_extra.py").read_text(encoding="utf-8") == "leave me\n"

        missing, outdated, matching = sync_extension(src, dest)
        assert missing == []
        assert outdated == []
        assert len(matching) == 3
    finally:
        shutil.rmtree(str(src), ignore_errors=True)
        shutil.rmtree(str(dest), ignore_errors=True)


def main() -> None:
    _self_check_sync()
    print("self-check passed")
    if "--self-check-only" in sys.argv:
        return
    if not REPO_EXTENSION.is_dir():
        raise SystemExit("Repo extension missing: {0}".format(REPO_EXTENSION))
    parent = resolve_extensions_parent()
    dest_dir = parent / EXTENSION_NAME
    missing, outdated, matching = sync_extension(REPO_EXTENSION, dest_dir)
    print("source: {0}".format(REPO_EXTENSION))
    print("dest:   {0}".format(dest_dir))
    print("extensions parent (pyRevit Settings): {0}".format(parent))
    print("copied missing:  {0}".format(len(missing)))
    for name in missing:
        print("  + {0}".format(name))
    print("replaced outdated: {0}".format(len(outdated)))
    for name in outdated:
        print("  ~ {0}".format(name))
    print("already matching: {0}".format(len(matching)))


if __name__ == "__main__":
    main()
