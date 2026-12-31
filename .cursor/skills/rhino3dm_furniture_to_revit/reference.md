# Legacy: Family Editor AABB extrusions

**Legacy / no-RiR only.** Default skill path is `FurnitureImport_3dm` (Rhino.Inside → FreeForm). Use this file when generating `FurnitureRebuild_<ShortName>` CPython 3 buttons without RiR.

Use with an **already open** family document (`revit.doc.IsFamilyDocument`). Do not call `NewFamilyDocument` in v1.

## Units

- Part sizes in the pushbutton are millimetres (`*_MM`, `PARTS_MM`).
- Revit API lengths are **feet**: multiply by `MM_TO_FT = 1.0 / 304.8`.

## One AABB → one extrusion

For a box `(xmin, ymin, zmin, xmax, ymax, zmax)` in mm (origin-normalized):

1. Convert all six values to feet.
2. Sketch plane: horizontal plane at `zmin_ft` (normal `XYZ.BasisZ`, origin `(0, 0, zmin_ft)`).
3. Profile: closed rectangle in that plane using `(xmin, ymin)` → `(xmax, ymin)` → `(xmax, ymax)` → `(xmin, ymax)` → close (all Z = 0 in sketch space; plane carries height).
4. Extrusion end = `zmax_ft - zmin_ft` (positive solid).

```python
def _extrude_aabb_mm(doc, xmin, ymin, zmin, xmax, ymax, zmax):
    x0, y0, z0 = xmin * MM_TO_FT, ymin * MM_TO_FT, zmin * MM_TO_FT
    x1, y1, z1 = xmax * MM_TO_FT, ymax * MM_TO_FT, zmax * MM_TO_FT
    height = z1 - z0
    if height <= 0.0 or x1 <= x0 or y1 <= y0:
        return None

    plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0.0, 0.0, z0))
    sketch_plane = DB.SketchPlane.Create(doc, plane)

    def pt(x, y):
        return DB.XYZ(x, y, 0.0)

    curve_arr = DB.CurveArray()
    curve_arr.Append(DB.Line.CreateBound(pt(x0, y0), pt(x1, y0)))
    curve_arr.Append(DB.Line.CreateBound(pt(x1, y0), pt(x1, y1)))
    curve_arr.Append(DB.Line.CreateBound(pt(x1, y1), pt(x0, y1)))
    curve_arr.Append(DB.Line.CreateBound(pt(x0, y1), pt(x0, y0)))

    curves = DB.CurveArrArray()
    curves.Append(curve_arr)
    return doc.FamilyCreate.NewExtrusion(True, curves, sketch_plane, height)
```

Call only inside `with revit.Transaction("..."):`.

## Gate

```python
if not revit.doc.IsFamilyDocument:
    TaskDialog.Show("Furniture rebuild", "Open a family in the Family Editor first.")
    return
```

## Common mistakes

- Building solids in a **project** document
- Passing millimetre numbers straight into `XYZ` / `NewExtrusion`
- Missing `#! python3` → IronPython (AABB path needs CPython 3)
- Importing `pyrevit.forms` under CPython
- Using this AABB path when RiR FreeForm import is available
- Extruding with zero or negative height (bad AABB after normalize)
- Forgetting a Transaction around `FamilyCreate` calls
