# -*- coding: utf-8 -*-
"""Median of a list of numbers.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Sort the numbers. An odd count uses the middle value. An even count uses
the average of the two middle values.

Inputs (rename in the component; Type Hint / Access):
  numbers  float / List  - the set of numbers

Outputs (rename in the component):
  median  - middle value after sorting

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False


def _as_number_list(numbers):
    """One float, or a flat list of floats. None and [] mean the wire is empty."""
    if numbers is None or numbers == []:
        return None
    if isinstance(numbers, (list, tuple)):
        return [float(item) for item in numbers]
    return [float(numbers)]


def median_of_numbers(numbers):
    """Middle value of a sorted list. Even counts average the two middle values.

    Returns None when the list is empty.
    """
    values = _as_number_list(numbers)
    if values is None or len(values) == 0:
        return None
    ordered = sorted(values)
    count = len(ordered)
    mid = count // 2
    if count % 2 == 1:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _self_check_median_of_numbers():
    """Odd count is the middle item. Even count averages the two middle items."""
    assert median_of_numbers(None) is None
    assert median_of_numbers([]) is None
    assert median_of_numbers(7) == 7.0
    assert median_of_numbers([3.0, 1.0, 2.0]) == 2.0
    assert median_of_numbers([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert median_of_numbers([4.0, -1.0]) == 1.5
    assert median_of_numbers([9.0, 9.0, 9.0]) == 9.0


def _run_ghpython(numbers):
    if numbers is None or numbers == []:
        print("Name inputs: numbers")
        return None
    return median_of_numbers(numbers)


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        median = _run_ghpython(numbers)  # noqa: F821
    except NameError:
        print("Name inputs: numbers")
        median = None
elif __name__ == "__main__":
    _self_check_median_of_numbers()
    print("self-check passed")
