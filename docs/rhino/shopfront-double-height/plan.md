# Double-Height Shopfront Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add two standalone Rhino scripts, a full-height show window and a double-height entrance with a center pair of doors.

**Architecture:** Each script is one IronPython 2.7 file. Layout math is pure and self-checked under CPython. The Rhino half is copied from `srf_shopfront_double_portal.py` and retargeted at that layout. The files do not import each other. The existing portal scripts are not edited.

**Tech Stack:** Rhino 7 Python Editor (IronPython 2.7), rhinoscriptsyntax, RhinoCommon. CPython runs only the self-check.

**Spec:** `docs/rhino/shopfront-double-height/design.md`

## Global Constraints

- IronPython 2.7. `from __future__ import absolute_import, division, print_function`. No f-strings. No Python 3 annotations.
- `HAS_RHINO` so `python path/to/script.py` runs the self-check without Rhino.
- Lengths are named `*_MM` and scaled with `rs.UnitScale(2, rs.UnitSystem())`.
- `Get*` returning `None` aborts. Do not delete the input.
- `rs.EnableRedraw(False)` inside `try` / `finally`.
- Face frame, largest standing face, curved path, arrow pick, and glass placement are copied from `srf_shopfront_double_portal.py`.
- Glass street face is `glass_push` inward from the shopfront face. Thickness 12 mm goes further inward. Flat: base at `inward * street`, vector `inward * glass_th`. Curved: `_thicken(face, -street, -back, ...)`.
- Door leaves use that same street face, then swing 90° inward. Hinge plates stay.
- Header, mid band, and sill are uncut cladding. No second material.
- `fit_uniform` scales down and never scales up. Empty text, or a box with no positive room, skips that sign and still builds the wall.
- Repo file is the source of truth. Sync with `python scripts/sync_rhino_scripts.py`.

## Review Focus

- Glass push 0 must put the street face on the shopfront. The old recess `depth - 12` is wrong. Pinned by `glass_span` in Tasks 1 and 3, and by the item placement in Tasks 2 and 4.
- A top gap shorter than the trim width must fail the full-height frame. `trim_rects` alone keeps a partly clipped head. Pinned in Task 1.
- A positive door remainder narrower than `2 * 900 + 10` must report a pair failure, not a single leaf. Pinned in Task 3.
- Bottom gap 0 keeps the door cut at `v = 0` while the lower pane starts at the top of the sill band. Pinned in Task 3.
- A mid band too thin for the 100 mm margin skips that sign and still returns the openings. Pinned in Task 3.

## File Structure

- Create: `apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py` — one opening, four-sided trim, one sign on the head.
- Create: `apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py` — two window columns, center door, three signs.
- Do not modify `srf_shopfront_single_portal.py` or `srf_shopfront_double_portal.py`.
- Copy source for the Rhino half: `apps/rhino/Scripts/py_facade/srf_shopfront_double_portal.py`.

---

### Task 1: Full-height layout

**Files:**
- Create: `apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`
- Test: the `_self_check_full_height` in that file

**Interfaces:**
- Consumes: nothing
- Produces:
  - `wall_depth(cladding, glass_push)` → thickness, or `None` if `cladding <= 0`. Push `<= 0` or push `< cladding` returns `cladding`. A larger push returns the push.
  - `glass_span(glass_push, glass_th)` → `(street, back)` with `back = street + glass_th`, or `None` if `glass_push < 0` or `glass_th <= 0`. `street` is `glass_push`.
  - `fit_uniform(nat_w, nat_h, max_w, max_h)` → a scale `<= 1`, or `None` if any input is `<= 0`. Copy from the double-portal script. Never scales up.
  - `full_height_opening(width, height, side, top, bottom)` → `(u0, u1, v0, v1)` or `None`.
  - `trim_rects(u0, u1, v0, v1, trim_w, face_u0, face_u1, face_v1, with_sill)` → list of bars, or `None`. Copy from the double-portal script.
  - `window_glass_rect(u0, u1, v0, v1, trim_w)` → `(u0, u1, v0 + trim_w, v1)` or `None`. Copy from the double-portal script.
  - `text_box_above_head(u0, u1, v1, face_height, trim_w, margin, text_h)` → `(box_u0, box_u1, box_v0, box_v1)` or `None`.
  - `full_height_frame(width, height, side, top, bottom, trim_w)` → `(opening, bars, glass)` or `None`.

