#!/usr/bin/env python3
"""Parametric, millimetre-based acrylic enclosure. See README.md before ordering."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

import cadquery as cq
import ezdxf
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
W, L, T, R = 30.0, 48.0, 2.0, 3.0
HOLES = [(3.0, 3.0), (27.0, 3.0), (3.0, 45.0), (27.0, 45.0)]
HOLE_D = 2.4
BUTTONS = [(10.78, 11.16137036), (19.13, 11.16137036)]
TOUCH = (15.0, 38.0)
RF_RECT = (12.5, 22.0, 22.5, 28.5)
BOARD_SLOT = (5.6, 2.1, 24.4, 26.4)
SPECS = {
    "01_base": {"quantity": 1, "z": 0, "title": "Base"},
    "02_support": {"quantity": 1, "z": 2, "title": "PCB support"},
    "03_locator": {"quantity": 1, "z": 4, "title": "PCB locator"},
    "04_upper_spacer_qty2": {"quantity": 2, "z": 6, "title": "Upper spacer x2"},
    "05A_lid_external_TTP223": {"quantity": 1, "z": 10, "title": "A: external TTP223"},
    "05B_lid_native_capacitive": {"quantity": 1, "z": 10, "title": "B: native capacitive"},
    "06_native_electrode_carrier": {"quantity": 1, "z": 7.8, "title": "B: insulating carrier"},
}


def rect_cut(shape, box, radius=0.0):
    x0, y0, x1, y1 = box
    tool = cq.Workplane("XY").box(x1-x0, y1-y0, T+2, centered=(False, False, False)).translate((x0, y0, -1))
    if radius:
        tool = tool.edges("|Z").fillet(radius)
    return shape.cut(tool)


def circle_cut(shape, center, diameter):
    tool = cq.Workplane("XY").center(*center).circle(diameter/2).extrude(T+2).translate((0, 0, -1))
    return shape.cut(tool)


def blank():
    shape = cq.Workplane("XY").box(W, L, T, centered=(False, False, False)).edges("|Z").fillet(R)
    for point in HOLES:
        shape = circle_cut(shape, point, HOLE_D)
    return shape


def make_panels():
    base = blank()
    # Supports the edge of the 1.6 mm PCB at z=4; no load is applied to components.
    support = rect_cut(blank(), (6.8, 3.3, 23.2, 25.2), .6)
    support = rect_cut(support, (6.4, 29.5, 23.6, 46.4), .6)
    locator = rect_cut(blank(), BOARD_SLOT, .6)
    upper = rect_cut(blank(), (6.1, 2.0, 23.9, 26.8), .6)
    for name, shape in [("locator", locator), ("upper", upper)]:
        shape = rect_cut(shape, (8.0, -1.0, 22.0, 5.0))  # 14 mm USB cable mouth.
        shape = rect_cut(shape, (6.4, 29.5, 23.6, 46.4), .6)
        shape = rect_cut(shape, (7.0, 25.0, 11.0, 34.0), .5)  # Wires pass on the antenna's left.
        if name == "locator":
            locator = shape
        else:
            upper = shape
    lids = []
    for native in (False, True):
        lid = blank()
        for point in BUTTONS:
            lid = circle_cut(lid, point, 5.5)
        lid = rect_cut(lid, RF_RECT, .8)
        if native:
            lid = circle_cut(lid, TOUCH, 10.0)
        else:
            # Under the module's three solder pads; board is mounted outside, no headers.
            lid = rect_cut(lid, (20.7, 34.2, 24.0, 41.8), .6)
        lids.append(lid)
    carrier = cq.Workplane("XY").box(16, 16, T, centered=(False, False, False)).edges("|Z").fillet(1)
    carrier = rect_cut(carrier, (-1, 6.8, 3.0, 9.2), .3)
    return dict(zip(SPECS, [base, support, locator, upper, lids[0], lids[1], carrier]))


def placed_panels(panels, native=False, explode=0):
    keys = ["01_base", "02_support", "03_locator", "04_upper_spacer_qty2", "04_upper_spacer_qty2",
            "05B_lid_native_capacitive" if native else "05A_lid_external_TTP223"]
    for index, key in enumerate(keys):
        yield f"layer_{index}_{key}", panels[key].translate((0, 0, index*(T+explode)))
    if native:
        # 0.1 mm copper + 0.1 mm adhesive are represented in the fit envelope.
        yield "native_carrier", panels["06_native_electrode_carrier"].translate((7, 30, 7.8+5*explode))


def board_transform(shape):
    # Manufacturer coordinates: PCB -1.6 <= z <= 0, USB faces +Y.
    return shape.rotate((0, 0, 0), (0, 0, 1), 180).translate((24, 26, 5.6))


def bbox(shape):
    shape = shape.val() if isinstance(shape, cq.Workplane) else shape
    bound = Bnd_Box()
    # Ignore triangulation and meshing tolerances: manufacturing dimensions are analytic.
    BRepBndLib.AddOptimal_s(shape.wrapped, bound, False, False)
    x0, y0, z0, x1, y1, z1 = bound.Get()
    return {"min": [x0, y0, z0], "max": [x1, y1, z1], "size": [x1-x0, y1-y0, z1-z0]}


def references(path):
    raw = cq.importers.importStep(str(path))
    actual = board_transform(raw)
    b = bbox(actual)
    # Prevent measuring an accidentally imported headered or differently sized model.
    assert 17.9 < b["size"][0] < 18.2, b
    assert 24.0 < b["size"][1] < 25.0, b
    assert 4.7 < b["min"][2] + 0.8 < 5.0, b
    return actual, {"url": "https://files.waveshare.com/wiki/ESP32-S3-Zero/ESP32-S3-Zero_v2-138eb3753cf14afa3252058c380ca416.stp",
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bounds_in_case_mm": b,
                    "transform": "rotate Z 180 degrees, then translate (24,26,5.6) mm"}


def export_dxf(shape, path):
    # Only ONE planar face: no duplicate lines from top and bottom surfaces.
    face = shape.faces(">Z").val()
    wires = cq.Workplane("XY").newObject(list(face.Wires())).translate((0, 0, -T))
    cq.exporters.export(wires, str(path), exportType="DXF")
    doc = ezdxf.readfile(path)
    doc.units = ezdxf.units.MM
    doc.header["$MEASUREMENT"] = 1
    for ent in doc.modelspace():
        ent.dxf.layer = "CUT"
    if "CUT" not in doc.layers:
        doc.layers.new("CUT", dxfattribs={"color": 1})
    doc.saveas(path)


def check_dxf(path):
    doc = ezdxf.readfile(path)
    audit = doc.audit()
    assert not audit.has_errors, str(path)
    assert doc.units == ezdxf.units.MM
    degree = {}
    for ent in doc.modelspace():
        kind = ent.dxftype()
        assert kind in ("LINE", "ARC", "CIRCLE", "LWPOLYLINE", "SPLINE", "ELLIPSE"), kind
        if kind == "CIRCLE":
            continue
        if kind == "LWPOLYLINE" and ent.closed:
            continue
        if kind == "LINE":
            endpoints = (ent.dxf.start, ent.dxf.end)
        elif kind == "ARC":
            endpoints = (ent.start_point, ent.end_point)
        elif kind == "SPLINE":
            assert ent.closed, "Open spline"
            continue
        elif kind == "ELLIPSE":
            from math import tau
            assert abs(ent.dxf.end_param-ent.dxf.start_param-tau) < 1e-5
            continue
        else:
            raise AssertionError(f"Open {kind}")
        for p in endpoints:
            k = (round(p.x, 4), round(p.y, 4))
            degree[k] = degree.get(k, 0)+1
    assert all(v == 2 for v in degree.values()), (path.name, degree)
    return {"file": path.name, "entities": len(doc.modelspace()), "audit_errors": 0, "closed_contours": True, "units": "mm"}


def touch_reference(native):
    if native:
        return cq.Workplane("XY").center(*TOUCH).circle(7).extrude(.1).translate((0, 0, 9.9))
    # Module is only an envelope, not a specific manufacturer's exact component model.
    return cq.Workplane("XY").box(15, 11, 1, centered=(False, False, False)).translate((7.5, 32.5, 12.1))


def check_geometry(panels, board):
    report = {"parts": [], "dxf": [], "variants": {}, "physical_tested": False}
    for key, part in panels.items():
        shape = part.val()
        assert shape.isValid() and len(part.solids().vals()) == 1, key
        b = bbox(part)
        assert abs(b["size"][2]-T) < 1e-5, (key, b)
        assert abs(b["size"][0]-(16 if key.startswith("06") else W)) < 1e-5
        assert abs(b["size"][1]-(16 if key.startswith("06") else L)) < 1e-5
        report["parts"].append({"name": key, "valid_solid": True, "volume_mm3": shape.Volume(), "bounds": b})
        report["dxf"].append(check_dxf(OUT/"cut"/(key+".dxf")))
    for native in (False, True):
        items = list(placed_panels(panels, native))
        collisions = []
        for name, panel in items:
            volume = panel.intersect(board).val().Volume()
            assert volume < 1e-5, (name, volume)
            collisions.append({"part": name, "board_intersection_mm3": volume})
        for i, (n1, p1) in enumerate(items):
            for n2, p2 in items[i+1:]:
                volume = p1.intersect(p2).val().Volume()
                assert volume < 1e-5, (n1, n2, volume)
        # Verify intended through-holes remain open at all six layers.
        for _, panel in items[:6]:
            for h in HOLES:
                probe = cq.Workplane("XY").center(*h).circle(HOLE_D/2-.05).extrude(13)
                assert panel.intersect(probe).val().Volume() < 1e-5
        report["variants"]["native" if native else "TTP223"] = {
            "body_mm": [W, L, 12], "collisions": collisions,
            "panel_pair_collisions": 0, "all_M2_holes_aligned": True,
            "nominal_PCB_XY_clearance_each_side_mm": .4,
            "USB_mouth_mm": [14, 6], "button_access_hole_diameter_mm": 5.5,
            "external_module_exact_fit_verified": False,
        }
    return report


def assembly(panels, board, native, exploded=False):
    asm = cq.Assembly(name="FIDO_native" if native else "FIDO_TTP223")
    for index, (name, part) in enumerate(placed_panels(panels, native, 7 if exploded else 0)):
        color = cq.Color(.65, .84, .92, .65) if index % 2 == 0 else cq.Color(.8, .91, .96, .65)
        asm.add(part, name=name, color=color)
    asm.add(board.translate((0, 0, 14)) if exploded else board,
            name="official_board_reference", color=cq.Color(.1, .25, .55))
    touch = touch_reference(native)
    if exploded:
        touch = touch.translate((0, 0, 35))
    asm.add(touch, name="copper_electrode" if native else "TTP223_ENVELOPE_reference_only",
            color=cq.Color(.8, .42, .17) if native else cq.Color(.6, .1, .1))
    return asm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True, help="Official unheadered board STEP")
    args = parser.parse_args()
    for name in ("cut", "step", "mesh", "preview"):
        (OUT/name).mkdir(parents=True, exist_ok=True)
    panels = make_panels()
    board, ref = references(args.reference)
    for key, panel in panels.items():
        export_dxf(panel, OUT/"cut"/(key+".dxf"))
        cq.exporters.export(panel, str(OUT/"step"/(key+".step")))
    for native, suffix in [(False, "A_TTP223"), (True, "B_native")]:
        assembly(panels, board, native).save(str(OUT/"step"/("assembly_"+suffix+".step")))
    assembly(panels, board, True, True).save(str(OUT/"step"/"exploded_B_native.step"))
    # Separate local-coordinate meshes for deterministic rendering, not manufacturing.
    for key, panel in panels.items():
        cq.exporters.export(panel, str(OUT/"mesh"/(key+".stl")), tolerance=.03, angularTolerance=.1)
    for index, solid in enumerate(board.solids().vals()):
        cq.exporters.export(solid, str(OUT/"mesh"/f"board_{index:03}.stl"), tolerance=.03, angularTolerance=.1)
    cq.exporters.export(touch_reference(True), str(OUT/"mesh"/"copper.stl"))
    cq.exporters.export(touch_reference(False), str(OUT/"mesh"/"TTP223_envelope.stl"))
    report = check_geometry(panels, board)
    report["reference"] = ref
    report["spec"] = {"body_mm": [W, L, 12], "stock_thickness_mm": T, "holes_xy_mm": HOLES,
                      "M2_clearance_diameter_mm": HOLE_D, "button_centers_xy_mm": BUTTONS,
                      "antenna_window_xy_mm": RF_RECT, "touch_center_xy_mm": TOUCH,
                      "quantities_for_both_lids": {k: v["quantity"] for k, v in SPECS.items()}}
    (OUT/"validation.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({"valid_solids": len(panels), "closed_dxf_files": len(report["dxf"]),
                      "board_collisions": 0, "output": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()
