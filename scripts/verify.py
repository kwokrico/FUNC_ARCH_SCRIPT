"""Offline Day-1 checks for FUNC_ARCH_SCRIPT."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPYTHON_PATHS = ("src", "scripts", "tests")


def run(command: list[str]) -> None:
    print("+ {}".format(" ".join(command)))
    completed = subprocess.run(command, check=False, cwd=str(ROOT))
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def run_module(name: str, *args: str) -> None:
    run([sys.executable, "-m", name, *args])


def main() -> None:
    run_module("ruff", "format", "--check", *CPYTHON_PATHS)
    run_module("ruff", "check", *CPYTHON_PATHS)
    run_module("mypy")
    run_module("pytest")
    run([sys.executable, "scripts/sync_rhino_scripts.py", "--self-check-only"])
    run([sys.executable, "scripts/sync_pyrevit_scripts.py", "--self-check-only"])
    run([sys.executable, "-c", "import func_arch_script"])
    print("verify passed")


if __name__ == "__main__":
    main()
