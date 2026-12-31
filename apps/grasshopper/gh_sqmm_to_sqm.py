# -*- coding: utf-8 -*-
"""Convert document-unit area to square metres, optionally rounded.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Inputs (rename in the component; Type Hint / Access):
  sqmm      float / List  - areas in document units squared
  nearest   float / Item  - round each square-metre result to this step.
                            Example: 100. Empty wire, 0, or a missing input:
                            do not round. A float input with nothing wired
                            arrives as 0.

Outputs (rename in the component):
  sqm    - the same areas in square metres, same order

A millimetre file divides by 1 000 000. A metre file passes area through. Sign is kept (a hole area stays negative).
Halfway values round away from zero (150 with nearest 100 becomes 200).
Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import math

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

def unit_scale_from_mm():
    """Document units per millimetre. CPython self-check uses 1.0."""
    if not HAS_RHINO:
        return 1.0
    import Rhino
    import scriptcontext
    return Rhino.RhinoMath.UnitScale(
        Rhino.UnitSystem.Millimeters,
        scriptcontext.doc.ModelUnitSystem,
    )


# Square millimetres in one square metre. 1000 mm x 1000 mm.
SQMM_PER_SQM = 1000000.0


def _as_number_list(sqmm):
    """One float, or a flat list of floats. None and [] mean the wire is empty."""
    if sqmm is None or sqmm == []:
        return None
    if isinstance(sqmm, (list, tuple)):
        return [float(item) for item in sqmm]
    return [float(sqmm)]


def _blank_text(value):
    """True for "" once unicode exists (IronPython 2.7)."""
    try:
        text_types = (str, unicode)  # noqa: F821
    except NameError:
        text_types = (str,)
    if not isinstance(value, text_types):
        return False
    return value.strip() == ""


def _round_step(nearest):
    """Square-metre step, or None when the caller should not round.

    None, [], "", and any step <= 0 mean do not round. Grasshopper gives a
    float input 0 when the wire is empty, because float cannot be null.
    """
    if nearest is None or nearest == [] or _blank_text(nearest):
        return None
    if isinstance(nearest, (list, tuple)):
        if len(nearest) == 0:
            return None
        nearest = nearest[0]
        if nearest is None or _blank_text(nearest):
            return None
    step = float(nearest)
    if step <= 0.0:
        return None
    return step


def _round_to_step(value, step):
    """Nearest multiple of step. Halfway rounds away from zero."""
    scaled = value / step
    if scaled >= 0.0:
        rounded = math.floor(scaled + 0.5)
    else:
        rounded = math.ceil(scaled - 0.5)
    return rounded * step


def sqmm_to_sqm(sqmm, sqmm_per_sqm, nearest=None):
    """Divide each square-millimetre value by sqmm_per_sqm. Returns a list, or None.

    nearest is a square-metre step. None, [], "", or a step <= 0 leaves the
    converted values as-is.
    """
    values = _as_number_list(sqmm)
    if values is None:
        return None
    factor = float(sqmm_per_sqm)
    if factor == 0.0:
        raise ValueError("sqmm_per_sqm must not be 0")
    areas = [value / factor for value in values]
    step = _round_step(nearest)
    if step is None:
        return areas
    return [_round_to_step(area, step) for area in areas]


def _self_check_sqmm_to_sqm():
    """1 000 000 mm2 is 1 m2. Lists keep order and sign. Empty nearest does not round."""
    assert sqmm_to_sqm(None, SQMM_PER_SQM) is None
    assert sqmm_to_sqm([], SQMM_PER_SQM) is None
    assert sqmm_to_sqm(1000000.0, SQMM_PER_SQM) == [1.0]
    assert sqmm_to_sqm(2500000.0, SQMM_PER_SQM) == [2.5]
    assert sqmm_to_sqm(0.0, SQMM_PER_SQM) == [0.0]
    assert sqmm_to_sqm(-1000000.0, SQMM_PER_SQM) == [-1.0]
    assert sqmm_to_sqm([1000000.0, 500000.0, 0.0], SQMM_PER_SQM) == [1.0, 0.5, 0.0]
    assert sqmm_to_sqm(2500000.0, SQMM_PER_SQM, None) == [2.5]
    assert sqmm_to_sqm(2500000.0, SQMM_PER_SQM, []) == [2.5]
    # 149.4 -> 100, halfway 150 -> 200, 250.6 -> 300
    assert sqmm_to_sqm(149400000.0, SQMM_PER_SQM, 100.0) == [100.0]
    assert sqmm_to_sqm(150000000.0, SQMM_PER_SQM, 100.0) == [200.0]
    assert sqmm_to_sqm(250600000.0, SQMM_PER_SQM, 100.0) == [300.0]
    assert sqmm_to_sqm(-150000000.0, SQMM_PER_SQM, 100.0) == [-200.0]
    assert sqmm_to_sqm(-149400000.0, SQMM_PER_SQM, 100.0) == [-100.0]
    assert sqmm_to_sqm([1000000.0, 149400000.0], SQMM_PER_SQM, 100.0) == [0.0, 100.0]
    # 1.5763e+11 mm2 is 157630 m2. An empty step (None, 0, "") must not drop it.
    assert sqmm_to_sqm(1.5763e+11, SQMM_PER_SQM) == [157630.0]
    assert sqmm_to_sqm(1.5763e+11, SQMM_PER_SQM, None) == [157630.0]
    assert sqmm_to_sqm(1.5763e+11, SQMM_PER_SQM, 0.0) == [157630.0]
    assert sqmm_to_sqm(1.5763e+11, SQMM_PER_SQM, "") == [157630.0]
    assert sqmm_to_sqm("1.5763e+11", SQMM_PER_SQM, 100.0) == [157600.0]
    assert _round_step(0.0) is None
    assert _round_step(None) is None
    assert _round_step("") is None
    assert document_area_per_sqm(1.0) == SQMM_PER_SQM
    assert document_area_per_sqm(0.001) == 1.0
    assert sqmm_to_sqm(1.0, document_area_per_sqm(0.001)) == [1.0]



def document_area_per_sqm(scale):
    """Document-unit squared area in one square metre."""
    metres = 1000.0 * float(scale)
    return metres * metres


def _run_ghpython(sqmm, nearest):
    if sqmm is None or sqmm == []:
        print("Name inputs: sqmm, nearest")
        return None
    return sqmm_to_sqm(sqmm, document_area_per_sqm(unit_scale_from_mm()), nearest)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _sqmm = sqmm  # noqa: F821
    except NameError:
        print("Name inputs: sqmm, nearest")
        sqm = None
    else:
        # nearest is optional. A component that only has sqmm still converts.
        try:
            _nearest = nearest  # noqa: F821
        except NameError:
            _nearest = None
        sqm = _run_ghpython(_sqmm, _nearest)
elif __name__ == "__main__":
    _self_check_sqmm_to_sqm()
    print("self-check passed")
