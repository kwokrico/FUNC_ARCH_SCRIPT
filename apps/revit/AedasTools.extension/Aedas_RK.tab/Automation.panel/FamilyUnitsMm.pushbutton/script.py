#! python3
# -*- coding: utf-8 -*-
"""Set family project units: length mm, area m², volume m³. Does not delete the selection."""
from __future__ import absolute_import, division, print_function

from typing import Optional

try:
    from pyrevit import revit, DB
    from Autodesk.Revit.UI import TaskDialog
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = TaskDialog = None

# TypeId leaf before the version suffix, e.g. inches-1.0.1 -> inches
LENGTH_IMPERIAL = frozenset(
    (
        "inches",
        "feet",
        "feetfractionalinches",
        "fractionalinches",
        "decimalinches",
        "decimalfeet",
        "ussurveyfeet",
        "ussurveyinches",
    )
)
AREA_IMPERIAL = frozenset(
    (
        "squareinches",
        "squarefeet",
        "squareyards",
        "acres",
        "ussurveysquarefeet",
    )
)
VOLUME_IMPERIAL = frozenset(
    (
        "cubicinches",
        "cubicfeet",
        "cubicyards",
        "ussurveycubicfeet",
    )
)
METRIC_LENGTH = "millimeters"
METRIC_AREA = "squaremeters"
METRIC_VOLUME = "cubicmeters"


def unit_name(type_id: str) -> str:
    leaf = type_id.split(":")[-1]
    return leaf.split("-")[0].lower()


def target_unit_name(current_name: str) -> Optional[str]:
    if current_name in LENGTH_IMPERIAL:
        return METRIC_LENGTH
    if current_name in AREA_IMPERIAL:
        return METRIC_AREA
    if current_name in VOLUME_IMPERIAL:
        return METRIC_VOLUME
    return None


def _self_check():
    assert unit_name("autodesk.unit.unit:inches-1.0.1") == "inches"
    assert unit_name("autodesk.unit.unit:squareMeters-1.0.1") == "squaremeters"
    assert target_unit_name("inches") == METRIC_LENGTH
    assert target_unit_name("feet") == METRIC_LENGTH
    assert target_unit_name("feetfractionalinches") == METRIC_LENGTH
    assert target_unit_name("squarefeet") == METRIC_AREA
    assert target_unit_name("squareinches") == METRIC_AREA
    assert target_unit_name("cubicfeet") == METRIC_VOLUME
    assert target_unit_name("cubicinches") == METRIC_VOLUME
    assert target_unit_name("millimeters") is None
    assert target_unit_name("squaremeters") is None
    assert target_unit_name("cubicmeters") is None
    assert target_unit_name("squaremillimeters") is None
    assert target_unit_name("degrees") is None


if HAS_REVIT:

    def _forge_targets():
        return {
            METRIC_LENGTH: DB.UnitTypeId.Millimeters,
            METRIC_AREA: DB.UnitTypeId.SquareMeters,
            METRIC_VOLUME: DB.UnitTypeId.CubicMeters,
        }

    def generate():
        doc = revit.doc
        if doc is None:
            TaskDialog.Show("Family Units mm", "No active document.")
            return
        if not doc.IsFamilyDocument:
            TaskDialog.Show(
                "Family Units mm",
                "Open a family (.rfa). This button only changes family project units.",
            )
            return

        targets = _forge_targets()
        units = doc.GetUnits()
        changed = []
        for spec in units.GetModifiableSpecs():
            fo = units.GetFormatOptions(spec)
            current = fo.GetUnitTypeId()
            wanted = target_unit_name(unit_name(current.TypeId))
            if wanted is None:
                continue
            target = targets[wanted]
            if current == target:
                continue
            if not DB.UnitUtils.IsValidUnit(spec, target):
                continue
            units.SetFormatOptions(spec, DB.FormatOptions(target))
            changed.append(DB.LabelUtils.GetLabelForSpec(spec))

        if not changed:
            TaskDialog.Show(
                "Family Units mm",
                "Family units already use mm / m² / m³ (or nothing imperial to convert).",
            )
            return

        with revit.Transaction("Family units mm / m2 / m3"):
            doc.SetUnits(units)

        preview = "\n".join(changed[:12])
        extra = "" if len(changed) <= 12 else "\n...and {} more".format(len(changed) - 12)
        TaskDialog.Show(
            "Family Units mm",
            "Updated {} spec(s) to mm, m², m³:\n\n{}{}".format(
                len(changed), preview, extra
            ),
        )


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed")
