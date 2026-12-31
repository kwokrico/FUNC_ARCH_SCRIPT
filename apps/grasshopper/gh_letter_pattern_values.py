# -*- coding: utf-8 -*-
"""Map a multiline letter pattern to numbers and sum them.

Rhino 7 Grasshopper Python Script (GhPython / IronPython 2.7). Paste this
file into a Python Script component. Does not write a .gh file.

Each non-empty line of data_pattern is one letter. data1 and data2 give
that letter a number. data3 is an optional third pair: leave both wires
empty to skip it, or set both. The same letter on two inputs is an error.
A pattern letter with no pair is an error. Matching is exact after
trimming spaces (C and c are different). Blank lines are skipped.

The total is the sum of the pattern, one addition per line. A letter that
is defined but never appears is not added. A letter that repeats is added
again each time.

Inputs (rename in the component; Type Hint / Access):
  data_pattern  str / List    - letters, one per line (or one item per line)
  data1_letter  str / Item    - first letter
  data1_value   float / Item  - number for data1_letter
  data2_letter  str / Item    - second letter
  data2_value   float / Item  - number for data2_letter
  data3_letter  str / Item    - third letter (optional)
  data3_value   float / Item  - number for data3_letter (optional)

Outputs (rename in the component):
  data_json                  - JSON text: letters, pattern, values, total
  data_pattern_value_list    - one number per pattern line, pattern order
  total                      - sum of data_pattern_value_list

Do not copy this file into the Rhino 7 Editor scripts folder.
"""
from __future__ import absolute_import, division, print_function

import json
import math

try:
    from collections import OrderedDict
except ImportError:
    OrderedDict = dict

try:
    import Rhino.Geometry  # noqa: F401
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False

_REQUIRED_INPUTS = (
    "data_pattern, data1_letter, data1_value, data2_letter, data2_value"
)
_MISSING = object()


def _text_types():
    try:
        return (str, unicode)  # IronPython / Python 2
    except NameError:
        return (str,)


def _is_text(value):
    if isinstance(value, _text_types()):
        return True
    return type(value).__name__ in ("str", "unicode", "String")


def _is_blank(value):
    """True when a wire is empty or the text is only whitespace."""
    if value is None or value == []:
        return True
    if _is_text(value) and value.strip() == "":
        return True
    return False


def _as_sequence(value):
    """One item, or a list of items. None and [] are an empty wire."""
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


def _ordered(pairs):
    data = OrderedDict()
    for key, value in pairs:
        data[key] = value
    return data


def _as_letter(value, label):
    """One trimmed letter token."""
    text = value if _is_text(value) else "{0}".format(value)
    lines = []
    for line in text.splitlines():
        token = line.strip()
        if token:
            lines.append(token)
    if len(lines) != 1:
        raise ValueError("{0} must be one letter, got {1}".format(label, text))
    return lines[0]


def _as_float(value, label):
    """Finite number. True and False are not numbers."""
    if isinstance(value, bool):
        raise ValueError("{0} must be a number".format(label))
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("{0} must be a number, got {1}".format(label, value))
    if math.isnan(number) or math.isinf(number):
        raise ValueError("{0} must be a finite number".format(label))
    return number


def _pattern_letters(data_pattern):
    """Non-empty lines, in order. Each list item may itself contain lines."""
    letters = []
    for item in _as_sequence(data_pattern):
        if _is_blank(item):
            continue
        text = item if _is_text(item) else "{0}".format(item)
        for line in text.splitlines():
            token = line.strip()
            if token:
                letters.append(token)
    return letters


def _read_pair(letter, value, label, required):
    """(letter, number), None when optional and unwired, or _MISSING."""
    letter_blank = _is_blank(letter)
    value_blank = _is_blank(value)
    if letter_blank and value_blank:
        if required:
            return _MISSING
        return None
    if letter_blank or value_blank:
        raise ValueError(
            "{0}_letter and {0}_value must both be set".format(label)
        )
    return (
        _as_letter(letter, "{0}_letter".format(label)),
        _as_float(value, "{0}_value".format(label)),
    )


def _add_pair(mapping, pair, label):
    token, number = pair
    if token in mapping:
        raise ValueError(
            "{0}_letter '{1}' is already used by another input".format(
                label, token
            )
        )
    mapping[token] = number


