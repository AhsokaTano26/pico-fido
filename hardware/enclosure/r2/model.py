#!/usr/bin/env python3
"""R2 PMMA enclosure: user-specified 23.5 mm square module, face exposed."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

import cadquery as cq
import ezdxf
from ezdxf.math import Matrix44

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import generate as r1

OUT = ROOT / "output"
W, L, T = 34., 60., 2.
HOLES = [(3., 3.), (31., 3.), (3., 57.), (31., 57.)]
BUTTONS = [(x+2, y) for x, y in r1.BUTTONS]
RF_RECT = tuple(v+2 if i in (0, 2) else v for i, v in enumerate(r1.RF_RECT))
TOUCH = (17., 43.)
MODULE_XY = (5.25, 31.25)
MODULE_SIZE = 23.5
MODULE_PCB_THICKNESS = 1.6  # Provisional; not supplied or measured by the user.
MODULE_FACE_Z = 11.9
MODULE_BOTTOM_Z = MODULE_FACE_Z-MODULE_PCB_THICKNESS
MODULE_WINDOW = (5.05, 31.05, 28.95, 54.95)
# Three .6 mm OD clearance paths, entirely below the module PCB.
# Pad coordinates are provisional photo-layout positions, not measured module dimensions.
BOTTOM_WIRE_PATHS = [[(x, 33.25, 9.3), (x, 31.7, 8.8), (10.+i, 30.3, 8.8),
                      (10.+i, 26.5, 7.)] for i, x in enumerate((14.46, 17., 19.54))]
WIRE_CLEARANCE_D = .6
HOLE_D = 2.4
SPECS = {
    "01_base": {"z": 0, "title": "Base"},
    "02_pcb_support": {"z": 2, "title": "PCB support"},
    "03_pcb_locator": {"z": 4, "title": "PCB locator"},
    "04_upper_clearance": {"z": 6, "title": "Upper clearance"},
    "05_module_edge_support": {"z": 8, "title": "Module edge support"},
    "06A_lid_inset_TTP223": {"z": 10, "title": "A: inset 23.5 mm TTP223"},
    "06B_lid_native_capacitive": {"z": 10, "title": "B: native capacitive"},
    "07_native_electrode_carrier": {"z": 7.8, "title": "B: insulating carrier"},
}
for info in SPECS.values():
    info["quantity"] = 1


def box(size, origin):
    return cq.Workplane("XY").box(*size, centered=(False, False, False)).translate(origin)


def blank():
    part = box((W, L, T), (0, 0, 0)).edges("|Z").fillet(3)
    for point in HOLES:
        part = r1.circle_cut(part, point, HOLE_D)
    return part


def make_panels():
    base = blank()
    support = r1.rect_cut(blank(), (8.8, 3.3, 25.2, 25.2), .6)
    support = r1.rect_cut(support, (4.7, 30.5, 29.3, 55.5), .6)
    locator = r1.rect_cut(blank(), (7.6, 2.1, 26.4, 26.4), .6)
    clearance = r1.rect_cut(blank(), (8.1, 2., 25.9, 26.8), .6)
    ledge = r1.rect_cut(blank(), (8.1, 2., 25.9, 26.8), .6)
    shaped = []
    for index, part in enumerate((locator, clearance, ledge)):
        part = r1.rect_cut(part, (10., -1., 24., 5.))
        rear = (7.25, 33.25, 26.75, 52.75) if index == 2 else (4.7, 30.5, 29.3, 55.5)
        part = r1.rect_cut(part, rear, .6)
        part = r1.rect_cut(part, (9., 25., 13., 34.), .5)
        if index == 2:
            part = r1.rect_cut(part, (12.4, 28.8, 21.6, 35.), .5)
        shaped.append(part)
    lids = []
    for native in (False, True):
        lid = blank()
        for point in BUTTONS:
            lid = r1.circle_cut(lid, point, 5.5)
        lid = r1.rect_cut(lid, RF_RECT, .8)
        if native:
            lid = r1.circle_cut(lid, TOUCH, 10)
        else:
            lid = r1.rect_cut(lid, MODULE_WINDOW, .6)
        lids.append(lid)
    carrier = box((16, 16, T), (0, 0, 0)).edges("|Z").fillet(1)
    carrier = r1.rect_cut(carrier, (-1, 6.8, 3., 9.2), .3)
    return dict(zip(SPECS, [base, support, *shaped, *lids, carrier]))


def layer_keys(native=False):
    return list(SPECS)[:5] + ["06B_lid_native_capacitive" if native else "06A_lid_inset_TTP223"]


def placed_panels(panels, native=False, explode=0):
    for index, key in enumerate(layer_keys(native)):
        yield f"L{index}_{key}", panels[key].translate((0, 0, index*(T+explode)))
    if native:
        yield "native_carrier", panels["07_native_electrode_carrier"].translate((9, 35, 7.8+5*explode))


def module_parts(thickness=MODULE_PCB_THICKNESS):
    """PCB dimensions are specified; hole/graphic/component positions are illustrative."""
    x, y = MODULE_XY
    pcb = box((MODULE_SIZE, MODULE_SIZE, thickness), (x, y, MODULE_FACE_Z-thickness)).edges("|Z").fillet(.8)
    for dx in (2., 21.5):
        for dy in (2., 21.5):
            hole = cq.Workplane("XY").center(x+dx, y+dy).circle(1.25).extrude(4).translate((0, 0, 9))
            pcb = pcb.cut(hole)
    # Same-face components seen in the photo necessarily protrude above the sensing plane.
    parts = {"module_pcb": pcb,
             "module_chip": box((3., 1.7, 1.15), (21.2, 36.7, MODULE_FACE_Z)),
             "module_C1": box((2., 1.2, .8), (20.4, 40., MODULE_FACE_Z)),
             "module_LED": box((1.6, 1., .6), (7.7, 37.2, MODULE_FACE_Z)),
             "module_R1": box((1.8, 1., .5), (8.1, 34.8, MODULE_FACE_Z)),
             "module_R2": box((1.8, 1., .5), (10.5, 37.7, MODULE_FACE_Z))}
    for index, x in enumerate((14.46, 17., 19.54)):
        parts[f"module_bottom_solder_{index}"] = cq.Workplane("XY").center(x, 33.25).circle(.7).extrude(1).translate((0, 0, MODULE_FACE_Z-thickness-1))
    return parts


def wire_envelopes():
    radius = WIRE_CLEARANCE_D/2
    result = []
    for points in BOTTOM_WIRE_PATHS:
        pieces = [cq.Solid.makeSphere(radius, cq.Vector(*point), angleDegrees1=-90, angleDegrees2=90) for point in points]
        for start, end in zip(points, points[1:]):
            direction = cq.Vector(*end)-cq.Vector(*start)
            pieces.append(cq.Solid.makeCylinder(radius, direction.Length, cq.Vector(*start), direction.normalized()))
        result.append(cq.Compound.makeCompound(pieces))
    return result


def copper():
    return cq.Workplane("XY").center(*TOUCH).circle(7).extrude(.1).translate((0, 0, 9.9))


def shims():
    # Nominal .3 mm = .2 mm insulating shim + .1 mm adhesive; not laser-cut acrylic.
    return [box((1.0, 4., .3), (x, 41., 10.)) for x in (5.7, 27.2)] + [
        box((4., 1., .3), (15., 53.3, 10.))]


def reference_board(path):
    board, reference = r1.references(path)
    board = board.translate((2, 0, 0))
    reference["transform"] = "rotate Z 180 degrees, then translate (26,26,5.6) mm"
    reference["bounds_in_case_mm"] = r1.bbox(board)
    return board, reference


def assembly(panels, board, native, exploded=False):
    asm = cq.Assembly(name="FIDO_R2_B_native" if native else "FIDO_R2_A_inset_TTP223")
    e = 8 if exploded else 0
    for name, part in placed_panels(panels, native, e):
        asm.add(part, name=name, color=cq.Color(.65, .84, .92, .65))
    asm.add(board.translate((0, 0, 2*e)), name="official_ESP32_S3_Zero", color=cq.Color(.06, .22, .48))
    if native:
        asm.add(copper().translate((0, 0, 5*e)), name="copper_electrode", color=cq.Color(.8, .42, .17))
    else:
        for name, part in module_parts().items():
            asm.add(part.translate((0, 0, 6*e)), name=name,
                    color=cq.Color(.02, .13, .28) if name.endswith("pcb") else cq.Color(.1, .1, .12))
        for index, part in enumerate(shims()):
            asm.add(part.translate((0, 0, 5*e)), name=f"adjustable_insulating_shim_{index}", color=cq.Color(.9, .9, .85))
    return asm


def validate(panels, board):
    report = {"revision": "R2_bottom_wired", "physical_tested": False, "parts": [], "variants": {},
              "module": {"user_specified_pcb_xy_mm": [23.5, 23.5], "pcb_thickness_assumed_mm": 1.6,
                         "exact_component_and_mount_hole_model": False, "headers_removed": True,
                         "PCB_face_z_mm": 11.9, "lid_top_z_mm": 12., "PCB_recess_mm": .1,
                         "same_face_components_protrude": True, "nominal_insulating_shim_mm": .3,
                         "wire_routing": "backside solder joints and internal lower channels; no lid wire notch",
                         "bottom_wire_paths_mm": BOTTOM_WIRE_PATHS,
                         "wire_clearance_diameter_mm": WIRE_CLEARANCE_D,
                         "underside_solder_protrusion_assumed_mm": 1.,
                         "mounting": "edge ledge plus insulating adhesive; module hole pitch not used"}}
    for key, part in panels.items():
        assert part.val().isValid() and len(part.solids().vals()) == 1, key
        dims = r1.bbox(part)
        assert abs(dims["size"][2]-T) < 1e-5
        dxf = OUT/"cut"/(key+".dxf")
        check = r1.check_dxf(dxf)
        imported = cq.importers.importDXF(str(dxf)).wires().toPending().extrude(T)
        assert len(imported.solids().vals()) == 1
        difference = imported.cut(part).val().Volume() + part.cut(imported).val().Volume()
        assert difference < 1e-5, (key, difference)
        report["parts"].append({"name": key, "valid_solid": True, "bounds": dims,
                                "dxf": check, "DXF_STEP_symmetric_volume_mm3": difference})
    mod = module_parts()
    for native in (False, True):
        panels_placed = list(placed_panels(panels, native))
        objects = list(panels_placed) + [("main_board", board)]
        objects += [("copper", copper())] if native else list(mod.items()) + [
            (f"shim_{i}", part) for i, part in enumerate(shims())]
        for i, (name, a) in enumerate(objects):
            for other_name, b in objects[i+1:]:
                volume = a.intersect(b).val().Volume()
                assert volume < 1e-5, (native, name, other_name, volume)
        for _, part in panels_placed[:6]:
            for point in HOLES:
                probe = cq.Workplane("XY").center(*point).circle(HOLE_D/2-.05).extrude(13)
                assert part.intersect(probe).val().Volume() < 1e-5
        report["variants"]["B_native" if native else "A_inset_TTP223"] = {
            "acrylic_body_mm_LWH": [L, W, 12], "all_pair_intersections_mm3": 0,
            "all_M2_holes_aligned": True, "main_layers": 6}
    # The whole module is behind the main board antenna, not over it.
    x0, y0, x1, y1 = RF_RECT
    antenna_guard = box((x1-x0, y1-y0, 8), (x0, y0, 6))
    assert all(part.intersect(antenna_guard).val().Volume() < 1e-5 for part in mod.values())
    for wire in wire_envelopes():
        for name, part in list(placed_panels(panels, False)) + [("main_board", board), ("antenna_guard", antenna_guard)]:
            assert wire.intersect(part.val()).Volume() < 1e-5, ("bottom_wire", name)
        assert r1.bbox(wire)["max"][2] < MODULE_BOTTOM_Z
    # The former front-left notch is now solid, at the same height as the lid.
    restored_web = box((3., 1.5, 2.), (9.5, 29., 0.))
    missing = restored_web.cut(panels["06A_lid_inset_TTP223"]).val().Volume()
    assert missing < 1e-5, ("lid_notch_not_closed", missing)
    ledge = panels["05_module_edge_support"].translate((0, 0, 8))
    footprint = mod["module_pcb"].translate((0, 0, 8-MODULE_BOTTOM_Z))
    area = footprint.intersect(ledge).val().Volume()/MODULE_PCB_THICKNESS
    assert area > 100, area
    thicknesses = []
    for thickness in (1.2, 1.6, 1.8):
        pcb = module_parts(thickness)["module_pcb"]
        assert all(pcb.intersect(part).val().Volume() < 1e-5
                   for _, part in placed_panels(panels, False))
        thicknesses.append({"pcb_mm": thickness, "shim_mm": round(1.9-thickness, 3), "recess_mm": .1})
    report["module"].update({"edge_support_area_mm2": area, "antenna_guard_intersections_mm3": 0,
                              "wire_route_clear": True, "thickness_adjustment_checks": thicknesses})
    return report


def panelize(production=False):
    keys = layer_keys(False) if production else list(SPECS)
    columns = 3 if production else 4
    width, height = (108, 123) if production else (145, 123)
    name = f"FIDO_R2_TTP223_ONLY_panel_{width}x{height}mm_gap3mm" if production else "FIDO_R2_panel_145x123mm_gap3mm"
    dest = OUT/"production_TTP223_only"/"panelized" if production else OUT/"panelized"
    dest.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.layers.new("CUT", dxfattribs={"color": 1})
    solids, rows = [], []
    for index, key in enumerate(keys):
        x, y = (index % columns)*37., (index // columns)*63.
        source = ezdxf.readfile(OUT/"cut"/(key+".dxf"))
        for entity in source.modelspace():
            copy = entity.copy()
            copy.transform(Matrix44.translate(x, y, 0))
            copy.dxf.layer = "CUT"
            doc.modelspace().add_entity(copy)
        solid = cq.importers.importStep(str(OUT/"step"/(key+".step"))).val().translate((x, y, 0))
        solids.append(solid)
        rows.append({"part": key, "label": key[:3], "translation_mm": [x, y], "bounds": r1.bbox(solid)})
    path = dest/(name+".dxf")
    doc.saveas(path)
    check = r1.check_dxf(path)
    imported = cq.importers.importDXF(str(path)).wires().toPending().extrude(T)
    actual = cq.Compound.makeCompound(imported.solids().vals())
    assert len(imported.solids().vals()) == len(keys)
    assert all(part.isValid() for part in imported.solids().vals())
    expected = cq.Compound.makeCompound(solids)
    difference = actual.cut(expected).Volume()+expected.cut(actual).Volume()
    assert difference < 1e-5
    bounds = r1.bbox(actual)
    assert all(abs(a-b) < 1e-5 for a, b in zip(bounds["size"], [width, height, T]))
    distances = [a.distance(b) for i, a in enumerate(solids) for b in solids[i+1:]]
    assert min(distances) >= 3-1e-5
    report = {"file": path.name, "panel_width_mm": width, "panel_height_mm": height,
              "stock_thickness_mm": T, "piece_count": len(keys), "unique_part_types": len(keys),
              "minimum_part_spacing_mm": min(distances), "DXF_STEP_symmetric_volume_mm3": difference,
              "valid_solid_count": len(keys), "closed_contours": check["closed_contours"], "placements": rows,
              "TTP223_only": production}
    (dest/"panel_validation.json").write_text(json.dumps(report, indent=2)+"\n")
    if production:
        notes = f"""FIDO R2 TTP223 ONLY / 仅TTP223版亚克力生产图（背面走线修订）
