# Router

The root `SKILL.md` owns routing. This file provides the routing table.

| Evidence | Behavior profile |
|---|---|
| Wall host or wall opening | wall_hosted |
| Face placement | face_based |
| Work plane placement | work_plane_based |
| Level association | level_based |
| Editable nested family or family instance | nested_families |
| Symbolic lines, masking region, or detail-only geometry | symbolic_2d |
| Connector element | connector_based |
| Product dimensions, formulas, or configurable types | parametric_product |
| Planting or site category | site_and_planting |
| Mass category or conceptual mass behavior | mass_and_conceptual |
| Generic Model category or unclear category | generic_model |

Load every behavior profile supported by evidence and exactly one primary category module. If evidence is unavailable, mark the profile as requiring human verification. Do not load every category module at once.
