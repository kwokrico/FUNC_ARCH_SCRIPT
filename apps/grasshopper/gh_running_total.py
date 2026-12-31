# -*- coding: utf-8 -*-
"""Turn a list of numbers into a running total.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each output item is the sum of every input up to and including that row:

  Data 1
  Data 1 + Data 2
  Data 1 + Data 2 + Data 3

Order is kept. Sign is kept (a negative value lowers the running total).
One number on the wire is a list of one.

Inputs (rename in the component; Type Hint / Access):
  values   float / List  - numbers, one per row

Outputs (rename in the component):
  totals   - running total, same order and length as values

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False


def _as_number_list(values):
    """One float, or a flat list of floats. None and [] mean the wire is empty."""
    if values is None or values == []:
        return None
    if isinstance(values, bool):
        raise ValueError("values must be numbers, got {0}".format(values))
    if isinstance(values, (list, tuple)):
        numbers = []
        for index, item in enumerate(values):
            if item is None or isinstance(item, bool):
                raise ValueError(
                    "values[{0}] must be a number, got {1}".format(index, item)
                )
            try:
                numbers.append(float(item))
            except (TypeError, ValueError):
                raise ValueError(
                    "values[{0}] must be a number, got {1}".format(index, item)
                )
        return numbers
    try:
        return [float(values)]
    except (TypeError, ValueError):
        raise ValueError("values must be a number, got {0}".format(values))


def running_total(values):
    """Prefix sums. Returns a list the same length as values, or None if empty.

    totals[i] is the sum of values[0] through values[i].
    """
    numbers = _as_number_list(values)
    if numbers is None:
        return None
    totals = []
    total = 0.0
    for number in numbers:
        total = total + number
        totals.append(total)
    return totals


def _self_check_running_total():
    """Empty wire is None. Each row adds the next number. Order and sign stay."""
    assert running_total(None) is None
    assert running_total([]) is None
    assert running_total(2000.0) == [2000.0]
    assert running_total([2000.0]) == [2000.0]
    assert running_total([1.0, 2.0, 3.0]) == [1.0, 3.0, 6.0]
    assert running_total([10.0, -4.0, 1.0]) == [10.0, 6.0, 7.0]
    assert running_total([0.0, 0.0]) == [0.0, 0.0]
    sample = [2000.0, 20500.0, 16000.0, 20500.0, 20500.0, 16000.0, 20500.0, 2000.0]
    assert running_total(sample) == [
        2000.0,
        22500.0,
        38500.0,
        59000.0,
        79500.0,
        95500.0,
        116000.0,
        118000.0,
    ]


def _run_ghpython(values):
    if values is None or values == []:
        print("Name inputs: values")
        return None
    return running_total(values)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        totals = _run_ghpython(values)  # noqa: F821
    except NameError:
        print("Name inputs: values")
        totals = None
elif __name__ == "__main__":
    _self_check_running_total()
    print("self-check passed")
