# -*- coding: utf-8 -*-
"""Compare target and provided GFA and counts, one programme per row.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each row is one programme. Delta is provided minus target: a positive number
means the provided value is above the target. Delta percentage is that delta
divided by the target, times 100. A target of 0 has no percentage (null).

Inputs (rename in the component; Type Hint / Access):
  program_name    str / List    - programme name, one per row
  targetGFA       float / List  - target gross floor area, same order
  providedGFA     float / List  - provided gross floor area, same order
  target_count    float / List  - target count, same order (optional)
  provided_count  float / List  - provided count, same order (optional)

A single item on any input is one row. program_name, targetGFA, and
providedGFA must be the same length. An empty wire on those three leaves
every output null.

target_count and provided_count are optional. If either wire is empty, or
the input is missing from the component, GFA is still calculated and every
count result is null. When both count lists are wired they must match the
programme length. A null target count leaves that row's delta count and
delta count percent null. The provided count on that row is kept.

Outputs (rename in the component):
  data                    - JSON text: one record per programme, plus totals
  delta_GFA               - providedGFA minus targetGFA, one number per row
  delta_percentage_GFA    - GFA delta as a percent of targetGFA
  delta_count             - provided_count minus target_count, or null
  delta_percentage_count  - count delta as a percent of target_count, or null

Totals in the JSON use the summed areas. Provided counts are summed even
when the target count is null. Delta and delta percentage stay null unless
both counts are present on the same rows. The total percentage is the
summed delta divided by the summed target, not an average of the row
percentages. Areas stay in the units you wired in.
Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import json

try:
    from collections import OrderedDict
except ImportError:
    OrderedDict = dict

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

# 10 percent is the number 10, not 0.10.
PERCENT_SCALE = 100.0
_REQUIRED_INPUTS = "program_name, targetGFA, providedGFA"
_ROW_KEYS = (
    "program_name",
    "targetGFA",
    "providedGFA",
    "delta_GFA",
    "delta_percentage_GFA",
    "target_count",
    "provided_count",
    "delta_count",
    "delta_percentage_count",
)


def _text_types():
    try:
        return (str, unicode)  # IronPython / Python 2
    except NameError:
        return (str,)


def _is_text(value):
    if isinstance(value, _text_types()):
        return True
    return type(value).__name__ in ("str", "unicode", "String")


def _as_sequence(value):
    """One row, or a list of rows. None and [] are an empty wire."""
    if value is None or value == []:
        return []
    if isinstance(value, bool) or _is_text(value):
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    count = getattr(value, "Count", None)
    if isinstance(count, int) and hasattr(value, "__getitem__"):
        return [value[index] for index in range(count)]
    length = getattr(value, "Length", None)
    if isinstance(length, int) and hasattr(value, "__getitem__"):
        return [value[index] for index in range(length)]
    return [value]


def _as_text(value, label, index):
    if value is None:
        raise ValueError("{0}[{1}] is empty".format(label, index))
    if _is_text(value):
        return value
    return "{0}".format(value)


def _as_float(value, label, index):
    if value is None or isinstance(value, bool):
        raise ValueError("{0}[{1}] must be a number".format(label, index))
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(
            "{0}[{1}] must be a number, got {2}".format(label, index, value)
        )


def _missing_item(value):
    """True when this row has no count: null, an empty list, or blank text."""
    if value is None or value == []:
        return True
    if _is_text(value) and value.strip() == "":
        return True
    return False


def _as_count(value, label, index):
    """Whole numbers stay integers. 10.5 stays a float. A missing item is None."""
    if _missing_item(value):
        return None
    number = _as_float(value, label, index)
    try:
        whole = int(number)
    except (ValueError, OverflowError):
        return number
    if number == whole:
        return whole
    return number


def _ordered(pairs):
    row = OrderedDict()
    for key, value in pairs:
        row[key] = value
    return row


def _delta(provided, target):
    """Provided minus target."""
    return provided - target


def _delta_percentage(provided, target):
    """Percent that provided sits away from target. None when target is 0."""
    target_value = float(target)
    if target_value == 0.0:
        return None
    return (float(provided) - target_value) / target_value * PERCENT_SCALE


def _sum_values(values):
    total = 0
    for value in values:
        total = total + value
    return total


def _same_length(columns):
    """columns is a list of (name, rows). Raises when the lengths differ."""
    length = len(columns[0][1])
    for name, rows in columns:
        if len(rows) != length:
            detail = ", ".join(
                "{0}={1}".format(column_name, len(column_rows))
                for column_name, column_rows in columns
            )
            raise ValueError(
                "inputs must be the same length, got {0}".format(detail)
            )
    return length


def _program_row(name, target_gfa, provided_gfa, target_count, provided_count):
    delta_gfa = _delta(provided_gfa, target_gfa)
    if target_count is None or provided_count is None:
        delta_count = None
        delta_percentage_count = None
    else:
        delta_count = _delta(provided_count, target_count)
        delta_percentage_count = _delta_percentage(provided_count, target_count)
    return _ordered((
        ("program_name", name),
        ("targetGFA", target_gfa),
        ("providedGFA", provided_gfa),
        ("delta_GFA", delta_gfa),
        ("delta_percentage_GFA", _delta_percentage(provided_gfa, target_gfa)),
        ("target_count", target_count),
        ("provided_count", provided_count),
        ("delta_count", delta_count),
        ("delta_percentage_count", delta_percentage_count),
    ))


def _count_totals(rows):
    """Sum provided counts even when the target count is null.

    Delta and delta percentage stay null unless both counts describe the
    same rows. A target with no provided count does not make a target total.
    """
    complete = []
    provided_only = []
    for row in rows:
        has_target = row["target_count"] is not None
        has_provided = row["provided_count"] is not None
        if has_target and has_provided:
            complete.append(row)
        elif has_provided:
            provided_only.append(row)
    if len(complete) == 0:
        if len(provided_only) == 0:
            return None, None, None, None
        provided_count = _sum_values(
            [row["provided_count"] for row in provided_only]
        )
        return None, provided_count, None, None
    target_count = _sum_values([row["target_count"] for row in complete])
    provided_count = _sum_values([row["provided_count"] for row in complete])
    if len(provided_only) > 0:
        provided_count = provided_count + _sum_values(
            [row["provided_count"] for row in provided_only]
        )
        return target_count, provided_count, None, None
    return (
        target_count,
        provided_count,
        _delta(provided_count, target_count),
        _delta_percentage(provided_count, target_count),
    )


def _totals(rows):
    target_gfa = _sum_values([row["targetGFA"] for row in rows])
    provided_gfa = _sum_values([row["providedGFA"] for row in rows])
    target_count, provided_count, delta_count, delta_percentage_count = _count_totals(rows)
    return _ordered((
        ("targetGFA", target_gfa),
        ("providedGFA", provided_gfa),
        ("delta_GFA", _delta(provided_gfa, target_gfa)),
        ("delta_percentage_GFA", _delta_percentage(provided_gfa, target_gfa)),
        ("target_count", target_count),
        ("provided_count", provided_count),
        ("delta_count", delta_count),
        ("delta_percentage_count", delta_percentage_count),
    ))


def _align_optional(values, length, label, columns):
    """Empty wire becomes a null per row. A wired list must match length."""
    if len(values) == 0:
        return [None] * length
    columns.append((label, values))
    _same_length(columns)
    return values


def compare_target_provided(
    program_name, targetGFA, providedGFA, target_count, provided_count
):
    """Align the inputs. Return JSON text and four delta lists.

    An empty programme or GFA wire returns (None, None, None, None, None).
    An empty count wire still returns GFA deltas, with both count outputs null.
    """
    names = _as_sequence(program_name)
    target_gfa = _as_sequence(targetGFA)
    provided_gfa = _as_sequence(providedGFA)
    required = (
        ("program_name", names),
        ("targetGFA", target_gfa),
        ("providedGFA", provided_gfa),
    )
    if any(len(rows) == 0 for _name, rows in required):
        return None, None, None, None, None

    row_count = _same_length(list(required))
    target_wired = len(_as_sequence(target_count)) > 0
    provided_wired = len(_as_sequence(provided_count)) > 0
    length_columns = list(required)
    target_counts = _align_optional(
        _as_sequence(target_count), row_count, "target_count", length_columns
    )
    provided_counts = _align_optional(
        _as_sequence(provided_count), row_count, "provided_count", length_columns
    )
    rows = []
    for index in range(row_count):
        rows.append(_program_row(
            _as_text(names[index], "program_name", index),
            _as_float(target_gfa[index], "targetGFA", index),
            _as_float(provided_gfa[index], "providedGFA", index),
            _as_count(target_counts[index], "target_count", index),
            _as_count(provided_counts[index], "provided_count", index),
        ))
    payload = _ordered((
        ("programs", rows),
        ("totals", _totals(rows)),
    ))
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    if target_wired and provided_wired:
        delta_count = [row["delta_count"] for row in rows]
        delta_percentage_count = [row["delta_percentage_count"] for row in rows]
    else:
        delta_count = None
        delta_percentage_count = None
    return (
        data,
        [row["delta_GFA"] for row in rows],
        [row["delta_percentage_GFA"] for row in rows],
        delta_count,
        delta_percentage_count,
    )


def _self_check_target_vs_provided():
    """Deltas, zero-target percent, list alignment, totals, and JSON keys."""
    empty = (None, None, None, None, None)
    assert compare_target_provided(None, None, None, None, None) == empty
    assert compare_target_provided([], [], [], [], []) == empty
    assert compare_target_provided(None, [1.0], [1.0], [1], [1]) == empty

    data, delta_gfa, delta_pct_gfa, delta_count, delta_pct_count = (
        compare_target_provided("Office", 1000.0, 1100.0, 10, 12)
    )
    assert delta_gfa == [100.0]
    assert delta_pct_gfa == [10.0]
    assert delta_count == [2]
    assert delta_pct_count == [20.0]
    payload = json.loads(data)
    assert payload["programs"][0]["program_name"] == "Office"
    assert payload["programs"][0]["delta_GFA"] == 100.0
    assert payload["totals"]["delta_GFA"] == 100.0
    assert payload["totals"]["target_count"] == 10
    assert list(payload["programs"][0].keys()) == list(_ROW_KEYS)

    data, delta_gfa, delta_pct_gfa, delta_count, delta_pct_count = (
        compare_target_provided(
            ["Residential", "Retail"],
            [100.0, 300.0],
            [150.0, 300.0],
            [10, 4],
            [8, 4],
        )
    )
    assert delta_gfa == [50.0, 0.0]
    assert delta_pct_gfa == [50.0, 0.0]
    assert delta_count == [-2, 0]
    assert delta_pct_count == [-20.0, 0.0]
    payload = json.loads(data)
    assert payload["totals"]["targetGFA"] == 400.0
    assert payload["totals"]["providedGFA"] == 450.0
    assert payload["totals"]["delta_GFA"] == 50.0
    assert payload["totals"]["delta_percentage_GFA"] == 12.5
    assert payload["totals"]["delta_count"] == -2
    assert payload["totals"]["target_count"] == 14

    data, delta_gfa, delta_pct_gfa, delta_count, delta_pct_count = (
        compare_target_provided(
            [u"\u4f4f\u5b85", "Retail"],
            [0.0, 100.0],
            [5.0, 100.0],
            [0, 3],
            [1.5, 3],
        )
    )
    assert delta_gfa == [5.0, 0.0]
    assert delta_pct_gfa == [None, 0.0]
    assert delta_count == [1.5, 0]
    assert delta_pct_count == [None, 0.0]
    payload = json.loads(data)
    assert payload["programs"][0]["program_name"] == u"\u4f4f\u5b85"
    assert payload["programs"][0]["delta_percentage_GFA"] is None
    assert payload["programs"][1]["provided_count"] == 3
    assert payload["totals"]["delta_percentage_GFA"] == 5.0
    assert payload["totals"]["delta_percentage_count"] == 50.0
    assert _delta_percentage(0.0, 0.0) is None

    class _NetList(object):
        def __init__(self, items):
            self._items = list(items)
            self.Count = len(self._items)

        def __getitem__(self, index):
            return self._items[index]

    _data, delta_gfa, _pct, delta_count, _pct_count = compare_target_provided(
        _NetList(["A"]),
        _NetList([200.0]),
        _NetList([150.0]),
        _NetList([8]),
        _NetList([8]),
    )
    assert delta_gfa == [-50.0]
    assert delta_count == [0]

    try:
        compare_target_provided(["A", "B"], [1.0], [1.0], [1], [1])
        raised = False
    except ValueError:
        raised = True
    assert raised

    try:
        compare_target_provided(["A"], ["tall"], [1.0], [1], [1])
        raised = False
    except ValueError:
        raised = True
    assert raised

    data, delta_gfa, delta_pct_gfa, delta_count, delta_pct_count = (
        compare_target_provided("Office", 1000.0, 1100.0, None, None)
    )
    assert delta_gfa == [100.0]
    assert delta_pct_gfa == [10.0]
    assert delta_count is None
    assert delta_pct_count is None
    payload = json.loads(data)
    assert payload["programs"][0]["delta_GFA"] == 100.0
    assert payload["programs"][0]["target_count"] is None
    assert payload["programs"][0]["provided_count"] is None
    assert payload["programs"][0]["delta_count"] is None
    assert payload["programs"][0]["delta_percentage_count"] is None
    assert payload["totals"]["delta_GFA"] == 100.0
    assert payload["totals"]["delta_percentage_GFA"] == 10.0
    assert payload["totals"]["target_count"] is None
    assert payload["totals"]["delta_count"] is None
    assert payload["totals"]["delta_percentage_count"] is None

    data, delta_gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        ["Residential", "Retail"],
        [100.0, 300.0],
        [150.0, 300.0],
        [],
        [],
    )
    assert delta_gfa == [50.0, 0.0]
    assert delta_count is None
    assert delta_pct_count is None

    data, delta_gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        "Office", 1000.0, 1100.0, 10, None
    )
    assert delta_gfa == [100.0]
    assert delta_count is None
    payload = json.loads(data)
    assert payload["programs"][0]["target_count"] == 10
    assert payload["programs"][0]["provided_count"] is None
    assert payload["programs"][0]["delta_count"] is None
    assert payload["totals"]["delta_GFA"] == 100.0
    assert payload["totals"]["target_count"] is None

    data, delta_gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        ["A", "B"],
        [100.0, 200.0],
        [150.0, 250.0],
        [10, None],
        [8, ""],
    )
    assert delta_gfa == [50.0, 50.0]
    assert delta_count == [-2, None]
    assert delta_pct_count == [-20.0, None]
    payload = json.loads(data)
    assert payload["programs"][1]["target_count"] is None
    assert payload["programs"][1]["provided_count"] is None
    assert payload["totals"]["targetGFA"] == 300.0
    assert payload["totals"]["target_count"] == 10
    assert payload["totals"]["provided_count"] == 8
    assert payload["totals"]["delta_count"] == -2
    assert payload["totals"]["delta_percentage_count"] == -20.0

    data, delta_gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        "Office", 1000.0, 1100.0, None, 12
    )
    assert delta_gfa == [100.0]
    assert delta_count is None
    assert delta_pct_count is None
    payload = json.loads(data)
    assert payload["programs"][0]["target_count"] is None
    assert payload["programs"][0]["provided_count"] == 12
    assert payload["programs"][0]["delta_count"] is None
    assert payload["programs"][0]["delta_percentage_count"] is None
    assert payload["totals"]["target_count"] is None
    assert payload["totals"]["provided_count"] == 12
    assert payload["totals"]["delta_count"] is None
    assert payload["totals"]["delta_percentage_count"] is None

    data, _gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        ["A", "B"],
        [100.0, 200.0],
        [110.0, 220.0],
        [None, None],
        [4, 6],
    )
    assert delta_count == [None, None]
    assert delta_pct_count == [None, None]
    payload = json.loads(data)
    assert payload["programs"][0]["provided_count"] == 4
    assert payload["programs"][1]["provided_count"] == 6
    assert payload["totals"]["target_count"] is None
    assert payload["totals"]["provided_count"] == 10
    assert payload["totals"]["delta_count"] is None
    assert payload["totals"]["delta_percentage_count"] is None

    data, _gfa, _pct, delta_count, delta_pct_count = compare_target_provided(
        ["A", "B"],
        [100.0, 200.0],
        [110.0, 220.0],
        [10, None],
        [8, 5],
    )
    assert delta_count == [-2, None]
    assert delta_pct_count == [-20.0, None]
    payload = json.loads(data)
    assert payload["totals"]["target_count"] == 10
    assert payload["totals"]["provided_count"] == 13
    assert payload["totals"]["delta_count"] is None
    assert payload["totals"]["delta_percentage_count"] is None

    try:
        compare_target_provided(["A", "B"], [1.0, 2.0], [1.0, 2.0], [1], [1, 2])
        raised = False
    except ValueError:
        raised = True
    assert raised


def _run_ghpython(program_name, targetGFA, providedGFA, target_count, provided_count):
    result = compare_target_provided(
        program_name, targetGFA, providedGFA, target_count, provided_count
    )
    if result[0] is None:
        print("Name inputs: {0}".format(_REQUIRED_INPUTS))
    return result


try:
    ghenv  # noqa: F821
    _IN_GHPYTHON = True
except NameError:
    _IN_GHPYTHON = False

if _IN_GHPYTHON:
    try:
        _program_name = program_name  # noqa: F821
        _target_gfa = targetGFA  # noqa: F821
        _provided_gfa = providedGFA  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_REQUIRED_INPUTS))
        data = None
        delta_GFA = None
        delta_percentage_GFA = None
        delta_count = None
        delta_percentage_count = None
    else:
        try:
            _target_count = target_count  # noqa: F821
        except NameError:
            _target_count = None
        try:
            _provided_count = provided_count  # noqa: F821
        except NameError:
            _provided_count = None
        (
            data,
            delta_GFA,
            delta_percentage_GFA,
            delta_count,
            delta_percentage_count,
        ) = _run_ghpython(
            _program_name,
            _target_gfa,
            _provided_gfa,
            _target_count,
            _provided_count,
        )
elif __name__ == "__main__":
    _self_check_target_vs_provided()
    print("self-check passed")
