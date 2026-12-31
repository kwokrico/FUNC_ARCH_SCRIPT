# -*- coding: utf-8 -*-
"""Offline Day-1 checks for FUNC_ARCH_SCRIPT."""
from __future__ import absolute_import, division, print_function

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command):
    print("+ {0}".format(" ".join(command)))
    completed = subprocess.run(command, cwd=str(ROOT))
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


def main():
    run([sys.executable, "scripts/sync_rhino_scripts.py", "--self-check-only"])
    run([sys.executable, "scripts/sync_pyrevit_scripts.py", "--self-check-only"])
    run([sys.executable, "-c", "import func_arch_script"])
    print("verify passed")


if __name__ == "__main__":
    main()
