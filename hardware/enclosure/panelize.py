#!/usr/bin/env python3
"""Put both lid options and all required layers in one mm DXF for JLC ordering."""
from collections import Counter
import json
from pathlib import Path
import zipfile

import cadquery as cq
import ezdxf
from ezdxf.math import Matrix44
from ezdxf import path as dxfpath
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from generate import OUT, SPECS, T, bbox, check_dxf

GAP = 3.0
WIDTH, HEIGHT = 129.0, 99.0
DEST = OUT / "panelized"
NAME = "FIDO_R1_panel_129x99mm_gap3mm"
# No parts are scaled, rotated, nested inside cut-outs, or connected with tabs.
LAYOUT = [
    ("01_base", "01", 0.0, 0.0),
    ("02_support", "02", 33.0, 0.0),
    ("03_locator", "03", 66.0, 0.0),
    ("04_upper_spacer_qty2", "04-1", 99.0, 0.0),
    ("04_upper_spacer_qty2", "04-2", 0.0, 51.0),
    ("05A_lid_external_TTP223", "05A", 33.0, 51.0),
    ("05B_lid_native_capacitive", "05B", 66.0, 51.0),
    ("06_native_electrode_carrier", "06", 99.0, 51.0),
]


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    expected = Counter({key: info["quantity"] for key, info in SPECS.items()})
    assert Counter(key for key, _, _, _ in LAYOUT) == expected

    doc = ezdxf.new("R2010", setup=False)
    doc.units = ezdxf.units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.header["$EXTMIN"] = (0, 0, 0)
    doc.header["$EXTMAX"] = (WIDTH, HEIGHT, 0)
    doc.layers.new("CUT", dxfattribs={"color": 1})
    target = doc.modelspace()
    solids, rows = [], []
    for key, label, x, y in LAYOUT:
        source = ezdxf.readfile(OUT / "cut" / (key + ".dxf"))
        assert source.units == ezdxf.units.MM
        for ent in source.modelspace():
            assert ent.dxftype() in ("LINE", "ARC", "CIRCLE")
            copy = ent.copy()
            copy.transform(Matrix44.translate(x, y, 0))
            copy.dxf.layer = "CUT"
            target.add_entity(copy)
        solid = cq.importers.importStep(str(OUT / "step" / (key + ".step"))).val().translate((x, y, 0))
        solids.append(solid)
        rows.append({"part": key, "label": label, "translation_mm": [x, y], "bounds": bbox(solid)})
    path = DEST / (NAME + ".dxf")
    doc.saveas(path)
    dxf_check = check_dxf(path)

    # Validate what the customer uploads, independently of the placement declarations.
    imported = cq.importers.importDXF(str(path)).wires().toPending().extrude(T)
    assert len(imported.solids().vals()) == 8
    assert all(s.isValid() for s in imported.solids().vals())
    exact = cq.Compound.makeCompound(solids)
    actual = cq.Compound.makeCompound(imported.solids().vals())
    symmetric_volume = exact.cut(actual).Volume() + actual.cut(exact).Volume()
    assert symmetric_volume < 1e-5, symmetric_volume
    bounds = bbox(actual)
    assert all(abs(a-b) < 1e-5 for a, b in zip(bounds["min"], [0, 0, 0])), bounds
    assert all(abs(a-b) < 1e-5 for a, b in zip(bounds["size"], [WIDTH, HEIGHT, T])), bounds
    distances = []
    for i, a in enumerate(solids):
        for j, b in enumerate(solids[i+1:], i+1):
            distance = a.distance(b)
            assert distance >= GAP-1e-5, (i, j, distance)
            distances.append(distance)
    report = {
        "file": path.name, "units": "mm", "scale": "1:1",
        "panel_width_mm": WIDTH, "panel_height_mm": HEIGHT,
        "stock_thickness_mm": T, "panel_sets_to_order": 1,
        "piece_count": 8, "unique_part_types": 7,
        "minimum_part_spacing_mm": min(distances),
        "spacing_requirement_mm": 2.0,
        "closed_contours": dxf_check["closed_contours"],
        "dxf_audit_errors": dxf_check["audit_errors"],
        "imported_valid_solid_count": 8,
        "DXF_to_STEP_symmetric_volume_mm3": symmetric_volume,
        "no_cut_border_or_labels_added": True,
        "placements": rows,
    }
    (DEST / "panel_validation.json").write_text(json.dumps(report, indent=2) + "\n")
    notes = """立创亚克力多款拼版下单说明 / FIDO R1

上传文件：FIDO_R1_panel_129x99mm_gap3mm.dxf
面板款数：多款拼版
拼版最大外框：宽129 mm × 高99 mm
材料：透明亚克力 / PMMA
厚度：2 mm
数量：1套拼版（含8片，不要填8套）
片数：底板1、承托框1、定位框1、上部间隔框2、TTP223顶盖1、原生电容顶盖1、电极托片1。
图形之间实际最小净间距3 mm，满足不少于2 mm；图纸1:1，单位mm。
仅CUT层图形需要切割，所有内孔/内腔挖空，不印刷、不整面背胶、不攻丝、不沉头。
整个拼版外围没有额外切割框；129×99 mm是所有零件的包络尺寸。
无需另行上传/重复购买7张独立零件图。两种顶盖用于替换，不同时叠装。
请工厂审核定位框约1.4 mm窄边的加工能力，并在生产前确认生产稿。
首次加工仅做一套，用实物核对板厚、主板、USB线及触摸组件。
"""
    (DEST / "ORDER_PANELIZED.txt").write_text(notes)

    # Preview annotations are deliberately absent from the manufacturing DXF.
    plt.rcParams.update({"font.family": "DejaVu Sans", "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(12.5, 10.5))
    for ent in doc.modelspace():
        points = list(dxfpath.make_path(ent).flattening(distance=.025))
        ax.plot([p.x for p in points], [p.y for p in points], color="#21445a", lw=.85)
    for row in rows:
        b = row["bounds"]
        ax.text((b["min"][0]+b["max"][0])/2, b["max"][1]+1.45, row["label"],
                ha="center", va="center", fontsize=9, color="#345e74")
    ax.annotate("", xy=(0, 105), xytext=(WIDTH, 105), arrowprops={"arrowstyle": "<->", "lw": 1})
    ax.text(WIDTH/2, 106.2, "129 mm", ha="center", fontsize=12)
    ax.annotate("", xy=(-6, 0), xytext=(-6, HEIGHT), arrowprops={"arrowstyle": "<->", "lw": 1})
    ax.text(-7.2, HEIGHT/2, "99 mm", va="center", ha="right", rotation=90, fontsize=12)
    ax.set_xlim(-12, WIDTH+5)
    ax.set_ylim(-4, 111)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.suptitle("FIDO R1 / SINGLE-FILE PANEL", x=.12, y=.97, ha="left", fontsize=20, weight="bold")
    fig.text(.12, .035, "PMMA 2 mm  |  8 pieces / 7 part types  |  Minimum spacing 3 mm  |  Order ONE panel set", fontsize=11)
    fig.text(.12, .012, "Preview only. Labels and dimension arrows are not in the cutting DXF. Overall envelope: 129 x 99 mm.", fontsize=9, color="#55717f")
    fig.savefig(DEST / "panel_preview.png", dpi=160, facecolor="white")
    fig.savefig(DEST / "panel_preview.svg", facecolor="white")
    plt.close(fig)
    with zipfile.ZipFile(OUT / "JLC_acrylic_panelized_R1.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for file in (path, DEST / "ORDER_PANELIZED.txt"):
            z.write(file, file.name)
    print(json.dumps({key: report[key] for key in (
        "file", "panel_width_mm", "panel_height_mm", "piece_count",
        "minimum_part_spacing_mm", "imported_valid_solid_count", "DXF_to_STEP_symmetric_volume_mm3")}, indent=2))


if __name__ == "__main__":
    main()