- [ ] **Step 1: Write the failing self-check**

Create the file with the future import, `import math`, the `HAS_RHINO` guard, `_self_check_full_height`, and `main`. The check calls the functions above. No function bodies yet.

```python
def _self_check_full_height():
    def almost(a, b):
        return abs(a - b) < 1e-6

    assert wall_depth(100.0, 0.0) == 100.0
    assert wall_depth(100.0, 50.0) == 100.0
    assert wall_depth(100.0, 1500.0) == 1500.0
    assert glass_span(0.0, 12.0) == (0.0, 12.0)
    assert glass_span(1500.0, 12.0) == (1500.0, 1512.0)
    assert glass_span(-1.0, 12.0) is None
    assert almost(fit_uniform(100.0, 50.0, 80.0, 80.0), 0.8)
    assert almost(fit_uniform(10.0, 10.0, 80.0, 80.0), 1.0)

    opening = full_height_opening(4000.0, 9000.0, 500.0, 800.0, 400.0)
    assert opening == (500.0, 3500.0, 400.0, 8200.0)
    assert full_height_opening(4000.0, 9000.0, 2000.0, 800.0, 400.0) is None
    assert full_height_opening(4000.0, 9000.0, 500.0, 4500.0, 4500.0) is None

    framed = full_height_frame(4000.0, 9000.0, 500.0, 800.0, 400.0, 50.0)
    assert framed[0] == opening
    assert framed[1][2] == (450.0, 3550.0, 8200.0, 8250.0)
    assert framed[2] == (500.0, 3500.0, 450.0, 8200.0)
    assert full_height_frame(4000.0, 9000.0, 500.0, 40.0, 400.0, 50.0) is None

    box = text_box_above_head(500.0, 3500.0, 8200.0, 9000.0, 50.0, 100.0, 200.0)
    assert box == (600.0, 3400.0, 8250.0, 8450.0)
    tall = text_box_above_head(500.0, 3500.0, 8200.0, 9000.0, 50.0, 100.0, 900.0)
    assert tall == (600.0, 3400.0, 8250.0, 8900.0)


def main():
    _self_check_full_height()
    print("self-check passed")
    if HAS_RHINO:
        generate()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the check and confirm it fails**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`

Expected: `NameError` for `wall_depth`.

- [ ] **Step 3: Implement the layout functions**

`full_height_opening` returns `(side, width - side, bottom, height - top)` when both spans are positive and every input except a zero side, top, or bottom is positive. Otherwise `None`.

`text_box_above_head` sets the box bottom at `v1 + trim_w`. Height is `min(text_h, face_height - box_bottom - margin)`. Width is the opening width minus `margin` on each side. `None` when the width or height is not positive.

`full_height_frame` returns `None` when the opening is `None` or when `top < trim_w`. A partly clipped head still has area, so `trim_rects` alone is not the test. Otherwise it returns the opening, `trim_rects(..., 0.0, width, height, True)`, and `window_glass_rect`, keeping bar order left, right, head, sill. `None` if either of those is `None`.

Copy `wall_depth`, `trim_rects`, `window_glass_rect`, and `fit_uniform` from the double-portal script.

- [ ] **Step 4: Run the check and confirm it passes**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`

Expected: `self-check passed`

- [ ] **Step 5: Commit**

```powershell
git add apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py
git commit -m "feat: add full-height shopfront layout"
```

---

### Task 2: Full-height Rhino build

**Files:**
- Modify: `apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`
- Test: the same self-check, then a Rhino run by the user

**Interfaces:**
- Consumes: Task 1 functions. `glass_span` street and back are the only glass depths.
- Produces: `generate()` prompting in the spec order and building one window. No door, pier, split, or band prompts.

- [ ] **Step 1: Extend the self-check with the prompt defaults**

Inside `_self_check_full_height`, after the existing asserts, the defaults that `generate` will use:

```python
    assert TOP_GAP_MM == 600.0
    assert SIDE_OFFSET_MM == 1000.0
    assert BOTTOM_GAP_MM == 300.0
    assert TEXT_DEPTH_MM == 50.0
    assert TEXT_HEIGHT_MM == 200.0
    assert GLASS_PUSH_MM == 0.0
    assert TRIM_DEPTH_MM == 100.0
    assert TRIM_WIDTH_MM == 50.0
    assert SIGNAGE_TEXT == "BRAND"
    assert SIGNAGE_FONT == "Times New Roman"
