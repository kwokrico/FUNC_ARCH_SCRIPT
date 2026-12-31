# Parameter policy

Use English PascalCase names. Map office groups to exact Revit built-in or Forge group IDs with a Revit-version fallback. Shared parameters are required for office-wide schedule fields, tags, and cross-family fields. Family parameters are preferred for internal geometry drivers. Preserve built-in parameters and existing shared GUIDs.

Controlled choices should use approved type selectors, nested-family type selectors, or guarded integer or text controls. Avoid independent Boolean controls that allow invalid combinations.
