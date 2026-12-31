# Spec: one parametric family per named catalog type

Source idea list: [The Adam AutoCAD Dynamic Block Library 2027](https://www.adamarch.com/autocad/) and the public catalog preview PDF. The names below are a build inventory only. This spec does not copy Adam drawings, SVG paths, DWG blocks, or numbered style IDs.

Related note: [adamarch-build-plan.md](adamarch-build-plan.md) covers the 18 public demo and sample generators. Those 18 files stay as starting special cases. This spec is the larger family-per-type build.

Document units are millimetres.

## 1. Purpose and non-goals

Build one original Rhino 7 Grasshopper Python generator for each named catalog family. The generator is parametric: size, count, type, and placement change the geometry. Numbered models under a family heading are style variants of the same idea and are not separate scripts.

Goals:

- One paste-ready GhPython file per named catalog family.
- Uniquely named items under a family become a `type` (or pose / layout) input.
- Shared millimetre contract, placement inputs, and 3D plus drafting outputs.
- Original simplified geometry that can be used in Rhino without the Adam library.

Non-goals:

- Copying, tracing, importing, or measuring Adam drawings, SVG paths, or DWG blocks.
- One script per numbered catalog ID, and any attempt to reproduce 4,962 models.
- AutoCAD dynamic-block authoring.
- Baking into a Rhino file, writing a `.gh` file, or running `sync_rhino_scripts.py`.
- Creating the missing generators in this document. This file is the specification only.

## 2. Family rule

A named catalog family is a PDF heading such as Sofas, Kitchen sinks, or Door systems.

| Catalog layer | What it is | Build action |
| --- | --- | --- |
| Category | One of the 25 catalog groups (Doors, Living room, ...) | Folder-level grouping in this spec only |
| Named family heading | Sofas, Timber windows, Door systems, People | One GhPython file |
| Named item | Pocket Pair, Walking man, Espresso Machine, P01 Perpendicular | `type` value on that family |
| Numbered ID | `001`, `G12`, `A07` | Ignore. Style variant of the family |

A category or heading that has only numbered IDs and no named subtypes (Railings `001–030`, Sofas `001–100`) is still one family. Size, count, and a small set of layout inputs replace the missing type list.

A heading that is only a view mode of the same objects (Stairs "Plan and elevations") is not a second family. Plan, front, and side are already family outputs.

### Type input

When a family has named subtypes:

- Input name: `type`
- Type Hint / Access: `str / Item`
- Empty wire, `None`, or `[]` uses the family default type
- Matching is case-insensitive; spaces and hyphens become underscores (`Pocket Pair` = `pocket_pair`)
- Unknown type uses the default and prints the allowed values
- An integer index is also accepted: `1` is the first listed type

Families with no named subtypes omit `type`.

## 3. Shared build contract

Each family is one file:

`apps/grasshopper/gh_<plain_words>.py`

Follow [`.cursor/skills/pygrasshopper_script/SKILL.md`](../../.cursor/skills/pygrasshopper_script/SKILL.md). Style references remain only:

- `gh_effective_sunlit_area.py`
- `gh_sqmm_to_sqm.py`
- `gh_massing_plan_labels.py`

Host and paste rules:

- Rhino 7 GhPython / IronPython 2.7
- Paste the whole file into Maths > Script > Python Script
- No `.gh` file, no bake, no `rs.Add*`
- Do not copy files into the Rhino Editor scripts folder
- Do not run `sync_rhino_scripts.py`
- After paste, the last line must be `print("self-check passed")`

Language and units:

- `from __future__ import absolute_import, division, print_function`
- No f-strings, no type annotations
- Lengths live in named `*_MM` constants
- Empty float wires arrive as `0` and mean the named default
- Do not scale millimetres on the way into Rhino

### Shared inputs

Every 3D family uses this placement tail:

| Input | Hint / Access | Default |
| --- | --- | --- |
| `origin` | Point / Item | World origin |
| `rotation` | float / Item | 0 degrees in plan |
| `flip` | bool / Item | False; mirrors the family about its local X axis |

Family-specific size inputs come first. `type` comes first when the family has named subtypes.

Boolean wires with nothing connected arrive as False. Prefer False as the default for optional toggles. When a behaviour must default to True (piano lid, chairs on a meeting table), the docstring must say to wire a Boolean Toggle set to True.

### Shared outputs

| Output | Meaning |
| --- | --- |
| `solids` | 3D breps or meshes of the family |
| `plan` | Plan curves on XY |
| `front` | Front curves on XZ |
| `side` | Side curves on YZ |
| extra readouts | Family-specific numbers such as `floor_to_floor`, `count`, `slope_percent` |

Sheet-element families are the exception: they return 2D drawing curves only. See section 7.

### Geometry

Geometry is original simplified massing: boxes, cylinders, simple sweeps, and block figures. It is not traced linework. People, animals, vehicles, plants, clothing, and small props stay proportional block figures scaled from a height or length input.

Each future script has one `_self_check_*` for the pure math (defaults, type lookup, derived sizes). `python path/to/gh_<name>.py` must print `self-check passed`. CPython self-check does not prove IronPython compile or Rhino geometry.

## 4. Existing scripts to absorb

These 18 committed files are starting special cases. Later implementation extends a starting script with `type` when the family needs it, or writes a new file when no starting script exists. Do not rewrite a working special case from scratch unless the family contract requires it.

| Family | Starting file | Keep these behaviours |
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

## 5. Full family inventory

File names are proposed. `new` means no starting script exists yet. Type values are the named catalog items, written as `type` tokens.

Default sizes below are typical architectural millimetre sizes for an original generator. They are not measurements taken from Adam drawings.

### 01 Doors — 6 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Glazed door assemblies | `gh_glazed_door_assembly.py` | none; numbered styles ignored | width 1800, height 2400, leaf_count 2, wall_thickness 200 | new |
| PVC glazed doors | `gh_pvc_glazed_door.py` | none | width 900, height 2100, wall_thickness 200 | new |
| Sliding glass doors | `gh_sliding_glass_door.py` | none | width 2400, height 2400, panel_count 2, wall_thickness 200 | new |
| Single-leaf interior doors | `gh_single_leaf_door.py` | none | width 900, height 2100, wall_thickness 100, swing_deg 90 | new |
| Double-leaf interior doors | `gh_double_leaf_door.py` | none | width 1600, height 2100, wall_thickness 100, swing_deg 90 | new |
| Door systems | `gh_door_system.py` | `concealed_frame`, `equal_pair`, `unequal_pair`, `double_acting`, `wall_mounted_single`, `wall_mounted_pair`, `pocket_single`, `pocket_pair`, `offset_pivot`, `centre_pivot`, `bifold_single`, `bifold_pair` | width, height, wall_thickness, type default `concealed_frame` | new |

Numbered Door systems `K11–K20` stay style variants of `gh_door_system.py`.

### 02 Windows — 6 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Fixed windows | `gh_fixed_window.py` | none | width 1200, height 1500, wall_thickness 200 | new |
| Casement windows | `gh_casement_window.py` | none | width 1200, height 1500, wall_thickness 200, leaf_count 2 | new |
| PVC windows | `gh_pvc_window.py` | none | width 1200, height 1500, wall_thickness 200 | new |
| PVC windows with transoms | `gh_pvc_window_transom.py` | none | width 1200, height 1800, transom_height 400, wall_thickness 200 | new |
| Timber windows | `gh_timber_window.py` | none on the starting file | width, height, wall_thickness | existing |
| Sliding windows | `gh_sliding_window.py` | none | width 1800, height 1500, panel_count 2, wall_thickness 200 | new |

Later work may add a shared opening helper, but each named window family stays its own file.

### 03 Stairs — 2 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Adjustable stairs | `gh_return_staircase.py` | `straight`, `return` | treads_per_flight, landing_depth, rise, tread, width; default type `return` | existing; add `type` |
| Spiral, helical and winder stairs | `gh_spiral_stair.py` | `spiral_open_tread`, `spiral_solid_return`, `spiral_open_sweep`, `spiral_three_quarter`, `helical_shallow_arc`, `helical_half_turn`, `helical_wide_return`, `helical_three_quarter`, `quarter_turn_three_winders`, `quarter_turn_four_winders`, `half_turn_six_winders`, `offset_eight_winders` | rise 170, tread 250, radius 900, floor_to_floor 3060, type default `spiral_open_tread` | new |

Numbered adjustable plans `A01–A18` and `B01–B15` are style variants of Adjustable stairs. Floor-to-floor and overall-length math from the return-stair starting file stay the check values for type `return`.

### 04 Ramps — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Ramps | `gh_landing_ramp.py` | `straight`, `top_landing`, `two_runs`, `l_shaped` | run, rise, width, landing, railings, type default `top_landing` | existing; add `type` and `railings` |

`railings` is a bool, default False. Type `top_landing` keeps the current landing-ramp readout: slope percent and deck length.

### 05 Escalators — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Escalators | `gh_two_flight_escalator.py` | `classic_single`, `classic_parallel`, `classic_two_flight_return`, `glazed_single`, `glazed_parallel`, `glazed_two_flight_return` | rise_per_flight, inclination, type default `classic_two_flight_return` | existing; add `type` |

Type `classic_two_flight_return` keeps the current overall-length math.

### 06 Elevators — 2 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Elevators | `gh_elevator.py` | none | car_width 1600, car_depth 1400, door_width 900, shaft extra 200, floor_to_floor 3060 | new |
| Elevator arrays | `gh_elevator_array.py` | `compact`, `centre_pair`, `flush_portal`, `wide_lobby`, `hospital_bed` | car_width, car_depth, count, lobby_depth, type default `compact` | new |

Numbered elevators `001–020` are style variants of the single-car family.

### 07 Railings and handrails — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Railings and handrails | `gh_railing_run.py` | `level`, `stair`, `ramp` | length 3000, height 1100, post_spacing 1200, type default `level` | new |

The catalog run kinds are named in the heading "Level, stair and ramp runs". Numbered `001–030` stay style variants.

### 08 Entryway — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Wardrobes and hall trees | `gh_hall_wardrobe.py` | `wardrobe`, `hall_tree` | width 1200, depth 600, height 2100, type default `wardrobe` | new |
| Shoe storage | `gh_shoe_storage.py` | none | width 800, depth 350, height 1000 | new |
| Mirrors, coat racks and consoles | `gh_entry_mirror_console.py` | `mirror`, `coat_rack`, `console` | width 800, depth 350, height 1800, type default `mirror` | new |

### 09 Living room — 12 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Sofas | `gh_three_seat_sofa.py` | `two_seat`, `three_seat`, `four_seat` | width, depth, height, type default `three_seat` | existing; add `type` |
| L-shaped sofas | `gh_l_shaped_sofa.py` | none | width 2800, depth 1800, return_depth 900, height 800 | new |
| Side tables | `gh_side_table.py` | none | width 500, depth 500, height 550 | new |
| Armchairs | `gh_armchair.py` | none | width 800, depth 850, height 800, seat_height 420 | new |
| Poufs and ottomans | `gh_pouf.py` | `pouf`, `ottoman` | width 500, depth 500, height 400, type default `ottoman` | new |
| Coffee tables | `gh_coffee_table.py` | none | width 1200, depth 600, height 400 | new |
| Nesting tables | `gh_nesting_table.py` | none | width 600, depth 400, height 450, count 3 | new |
| Televisions | `gh_television.py` | none | width 1200, height 700, depth 40 | new |
| TV units | `gh_tv_unit.py` | none | width 1800, depth 450, height 500 | new |
| Open bookcases | `gh_open_bookcase.py` | none | width 800, depth 300, height 1800, shelf_count 5 | new |
| Book cabinets | `gh_book_cabinet.py` | none | width 800, depth 350, height 1800 | new |
| Adjustable bookcases and book cabinets | `gh_adjustable_bookcase.py` | `bookcase`, `cabinet` | width, depth, height, shelf_count, type default `bookcase` | new |

### 10 Kitchen — 15 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Dining tables | `gh_dining_table.py` | `rectangular`, `round` | width 1800, depth 900, height 750, type default `rectangular` | new |
| Dining chairs | `gh_dining_chair.py` | none | width 450, depth 500, seat_height 450 | new |
| Base cabinets | `gh_base_cabinet.py` | none | width 600, depth 600, height 850 | new |
| Wall cabinets | `gh_wall_cabinet.py` | none | width 600, depth 350, height 700, mount_height 1500 | new |
| Tall cabinets | `gh_tall_cabinet.py` | none | width 600, depth 600, height 2100 | new |
| Kitchen sinks | `gh_kitchen_sink.py` | `single_bowl`, `double_bowl`, `corner` | width 800, depth 500, bowl_depth 200, type default `single_bowl` | new |
| Refrigerators | `gh_refrigerator.py` | none | width 700, depth 700, height 1800 | new |
| Dishwashers | `gh_dishwasher.py` | none | width 600, depth 600, height 850 | new |
| Built-in ovens | `gh_built_in_oven.py` | none | width 600, depth 550, height 600 | new |
| Freestanding cookers | `gh_freestanding_cooker.py` | none | width 600, depth 600, height 850 | new |
| Cooktops | `gh_cooktop.py` | none | width 600, depth 520, height 50, burner_count 4 | new |
| Range hoods | `gh_range_hood.py` | none | width 600, depth 500, height 400 | new |
| Built-in kitchen sets | `gh_kitchen_set.py` | none | run_length 3000, depth 600, base_height 850, wall_height 700 | new |
| Kitchen appliances | `gh_kitchen_appliance.py` | see type list below | type default `espresso_machine`; size from the type table | new |
| Kitchenware | `gh_kitchenware.py` | see type list below | type default `dinner_plate`; size from the type table | new |

Kitchen appliances `type` values:

`espresso_machine`, `auto_coffee_machine`, `drip_coffee_maker`, `pod_coffee_machine`, `coffee_grinder`, `electric_kettle`, `tea_maker`, `milk_frother`, `countertop_microwave`, `built_in_microwave`, `drawer_microwave`, `countertop_oven`, `basket_air_fryer`, `dual_basket_air_fryer`, `two_slot_toaster`, `contact_grill`, `jug_blender`, `food_processor`, `stand_mixer`, `citrus_press`, `slow_juicer`, `mini_chopper`, `rice_cooker`, `floor_water_dispenser`, `countertop_water_dispenser`, `undercounter_wine_cooler`, `tall_wine_cooler`, `countertop_ice_maker`, `compact_chest_freezer`

Kitchenware `type` values:

`dinner_fork`, `table_knife`, `table_spoon`, `pastry_fork`, `teaspoon`, `soup_spoon`, `dinner_plate`, `side_plate`, `deep_plate`, `cereal_bowl`, `serving_bowl`, `oval_platter`, `water_tumbler`, `highball_glass`, `tea_glass`, `stemmed_glass`, `espresso_and_saucer`, `breakfast_cup`, `chefs_knife`, `paring_knife`, `soup_ladle`, `slotted_turner`, `balloon_whisk`, `kitchen_tongs`, `frying_pan`, `wok`, `saucepan`, `stockpot_with_lid`, `shallow_casserole`, `oven_dish`, `mixing_bowl`, `colander`, `chopping_board`, `rolling_pin`, `measuring_jug`, `box_grater`

Built-in kitchen sets combine base, wall, sink, and appliance masses already specified as their own families. The set family places those masses along a run; it does not invent a second cabinet language. The catalog note that 20 kitchen sets reuse models already counted does not change the family rule: the set is still one named family.

### 11 Bedroom — 9 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Beds | `gh_double_bed.py` | `single`, `double`, `queen`, `king` | width, length, height, type default `double` | existing; add `type` |
| Beds with nightstands | `gh_bed_with_nightstands.py` | none | bed width 1600, bed length 2000, nightstand width 500 | new |
| Nightstands | `gh_nightstand.py` | none | width 500, depth 400, height 550 | new |
| Dressing tables | `gh_dressing_table.py` | none | width 1200, depth 450, height 750 | new |
| Wardrobes | `gh_wardrobe.py` | none | width 1800, depth 600, height 2200, door_count 3 | new |
| Dressing room storage | `gh_dressing_storage.py` | none | width 2400, depth 600, height 2200 | new |
| Dressers | `gh_dresser.py` | none | width 1200, depth 500, height 800 | new |
| Sideboards | `gh_sideboard.py` | none | width 1600, depth 450, height 800 | new |
| Adjustable sideboards | `gh_adjustable_sideboard.py` | none | width 1600, depth 450, height 800, bay_count 3 | new |

Bed type defaults: single 900 x 1900, double 1600 x 2000, queen 1600 x 2000, king 1800 x 2000. Height stays 550 mm unless the user sets it.

### 12 Bathroom — 11 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Washbasins | `gh_washbasin.py` | none | width 600, depth 450, height 850 | new |
| Multiple washbasins | `gh_multiple_washbasin.py` | none | width 1400, depth 500, height 850, basin_count 2 | new |
| Vanities with mirrors | `gh_double_vanity.py` | `single`, `double` | width, depth, height, type default `double` | existing; add `type` |
| Toilets | `gh_toilet.py` | none | width 400, depth 700, height 800 | new |
| Urinals | `gh_urinal.py` | none | width 400, depth 350, height 600, mount_height 650 | new |
| Shower enclosures | `gh_quadrant_shower.py` | `quadrant`, `rectangular`, `walk_in` | width, depth, height, type default `quadrant` | existing; add `type` |
| Washing machines | `gh_washing_machine.py` | none | width 600, depth 600, height 850 | new |
| Bathtubs | `gh_bathtub.py` | `alcove`, `freestanding` | width 1700, depth 750, height 550, type default `alcove` | new |
| Tumble dryers and laundry set | `gh_laundry_dryer.py` | `compact_vented`, `low_profile_vented`, `integrated_recess`, `shallow_heat_pump`, `slim_offset_dial`, `full_glass`, `classic_condenser`, `wide_front_control`, `raised_console`, `large_square_door`, `stacked_washer_and_dryer` | width 600, depth 600, height 850, type default `classic_condenser` | new |
| Ironing and laundry care | `gh_laundry_care.py` | `steam_iron`, `steam_generator_iron`, `full_size_ironing_board`, `tabletop_ironing_board`, `iron_and_board`, `folding_drying_rack`, `tower_drying_rack`, `ventilated_laundry_basket`, `double_laundry_hamper`, `clothes_rail` | type default `full_size_ironing_board` | new |
| Washroom arrays | `gh_washroom_array.py` | `slim_rail`, `floor_channel`, `twin_posts`, `tall_enclosure`, `wide_outswing`, `soft_return`, `facet_screen`, `radius_screen`, `high_shield`, `post_screen` | width 900, depth 900, height 2000, type default `tall_enclosure` | new |

### 13 Office — 12 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Office desks | `gh_corner_desk.py` | `rectangular`, `corner` | width, depth, height; type default `rectangular` | existing; map current `corner` bool onto `type` |
| Office chairs | `gh_ergonomic_chair.py` | none | seat_height | existing |
| Meeting tables | `gh_round_meeting_table.py` | `round`, `rectangular` | radius or width/depth, chair_count, include_chairs, type default `round` | existing; add `type` |
| Archive cabinets | `gh_archive_cabinet.py` | none | width 900, depth 450, height 1800 | new |
| Vertical and lateral files | `gh_file_cabinet.py` | `vertical`, `lateral` | width 450 or 900, depth 600, height 1300, type default `vertical` | new |
| Mobile and fixed pedestals | `gh_pedestal.py` | `mobile`, `fixed` | width 400, depth 550, height 600, type default `mobile` | new |
| Office shelving | `gh_office_shelving.py` | none | width 900, depth 400, height 1800, shelf_count 5 | new |
| Office credenzas | `gh_credenza.py` | none | width 1600, depth 450, height 750 | new |
| Personal lockers | `gh_locker.py` | none | width 300, depth 500, height 1800, door_count 2 | new |
| Computers and communication | `gh_office_computer.py` | `desktop_computer`, `laptop`, `monitor`, `keyboard`, `mouse`, `computer_tower`, `tablet`, `desk_phone` | type default `laptop` | new |
| Office equipment | `gh_office_equipment.py` | `multifunction_printer`, `floor_copier`, `document_scanner`, `over_ear_headphones`, `desktop_calculator`, `projector`, `paper_shredder`, `desktop_speaker` | type default `multifunction_printer` | new |
| Desk accessories | `gh_desk_accessory.py` | `notebook`, `hardcover_book`, `ring_binder`, `stack_of_books`, `pen_holder`, `desk_tray`, `mug`, `drinking_glass`, `water_bottle`, `stapler`, `tape_dispenser`, `sticky_notes` | type default `notebook` | new |

### 14 Restaurant — 5 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Banquettes and dining sets | `gh_corner_booth.py` | `straight_banquette`, `corner_booth`, `dining_set` | table_width, chair_count, type default `corner_booth` | existing; add `type` |
| Bar stools | `gh_bar_stool.py` | none | seat_height 750, width 400, depth 400 | new |
| Rectangular dining sets | `gh_rectangular_dining_set.py` | `bistro_rail`, `soft_ladder`, `split_back`, `timber_spindle`, `upholstered_arch`, `cross_back`, `twin_rails`, `high_slat`, `low_crescent`, `cushioned_panel` | table_width 1400, table_depth 800, chair_count 4, type default `bistro_rail` | new |
| Round dining sets | `gh_round_dining_set.py` | `cafe_disc`, `fluted_pedestal`, `banquet_drum` | radius 500, chair_count 4, type default `cafe_disc` | new |
| Bar tables | `gh_bar_table.py` | `window_rail`, `taper_counter`, `split_pier`, `soft_return`, `facet_bar`, `loop_frame`, `panel_bar`, `fork_trestle`, `drum_base`, `capsule_bar` | width 1800, depth 600, height 1100, type default `window_rail` | new |

The public corner-booth demo remains the starting special case of Banquettes and dining sets.

### 15 Lighting — 10 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Pendant lights | `gh_globe_pendant.py` | `single_globe`, `row_globes` | drop, globe_radius, spacing, count, type default `row_globes` | existing; add `type` |
| Recessed lights | `gh_recessed_light.py` | none | diameter 90, spacing 1200, count 4 | new |
| Surface-mounted lights | `gh_surface_light.py` | none | diameter 300, height 80 | new |
| Ceiling fans with lights | `gh_ceiling_fan.py` | none | diameter 1200, drop 400, blade_count 4 | new |
| Track lighting | `gh_track_light.py` | none | length 2000, head_count 4, drop 150 | new |
| Linear LED lights | `gh_linear_led.py` | none | length 1200, width 40, height 40 | new |
| Floor lamps | `gh_floor_lamp.py` | none | height 1600, shade_radius 200 | new |
| Table lamps | `gh_table_lamp.py` | none | height 500, shade_radius 150 | new |
| Wall lights | `gh_wall_light.py` | none | width 200, height 250, projection 150, mount_height 1800 | new |
| Bedside lighting | `gh_bedside_light.py` | none | height 450, shade_radius 120 | new |

### 16 Landscape — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Tree canopies | `gh_tree_canopy.py` | none | crown_radius 2500, height 8000 | new |
| Natural trees | `gh_twin_palms.py` | `palm`, `broadleaf`, `conifer` | height, type default `palm` | existing; add `type` |
| Indoor plants | `gh_indoor_plant.py` | none | height 800, pot_diameter 300 | new |

### 17 Vehicles — 8 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Passenger cars | `gh_electric_fastback.py` | `fastback`, `sedan`, `suv`, `hatchback` | length, width, height, type default `fastback` | existing; add `type` |
| Light commercial vehicles | `gh_light_commercial.py` | none | length 5400, width 1950, height 1900 | new |
| Motorcycles and bicycles | `gh_motorcycle_bicycle.py` | `motorcycle`, `bicycle` | length 2000 or 1800, height 1100, type default `bicycle` | new |
| Passenger transport | `gh_passenger_transport.py` | none | length 12000, width 2500, height 3200 | new |
| Trucks and logistics | `gh_truck.py` | none | length 8000, width 2500, height 3200 | new |
| Emergency and service vehicles | `gh_emergency_vehicle.py` | none | length 6000, width 2100, height 2400 | new |
| Accessible vehicles and wheelchairs | `gh_accessible_vehicle.py` | `accessible_car`, `wheelchair` | type default `wheelchair`; wheelchair width 700, depth 1100, height 900 | new |
| Parking layouts | `gh_parking_layout.py` | `p01_perpendicular`, `p02_wide_perpendicular`, `p03_wheel_stops`, `p04_parallel`, `p05_facing_rows`, `p06_back_to_back`, `p07_angled_60`, `p08_angled_45`, `p09_angled_30` | stall_width 2500, stall_depth 5000, aisle 6000, count 6, type default `p01_perpendicular` | new |

Parking layouts draw a simple row or pair of rows. They do not pack stalls inside a site boundary.

### 18 People — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| People | `gh_person.py` | see pose list below | height 1700, type default `walking_man` | new; `gh_female_cyclist.py` is the starting special case for type `bicycle` |

People `type` values:

`walking_man`, `trench_coat`, `polo_shirt`, `summer_dress`, `checking_phone`, `briefcase`, `carrying_folder`, `drawing_roll`, `phone_call`, `folded_arms`, `takeaway_cup`, `backpack`, `shopping_bags`, `reading_book`, `camera`, `teddy_bear`, `running_boy`, `school_bag`, `basketball`, `headphones`, `expectant_mother`, `stroller`, `grocery_bags`, `carrying_box`, `reaching_down`, `hands_behind_back`, `walking_stick`, `white_cane`, `wheelchair`, `rollator`, `male_runner`, `female_runner`, `water_bottle`, `sports_bag`, `bicycle`, `seated_man`, `crossed_legs`, `laptop`, `reading`, `seated_with_cane`

Each pose is a simplified block figure. Clothing names on a pose change silhouette mass only.

### 19 Animals — 1 family

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Animals | `gh_animal.py` | `walking_dog`, `resting_dog`, `walking_cat`, `resting_cat`, `walking_horse`, `standing_horse`, `blue_and_gold_macaw`, `hen`, `ewe`, `alpine_goat`, `holstein_cow`, `domestic_goose`, `sitting_rabbit`, `caged_canary` | height, type default `walking_horse` | new; `gh_walking_horse.py` is the starting special case for type `walking_horse` |

Height defaults by type: dog 600, cat 300, horse 2040, macaw 400, hen 400, ewe 800, goat 800, cow 1400, goose 700, rabbit 250, canary 120.

### 20 Hobbies and entertainment — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Music and accessories | `gh_music_instrument.py` | `upright_piano`, `baby_grand_piano`, `grand_piano`, `digital_piano`, `acoustic_guitar`, `drum_kit`, `piano_bench` | type default `baby_grand_piano` | new; `gh_baby_grand_piano.py` is the starting special case for type `baby_grand_piano` |
| Games and recreation | `gh_game_table.py` | `pool_table`, `carom_billiards_table`, `table_tennis`, `foosball_table`, `chess_table`, `air_hockey_table` | type default `pool_table`; pool 2240 x 1120 x 800 | new |
| Art and hobbies | `gh_art_table.py` | `a_frame_easel`, `drafting_table` | type default `drafting_table`; drafting 1200 x 800 x 750 | new |

### 21 Curtains and blinds — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Curtains and vertical blinds | `gh_curtain.py` | `wave_sheer_60`, `wave_drape_80`, `double_pinch_pleat`, `eyelet_curtain`, `tab_top_curtain`, `vertical_louvre_blind` | width 2400, height 2600, open True/False, type default `wave_drape_80` | new |
| Blinds and shades | `gh_blind.py` | `open_roller_blind`, `cassette_roller_blind`, `roman_blind`, `aluminium_venetian_blind`, `wood_venetian_blind`, `honeycomb_blind` | width 1200, height 1500, lowered True/False, type default `open_roller_blind` | new |
| Tieback drapes | `gh_tieback_drape.py` | `tieback_drapes`, `side_sweep_drape` | width 2400, height 2600, type default `tieback_drapes` | new |

Curtain `open` and blind `lowered` default to False when the wire is empty. The docstring tells the user to wire a Toggle when the open or lowered view is required.

### 22 Outdoor furniture — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Outdoor seating | `gh_outdoor_seat.py` | `slatted_dining_chair`, `sling_armchair`, `folding_bistro_chair`, `terrace_bar_chair`, `raked_lounge_chair`, `tub_lounge_chair`, `round_footstool`, `rail_loveseat`, `three_seat_sofa`, `corner_sectional` | type default `slatted_dining_chair` | new |
| Tables and benches | `gh_outdoor_table.py` | `round_bistro_table`, `slatted_dining_table`, `octagonal_dining_table`, `terrace_bar_table`, `cantilever_side_table`, `oval_coffee_table`, `picnic_table`, `plinth_bench`, `promenade_bench`, `garden_settee`, `urban_bench` | type default `slatted_dining_table` | new |
| Loungers, shade and accessories | `gh_outdoor_lounger.py` | `slatted_pool_lounger`, `reclining_sling_chair`, `twin_cushion_sunbed`, `round_daybed`, `canopy_daybed`, `garden_swing`, `octagonal_parasol`, `cantilever_parasol`, `deck_storage_box`, `outdoor_serving_cart` | type default `slatted_pool_lounger` | new |

### 23 Household equipment — 3 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Vacuum cleaners | `gh_vacuum.py` | `canister_vacuum`, `cordless_stick_vacuum`, `upright_vacuum`, `handheld_vacuum`, `robot_vacuum`, `self_emptying_robot_vacuum` | type default `upright_vacuum` | new |
| Cleaning and utility | `gh_cleaning_utility.py` | `flat_mop`, `bucket_with_wringer`, `broom_and_dustpan`, `twin_recycling_bin`, `three_tier_cart`, `three_step_ladder` | type default `three_step_ladder` | new |
| Indoor climate | `gh_indoor_climate.py` | `pedestal_fan`, `desk_fan`, `tower_fan`, `portable_air_conditioner`, `dehumidifier`, `air_purifier`, `wall_split_ac`, `oil_filled_radiator` | type default `pedestal_fan` | new |

### 24 Clothing and accessories — 5 families

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| Footwear | `gh_footwear.py` | `low_sneaker`, `oxford_shoe`, `high_heel`, `ankle_boot`, `tall_boot`, `slipper`, `sandal` | type default `low_sneaker` | new |
| Hanging clothes | `gh_hanging_clothes.py` | `dress_shirt`, `crew_neck_t_shirt`, `folded_trousers`, `suit_jacket`, `two_piece_suit`, `padded_jacket`, `long_overcoat`, `short_dress`, `long_dress`, `pleated_skirt` | type default `dress_shirt` | new |
| Folded clothing | `gh_folded_clothing.py` | `folded_t_shirt`, `folded_shirt`, `folded_sweater`, `folded_jeans`, `folded_towel` | type default `folded_t_shirt` | new |
| Accessories | `gh_clothing_accessory.py` | `baseball_cap`, `fedora`, `daypack`, `handbag`, `cabin_suitcase`, `rolled_belt` | type default `daypack` | new |
| Hangers | `gh_hanger.py` | `classic_hanger`, `clip_hanger` | type default `classic_hanger` | new |

### 25 Sheet elements — 5 families

These families return 2D drawing curves. See section 7.

| Family | File | Type values | Main inputs | Start |
| --- | --- | --- | --- | --- |
| North arrows | `gh_north_arrow.py` | `split_needle`, `compass_ring`, `open_cross`, `cardinal_points` | size 20, type default `split_needle` | new |
| Sections and elevations | `gh_section_head.py` | `straight_section`, `offset_section`, `section_head_and_tail`, `paired_section_heads`, `elevation_head`, `side_elevation_head`, `interior_elevations`, `view_direction` | size 12, type default `straight_section` | new |
| Levels and grids | `gh_level_grid.py` | `open_datum`, `finished_floor`, `spot_level`, `benchmark`, `grid_head`, `vertical_grid`, `paired_grid_heads`, `offset_grid` | size 10, type default `open_datum` | new |
| Details and drawing references | `gh_drawing_reference.py` | `circular_callout`, `rectangular_callout`, `revision_delta`, `drawing_title` | size 12, type default `circular_callout` | new |
| Metric scale bars | `gh_scale_bar.py` | `scale_1_20`, `scale_1_50`, `scale_1_100`, `scale_1_200`, `scale_1_500` | length on sheet, type default `scale_1_100` | new |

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

Each door family sits on the wall centreline. Plan shows the leaf, swing or slide path, and wall thickness. Front shows the leaf in elevation. `flip` reverses hinge side or slide direction. Empty width or height uses the family default. Door systems change motion by `type`: pocket leaves park in the wall, pivots rotate about an offset or centre pin, bifolds fold to one jamb.

### Windows

Each window family sits in a wall of `wall_thickness`. Fixed, PVC, and timber families keep a framed glazed rectangle; pane columns may scale with width, as the timber starting file already does. Casement leaves swing out in plan. Sliding panels overlap in plan. A transom family adds a top glazed band.

### Stairs, ramps, escalators, elevators, railings

Adjustable stairs keep the return-stair readout when `type` is `return`. Type `straight` is one flight: floor-to-floor is `(treads + 1) * rise`.

Spiral and helical types wind about a centre. Winder types replace a quarter or half landing with tapered treads. Floor-to-floor remains `(riser_count) * rise`.

Ramps keep slope percent and deck length. `two_runs` and `l_shaped` add a mid landing. `railings` adds posts and a handrail solid.

Escalator inclination stays an input. Parallel types place a second escalator beside the first. Glazed types add a thin side enclosure.

A single elevator is a car, shaft rectangle, and landing door. Arrays repeat cars by `type`: pair, lobby width, or hospital-bed car size.

Railings follow `type`: a level run, a stair string, or a ramp string. Post spacing is an input.

### Named-type families outside architecture

For appliances, ware, people, animals, hobbies, curtains, outdoor furniture, household, clothing, parking, laundry, washroom arrays, office devices, and restaurant named sets:

- `type` selects the block figure or layout
- Size inputs scale that figure; empty size uses the type default
- The geometry stays a readable massing symbol, not a product replica
- Plan, front, and side stay orthographic projections of the same solids

People type `bicycle` may reuse the cyclist starting geometry, then scale from `height`. Animals type `walking_horse` may reuse the horse starting geometry. Music type `baby_grand_piano` may reuse the piano starting geometry, including the lid-angle check that keeps open height near 1626 mm.

## 7. Sheet elements

Sheet-element families draw documentation symbols on the XY plane at `origin`, rotated by `rotation`. `flip` mirrors the symbol.

Outputs:

| Output | Meaning |
| --- | --- |
| `solids` | Empty list. No 3D mass is required |
| `plan` | The drawing curves |
| `front` | Empty list |
| `side` | Empty list |
| extra | Text strings or numbers the symbol needs, such as `label` |

Sizes are paper millimetres at 1:1 symbol scale. Scale bars also report the model length they represent at the chosen ratio. Labels stay simple curve outlines or Grasshopper text; they do not copy Adam title-block artwork.

## 8. Build order

Later implementation, not this spec, should follow this order:

1. Architecture: doors, windows, stairs, ramps, escalators, elevators, railings. Extend the five existing architecture scripts first, then add the new architecture families.
2. Interiors: entryway, living, kitchen, bedroom, bathroom, office, restaurant. Extend the existing sofa, bed, vanity, desk, chair, table, and booth scripts first.
3. Lighting. Extend the pendant starting file first.
4. Site and context: landscape, vehicles, people, animals, parking. Map palms, car, horse, and cyclist onto their families.
5. Named-item categories: hobbies, curtains, outdoor furniture, household, clothing. Map the piano onto Music and accessories.
6. Sheet elements.

Within a step, finish families that already have a starting script before writing new files.

## 9. Verification

For each future family script:

1. Run `python apps/grasshopper/gh_<name>.py`. The run must print `self-check passed`.
2. Self-check covers empty-wire defaults, type lookup, and any derived readout (counts, slopes, floor-to-floor, scale factors).
3. If Grasshopper reports `SyntaxErrorException`, compile that repo file with Rhino 7 IronPython before editing it.
4. Paste-test in Grasshopper is a separate step from the CPython self-check.

This spec itself has no generator to run.

## 10. Implementation note

This document specifies how to build one parametric family per named type. It does not add or change Grasshopper scripts. The 18 existing generators remain the starting special cases listed in section 4.

Out of scope after this spec:

- Tracing Adam drawings
- One generator per numbered catalog ID
- Baking, `.gh` files, or Rhino Editor sync