```

Put those names at module level, next to `TEXT_MARGIN_MM = 100.0`, `CLADDING_THICKNESS_MM = 100.0`, `GLASS_THICKNESS_MM = 12.0`, `CUTTER_OVERLAP_MM = 1.0`.

- [ ] **Step 2: Run the check and confirm it fails**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`

Expected: `NameError` for `TOP_GAP_MM`.

- [ ] **Step 3: Copy the Rhino engine and write `generate`**

Copy from the double-portal script, unchanged: layer setup (`Shopfront_Cladding` 40,40,42; `Shopfront_Trim` 25,25,25; `Shopfront_Glass` 190,220,225 transparency 0.8; `Shopfront_Signage` 245,245,245), face picking, the arrow, flat extrusion, curved map, `_thicken`, boolean cut, and letter extrusion (`add_text_solid`, `_flow_text`).

Do not copy portal rectangles, mirror, pier text boxes, or door solids.

`generate` prompts, aborting on `None`:

1. `rs.GetObject` surface or polysurface, then `_pick_face_direction`.
2. Signage text, then font.
3. Top gap, 0 allowed. Side offset, 0 allowed. Bottom gap, 0 allowed.
4. Signage extrusion depth, text height. Both `> 0`.
5. Glass push, 0 allowed. Trim extrusion and trim width, both `> 0`.

`_build_flat` and `_build_curved` call `full_height_frame`. `None` prints `Opening does not fit` when `full_height_opening` is `None`, otherwise `Portal frame does not fit`, then returns.

The wall is the whole face, depth `wall_depth(CLADDING_THICKNESS_MM * unit_scale, glass_push)`, cut by the glass rect. Cutters start 1 mm outside and run `depth + 2 mm` inward. Trim bars extrude outward by the trim depth. Glass uses `glass_span`: street face at `street`, back at `back`. The sign uses `text_box_above_head`; `None` or a blank string skips the letters.