上传：{name}.dxf
面板款数：多款拼版
拼版最大外框：宽108 mm × 高123 mm
材料：透明亚克力/PMMA；厚度2 mm；不印刷、不背整面胶、不攻丝、不沉头。
数量：1套拼版=1只TTP223外壳所需的6片，不要填6套。
净间距3 mm（要求≥2 mm），1:1、单位mm。只切CUT层；内孔、内腔均挖空。
六片：01底板、02主板承托、03主板定位、04元件避空、05模块板边承托、06A内嵌顶盖，各1。
不含原生电容顶盖/电极托片，不加工参考PCB、铜片、垫胶和任何标注线。
外围无额外切割框；108×123 mm是六片图形的最大包络，不要另切一整块矩形底板。
R2本体60×34×12 mm，不能与R1混装。TTP223 PCB 23.5×23.5 mm、拆排针软线连接。
三根线从模块PCB背面焊接，经模块下方内部通道走线；顶盖没有出线缺口。
请先确认生产稿并加工1套首件。名义PCB厚1.6mm时垫胶0.3mm，实测后按说明调整。
装配说明见生产包README.txt。数字几何检查不等于已做实物首件验证。
"""
    else:
        notes = """FIDO R2：23.5 mm 方形 TTP223 内嵌 / 两款可替换顶盖
