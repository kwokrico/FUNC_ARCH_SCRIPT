# Inspection procedure

Use these read-only procedures when the connected Revit MCP exposes the corresponding tool.

1. Call application discovery and confirm a Revit endpoint with an active RFA.
2. Read document metadata and record title, path, Revit version, family-document status, modification state, active view, and display units.
3. Read categories and families to identify the primary category, nested families, and editable nested content.
4. Query elements without a category filter, then query the primary category separately.
5. Read representative elements with type parameters included.
6. Read types, materials, views, connectors, and warnings where the endpoint exposes them.
7. Capture the active view and any relevant plan, elevation, section, or 3D views for render-assisted checks.
8. Mark Family Editor formulas, reference constraints, nested associations, and imported geometry as not exposed when the available tools cannot verify them.

Do not call a write tool during review-only mode. After a write timeout, inspect the document before retrying because the transaction may have completed.

## Minimum evidence

A review cannot reach Pass without document identity, category, unit evidence, warning evidence, composition evidence, and a stated limitation list. A known-dimension measurement is required for a scale verdict.
