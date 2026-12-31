# Double-height shopfronts

**Date:** 2026-12-07
**Skill:** `/pyrhino_script`
**Host:** Rhino 7 Python Editor (IronPython 2.7). The user runs Rhino 8. Scripts still live in the Rhino 7 scripts folder.

## Intent

Two more shopfront scripts, beside the single-portal and double-portal tools, for a face that is two storeys tall.

One is a single show window that runs nearly the full height of the face, with BRAND just above its head. The other is an entrance: a double door in the middle, and a show window on each side. Each side window is two panes split by a band, with a smaller BRAND on that band and a larger BRAND on the solid wall above the door.

They exist so the same surface-in, layer-out workflow covers these two elevations. The current portal scripts stay as they are.

## Goals

- `srf_shopfront_full_height.py`: one full-height show window.
- `srf_shopfront_double_height.py`: center double door, two side windows.
- One vertical surface or polysurface, flat or curved. The input stays in the document.
- Same four layers and materials as the existing shopfront scripts.
- Pure-Python layout self-check runs under CPython. Geometry booleans stay inside Rhino.

## Non-goals

- Editing `srf_shopfront_single_portal.py` or `srf_shopfront_double_portal.py`.
- A shared module imported by the scripts. Each file stands alone.
- A second cladding colour for the header, mid band, or sill.
- Mall railing, display props, plants, side-wall letters, non-vertical faces.
- One script with a mode switch.

## Approaches

1. **Two new standalone scripts.** Copy the face, curve, door, and layer machinery from the double-portal script. New layout math only. Chosen. It matches the request for two more scripts, and the existing files cannot import each other.
2. **One script, two modes.** One prompt list would hide two different elevations. The user asked for two scripts.
3. **Extend the current portal scripts.** Those prompts were just reordered. A double-height mode would change tools that already work.

## Constraints

- IronPython 2.7. `from __future__ import absolute_import, division, print_function`. No f-strings. No Python 3 annotations.
- `HAS_RHINO` so `python path/to/script.py` runs `_self_check_*` without Rhino.
- Lengths are named `*_MM` and scaled with `rs.UnitScale(2, rs.UnitSystem())`.
- `Get*` returning `None` aborts. Do not delete the input.
- `rs.EnableRedraw(False)` inside `try` / `finally`.
- Face frame, largest standing face, curved path, arrow pick, door swing, and glass placement are copied from `srf_shopfront_double_portal.py`. Do not invent a second curve method.
- Repo file is the source of truth. After implementation, `python scripts/sync_rhino_scripts.py`.

## What both scripts share

Face coordinates: `u` runs left to right along the face, `v` runs up. `v = 0` is the bottom edge. The framed face is `u` in `[0, width]`, `v` in `[0, height]`.

Direction: a red arrow along the face normal. Click flips it. Enter accepts. Cancel aborts. Trim and signage extrude along the arrow. The wall extrudes the other way.

Wall thickness follows the existing `wall_depth`: glass push `<= 0` uses the 100 mm cladding; a push below the cladding still uses 100 mm; a larger push is the wall depth.

Glass street face is `glass_push` inward from the shopfront face (0 means on that face). Thickness is 12 mm, further inward. This is the double-portal rule, including the curved thicken from `-glass_push` to `-(glass_push + 12 mm)`.

Door leaves, when present, use that same street face, then swing 90° inward about the hinge stile. Hinge plates stay. Leaf, leaf glass, and handle swing. Stile, gap, handle, and hinge sizes stay the existing constants (`DOOR_LEAF_WIDTH_MM` 900, `DOOR_PAIR_GAP_MM` 10, `DOOR_STILE_MM` 45, `DOOR_OPEN_DEG` 90, handle 800 × 30 with 50 mm offset, hinge 70 mm with 18 mm offset).

Show-window trim is the existing four-sided frame: left, right, and head on the solid outside the opening; sill inside the opening, `trim_w` tall. The wall hole is the glass rectangle above that sill. Entrance trim is three-sided. The door hole is the full opening, down to `v = 0`. Side glass beside a pair has no frame of its own.

Signage uses `CreateTextOutlines`, regular style. Fallback: the named font, then Times New Roman, Georgia, Arial. `fit_uniform` scales down to the box and never scales up. Empty text skips every letter. A box with no positive room skips that sign and still builds the shopfront. `TEXT_MARGIN_MM` is 100. Cutters start 1 mm outside and run `wall_depth + 2 mm` inward.

Layers, same names so materials are shared:

| Layer | RGB | Notes |
|---|---|---|
| `Shopfront_Cladding` | 40, 40, 42 | Wall, including header, mid band, and sill |
| `Shopfront_Trim` | 25, 25, 25 | Orange frame in the drawings |
| `Shopfront_Glass` | 190, 220, 225 | Transparency 0.8 |
| `Shopfront_Signage` | 245, 245, 245 | Letters |

Fixed, not prompted: `GLASS_THICKNESS_MM` 12, `CLADDING_THICKNESS_MM` 100, `TEXT_MARGIN_MM` 100, `CUTTER_OVERLAP_MM` 1.

## Full-height window

File: `apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`

One opening. No door, no split, no pier, no header or mid band.

Prompt order:

1. Surface, then the face arrow.
2. Signage text, default `BRAND`.
3. Signage font, default `Times New Roman`.
4. Top gap, default 600 mm. 0 allowed.
5. Side offset, default 1000 mm. 0 allowed.
6. Bottom gap, default 300 mm. 0 allowed.
7. Signage extrusion depth, default 50 mm. Must be `> 0`.
8. Signage text height, default 200 mm. Must be `> 0`.
9. Glass push inward, default 0. 0 allowed.
10. Portal trim extrusion, default 100 mm. Must be `> 0`.
11. Portal trim width, default 50 mm. Must be `> 0`.

