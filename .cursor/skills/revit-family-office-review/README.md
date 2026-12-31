# Revit Family Standardization Skill v2

This package defines a review-only-default skill for millimetre-based, professional, adaptable, schedulable Revit families.

Start with `SKILL.md`. It owns routing and loads the core rules, matching behavior profiles, and one primary category module. Use `config/module_manifest.yaml` to verify package coverage. Use `core/mcp_inspection_commands.md` for the read-only inspection map, `contracts/finding.schema.yaml` for machine-readable findings, and `validation/package_audit.md` before redistribution.

This package is a written guidance skill. It does not include a Revit API executable or a universal inspection runner. It relies on the connected Revit MCP endpoint and explicitly labels unavailable operations as `Not exposed`.
