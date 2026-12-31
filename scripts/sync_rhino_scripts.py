# -*- coding: utf-8 -*-
"""One-way copy of repo Rhino scripts into this PC's Rhino 7 scripts folder."""
from __future__ import absolute_import, division, print_function

import hashlib
import shutil
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

FALLBACK_RHINO_SCRIPTS_PATH = (
    r"C:\Users\Rico\AppData\Roaming\McNeel\Rhinoceros\7.0\scripts"
)
ENV_KEY = "RHINO_SCRIPTS_PATH"

# Filenames removed from the Rhino scripts root only. Not a general purge.
RETIRED_ROOT_NAMES = (
    "crv_offset_townhouse_depth_offset.py",
    "furniture_closet_5leaf.py",
    "furniture_display_shelf.py",
    "furniture_entry_tower.py",
    "furniture_nightstand.py",
    "furniture_shelf_living_room.py",
    "furniture_shoe_cabinet.py",
    "furniture_std_laundry_washer_sink_upper.py",
    "furniture_storage_wall.py",
    "furniture_study_desk.py",
    "gh_effective_sunlit_area.py",
)

# Previous category folder names. Removed from the Rhino scripts folder only
# when the repo no longer has a folder with that name.
REPLACED_CATEGORY_DIRS = (
    "curve",
    "surface",
    "furniture",
    "stair",
    "massing",
    "py_curve",
    "py_surface",
    "py_stair",
)

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
REPO_SCRIPTS = REPO_ROOT / "apps" / "rhino" / "Scripts"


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


def resolve_dest_dir() -> Path:
    env_path = find_env_file(HERE)
    dest = ""
    if env_path is not None:
        dest = read_env_value(env_path, ENV_KEY)
    if not dest:
        dest = FALLBACK_RHINO_SCRIPTS_PATH
    return Path(dest)


def repo_script_files(src_dir: Path) -> List[Path]:
    """Python files under src_dir, including category subfolders."""
    files = []
    for path in src_dir.rglob("*.py"):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts:
            continue
        files.append(path)
    return sorted(files)


def relative_name(src_dir: Path, path: Path) -> str:
    return path.relative_to(src_dir).as_posix()


def sync_scripts(
        src_dir: Path, dest_dir: Path
) -> Tuple[List[str], List[str], List[str]]:
    """Copy missing/outdated .py files, keeping relative paths.

    Returns (missing, outdated, matching).
    """
    if not dest_dir.is_dir():
        raise SystemExit("Rhino scripts folder does not exist: {0}".format(dest_dir))
    missing: List[str] = []
    outdated: List[str] = []
    matching: List[str] = []
    for src_file in repo_script_files(src_dir):
        rel = src_file.relative_to(src_dir)
        dest_file = dest_dir / rel
        label = relative_name(src_dir, src_file)
        if not dest_file.exists():
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src_file), str(dest_file))
            missing.append(label)
            continue
        if file_digest(src_file) != file_digest(dest_file):
            shutil.copy2(str(src_file), str(dest_file))
            outdated.append(label)
            continue
        matching.append(label)
    return missing, outdated, matching


def prune_dest_root(
        src_dir: Path,
        dest_dir: Path,
        retired_names: Sequence[str] = RETIRED_ROOT_NAMES,
) -> List[str]:
    """Delete retired root names and stale flat copies of nested scripts.

    Does not delete unrelated files, and does not walk into subfolders.
    """
    if not dest_dir.is_dir():
        raise SystemExit("Rhino scripts folder does not exist: {0}".format(dest_dir))
    repo_files = repo_script_files(src_dir)
    root_names = {path.name for path in repo_files if path.parent == src_dir}
    nested_names = {path.name for path in repo_files if path.parent != src_dir}
    removed: List[str] = []
    for name in retired_names:
        if name in root_names:
            continue
        dest_file = dest_dir / name
        if dest_file.is_file():
            dest_file.unlink()
            removed.append(name)
    for name in sorted(nested_names - root_names):
        dest_file = dest_dir / name
        if dest_file.is_file():
            dest_file.unlink()
            removed.append(name)
    return removed


def prune_replaced_category_dirs(
        src_dir: Path,
        dest_dir: Path,
        replaced_names: Sequence[str] = REPLACED_CATEGORY_DIRS,
) -> List[str]:
    """Delete old category folders that the repo has renamed away.

    Skips a name that still exists under src_dir. Does not touch other folders.
    """
    if not dest_dir.is_dir():
        raise SystemExit("Rhino scripts folder does not exist: {0}".format(dest_dir))
    current_dirs = {path.name for path in src_dir.iterdir() if path.is_dir()}
    removed: List[str] = []
    for name in replaced_names:
        if name in current_dirs:
            continue
        folder = dest_dir / name
        if folder.is_dir():
            shutil.rmtree(str(folder))
            removed.append(name + "/")
    return removed


