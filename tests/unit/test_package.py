"""Public package import checks."""

import func_arch_script


def test_public_import_exposes_version() -> None:
    assert func_arch_script.__version__ == "0.1.0"