- [ ] **Step 4: Run the check and confirm it passes**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`

Expected: `self-check passed`

- [ ] **Step 5: Commit**

```powershell
git add apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py
git commit -m "feat: build the full-height shopfront in Rhino"
```

---

### Task 3: Double-height layout

**Files:**
- Create: `apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`
- Test: `_self_check_double_height` in that file

**Interfaces:**
- Consumes: nothing imported from Task 1. Copy `wall_depth`, `fit_uniform`, `trim_rects`, `window_glass_rect`, `door_layout`, and `leaf_hinge` from the double-portal script. Copy `glass_span` from the full-height script. Copy the door-leaf helpers only in Task 4.
- Produces:
  - `double_height_layout(width, height, side, window, pier, top, bottom, split, band, leaf_w, gap, margin)` → dict or `None`.
  - `double_height_problem(...)` → `None`, `"pair"`, or `"fit"`. Same arguments.

Dict keys when the layout fits:

- `left_u`, `right_u`: `(u0, u1)`
- `door`: `(u0, u1, 0.0, split)`
- `lowers`, `uppers`, `mids`: two rects each, left then right, `(u0, u1, v0, v1)`
- `large_box`: inset rect or `None`
- `mid_boxes`: two values, each an inset rect or `None`

A positive door remainder narrower than `2 * leaf_w + gap` is `"pair"` even if a pane also fails. Door width `<= 0` and every other miss is `"fit"`. `"pair"` and `"fit"` both make `double_height_layout` return `None`.

- [ ] **Step 1: Write the failing self-check**

Same file header and `main` shape as Task 1, calling `_self_check_double_height` and printing `self-check passed`.

```python
def _self_check_double_height():
    assert glass_span(0.0, 12.0) == (0.0, 12.0)
    assert wall_depth(100.0, 0.0) == 100.0
    args = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*args) is None
    laid = double_height_layout(*args)
    assert laid["left_u"] == (1000.0, 2500.0)
    assert laid["right_u"] == (7500.0, 9000.0)
    assert laid["door"] == (2900.0, 7100.0, 0.0, 3000.0)
    assert laid["lowers"][0] == (1000.0, 2500.0, 700.0, 3000.0)
    assert laid["uppers"][0] == (1000.0, 2500.0, 3400.0, 7000.0)
    assert laid["mids"][0] == (1000.0, 2500.0, 3000.0, 3400.0)
    assert laid["mids"][1][0] == 7500.0
    assert laid["large_box"] == (2600.0, 7400.0, 3500.0, 6900.0)
    assert laid["mid_boxes"][0] == (1100.0, 2400.0, 3100.0, 3300.0)
    leaves, sides = door_layout(2900.0, 7100.0, 0.0, 3000.0, 900.0, 10.0, True)
    assert leaves[0] == (4095.0, 4995.0, 0.0, 3000.0)
    assert leaves[1] == (5005.0, 5905.0, 0.0, 3000.0)
    assert sides[0][0] == 2900.0 and sides[1][1] == 7100.0
    assert leaf_hinge(4095.0, 4995.0, True) == (4095.0, 1.0)
    assert leaf_hinge(5005.0, 5905.0, False) == (5905.0, -1.0)

    narrow = (10000.0, 8000.0, 1000.0, 2700.0, 400.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*narrow) == "pair"
    assert double_height_layout(*narrow) is None
    low = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 300.0, 400.0, 900.0, 10.0, 100.0)
    assert double_height_problem(*low) == "fit"

    floor = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 0.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    on_floor = double_height_layout(*floor)
    assert on_floor["door"][2] == 0.0
    assert on_floor["lowers"][0][2] == 400.0

    thin = (10000.0, 8000.0, 1000.0, 1500.0, 400.0, 600.0, 300.0, 3000.0, 150.0, 900.0, 10.0, 100.0)
    band = double_height_layout(*thin)
    assert band is not None
    assert band["mid_boxes"] == [None, None]
    assert band["lowers"][0][2] == 450.0

    touch = (10000.0, 8000.0, 1000.0, 1500.0, 0.0, 600.0, 300.0, 3000.0, 400.0, 900.0, 10.0, 100.0)
    pier0 = double_height_layout(*touch)
    assert pier0["door"] == (2500.0, 7500.0, 0.0, 3000.0)
```

- [ ] **Step 2: Run the check and confirm it fails**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`

Expected: `NameError` for `glass_span`.

- [ ] **Step 3: Implement the column layout**

Widths, left to right: `side`, `window`, `pier`, door remainder, `pier`, `window`, `side`.

Column runs from `bottom` to `height - top`. Inside it, bottom to top: sill `band`, lower opening until `split`, mid band `band`, upper opening until `band` below the column top, header `band`. Lower and upper rects are the glass openings before the thin trim.

`large_box` is `u` from the right edge of the left window to the left edge of the right window, `v` from the top of the mid band to the underside of the headers, inset by `margin`. Each `mid_boxes` entry is that window's mid band inset by `margin`. An inset with no positive width or height is `None`. The layout still returns.

Copy `door_layout` and `leaf_hinge` unchanged. `door_layout` may still describe a single leaf; `double_height_problem` does not use that path.

