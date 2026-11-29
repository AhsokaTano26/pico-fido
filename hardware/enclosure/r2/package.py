"""Verify and package R2, keeping the TTP223-only production delivery separate."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parent
OUT = ROOT/"output"
RENDERS = OUT/"renders"
PRODUCTION = OUT/"production_TTP223_only"


def archive(path, files, relative_to):
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in files:
            bundle.write(file, file.relative_to(relative_to).as_posix())
    with ZipFile(path) as bundle:
        assert bundle.testzip() is None
        for file in files:
            assert bundle.read(file.relative_to(relative_to).as_posix()) == file.read_bytes()
    print("ZIP_VERIFIED", path.name, round(path.stat().st_size/1024**2, 2), "MiB")


def assets(folder):
    return sorted(p for p in folder.rglob("*") if p.is_file()
                  and not any(s.startswith(".") for s in p.relative_to(folder).parts)
                  and p.suffix not in (".zip", ".blend1") and p.name != "SHA256SUMS.txt")


def checksums(folder, files):
    path = folder/"SHA256SUMS.txt"
    path.write_text("".join(sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(folder).as_posix()+"\n" for p in files))
    return path


def gallery(records):
    cards = []
    titles = {"assembled": "成品装配", "parts": "零件拆分平铺", "stack": "拆分堆叠爆炸"}
    for record in records:
        name = record["file"]
        variant = "A · 内嵌 TTP223" if record["variant"] == "A_TTP223" else "B · 原生电容"
        cards.append(f'<article><a href="{name}"><img src="{name}" alt="{variant} {titles[record["kind"]]}"></a><p>{variant} / {titles[record["kind"]]} · <a href="{name}" download>原图</a></p></article>')
    html = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FIDO R2 内嵌外壳</title><style>body{margin:0;background:#edf2f5;color:#193345;font:16px/1.6 system-ui,sans-serif}main{max-width:1200px;margin:auto;padding:32px 20px}h1{font-size:28px;margin:0 0 8px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;margin-top:28px}article{margin:0;background:white;border-radius:12px;overflow:hidden}img{display:block;width:100%;aspect-ratio:1;object-fit:contain;background:#c9d3db}p{padding:0 16px}a{color:#236d97}@media(max-width:800px){.grid{grid-template-columns:1fr}}.intro{padding:0;color:#536b7a}</style><main><h1>FIDO R2 · 23.5 mm 方形触摸模块内嵌</h1><p class="intro">本体 60 × 34 × 12 mm，六层 2 mm PMMA。A 感应 PCB 面约低于顶盖 0.1 mm（暂按 1.6 mm 板厚、0.3 mm 垫胶），同面元件突出；模块孔位和元件布局为示意。</p><div class="grid">'''+"".join(cards)+"</div></main></html>"
    (RENDERS/"index.html").write_text(html)


def main():
    report = json.loads((OUT/"validation.json").read_text())
    assert len(report["parts"]) == 8
    assert report["module"]["headers_removed"]
    assert report["module"]["wire_route_clear"]
    assert report["spec"]["lid_wire_notch"] is False
    manifest = json.loads((RENDERS/"render_manifest.json").read_text())
    records = manifest["renders"]
    assert len(records) == len({r["file"] for r in records}) == 6
    for record in records:
        path = RENDERS/record["file"]
        with Image.open(path) as image:
            assert image.format == "PNG" and list(image.size) == record["pixels"]
            image.verify()
        with Image.open(path) as image:
            assert max(ImageStat.Stat(image.convert("RGB")).stddev) > 10
        assert record["acrylic_body_layers"] == 6 and not record["touch_module_outside"]
        assert record["lid_wire_notch"] is False
        print("PNG_VERIFIED", path.name, record["pixels"])
    gallery(records)
    (RENDERS/"README.txt").write_text("FIDO R2：A内嵌23.5mm方形TTP223，B原生电容。每款装配/平铺/堆叠各一张。\n打开index.html浏览。Blender场景已包含字体。\n模块PCB面近齐平，同面芯片和焊点突出；板厚1.6mm为暂定值，垫胶需实测调整。\n亚克力来自实际CAD；模块孔距和元件布局为示意，不用于固定。\n")
    for name in re.findall(r'(?:src|href)="([^"]+)"', (RENDERS/"index.html").read_text()):
        assert (RENDERS/name).is_file(), name

    production_report = json.loads((PRODUCTION/"panelized"/"panel_validation.json").read_text())
    assert production_report["TTP223_only"] and production_report["piece_count"] == 6
    assert [production_report[k] for k in ("panel_width_mm", "panel_height_mm")] == [108, 123]
    assert abs(production_report["minimum_part_spacing_mm"]-3) < 1e-5
    (PRODUCTION/"renders").mkdir(exist_ok=True)
    for record in records:
        if record["variant"] == "A_TTP223":
            shutil.copyfile(RENDERS/record["file"], PRODUCTION/"renders"/record["file"])
    for suffix in ("png", "svg"):
        shutil.copyfile(OUT/"preview"/("dimensions_A_inset."+suffix), PRODUCTION/("dimensions_A_inset."+suffix))
    production_keys = {p.stem for p in (PRODUCTION/"cut").glob("*.dxf")}
    production_geometry = {"revision": "R2_TTP223_ONLY_bottom_wired", "physical_tested": False,
        "parts": [p for p in report["parts"] if p["name"] in production_keys],
        "assembly": report["variants"]["A_inset_TTP223"],
        "module": report["module"], "reference": report["reference"]}
    assert len(production_geometry["parts"]) == 6
    (PRODUCTION/"geometry_validation.json").write_text(json.dumps(production_geometry, indent=2)+"\n")
    (PRODUCTION/"README.txt").write_text("""FIDO R2 TTP223 ONLY / 单款生产资料

