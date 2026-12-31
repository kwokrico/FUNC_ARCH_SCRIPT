# -*- coding: utf-8 -*-
"""Level contours from mass(es) using a CSV or a standard floor-to-floor height.

Rhino 7 Python Editor (IronPython 2.7). Pick surface/polysurface masses; cut
World-Z contours onto layer CRV_Level. Does not delete the input.
"""
from __future__ import absolute_import, division, print_function

import csv

try:
    import rhinoscriptsyntax as rs
    import Rhino
    import scriptcontext as sc
    HAS_RHINO = True
except ImportError:
    HAS_RHINO = False
    rs = None
    Rhino = None
    sc = None

Z_TOL = 1e-9


def uniform_level_zs(z_min, z_max, f2f, tol=Z_TOL):
    """Inclusive start, step f2f, always include z_max if it is not already on a step."""
    if f2f <= 0.0 or z_max < z_min:
        return []
    zs = []
    z = z_min
    while z < z_max - tol:
        zs.append(z)
        z += f2f
    if not zs or abs(zs[-1] - z_max) > tol:
        zs.append(z_max)
    return zs


def csv_level_zs(z_min, heights):
    """One Z per row: start at z_min, accumulate all but the last height."""
    if not heights:
        return []
    zs = [z_min]
    z = z_min
    for height in heights[:-1]:
        z += height
        zs.append(z)
    return zs


def parse_csv_rows(text):
    """Parse 'name, height_mm' rows. Skip a header if height is not numeric."""
    if not text:
        return []
    if text.startswith("\xef\xbb\xbf"):
        text = text[3:]
    rows = []
    for parts in csv.reader(text.splitlines()):
        if len(parts) < 2:
            continue
        name = parts[0].strip()
        height_s = parts[1].strip()
        if not name:
            continue
        try:
            height = float(height_s)
        except ValueError:
            continue
        if height <= 0.0:
            continue
        rows.append((name, height))
    return rows


def average_floor_area(total, n):
    """total / n, or None if n is 0."""
    if n == 0:
        return None
    return total / float(n)


def manual_level_names(zs, z_max, tol=Z_TOL):
    """Level_01..; last name is Roof when that Z is z_max."""
    names = []
    count = len(zs)
    for i, z in enumerate(zs):
        if i == count - 1 and abs(z - z_max) <= tol:
            names.append("Roof")
        else:
            names.append("Level_{0:02d}".format(i + 1))
    return names


def _self_check_mass_levels():
    """Z stacking, CSV parse, names, and average area."""
    zs = uniform_level_zs(0.0, 40000.0, 4000.0)
    assert abs(zs[0] - 0.0) < 1e-9
    assert abs(zs[-1] - 40000.0) < 1e-9
    assert len(zs) == 11
    assert uniform_level_zs(0.0, 3500.0, 4000.0) == [0.0, 3500.0]
    assert uniform_level_zs(0.0, 8000.0, 4000.0) == [0.0, 4000.0, 8000.0]
    assert uniform_level_zs(0.0, 10.0, 0.0) == []
    assert uniform_level_zs(5.0, 1.0, 4000.0) == []

    heights = [5000.0, 4000.0, 4000.0]
    assert csv_level_zs(0.0, heights) == [0.0, 5000.0, 9000.0]
    assert csv_level_zs(100.0, [4500.0]) == [100.0]
    assert csv_level_zs(0.0, []) == []

    text = (
        "Level name, Floor to Floor Height\n"
        "G, 5000\n"
        "1, 4000\n"
        "2, 4000\n"
    )
    parsed = parse_csv_rows(text)
    assert parsed == [("G", 5000.0), ("1", 4000.0), ("2", 4000.0)]
    assert parse_csv_rows("") == []
    assert parse_csv_rows("bad\n") == []

    names = manual_level_names([0.0, 4000.0, 8000.0], 8000.0)
    assert names == ["Level_01", "Level_02", "Roof"]
    assert average_floor_area(300.0, 3) == 100.0
    assert average_floor_area(1.0, 0) is None


