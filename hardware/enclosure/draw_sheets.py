"""Draw engineering previews from the exported DXFs; not a cutting file."""
from pathlib import Path
import json
import zipfile
import ezdxf
from ezdxf import path as dxfpath
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from generate import SPECS, W, L, HOLES, BUTTONS, TOUCH

ROOT = Path(__file__).resolve().parent
OUT = ROOT/"output"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "svg.fonttype": "none"})


def profile(ax, name, color="#18374a"):
    doc = ezdxf.readfile(OUT/"cut"/(name+".dxf"))
    for ent in doc.modelspace():
        points = list(dxfpath.make_path(ent).flattening(distance=.025))
        if points:
            ax.plot([p.x for p in points], [p.y for p in points], color=color, lw=1)
    ax.set_aspect("equal")
    ax.set_xlim(-5, 35)
    ax.set_ylim(-5, 53)
    ax.set_xlabel("mm")
    ax.set_xticks([0, 15, 30])
    ax.set_yticks([0, 12, 24, 36, 48])
    ax.grid(alpha=.13)
    for spine in ax.spines.values():
        spine.set_visible(False)


def dim(ax, a, b, label, vertical=False):
    ax.annotate("", xy=b, xytext=a, arrowprops={"arrowstyle": "<->", "lw": .8, "color": "#496776"})
    x=(a[0]+b[0])/2; y=(a[1]+b[1])/2
    ax.text(x-1 if vertical else x, y if vertical else y+1, label,
            rotation=90 if vertical else 0, ha="right" if vertical else "center", va="center", fontsize=8)


fig = plt.figure(figsize=(13, 7.6))
axes = [fig.add_axes((.05, .16, .27, .70)),
        fig.add_axes((.37, .16, .27, .70)),
        fig.add_axes((.68, .26, .30, .48))]
for ax, name, title in [
    (axes[0], "05A_lid_external_TTP223", "A / EXTERNAL TTP223"),
    (axes[1], "05B_lid_native_capacitive", "B / NATIVE CAPACITIVE"),
]:
    profile(ax, name)
    ax.set_title(title, loc="left", weight="bold", fontsize=11, pad=20)
    ax.add_patch(Rectangle((6, 2.5), 18, 23.5, fc="#d3e4f2", ec="#94afc5", ls="--", lw=.7, alpha=.4))
    ax.text(15, 17, "ESP32-S3 Zero\nREFERENCE", ha="center", va="center", fontsize=7)
    dim(ax, (0, -3), (30, -3), "30")
    dim(ax, (-3, 0), (-3, 48), "48", True)
    ax.text(15, 27, "ANTENNA CLEARANCE", fontsize=5.8, ha="center")
axes[0].add_patch(Rectangle((7.5, 32.5), 15, 11, ec="#aa4e51", fc="#f5dddd", ls="--", lw=1))
axes[0].text(14, 38, "15 x 11\nexternal module", ha="center", va="center", fontsize=7)
axes[0].text(15, 48.8, "3.3 x 7.6 wire passage", ha="center", fontsize=7)
axes[1].add_patch(Circle(TOUCH, 7, fill=False, ec="#b57438", ls="--", lw=1))
axes[1].text(15, 46.8, "10 hole / 14 copper electrode", ha="center", fontsize=7)

ax = axes[2]
ax.set_title("SIDE / NOMINAL STACK", loc="left", weight="bold", fontsize=11, pad=20)
colors=["#c4dce8", "#d5e6ee"]
labels=["L0  base", "L1  PCB support", "L2  PCB locator", "L3  spacer", "L4  spacer", "L5  selected lid"]
for i in range(6):
    ax.add_patch(Rectangle((0, i*2), 48, 2, fc=colors[i%2], ec="#537384", lw=.8))
    ax.text(24, i*2+1, f"L{i}", va="center", ha="center", fontsize=6)
