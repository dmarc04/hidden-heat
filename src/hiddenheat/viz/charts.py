"""M2 validation and M3 rest-gap charts for Hidden Heat."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from hiddenheat.correct.validate import calc_stats


def render_m2_before_after(
    shift_paired: pd.DataFrame,
    rel_c: float,
    ral_c: float,
    out_path: Path,
    version_tag: str = "M2 v004 (Native Grid)",
) -> None:
    """Render 3-panel pooled shift-hour WBGT scatter: Uncorrected vs In-Sample vs LOSO Corrected."""
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 6.1), sharex=True, sharey=True, dpi=200)
    panels = [
        ("wbgt_rural_uncorrected_degC", "Before: Rural Uncorrected\n(Grid Estimate)", "#d95f02"),
        ("wbgt_insample_corrected_degC", "After: Rural Corrected (In-Sample)\n(Station-Referenced Primary)", "#1b9e77"),
        ("wbgt_loso_corrected_degC", "After: Rural Corrected (LOSO)\n(Nearest OTHER Station)", "#2b8cbe"),
    ]
    is_hw = shift_paired["is_heatwave"].to_numpy()
    obs = shift_paired["wbgt_station_C"].to_numpy()

    for ax, (col, title, color) in zip(axes, panels):
        grid = shift_paired[col].to_numpy()
        valid = np.isfinite(grid) & np.isfinite(obs)
        normal = valid & (~is_hw)
        hw = valid & is_hw

        ax.scatter(obs[normal], grid[normal], s=8, alpha=0.28, color=color, edgecolors="none", label="Regular shift hrs (06:00–15:00 PDT, hr-ending 07–15)")
        ax.scatter(obs[hw], grid[hw], s=18, alpha=0.85, color="#b30000", marker="^", edgecolors="white", linewidths=0.25, label="Sep 4–9 heat wave")
        ax.plot([5, 33], [5, 33], color="#222222", linewidth=1.2, label="1:1 line")
        ax.axvline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1)
        ax.axhline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1, label=f"Heavy RAL ({ral_c:.1f} °C)")
        ax.axvline(rel_c, color="#99000d", linestyle="--", linewidth=1.1)
        ax.axhline(rel_c, color="#99000d", linestyle="--", linewidth=1.1, label=f"Heavy REL ({rel_c:.1f} °C)")

        n, b, rmse, r = calc_stats(grid, obs)
        _, b_hw, _, _ = calc_stats(grid[hw], obs[hw])
        ax.text(
            0.03, 0.97,
            f"All shift n = {n:,}\nBias = {b:+.2f} °C | RMSE = {rmse:.2f} °C\nr = {r:.3f}\nSep 4–9 HW bias = {b_hw:+.2f} °C",
            transform=ax.transAxes, va="top", ha="left", fontsize=8.3,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", alpha=0.92, edgecolor="#cccccc"),
        )
        ax.set_title(title, fontsize=9.8, fontweight="bold")
        ax.set_xlim(5, 33)
        ax.set_ylim(5, 33)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.set_xlabel("CIMIS Station Liljegren WBGT (°C, 2 m wind)", fontsize=9.2, fontweight="bold")

    axes[0].set_ylabel("ERA5-Land Grid Liljegren WBGT (°C)", fontsize=9.2, fontweight="bold")
    axes[0].legend(loc="lower right", fontsize=7.6, framealpha=0.92)
    fig.suptitle(
        f"Hidden Heat {version_tag}: Pooled Grid vs CIMIS Station WBGT Before & After Month × Hour Correction\n"
        "Shift 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00), May 1–Oct 31, 2022 (4 active stations)",
        fontsize=10.8, fontweight="bold", y=0.985,
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.90])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=200, bbox_inches="tight", pad_inches=0.18)
    plt.close()


def render_m3_common_days_bars(
    daily_sr: pd.DataFrame,
    daily_gr: pd.DataFrame,
    out_path: Path,
    version_tag: str = "M3 v002 (Native Grid)",
) -> pd.DataFrame:
    """Render grouped bars conditioned on the SAME REL 415 W exceedance day set per band."""
    bands = ["coastal", "mid_valley", "inland"]
    band_short = {"coastal": "Coastal\n(<10 km)", "mid_valley": "Mid-Valley\n(10–20 km)", "inland": "Inland\n(>=20 km)"}

    rows = []
    for est_name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
        for b in bands:
            sub = ddf[ddf["zone"] == b]
            c_tbl = sub.groupby("cell_id", as_index=False).agg(strawberry_ha=("strawberry_ha", "first"), exc415_days=("has_exc_rel_415", "sum"))
            cw = c_tbl["strawberry_ha"].to_numpy(dtype=float)
            tot_ha = float(np.sum(cw))
            ha_days = float(np.sum(c_tbl["exc415_days"].to_numpy() * cw) / tot_ha)
            m = sub["has_exc_rel_415"].to_numpy() == 1
            if np.any(m):
                w = sub.loc[m, "strawberry_ha"].to_numpy(dtype=float)
                curr = float(np.sum(sub.loc[m, "current_rules_min"].to_numpy() * w) / np.sum(w))
                r300 = float(np.sum(sub.loc[m, "wbgt_rest_rel_300"].to_numpy() * w) / np.sum(w))
                r415 = float(np.sum(sub.loc[m, "wbgt_rest_rel_415"].to_numpy() * w) / np.sum(w))
            else:
                curr, r300, r415 = 20.0, 0.0, 0.0
            rows.append({"estimate": est_name, "band": b, "ha": tot_ha, "ha_days": ha_days, "curr": curr, "r300": r300, "r415": r415})

    df = pd.DataFrame(rows)
    x = np.arange(len(bands))
    w = 0.25
    ymax = max(45.0, float(df[["curr", "r300", "r415"]].to_numpy().max()) * 1.24)
    fig, axes = plt.subplots(1, 2, figsize=(13.8, 6.5), sharey=True, dpi=200)
    panel_specs = [
        ("station_referenced", "Adjusted to ground stations"),
        ("grid", "Raw grid — the warmer of the two estimates"),
    ]
    for idx, (ax, (ek, title)) in enumerate(zip(axes, panel_specs)):
        edf = df[df["estimate"] == ek].set_index("band").loc[bands]
        xlabels = [f"{band_short[b]}\n{edf.loc[b, 'ha']:,.0f} ha\n(n = {edf.loc[b, 'ha_days']:.1f} d)" for b in bands]
        b1 = ax.bar(x - w, edf["curr"], width=w, color="#737373", edgecolor="#222222", lw=0.7, label="Current CA rules (IWC 14 20 m + §3395 net)")
        b2 = ax.bar(x, edf["r300"], width=w, color="#2b8cbe", edgecolor="#222222", lw=0.7, label="NIOSH REL — moderate work (300 W)")
        b3 = ax.bar(x + w, edf["r415"], width=w, color="#d95f02", edgecolor="#222222", lw=0.7, label="NIOSH REL — heavy work (415 W)")
        ax.axhline(20.0, color="#444444", linestyle=":", lw=1.1, zorder=1, label="IWC Order 14 baseline (20 min/day)")
        for bars, col in [(b1, "#333333"), (b2, "#1a5c80"), (b3, "#9c3f00")]:
            for bar in bars:
                v = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2, v + ymax * 0.015, f"{v:.1f}m", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=col)
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, fontsize=8.8, fontweight="bold")
        ax.set_ylim(0, ymax)
        ax.grid(True, axis="y", linestyle=":", alpha=0.55)
        if idx == 0:
            ax.set_ylabel("Mean Rest on Common Hot Days (min / worker-day)", fontsize=9.5, fontweight="bold")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.922), ncol=2, fontsize=8.4, framealpha=0.95)
    fig.suptitle("Hidden Heat — 2022 Season: WBGT-Required Rest vs. Current California Rules (Common Hot Days)", fontsize=10.8, fontweight="bold", y=0.982)
    fig.text(
        0.5, 0.010,
        f"Pipeline run: {version_tag} · Conditioned on common NIOSH heavy work (415 W) exceedance days per band · Shift 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00), May–Oct 2022.",
        ha="center", va="bottom", fontsize=7.8, color="#444444",
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.845])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=200)
    plt.close()
    return df
