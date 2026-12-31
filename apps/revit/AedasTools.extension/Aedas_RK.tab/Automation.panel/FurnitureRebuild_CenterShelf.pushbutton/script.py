#! python3
# -*- coding: utf-8 -*-
"""Rebuild Center Shelf parts as Family Editor extrusions from named AABBs."""
from __future__ import absolute_import, division, print_function

try:
    from pyrevit import revit, DB
    from Autodesk.Revit.UI import TaskDialog
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = TaskDialog = None

MM_TO_FT = 1.0 / 304.8

# Overall envelope after origin normalize (from Center Shelf.3dm)
WIDTH_MM = 903.068
DEPTH_MM = 400.0
HEIGHT_MM = 1000.0

# Each part: (role, xmin, ymin, zmin, xmax, ymax, zmax) in mm, origin-normalized
PARTS_MM = (
    ("part_0", 0.0, 0.0, 0.0, 903.068, 400.0, 1000.0),
    ("part_1", 25.0, 20.0, 341.667, 878.068, 375.0, 366.667),
    ("part_2", 25.0, 20.0, 658.333, 878.068, 375.0, 683.333),
)


def _self_check():
    assert abs(1100.0 * MM_TO_FT - 3.6089) < 1e-3
    assert WIDTH_MM > 0.0 and DEPTH_MM > 0.0 and HEIGHT_MM > 0.0
    assert PARTS_MM
    for role, xmin, ymin, zmin, xmax, ymax, zmax in PARTS_MM:
        assert xmax > xmin and ymax > ymin and zmax > zmin, role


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


def generate():
    doc = revit.doc
    if not doc.IsFamilyDocument:
        TaskDialog.Show(
            "Furniture rebuild",
            "Open a Furniture family in the Family Editor, then run again.",
        )
        return
    with revit.Transaction("Furniture rebuild extrusions"):
        for role, xmin, ymin, zmin, xmax, ymax, zmax in PARTS_MM:
            _extrude_aabb_mm(doc, xmin, ymin, zmin, xmax, ymax, zmax)
    roles = ", ".join(p[0] for p in PARTS_MM)
    TaskDialog.Show(
        "Furniture rebuild",
        "Created {0} AABB extrusion(s) ({1}). "
        "All parts are AABB approximations of Breps. "
        "Save As .rfa when ready.".format(len(PARTS_MM), roles),
    )


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed")
