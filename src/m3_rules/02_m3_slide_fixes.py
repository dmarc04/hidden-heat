"""Module 3 v001 Slide Fixes: Common-Day Grouped Bars, Season Total Unmet Rest, REL 300 W Map, Metric Dictionary.

Purpose:
    Adds four non-overwriting slide deliverables to outputs/m3_rules/v001/ without changing any
    calculation or parameter from M3 v001:
    1. fig2b_rest_common_days.png — Grouped bars by band (Station-Referenced | Grid) where ALL
       three bars (Current CA rules, NIOSH REL 300 W, NIOSH REL 415 W) are conditioned on the
       SAME common day set: cell-days with any REL 415 W exceedance (a superset of REL 300 W
       days), printing the strawberry-ha-weighted number of common days once per band.
    2. season_total_unmet_rest_2022.csv — Season total unmet rest per worker (sum of daily
       headline gap over all 184 days, in min/season and hrs/season) for REL 300, REL 415,
       and RAL 415 across both estimates and [min, max] ranges.
    3. metric_dictionary.csv — Exact definitions, day sets, weightings, and source files/columns
       for all M3 v001 metrics.
    4. fig1b_rel300_exceedance_map.png — 2-panel EPSG:3310 map (Station-Referenced | Grid) for
       REL 300 W with its own shared color scale and axes formatted in kilometers (km).

Inputs (read-only; no existing v001 outputs are modified):
    - config.yaml
    - outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv
    - outputs/m1_fields/v005/m1_fields_dwr_main_2022.geoparquet
    - outputs/m2_wbgt/v003/weather_wbgt_2022.parquet
    - outputs/m3_rules/v001/cell_summary_m3_2022.csv

Outputs (outputs/m3_rules/v001/):
    - fig2b_rest_common_days.png
    - fig1b_rel300_exceedance_map.png
    - season_total_unmet_rest_2022.csv
    - metric_dictionary.csv

How to run:
    .venv\\Scripts\\python src/m3_rules/02_m3_slide_fixes.py

TDD Section:
    Implements §7.2 (reconciliation & visualization QA) and §7.3 (presentation figures).
"""

import importlib
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import geopandas as gpd
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from shapely.geometry import box

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import load_config
from src.common.zones import ZONE_LABELS, ZONE_ORDER
from src.m2_wbgt.run_wbgt_v001 import get_niosh_thresholds

build_daily_table = importlib.import_module("src.m3_rules.01_run_m3_fast_track").build_daily_table


# ===== SECTION 1: Common-Day (REL 415 W Superset) Grouped Bar Figure =====

def compute_common_day_stats(
    daily_sr: pd.DataFrame,
    daily_gr: pd.DataFrame,
) -> pd.DataFrame:
    """Compute ha-weighted rest means conditioned on the SAME day set: cell-days with any REL 415 W exceedance."""
    rows: List[Dict[str, Any]] = []
    for est_name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
        for z in ZONE_ORDER:
            sub = ddf[ddf["zone"] == z]
            cell_season = sub.groupby("cell_id", as_index=False).agg(
                strawberry_ha=("strawberry_ha", "first"),
                common_days=("has_exc_rel_415", "sum"),
            )
            cw = cell_season["strawberry_ha"].to_numpy(dtype=float)
            ha_w_common_days = float(np.sum(cell_season["common_days"].to_numpy() * cw) / np.sum(cw))

            # Common day set: cell-days with >= 1 REL 415 W exceedance hour
            common = sub[sub["has_exc_rel_415"] == 1]
            # Confirm REL 415 W exceedance days are a strict superset of REL 300 W exceedance days
            assert int((sub.loc[sub["has_exc_rel_300"] == 1, "has_exc_rel_415"] == 0).sum()) == 0, (
                "Found REL 300 W exceedance day not in REL 415 W exceedance day set!"
            )

            w = common["strawberry_ha"].to_numpy(dtype=float)
            mean_curr = float(np.sum(common["current_rules_min"].to_numpy() * w) / np.sum(w))
            mean_r300 = float(np.sum(common["wbgt_rest_rel_300"].to_numpy() * w) / np.sum(w))
            mean_r415 = float(np.sum(common["wbgt_rest_rel_415"].to_numpy() * w) / np.sum(w))
            assert mean_r415 >= mean_r300 - 1e-12, f"Monotonicity violated on common days: {mean_r415} < {mean_r300}"

            rows.append(
                {
                    "estimate": est_name,
                    "zone": z,
                    "zone_label": ZONE_LABELS[z],
                    "strawberry_ha": round(float(np.sum(cw)), 2),
                    "ha_weighted_common_days": round(ha_w_common_days, 1),
                    "n_common_cell_days": len(common),
                    "mean_current_rules_min": round(mean_curr, 1),
                    "mean_rel_300_rest_min": round(mean_r300, 1),
                    "mean_rel_415_rest_min": round(mean_r415, 1),
                }
            )
    return pd.DataFrame(rows)