def _self_check_sync() -> None:
    src = Path(tempfile.mkdtemp(prefix="rhino_sync_src_"))
    dest = Path(tempfile.mkdtemp(prefix="rhino_sync_dest_"))
    try:
        (src / "a.py").write_text("alpha\n", encoding="utf-8")
        (src / "c.py").write_text("charlie\n", encoding="utf-8")
        (src / "curve").mkdir()
        (src / "curve" / "b.py").write_text("bravo\n", encoding="utf-8")
        (src / "curve" / "e.py").write_text("echo\n", encoding="utf-8")

        (dest / "b.py").write_text("stale-flat\n", encoding="utf-8")
        (dest / "e.py").write_text("stale-flat-e\n", encoding="utf-8")
        (dest / "c.py").write_text("charlie\n", encoding="utf-8")
        (dest / "keep_extra.py").write_text("leave me\n", encoding="utf-8")
        (dest / "furniture_closet_5leaf.py").write_text("retired\n", encoding="utf-8")
        (dest / "gh_effective_sunlit_area.py").write_text("retired gh\n", encoding="utf-8")
        (dest / "curve").mkdir()
        (dest / "curve" / "b.py").write_text("stale-nested\n", encoding="utf-8")
        (dest / "samples").mkdir()
        (dest / "samples" / "demo.py").write_text("leave sample\n", encoding="utf-8")
        (dest / "furniture").mkdir()
        (dest / "furniture" / "old.py").write_text("old category\n", encoding="utf-8")

        missing, outdated, matching = sync_scripts(src, dest)
        removed = prune_dest_root(src, dest)
        removed_dirs = prune_replaced_category_dirs(src, dest)

        assert missing == ["a.py", "curve/e.py"], missing
        assert outdated == ["curve/b.py"], outdated
        assert matching == ["c.py"], matching
        assert removed == [
            "furniture_closet_5leaf.py",
            "gh_effective_sunlit_area.py",
            "b.py",
            "e.py",
        ], removed
        assert (dest / "a.py").read_text(encoding="utf-8") == "alpha\n"
        assert (dest / "curve" / "b.py").read_text(encoding="utf-8") == "bravo\n"
        assert (dest / "curve" / "e.py").read_text(encoding="utf-8") == "echo\n"
        assert (dest / "c.py").read_text(encoding="utf-8") == "charlie\n"
        assert (dest / "keep_extra.py").read_text(encoding="utf-8") == "leave me\n"
        assert (dest / "samples" / "demo.py").read_text(encoding="utf-8") == "leave sample\n"
        assert not (dest / "b.py").exists()
        assert not (dest / "e.py").exists()
        assert not (dest / "furniture_closet_5leaf.py").exists()
        assert not (dest / "gh_effective_sunlit_area.py").exists()
        assert removed_dirs == ["furniture/"], removed_dirs
        assert not (dest / "furniture").exists()
        assert (dest / "curve").is_dir()
        assert (dest / "samples").is_dir()

        missing, outdated, matching = sync_scripts(src, dest)
        removed = prune_dest_root(src, dest)
        removed_dirs = prune_replaced_category_dirs(src, dest)
        assert missing == []
        assert outdated == []
        assert matching == ["a.py", "c.py", "curve/b.py", "curve/e.py"], matching
        assert removed == []
        assert removed_dirs == []
    finally:
        shutil.rmtree(str(src), ignore_errors=True)
        shutil.rmtree(str(dest), ignore_errors=True)


def main() -> None:
    _self_check_sync()
    print("self-check passed")
    if "--self-check-only" in sys.argv:
        return
    dest_dir = resolve_dest_dir()
    missing, outdated, matching = sync_scripts(REPO_SCRIPTS, dest_dir)
    removed = prune_dest_root(REPO_SCRIPTS, dest_dir)
    removed_dirs = prune_replaced_category_dirs(REPO_SCRIPTS, dest_dir)
    print("source: {0}".format(REPO_SCRIPTS))
    print("dest:   {0}".format(dest_dir))
    print("copied missing:  {0}".format(len(missing)))
    for name in missing:
        print("  + {0}".format(name))
    print("replaced outdated: {0}".format(len(outdated)))
    for name in outdated:
        print("  ~ {0}".format(name))
    print("already matching: {0}".format(len(matching)))
    print("removed from dest root: {0}".format(len(removed)))
    for name in removed:
        print("  - {0}".format(name))
    print("removed old category folders: {0}".format(len(removed_dirs)))
    for name in removed_dirs:
        print("  - {0}".format(name))


if __name__ == "__main__":
    main()
