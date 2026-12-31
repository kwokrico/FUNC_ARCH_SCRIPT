---
name: revit-family-office-review
description: Review and standardize loadable Revit families using evidence-based routing, category modules, behavior profiles, and validation gates.
---

# Revit Family Office Review

Review-first framework for professional Revit family QA and standardization.

Start in review-only mode. Confirm the RFA is connected, record identity and units, verify millimetre scale with a known dimension, inventory composition and parameters, route to matching behavior profiles and one category module, then issue evidence-based findings with severity and verdict.

Preserve the source before upgrade or edit risk. Editing requires approval, a working copy, small transactions, inspection after major changes, and validation before release.

Never invent parameters, formulas, dimensions, ratings, or classifications. Use evidence labels Observed, Measured, Inferred, Not exposed, or Requires human verification.

## Routing sequence

Routing happens in this file before detailed modules are loaded.

1. Read active Revit document metadata.
2. Confirm that the document is a loadable RFA. Apply scope rules to projects, in-place families, system families, and unsupported content.
3. Identify the primary Revit category from document metadata and category inventory.
4. Identify behavior signals from the family structure and exposed elements.
   - Wall host or wall opening indicates `wall_hosted`.
   - Face or work-plane placement indicates `face_based` or `work_plane_based`.
   - Level association indicates `level_based`.
   - Loaded editable families or family instances indicate `nested_families`.
   - Symbolic lines, masking regions, or detail-only content indicate `symbolic_2d`.
   - Connector elements indicate `connector_based`.
   - Site, planting, or mass categories indicate their corresponding profiles.
   - Parametric dimensions, formulas, or product configurations indicate `parametric_product`.
5. Load the core rules and every matching behavior profile.
6. Load exactly one primary category module.
7. Use `generic_models` as the category fallback when the category is unclear or unsuitable.
8. Run selected module checks and record the routing decision in the report.

Routing must be evidence-based. If a signal is not exposed, record the profile as `Requires human verification`. Do not load all category modules for one review.

The report must include the primary category, loaded behavior profiles, category module, evidence for each routing decision, modules considered but not loaded, and routing uncertainty.

## Module loading

Read `config/module_manifest.yaml` first. Then read every file under `core` listed by the manifest, the matching files under `behavior_profiles`, and exactly one file under `categories`. Read `contracts/finding.schema.yaml`, the selected report template, and the applicable validation files before issuing a verdict.

Do not summarize a module from its filename. Read its contents before applying it.