if HAS_RHINO:

    def ensure_layer(name):
        """Create layer if it does not exist."""
        if not rs.IsLayer(name):
            rs.AddLayer(name)

    def selection_z_range(obj_ids):
        """World-Z extent from the combined axis-aligned bounding box."""
        bbox = rs.BoundingBox(obj_ids)
        if not bbox:
            return None, None
        zs = [pt[2] for pt in bbox]
        return min(zs), max(zs)

    def contour_curves_at_z(brep, z):
        """Intersection curves of brep with World XY at Z."""
        plane = Rhino.Geometry.Plane(
            Rhino.Geometry.Point3d(0.0, 0.0, z),
            Rhino.Geometry.Vector3d.ZAxis)
        crvs = Rhino.Geometry.Brep.CreateContourCurves(brep, plane)
        if not crvs:
            return []
        return list(crvs)

    def planar_area(curves, tol):
        """Floor-plate area from planar breps (outer minus holes)."""
        if not curves:
            return 0.0
        breps = Rhino.Geometry.Brep.CreatePlanarBreps(curves, tol)
        if breps:
            total = 0.0
            for brep in breps:
                amp = Rhino.Geometry.AreaMassProperties.Compute(brep)
                if amp:
                    total += amp.Area
            return total
        total = 0.0
        for crv in curves:
            if crv is None or not crv.IsClosed:
                continue
            amp = Rhino.Geometry.AreaMassProperties.Compute(crv)
            if amp:
                total += amp.Area
        return total

    def add_level_curves(curves, layer_name, object_name):
        """Add contour curves to the doc on layer_name."""
        ids = []
        for crv in curves:
            cid = sc.doc.Objects.AddCurve(crv)
            if cid:
                rs.ObjectLayer(cid, layer_name)
                rs.ObjectName(cid, object_name)
                ids.append(cid)
        return ids

    def generate_mass_levels():
        obj_ids = rs.GetObjects(
            "Select mass(es)",
            rs.filter.surface | rs.filter.polysurface)
        if not obj_ids:
            return

        z_min, z_max = selection_z_range(obj_ids)
        if z_min is None:
            print("Could not read bounding box")
            return

        mode = rs.GetString("Level source (C=CSV, M=Manual)", "M", ["C", "M"])
        if mode is None:
            return
        mode = mode.strip().upper()

        unit_scale = rs.UnitScale(2, rs.UnitSystem())

        if mode.startswith("C"):
            path = rs.OpenFileName(
                "Select level CSV (name, height mm)",
                "CSV (*.csv)|*.csv||")
            if not path:
                return
            try:
                with open(path, "r") as handle:
                    text = handle.read()
            except IOError as exc:
                print("Could not read CSV: {0}".format(exc))
                return
            rows = parse_csv_rows(text)
            if not rows:
                print("No level rows in CSV")
                return
            names = [row[0] for row in rows]
            heights = [row[1] * unit_scale for row in rows]
            zs = csv_level_zs(z_min, heights)
        else:
            FLOOR_TO_FLOOR_MM = 4000.0
            f2f = rs.GetReal(
                "Standard floor-to-floor height",
                FLOOR_TO_FLOOR_MM * unit_scale)
            if f2f is None or f2f <= 0.0:
                return
            zs = uniform_level_zs(z_min, z_max, f2f)
            names = manual_level_names(zs, z_max)

        if not zs:
            print("No levels to contour")
            return

        breps = []
        for obj_id in obj_ids:
            brep = rs.coercebrep(obj_id)
            if brep and brep.Faces.Count > 0:
                breps.append(brep)
        if not breps:
            print("No valid mass breps")
            return

        layer_name = "CRV_Level"
        ensure_layer(layer_name)
        tol = sc.doc.ModelAbsoluteTolerance
        total_area = 0.0
        rs.EnableRedraw(False)
        try:
            for z, name in zip(zs, names):
                level_crvs = []
                for brep in breps:
                    level_crvs.extend(contour_curves_at_z(brep, z))
                if not level_crvs:
                    continue
                joined = Rhino.Geometry.Curve.JoinCurves(level_crvs, tol)
                if joined:
                    level_crvs = list(joined)
                add_level_curves(level_crvs, layer_name, name)
                total_area += planar_area(level_crvs, tol)
        finally:
            rs.EnableRedraw(True)

        n_levels = len(zs)
        avg = average_floor_area(total_area, n_levels)
        avg_text = "{0:.2f}".format(avg) if avg is not None else "n/a"
        summary = (
            "Number of Levels: {0}\n"
            "Total Area: {1:.2f}\n"
            "Average Floor Area: {2}"
        ).format(n_levels, total_area, avg_text)
        print(summary)
        rs.MessageBox(summary, 0, "Mass Levels")


def main():
    _self_check_mass_levels()
    print("mass levels self-check passed")
    if HAS_RHINO:
        generate_mass_levels()


if __name__ == "__main__":
    main()
