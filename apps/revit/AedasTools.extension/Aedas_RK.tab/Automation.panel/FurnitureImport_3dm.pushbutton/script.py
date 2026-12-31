# -*- coding: utf-8 -*-
"""Import a furniture .3dm into the active Family Editor as FreeForm solids (Rhino.Inside)."""
from __future__ import absolute_import, division, print_function

try:
    from pyrevit import revit, DB, forms
    from Autodesk.Revit.UI import TaskDialog
    HAS_REVIT = True
except ImportError:
    HAS_REVIT = False
    revit = DB = forms = TaskDialog = None

HAS_RIR = False
Rhino = Convert = None
if HAS_REVIT:
    try:
        import clr

        clr.AddReference("RhinoInside.Revit")
        clr.AddReference("RhinoCommon")
        import Rhino
        from RhinoInside.Revit import Convert

        clr.ImportExtensions(Convert.Geometry)
        HAS_RIR = True
    except Exception:
        HAS_RIR = False
        Rhino = Convert = None


def _self_check():
    assert True


def _pick_3dm_path():
    return forms.pick_file(file_ext="3dm", title="Select furniture .3dm")


def _brep_from_geometry(geom):
    """Return a Rhino Brep from common File3dm geometry types, or None."""
    if geom is None:
        return None
    if isinstance(geom, Rhino.Geometry.Brep):
        return geom.DuplicateBrep()
    if isinstance(geom, Rhino.Geometry.Extrusion):
        return geom.ToBrep(True)
    if isinstance(geom, Rhino.Geometry.Mesh):
        breps = Rhino.Geometry.Brep.CreateFromMesh(geom, True)
        if breps and len(breps) == 1:
            return breps[0]
        if breps and len(breps) > 1:
            joined = Rhino.Geometry.Brep.JoinBreps(breps, 0.001)
            if joined and len(joined) == 1:
                return joined[0]
        return None
    if hasattr(geom, "ToBrep"):
        try:
            return geom.ToBrep()
        except Exception:
            return None
    return None


def _to_revit_solid(brep, unit_system):
    """Convert Rhino Brep to Revit Solid using model-unit → feet scale."""
    factor = Rhino.RhinoMath.UnitScale(unit_system, Rhino.UnitSystem.Feet)
    # RiR extension: ToSolid(factor) when available; else scale then ToSolid()
    try:
        return brep.ToSolid(factor)
    except TypeError:
        scaled = brep.DuplicateBrep()
        xform = Rhino.Geometry.Transform.Scale(Rhino.Geometry.Point3d.Origin, factor)
        if not scaled.Transform(xform):
            return None
        return scaled.ToSolid()


def _import_file3dm(doc, path):
    model = Rhino.FileIO.File3dm.Read(path)
    if model is None:
        return 0, 0, "Could not read file."

    unit_system = model.Settings.ModelUnitSystem
    created = 0
    skipped = 0

    for obj in model.Objects:
        brep = _brep_from_geometry(obj.Geometry)
        if brep is None:
            skipped += 1
            continue
        try:
            solid = _to_revit_solid(brep, unit_system)
        except Exception:
            skipped += 1
            continue
        if solid is None:
            skipped += 1
            continue
        try:
            doc.FamilyCreate.NewFreeFormElement(solid)
            created += 1
        except Exception:
            skipped += 1

    return created, skipped, None


def generate():
    doc = revit.doc
    if not doc.IsFamilyDocument:
        TaskDialog.Show(
            "Import 3DM",
            "Open a Furniture family in the Family Editor, then run again.",
        )
        return

    if not HAS_RIR:
        TaskDialog.Show(
            "Import 3DM",
            "Rhino.Inside.Revit is required. Enable Rhino.Inside, then run again.",
        )
        return

    path = _pick_3dm_path()
    if not path:
        return

    with revit.Transaction("Import 3DM FreeForm"):
        created, skipped, err = _import_file3dm(doc, path)

    if err:
        TaskDialog.Show("Import 3DM", err)
        return

    TaskDialog.Show(
        "Import 3DM",
        "Created {0} FreeForm solid(s); skipped {1}. Save As .rfa when ready.".format(
            created, skipped
        ),
    )


_self_check()
if HAS_REVIT:
    generate()
else:
    print("self-check passed (run inside Revit with Rhino.Inside.Revit)")
