# Adam Arch examples to Grasshopper scripts

Source: [The Adam AutoCAD Dynamic Block Library 2027](https://www.adamarch.com/autocad/) and the public catalog preview PDF.

This note records what the public page shows, and how those examples are rebuilt as original Rhino 7 Grasshopper Python generators. It does not copy The Adam drawings, SVG paths, or DWG blocks. Dimensions are typical architectural sizes taken from the published demo readouts. Named defaults are millimetres and scale to the Rhino document units.

## What the page is

The Adam library is a coming-soon 2D DWG product in centimetres: 4,962 models, 25 categories, 19,464 blocks. The public page is not the full catalog. It shows:

- 12 interactive demos (resize, flip, rotate, switch views)
- 6 sample furniture and lighting drawings (Front / Top / Left)
- A free 20-model DWG sample (download only; not used here)

## Build contract

Each example is one paste-ready GhPython file under `apps/grasshopper/`.

- Rhino 7 GhPython / IronPython 2.7
- Outputs only; no bake; no `.gh` file
- Empty float wires (`0`) use the named millimetre defaults, scaled to the Rhino document units
- Wired lengths stay in document units
- Each script returns 3D solids plus plan, front, and side drafting curves
- Shared placement inputs: `origin`, `rotation`, `flip`
- Original simplified geometry, not traced linework

Paste a file into Maths > Script > Python Script. After pasting, the last line must be `print("self-check passed")`.

## Interactive demos (12)

| Example | File | Default size (mm) | Main inputs | Derived outputs |
| --- | --- | --- | --- | --- |
| Round meeting table | `gh_round_meeting_table.py` | radius 1500 | radius, chair_count, include_chairs, origin, rotation, flip | chairs, diameter |
| Corner booth | `gh_corner_booth.py` | table width 1450 | table_width, chair_count, origin, rotation, flip | chairs |
| Timber window | `gh_timber_window.py` | 2500 x 1500 | width, height, wall_thickness, origin, rotation, flip | pane_cols |
| Two-flight escalator | `gh_two_flight_escalator.py` | rise per flight 4600, 30 deg | rise_per_flight, inclination, origin, rotation, flip | total_rise, overall_length |
| Return staircase | `gh_return_staircase.py` | 8 treads, landing 1200, rise 170, tread 290 | treads_per_flight, landing_depth, rise, tread, width, origin, rotation, flip | floor_to_floor, overall_length |
| Electric fastback | `gh_electric_fastback.py` | 4850 x 1880 x 1480 | origin, rotation, flip | length, width, height |
| Twin palms | `gh_twin_palms.py` | height 6450 | height, origin, rotation, flip | crown_width, crown_depth |
| Quadrant shower | `gh_quadrant_shower.py` | 1000 x 800 x 1950 | width, depth, height, origin, rotation, flip | none extra |
| Landing ramp | `gh_landing_ramp.py` | run 6000, rise 400, width 1840, landing 1600 | run, rise, width, landing, origin, rotation, flip | deck_length, slope_percent |
| Walking horse | `gh_walking_horse.py` | height 2040 | height, origin, rotation, flip | length, width |
| Female cyclist | `gh_female_cyclist.py` | height 1620 | height, origin, rotation, flip | length, width |
| Baby grand piano | `gh_baby_grand_piano.py` | 1460 x 1980 x 1626 | open_lid, include_bench, player_space, origin, rotation, flip | none extra |

### Demo behaviours to keep

- Round table: chair count follows radius when `chair_count` is empty. Pairing: 400 mm / 2, 500 / 4, 600 / 5, 800 / 6, 1000 / 8, 1200 / 10, 1500 / 12, 1700 / 14, 1900 / 16.
- Corner booth: 1 to 4 chairs; flip mirrors the L corner.
- Timber window: pane columns scale with width; two casements swing out in plan.
- Escalator: two flights at the given inclination; overall length is one flight run plus two landings so the default readout stays near 13850 mm.
- Return stair: floor-to-floor is `(2 * treads_per_flight + 2) * rise` so 8 treads and 170 mm rise give 3060 mm. Overall length is `treads_per_flight * tread + landing_depth`.
- Ramp: slope percent is `rise / run * 100`. Deck length is `run + landing`.
- Twin palms, horse, cyclist: proportional scale from the height input.
- Piano: lid, bench, and player-space toggles.

## Sample drawings (6)

These six are static multi-view drawings on the page. They are rebuilt as the same class of parametric generator.

| Example | File | Default size (mm) | Main inputs |
| --- | --- | --- | --- |
| Three-seat sofa | `gh_three_seat_sofa.py` | 2100 x 900 x 800 | width, depth, height, origin, rotation, flip |
| Double bed | `gh_double_bed.py` | 1600 x 2000 x 550 | width, length, height, origin, rotation, flip |
| Double vanity | `gh_double_vanity.py` | 1400 x 500 x 850 | width, depth, height, origin, rotation, flip |
| Corner desk | `gh_corner_desk.py` | 1600 x 800 x 750 | width, depth, height, corner, origin, rotation, flip |
| Ergonomic chair | `gh_ergonomic_chair.py` | seat height 450 | seat_height, origin, rotation, flip |
| Globe pendant | `gh_globe_pendant.py` | drop 800, globe radius 120, spacing 400 | drop, globe_radius, spacing, origin, rotation, flip |

The sample row labels the last furniture piece "Corner desk", but the drawing is a rectangular pedestal desk with two drawer banks. The script keeps that rectangular desk as the default and adds a `corner` toggle for an L return.

## Implementation order

1. Architecture and fit-out: table, booth, window, escalator, stair, shower, ramp.
2. Furniture and lighting: sofa, bed, vanity, desk, chair, pendant.
3. Context objects with simplified geometry: palms, car, horse, cyclist, piano.

## Verification

Run `python path/to/gh_<name>.py` on every file. Each run must print `self-check passed`.

Self-check covers the pure math only:

- chair-count pairing
- stair floor-to-floor and overall length
- ramp slope and deck length
- escalator run and overall length
- proportional scale for palms, horse, and cyclist
- empty-wire millimetre defaults

CPython self-check does not prove IronPython compile or Rhino geometry. Paste-test in Grasshopper is a separate step.

## Out of scope

- The 4,962-model catalog and the 25 PDF categories
- Importing or tracing the sample DWG or website SVGs
- AutoCAD dynamic-block authoring
- Baking into a Rhino file
- Running `sync_rhino_scripts.py`