def render_fig2b_common_days(common_df: pd.DataFrame, out_path: Path) -> None:
    """Render grouped bars conditioned on the same REL 415 W exceedance day set per band and estimate."""
    bands = ["coastal", "mid_valley", "inland"]
    band_ha = {"coastal": "2,837 ha", "mid_valley": "2,458 ha", "inland": "932 ha"}
    band_short = {"coastal": "Coastal (<10 km)", "mid_valley": "Mid-Valley (10–20 km)", "inland": "Inland (>=20 km)"}
    x = np.arange(len(bands))
    w = 0.25

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 6.2), sharey=True, dpi=200)
    est_specs = [
        ("station_referenced", "Station-Referenced Estimate (Primary)\n(Irrigated-grass CIMIS reference)"),
        ("grid", "Grid Estimate\n(Uncorrected ERA5-Land rural)"),
    ]

    ymax = max(
        60.0,
        float(common_df[["mean_current_rules_min", "mean_rel_300_rest_min", "mean_rel_415_rest_min"]].to_numpy().max()) * 1.22,
    )

    for idx, (ax, (est_key, title)) in enumerate(zip(axes, est_specs)):
        edf = common_df[common_df["estimate"] == est_key].set_index("zone").loc[bands]

        curr_vals = edf["mean_current_rules_min"].to_numpy()
        r300_vals = edf["mean_rel_300_rest_min"].to_numpy()
        r415_vals = edf["mean_rel_415_rest_min"].to_numpy()
        n_days = edf["ha_weighted_common_days"].to_numpy()

        xlabels = [
            f"{band_short[b]}\n{band_ha[b]}\n(n = {nd:.1f} days)"
            for b, nd in zip(bands, n_days)
        ]

        b1 = ax.bar(x - w, curr_vals, width=w, color="#737373", edgecolor="#222222", linewidth=0.7, label="Current CA rules (IWC Order 14 20 min + §3395 net)")
        b2 = ax.bar(x, r300_vals, width=w, color="#2b8cbe", edgecolor="#222222", linewidth=0.7, label="NIOSH REL 300 W (moderate picking — headline)")
        b3 = ax.bar(x + w, r415_vals, width=w, color="#d95f02", edgecolor="#222222", linewidth=0.7, label="NIOSH REL 415 W (heavy picking — upper end)")
        ax.axhline(20.0, color="#444444", linestyle=":", linewidth=1.1, zorder=1, label="IWC Order 14 baseline (20 min/day)")

        for bar, val in zip(b1, curr_vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#333333")
        for bar, val in zip(b2, r300_vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#1a5c80")
        for bar, val in zip(b3, r415_vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#9c3f00")

        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, fontsize=8.8, fontweight="bold")
        ax.set_ylim(0, ymax)
        ax.grid(True, axis="y", linestyle=":", alpha=0.55)
        if idx == 0:
            ax.set_ylabel("Mean Rest on Common Hot Days (min / worker-day)", fontsize=9.5, fontweight="bold")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.922), ncol=2, fontsize=8.2, framealpha=0.95)
    fig.suptitle(
        "Hidden Heat M3 v001: WBGT-Required Rest vs Current CA Rules on a Common Day Set (2022)\n"
        "All three bars averaged over the SAME days per band: cell-days with any REL 415 W exceedance (07:00–15:00 PDT, ha-weighted)",
        fontsize=10.8,
        fontweight="bold",
        y=0.988,
    )
    plt.tight_layout(rect=[0, 0.01, 1, 0.845])
    plt.savefig(out_path, dpi=200)
    plt.close()