def letter_pattern_values(
    data_pattern,
    data1_letter,
    data1_value,
    data2_letter,
    data2_value,
    data3_letter,
    data3_value,
):
    """JSON text, value list, and total. Missing required inputs return Nones."""
    letters = _pattern_letters(data_pattern)
    pair1 = _read_pair(data1_letter, data1_value, "data1", True)
    pair2 = _read_pair(data2_letter, data2_value, "data2", True)
    pair3 = _read_pair(data3_letter, data3_value, "data3", False)
    if not letters or pair1 is _MISSING or pair2 is _MISSING:
        return None, None, None

    mapping = OrderedDict()
    _add_pair(mapping, pair1, "data1")
    _add_pair(mapping, pair2, "data2")
    if pair3 is not None:
        _add_pair(mapping, pair3, "data3")

    unknown = []
    rows = []
    values = []
    for token in letters:
        if token not in mapping:
            if token not in unknown:
                unknown.append(token)
            continue
        number = mapping[token]
        values.append(number)
        rows.append(_ordered((("letter", token), ("value", number))))
    if unknown:
        raise ValueError(
            "pattern letter has no value: {0}. Known letters: {1}".format(
                ", ".join(unknown),
                ", ".join(list(mapping.keys())),
            )
        )

    total = 0.0
    for number in values:
        total += number
    payload = _ordered((
        ("letters", mapping),
        ("pattern", rows),
        ("values", values),
        ("total", total),
    ))
    data_json = json.dumps(payload, ensure_ascii=False, indent=2)
    return data_json, values, total


def _self_check_letter_pattern_values():
    """Example C/T/R pattern, optional third pair, and input errors."""
    pattern = "C\nT\nR\nT\nT\nR\nT\nC"
    data_json, values, total = letter_pattern_values(
        pattern, "C", 2, "T", 20, "R", 16
    )
    assert values == [2.0, 20.0, 16.0, 20.0, 20.0, 16.0, 20.0, 2.0]
    assert total == 116.0
    payload = json.loads(data_json)
    assert list(payload.keys()) == ["letters", "pattern", "values", "total"]
    assert payload["letters"]["C"] == 2.0
    assert payload["letters"]["T"] == 20.0
    assert payload["letters"]["R"] == 16.0
    assert payload["pattern"][0] == {"letter": "C", "value": 2.0}
    assert payload["pattern"][2]["letter"] == "R"
    assert payload["values"] == values
    assert payload["total"] == 116.0

    data_json, values, total = letter_pattern_values(
        ["C", "T", "R", "T", "T", "R", "T", "C"],
        " C ",
        2,
        "T",
        20.0,
        "R",
        16,
    )
    assert values == [2.0, 20.0, 16.0, 20.0, 20.0, 16.0, 20.0, 2.0]
    assert total == 116.0

    data_json, values, total = letter_pattern_values(
        "C\r\n\r\nT\r\n",
        "C",
        2,
        "T",
        20,
        None,
        None,
    )
    assert values == [2.0, 20.0]
    assert total == 22.0
    payload = json.loads(data_json)
    assert list(payload["letters"].keys()) == ["C", "T"]

    data_json, values, total = letter_pattern_values(
        "C\nT",
        "C",
        0,
        "T",
        -5,
        "",
        [],
    )
    assert values == [0.0, -5.0]
    assert total == -5.0

    assert letter_pattern_values(
        None, None, None, None, None, None, None
    ) == (None, None, None)
    assert letter_pattern_values(
        "C\nT", None, None, "T", 1, None, None
    ) == (None, None, None)
    assert letter_pattern_values(
        "\n\n", "C", 2, "T", 20, None, None
    ) == (None, None, None)

    try:
        letter_pattern_values("C\nX\nT", "C", 2, "T", 20, None, None)
        raised = False
    except ValueError as exc:
        raised = "X" in "{0}".format(exc)
    assert raised

    try:
        letter_pattern_values("C", "C", 2, "C", 3, None, None)
        raised = False
    except ValueError as exc:
        raised = "already used" in "{0}".format(exc)
    assert raised

    try:
        letter_pattern_values("C\nT", "C", 1, "T", 2, "R", None)
        raised = False
    except ValueError as exc:
        raised = "data3_letter and data3_value" in "{0}".format(exc)
    assert raised

    try:
        letter_pattern_values("C\nT", "C", True, "T", 2, None, None)
        raised = False
    except ValueError:
        raised = True
    assert raised


def _run_ghpython(
    data_pattern,
    data1_letter,
    data1_value,
    data2_letter,
    data2_value,
    data3_letter,
    data3_value,
):
    result = letter_pattern_values(
        data_pattern,
        data1_letter,
        data1_value,
        data2_letter,
        data2_value,
        data3_letter,
        data3_value,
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
        _data_pattern = data_pattern  # noqa: F821
        _data1_letter = data1_letter  # noqa: F821
        _data1_value = data1_value  # noqa: F821
        _data2_letter = data2_letter  # noqa: F821
        _data2_value = data2_value  # noqa: F821
    except NameError:
        print("Name inputs: {0}".format(_REQUIRED_INPUTS))
        data_json = None
        data_pattern_value_list = None
        total = None
    else:
        try:
            _data3_letter = data3_letter  # noqa: F821
        except NameError:
            _data3_letter = None
        try:
            _data3_value = data3_value  # noqa: F821
        except NameError:
            _data3_value = None
        data_json, data_pattern_value_list, total = _run_ghpython(
            _data_pattern,
            _data1_letter,
            _data1_value,
            _data2_letter,
            _data2_value,
            _data3_letter,
            _data3_value,
        )
elif __name__ == "__main__":
    _self_check_letter_pattern_values()
    print("self-check passed")