- [ ] **Step 4: Run the check and confirm it passes**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`

Expected: `self-check passed`

- [ ] **Step 5: Commit**

```powershell
git add apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py
git commit -m "feat: add double-height shopfront layout"
```

---

### Task 4: Double-height Rhino build

**Files:**
- Modify: `apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`
- Test: the same self-check

**Interfaces:**
- Consumes: Task 3 layout. `double_height_problem` chooses the abort print. Door street face is `glass_span(...)[0]`, not `depth - door_th`.
- Produces: `generate()` in the spec's entrance prompt order.

- [ ] **Step 1: Extend the self-check with the entrance defaults**

```python
    assert SPLIT_HEIGHT_MM == 3000.0
    assert TOP_GAP_MM == 600.0
    assert SIDE_OFFSET_MM == 1000.0
    assert BOTTOM_GAP_MM == 300.0
    assert WINDOW_WIDTH_MM == 1500.0
    assert PIER_MM == 400.0
    assert BAND_HEIGHT_MM == 400.0
    assert TEXT_DEPTH_MM == 50.0
    assert TEXT_HEIGHT_MM == 400.0
    assert GLASS_PUSH_MM == 0.0
    assert TRIM_DEPTH_MM == 100.0
    assert TRIM_WIDTH_MM == 50.0
    assert DOOR_LEAF_WIDTH_MM == 900.0
    assert DOOR_PAIR_GAP_MM == 10.0
    assert DOOR_STILE_MM == 45.0
    assert DOOR_OPEN_DEG == 90.0
    assert TEXT_MARGIN_MM == 100.0
    assert CLADDING_THICKNESS_MM == 100.0
    assert GLASS_THICKNESS_MM == 12.0
    assert CUTTER_OVERLAP_MM == 1.0
    assert HANDLE_LENGTH_MM == 800.0
    assert HANDLE_WIDTH_MM == 30.0
    assert HANDLE_OFFSET_MM == 50.0
    assert HINGE_SIZE_MM == 70.0
    assert HINGE_OFFSET_MM == 18.0
    assert SIGNAGE_TEXT == "BRAND"
    assert SIGNAGE_FONT == "Times New Roman"
```

- [ ] **Step 2: Run the check and confirm it fails**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`

Expected: `NameError` for `SPLIT_HEIGHT_MM`.

- [ ] **Step 3: Copy the Rhino engine and write the entrance build**

Copy the same face, curve, layer, thicken, cut, text, and door-solid helpers used by the double-portal script (`opening_solids`, leaf frames, handles, hinges, swing).

Change the copied flat and curved item placement. For `leaf`, `leaf_glass`, `handle`, `hinge`, and the hinge pivot, the street face is `glass_push` (`glass_span` street). The leaf extends inward by the door thickness from that face. Leaf glass is centered in that slab. Handle and hinge plates project outward from that face. Glass panes and sidelights stay on `glass_span`. Trim still extrudes outward from the face.

`generate` prompts:

1. Surface, then the face arrow.
2. Signage text, then font.
3. Split height, `> 0`.
4. Top gap, side offset, bottom gap. 0 allowed.
5. Window width, `> 0`. Pier width, 0 allowed.
6. Band height, `> 0`.
7. Signage extrusion depth and text height, both `> 0`.
8. Glass push, 0 allowed. Trim extrusion and trim width, both `> 0`.

`_build` calls `double_height_problem` in millimetres converted to document units. `"pair"` prints `Door opening is narrower than a pair` and returns. `"fit"` prints `Shopfront does not fit` and returns.

Wall: whole face, cut by `window_glass_rect` of each lower and upper opening, and by the full door rect `(door_u0, door_u1, 0, split)`. Cutters start `CUTTER_OVERLAP_MM` outside and run `depth + 2 mm` inward, same as the full-height script. Each glass opening uses `opening_solids(..., "window", ...)`. The door uses `opening_solids(..., "entrance", ..., paired=True)`. Pass `TEXT_MARGIN_MM * unit_scale` as the layout margin. Signs: `large_box` and each `mid_boxes` entry that is not `None`, same string, font, and depth. A missing box skips that sign.

- [ ] **Step 4: Run the check and confirm it passes**

Run: `python apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`

Expected: `self-check passed`

- [ ] **Step 5: Commit**

```powershell
git add apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py
git commit -m "feat: build the double-height shopfront in Rhino"
```

---

### Task 5: Sync the scripts

**Files:**
- Modify: none in the repo. The sync copies both new files into the Rhino 7 scripts folder.

**Interfaces:**
- Consumes: the two finished scripts.
- Produces: matching copies under `RHINO_SCRIPTS_PATH`.

- [ ] **Step 1: Run both self-checks and the sync**

```powershell
python apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py
python apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py
python scripts/sync_rhino_scripts.py
```

Expected: both print `self-check passed`. The sync report lists dest `D:\Users\rico.kwok\AppData\Roaming\McNeel\Rhinoceros\7.0\scripts` (or the `.env` override) and shows both new files under copied or replaced. It does not list the existing portal scripts as replaced unless their bytes changed. They must not change.

- [ ] **Step 2: Commit only if the sync helper itself changed**

The new scripts are already committed in Tasks 1–4. Do not make an empty commit. Do not commit `.env`.