# ===== SECTION 2: Season Total Unmet Rest per Worker (184-Day Sum of Headline Gap) =====

def compute_season_total_unmet_rest(
    daily_sr: pd.DataFrame,
    daily_gr: pd.DataFrame,
) -> pd.DataFrame:
    """Compute ha-weighted season total unmet rest per worker (sum of headline gap over 184 days)."""
    limits = [("rel_300", "REL 300 W (Headline)"), ("rel_415", "REL 415 W"), ("ral_415", "RAL 415 W")]
    groups = [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", "Study Area Total (11 cells)"),
    ]

    rows: List[Dict[str, Any]] = []
    for gid, glabel in groups:
        for k, klabel in limits:
            vals: Dict[str, float] = {}
            ha_val = 0.0
            for est_name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
                sub = ddf if gid == "all_study_area" else ddf[ddf["zone"] == gid]
                cell_sum = sub.groupby("cell_id", as_index=False).agg(
                    strawberry_ha=("strawberry_ha", "first"),
                    season_gap_min=(f"headline_gap_{k}", "sum"),
                )
                cw = cell_sum["strawberry_ha"].to_numpy(dtype=float)
                ha_val = float(np.sum(cw))
                vals[est_name] = float(np.sum(cell_sum["season_gap_min"].to_numpy() * cw) / ha_val)

            sr_m, gr_m = vals["station_referenced"], vals["grid"]
            lo_m, hi_m = min(sr_m, gr_m), max(sr_m, gr_m)
            rows.append(
                {
                    "band": glabel,
                    "strawberry_ha": round(ha_val, 2),
                    "limit": klabel,
                    "unmet_rest_sr_min": round(sr_m, 1),
                    "unmet_rest_grid_min": round(gr_m, 1),
                    "unmet_rest_range_min": f"[{lo_m:.1f}, {hi_m:.1f}]",
                    "unmet_rest_sr_hrs": round(sr_m / 60.0, 2),
                    "unmet_rest_grid_hrs": round(gr_m / 60.0, 2),
                    "unmet_rest_range_hrs": f"[{lo_m / 60.0:.2f}, {hi_m / 60.0:.2f}]",
                }
            )
    return pd.DataFrame(rows)


# ===== SECTION 3: REL 300 W 2-Panel Map (Shared Scale, Axes in km) =====

