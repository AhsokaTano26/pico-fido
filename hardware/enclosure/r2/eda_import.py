"""Exact closed-polyline DXF for EDA panel import, split into outline/hole layers."""
from collections import defaultdict
import json
import math
import zipfile

import cadquery as cq
import ezdxf

from model import OUT, T, W, L, r1

DEST = OUT/"eda_import"
NAME = "FIDO_R2_TTP223_ONLY_EDA_compatible_108x123mm"


def ends(entity):
    if entity.dxftype() == "LINE":
        return entity.dxf.start, entity.dxf.end
    assert entity.dxftype() == "ARC"
    assert abs(entity.dxf.extrusion.z-1) < 1e-8
    return entity.start_point, entity.end_point


def key(point):
    return round(point.x, 6), round(point.y, 6)


def closed_loops(entities):
    adjacency = defaultdict(list)
    for index, entity in enumerate(entities):
        for point in ends(entity):
            adjacency[key(point)].append(index)
    assert all(len(edges) == 2 for edges in adjacency.values())
    unused = set(range(len(entities)))
    loops = []
    while unused:
        origin = key(ends(entities[min(unused)])[0])
        current = origin
        vertices = []
        while True:
            index = next(i for i in adjacency[current] if i in unused)
            entity = entities[index]
            start, end = ends(entity)
            reverse = key(start) != current
            a, b = (end, start) if reverse else (start, end)
            bulge = 0.
            if entity.dxftype() == "ARC":
                sweep = (entity.dxf.end_angle-entity.dxf.start_angle) % 360
                bulge = math.tan(math.radians(sweep)/4)*(-1 if reverse else 1)
            vertices.append((a.x, a.y, bulge))
            unused.remove(index)
            current = key(b)
            if current == origin:
                break
        loops.append(vertices)
    return loops


