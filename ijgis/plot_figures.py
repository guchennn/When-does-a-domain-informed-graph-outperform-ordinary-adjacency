"""Rebuild the three numerical figures from archived tables."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import mean

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter
from matplotlib.transforms import ScaledTranslation
import numpy as np

# ── Mandatory editable font & editorial serif style ──────────────────────────
mpl.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "font.size": 7.3,
    "axes.labelsize": 7.5,
    "axes.labelweight": "bold",
    "axes.titlesize": 7.9,
    "axes.titleweight": "bold",
    "xtick.labelsize": 6.9,
    "ytick.labelsize": 6.9,
    "legend.fontsize": 6.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.76,
    "text.color": "#1A2330",
    "axes.edgecolor": "#475569",
    "axes.labelcolor": "#1A2330",
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "axes.facecolor": "white",
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
    "legend.frameon": False,
    "svg.hashsalt": "ijgis-distilled-slim-v4",
})

SCRIPT_DIR = Path(__file__).resolve().parent
DATA = SCRIPT_DIR / "data"
OUT_FIGURES = SCRIPT_DIR / "generated" / "figures"

# ── Paired Light-Fill / Dark-Same-Hue-Edge Editorial Palette ─────────────────
INK = "#1A2330"
MUTED = "#475569"
SPINE = "#475569"
GRID = "#E5EBF1"
BAND_ALT = "#F6F8FB"
BAND_NET = "#FBF6EA"

BLUE = ("#B8D6EC", "#1B5B91")
BLUE_SOFT = ("#D7E8F5", "#4885B8")
CORAL = ("#F3C2B0", "#B84322")
CORAL_SOFT = ("#F8DDD3", "#D46E4E")
PLUM = ("#D1C8E8", "#5A458C")
TEAL = ("#B0DDD6", "#1C7470")
SAGE = ("#D3E7DC", "#4B8B74")
SLATE = ("#CFD8E3", "#334155")

DIV_CMAP = LinearSegmentedColormap.from_list(
    "editorial_div",
    ["#B44020", "#DA7452", "#F2C0AE", "#FAFBFD", "#A9CEE8", "#4889BD", "#1B5B91"],
)

WIDTH_MM = 144.0
WIDTH_IN = WIDTH_MM / 25.4


def read_csv(name: str) -> list[dict[str, str]]:
    with (DATA / f"{name}.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def filter_rows(records: list[dict[str, str]], **filters) -> list[dict[str, str]]:
    return [r for r in records if all(r[k] == str(v) for k, v in filters.items())]


def exact_row(records: list[dict[str, str]], **filters) -> dict[str, str]:
    matched = filter_rows(records, **filters)
    assert len(matched) == 1, f"Expected 1 row for {filters}, got {len(matched)}"
    return matched[0]


def fmt_minus(decimals: int | None = None) -> FuncFormatter:
    def _fmt(val: float, _pos: int) -> str:
        if abs(val) < 1e-9:
            return "0"
        s = f"{val:.{decimals}f}" if decimals is not None else f"{val:g}"
        return s.replace("-", "−")
    return FuncFormatter(_fmt)


def add_panel_header(
    ax: plt.Axes,
    letter: str,
    title: str,
    x_offset_pt: float = -2.0,
    y_offset_pt: float = 4.5,
    title_gap_pt: float = 10.5,
) -> None:
    off_l = ScaledTranslation(x_offset_pt / 72.0, y_offset_pt / 72.0, ax.figure.dpi_scale_trans)
    ax.text(
        0.0, 1.0, letter,
        transform=ax.transAxes + off_l,
        fontsize=8.8, fontweight="bold", color=INK,
        ha="left", va="bottom", clip_on=False,
    )
    if title:
        off_t = ScaledTranslation((x_offset_pt + title_gap_pt) / 72.0, y_offset_pt / 72.0, ax.figure.dpi_scale_trans)
        ax.text(
            0.0, 1.0, title,
            transform=ax.transAxes + off_t,
            fontsize=7.8, fontweight="bold", color=INK,
            ha="left", va="bottom", clip_on=False,
        )


def gaussian_kde_1d(samples: np.ndarray, grid: np.ndarray) -> np.ndarray:
    n = len(samples)
    std = float(np.std(samples, ddof=1))
    iqr = float(np.subtract(*np.percentile(samples, [75, 25])))
    sigma = min(std, iqr / 1.34) if iqr > 1e-9 else std
    bw = max(0.9 * sigma * (n ** -0.2), 1e-4)
    diff = (grid[:, None] - samples[None, :]) / bw
    return np.exp(-0.5 * diff * diff).mean(axis=1) / (bw * np.sqrt(2.0 * np.pi))


def bold_ticks(ax: plt.Axes) -> None:
    for lbl in ax.get_xticklabels() + ax.get_yticklabels():
        lbl.set_fontweight("bold")


# =============================================================================
# FIGURE 3 — Streamlined 1x2 (Mirrored Ribbons + Outlined Stacked Bars)
# =============================================================================
def build_fig3_controlled() -> tuple[plt.Figure, dict]:
    reps = read_csv("score_redistribution")
    scores = read_csv("score")
    chain = read_csv("chain")
    assert len(reps) == 4800

    height_in = 68.0 / 25.4
    fig = plt.figure(figsize=(WIDTH_IN, height_in), dpi=600)
    gs = fig.add_gridspec(
        1, 2,
        width_ratios=[1.24, 1.0],
        left=0.098, right=0.985, top=0.885, bottom=0.155,
        wspace=0.22,
    )
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])

    # ── Panel a: Mirrored butterfly ribbons + outlined KDE wings ────────────
    x_off = [0.0, 0.25, 0.5, 1.0]
    ax_a.set_xlim(-0.04, 1.40)
    ax_a.set_ylim(-8.5, 8.5)
    ax_a.set_xticks(x_off, labels=["0", "0.25", "0.5", "1"])
    ax_a.set_yticks([-8, -4, 0, 4, 8])
    ax_a.yaxis.set_major_formatter(fmt_minus())
    ax_a.yaxis.grid(True, color=GRID, linewidth=0.52, zorder=0.2)
    ax_a.set_axisbelow(True)
    ax_a.axhline(0, color=SPINE, linewidth=0.80, linestyle=(0, (2.2, 2.0)), zorder=1.0)
    ax_a.axvline(1.025, color="#D5DEE8", linewidth=0.72, zorder=0.6)
    ax_a.tick_params(direction="out", length=2.6, width=0.70, pad=2.5)
    ax_a.set_xlabel("Score offset", labelpad=3.2)
    ax_a.set_ylabel("AP contribution (pp)", labelpad=3.5)
    add_panel_header(ax_a, "a", "Zero-sum redistribution (200 runs)")

    grp_pairs = {0: (CORAL, CORAL_SOFT), 1: (BLUE, BLUE_SOFT), 2: (SLATE, SLATE)}
    kde_cache: dict[tuple[int, int], np.ndarray] = {}
    end_means: dict[tuple[int, int], float] = {}

    for comp in (0, 1):
        is_40 = comp == 1
        for g in (0, 1, 2):
            stats = []
            for off in x_off:
                spec = dict(
                    composition=comp, scenario="redistribution", offset=off,
                    weight_id=0, reference_id=1, metric="allocation", group=g,
                )
                replicates = filter_rows(reps, **spec)
                assert len(replicates) == 200
                vals = np.array([100.0 * float(r["estimate"]) for r in replicates])
                expected_mean = 100.0 * float(exact_row(scores, **spec)["mean"])
                assert abs(vals.mean() - expected_mean) < 1e-9
                stats.append((vals.mean(), *np.quantile(vals, [0.025, 0.975])))
                if off == 1.0:
                    kde_cache[(comp, g)] = vals
                    end_means[(comp, g)] = float(vals.mean())

            m, lo, hi = np.transpose(stats)
            fill_c, edge_c = grp_pairs[g][0] if is_40 else grp_pairs[g][1]
            if g == 2 and not is_40:
                continue
            ax_a.fill_between(x_off, lo, hi, facecolor=fill_c, alpha=0.58 if is_40 else 0.35, edgecolor="none", zorder=1.4 if is_40 else 1.1)
            ax_a.plot(x_off, m, color=edge_c, linestyle="-" if is_40 else (0, (4.0, 2.0)), linewidth=1.65 if is_40 else 1.20, zorder=3.2 if is_40 else 2.6)

    kde_x0, kde_w = 1.035, 0.14
    for comp, g in [(1, 1), (0, 1), (1, 2), (0, 0), (1, 0)]:
        vals = kde_cache[(comp, g)]
        is_40 = comp == 1
        fill_c, edge_c = grp_pairs[g][0] if is_40 else grp_pairs[g][1]
        y_lo, y_hi = np.quantile(vals, [0.01, 0.99])
        yg = np.linspace(y_lo, y_hi, 80)
        dens = gaussian_kde_1d(vals, yg)
        dens_scaled = dens / dens.max() * (kde_w if is_40 else kde_w * 0.68)
        ax_a.fill_betweenx(
            yg, kde_x0, kde_x0 + dens_scaled,
            facecolor=fill_c, alpha=0.72 if is_40 else 0.45,
            edgecolor=edge_c, linewidth=0.90 if is_40 else 0.72,
            zorder=2.4 if is_40 else 2.0,
        )

    for y_pos, txt, col in [
        (end_means[(1, 1)] + 0.15, "B (40%)", BLUE[1]),
        (end_means[(0, 1)] - 0.15, "B (20%)", BLUE_SOFT[1]),
        (0.55, "C", SLATE[1]),
        (end_means[(0, 0)] + 0.15, "A (20%)", CORAL_SOFT[1]),
        (end_means[(1, 0)] - 0.15, "A (40%)", CORAL[1]),
    ]:
        ax_a.text(1.205, y_pos, txt, fontsize=6.3, fontweight="bold", color=col, ha="left", va="center")

    key_a = [
        Line2D([], [], color=INK, lw=1.65, ls="-"),
        Line2D([], [], color=MUTED, lw=1.20, ls=(0, (4.0, 2.0))),
    ]
    leg_a = ax_a.legend(
        key_a, ["40% share", "20% share"],
        loc="upper left", bbox_to_anchor=(0.01, 0.99),
        handlelength=1.8, handletextpad=0.45, labelspacing=0.25,
        fontsize=6.3, frameon=False,
    )
    for t in leg_a.get_texts():
        t.set_fontweight("bold")
    ax_a.text(0.02, -6.55, "Overall & within-group\nΔAP = 0 (population)", fontsize=6.0, color=MUTED, style="italic", ha="left", va="center", linespacing=1.22)
    bold_ticks(ax_a)

    # ── Panel b: Outlined stacked bars (Equal vs Reweighted 1:10) ───────────
    ax_b.set_xlim(-0.55, 6.00)
    ax_b.set_ylim(-0.35, 6.15)
    bar_xs = [0.0, 0.85, 1.70, 3.25, 4.10, 4.95]
    ax_b.set_xticks(bar_xs, labels=["0", "0.5", "1", "0", "0.5", "1"])
    ax_b.set_yticks([0, 2, 4])
    ax_b.yaxis.set_major_formatter(fmt_minus())
    ax_b.yaxis.grid(True, color=GRID, linewidth=0.52, zorder=0.2)
    ax_b.set_axisbelow(True)
    ax_b.axhline(0, color=SPINE, linewidth=0.82, zorder=2.4)
    ax_b.axvline(2.475, color="#CBD5E1", linewidth=0.75, linestyle=(0, (2.4, 2.0)), zorder=0.5)
    ax_b.tick_params(direction="out", length=2.6, width=0.70, pad=2.5)
    ax_b.set_xlabel("Upstream signal (β)", labelpad=3.2)
    ax_b.set_ylabel("AP contribution (pp)", labelpad=3.2)
    add_panel_header(ax_b, "b", "Additive upstream gain")

    stack_pairs = [SAGE, TEAL, PLUM]
    stack_labels = ["0 edges", "1 edge", "≥2 edges"]
    bar_w = 0.62

    for ev, beta, bx in [
        ("full", 0.0, bar_xs[0]), ("full", 0.5, bar_xs[1]), ("full", 1.0, bar_xs[2]),
        ("1to10", 0.0, bar_xs[3]), ("1to10", 0.5, bar_xs[4]), ("1to10", 1.0, bar_xs[5]),
    ]:
        pos_bot, neg_bot, parts = 0.0, 0.0, []
        for g in (0, 1, 2):
            val = float(exact_row(chain, beta=beta, evaluation=ev, contrast="useful - wrong", group=g)["mean_pp"])
            parts.append(val)
            fc, ec = stack_pairs[g]
            if val >= 0:
                ax_b.bar(bx, val, bottom=pos_bot, width=bar_w, facecolor=fc, edgecolor=ec, linewidth=1.05, zorder=2.2)
                pos_bot += val
            else:
                ax_b.bar(bx, val, bottom=neg_bot, width=bar_w, facecolor=fc, edgecolor=ec, linewidth=1.05, zorder=2.2)
                neg_bot += val

        tot = exact_row(chain, beta=beta, evaluation=ev, contrast="useful - wrong", group="total")
        t_mean, t_lo, t_hi = float(tot["mean_pp"]), float(tot["min_study_pp"]), float(tot["max_study_pp"])
        assert abs(sum(parts) - t_mean) < 1e-6
        ax_b.errorbar(bx, t_mean, yerr=[[t_mean - t_lo], [t_hi - t_mean]], fmt="none", ecolor=INK, elinewidth=1.02, capsize=2.2, capthick=0.88, zorder=3.5)
        if beta > 0:
            y_lbl = 2.26 if (ev == "1to10" and beta == 0.5) else (t_hi + 0.16)
            ax_b.text(bx, y_lbl, f"+{t_mean:.2f}", fontsize=6.1, fontweight="bold", color=INK, ha="center", va="bottom")

    ax_b.text(0.85, 3.55, "Equal\nweights", fontsize=6.3, fontweight="bold", color=MUTED, ha="center", va="center", linespacing=1.40)
    ax_b.text(4.10, 5.82, "Reweighted (1:10)", fontsize=6.3, fontweight="bold", color=INK, ha="center", va="center")
    b_handles = [Patch(facecolor=stack_pairs[i][0], edgecolor=stack_pairs[i][1], linewidth=1.05) for i in (2, 1, 0)]
    leg_b = ax_b.legend(
        b_handles, [stack_labels[2], stack_labels[1], stack_labels[0]],
        loc="upper left", bbox_to_anchor=(0.01, 0.99),
        handlelength=1.1, handleheight=0.85, handletextpad=0.42, labelspacing=0.22,
        fontsize=6.2, frameon=False,
    )
    for t in leg_b.get_texts():
        t.set_fontweight("bold")
    bold_ticks(ax_b)

    align_opts = dict(
        axes=[ax_a, ax_b],
        panel_ids=["a", "b"],
        row_groups=[["a", "b"]],
        column_groups=[],
        exemptions=[
            {"panels": ["a", "b"], "checks": ["panel-width"], "reason": "asymmetric hero width_ratios=[1.24, 1.0]"},
        ],
    )
    return fig, align_opts


# =============================================================================
# FIGURE 4 — Streamlined 2x2 Column-Aligned Outlined Diverging Bars
# =============================================================================
def build_fig4_structure() -> tuple[plt.Figure, dict]:
    summary = read_csv("summary")
    local = read_csv("local")
    for r in summary:
        recs = filter_rows(local, **{k: r[k] for k in ("condition", "contrast", "group", "metric", "city")})
        assert len(recs) == 5
        assert abs(mean(float(x["value"]) for x in recs) * 100.0 - float(r["mean_pp"])) < 1e-8

    height_in = 110.0 / 25.4
    fig = plt.figure(figsize=(WIDTH_IN, height_in), dpi=600)
    gs = fig.add_gridspec(
        2, 2,
        left=0.105, right=0.985, top=0.892, bottom=0.088,
        wspace=0.12, hspace=0.35,
    )
    axes = np.array([[fig.add_subplot(gs[r, c]) for c in range(2)] for r in range(2)])

    cities = (("beijing", "Beijing (2023)"), ("zhengzhou", "Zhengzhou (2021)"))
    contrasts = (
        ("D8 - own", "D8 − Own", BLUE, -0.25),
        ("D8 - adjacency", "D8 − Adj", CORAL, 0.0),
        ("adjacency - own", "Adj − Own", PLUM, +0.25),
    )

    # Single shared top legend for all four panels
    r1_handles = [Patch(facecolor=pair[0], edgecolor=pair[1], linewidth=1.15) for _, _, pair, _ in contrasts]
    leg1 = fig.legend(
        r1_handles, ["D8 − Own", "D8 − Adj", "Adj − Own"],
        ncol=3, loc="center", bbox_to_anchor=(0.545, 0.962),
        columnspacing=2.0, handlelength=1.40, handleheight=0.90, handletextpad=0.48,
        fontsize=7.0, frameon=False,
    )
    for t in leg1.get_texts():
        t.set_fontweight("bold")

    x_pos = np.array([0.0, 1.0, 2.0, 3.15])
    bar_w = 0.21

    row_specs = [
        ("ap_contribution", "AP contribution (pp)", "AP decomposition", (-0.74, 0.78), [-0.6, -0.3, 0, 0.3, 0.6], 1, "Net (Σ)"),
        ("background_mean_gain", "Rank change (pp)", "Relative rank", (-2.60, 4.15), [-2, -1, 0, 1, 2, 3, 4], None, "All"),
    ]

    for row_i, (metric, ylabel, suffix, ylim, yticks, dec, summary_lbl) in enumerate(row_specs):
        groups = [("0", "0"), ("1", "1"), ("2", "≥2"), ("all", summary_lbl)]
        for col, (city, city_lbl) in enumerate(cities):
            ax = axes[row_i, col]
            ax.set_xlim(-0.55, 3.70)
            ax.set_ylim(*ylim)
            ax.set_xticks(x_pos, labels=[lbl for _, lbl in groups])
            ax.set_yticks(yticks)
            ax.yaxis.set_major_formatter(fmt_minus(dec))
            if col == 1:
                ax.tick_params(axis="y", labelleft=False)
            ax.yaxis.grid(True, color=GRID, linewidth=0.50, zorder=0.2)
            ax.set_axisbelow(True)
            ax.axvspan(0.5, 1.5, color=BAND_ALT, zorder=0.06, linewidth=0)
            ax.axvspan(2.58, 3.70, color=BAND_NET, zorder=0.06, linewidth=0)
            ax.axvline(2.58, color="#CBD5E1", linewidth=0.80, linestyle="--", zorder=0.8)
            ax.axhline(0, color=SPINE, linewidth=0.88, zorder=2.5)
            ax.tick_params(direction="out", length=2.6, width=0.70, pad=2.5)
            if row_i == 1:
                ax.set_xlabel("Upstream path length (edges)", labelpad=3.0)
            if col == 0:
                ax.set_ylabel(ylabel, labelpad=3.4)
            add_panel_header(ax, "abcd"[row_i * 2 + col], f"{city_lbl} · {suffix}")

            for g_i, (g_key, _) in enumerate(groups):
                for c_key, _, (fc, ec), dx in contrasts:
                    r = exact_row(summary, city=city, metric=metric, condition="full_domain", group=g_key, contrast=c_key)
                    m, lo, hi = float(r["mean_pp"]), float(r["resampling_q025_pp"]), float(r["resampling_q975_pp"])
                    xx = x_pos[g_i] + dx
                    ax.bar(xx, m, width=bar_w, facecolor=fc, edgecolor=ec, linewidth=1.12, zorder=2.2)
                    ax.errorbar(xx, m, yerr=[[m - lo], [hi - m]], fmt="none", ecolor=ec, elinewidth=1.00, capsize=2.0, capthick=0.86, zorder=3.5)
            bold_ticks(ax)

    align_opts = dict(
        axes=list(axes.flat),
        panel_ids=["a", "b", "c", "d"],
        row_groups=[["a", "b"], ["c", "d"]],
        column_groups=[["a", "c"], ["b", "d"]],
    )
    return fig, align_opts


# =============================================================================
# FIGURE 7 — Streamlined 1x2 Grouped Diverging Outlined Bars (Fixed vs GraphSAGE)
# =============================================================================
def build_fig7_conditions() -> tuple[plt.Figure, dict]:
    cond = read_csv("conditions")
    assert len(cond) == 24

    height_in = 70.0 / 25.4
    fig = plt.figure(figsize=(WIDTH_IN, height_in), dpi=600)
    gs = fig.add_gridspec(1, 2, left=0.102, right=0.985, top=0.805, bottom=0.148, wspace=0.11)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])

    # Two predictor hue families (Steel Blue = Fixed, Terracotta = GraphSAGE); lighter = 100, richer = all
    series_specs = [
        ("FF", "100", "Fixed · 100", ("#DCEBF7", "#2B6DA0"), -0.31),
        ("FF", "FULL", "Fixed · all", ("#8CBCE0", "#164A78"), -0.11),
        ("SAGE", "100", "GraphSAGE · 100", ("#FAE0D5", "#C85A32"), +0.11),
        ("SAGE", "FULL", "GraphSAGE · all", ("#E99E83", "#963014"), +0.31),
    ]
    feats = [("F14-noNeigh", "14"), ("F16-noD8", "16"), ("F18", "18")]
    x_base = np.array([0.0, 1.0, 2.0])
    bar_w = 0.175
    ylim = (-4.85, 4.95)

    handles = [Patch(facecolor=pair[0], edgecolor=pair[1], linewidth=1.12) for _, _, _, pair, _ in series_specs]
    leg = fig.legend(
        handles, [lbl for _, _, lbl, _, _ in series_specs],
        ncol=4, loc="center", bbox_to_anchor=(0.543, 0.935),
        columnspacing=1.05, handlelength=1.20, handleheight=0.85, handletextpad=0.38,
        fontsize=6.5, frameon=False,
    )
    for t in leg.get_texts():
        t.set_fontweight("bold")

    for idx, (ax, city, city_lbl) in enumerate([(ax_a, "beijing", "Beijing (2023)"), (ax_b, "zhengzhou", "Zhengzhou (2021)")]):
        ax.set_xlim(-0.52, 2.52)
        ax.set_ylim(*ylim)
        ax.set_xticks(x_base, labels=[lbl for _, lbl in feats])
        ax.set_yticks([-4, -2, 0, 2, 4])
        ax.yaxis.set_major_formatter(fmt_minus())
        if idx == 1:
            ax.tick_params(axis="y", labelleft=False)
        ax.yaxis.grid(True, color=GRID, linewidth=0.50, zorder=0.2)
        ax.set_axisbelow(True)
        ax.axhspan(0, ylim[1], color="#EEF6FC", alpha=0.52, zorder=0.05, linewidth=0)
        ax.axhspan(ylim[0], 0, color="#FDF2EE", alpha=0.45, zorder=0.05, linewidth=0)
        ax.axvline(0.5, color="#E2E8F0", linewidth=0.55, zorder=0.18)
        ax.axvline(1.5, color="#E2E8F0", linewidth=0.55, zorder=0.18)
        ax.axhline(0, color=SPINE, linewidth=0.90, zorder=2.5)
        ax.tick_params(direction="out", length=2.6, width=0.70, pad=2.5)
        ax.set_xlabel("Number of attributes", labelpad=3.2)
        if idx == 0:
            ax.set_ylabel("AP difference, D8 − Adj (pp)", labelpad=3.4)
        add_panel_header(ax, "ab"[idx], city_lbl)

        for f_i, (feat, _) in enumerate(feats):
            for pred, bud, _, (fc, ec), dx in series_specs:
                rec = exact_row(cond, city=city, predictor=pred, budget=bud, feature_set=feat)
                m = float(rec["d8_minus_adjacency_pp"])
                lo = float(rec["d8_minus_adjacency_low_pp"])
                hi = float(rec["d8_minus_adjacency_high_pp"])
                assert abs(m - (float(rec["d8_ap_percent"]) - float(rec["adjacency_ap_percent"]))) < 1e-8
                xx = x_base[f_i] + dx
                ax.bar(xx, m, width=bar_w, facecolor=fc, edgecolor=ec, linewidth=1.10, zorder=2.2)
                ax.errorbar(xx, m, yerr=[[m - lo], [hi - m]], fmt="none", ecolor=ec, elinewidth=0.95, capsize=1.8, capthick=0.82, zorder=3.5)

        if idx == 1:
            ax.text(2.44, 3.05, "D8 favoured ↑", fontsize=6.1, fontweight="bold", color=BLUE[1], ha="right", va="center")
            ax.text(-0.44, -4.42, "Adj favoured ↓", fontsize=6.1, fontweight="bold", color=CORAL[1], ha="left", va="center")
        bold_ticks(ax)

    align_opts = dict(
        axes=[ax_a, ax_b],
        panel_ids=["a", "b"],
        row_groups=[["a", "b"]],
        column_groups=[],
    )
    return fig, align_opts


# =============================================================================
# QA + Export Pipeline
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", type=int)
    parser.add_argument("--all-formats", action="store_true")
    args = parser.parse_args()
    jobs = {3: ("fig3_controlled", build_fig3_controlled),
            4: ("fig4_structure", build_fig4_structure),
            7: ("fig7_conditions", build_fig7_conditions)}
    OUT_FIGURES.mkdir(parents=True, exist_ok=True)
    for i in args.ids or jobs:
        if i not in jobs:
            parser.error("Choose 3, 4 or 7")
        stem, builder = jobs[i]
        fig, _ = builder()
        fig.canvas.draw()
        fig.savefig(OUT_FIGURES / (stem + ".pdf"), metadata={"CreationDate": None, "Title": stem})
        if args.all_formats:
            fig.savefig(OUT_FIGURES / (stem + ".svg"), metadata={"Date": None})
            fig.savefig(OUT_FIGURES / (stem + ".png"), dpi=600)
            fig.savefig(OUT_FIGURES / (stem + ".tiff"), dpi=600, pil_kwargs={"compression": "tiff_lzw"})
        plt.close(fig)
        print("Rendered", stem)

if __name__ == "__main__":
    main()
