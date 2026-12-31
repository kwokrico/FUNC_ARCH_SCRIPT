# Spec: one parametric family per named catalog type

Source idea list: [The Adam AutoCAD Dynamic Block Library 2027](https://www.adamarch.com/autocad/) and the public catalog preview PDF. The names below are a build inventory only. This spec does not copy Adam drawings, SVG paths, DWG blocks, or numbered style IDs.

Related note: [../grasshopper/adamarch-build-plan.md](../grasshopper/adamarch-build-plan.md) covers the 18 public demo and sample Grasshopper generators. Those files stay as behaviour references. This spec is the Rhino 7 Python Editor family-per-type build.

Named defaults are millimetres. Scripts scale those defaults to the Rhino document units, so a metre file still builds at the right size.

## 1. Purpose and non-goals

Build one original Rhino 7 Python Editor generator for each named catalog family. The generator is adaptive: size, count, type, and placement change the 3D geometry. Numbered models under a family heading are style variants of the same idea and are not separate scripts.

Goals:

- One Rhino Python Editor file per named catalog family.
- Uniquely named items under a family become a `type` (or pose / layout) prompt.
- Shared millimetre contract, placement prompts, and 3D solids. Plan curves may be added on a drafting layer.
- Original simplified geometry that can be used in Rhino without the Adam library.

Non-goals:

- Copying, tracing, importing, or measuring Adam drawings, SVG paths, or DWG blocks.
- One script per numbered catalog ID, and any attempt to reproduce 4,962 models.
- AutoCAD dynamic-block authoring.
- Writing a `.gh` file, or pasting family scripts into Grasshopper.
- Creating every remaining family in one pass. Architecture groups 01–07 are the first implementation batch. Later groups stay specified here.

## 2. Family rule

A named catalog family is a PDF heading such as Sofas, Kitchen sinks, or Door systems.

| Catalog layer | What it is | Build action |
| --- | --- | --- |
| Category | One of the 25 catalog groups (Doors, Living room, ...) | Folder-level grouping in this spec only |
| Named family heading | Sofas, Timber windows, Door systems, People | One Rhino Python Editor file |
| Named item | Pocket Pair, Walking man, Espresso Machine, P01 Perpendicular | `type` value on that family |
| Numbered ID | `001`, `G12`, `A07` | Ignore. Style variant of the family |

A category or heading that has only numbered IDs and no named subtypes (Railings `001–030`, Sofas `001–100`) is still one family. Size, count, and a small set of layout prompts replace the missing type list.

A heading that is only a view mode of the same objects (Stairs "Plan and elevations") is not a second family. The 3D model is the family output.

### Type prompt

When a family has named subtypes:

- Prompt name: `type`
- Control: `rs.GetString` with the allowed list
- Empty, cancel-is-abort; an empty default string uses the family default type
- Matching is case-insensitive; spaces and hyphens become underscores (`Pocket Pair` = `pocket_pair`)
- Unknown type uses the default and prints the allowed values
- An integer index is also accepted: `1` is the first listed type

Families with no named subtypes omit `type`.

## 3. Shared build contract

Each family is one file under `apps/rhino/Scripts/`.

Follow [`.cursor/skills/pyrhino_script/SKILL.md`](../../.cursor/skills/pyrhino_script/SKILL.md). House style lives in:

- `py_facade/srf_curtain_wall.py`
- `py_facade/srf_louvre.py`
- `py_facade/srf_planar_panel_grid.py`
- `py_building_elements/crv_glass_balustrade.py`

Architecture families in groups 01–07 live in `py_building_elements/` with these prefixes:

- `door_*`
- `window_*`
- `stair_*`
- `ramp_*`
- `escalator_*`
- `elevator_*`
- `railing_*`

Later batches use:

- Interiors furniture and built-ins: `py_furniture/` with the `furniture_` prefix
- Lighting, landscape, vehicles, people, animals, and outdoor pieces: `py_massing/`
- Sheet elements: `py_building_elements/` with the `sheet_` prefix

Host and run rules:

- Rhino 7 Python Editor / IronPython 2.7
- RunScript the filename in Rhino 7
- Named layers; `rs.EnableRedraw(False)` while building
- Do not delete user input
- After writing or updating a script, run `python scripts/sync_rhino_scripts.py`
- `python path/to/script.py` must print `self-check passed`

Language and units:

- `from __future__ import absolute_import, division, print_function`
- No f-strings, no type annotations
- Lengths live in named `*_MM` constants
- Prompt defaults are scaled with `rs.UnitScale(2, rs.UnitSystem())`
- If the document is metres, millimetre defaults convert automatically
- Typed lengths stay in document units
- Abort if any `Get*` call returns `None`

### Shared prompts

Every 3D family uses this placement tail:

| Prompt | Control | Default |
| --- | --- | --- |
| insertion point | `rs.GetPoint` | none; abort on cancel |
| `rotation` | `rs.GetReal` | 0 degrees in plan |
| `flip` | `rs.GetString` Yes/No | No; mirrors the family about its local X axis |

Family-specific size prompts come first. `type` comes first when the family has named subtypes.

Optional Yes/No toggles default to No unless the family note says otherwise.

### Shared outputs

Each family adds 3D solids to named layers. Plan curves may be added on a drafting layer. Extra readouts such as `floor_to_floor`, `count`, and `slope_percent` are printed to the command line.

Sheet-element families are the exception: they add 2D drawing curves only. See section 7.

### Insertion

- Doors and windows sit on the wall centreline. The insertion point is the wall-centreline left end of the opening. Width runs along local +X. Wall thickness is centred on local Y = 0.
- Stairs, ramps, escalators, elevators, and railings insert at the start of the run.
- Furniture and freestanding pieces insert at the front-left floor corner.

### Geometry

Geometry is original simplified massing: boxes, cylinders, simple sweeps, and block figures. It is not traced linework. People, animals, vehicles, plants, clothing, and small props stay proportional block figures scaled from a height or length input.

Each script has one `_self_check_*` for the pure math (defaults, type lookup, derived sizes). CPython self-check does not prove IronPython compile or Rhino geometry. Each script stays self-contained. There is no shared import module.

## 4. Grasshopper files as behaviour references

These 18 committed Grasshopper files stay unchanged. Later Rhino implementation keeps the listed behaviours. Do not rewrite a working Grasshopper special case.

| Family | Reference file | Keep these behaviours |
| --- | --- | --- |
| Meeting tables | `gh_round_meeting_table.py` | Chair count follows radius when `chair_count` is empty: 400/2, 500/4, 600/5, 800/6, 1000/8, 1200/10, 1500/12, 1700/14, 1900/16. Default radius 1500 mm |
| Banquettes and dining sets | `gh_corner_booth.py` | 1 to 4 chairs; flip mirrors the L corner; default table width 1450 mm |
| Timber windows | `gh_timber_window.py` | Default 2500 x 1500 mm; pane columns scale with width; two casements swing out in plan |
| Escalators | `gh_two_flight_escalator.py` | Default rise per flight 4600 mm at 30 deg; overall length near 13850 mm |
| Adjustable stairs | `gh_return_staircase.py` | Floor-to-floor `(2 * treads_per_flight + 2) * rise`; 8 treads and 170 mm rise give 3060 mm; overall length `treads_per_flight * tread + landing_depth` |
| Ramps | `gh_landing_ramp.py` | Slope percent `rise / run * 100`; deck length `run + landing`; default run 6000, rise 400, width 1840, landing 1600 |
| Shower enclosures | `gh_quadrant_shower.py` | Default 1000 x 800 x 1950 mm quadrant |
| Sofas | `gh_three_seat_sofa.py` | Default 2100 x 900 x 800 mm |
| Beds | `gh_double_bed.py` | Default 1600 x 2000 x 550 mm |
| Vanities with mirrors | `gh_double_vanity.py` | Default 1400 x 500 x 850 mm |
| Office desks | `gh_corner_desk.py` | Default rectangular 1600 x 800 x 750 mm; `corner` True adds an L return |
| Office chairs | `gh_ergonomic_chair.py` | Default seat height 450 mm |
| Pendant lights | `gh_globe_pendant.py` | Default drop 800, globe radius 120, spacing 400 |
| Natural trees | `gh_twin_palms.py` | Default height 6450 mm; proportional crown scale |
| Passenger cars | `gh_electric_fastback.py` | Default 4850 x 1880 x 1480 mm |
| Animals | `gh_walking_horse.py` | Default height 2040 mm; proportional length and width |
| People | `gh_female_cyclist.py` | Default height 1620 mm; this is one pose of the People family |
| Music and accessories | `gh_baby_grand_piano.py` | Default 1460 x 1980 x 1626 mm; lid, bench, and player-space toggles; lid open uses 21.3 deg |

Parking layouts stay a simple bay-grid family. Do not fold in the large boundary packer `gh_carpark_perpendicular_layout.py`.

`stair_u_switchback.py` stays its own U-stair tool. Adjustable stairs are a separate family script.

## 5. Full family inventory

File names are proposed. `new` means no Rhino family script exists yet. Type values are the named catalog items, written as `type` tokens.

Default sizes below are typical architectural millimetre sizes for an original generator. They are not measurements taken from Adam drawings.

### 01 Doors — 6 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Glazed door assemblies | `door_glazed_assembly.py` | none; numbered styles ignored | width 1800, height 2400, leaf_count 2, wall_thickness 200 | new |
| PVC glazed doors | `door_pvc_glazed.py` | none | width 900, height 2100, wall_thickness 200 | new |
| Sliding glass doors | `door_sliding_glass.py` | none | width 2400, height 2400, panel_count 2, wall_thickness 200 | new |
| Single-leaf interior doors | `door_single_leaf.py` | none | width 900, height 2100, wall_thickness 100, swing_deg 90 | new |
| Double-leaf interior doors | `door_double_leaf.py` | none | width 1600, height 2100, wall_thickness 100, swing_deg 90 | new |
| Door systems | `door_system.py` | `concealed_frame`, `equal_pair`, `unequal_pair`, `double_acting`, `wall_mounted_single`, `wall_mounted_pair`, `pocket_single`, `pocket_pair`, `offset_pivot`, `centre_pivot`, `bifold_single`, `bifold_pair` | width, height, wall_thickness, type default `concealed_frame` | new |

Numbered Door systems `K11–K20` stay style variants of `door_system.py`.

Default door-system size: width 900, height 2100, wall_thickness 100. Pair types default width 1600.

### 02 Windows — 6 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Fixed windows | `window_fixed.py` | none | width 1200, height 1500, wall_thickness 200 | new |
| Casement windows | `window_casement.py` | none | width 1200, height 1500, wall_thickness 200, leaf_count 2 | new |
| PVC windows | `window_pvc.py` | none | width 1200, height 1500, wall_thickness 200 | new |
| PVC windows with transoms | `window_pvc_transom.py` | none | width 1200, height 1800, transom_height 400, wall_thickness 200 | new |
| Timber windows | `window_timber.py` | none | width, height, wall_thickness | from `gh_timber_window.py` |
| Sliding windows | `window_sliding.py` | none | width 1800, height 1500, panel_count 2, wall_thickness 200 | new |

Later work may add a shared opening helper, but each named window family stays its own file.

### 03 Stairs — 2 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Adjustable stairs | `stair_adjustable.py` | `straight`, `return` | treads_per_flight, landing_depth, rise, tread, width; default type `return` | from `gh_return_staircase.py`; add `type` |
| Spiral, helical and winder stairs | `stair_spiral.py` | `spiral_open_tread`, `spiral_solid_return`, `spiral_open_sweep`, `spiral_three_quarter`, `helical_shallow_arc`, `helical_half_turn`, `helical_wide_return`, `helical_three_quarter`, `quarter_turn_three_winders`, `quarter_turn_four_winders`, `half_turn_six_winders`, `offset_eight_winders` | rise 170, tread 250, radius 900, floor_to_floor 3060, type default `spiral_open_tread` | new |

Numbered adjustable plans `A01–A18` and `B01–B15` are style variants of Adjustable stairs. Floor-to-floor and overall-length math from the return-stair reference stay the check values for type `return`.

### 04 Ramps — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Ramps | `ramp_landing.py` | `straight`, `top_landing`, `two_runs`, `l_shaped` | run, rise, width, landing, railings, type default `top_landing` | from `gh_landing_ramp.py`; add `type` and `railings` |

`railings` is a Yes/No prompt, default No. Type `top_landing` keeps the current landing-ramp readout: slope percent and deck length.

### 05 Escalators — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Escalators | `escalator_two_flight.py` | `classic_single`, `classic_parallel`, `classic_two_flight_return`, `glazed_single`, `glazed_parallel`, `glazed_two_flight_return` | rise_per_flight, inclination, type default `classic_two_flight_return` | from `gh_two_flight_escalator.py`; add `type` |

Type `classic_two_flight_return` keeps the current overall-length math.

### 06 Elevators — 2 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Elevators | `elevator_car.py` | none | car_width 1600, car_depth 1400, door_width 900, shaft extra 200, floor_to_floor 3060 | new |
| Elevator arrays | `elevator_array.py` | `compact`, `centre_pair`, `flush_portal`, `wide_lobby`, `hospital_bed` | car_width, car_depth, count, lobby_depth, type default `compact` | new |

Numbered elevators `001–020` are style variants of the single-car family.

Array defaults: car_width 1600, car_depth 1400, count 2, lobby_depth 2400. `hospital_bed` uses car 1800 x 2700.

### 07 Railings and handrails — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Railings and handrails | `railing_run.py` | `level`, `stair`, `ramp` | length 3000, height 1100, post_spacing 1200, type default `level` | new |

The catalog run kinds are named in the heading "Level, stair and ramp runs". Numbered `001–030` stay style variants.

### 08 Entryway — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Wardrobes and hall trees | `furniture_hall_wardrobe.py` | `wardrobe`, `hall_tree` | width 1200, depth 600, height 2100, type default `wardrobe` | new |
| Shoe storage | `furniture_shoe_storage.py` | none | width 800, depth 350, height 1000 | new |
| Mirrors, coat racks and consoles | `furniture_entry_mirror_console.py` | `mirror`, `coat_rack`, `console` | width 800, depth 350, height 1800, type default `mirror` | new |

### 09 Living room — 12 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Sofas | `furniture_sofa.py` | `two_seat`, `three_seat`, `four_seat` | width, depth, height, type default `three_seat` | from `gh_three_seat_sofa.py`; add `type` |
| L-shaped sofas | `furniture_l_shaped_sofa.py` | none | width 2800, depth 1800, return_depth 900, height 800 | new |
| Side tables | `furniture_side_table.py` | none | width 500, depth 500, height 550 | new |
| Armchairs | `furniture_armchair.py` | none | width 800, depth 850, height 800, seat_height 420 | new |
| Poufs and ottomans | `furniture_pouf.py` | `pouf`, `ottoman` | width 500, depth 500, height 400, type default `ottoman` | new |
| Coffee tables | `furniture_coffee_table.py` | none | width 1200, depth 600, height 400 | new |
| Nesting tables | `furniture_nesting_table.py` | none | width 600, depth 400, height 450, count 3 | new |
| Televisions | `furniture_television.py` | none | width 1200, height 700, depth 40 | new |
| TV units | `furniture_tv_unit.py` | none | width 1800, depth 450, height 500 | new |
| Open bookcases | `furniture_open_bookcase.py` | none | width 800, depth 300, height 1800, shelf_count 5 | new |
| Book cabinets | `furniture_book_cabinet.py` | none | width 800, depth 350, height 1800 | new |
| Adjustable bookcases and book cabinets | `furniture_adjustable_bookcase.py` | `bookcase`, `cabinet` | width, depth, height, shelf_count, type default `bookcase` | new |

### 10 Kitchen — 15 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Dining tables | `furniture_dining_table.py` | `rectangular`, `round` | width 1800, depth 900, height 750, type default `rectangular` | new |
| Dining chairs | `furniture_dining_chair.py` | none | width 450, depth 500, seat_height 450 | new |
| Base cabinets | `furniture_base_cabinet.py` | none | width 600, depth 600, height 850 | new |
| Wall cabinets | `furniture_wall_cabinet.py` | none | width 600, depth 350, height 700, mount_height 1500 | new |
| Tall cabinets | `furniture_tall_cabinet.py` | none | width 600, depth 600, height 2100 | new |
| Kitchen sinks | `furniture_kitchen_sink.py` | `single_bowl`, `double_bowl`, `corner` | width 800, depth 500, bowl_depth 200, type default `single_bowl` | new |
| Refrigerators | `furniture_refrigerator.py` | none | width 700, depth 700, height 1800 | new |
| Dishwashers | `furniture_dishwasher.py` | none | width 600, depth 600, height 850 | new |
| Built-in ovens | `furniture_built_in_oven.py` | none | width 600, depth 550, height 600 | new |
| Freestanding cookers | `furniture_freestanding_cooker.py` | none | width 600, depth 600, height 850 | new |
| Cooktops | `furniture_cooktop.py` | none | width 600, depth 520, height 50, burner_count 4 | new |
| Range hoods | `furniture_range_hood.py` | none | width 600, depth 500, height 400 | new |
| Built-in kitchen sets | `furniture_kitchen_set.py` | none | run_length 3000, depth 600, base_height 850, wall_height 700 | new |
| Kitchen appliances | `furniture_kitchen_appliance.py` | see type list below | type default `espresso_machine`; size from the type table | new |
| Kitchenware | `furniture_kitchenware.py` | see type list below | type default `dinner_plate`; size from the type table | new |

Kitchen appliances `type` values:

`espresso_machine`, `auto_coffee_machine`, `drip_coffee_maker`, `pod_coffee_machine`, `coffee_grinder`, `electric_kettle`, `tea_maker`, `milk_frother`, `countertop_microwave`, `built_in_microwave`, `drawer_microwave`, `countertop_oven`, `basket_air_fryer`, `dual_basket_air_fryer`, `two_slot_toaster`, `contact_grill`, `jug_blender`, `food_processor`, `stand_mixer`, `citrus_press`, `slow_juicer`, `mini_chopper`, `rice_cooker`, `floor_water_dispenser`, `countertop_water_dispenser`, `undercounter_wine_cooler`, `tall_wine_cooler`, `countertop_ice_maker`, `compact_chest_freezer`

Kitchenware `type` values:

`dinner_fork`, `table_knife`, `table_spoon`, `pastry_fork`, `teaspoon`, `soup_spoon`, `dinner_plate`, `side_plate`, `deep_plate`, `cereal_bowl`, `serving_bowl`, `oval_platter`, `water_tumbler`, `highball_glass`, `tea_glass`, `stemmed_glass`, `espresso_and_saucer`, `breakfast_cup`, `chefs_knife`, `paring_knife`, `soup_ladle`, `slotted_turner`, `balloon_whisk`, `kitchen_tongs`, `frying_pan`, `wok`, `saucepan`, `stockpot_with_lid`, `shallow_casserole`, `oven_dish`, `mixing_bowl`, `colander`, `chopping_board`, `rolling_pin`, `measuring_jug`, `box_grater`

Built-in kitchen sets combine base, wall, sink, and appliance masses already specified as their own families. The set family places those masses along a run; it does not invent a second cabinet language. The catalog note that 20 kitchen sets reuse models already counted does not change the family rule: the set is still one named family.

### 11 Bedroom — 9 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Beds | `furniture_bed.py` | `single`, `double`, `queen`, `king` | width, length, height, type default `double` | from `gh_double_bed.py`; add `type` |
| Beds with nightstands | `furniture_bed_with_nightstands.py` | none | bed width 1600, bed length 2000, nightstand width 500 | new |
| Nightstands | `furniture_nightstand.py` | none | width 500, depth 400, height 550 | new |
| Dressing tables | `furniture_dressing_table.py` | none | width 1200, depth 450, height 750 | new |
| Wardrobes | `furniture_wardrobe.py` | none | width 1800, depth 600, height 2200, door_count 3 | new |
| Dressing room storage | `furniture_dressing_storage.py` | none | width 2400, depth 600, height 2200 | new |
| Dressers | `furniture_dresser.py` | none | width 1200, depth 500, height 800 | new |
| Sideboards | `furniture_sideboard.py` | none | width 1600, depth 450, height 800 | new |
| Adjustable sideboards | `furniture_adjustable_sideboard.py` | none | width 1600, depth 450, height 800, bay_count 3 | new |

Bed type defaults: single 900 x 1900, double 1600 x 2000, queen 1600 x 2000, king 1800 x 2000. Height stays 550 mm unless the user sets it.

### 12 Bathroom — 11 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Washbasins | `furniture_washbasin.py` | none | width 600, depth 450, height 850 | new |
| Multiple washbasins | `furniture_multiple_washbasin.py` | none | width 1400, depth 500, height 850, basin_count 2 | new |
| Vanities with mirrors | `furniture_vanity.py` | `single`, `double` | width, depth, height, type default `double` | from `gh_double_vanity.py`; add `type` |
| Toilets | `furniture_toilet.py` | none | width 400, depth 700, height 800 | new |
| Urinals | `furniture_urinal.py` | none | width 400, depth 350, height 600, mount_height 650 | new |
| Shower enclosures | `furniture_shower.py` | `quadrant`, `rectangular`, `walk_in` | width, depth, height, type default `quadrant` | from `gh_quadrant_shower.py`; add `type` |
| Washing machines | `furniture_washing_machine.py` | none | width 600, depth 600, height 850 | new |
| Bathtubs | `furniture_bathtub.py` | `alcove`, `freestanding` | width 1700, depth 750, height 550, type default `alcove` | new |
| Tumble dryers and laundry set | `furniture_laundry_dryer.py` | `compact_vented`, `low_profile_vented`, `integrated_recess`, `shallow_heat_pump`, `slim_offset_dial`, `full_glass`, `classic_condenser`, `wide_front_control`, `raised_console`, `large_square_door`, `stacked_washer_and_dryer` | width 600, depth 600, height 850, type default `classic_condenser` | new |
| Ironing and laundry care | `furniture_laundry_care.py` | `steam_iron`, `steam_generator_iron`, `full_size_ironing_board`, `tabletop_ironing_board`, `iron_and_board`, `folding_drying_rack`, `tower_drying_rack`, `ventilated_laundry_basket`, `double_laundry_hamper`, `clothes_rail` | type default `full_size_ironing_board` | new |
| Washroom arrays | `furniture_washroom_array.py` | `slim_rail`, `floor_channel`, `twin_posts`, `tall_enclosure`, `wide_outswing`, `soft_return`, `facet_screen`, `radius_screen`, `high_shield`, `post_screen` | width 900, depth 900, height 2000, type default `tall_enclosure` | new |

### 13 Office — 12 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Office desks | `furniture_office_desk.py` | `rectangular`, `corner` | width, depth, height; type default `rectangular` | from `gh_corner_desk.py`; map current `corner` bool onto `type` |
| Office chairs | `furniture_office_chair.py` | none | seat_height | from `gh_ergonomic_chair.py` |
| Meeting tables | `furniture_meeting_table.py` | `round`, `rectangular` | radius or width/depth, chair_count, include_chairs, type default `round` | from `gh_round_meeting_table.py`; add `type` |
| Archive cabinets | `furniture_archive_cabinet.py` | none | width 900, depth 450, height 1800 | new |
| Vertical and lateral files | `furniture_file_cabinet.py` | `vertical`, `lateral` | width 450 or 900, depth 600, height 1300, type default `vertical` | new |
| Mobile and fixed pedestals | `furniture_pedestal.py` | `mobile`, `fixed` | width 400, depth 550, height 600, type default `mobile` | new |
| Office shelving | `furniture_office_shelving.py` | none | width 900, depth 400, height 1800, shelf_count 5 | new |
| Office credenzas | `furniture_credenza.py` | none | width 1600, depth 450, height 750 | new |
| Personal lockers | `furniture_locker.py` | none | width 300, depth 500, height 1800, door_count 2 | new |
| Computers and communication | `furniture_office_computer.py` | `desktop_computer`, `laptop`, `monitor`, `keyboard`, `mouse`, `computer_tower`, `tablet`, `desk_phone` | type default `laptop` | new |
| Office equipment | `furniture_office_equipment.py` | `multifunction_printer`, `floor_copier`, `document_scanner`, `over_ear_headphones`, `desktop_calculator`, `projector`, `paper_shredder`, `desktop_speaker` | type default `multifunction_printer` | new |
| Desk accessories | `furniture_desk_accessory.py` | `notebook`, `hardcover_book`, `ring_binder`, `stack_of_books`, `pen_holder`, `desk_tray`, `mug`, `drinking_glass`, `water_bottle`, `stapler`, `tape_dispenser`, `sticky_notes` | type default `notebook` | new |

### 14 Restaurant — 5 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Banquettes and dining sets | `furniture_banquette.py` | `straight_banquette`, `corner_booth`, `dining_set` | table_width, chair_count, type default `corner_booth` | from `gh_corner_booth.py`; add `type` |
| Bar stools | `furniture_bar_stool.py` | none | seat_height 750, width 400, depth 400 | new |
| Rectangular dining sets | `furniture_rectangular_dining_set.py` | `bistro_rail`, `soft_ladder`, `split_back`, `timber_spindle`, `upholstered_arch`, `cross_back`, `twin_rails`, `high_slat`, `low_crescent`, `cushioned_panel` | table_width 1400, table_depth 800, chair_count 4, type default `bistro_rail` | new |
| Round dining sets | `furniture_round_dining_set.py` | `cafe_disc`, `fluted_pedestal`, `banquet_drum` | radius 500, chair_count 4, type default `cafe_disc` | new |
| Bar tables | `furniture_bar_table.py` | `window_rail`, `taper_counter`, `split_pier`, `soft_return`, `facet_bar`, `loop_frame`, `panel_bar`, `fork_trestle`, `drum_base`, `capsule_bar` | width 1800, depth 600, height 1100, type default `window_rail` | new |

The public corner-booth demo remains the starting special case of Banquettes and dining sets.

### 15 Lighting — 10 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Pendant lights | `lighting_pendant.py` | `single_globe`, `row_globes` | drop, globe_radius, spacing, count, type default `row_globes` | from `gh_globe_pendant.py`; add `type` |
| Recessed lights | `lighting_recessed.py` | none | diameter 90, spacing 1200, count 4 | new |
| Surface-mounted lights | `lighting_surface.py` | none | diameter 300, height 80 | new |
| Ceiling fans with lights | `lighting_ceiling_fan.py` | none | diameter 1200, drop 400, blade_count 4 | new |
| Track lighting | `lighting_track.py` | none | length 2000, head_count 4, drop 150 | new |
| Linear LED lights | `lighting_linear_led.py` | none | length 1200, width 40, height 40 | new |
| Floor lamps | `lighting_floor_lamp.py` | none | height 1600, shade_radius 200 | new |
| Table lamps | `lighting_table_lamp.py` | none | height 500, shade_radius 150 | new |
| Wall lights | `lighting_wall.py` | none | width 200, height 250, projection 150, mount_height 1800 | new |
| Bedside lighting | `lighting_bedside.py` | none | height 450, shade_radius 120 | new |

### 16 Landscape — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Tree canopies | `landscape_tree_canopy.py` | none | crown_radius 2500, height 8000 | new |
| Natural trees | `landscape_tree.py` | `palm`, `broadleaf`, `conifer` | height, type default `palm` | from `gh_twin_palms.py`; add `type` |
| Indoor plants | `landscape_indoor_plant.py` | none | height 800, pot_diameter 300 | new |

### 17 Vehicles — 8 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Passenger cars | `vehicle_passenger_car.py` | `fastback`, `sedan`, `suv`, `hatchback` | length, width, height, type default `fastback` | from `gh_electric_fastback.py`; add `type` |
| Light commercial vehicles | `vehicle_light_commercial.py` | none | length 5400, width 1950, height 1900 | new |
| Motorcycles and bicycles | `vehicle_motorcycle_bicycle.py` | `motorcycle`, `bicycle` | length 2000 or 1800, height 1100, type default `bicycle` | new |
| Passenger transport | `vehicle_passenger_transport.py` | none | length 12000, width 2500, height 3200 | new |
| Trucks and logistics | `vehicle_truck.py` | none | length 8000, width 2500, height 3200 | new |
| Emergency and service vehicles | `vehicle_emergency.py` | none | length 6000, width 2100, height 2400 | new |
| Accessible vehicles and wheelchairs | `vehicle_accessible.py` | `accessible_car`, `wheelchair` | type default `wheelchair`; wheelchair width 700, depth 1100, height 900 | new |
| Parking layouts | `vehicle_parking_layout.py` | `p01_perpendicular`, `p02_wide_perpendicular`, `p03_wheel_stops`, `p04_parallel`, `p05_facing_rows`, `p06_back_to_back`, `p07_angled_60`, `p08_angled_45`, `p09_angled_30` | stall_width 2500, stall_depth 5000, aisle 6000, count 6, type default `p01_perpendicular` | new |

Parking layouts draw a simple row or pair of rows. They do not pack stalls inside a site boundary.

### 18 People — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| People | `person.py` | see pose list below | height 1700, type default `walking_man` | new; `gh_female_cyclist.py` is the starting special case for type `bicycle` |

People `type` values:

`walking_man`, `trench_coat`, `polo_shirt`, `summer_dress`, `checking_phone`, `briefcase`, `carrying_folder`, `drawing_roll`, `phone_call`, `folded_arms`, `takeaway_cup`, `backpack`, `shopping_bags`, `reading_book`, `camera`, `teddy_bear`, `running_boy`, `school_bag`, `basketball`, `headphones`, `expectant_mother`, `stroller`, `grocery_bags`, `carrying_box`, `reaching_down`, `hands_behind_back`, `walking_stick`, `white_cane`, `wheelchair`, `rollator`, `male_runner`, `female_runner`, `water_bottle`, `sports_bag`, `bicycle`, `seated_man`, `crossed_legs`, `laptop`, `reading`, `seated_with_cane`

Each pose is a simplified block figure. Clothing names on a pose change silhouette mass only.

### 19 Animals — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Animals | `animal.py` | `walking_dog`, `resting_dog`, `walking_cat`, `resting_cat`, `walking_horse`, `standing_horse`, `blue_and_gold_macaw`, `hen`, `ewe`, `alpine_goat`, `holstein_cow`, `domestic_goose`, `sitting_rabbit`, `caged_canary` | height, type default `walking_horse` | new; `gh_walking_horse.py` is the starting special case for type `walking_horse` |

Height defaults by type: dog 600, cat 300, horse 2040, macaw 400, hen 400, ewe 800, goat 800, cow 1400, goose 700, rabbit 250, canary 120.

### 20 Hobbies and entertainment — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Music and accessories | `hobby_music_instrument.py` | `upright_piano`, `baby_grand_piano`, `grand_piano`, `digital_piano`, `acoustic_guitar`, `drum_kit`, `piano_bench` | type default `baby_grand_piano` | new; `gh_baby_grand_piano.py` is the starting special case for type `baby_grand_piano` |
| Games and recreation | `hobby_game_table.py` | `pool_table`, `carom_billiards_table`, `table_tennis`, `foosball_table`, `chess_table`, `air_hockey_table` | type default `pool_table`; pool 2240 x 1120 x 800 | new |
| Art and hobbies | `hobby_art_table.py` | `a_frame_easel`, `drafting_table` | type default `drafting_table`; drafting 1200 x 800 x 750 | new |

### 21 Curtains and blinds — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Curtains and vertical blinds | `curtain.py` | `wave_sheer_60`, `wave_drape_80`, `double_pinch_pleat`, `eyelet_curtain`, `tab_top_curtain`, `vertical_louvre_blind` | width 2400, height 2600, open Yes/No, type default `wave_drape_80` | new |
| Blinds and shades | `blind.py` | `open_roller_blind`, `cassette_roller_blind`, `roman_blind`, `aluminium_venetian_blind`, `wood_venetian_blind`, `honeycomb_blind` | width 1200, height 1500, lowered Yes/No, type default `open_roller_blind` | new |
| Tieback drapes | `curtain_tieback.py` | `tieback_drapes`, `side_sweep_drape` | width 2400, height 2600, type default `tieback_drapes` | new |

Curtain `open` and blind `lowered` default to No. The prompt tells the user to choose Yes when the open or lowered view is required.

### 22 Outdoor furniture — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Outdoor seating | `outdoor_seat.py` | `slatted_dining_chair`, `sling_armchair`, `folding_bistro_chair`, `terrace_bar_chair`, `raked_lounge_chair`, `tub_lounge_chair`, `round_footstool`, `rail_loveseat`, `three_seat_sofa`, `corner_sectional` | type default `slatted_dining_chair` | new |
| Tables and benches | `outdoor_table.py` | `round_bistro_table`, `slatted_dining_table`, `octagonal_dining_table`, `terrace_bar_table`, `cantilever_side_table`, `oval_coffee_table`, `picnic_table`, `plinth_bench`, `promenade_bench`, `garden_settee`, `urban_bench` | type default `slatted_dining_table` | new |
| Loungers, shade and accessories | `outdoor_lounger.py` | `slatted_pool_lounger`, `reclining_sling_chair`, `twin_cushion_sunbed`, `round_daybed`, `canopy_daybed`, `garden_swing`, `octagonal_parasol`, `cantilever_parasol`, `deck_storage_box`, `outdoor_serving_cart` | type default `slatted_pool_lounger` | new |

### 23 Household equipment — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Vacuum cleaners | `household_vacuum.py` | `canister_vacuum`, `cordless_stick_vacuum`, `upright_vacuum`, `handheld_vacuum`, `robot_vacuum`, `self_emptying_robot_vacuum` | type default `upright_vacuum` | new |
| Cleaning and utility | `household_cleaning.py` | `flat_mop`, `bucket_with_wringer`, `broom_and_dustpan`, `twin_recycling_bin`, `three_tier_cart`, `three_step_ladder` | type default `three_step_ladder` | new |
| Indoor climate | `household_climate.py` | `pedestal_fan`, `desk_fan`, `tower_fan`, `portable_air_conditioner`, `dehumidifier`, `air_purifier`, `wall_split_ac`, `oil_filled_radiator` | type default `pedestal_fan` | new |

### 24 Clothing and accessories — 5 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Footwear | `clothing_footwear.py` | `low_sneaker`, `oxford_shoe`, `high_heel`, `ankle_boot`, `tall_boot`, `slipper`, `sandal` | type default `low_sneaker` | new |
| Hanging clothes | `clothing_hanging.py` | `dress_shirt`, `crew_neck_t_shirt`, `folded_trousers`, `suit_jacket`, `two_piece_suit`, `padded_jacket`, `long_overcoat`, `short_dress`, `long_dress`, `pleated_skirt` | type default `dress_shirt` | new |
| Folded clothing | `clothing_folded.py` | `folded_t_shirt`, `folded_shirt`, `folded_sweater`, `folded_jeans`, `folded_towel` | type default `folded_t_shirt` | new |
| Accessories | `clothing_accessory.py` | `baseball_cap`, `fedora`, `daypack`, `handbag`, `cabin_suitcase`, `rolled_belt` | type default `daypack` | new |
| Hangers | `clothing_hanger.py` | `classic_hanger`, `clip_hanger` | type default `classic_hanger` | new |

### 25 Sheet elements — 5 families

These families add 2D drawing curves. See section 7.

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| North arrows | `sheet_north_arrow.py` | `split_needle`, `compass_ring`, `open_cross`, `cardinal_points` | size 20, type default `split_needle` | new |
| Sections and elevations | `sheet_section_head.py` | `straight_section`, `offset_section`, `section_head_and_tail`, `paired_section_heads`, `elevation_head`, `side_elevation_head`, `interior_elevations`, `view_direction` | size 12, type default `straight_section` | new |
| Levels and grids | `sheet_level_grid.py` | `open_datum`, `finished_floor`, `spot_level`, `benchmark`, `grid_head`, `vertical_grid`, `paired_grid_heads`, `offset_grid` | size 10, type default `open_datum` | new |
| Details and drawing references | `sheet_drawing_reference.py` | `circular_callout`, `rectangular_callout`, `revision_delta`, `drawing_title` | size 12, type default `circular_callout` | new |
| Metric scale bars | `sheet_scale_bar.py` | `scale_1_20`, `scale_1_50`, `scale_1_100`, `scale_1_200`, `scale_1_500` | length on sheet, type default `scale_1_100` | new |

### Inventory count

| Group | Families |
| --- | --- |
| Architecture 01–07 | 19 |
| Interiors 08–15 | 77 |
| Site and context 16–19 | 13 |
| More categories 20–24 | 17 |
| Documentation 25 | 5 |
| Total | 131 |

## 6. Behaviour notes for architecture and named-type families

### Doors

Each door family sits on the wall centreline. Plan shows the leaf, swing or slide path, and wall thickness. `flip` reverses hinge side or slide direction. Empty or cancelled size prompts abort; default sizes are offered at prompt time. Door systems change motion by `type`: pocket leaves park in the wall, pivots rotate about an offset or centre pin, bifolds fold to one jamb.

### Windows

Each window family sits in a wall of `wall_thickness`. Fixed, PVC, and timber families keep a framed glazed rectangle; pane columns may scale with width, as the timber reference already does. Casement leaves swing out in plan. Sliding panels overlap in plan. A transom family adds a top glazed band.

Timber pane-column checks: `pane_columns(2500)=5`, `(1800)=4`, `(4500)=9`, `(800)=3`, `(8000)=10`.

### Stairs, ramps, escalators, elevators, railings

Adjustable stairs keep the return-stair readout when `type` is `return`. Type `straight` is one flight: floor-to-floor is `(treads + 1) * rise`.

Spiral and helical types wind about a centre. Winder types replace a quarter or half landing with tapered treads. Floor-to-floor remains `(riser_count) * rise`.

Ramps keep slope percent and deck length. `two_runs` and `l_shaped` add a mid landing. `railings` adds posts and a handrail solid.

Escalator inclination stays a prompt. Parallel types place a second escalator beside the first. Glazed types add a thin side enclosure.

A single elevator is a car, shaft rectangle, and landing door. Arrays repeat cars by `type`: pair, lobby width, or hospital-bed car size.

Railings follow `type`: a level run, a stair string, or a ramp string. Post spacing is a prompt.

### Named-type families outside architecture

For appliances, ware, people, animals, hobbies, curtains, outdoor furniture, household, clothing, parking, laundry, washroom arrays, office devices, and restaurant named sets:

- `type` selects the block figure or layout
- Size prompts scale that figure; the default offered is the type default
- The geometry stays a readable massing symbol, not a product replica

People type `bicycle` may reuse the cyclist starting geometry, then scale from `height`. Animals type `walking_horse` may reuse the horse starting geometry. Music type `baby_grand_piano` may reuse the piano starting geometry, including the lid-angle check that keeps open height near 1626 mm.

## 7. Sheet elements

Sheet-element families draw documentation symbols on the XY plane at the insertion point, rotated by `rotation`. `flip` mirrors the symbol.

Outputs:

| Output | Meaning |
| --- | --- |
| solids | None. No 3D mass is required |
| curves | The drawing curves on a sheet layer |
| extra | Printed text strings or numbers the symbol needs, such as `label` |

Sizes are paper millimetres at 1:1 symbol scale. Scale bars also report the model length they represent at the chosen ratio. Labels stay simple curve outlines or Rhino text; they do not copy Adam title-block artwork.

## 8. Build order

1. Architecture: doors, windows, stairs, ramps, escalators, elevators, railings. Port the four Grasshopper architecture behaviours first, then add the new architecture families.
2. Interiors: entryway, living, kitchen, bedroom, bathroom, office, restaurant. Port the existing sofa, bed, vanity, desk, chair, table, and booth behaviours first.
3. Lighting. Port the pendant starting file first.
4. Site and context: landscape, vehicles, people, animals, parking. Map palms, car, horse, and cyclist onto their families.
5. Named-item categories: hobbies, curtains, outdoor furniture, household, clothing. Map the piano onto Music and accessories.
6. Sheet elements.

Within a step, finish families that already have a Grasshopper behaviour reference before writing new files.

Architecture groups 01–07 are the first implementation batch of this spec.

## 9. Verification

For each family script:

1. Run `python apps/rhino/Scripts/py_building_elements/<name>.py` (or the matching later-batch folder). The run must print `self-check passed`.
2. Self-check covers default sizes, type lookup, and any derived readout (counts, slopes, floor-to-floor, scale factors).
3. After the batch is written, run `python scripts/sync_rhino_scripts.py`.
4. Live RunScript in Rhino is a separate step from the CPython self-check.

Repo verify gate: `uv run python scripts/verify.py`. Live Rhino folder sync is not that gate.

## 10. Implementation note

This document specifies how to build one parametric Rhino family per named type. Architecture groups 01–07 are implemented as the first batch. Remaining groups stay specified for later work. The 18 Grasshopper generators remain behaviour references listed in section 4.

Out of scope after this spec:

- Tracing Adam drawings
- One generator per numbered catalog ID
- Grasshopper paste files for these families
