"""Dimension and panel previews from the actual R2 cutting DXFs."""
import json
from pathlib import Path

import ezdxf
from ezdxf import path as dxfpath
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle

from model import OUT, SPECS, layer_keys, MODULE_WINDOW, MODULE_XY, T, W, L

plt.rcParams.update({"font.family": "DejaVu Sans", "svg.fonttype": "none", "font.size": 9})


def draw_dxf(ax, path, color="#224a60", lw=.85):
    doc = ezdxf.readfile(path)
    for entity in doc.modelspace():
        points = list(dxfpath.make_path(entity).flattening(distance=.025))
        if points:
            ax.plot([p.x for p in points], [p.y for p in points], color=color, lw=lw)
    ax.set_aspect("equal")


def dimension(ax, a, b, text, vertical=False):
    ax.annotate("", xy=a, xytext=b, arrowprops={"arrowstyle": "<->", "lw": .8, "color": "#55717f"})
    x, y = (a[0]+b[0])/2, (a[1]+b[1])/2
    ax.text(x-1 if vertical else x, y if vertical else y+1, text,
            ha="right" if vertical else "center", va="center", rotation=90 if vertical else 0, fontsize=9)


def panel_sheet(folder):
    data = json.loads((folder/"panel_validation.json").read_text())
    width, height = data["panel_width_mm"], data["panel_height_mm"]
    fig, ax = plt.subplots(figsize=(10, 10))
    draw_dxf(ax, folder/data["file"])
    for row in data["placements"]:
        b = row["bounds"]
        ax.text((b["min"][0]+b["max"][0])/2, b["max"][1]+1.5, row["label"].strip("_"),
                ha="center", va="center", fontsize=9, color="#55717f")
    dimension(ax, (0, height+7), (width, height+7), f"{width} mm")
    dimension(ax, (-6, 0), (-6, height), f"{height} mm", True)
    ax.set_xlim(-15, width+6)
    ax.set_ylim(-5, height+15)
    ax.axis("off")
    label = "TTP223 ONLY / PRODUCTION" if data["TTP223_only"] else "BOTH LID OPTIONS"
    fig.suptitle("FIDO R2 / "+label, x=.12, y=.97, ha="left", fontsize=18, weight="bold")
    fig.text(.12, .048, f"PMMA 2 mm | {data['piece_count']} pieces | Gap 3 mm | Order ONE panel set", fontsize=11)
    fig.text(.12, .022, "Preview labels are not in the DXF. No additional rectangular cutting border.", fontsize=9, color="#55717f")
    for suffix in ("png", "svg"):
        fig.savefig(folder/("panel_preview."+suffix), dpi=170, facecolor="white")
    plt.close(fig)


def part_sheet(keys, dest):
    columns = 3 if len(keys) == 6 else 4
    fig, axes = plt.subplots(2, columns, figsize=(columns*3.3, 9.3), layout="constrained")
    for ax, key in zip(axes.flat, keys):
        draw_dxf(ax, OUT/"cut"/(key+".dxf"))
        ax.set_xlim(-4, W+4)
        ax.set_ylim(-4, L+6)
        ax.set_title(key.replace("_", "\n", 1)+"\n2 mm / qty 1", loc="left", fontsize=9)
        ax.grid(alpha=.12)
        ax.set_xticks([0, 17, 34])
        ax.set_yticks([0, 20, 40, 60])
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.suptitle("FIDO R2 / TTP223 ONLY: SIX PARTS" if len(keys) == 6 else "FIDO R2 / BOTH LID OPTIONS: EIGHT PARTS", fontsize=16, weight="bold")
    for suffix in ("png", "svg"):
        fig.savefig(dest/("parts."+suffix), dpi=155, facecolor="white")
    plt.close(fig)