def render_fig1b_rel300_map(
    cell_summary_df: pd.DataFrame,
    all_cells_meta: pd.DataFrame,
    dwr_gdf: gpd.GeoDataFrame,
    cfg: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 2-panel EPSG:3310 map (Station-Referenced | Grid) of REL 300 W hours, axes in km."""
    crs = cfg["project"]["crs_analysis"]
    dwr_3310 = dwr_gdf.to_crs(crs)

    cell_geoms = [
        box(float(r["longitude"]) - 0.05, float(r["latitude"]) - 0.05, float(r["longitude"]) + 0.05, float(r["latitude"]) + 0.05)
        for _, r in all_cells_meta.iterrows()
    ]
    cells_gdf = gpd.GeoDataFrame(all_cells_meta.copy(), geometry=cell_geoms, crs="EPSG:4326").to_crs(crs)

    rel300 = cell_summary_df[cell_summary_df["limit_key"] == "rel_300"]
    sr_map = rel300[rel300["estimate"] == "station_referenced"].set_index("group_id")["season_exc_hrs"].to_dict()
    gr_map = rel300[rel300["estimate"] == "grid"].set_index("group_id")["season_exc_hrs"].to_dict()

    cells_gdf["rel300_sr"] = cells_gdf["cell_id"].map(sr_map)
    cells_gdf["rel300_grid"] = cells_gdf["cell_id"].map(gr_map)
    cells_gdf["has_strawberries"] = cells_gdf["strawberry_ha"] > 0

    vmax = float(max(cells_gdf["rel300_sr"].max(), cells_gdf["rel300_grid"].max()))
    norm = mcolors.Normalize(vmin=0.0, vmax=vmax)
    cmap = plt.get_cmap("YlOrRd")

    bounds = cells_gdf.total_bounds
    xmin, ymin, xmax, ymax = bounds[0] - 2500, bounds[1] - 2500, bounds[2] + 2500, bounds[3] + 2500

    km_fmt = mticker.FuncFormatter(lambda val, pos: f"{val / 1000.0:.0f}")

    fig, axes = plt.subplots(1, 2, figsize=(13.6, 8.2), sharex=True, sharey=True, dpi=200)
    panel_specs = [
        ("rel300_sr", "Station-Referenced Estimate (Primary)\n(M2 v003 rural corrected to CIMIS grass)"),
        ("rel300_grid", "Grid Estimate\n(M2 v003 rural uncorrected ERA5-Land)"),
    ]

    for idx, (ax, (col, title)) in enumerate(zip(axes, panel_specs)):
        ax.set_facecolor("#e3eff7")

        active_g = cells_gdf[cells_gdf["has_strawberries"]]
        inactive_g = cells_gdf[~cells_gdf["has_strawberries"]]

        active_g.plot(
            ax=ax,
            column=col,
            cmap=cmap,
            norm=norm,
            edgecolor="#444444",
            linewidth=0.9,
            alpha=0.88,
            zorder=2,
        )
        inactive_g.plot(
            ax=ax,
            facecolor="#cccccc",
            edgecolor="#555555",
            linewidth=0.9,
            hatch="///",
            zorder=2,
        )
        dwr_3310.plot(ax=ax, facecolor="#1b7837", edgecolor="#0d4a1e", linewidth=0.2, alpha=0.58, zorder=3)

        for _, r in cells_gdf.iterrows():
            c = r.geometry.centroid
            short_id = r["cell_id"].replace("cell_", "C")
            if r["has_strawberries"]:
                hrs = int(round(r[col]))
                ha = int(round(r["strawberry_ha"]))
                txt = f"{short_id}: {hrs} h\n({ha:,} ha)"
                txt_col = "white" if hrs >= vmax * 0.65 else "#111111"
                ax.text(
                    c.x,
                    c.y,
                    txt,
                    ha="center",
                    va="center",
                    fontsize=7.9,
                    fontweight="bold",
                    color=txt_col,
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="#111111" if txt_col == "white" else "white", alpha=0.45 if txt_col == "white" else 0.72, edgecolor="none"),
                    zorder=5,
                )
            else:
                ax.text(
                    c.x,
                    c.y,
                    f"{short_id}\nno\nstrawberries",
                    ha="center",
                    va="center",
                    fontsize=6.8,
                    fontweight="bold",
                    color="#333333",
                    bbox=dict(boxstyle="round,pad=0.16", facecolor="white", alpha=0.84, edgecolor="#777777", linewidth=0.6),
                    zorder=5,
                )

        ax.set_xlim(xmin, xmax)
        ax.set_ylim(ymin, ymax)
        ax.set_xticks([-170000, -160000, -150000, -140000])
        ax.set_yticks([-160000, -150000, -140000, -130000, -120000, -110000])
        ax.xaxis.set_major_formatter(km_fmt)
        ax.yaxis.set_major_formatter(km_fmt)
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel("California Albers Easting (km, EPSG:3310)", fontsize=9.2, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.45)

        if idx == 0:
            ax.set_ylabel("California Albers Northing (km, EPSG:3310)", fontsize=9.2, fontweight="bold")
            sb_x = xmin + 2000
            sb_y = ymin + 2500
            ax.add_patch(mpatches.Rectangle((sb_x, sb_y), 5000, 900, facecolor="#111111", edgecolor="#111111", zorder=8))
            ax.add_patch(mpatches.Rectangle((sb_x + 5000, sb_y), 5000, 900, facecolor="white", edgecolor="#111111", zorder=8))
            ax.text(sb_x, sb_y - 600, "0", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)
            ax.text(sb_x + 5000, sb_y - 600, "5", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)
            ax.text(sb_x + 10000, sb_y - 600, "10 km", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)

            dwr_p = mpatches.Patch(facecolor="#1b7837", edgecolor="#0d4a1e", alpha=0.7, label="DWR 2022 strawberries (MAIN_CROP=T20)")
            ns_p = mpatches.Patch(facecolor="#cccccc", edgecolor="#555555", hatch="///", label="Excluded cells (C10, C11: no strawberries)")
            ax.legend(handles=[dwr_p, ns_p], loc="upper right", fontsize=7.6, framealpha=0.92)
        else:
            na_x = xmax - 3800
            na_y = ymax - 7500
            ax.annotate(
                "N",
                xy=(na_x, na_y + 4200),
                xytext=(na_x, na_y),
                ha="center",
                va="center",
                fontsize=12,
                fontweight="bold",
                arrowprops=dict(facecolor="#111111", width=3.5, headwidth=10, headlength=10),
                zorder=8,
            )

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar_ax = fig.add_axes([0.22, 0.055, 0.56, 0.025])
    cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
    cbar.set_label("2022 Season Shift-Hour (07:00–15:00 PDT) NIOSH REL 300 W Exceedance Hours (WBGT >= 28.2 °C)", fontsize=9.2, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M3 v001: 2022 Season NIOSH Moderate Picking (300 W) REL Exceedance Hours Across Strawberry Cells\n"
        "Shared color scale | DWR 2022 Final MAIN_CROP == T20 fields (1,459 fields, 6,227 ha) overlaid | EPSG:3310 (km)",
        fontsize=11.2,
        fontweight="bold",
        y=0.975,
    )
    plt.subplots_adjust(left=0.08, right=0.97, top=0.87, bottom=0.145, wspace=0.08)
    plt.savefig(out_path, dpi=200)
    plt.close()


# ===== SECTION 4: Metric Dictionary =====

def build_metric_dictionary() -> pd.DataFrame:
    """Build complete metric dictionary for Module 3 v001 outputs."""
    entries = [
        (
            "strawberry_ha",
            "Gross DWR 2022 Final MAIN_CROP == T20 strawberry polygon area (EPSG:3310) assigned to nearest ERA5-Land cell by centroid; cells 10 & 11 (0 ha) excluded.",
            "Static 2022 season (11 active cells = 6,227.29 ha)",
            "Sum of polygon hectares per cell / band",
            "outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv :: strawberry_ha",
        ),
        (
            "season_exc_hrs",
            "Count of shift hours (hour-ending 07:00–15:00 PDT, 9 h/day) with WBGT >= NIOSH threshold (REL 300 W = 28.2 C, RAL 300 W = 25.0 C, REL 415 W = 26.6 C, RAL 415 W = 23.0 C).",
            "All 184 season days (May 1–Oct 31, 2022; 1,656 shift hrs/cell)",
            "Per cell: exact sum; per band/total: strawberry-ha-weighted mean across cells",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_exc_hrs (from M2 v003 wbgt_rural_corrected_degC / wbgt_rural_uncorrected_degC)",
        ),
        (
            "season_exc_days",
            "Count of season days with >= 1 shift hour meeting WBGT >= NIOSH threshold.",
            "All 184 season days (May 1–Oct 31, 2022)",
            "Per cell: exact count; per band/total: strawberry-ha-weighted mean across cells",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_exc_days",
        ),
        (
            "season_3395_trigger_days",
            "Count of season days with >= 1 shift hour meeting paired air temperature >= 35.0 C (95 F). Station-referenced uses temperature_2m_corrected_degC; grid uses temperature_2m_degC.",
            "All 184 season days (May 1–Oct 31, 2022)",
            "Per cell: exact count; per band/total: strawberry-ha-weighted mean across cells",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_3395_trigger_days",
        ),
        (
            "wbgt_rest_min (daily)",
            "Sum over 9 shift hours of 60 * (1 - clip((M_allow - 115) / (M_work - 115), 0, 1)), where M_allow = 10^((56.7 - WBGT)/11.5) [REL] or 10^((59.9 - WBGT)/14.1) [RAL]; no shade credit, single-layer clothing.",
            "9 shift hours (07:00–15:00 PDT) per worker-day",
            "Per band/total: strawberry-ha-weighted mean over target day set",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_mean_wbgt_rest_min, exceed_day_mean_wbgt_rest_min",
        ),
        (
            "current_rules_min (daily)",
            "California baseline paid rest in 9-h shift: IWC Order 14 (20 min/day; 10 min per 4 work h, meal excluded) + Cal/OSHA §3395(e) net additional (10 min at end of hr 8 if any shift hr >= 35.0 C, else 0).",
            "Per worker-day (184 season days)",
            "Per band/total: strawberry-ha-weighted mean over target day set",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_mean_current_rules_min, exceed_day_mean_current_rules_min",
        ),
        (
            "season_mean_headline_gap_min",
            "Mean daily regulatory shortfall: max(0, daily_wbgt_rest_min - daily_current_rules_min).",
            "All 184 season days (11 x 184 = 2,024 cell-days study-wide)",
            "Strawberry-ha-weighted mean across all cell-days in group",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_mean_headline_gap_min",
        ),
        (
            "season_p90_headline_gap_min",
            "90th percentile of daily headline gap max(0, daily_wbgt_rest_min - daily_current_rules_min).",
            "All 184 season days (11 x 184 = 2,024 cell-days study-wide)",
            "Strawberry-ha-weighted 90th quantile across all cell-days in group",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_p90_headline_gap_min",
        ),
        (
            "exceed_day_mean_headline_gap_min",
            "Mean daily headline gap conditioned on days with >= 1 exceedance hour for that specific limit.",
            "Exceedance cell-days only (limit-specific subset of 184 days)",
            "Strawberry-ha-weighted mean across exceedance cell-days",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: exceed_day_mean_headline_gap_min",
        ),
        (
            "common_day_mean_rest_min (Fig 2b)",
            "Mean daily rest (Current CA rules, REL 300 W, REL 415 W) conditioned on the SAME common day set: cell-days with any REL 415 W exceedance (superset of REL 300 W days).",
            "Common day set = cell-days with >= 1 REL 415 W exceedance hour (per band & estimate)",
            "Strawberry-ha-weighted mean across common cell-days",
            "outputs/m3_rules/v001/fig2b_rest_common_days.png",
        ),
        (
            "season_total_unmet_rest_min",
            "Cumulative unmet rest per worker over the entire May 1–Oct 31 season: sum over 184 days of daily headline gap max(0, wbgt_rest - current_rules) [min/season and hrs/season].",
            "All 184 season days (May 1–Oct 31, 2022)",
            "Per cell: 184-day sum; per band/total: strawberry-ha-weighted mean across cells",
            "outputs/m3_rules/v001/season_total_unmet_rest_2022.csv :: unmet_rest_sr_min, unmet_rest_grid_min",
        ),
        (
            "max_day_headline_gap_min",
            "Single worst worker-day headline gap in the group, reported with exact cell_id and local date (PDT).",
            "All 184 season days x cells in group",
            "Unweighted maximum across cell-days in group",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: max_day_headline_gap_min, max_day_cell, max_day_date",
        ),
        (
            "gap_vs_3395_nominal_min & gap_vs_3395_net_min",
            "Secondary daily gaps excluding IWC Order 14 baseline: daily_wbgt_rest_min - (5 * triggered_hrs) [nominal] and daily_wbgt_rest_min - (10 if triggered else 0) [net].",
            "All 184 season days (and exceedance-day subset)",
            "Strawberry-ha-weighted mean",
            "outputs/m3_rules/v001/band_summary_m3_2022.csv :: season_mean_gap_vs_3395_nominal_min, season_mean_gap_vs_3395_net_min",
        ),
    ]
    return pd.DataFrame(entries, columns=["metric", "exact_definition", "day_set", "weighting", "source_file_and_column"])


# ===== SECTION 5: Main Execution =====

def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()

    tz_local = cfg["project"]["timezone_local"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    thresholds = get_niosh_thresholds(cfg)

    m1_dir = Path(_project_root) / "outputs" / "m1_fields" / "v005"
    m2_v3_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v003"
    m3_dir = Path(_project_root) / "outputs" / "m3_rules" / "v001"

    cell_ha = pd.read_csv(m1_dir / "strawberry_ha_per_era5_cell.csv")
    era5 = pd.read_parquet(m2_v3_dir / "weather_wbgt_2022.parquet")
    dwr_gdf = gpd.read_parquet(m1_dir / "m1_fields_dwr_main_2022.geoparquet")
    cell_summary = pd.read_csv(m3_dir / "cell_summary_m3_2022.csv")

    era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
    era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
    era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")
    era5["local_hour"] = era5["time_local"].dt.hour

    active_ha = cell_ha[cell_ha["strawberry_ha"] > 0].copy()
    shift_active = era5[era5["local_hour"].isin(shift_hours)].merge(
        active_ha[["cell_id", "strawberry_ha", "field_count"]], on="cell_id", how="inner"
    )

    daily_sr = build_daily_table(shift_active, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, thresholds)
    daily_gr = build_daily_table(shift_active, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", cfg, thresholds)

    # 1. Common-day stats & Fig 2b
    common_df = compute_common_day_stats(daily_sr, daily_gr)
    print("=== ITEM 1A: COMMON-DAY REST MEANS (CONDITIONED ON REL 415 W EXCEEDANCE DAYS) ===")
    print(common_df.to_string(index=False))
    render_fig2b_common_days(common_df, m3_dir / "fig2b_rest_common_days.png")

    # 2. Season total unmet rest table
    unmet_df = compute_season_total_unmet_rest(daily_sr, daily_gr)
    unmet_df.to_csv(m3_dir / "season_total_unmet_rest_2022.csv", index=False)
    print("\n=== ITEM 1B: SEASON TOTAL UNMET REST PER WORKER (184-DAY SUM OF HEADLINE GAP) ===")
    print(unmet_df.to_string(index=False))

    # 3. Metric dictionary
    dict_df = build_metric_dictionary()
    dict_df.to_csv(m3_dir / "metric_dictionary.csv", index=False)
    print(f"\nSaved metric_dictionary.csv ({len(dict_df)} rows) -> {m3_dir / 'metric_dictionary.csv'}")

    # 4. Fig 1b REL 300 W map (axes in km)
    cell_coords = era5[["cell_id", "longitude", "latitude"]].drop_duplicates()
    all_cells_meta = cell_ha.merge(cell_coords, on="cell_id", how="left")
    render_fig1b_rel300_map(cell_summary, all_cells_meta, dwr_gdf, cfg, m3_dir / "fig1b_rel300_exceedance_map.png")

    print(f"\nSlide-fix outputs saved cleanly in {time.time() - t0:.1f}s -> {m3_dir}")


if __name__ == "__main__":
    main()