上传：FIDO_R2_panel_145x123mm_gap3mm.dxf
面板款数：多款拼版
尺寸：宽145 mm × 高123 mm；透明PMMA，厚2 mm；不印刷、不攻丝、不沉头。
数量：1套拼版，包含8片/8款。L0–L4共用，A/B顶盖二选一；B另有16mm电极托片。
净间距3 mm。图形1:1、单位mm，只有CUT轮廓，无外围切割框及尺寸标注。
R2本体60×34×12 mm；与R1板件不混装。模块23.5mm方板不在亚克力订单中。
三根线由TTP223背面焊接、内部下方走线；A顶盖已取消出线缺口。
首次做1套核对板厚、PCB厚度、背面焊点及USB胶头，再装配使用。
"""
    (dest/"ORDER_PANELIZED.txt").write_text(notes)
    zip_path = OUT/"JLC_TTP223_ONLY_R2_PRODUCTION.zip" if production else OUT/"JLC_acrylic_panelized_R2.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in (path, dest/"ORDER_PANELIZED.txt"):
            archive.write(file, file.name)
    if production:
        prod = dest.parent
        for folder in ("cut", "step"):
            (prod/folder).mkdir(exist_ok=True)
            for key in keys:
                suffix = ".dxf" if folder == "cut" else ".step"
                shutil.copyfile(OUT/folder/(key+suffix), prod/folder/(key+suffix))
        for filename in ("assembly_A_inset_TTP223.step", "exploded_A_inset_TTP223.step"):
            shutil.copyfile(OUT/"step"/filename, prod/"step"/filename)
        assert len(list((prod/"cut").glob("*.dxf"))) == 6
        assert all("06B" not in p.name and "07_native" not in p.name for p in prod.rglob("*"))
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    for folder in ("cut", "step", "mesh", "preview", "renders"):
        (OUT/folder).mkdir(parents=True, exist_ok=True)
    panels = make_panels()
    board, reference = reference_board(args.reference)
    for key, part in panels.items():
        r1.export_dxf(part, OUT/"cut"/(key+".dxf"))
        cq.exporters.export(part, str(OUT/"step"/(key+".step")))
        cq.exporters.export(part, str(OUT/"mesh"/(key+".stl")), tolerance=.03, angularTolerance=.1)
    for native, suffix in ((False, "A_inset_TTP223"), (True, "B_native")):
        for exploded in (False, True):
            name = ("exploded_" if exploded else "assembly_")+suffix
            assembly(panels, board, native, exploded).save(str(OUT/"step"/(name+".step")))
    for index, solid in enumerate(board.solids().vals()):
        cq.exporters.export(solid, str(OUT/"mesh"/f"board_{index:03}.stl"), tolerance=.03, angularTolerance=.1)
    for name, part in module_parts().items():
        cq.exporters.export(part, str(OUT/"mesh"/(name+".stl")), tolerance=.02, angularTolerance=.1)
    for index, part in enumerate(shims()):
        cq.exporters.export(part, str(OUT/"mesh"/f"shim_{index}.stl"))
    cq.exporters.export(copper(), str(OUT/"mesh"/"copper.stl"))
    report = validate(panels, board)
    report["reference"] = reference
    report["spec"] = {"body_mm_LWH": [L, W, 12], "M2_holes_xy_mm": HOLES,
                      "module_window_mm": MODULE_WINDOW, "lid_wire_notch": False,
                      "native_touch_xy_mm": TOUCH, "module_face_height_assumption": "PCB 1.6 + shim .3 on z10 ledge"}
    (OUT/"validation.json").write_text(json.dumps(report, indent=2)+"\n")
    panel = panelize()
    production = panelize(True)
    print(json.dumps({"valid_parts": len(panels), "collisions": 0,
                      "support_area_mm2": report["module"]["edge_support_area_mm2"],
                      "panel_mm": [panel["panel_width_mm"], panel["panel_height_mm"]],
                      "min_spacing_mm": panel["minimum_part_spacing_mm"],
                      "production_TTP_only_panel_mm": [production["panel_width_mm"], production["panel_height_mm"]],
                      "production_pieces": production["piece_count"]}, indent=2))


if __name__ == "__main__":
    main()