def dimensions():
    fig = plt.figure(figsize=(13, 8))
    top = fig.add_axes((.06, .15, .31, .74))
    draw_dxf(top, OUT/"cut"/"06A_lid_inset_TTP223.dxf")
    top.add_patch(Rectangle(MODULE_XY, 23.5, 23.5, fc="#cce3f1", ec="#3e6d91", ls="--", lw=.9))
    top.add_patch(Circle((17, 47.5), 5.95, ec="#3e6d91", fc="none", lw=.8))
    top.text(17, 39, "23.5 x 23.5 PCB\nThickness provisional", ha="center", fontsize=7)
    top.text(17, 58, "23.9 x 23.9 opening", ha="center", fontsize=8)
    top.text(17, 18, "ESP32-S3 Zero\nbelow lid", ha="center", fontsize=8, color="#55717f")
    top.text(17, 30, "Wires underneath PCB", ha="center", fontsize=7, color="#55717f")
    dimension(top, (0, -3), (W, -3), "34 mm")
    dimension(top, (-3, 0), (-3, L), "60 mm", True)
    top.set_xlim(-8, W+5)
    top.set_ylim(-6, L+6)
    top.axis("off")
    top.set_title("A / INSET TTP223 TOP", fontsize=12, loc="left", weight="bold", pad=15)

    side = fig.add_axes((.44, .48, .51, .34))
    for i in range(6):
        side.add_patch(Rectangle((0, 2*i), L, 2, fc=("#d8e8ef" if i % 2 else "#c5dce7"), ec="#7897a8", lw=.6))
    side.add_patch(Rectangle((31.05, 10), 23.9, 2, fc="white", ec="none"))
    side.add_patch(Rectangle((31.25, 10.3), 23.5, 1.6, fc="#3d7ba5", ec="#225477", lw=.6))
    side.add_patch(Rectangle((53.3, 10), 1, .3, fc="#d8b269", ec="none"))
    side.add_patch(Rectangle((36.7, 11.9), 1.7, 1.15, fc="#2d3540", ec="none"))
    side.add_patch(Rectangle((2.5, 4), 23.5, 1.6, fc="#4d7691", ec="none", alpha=.6))
    dimension(side, (-4, 0), (-4, 12), "12 mm", True)
    side.annotate("PCB face z=11.9\nLid face z=12", xy=(49, 11.9), xytext=(46, 20), ha="center", fontsize=9,
                  arrowprops={"arrowstyle": "-", "color": "#55717f"})
    side.annotate("IC / solder protrude", xy=(37.5, 13.05), xytext=(20, 19), fontsize=8,
                  arrowprops={"arrowstyle": "-", "color": "#55717f"})
    side.set_xlim(-9, 64)
    side.set_ylim(-4, 24)
    side.set_aspect("equal")
    side.axis("off")
    side.set_title("SIDE / NOMINAL STACK", fontsize=12, loc="left", weight="bold")

    fig.text(.45, .36, "NEAR-FLUSH SENSING PLANE", fontsize=13, weight="bold", color="#224a60")
    fig.text(.45, .325, "PCB: 1.6 mm assumed; insulating shim: 0.3 mm nominal.\nShim = measured lid thickness - 0.1 mm - PCB thickness.\nNegative result: near flush needs a revised lid/structure.", fontsize=10, linespacing=1.6, va="top")
    fig.text(.45, .205, "Remove the header; solder three soft leads on PCB underside.\nRoute internally below the module; no lid wire notch.\nOnly the sensing plane is near flush. Components protrude.", fontsize=9, linespacing=1.6, color="#55717f", va="top")
    fig.suptitle("FIDO R2 / 23.5 mm SQUARE TTP223 INSET", x=.06, y=.97, ha="left", fontsize=19, weight="bold")
    fig.text(.06, .05, "Body 60 x 34 x 12 mm | Six 2 mm PMMA sheets | Four M2 screws | USB-C cable connection", fontsize=10)
    fig.text(.06, .02, "Engineering preview, not a cutting template. First article: verify PCB/sheet thickness, wiring and actual USB cable.", fontsize=8, color="#55717f")
    for suffix in ("png", "svg"):
        fig.savefig(OUT/"preview"/("dimensions_A_inset."+suffix), dpi=175, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    panel_sheet(OUT/"panelized")
    panel_sheet(OUT/"production_TTP223_only"/"panelized")
    part_sheet(list(SPECS), OUT/"preview")
    part_sheet(layer_keys(False), OUT/"production_TTP223_only")
    dimensions()
    print("Wrote R2 dimensions, both panel previews, and separate 6/8-piece sheets")
