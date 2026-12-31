#! python3
# -*- coding: utf-8 -*-
"""Round family length parameters to the nearest 5 mm. Does not delete the selection."""
from __future__ import absolute_import, division, print_function

import math
from typing import List, Sequence, Tuple

try:
    from pyrevit import revit, DB
    from Autodesk.Revit.UI import TaskDialog
    from Autodesk.Revit.Exceptions import ApplicationException
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = TaskDialog = ApplicationException = None

MM_TO_FT = 1.0 / 304.8
FT_TO_MM = 304.8
ROUND_MM = 5.0
EPS_MM = 0.01
PREVIEW_LIMIT = 12
TITLE = "Family Round 5mm"


def round_to_5mm_ft(value_ft: float) -> float:
    mm = value_ft * FT_TO_MM
    n = mm / ROUND_MM
    if abs(n - round(n)) * ROUND_MM < EPS_MM:
        snapped_mm = round(n) * ROUND_MM
    else:
        snapped = math.floor(n + 0.5) if n >= 0 else math.ceil(n - 0.5)
        snapped_mm = snapped * ROUND_MM
    if abs(snapped_mm) < EPS_MM and abs(mm) >= EPS_MM:
        snapped_mm = ROUND_MM if mm > 0 else -ROUND_MM
    return snapped_mm * MM_TO_FT


def _self_check() -> None:
    def almost(a: float, b: float) -> bool:
        return abs(a - b) < 1e-9

    assert almost(round_to_5mm_ft(10.0 * MM_TO_FT), 10.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(11.0 * MM_TO_FT), 10.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(12.0 * MM_TO_FT), 10.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(13.0 * MM_TO_FT), 15.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(15.0 * MM_TO_FT), 15.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(1.0 * MM_TO_FT), 5.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(2.0 * MM_TO_FT), 5.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(-2.0 * MM_TO_FT), -5.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(0.0), 0.0)
    near_10_ft = (10.0 - EPS_MM * 0.4) * MM_TO_FT
    assert almost(round_to_5mm_ft(near_10_ft), 10.0 * MM_TO_FT)
    assert almost(round_to_5mm_ft(-12.0 * MM_TO_FT), -10.0 * MM_TO_FT)


def _preview(lines: Sequence[str]) -> str:
    extra = "" if len(lines) <= PREVIEW_LIMIT else "\n...and {} more".format(
        len(lines) - PREVIEW_LIMIT
    )
    return "\n".join(lines[:PREVIEW_LIMIT]) + extra


def _is_length_param(fp) -> bool:
    if fp.StorageType != DB.StorageType.Double:
        return False
    return fp.Definition.GetDataType() == DB.SpecTypeId.Length


def _param_name(fp) -> str:
    return fp.Definition.Name


def _collect_length_params(fm) -> Tuple[list, List[str]]:
    writable = []
    skipped = []
    for fp in fm.Parameters:
        if not _is_length_param(fp):
            continue
        if fp.IsDeterminedByFormula or fp.IsReporting or fp.IsReadOnly:
            skipped.append(_param_name(fp))
            continue
        writable.append(fp)
    return writable, skipped


def generate() -> None:
    doc = revit.doc
    if doc is None:
        TaskDialog.Show(TITLE, "No active document.")
        return
    if not doc.IsFamilyDocument:
        TaskDialog.Show(
            TITLE,
            "Open a family (.rfa). This button only rounds length parameters in the Family Editor.",
        )
        return

    fm = doc.FamilyManager
    types = list(fm.Types)
    if not types:
        TaskDialog.Show(TITLE, "This family has no types to round.")
        return

    writable, skipped = _collect_length_params(fm)
    if not writable:
        TaskDialog.Show(
            TITLE,
            "No writable length parameters.\nSkipped (formula / reporting / read-only): {}".format(
                len(skipped)
            ),
        )
        return

    changed_lines = []
    unchanged = 0
    failed_lines = []
    original_type = fm.CurrentType

    with revit.Transaction("Family round length 5mm"):
        try:
            for fam_type in types:
                fm.CurrentType = fam_type
                type_name = fam_type.Name
                for fp in writable:
                    if not fam_type.HasValue(fp):
                        unchanged += 1
                        continue
                    old_ft = fam_type.AsDouble(fp)
                    new_ft = round_to_5mm_ft(old_ft)
                    if abs((new_ft - old_ft) * FT_TO_MM) < EPS_MM:
                        unchanged += 1
                        continue
                    try:
                        fm.Set(fp, new_ft)
                    except ApplicationException as exc:
                        failed_lines.append(
                            "{} / {}: {}".format(type_name, _param_name(fp), exc)
                        )
                        continue
                    old_mm = old_ft * FT_TO_MM
                    new_mm = new_ft * FT_TO_MM
                    changed_lines.append(
                        "{} / {}: {:.1f} → {:.1f} mm".format(
                            type_name, _param_name(fp), old_mm, new_mm
                        )
                    )
        finally:
            if original_type is not None:
                fm.CurrentType = original_type

    parts = [
        "Changed: {}".format(len(changed_lines)),
        "Already on 5 mm: {}".format(unchanged),
        "Skipped formula / reporting / read-only: {}".format(len(skipped)),
        "Failed: {}".format(len(failed_lines)),
    ]
    if changed_lines:
        parts.append("\n" + _preview(changed_lines))
    if failed_lines:
        parts.append("\nCould not set:\n" + _preview(failed_lines))
    TaskDialog.Show(TITLE, "\n".join(parts))


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed")