Opening: `(side, width - side, bottom_gap, height - top_gap)`. Abort when the width or height is not positive, or when `trim_rects(..., with_sill=True)` fails. A top gap smaller than the trim width clips the head off the face and the frame fails; print that the frame does not fit and abort.

BRAND sits on the head trim, centered on the opening. The head occupies `v` from `v1` to `v1 + trim_w`. The text box bottom is that head top. Its height is the requested text height, capped by the room left in the top gap after the head and the 100 mm margin at the top of the face. Its width is the opening width after the 100 mm margin on each side. The letters are not centered in a tall top gap.

## Double-height entrance

File: `apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`

Prompt order:

1. Surface, then the face arrow.
2. Signage text, default `BRAND`.
3. Signage font, default `Times New Roman`.
4. Split height, default 3000 mm. Must be `> 0`.
5. Top gap, default 600 mm. 0 allowed.
6. Side offset, default 1000 mm. 0 allowed.
7. Bottom gap, default 300 mm. 0 allowed.
8. Window width, default 1500 mm. Must be `> 0`.
9. Pier width, default 400 mm. 0 allowed.
10. Band height, default 400 mm. Must be `> 0`.
11. Signage extrusion depth, default 50 mm. Must be `> 0`.
12. Signage text height, default 400 mm. Must be `> 0`.
13. Glass push inward, default 0. 0 allowed.
14. Portal trim extrusion, default 100 mm. Must be `> 0`.
15. Portal trim width, default 50 mm. Must be `> 0`.

Widths, left to right:

`side | window | pier | door (what is left) | pier | window | side`

Both windows use the typed window width. Both piers use the typed pier width. The door opening is the remainder. Abort when that remainder is not positive.

Split height is measured from the bottom of the face. It is the top of the door opening and the underside of each mid band.

Each side window is a column from `u` of that window, `v` from `bottom_gap` to `height - top_gap`. Inside the column, bottom to top:

- Sill, height `band_h`, solid cladding.
- Lower glass opening, from the top of the sill up to `split_h`.
- Mid band, from `split_h` to `split_h + band_h`, solid cladding.
- Upper glass opening, from the top of the mid band up to `band_h` below the top of the column.
- Header, the top `band_h` of the column, solid cladding.

The header, mid band, and sill are uncut wall. They are not extra breps and not a second material. The grey bars in the sketch are those regions. Each glass opening gets the four-sided trim. Abort when the lower opening, the upper opening, or either frame has no positive size. That covers a split that falls inside the sill, a band that consumes the upper pane, and a top gap that leaves no column.

The door opening is `(door_u0, door_u1, 0, split_h)`. It cuts through the bottom gap to the floor. Three-sided trim. The head sits on the solid from `split_h` to `split_h + trim_w`, in line with the underside of the mid bands.

The center must hold a pair: width at least `2 * 900 + 10` mm. Narrower aborts with a message that the door opening is narrower than a pair. Do not drop to a single leaf. When the opening is wider, `door_layout(..., paired=True)` centers the pair and the leftovers wider than the gap are plain glass.

The smaller BRAND is centered in each mid band, same string, font, and extrusion as the large sign. The box is the band inset by `TEXT_MARGIN_MM` on all four sides. No room skips that sign.

The large BRAND is centered in the solid between the two windows beside the upper panes: `u` from the right edge of the left window to the left edge of the right window (both piers plus the door), `v` from the top of the mid band to the underside of the headers. Inset by the 100 mm margin. No room skips that sign.

## Self-check

One `_self_check_*` per file. Call it from `main` before `generate`. No pytest. No Rhino geometry.

Full-height, face 4000 × 9000, side 500, top 800, bottom 400, trim 50, text height 200:

- Opening `(500, 3500, 400, 8200)`.
- Head trim top at 8250.
- Text box `(u 600–3400, v 8250–8450)`. Center `(2000, 8350)`. Height is the requested 200 mm, not the 650 mm left in the gap.
- Side 2000 on a 4000 face, or top + bottom equal to the height, returns no opening.

Double-height, face 10000 × 8000, side 1000, window 1500, pier 400, top 600, bottom 300, split 3000, band 400, trim 50:

- Left window `u` 1000–2500. Right window `u` 7500–9000.
- Door `u` 2900–7100 (width 4200).
- Lower opening `v` 700–3000. Upper opening `v` 3400–7000.
- Mid band `v` 3000–3400 on each window only.
- Door head at `v` 3000. Pair centered. Two sidelights.
- A center remainder of 1800 mm returns no layout.
- Split 300 with bottom 300 and band 400 returns no lower opening.

## Left to the builder

- How much of the double-portal face, curve, thicken, and swing code is copied verbatim. Behavior matches that file, including the glass street face at `glass_push`.
- Wording of the abort prints, as long as each failed fit says which size failed.
- Letter extrusion along the arrow, including the curved Sporph path and the negative-offset flip already in the double-portal script.

## Files

- `apps/rhino/Scripts/py_facade/srf_shopfront_full_height.py`
- `apps/rhino/Scripts/py_facade/srf_shopfront_double_height.py`
- Synced copies under the `RHINO_SCRIPTS_PATH` from `.env`, today `D:\Users\rico.kwok\AppData\Roaming\McNeel\Rhinoceros\7.0\scripts\py_facade\`.