def main():
    DEST.mkdir(exist_ok=True)
    source = OUT/"production_TTP223_only"/"panelized"
    panel = json.loads((source/"panel_validation.json").read_text())
    assert panel["TTP223_only"] and panel["piece_count"] == 6
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    doc.header["$MEASUREMENT"] = 1
    doc.layers.new("OUTLINE", dxfattribs={"color": 7})
    doc.layers.new("HOLES", dxfattribs={"color": 1})
    target = doc.modelspace()
    for row in panel["placements"]:
        src = ezdxf.readfile(OUT/"production_TTP223_only"/"cut"/(row["part"]+".dxf"))
        x, y = row["translation_mm"]
        segments, circles = [], []
        for entity in src.modelspace():
            (circles if entity.dxftype() == "CIRCLE" else segments).append(entity)
        outer_count = 0
        for vertices in closed_loops(segments):
            width = max(v[0] for v in vertices)-min(v[0] for v in vertices)
            height = max(v[1] for v in vertices)-min(v[1] for v in vertices)
            outer = abs(width-W) < 1e-5 and abs(height-L) < 1e-5
            outer_count += int(outer)
            target.add_lwpolyline([(a+x, b+y, bulge) for a, b, bulge in vertices],
                                 format="xyb", close=True, dxfattribs={"layer": "OUTLINE" if outer else "HOLES"})
        assert outer_count == 1, row["part"]
        for entity in circles:
            # Some EDA panel importers invert CIRCLE Y separately from LWPOLYLINE.
            # Use the same entity type for every contour, retaining exact quarter arcs.
            cx, cy = entity.dxf.center.x+x, entity.dxf.center.y+y
            radius = entity.dxf.radius
            bulge = math.tan(math.pi/8)
            target.add_lwpolyline([(cx+radius, cy, bulge), (cx, cy+radius, bulge),
                                  (cx-radius, cy, bulge), (cx, cy-radius, bulge)],
                                 format="xyb", close=True, dxfattribs={"layer": "HOLES"})
    path = DEST/(NAME+".dxf")
    doc.saveas(path)
    assert not doc.audit().has_errors
    check = r1.check_dxf(path)
    assert len(target.query('*[layer=="OUTLINE"]')) == 6
    assert all(e.dxftype() == "LWPOLYLINE" and e.closed for e in target)
    original = cq.importers.importDXF(str(source/panel["file"])).wires().toPending().extrude(T)
    actual = cq.importers.importDXF(str(path)).wires().toPending().extrude(T)
    assert len(actual.solids().vals()) == 6 and all(p.isValid() for p in actual.solids().vals())
    difference = actual.cut(original).val().Volume()+original.cut(actual).val().Volume()
    assert difference < 1e-5, difference
    bounds = r1.bbox(actual)
    assert all(abs(a-b) < 1e-5 for a, b in zip(bounds["size"], [108, 123, 2]))
    report = {"file": path.name, "units": "mm", "scale": "1:1", "size_mm": [108, 123],
              "outline_count": 6, "hole_count": len(target.query('*[layer=="HOLES"]')),
              "layer_mapping": {"OUTLINE": "板框层", "HOLES": "挖孔层"},
              "all_contours_closed": check["closed_contours"], "valid_solids": 6,
              "symmetric_volume_vs_production_DXF_mm3": difference,
              "entity_type": "LWPOLYLINE only; exact arc bulges; zero CIRCLE entities",
              "compatibility_fix": "unify circle and outline Y-axis handling in panel DXF importer",
              "geometry_changed": False, "actual_EDA_UI_import_tested": False}
    (DEST/"validation.json").write_text(json.dumps(report, indent=2)+"\n")
    notes = """FIDO R2 背面走线 / 嘉立创EDA专业版面板导入

文件：FIDO_R2_TTP223_ONLY_EDA_compatible_108x123mm.dxf
这是生产图的分层导入版本，几何完全一致，圆弧未折线近似。
兼容修订：所有圆孔也改成闭合LWPOLYLINE，四段精确90度圆弧，无CIRCLE对象，避免圆孔与其他轮廓Y轴处理不一致。
闭合外轮廓在OUTLINE层，闭合内孔在HOLES层。6片亚克力件，拼版108×123mm，厚2mm，间距3mm。

1. 使用嘉立创EDA专业版，先新建工程，再在工程中“文件→新建→面板”。
2. 在面板编辑页“文件→导入→DXF”，选择本文件。
3. 单位mm，缩放1（1:1），预览包络108×123mm。
4. 将DXF层OUTLINE映射到面板“板框层”；HOLES映射到“挖孔层”。
5. 放置后检查六个分离板件、全部内孔，以及L3/L4/顶盖的避空形状。
6. 生产前使用2D/3D预览，确认各孔贯通；材料为透明PMMA，2mm。

此文件用于面板编辑器；不能把HOLES当丝印或辅助绘制图元。
原生产单层CUT版仍可用于直接上传DXF加工；两版几何已重导入对比一致。
文件未在用户的EDA版本中实际导入测试，若导入界面或预览不同，请核对图层和尺寸。

官方说明：
https://prodocs.lceda.cn/cn/panel/file-new-panel/index.html
https://prodocs.lceda.cn/cn/panel/side-panel-right-layer/
"""
    (DEST/"IMPORT_EDA.txt").write_text(notes)
    # Keep previously delivered local links safe: the old filename now has the same fix.
    (DEST/"FIDO_R2_TTP223_ONLY_EDA_108x123mm.dxf").write_bytes(path.read_bytes())
    for name in ("FIDO_R2_TTP223_ONLY_EDA_import.zip", "FIDO_R2_TTP223_ONLY_EDA_compatible.zip"):
        with zipfile.ZipFile(OUT/name, "w", zipfile.ZIP_DEFLATED) as bundle:
            for file in (path, DEST/"IMPORT_EDA.txt", DEST/"validation.json"):
                bundle.write(file, file.name)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
