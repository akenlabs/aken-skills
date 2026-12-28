#!/usr/bin/env python3
"""
Parametric Patent-Style Structure Sketch Generator (structure line-art, PNG 300 DPI + SVG)

Generates 3 coordinated engineering drawings for product prototyping & downstream AI coloring:
  1. <prefix>_exploded_clean.png / .svg   (Zero-annotation clean isometric exploded structure line-art for AI 3D rendering)
  2. <prefix>_exploded_patent.png / .svg  (CN Utility Model Patent style with callouts & dashed guides)
  3. <prefix>_side_dimensions.png / .svg  (2D side cross-sections with exact mm dimensions)

Dependencies: Python 3 + numpy + matplotlib (zero external CAD binaries required).
"""
import argparse
import json
import math
import pathlib
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

# CJK-capable fonts first so Chinese labels render; matplotlib falls back per glyph.
plt.rcParams["font.sans-serif"] = [
    "PingFang SC", "Hiragino Sans GB", "Heiti SC", "Microsoft YaHei", "SimHei",
    "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei", "Arial Unicode MS", "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False


PRESETS = {
    # Generic demo presets. Dimensions are illustrative, not any real product.
    "demo-wave-4layer": {
        "name": "Demo: Wave Core + 3 Flat Pads",
        "length_mm": 500.0,
        "width_mm": 300.0,
        "explode_gap_mm": 80.0,
        "layers_top_to_bottom": [
            {
                "part_no": "1",
                "type": "b_wave",
                "low_mm": 40.0,
                "mid_mm": 30.0,
                "high_mm": 60.0,
                "label": "Wave Core (40-60mm)",
                "side_label": "1 (Wave, 40-60mm)",
                "tag": True,
                "tag_pos": 0.22
            },
            {
                "part_no": "2",
                "type": "flat_pad",
                "thick_mm": 30.0,
                "label": "Soft Pad (30mm)",
                "side_label": "2 (Soft, 30mm)",
                "tag": False
            },
            {
                "part_no": "3",
                "type": "flat_pad",
                "thick_mm": 20.0,
                "label": "Medium Pad (20mm)",
                "side_label": "3 (Medium, 20mm)",
                "tag": False
            },
            {
                "part_no": "4",
                "type": "flat_pad",
                "thick_mm": 30.0,
                "label": "Firm Base Pad (30mm)",
                "side_label": "4 (Firm, 30mm)",
                "tag": False
            }
        ],
        "side_configs": [
            {"title": "4 Layers (Full)", "include_parts": ["1", "2", "3", "4"]},
            {"title": "3 Layers", "include_parts": ["1", "2", "4"]},
            {"title": "2 Layers", "include_parts": ["1", "4"]}
        ]
    },
    "demo-arch-modular": {
        "name": "Demo: Core with Arch Cavities + Interchangeable Bars + Pads",
        "length_mm": 480.0,
        "width_mm": 300.0,
        "explode_gap_mm": 74.0,
        "layers_top_to_bottom": [
            {
                "part_no": "1",
                "type": "b_wave",
                "low_mm": 80.0,
                "mid_mm": 68.0,
                "high_mm": 96.0,
                "arch_cavities": {"centers_ratio": [0.22, 0.78], "radius_mm": 38.0},
                "label": "Core with Dual Arch Cavities",
                "side_label": "1 (Core, 80-96mm)",
                "tag": False
            },
            {
                "part_no": "2",
                "type": "arch_bars",
                "centers_ratio": [0.22, 0.78],
                "radius_mm": 38.0,
                "label": "Dual Interchangeable Arch Bars",
                "side_label": "2 (Arch Bars)",
                "tag": False
            },
            {
                "part_no": "3",
                "type": "flat_pad",
                "thick_mm": 15.0,
                "label": "Height Pad 1 (15mm)",
                "side_label": "3 (Pad, 15mm)",
                "tag": False
            },
            {
                "part_no": "4",
                "type": "flat_pad",
                "thick_mm": 15.0,
                "label": "Height Pad 2 (15mm)",
                "side_label": "4 (Pad, 15mm)",
                "tag": False
            }
        ],
        "side_configs": [
            {"title": "No Pad", "include_parts": ["1", "2"]},
            {"title": "1 Pad (+15mm)", "include_parts": ["1", "2", "3"]},
            {"title": "2 Pads (+30mm)", "include_parts": ["1", "2", "3", "4"]}
        ]
    },
    "demo-flat-stack": {
        "name": "Demo: Flat Stack (3 Layers)",
        "length_mm": 400.0,
        "width_mm": 300.0,
        "explode_gap_mm": 60.0,
        "layers_top_to_bottom": [
            {"part_no": "1", "type": "flat_pad", "thick_mm": 25.0,
             "label": "Top Layer (25mm)", "side_label": "1 (Top, 25mm)", "tag": True, "tag_pos": 0.3},
            {"part_no": "2", "type": "flat_pad", "thick_mm": 40.0,
             "label": "Middle Layer (40mm)", "side_label": "2 (Middle, 40mm)", "tag": False},
            {"part_no": "3", "type": "flat_pad", "thick_mm": 20.0,
             "label": "Base Layer (20mm)", "side_label": "3 (Base, 20mm)", "tag": False}
        ],
        "side_configs": [
            {"title": "3 Layers (Full)", "include_parts": ["1", "2", "3"]},
            {"title": "2 Layers", "include_parts": ["1", "3"]}
        ]
    }
}


def b_profile_z(y_norm, low_mm, mid_mm, high_mm):
    t = np.asarray(y_norm, dtype=float)
    z = np.zeros_like(t)
    for i, u in enumerate(t):
        if u < 0.14:
            s = u / 0.14
            z[i] = low_mm * (0.58 + 0.42 * math.sin(s * math.pi / 2.0))
        elif u < 0.46:
            s = (u - 0.14) / (0.46 - 0.14)
            z[i] = low_mm - (low_mm - mid_mm) * 0.5 * (1.0 - math.cos(math.pi * s))
        elif u < 0.84:
            s = (u - 0.46) / (0.84 - 0.46)
            z[i] = mid_mm + (high_mm - mid_mm) * 0.5 * (1.0 - math.cos(math.pi * s))
        else:
            s = (u - 0.84) / (1.0 - 0.84)
            z[i] = high_mm * (0.58 + 0.42 * math.cos(s * math.pi / 2.0))
    return z


def arch_bottom_z(ys, width_mm, cavities):
    """Return bottom z offset along y for a b_wave layer with semi-circular arch cavities."""
    zb = np.zeros_like(ys)
    if not cavities:
        return zb
    r = float(cavities["radius_mm"])
    for ratio in cavities["centers_ratio"]:
        cy = width_mm * float(ratio)
        dy = ys - cy
        mask = np.abs(dy) < r
        zb[mask] = np.maximum(zb[mask], np.sqrt(np.maximum(0.0, r * r - dy[mask] * dy[mask])))
    return zb


def iso_project(pts):
    ax = math.radians(-22.0)
    ay = math.radians(28.0)
    sx, sy, sz = 0.88, 0.82, 0.96
    x, y, z = pts[..., 0], pts[..., 1], pts[..., 2]
    px = sx * x * math.cos(ax) + sy * y * math.cos(ay)
    py = sx * x * math.sin(ax) + sy * y * math.sin(ay) + sz * z
    return np.stack([px, py], axis=-1)


def layer_visual_height(layer):
    t = layer["type"]
    if t == "flat_pad":
        return float(layer["thick_mm"])
    if t == "b_wave":
        return float(layer["high_mm"])
    if t == "arch_bars":
        return float(layer["radius_mm"])
    raise ValueError(f"Unsupported layer type: {t}")


def draw_tag_tab(ax, L, z0, h, tag_pos, zord=10):
    tx0 = L * float(tag_pos)
    tx1 = tx0 + min(38.0, L * 0.065)
    ty_out = -22.0
    tz = z0 + h * 0.45
    tab = iso_project(np.array([
        [tx0, 0, tz], [tx1, 0, tz], [tx1, ty_out, tz - 3.0], [tx0, ty_out, tz - 3.0]
    ]))
    ax.add_patch(Polygon(tab, closed=True, facecolor="#FFFFFF", edgecolor="#111111",
                         linewidth=1.1, joinstyle="round", zorder=zord + 2))


def draw_flat_pad(ax, L, W, z0, layer, annotated=False, zord=10):
    H = float(layer["thick_mm"])
    lw_o, lw_i = 1.6, 0.95
    fl = np.array([[0, 0, z0], [L, 0, z0], [L, 0, z0 + H], [0, 0, z0 + H]])
    fr = np.array([[L, 0, z0], [L, W, z0], [L, W, z0 + H], [L, 0, z0 + H]])
    top = np.array([[0, 0, z0 + H], [L, 0, z0 + H], [L, W, z0 + H], [0, W, z0 + H]])
    for poly in (fl, fr, top):
        ax.add_patch(Polygon(iso_project(poly), closed=True, facecolor="#FFFFFF",
                             edgecolor="#111111", linewidth=lw_o, joinstyle="round", zorder=zord))
    for seg in (
        np.array([[0, 0, z0 + H], [L, 0, z0 + H]]),
        np.array([[L, 0, z0 + H], [L, W, z0 + H]]),
        np.array([[L, 0, z0], [L, 0, z0 + H]]),
    ):
        p = iso_project(seg)
        ax.plot(p[:, 0], p[:, 1], color="#111111", lw=lw_i, solid_capstyle="round", zorder=zord + 1)
    if annotated and layer.get("tag"):
        draw_tag_tab(ax, L, z0, H, layer.get("tag_pos", 0.35), zord=zord)


def draw_arch_bars(ax, L, W, z0, layer, zord=10):
    r = float(layer["radius_mm"])
    centers = sorted([W * float(c) for c in layer["centers_ratio"]], reverse=True)
    n = 60
    lw_o = 1.6
    ax_rad = math.radians(-22.0)
    nx_dir, ny_dir = -math.sin(ax_rad), math.cos(ax_rad)

    for b_idx, cy in enumerate(centers):
        bz = zord + b_idx * 3
        thetas = np.linspace(0.0, math.pi, n)  # y from cy-r (front-left) to cy+r (back-right)
        ys = cy - r * np.cos(thetas)
        zs = r * np.sin(thetas)

        # Back-to-front painter strips along y (high y to low y)
        for i in range(n - 2, -1, -1):
            quad = np.array([
                [0, ys[i + 1], z0 + zs[i + 1]],
                [L, ys[i + 1], z0 + zs[i + 1]],
                [L, ys[i], z0 + zs[i]],
                [0, ys[i], z0 + zs[i]],
            ])
            ax.add_patch(Polygon(iso_project(quad), closed=True, facecolor="#FFFFFF",
                                 edgecolor="#FFFFFF", linewidth=0.3, zorder=bz))

        # Front-right semi-circular face at x = L
        fr = np.vstack([
            np.array([[L, cy - r, z0], [L, cy + r, z0]]),
            np.column_stack([np.full(n, L), ys[::-1], z0 + zs[::-1]])
        ])
        ax.add_patch(Polygon(iso_project(fr), closed=True, facecolor="#FFFFFF",
                             edgecolor="#111111", linewidth=lw_o, joinstyle="round", zorder=bz + 1))

        # Silhouette top ridge & front-left base edge
        p_x0 = iso_project(np.column_stack([np.zeros(n), ys, z0 + zs]))
        idx_ridge = int(np.argmax(p_x0[:, 0] * nx_dir + p_x0[:, 1] * ny_dir))
        ax.plot(p_x0[:idx_ridge + 1, 0], p_x0[:idx_ridge + 1, 1], color="#111111", lw=lw_o,
                solid_capstyle="round", zorder=bz + 2)
        ridge = iso_project(np.array([[0, ys[idx_ridge], z0 + zs[idx_ridge]],
                                      [L, ys[idx_ridge], z0 + zs[idx_ridge]]]))
        ax.plot(ridge[:, 0], ridge[:, 1], color="#111111", lw=lw_o, solid_capstyle="round", zorder=bz + 2)
        base_edge = iso_project(np.array([[0, cy - r, z0], [L, cy - r, z0]]))
        ax.plot(base_edge[:, 0], base_edge[:, 1], color="#111111", lw=lw_o, solid_capstyle="round", zorder=bz + 2)


def draw_b_wave(ax, L, W, z0, layer, annotated=False, zord=10):
    n = 160
    ys = np.linspace(0.0, W, n)
    zs = b_profile_z(ys / W, float(layer["low_mm"]), float(layer["mid_mm"]), float(layer["high_mm"]))
    cavities = layer.get("arch_cavities")
    zb = arch_bottom_z(ys, W, cavities)
    lw_o, lw_i = 1.6, 0.95

    # Paint top surface quads back-to-front
    for i in range(n - 2, -1, -1):
        quad = np.array([
            [0, ys[i + 1], z0 + zs[i + 1]],
            [L, ys[i + 1], z0 + zs[i + 1]],
            [L, ys[i], z0 + zs[i]],
            [0, ys[i], z0 + zs[i]],
        ])
        ax.add_patch(Polygon(iso_project(quad), closed=True, facecolor="#FFFFFF",
                             edgecolor="#FFFFFF", linewidth=0.3, zorder=zord))

    # Front-left wall y = 0
    fl_h = zs[0]
    fl = np.array([[0, 0, z0], [L, 0, z0], [L, 0, z0 + fl_h], [0, 0, z0 + fl_h]])
    ax.add_patch(Polygon(iso_project(fl), closed=True, facecolor="#FFFFFF",
                         edgecolor="#111111", linewidth=lw_o, joinstyle="round", zorder=zord + 1))

    # Front-right contoured face x = L (including arch cutouts if any)
    fr_pts = np.vstack([
        np.column_stack([np.full(n, L), ys, z0 + zb]),
        np.column_stack([np.full(n, L), ys[::-1], z0 + zs[::-1]])
    ])
    ax.add_patch(Polygon(iso_project(fr_pts), closed=True, facecolor="#FFFFFF",
                         edgecolor="#111111", linewidth=lw_o, joinstyle="round", zorder=zord + 1))

    # If arch cavities exist, draw subtle receding inner cavity line only on bottom edge
    if cavities:
        r = float(cavities["radius_mm"])
        for ratio in cavities["centers_ratio"]:
            cy = W * float(ratio)
            p_in = iso_project(np.array([[L, cy - r, z0], [L - min(L * 0.16, 75.0), cy - r, z0]]))
            ax.plot(p_in[:, 0], p_in[:, 1], color="#333333", lw=0.85, zorder=zord)

    # Top silhouette ridge & visible back-left profile
    p_x0 = iso_project(np.column_stack([np.zeros(n), ys, z0 + zs]))
    ax_rad = math.radians(-22.0)
    nx_dir, ny_dir = -math.sin(ax_rad), math.cos(ax_rad)
    idx_ridge = int(np.argmax(p_x0[:, 0] * nx_dir + p_x0[:, 1] * ny_dir))
    ax.plot(p_x0[:idx_ridge + 1, 0], p_x0[:idx_ridge + 1, 1], color="#111111", lw=lw_o,
            solid_capstyle="round", zorder=zord + 2)
    ridge = iso_project(np.array([[0, ys[idx_ridge], z0 + zs[idx_ridge]],
                                  [L, ys[idx_ridge], z0 + zs[idx_ridge]]]))
    ax.plot(ridge[:, 0], ridge[:, 1], color="#111111", lw=lw_o, solid_capstyle="round", zorder=zord + 2)

    fl_top = iso_project(np.array([[0, 0, z0 + fl_h], [L, 0, z0 + fl_h]]))
    ax.plot(fl_top[:, 0], fl_top[:, 1], color="#111111", lw=lw_i, solid_capstyle="round", zorder=zord + 2)

    if annotated and layer.get("tag"):
        draw_tag_tab(ax, L, z0, fl_h, layer.get("tag_pos", 0.22), zord=zord)


def render_exploded(spec, out_dir, prefix, annotated=False):
    L = float(spec["length_mm"])
    W = float(spec["width_mm"])
    gap = float(spec.get("explode_gap_mm", 86.0))
    layers_tb = spec["layers_top_to_bottom"]
    layers_bt = list(reversed(layers_tb))

    # Compute Z base for each layer (bottom to top)
    z_bases = []
    z_cur = 0.0
    for lyr in layers_bt:
        z_bases.append(z_cur)
        z_cur += layer_visual_height(lyr) + gap
    z_top_total = z_cur - gap

    fig_w = 10.2 if L <= 650 else 11.6
    fig, ax = plt.subplots(figsize=(fig_w, 8.2), dpi=300)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    if annotated and len(layers_bt) >= 2:
        z_first_top = z_bases[0] + layer_visual_height(layers_bt[0])
        z_last_bot = z_bases[-1]
        for (cx, cy) in [(0, 0), (L, 0), (L, W)]:
            pb = iso_project(np.array([cx, cy, z_first_top]))
            pt = iso_project(np.array([cx, cy, z_last_bot]))
            ax.plot([pb[0], pt[0]], [pb[1], pt[1]],
                    color="#444444", lw=0.75, ls=(0, (6, 4)), zorder=1)

    for idx, (lyr, z0) in enumerate(zip(layers_bt, z_bases)):
        zord = 10 + idx * 10
        t = lyr["type"]
        if t == "flat_pad":
            draw_flat_pad(ax, L, W, z0, lyr, annotated=annotated, zord=zord)
        elif t == "b_wave":
            draw_b_wave(ax, L, W, z0, lyr, annotated=annotated, zord=zord)
        elif t == "arch_bars":
            draw_arch_bars(ax, L, W, z0, lyr, zord=zord)

    # Compute projected bounding box for crisp framing & annotation placement
    corners = np.array([
        [0, 0, 0], [L, 0, 0], [L, W, 0], [0, W, 0],
        [0, 0, z_top_total], [L, 0, z_top_total], [L, W, z_top_total], [0, W, z_top_total]
    ])
    p_all = iso_project(corners)
    xmin, xmax = float(p_all[:, 0].min()), float(p_all[:, 0].max())
    ymin, ymax = float(p_all[:, 1].min()), float(p_all[:, 1].max())

    if annotated:
        # Patent-style underlined figure number "100"
        title_x = (xmin + xmax) * 0.62
        title_y = ymax + 55.0
        ax.text(title_x, title_y, "100", fontsize=17, fontfamily="serif", ha="center", color="#111111")
        ax.plot([title_x - 24, title_x + 24], [title_y - 12, title_y - 12], color="#111111", lw=1.0)

        right_label_x = xmax + 85.0
        legend_bits = []
        for lyr, z0 in zip(layers_tb, reversed(z_bases)):
            pno = str(lyr["part_no"])
            legend_bits.append(f"{pno}: {lyr['label']}")
            h = layer_visual_height(lyr)
            target_pt = iso_project(np.array([L * 0.92, W * 0.55, z0 + h * 0.55]))
            lbl_y = target_pt[1] + 22.0
            ax.annotate(
                pno, xy=(target_pt[0], target_pt[1]), xytext=(right_label_x, lbl_y),
                fontsize=14, fontfamily="serif", color="#111111", ha="center", va="center",
                zorder=90,
                arrowprops=dict(arrowstyle="->", color="#111111", lw=0.9, connectionstyle="arc3,rad=0.10")
            )

        # If any layer has tags, add a single left callout "T"
        tagged = [(lyr, z0) for lyr, z0 in zip(layers_tb, reversed(z_bases)) if lyr.get("tag")]
        if tagged:
            lyr0, z0_0 = tagged[0]
            tp = iso_project(np.array([L * float(lyr0.get("tag_pos", 0.22)) + 15.0, -18.0, z0_0 + 14.0]))
            ax.annotate(
                "T", xy=(tp[0], tp[1]), xytext=(xmin - 65.0, tp[1] + 10.0),
                fontsize=13, fontfamily="serif", color="#111111", ha="center", va="center",
                zorder=90,
                arrowprops=dict(arrowstyle="->", color="#111111", lw=0.9, connectionstyle="arc3,rad=0.12")
            )
            legend_bits.append("T: Spec Tags")

        ax.text((xmin + xmax) / 2.0, ymin - 68.0, "   |   ".join(legend_bits),
                fontsize=9.0, fontfamily="sans-serif", color="#333333", ha="center")

    pad_x = 125.0 if annotated else 60.0
    pad_y_bot = 95.0 if annotated else 45.0
    pad_y_top = 95.0 if annotated else 45.0
    ax.set_aspect("equal")
    ax.set_xlim(xmin - pad_x, xmax + pad_x)
    ax.set_ylim(ymin - pad_y_bot, ymax + pad_y_top)
    ax.axis("off")
    plt.tight_layout(pad=0.3)

    suffix = "exploded_patent" if annotated else "exploded_clean"
    png_path = out_dir / f"{prefix}_{suffix}.png"
    svg_path = out_dir / f"{prefix}_{suffix}.svg"
    fig.savefig(png_path, dpi=300, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.22)
    fig.savefig(svg_path, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.22)
    plt.close(fig)
    return png_path, svg_path


def render_side_dimensions(spec, out_dir, prefix):
    W = float(spec["width_mm"])
    parts_map = {str(l["part_no"]): l for l in spec["layers_top_to_bottom"]}
    configs = spec.get("side_configs") or [
        {"title": "Full Assembly", "include_parts": [str(l["part_no"]) for l in spec["layers_top_to_bottom"]]}
    ]
    n_cfg = len(configs)
    fig, axes = plt.subplots(1, n_cfg, figsize=(4.6 * n_cfg, 4.5), dpi=300)
    if n_cfg == 1:
        axes = [axes]
    fig.patch.set_facecolor("#FFFFFF")
    ys = np.linspace(0.0, W, 200)

    max_h_all = 0.0
    for ax, cfg in zip(axes, configs):
        ax.set_facecolor("#FFFFFF")
        inc = [parts_map[str(p)] for p in cfg["include_parts"] if str(p) in parts_map]
        # Stack bottom to top: flat_pads first, then b_wave (arch_bars fit inside b_wave)
        pads = [l for l in reversed(inc) if l["type"] == "flat_pad"]
        waves = [l for l in inc if l["type"] == "b_wave"]
        bars = [l for l in inc if l["type"] == "arch_bars"]

        z_cur = 0.0
        for p in pads:
            th = float(p["thick_mm"])
            rect = np.array([[0, z_cur], [W, z_cur], [W, z_cur + th], [0, z_cur + th]])
            ax.add_patch(Polygon(rect, closed=True, facecolor="#FFFFFF", edgecolor="#111111", lw=1.4))
            fs = 5.6 if th <= 12 else (7.2 if th <= 18 else 8.2)
            ax.text(W / 2, z_cur + th / 2, p.get("side_label", p["part_no"]),
                    fontsize=fs, ha="center", va="center", color="#222222")
            z_cur += th

        h_low = z_cur
        h_high = z_cur
        for w in waves:
            zs_top = b_profile_z(ys / W, float(w["low_mm"]), float(w["mid_mm"]), float(w["high_mm"]))
            top_poly = np.vstack([
                np.array([[0, z_cur], [W, z_cur]]),
                np.column_stack([ys[::-1], z_cur + zs_top[::-1]])
            ])
            ax.add_patch(Polygon(top_poly, closed=True, facecolor="#FFFFFF", edgecolor="#111111", lw=1.5))
            # Draw arch cavities/bars if present
            cav = w.get("arch_cavities")
            if cav:
                r = float(cav["radius_mm"])
                th_arc = np.linspace(0, math.pi, 60)
                for ratio in cav["centers_ratio"]:
                    cy = W * float(ratio)
                    ax.plot(cy + r * np.cos(th_arc), z_cur + r * np.sin(th_arc),
                            color="#111111", lw=1.3 if bars else 1.0, ls="-" if bars else "--")
            label_y = z_cur + float(w["mid_mm"]) * (0.76 if cav else 0.55)
            ax.text(W * 0.48, label_y,
                    w.get("side_label", w["part_no"]), fontsize=8.2, ha="center", va="center", color="#333333")
            h_low = z_cur + float(w["low_mm"])
            h_high = z_cur + float(w["high_mm"])

        max_h_all = max(max_h_all, h_high)

        def dim_v(x_pos, y0, y1, text, offset):
            ax.annotate("", xy=(x_pos, y1), xytext=(x_pos, y0),
                        arrowprops=dict(arrowstyle="<->", color="#111111", lw=0.8))
            ax.plot([x_pos - offset * 0.35, 0 if offset < 0 else W], [y1, y1], color="#666666", lw=0.6, ls="--")
            ax.plot([x_pos - offset * 0.35, 0 if offset < 0 else W], [y0, y0], color="#666666", lw=0.6, ls="--")
            ax.text(x_pos + offset, (y0 + y1) / 2, text, fontsize=8.8, rotation=90,
                    ha="center", va="center", color="#111111")

        dim_v(-32, 0, h_low, f"{int(round(h_low))} mm", -18)
        dim_v(W + 32, 0, h_high, f"{int(round(h_high))} mm", 18)

        ax.annotate("", xy=(W, -22), xytext=(0, -22),
                    arrowprops=dict(arrowstyle="<->", color="#111111", lw=0.8))
        ax.text(W / 2, -37, f"{int(round(W))} mm ({W/25.4:.1f} in)",
                fontsize=8.5, ha="center", va="center", color="#111111")

        subtitle = f"Low {int(round(h_low))}mm ({h_low/25.4:.1f}\") / High {int(round(h_high))}mm ({h_high/25.4:.1f}\")"
        ax.set_title(f"{cfg['title']}\n{subtitle}", fontsize=9.8, pad=10, color="#111111")
        ax.set_aspect("equal")
        ax.set_xlim(-78, W + 78)
        ax.set_ylim(-52, max(175.0, max_h_all + 28.0))
        ax.axis("off")

    plt.tight_layout(pad=0.8)
    png_path = out_dir / f"{prefix}_side_dimensions.png"
    svg_path = out_dir / f"{prefix}_side_dimensions.svg"
    fig.savefig(png_path, dpi=300, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.2)
    fig.savefig(svg_path, facecolor="#FFFFFF", bbox_inches="tight", pad_inches=0.2)
    plt.close(fig)
    return png_path, svg_path


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Generate parametric patent-style structure sketches (line-art, PNG + SVG)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--preset", choices=sorted(PRESETS.keys()), help="Built-in product preset")
    src.add_argument("--spec", help="Path to custom JSON spec file")
    ap.add_argument("--out-dir", required=True, help="Output directory")
    ap.add_argument("--prefix", default="cad", help="Output filename prefix")
    args = ap.parse_args()

    if args.preset:
        spec = PRESETS[args.preset]
    else:
        spec = json.loads(pathlib.Path(args.spec).expanduser().read_text(encoding="utf-8"))

    out_dir = pathlib.Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    p1, s1 = render_exploded(spec, out_dir, args.prefix, annotated=False)
    p2, s2 = render_exploded(spec, out_dir, args.prefix, annotated=True)
    p3, s3 = render_side_dimensions(spec, out_dir, args.prefix)

    print(json.dumps({
        "name": spec.get("name", args.prefix),
        "outputs": {
            "exploded_clean_png": str(p1),
            "exploded_clean_svg": str(s1),
            "exploded_patent_png": str(p2),
            "exploded_patent_svg": str(s2),
            "side_dimensions_png": str(p3),
            "side_dimensions_svg": str(s3),
        }
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