当前修订：背面焊线，顶盖无出线缺口；请使用本次更新的生产DXF。
只考虑23.5×23.5mm方形TTP223，拆掉弯排针，三根软线从PCB焊孔背面直焊；感应PCB面开窗外露。
本体60×34×12mm，六层2mm透明PMMA。螺丝头、螺母及模块同面芯片/焊点增加高度。

嘉立创只需上传 panelized/FIDO_R2_TTP223_ONLY_panel_108x123mm_gap3mm.dxf。
面板款数选“多款拼版”，宽108mm、高123mm，透明PMMA厚2mm，数量1套=六片=一只外壳。
净间距3mm，图纸1:1、单位mm，无标注、无额外外围切割框，不印刷、不整面背胶、不攻丝、不沉头。
cut/内六张单件DXF仅用于检查/单独加工；已经使用拼版时不用重复上传购买。
step/是精确亚克力单件及参考电子件装配；电子模块孔位和元件高度为示意。

六层自下而上：01底板→02主板承托→03主板定位→04元件避空→05模块板边承托→06A顶盖。
每片一张；L3和L4不同，不能拿同一张间隔框做两片代替。
其他物料：未焊排针ESP32-S3 Zero、TTP223模块各1，M2×16螺丝4、螺母4、垫片8、绝缘胶/垫片、细软线3。

主板USB朝前，在板边与承托处用约0.1mm薄绝缘胶固定，必要时局部加软垫；不贴天线或芯片。
先放L0-L4，再安装模块与顶盖。模块四孔孔距未实测，不依赖其固定；靠L4板边承托和绝缘双面胶固定。
PCB厚暂按1.6mm、垫胶总厚0.3mm，感应面低于盖面约0.1mm。
按“垫胶厚度=实测顶盖厚度−目标下沉0.1mm−实测PCB厚度”调整。
仅在顶盖实厚2.0mm时，公式为1.9mm−PCB厚度，例如1.2/1.6/1.8mm板厚配0.7/0.3/0.1mm垫胶。
计算为负时不能靠垫胶找平，需要调整盖厚/承托结构；不能靠拧螺丝压弯PCB。
仅感应PCB平面接近齐平；同面芯片、LED、焊点仍突出，不是整个模块完全齐平。
模块嵌入顶盖方口，背面焊点和软线朝下落入L4前部避空；板边落到垫胶上，不能由焊点承重。
导线在模块下面沿内部通道进入主板左侧，不经过顶盖方口边缘。焊点/裸线绝缘，导线固定并绕开天线。
走线数字检查按0.6mm外径包络、背面焊点突出1.0mm暂定值；装配时核对实物焊点和线径。
四颗螺丝均匀轻锁，禁止靠拧紧来压弯PCB。检查USB数据线胶头和两个按钮孔。

按照片丝印接线：SIG→GPIO7数字输入、VCC→3.3V、GND→GND。
当前仓库固件已适配TTP223，默认GPIO7数字输入；机械生产包不含固件。
烧录固件及说明另见仓库 firmware/esp32s3-ttp223.zip、docs/firmware/esp32s3-ttp223.md。
实测模块为非自锁、触摸高/松开低；请求后触摸再松开才确认，验证预按住、超时及取消。

数字校核已通过：六层与主板/模块无干涉、孔位对齐、单件和拼版DXF重导入与STEP一致。
未做实物首件：实际PCB厚、亚克力厚、焊点、USB胶头、胶强度、静电与触摸效果须首件核对。
先加工1套并确认生产稿，核对后再批量。此包不代表已完成实物量产验证。
""")
    production_files = assets(PRODUCTION)
    assert len(list((PRODUCTION/"cut").glob("*.dxf"))) == 6
    assert not any("06B" in p.name or "07_native" in p.name or p.name.startswith("B_native")
                   for p in production_files)
    production_sum = checksums(PRODUCTION, production_files)
    archive(OUT/"FIDO_R2_TTP223_ONLY_complete.zip", production_files+[production_sum], PRODUCTION)
    render_files = assets(RENDERS)
    archive(OUT/"FIDO_R2_6renders.zip", render_files, RENDERS)

    output_files = assets(OUT)
    output_sum = checksums(OUT, output_files)
    local_sources = [ROOT/name for name in ("README.md", "model.py", "sheets.py", "render_suite.py", "package.py", "eda_import.py")]
    # Include the shared helpers in their parent location so the sources remain runnable.
    shared = [ROOT.parent/name for name in ("generate.py", "render_blender.py", "requirements.txt")]
    jlc_bundles = [OUT/name for name in ("JLC_TTP223_ONLY_R2_PRODUCTION.zip", "JLC_acrylic_panelized_R2.zip")]
    if (OUT/"FIDO_R2_TTP223_ONLY_EDA_import.zip").exists():
        jlc_bundles.append(OUT/"FIDO_R2_TTP223_ONLY_EDA_import.zip")
    if (OUT/"FIDO_R2_TTP223_ONLY_EDA_compatible.zip").exists():
        jlc_bundles.append(OUT/"FIDO_R2_TTP223_ONLY_EDA_compatible.zip")
    archive(OUT/"FIDO_R2_all_models_complete.zip", local_sources+shared+output_files+[output_sum]+jlc_bundles, ROOT.parent)
    for bundle_name in ("JLC_TTP223_ONLY_R2_PRODUCTION.zip", "JLC_acrylic_panelized_R2.zip"):
        with ZipFile(OUT/bundle_name) as bundle:
            assert bundle.testzip() is None and len(bundle.namelist()) == 2
    print("PASS: six PNGs, links, six-part production isolation and all ZIP contents")


if __name__ == "__main__":
    main()