ax.add_patch(Rectangle((2.5, 4), 23.5, 1.6, fc="#2e5d87", ec="none"))
ax.add_patch(Rectangle((1.266, 4.789), 7.6, 4.061, fc="#a0a9af", ec="#596c79", lw=.6))
ax.text(14, 7.1, "PCB 1.6", ha="center", fontsize=7)
ax.add_patch(Rectangle((32.5, 12.1), 11, 1.0, fc="#b95f63", ec="#88464a", lw=.6))
ax.text(38, 15.4, "A module OUTSIDE", ha="center", fontsize=7)
dim(ax, (-4, 0), (-4, 12), "12", True)
ax.text(24, -4, "L0 base / L1 support / L2 locator", ha="center", fontsize=7)
ax.text(24, -7.5, "L3 + L4 spacers / L5 selected lid", ha="center", fontsize=7)
ax.text(24, -11, "Six sheets x 2 mm", ha="center", fontsize=8)
ax.set_xlim(-8, 55)
ax.set_ylim(-14, 23)
ax.set_aspect("equal")
ax.axis("off")
fig.suptitle("FIDO / ACRYLIC ENCLOSURE  -  DESIGN R1", x=.05, y=.975, ha="left", fontsize=17, weight="bold")
fig.text(.05, .065, "Body: 48 x 30 x 12 mm. USB-C faces y=0. External module and fasteners add height.", fontsize=9, color="#34566a")
fig.text(.05, .035, "Engineering preview, not a cutting template. Actual module, cable and sheet thickness require first-article checks.", fontsize=8, color="#55717f")
fig.savefig(OUT/"preview"/"dimensions.png", dpi=180, facecolor="white")
fig.savefig(OUT/"preview"/"dimensions.svg", facecolor="white")
plt.close(fig)

fig, axes=plt.subplots(2, 4, figsize=(12, 9), layout="constrained")
for ax, (name, info) in zip(axes.flat, SPECS.items()):
    profile(ax, name)
    ax.set_title(name.replace("_", "\n", 1)+f"\n2 mm / qty {info['quantity']}", loc="left", fontsize=9, pad=10)
axes.flat[-1].axis("off")
axes.flat[-1].text(0, .95, "CUTTING NOTES\n\nAll parts: PMMA 2 mm\nM2 holes: 2.4 mm\nUpper spacer: TWO pieces\nChoose lid A or B for assembly\nCarrier: native option B only\n\nDrawing is not 1:1 on screen.\nUse the individual mm DXFs.\nDo not cut reference lines.", va="top", linespacing=1.6, fontsize=10)
fig.suptitle("INDIVIDUAL PARTS / BOTH LID OPTIONS", fontsize=16, weight="bold")
fig.savefig(OUT/"preview"/"parts.png", dpi=160, facecolor="white")
fig.savefig(OUT/"preview"/"parts.svg", facecolor="white")
plt.close(fig)

notes = """FIDO ACRYLIC ENCLOSURE R1 - CUT FILES ONLY\nAll dimensions in mm; 1:1 DXF; PMMA 2 mm.\n\nQUANTITIES FOR BOTH LID OPTIONS:\n01_base.dxf x1\n02_support.dxf x1\n03_locator.dxf x1\n04_upper_spacer_qty2.dxf x2\n05A_lid_external_TTP223.dxf x1\n05B_lid_native_capacitive.dxf x1\n06_native_electrode_carrier.dxf x1\n\n8 pieces total. Six main layers installed at one time; top A and B are alternatives.\nNo acrylic tapping, countersinks, engraving or printed reference lines.\nRetain exact dimensions; do not add kerf compensation unless agreed with the fabricator.\nTransparent PMMA. Confirm actual stock thickness and narrow features with the fabricator.\nReview the full README and first-article fit requirements before ordering.\n"""
(OUT/"cut"/"ORDER_QUANTITIES.txt").write_text(notes)
with zipfile.ZipFile(OUT/"JLC_acrylic_cut_files_R1.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for file in sorted((OUT/"cut").iterdir()):
        z.write(file, file.name)
print("Wrote dimensions, part sheets and cut-only order ZIP")
