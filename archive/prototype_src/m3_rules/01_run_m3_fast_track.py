"""Module 3 Fast Track (v001): NIOSH WBGT Rest Minutes vs California Current Rules (2022).

Purpose:
    Computes 2022 shift-hour (07:00-15:00 PDT, covering 06:00-15:00) NIOSH 1-hour TWA rest minutes
    (300 W moderate picking = headline; 415 W heavy & RAL = upper end of range; M_rest = 115 W) and
    compares them against California current-rules rest (IWC Order 14 20 min/day + Cal/OSHA §3395(e)
    net additional rest) across all 11 strawberry-bearing ERA5-Land cells (6,227.29 ha from DWR 2022
    MAIN_CROP == T20, M1 v005; cells 10 & 11 with 0 ha excluded and listed).

    Evaluates both M2 v003 estimates strictly paired (never mixed):
      - station_referenced: wbgt_rural_corrected_degC + temperature_2m_corrected_degC (primary)
      - grid:               wbgt_rural_uncorrected_degC + temperature_2m_degC
    Reports [min, max] ranges across the two estimates (never calling grid an upper bound), runs
    the single cell_07 (Marina) coastal-offset sensitivity, generates 2 publication figures, and
    outputs presentation headline tables to outputs/m3_rules/v001/.

Inputs (read-only):
    - config.yaml
    - outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv
    - outputs/m1_fields/v005/m1_fields_dwr_main_2022.geoparquet
    - outputs/m2_wbgt/v003/weather_wbgt_2022.parquet
    - outputs/m2_wbgt/v003/month_hour_offsets_2022.csv
    - outputs/m2_wbgt/v002/cimis_station_metadata_2022.csv

Outputs (outputs/m3_rules/v001/):
    - cell_summary_m3_2022.csv
    - band_summary_m3_2022.csv
    - presentation_headline_table_2022.csv
    - cell07_marina_sensitivity_2022.csv
    - fig1_rel415_exceedance_map.png
    - fig2_rest_by_band_grouped_bars.png

How to run:
    .venv\\Scripts\\python src/m3_rules/01_run_m3_fast_track.py

TDD Section:
    Implements §5.1 (NIOSH TWA rest minutes & Cal/OSHA §3395/IWC Order 14 gap) and §7.3 (outputs).
"""

import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import geopandas as gpd
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import load_config
from src.common.zones import ZONE_LABELS, ZONE_ORDER
from src.m2_wbgt.run_wbgt_v001 import get_niosh_thresholds
from src.m3_rules.rest_minutes import (
    compute_daily_calosha_rest,
    compute_daily_gaps,
    compute_wbgt_rest_minutes,
)


# ===== SECTION 1: Weighted Percentile & Daily Aggregation Helpers =====

def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Compute exact weighted quantile q in [0, 1] over 1D arrays (vectorized)."""
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    mask = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not np.any(mask):
        return float("nan")
    v = v[mask]
    w = w[mask]
    order = np.argsort(v)
    v = v[order]
    w = w[order]
    cum_w = np.cumsum(w) / np.sum(w)
    return float(np.interp(q, cum_w, v))


def build_daily_table(
    shift_df: pd.DataFrame,
    wbgt_col: str,
    temp_col: str,
    estimate_name: str,
    cfg: Dict[str, Any],
    thresholds: Dict[str, float],
) -> pd.DataFrame:
    """Compute daily NIOSH WBGT rest, Cal/OSHA §3395 + IWC Order 14 rest, and daily gaps.

    Strictly pairs WBGT and air temperature from the SAME estimate (never mixes).

    Args:
        shift_df (pd.DataFrame): Shift-hour (07-15 PDT) dataframe with cell_id, date_pdt, zone,
            strawberry_ha, wbgt_col, temp_col.
        wbgt_col (str): WBGT column name [deg C].
        temp_col (str): Air temperature column name [deg C] paired to the same estimate.
        estimate_name (str): 'station_referenced' or 'grid'.
        cfg (Dict[str, Any]): Loaded config.yaml dictionary.
        thresholds (Dict[str, float]): Asserted NIOSH REL/RAL thresholds [deg C].

    Returns:
        pd.DataFrame: Daily table (n_cells x 184 days) with all 4 limits and headline/secondary gaps.
    """
    # Guardrail assertion: never mix corrected and uncorrected estimates
    if estimate_name == "station_referenced":
        assert "corrected" in wbgt_col and "corrected" in temp_col, "Mixed columns in station_referenced!"
    elif estimate_name == "grid":
        assert "uncorrected" in wbgt_col and "corrected" not in temp_col, "Mixed columns in grid!"

    m3 = cfg["module3_rules"]
    m_mod = float(m3["workloads_W"]["moderate"])  # 300 W
    m_hvy = float(m3["workloads_W"]["heavy"])     # 415 W
    m_rest = float(m3["metabolic_rest_W"])        # 115 W

    iwc_min = float(m3["baseline_rest_iwc_order_14"]["daily_minutes_9h_shift"])  # 20.0
    trig_c = float(m3["baseline_rule_3395"]["trigger_air_temp_C"])               # 35.0
    nom_rate = float(m3["baseline_rule_3395"]["cooldown_minutes"]) / float(m3["baseline_rule_3395"]["every_hours"])  # 5.0
    net_hr8 = float(m3["baseline_rule_3395"]["net_additional_at_hour8_min"])     # 10.0

    df = shift_df.copy()
    wbgt = df[wbgt_col].to_numpy(dtype=float)
    temp = df[temp_col].to_numpy(dtype=float)
    assert np.isfinite(wbgt).all() and np.isfinite(temp).all(), f"NaNs in {estimate_name} inputs!"

    limit_specs = [
        ("rel_300", m_mod, "REL", thresholds["rel_300_C"]),
        ("ral_300", m_mod, "RAL", thresholds["ral_300_C"]),
        ("rel_415", m_hvy, "REL", thresholds["rel_415_C"]),
        ("ral_415", m_hvy, "RAL", thresholds["ral_415_C"]),
    ]

    for key, mw, lt, lim_c in limit_specs:
        df[f"exc_{key}"] = (wbgt >= lim_c).astype(int)
        df[f"rest_{key}"] = compute_wbgt_rest_minutes(wbgt, mw, m_rest, lt)
    df["trig_3395"] = (temp >= trig_c).astype(int)

    # Aggregate over the 9 shift hours per (cell_id, date_pdt)
    agg_dict: Dict[str, Any] = {
        "zone": ("zone", "first"),
        "nearest_place": ("nearest_place", "first"),
        "distance_to_coast_km": ("distance_to_coast_km", "first"),
        "strawberry_ha": ("strawberry_ha", "first"),
        "n_shift_hrs": ("local_hour", "count"),
        "trig_3395_hrs": ("trig_3395", "sum"),
        "max_temp_C": (temp_col, "max"),
        "max_wbgt_C": (wbgt_col, "max"),
    }
    for key, _, _, _ in limit_specs:
        agg_dict[f"exc_hrs_{key}"] = (f"exc_{key}", "sum")
        agg_dict[f"wbgt_rest_{key}"] = (f"rest_{key}", "sum")

    daily = df.groupby(["cell_id", "date_pdt"], as_index=False).agg(**agg_dict)
    assert (daily["n_shift_hrs"] == 9).all(), "Expected exactly 9 shift hours per cell-day!"

    # Daily Cal/OSHA §3395(e) + IWC Order 14 baseline rest
    daily["has_3395_trigger"] = (daily["trig_3395_hrs"] >= 1).astype(int)
    daily["calosha_nominal_min"] = daily["trig_3395_hrs"].astype(float) * nom_rate
    daily["calosha_net_min"] = np.where(daily["trig_3395_hrs"] >= 1, net_hr8, 0.0)
    daily["current_rules_min"] = iwc_min + daily["calosha_net_min"]

    for key, _, _, _ in limit_specs:
        daily[f"has_exc_{key}"] = (daily[f"exc_hrs_{key}"] >= 1).astype(int)
        h_gap, nom_gap, net_gap = compute_daily_gaps(
            daily[f"wbgt_rest_{key}"].to_numpy(),
            daily["current_rules_min"].to_numpy(),
            daily["calosha_nominal_min"].to_numpy(),
            daily["calosha_net_min"].to_numpy(),
        )
        daily[f"headline_gap_{key}"] = h_gap
        daily[f"gap_vs_nominal_{key}"] = nom_gap
        daily[f"gap_vs_net_{key}"] = net_gap

    daily["estimate"] = estimate_name
    return daily


# ===== SECTION 2: Per-Cell & Strawberry-Ha-Weighted Band Summaries =====

LIMIT_KEYS: List[Tuple[str, str]] = [
    ("rel_300", "REL 300 W (28.2 °C, Headline)"),
    ("ral_300", "RAL 300 W (25.0 °C)"),
    ("rel_415", "REL 415 W (26.6 °C)"),
    ("ral_415", "RAL 415 W (23.0 °C)"),
]


def summarize_group(daily_sub: pd.DataFrame, group_id: str, group_label: str, estimate_name: str) -> List[Dict[str, Any]]:
    """Compute strawberry-ha-weighted metrics for a cell, band, or full study area."""
    cell_weights = daily_sub[["cell_id", "strawberry_ha"]].drop_duplicates()
    total_ha = float(cell_weights["strawberry_ha"].sum())
    n_cells = len(cell_weights)

    # Cell-level seasonal totals for ha-weighted season hours & days
    cell_season = daily_sub.groupby("cell_id", as_index=False).agg(
        strawberry_ha=("strawberry_ha", "first"),
        trig_3395_days=("has_3395_trigger", "sum"),
        trig_3395_hrs=("trig_3395_hrs", "sum"),
        current_rules_mean_min=("current_rules_min", "mean"),
        **{f"exc_hrs_{k}": (f"exc_hrs_{k}", "sum") for k, _ in LIMIT_KEYS},
        **{f"exc_days_{k}": (f"has_exc_{k}", "sum") for k, _ in LIMIT_KEYS},
    )
    cw = cell_season["strawberry_ha"].to_numpy(dtype=float)
    w_day = daily_sub["strawberry_ha"].to_numpy(dtype=float)

    rows: List[Dict[str, Any]] = []
    for k, klabel in LIMIT_KEYS:
        season_exc_hrs = float(np.sum(cell_season[f"exc_hrs_{k}"].to_numpy() * cw) / total_ha)
        season_exc_days = float(np.sum(cell_season[f"exc_days_{k}"].to_numpy() * cw) / total_ha)
        season_3395_days = float(np.sum(cell_season["trig_3395_days"].to_numpy() * cw) / total_ha)

        h_arr = daily_sub[f"headline_gap_{k}"].to_numpy(dtype=float)
        wbgt_arr = daily_sub[f"wbgt_rest_{k}"].to_numpy(dtype=float)
        curr_arr = daily_sub["current_rules_min"].to_numpy(dtype=float)
        nom_arr = daily_sub[f"gap_vs_nominal_{k}"].to_numpy(dtype=float)
        net_arr = daily_sub[f"gap_vs_net_{k}"].to_numpy(dtype=float)

        # Season-day metrics (all 184 days x N_cells, weighted by cell strawberry_ha)
        season_mean_wbgt_rest = float(np.sum(wbgt_arr * w_day) / np.sum(w_day))
        season_mean_curr_rest = float(np.sum(curr_arr * w_day) / np.sum(w_day))
        season_mean_hgap = float(np.sum(h_arr * w_day) / np.sum(w_day))
        season_p90_hgap = weighted_quantile(h_arr, w_day, 0.90)
        season_mean_nom_gap = float(np.sum(nom_arr * w_day) / np.sum(w_day))
        season_mean_net_gap = float(np.sum(net_arr * w_day) / np.sum(w_day))

        # Max day (exact cell_id and date)
        max_idx = int(np.argmax(h_arr))
        max_row = daily_sub.iloc[max_idx]
        max_gap_val = float(max_row[f"headline_gap_{k}"])
        max_gap_cell = str(max_row["cell_id"])
        max_gap_date = str(max_row["date_pdt"])
        max_wbgt_rest = float(max_row[f"wbgt_rest_{k}"])

        # Exceedance-day means (days with >= 1 exceedance hour for this specific limit, ha-weighted)
        exc_mask = daily_sub[f"has_exc_{k}"].to_numpy() == 1
        if np.any(exc_mask):
            w_exc = w_day[exc_mask]
            exc_mean_wbgt_rest = float(np.sum(wbgt_arr[exc_mask] * w_exc) / np.sum(w_exc))
            exc_mean_curr_rest = float(np.sum(curr_arr[exc_mask] * w_exc) / np.sum(w_exc))
            exc_mean_hgap = float(np.sum(h_arr[exc_mask] * w_exc) / np.sum(w_exc))
            exc_mean_nom_gap = float(np.sum(nom_arr[exc_mask] * w_exc) / np.sum(w_exc))
            exc_mean_net_gap = float(np.sum(net_arr[exc_mask] * w_exc) / np.sum(w_exc))
            n_exc_cell_days = int(np.sum(exc_mask))
        else:
            exc_mean_wbgt_rest = 0.0
            exc_mean_curr_rest = 20.0
            exc_mean_hgap = 0.0
            exc_mean_nom_gap = 0.0
            exc_mean_net_gap = 0.0
            n_exc_cell_days = 0

        rows.append(
            {
                "estimate": estimate_name,
                "group_id": group_id,
                "group_label": group_label,
                "n_cells": n_cells,
                "strawberry_ha": round(total_ha, 2),
                "limit_key": k,
                "limit_label": klabel,
                "season_exc_hrs": round(season_exc_hrs, 1),
                "season_exc_days": round(season_exc_days, 1),
                "season_3395_trigger_days": round(season_3395_days, 1),
                "season_mean_wbgt_rest_min": round(season_mean_wbgt_rest, 2),
                "season_mean_current_rules_min": round(season_mean_curr_rest, 2),
                "season_mean_headline_gap_min": round(season_mean_hgap, 2),
                "season_p90_headline_gap_min": round(season_p90_hgap, 2),
                "max_day_headline_gap_min": round(max_gap_val, 1),
                "max_day_wbgt_rest_min": round(max_wbgt_rest, 1),
                "max_day_cell": max_gap_cell,
                "max_day_date": max_gap_date,
                "exceed_day_n_cell_days": n_exc_cell_days,
                "exceed_day_mean_wbgt_rest_min": round(exc_mean_wbgt_rest, 1),
                "exceed_day_mean_current_rules_min": round(exc_mean_curr_rest, 1),
                "exceed_day_mean_headline_gap_min": round(exc_mean_hgap, 1),
                "season_mean_gap_vs_3395_nominal_min": round(season_mean_nom_gap, 2),
                "season_mean_gap_vs_3395_net_min": round(season_mean_net_gap, 2),
                "exceed_day_mean_gap_vs_3395_nominal_min": round(exc_mean_nom_gap, 1),
                "exceed_day_mean_gap_vs_3395_net_min": round(exc_mean_net_gap, 1),
            }
        )
    return rows


# ===== SECTION 3: Cell_07 (Marina) Coastal-Offset Sensitivity =====

def run_cell07_sensitivity(
    era5_shift_all: pd.DataFrame,
    cell_ha_df: pd.DataFrame,
    offsets_df: pd.DataFrame,
    cimis_meta: pd.DataFrame,
    cfg: Dict[str, Any],
    thresholds: Dict[str, float],
) -> pd.DataFrame:
    """Compare cell_07 (Marina) corrected with default 116 vs nearest coastal station (209/129)."""
    crs = cfg["project"]["crs_analysis"]
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    c07 = era5_shift_all[era5_shift_all["cell_id"] == "cell_07"].copy()
    c07_lon = float(c07["longitude"].iloc[0])
    c07_lat = float(c07["latitude"].iloc[0])
    cx, cy = to_3310.transform(c07_lon, c07_lat)

    coastal_stns = cimis_meta[cimis_meta["station_id"].isin([209, 129])].copy()
    sx, sy = to_3310.transform(coastal_stns["longitude"].to_numpy(), coastal_stns["latitude"].to_numpy())
    coastal_stns["dist_to_cell07_km"] = np.hypot(sx - cx, sy - cy) / 1000.0
    coastal_stns = coastal_stns.sort_values("dist_to_cell07_km").reset_index(drop=True)
    nearest_coast = coastal_stns.iloc[0]
    donor_id = int(nearest_coast["station_id"])
    donor_name = str(nearest_coast["config_name"])
    donor_dist = round(float(nearest_coast["dist_to_cell07_km"]), 2)

    print("\n--- ITEM 6: CELL_07 (MARINA) COASTAL-OFFSET SENSITIVITY ---")
    for _, r in coastal_stns.iterrows():
        print(f"  Distance cell_07 (Marina) -> Station {int(r['station_id'])} ({r['config_name']}): {r['dist_to_cell07_km']:.2f} km")
    print(f"  Selected nearest coastal donor: Station {donor_id} ({donor_name}, {donor_dist:.2f} km) vs default Station 116 (Salinas North, 9.11 km)")

    # Attach coastal donor offsets onto cell_07
    donor_off = offsets_df[offsets_df["station_id"] == donor_id][["month", "local_hour", "wbgt_offset_C", "temp_offset_C"]].rename(
        columns={"wbgt_offset_C": "coast_wbgt_off", "temp_offset_C": "coast_temp_off"}
    )
    c07 = c07.merge(donor_off, on=["month", "local_hour"], how="left")
    c07["wbgt_coastal_corrected_degC"] = c07["wbgt_rural_uncorrected_degC"] - c07["coast_wbgt_off"]
    c07["temp_coastal_corrected_degC"] = c07["temperature_2m_degC"] - c07["coast_temp_off"]

    c07_ha = float(cell_ha_df.loc[cell_ha_df["cell_id"] == "cell_07", "strawberry_ha"].iloc[0])
    c07["strawberry_ha"] = c07_ha

    # Evaluate both ways strictly paired
    d_default = build_daily_table(c07, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, thresholds)
    # Use helper with coastal-corrected columns
    c07_alt = c07.copy()
    c07_alt["wbgt_rural_corrected_degC"] = c07_alt["wbgt_coastal_corrected_degC"]
    c07_alt["temperature_2m_corrected_degC"] = c07_alt["temp_coastal_corrected_degC"]
    d_coastal = build_daily_table(c07_alt, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, thresholds)

    out_rows: List[Dict[str, Any]] = []
    for scenario, ddf in [
        ("default_stn116_SalinasNorth (9.11 km)", d_default),
        (f"sensitivity_stn{donor_id}_{donor_name.replace(' ', '')} ({donor_dist:.2f} km)", d_coastal),
    ]:
        for k in ("rel_415", "ral_415"):
            exc_mask = ddf[f"has_exc_{k}"] == 1
            out_rows.append(
                {
                    "cell_id": "cell_07",
                    "strawberry_ha": round(c07_ha, 2),
                    "scenario": scenario,
                    "limit_key": k,
                    "season_exc_hrs": int(ddf[f"exc_hrs_{k}"].sum()),
                    "season_exc_days": int(ddf[f"has_exc_{k}"].sum()),
                    "season_3395_days": int(ddf["has_3395_trigger"].sum()),
                    "season_mean_headline_gap_min": round(float(ddf[f"headline_gap_{k}"].mean()), 2),
                    "season_p90_headline_gap_min": round(float(np.percentile(ddf[f"headline_gap_{k}"], 90)), 2),
                    "exceed_day_mean_headline_gap_min": round(float(ddf.loc[exc_mask, f"headline_gap_{k}"].mean()), 1) if exc_mask.any() else 0.0,
                    "season_mean_gap_vs_nominal_min": round(float(ddf[f"gap_vs_nominal_{k}"].mean()), 2),
                    "season_mean_gap_vs_net_min": round(float(ddf[f"gap_vs_net_{k}"].mean()), 2),
                }
            )
    return pd.DataFrame(out_rows)


# ===== SECTION 4: Two Publication-Quality Figures =====

def render_fig1_rel415_map(
    cell_summary_df: pd.DataFrame,
    all_cells_meta: pd.DataFrame,
    dwr_gdf: gpd.GeoDataFrame,
    cfg: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 2-panel EPSG:3310 map (Station-Referenced | Grid) of REL 415 W hours with DWR fields."""
    crs = cfg["project"]["crs_analysis"]
    dwr_3310 = dwr_gdf.to_crs(crs)

    # Build 0.1 deg x 0.1 deg ERA5-Land cell polygons in WGS84 and project to EPSG:3310
    cell_geoms = []
    for _, r in all_cells_meta.iterrows():
        lon, lat = float(r["longitude"]), float(r["latitude"])
        cell_geoms.append(box(lon - 0.05, lat - 0.05, lon + 0.05, lat + 0.05))
    cells_gdf = gpd.GeoDataFrame(all_cells_meta.copy(), geometry=cell_geoms, crs="EPSG:4326").to_crs(crs)

    # Extract REL 415 W hours for both estimates on the 11 strawberry cells
    rel415 = cell_summary_df[cell_summary_df["limit_key"] == "rel_415"]
    sr_map = rel415[rel415["estimate"] == "station_referenced"].set_index("group_id")["season_exc_hrs"].to_dict()
    gr_map = rel415[rel415["estimate"] == "grid"].set_index("group_id")["season_exc_hrs"].to_dict()

    cells_gdf["rel415_sr"] = cells_gdf["cell_id"].map(sr_map)
    cells_gdf["rel415_grid"] = cells_gdf["cell_id"].map(gr_map)
    cells_gdf["has_strawberries"] = cells_gdf["strawberry_ha"] > 0

    vmax = float(max(cells_gdf["rel415_sr"].max(), cells_gdf["rel415_grid"].max()))
    norm = mcolors.Normalize(vmin=0.0, vmax=vmax)
    cmap = plt.get_cmap("YlOrRd")

    bounds = cells_gdf.total_bounds  # [xmin, ymin, xmax, ymax]
    xmin, ymin, xmax, ymax = bounds[0] - 2500, bounds[1] - 2500, bounds[2] + 2500, bounds[3] + 2500

    fig, axes = plt.subplots(1, 2, figsize=(13.6, 8.2), sharex=True, sharey=True, dpi=200)
    panel_specs = [
        ("rel415_sr", "Station-Referenced Estimate (Primary)\n(M2 v003 rural corrected to CIMIS grass)"),
        ("rel415_grid", "Grid Estimate\n(M2 v003 rural uncorrected ERA5-Land)"),
    ]

    for idx, (ax, (col, title)) in enumerate(zip(axes, panel_specs)):
        ax.set_facecolor("#e3eff7")

        # Draw strawberry-bearing cells with shared color scale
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
        # Draw cells 10 and 11 grey with hatching and explicit "no strawberries" label
        inactive_g.plot(
            ax=ax,
            facecolor="#cccccc",
            edgecolor="#555555",
            linewidth=0.9,
            hatch="///",
            zorder=2,
        )

        # Overlay approved DWR 2022 MAIN_CROP == T20 strawberry fields
        dwr_3310.plot(ax=ax, facecolor="#1b7837", edgecolor="#0d4a1e", linewidth=0.2, alpha=0.58, zorder=3)

        # Label each cell cleanly at its centroid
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
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9.2, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.45)

        if idx == 0:
            ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9.2, fontweight="bold")
            # 10 km scale bar in lower-left corner
            sb_x = xmin + 2000
            sb_y = ymin + 2500
            ax.add_patch(mpatches.Rectangle((sb_x, sb_y), 5000, 900, facecolor="#111111", edgecolor="#111111", zorder=8))
            ax.add_patch(mpatches.Rectangle((sb_x + 5000, sb_y), 5000, 900, facecolor="white", edgecolor="#111111", zorder=8))
            ax.text(sb_x, sb_y - 600, "0", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)
            ax.text(sb_x + 5000, sb_y - 600, "5", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)
            ax.text(sb_x + 10000, sb_y - 600, "10 km", ha="center", va="top", fontsize=8.2, fontweight="bold", zorder=8)

            # Legend proxies in upper right of Panel A
            dwr_p = mpatches.Patch(facecolor="#1b7837", edgecolor="#0d4a1e", alpha=0.7, label="DWR 2022 strawberries (MAIN_CROP=T20)")
            ns_p = mpatches.Patch(facecolor="#cccccc", edgecolor="#555555", hatch="///", label="Excluded cells (C10, C11: no strawberries)")
            ax.legend(handles=[dwr_p, ns_p], loc="upper right", fontsize=7.6, framealpha=0.92)
        else:
            # North arrow in upper right of Panel B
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

    # Shared colorbar at bottom
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar_ax = fig.add_axes([0.22, 0.055, 0.56, 0.025])
    cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
    cbar.set_label("2022 Season Shift-Hour (07:00–15:00 PDT) NIOSH REL 415 W Exceedance Hours (WBGT >= 26.6 °C)", fontsize=9.2, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M3 v001: 2022 Season NIOSH Heavy-Work (415 W) REL Exceedance Hours Across Strawberry Cells\n"
        "Shared color scale | DWR 2022 Final MAIN_CROP == T20 fields (1,459 fields, 6,227 ha) overlaid | EPSG:3310",
        fontsize=11.2,
        fontweight="bold",
        y=0.975,
    )
    plt.subplots_adjust(left=0.08, right=0.97, top=0.87, bottom=0.145, wspace=0.08)
    plt.savefig(out_path, dpi=200)
    plt.close()


def render_fig2_grouped_bars(
    band_summary_df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Render grouped bars by band: WBGT-required rest (REL 300 W & 415 W) vs current-rules rest."""
    bands = ["coastal", "mid_valley", "inland"]
    band_xlabels = [
        f"Coastal\n(<10 km)\n2,837 ha",
        f"Mid-Valley\n(10–20 km)\n2,458 ha",
        f"Inland\n(>=20 km)\n932 ha",
    ]
    x = np.arange(len(bands))
    w = 0.25

    fig, axes = plt.subplots(1, 2, figsize=(13.8, 6.2), sharey=True, dpi=200)
    est_specs = [
        ("station_referenced", "Station-Referenced Estimate (Primary)\n(Irrigated-grass CIMIS reference)"),
        ("grid", "Grid Estimate\n(Uncorrected ERA5-Land rural)"),
    ]

    # Compute global ymax across both panels for shared y-scale
    sub_rel = band_summary_df[
        band_summary_df["group_id"].isin(bands) & band_summary_df["limit_key"].isin(["rel_300", "rel_415"])
    ]
    ymax = max(45.0, float(sub_rel[["exceed_day_mean_wbgt_rest_min", "exceed_day_mean_current_rules_min"]].to_numpy().max()) * 1.24)

    for idx, (ax, (est_key, title)) in enumerate(zip(axes, est_specs)):
        edf = band_summary_df[band_summary_df["estimate"] == est_key]

        curr_vals = []
        r300_vals = []
        r415_vals = []
        d300_lbls = []
        d415_lbls = []

        for b in bands:
            row300 = edf[(edf["group_id"] == b) & (edf["limit_key"] == "rel_300")].iloc[0]
            row415 = edf[(edf["group_id"] == b) & (edf["limit_key"] == "rel_415")].iloc[0]
            # Current-rules rest on REL 415 W exceedance days (20 + §3395 net; very close to 20-26 min)
            curr_vals.append(float(row415["exceed_day_mean_current_rules_min"]))
            r300_vals.append(float(row300["exceed_day_mean_wbgt_rest_min"]))
            r415_vals.append(float(row415["exceed_day_mean_wbgt_rest_min"]))
            d300_lbls.append(f"{row300['season_exc_days']:.1f} d")
            d415_lbls.append(f"{row415['season_exc_days']:.1f} d")

        b1 = ax.bar(x - w, curr_vals, width=w, color="#737373", edgecolor="#222222", linewidth=0.7, label="Current CA rules (IWC Order 14 20 min + §3395 net)")
        b2 = ax.bar(x, r300_vals, width=w, color="#2b8cbe", edgecolor="#222222", linewidth=0.7, label="NIOSH REL 300 W (moderate picking — headline)")
        b3 = ax.bar(x + w, r415_vals, width=w, color="#d95f02", edgecolor="#222222", linewidth=0.7, label="NIOSH REL 415 W (heavy picking — upper end)")

        ax.axhline(20.0, color="#444444", linestyle=":", linewidth=1.1, zorder=1, label="IWC Order 14 baseline (20 min/day)")

        for bar, val in zip(b1, curr_vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m", ha="center", va="bottom", fontsize=8.2, fontweight="bold", color="#333333")
        for bar, val, dlbl in zip(b2, r300_vals, d300_lbls):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m\n({dlbl})", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#1a5c80")
        for bar, val, dlbl in zip(b3, r415_vals, d415_lbls):
            ax.text(bar.get_x() + bar.get_width() / 2, val + ymax * 0.015, f"{val:.1f}m\n({dlbl})", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#9c3f00")

        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(band_xlabels, fontsize=9.0, fontweight="bold")
        ax.set_ylim(0, ymax)
        ax.grid(True, axis="y", linestyle=":", alpha=0.55)
        if idx == 0:
            ax.set_ylabel("Mean Rest on REL Exceedance Days (min / worker-day)", fontsize=9.5, fontweight="bold")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.922), ncol=2, fontsize=8.2, framealpha=0.95)
    fig.suptitle(
        "Hidden Heat M3 v001: WBGT-Required Rest (NIOSH REL 300 W & 415 W) vs Current CA Rules on Exceedance Days (2022)\n"
        "Strawberry-ha-weighted means across 07:00–15:00 PDT shift window; (d) = ha-weighted season exceedance days",
        fontsize=10.8,
        fontweight="bold",
        y=0.988,
    )
    plt.tight_layout(rect=[0, 0.01, 1, 0.845])
    plt.savefig(out_path, dpi=200)
    plt.close()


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
    m2_v2_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v002"
    m3_dir = Path(_project_root) / "outputs" / "m3_rules" / "v001"
    m3_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load inputs (read-only)
    cell_ha = pd.read_csv(m1_dir / "strawberry_ha_per_era5_cell.csv")
    era5 = pd.read_parquet(m2_v3_dir / "weather_wbgt_2022.parquet")
    offsets_df = pd.read_csv(m2_v3_dir / "month_hour_offsets_2022.csv")
    cimis_meta = pd.read_csv(m2_v2_dir / "cimis_station_metadata_2022.csv")
    dwr_gdf = gpd.read_parquet(m1_dir / "m1_fields_dwr_main_2022.geoparquet")

    era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
    era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
    era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")
    era5["local_hour"] = era5["time_local"].dt.hour
    era5["month"] = era5["time_local"].dt.month

    # Verify excluded 0-ha cells
    active_ha = cell_ha[cell_ha["strawberry_ha"] > 0].copy()
    excluded_ha = cell_ha[cell_ha["strawberry_ha"] <= 0].copy()
    assert len(active_ha) == 11 and len(excluded_ha) == 2
    assert abs(active_ha["strawberry_ha"].sum() - 6227.29) < 0.05

    print("=== MODULE 3 FAST TRACK (v001): INPUTS & EXCLUDED CELLS ===")
    print(f"Active strawberry-bearing ERA5-Land cells: {len(active_ha)} (total = {active_ha['strawberry_ha'].sum():.2f} ha)")
    for z in ZONE_ORDER:
        z_sub = active_ha[active_ha["zone"] == z]
        print(f"  {ZONE_LABELS[z]}: {len(z_sub)} cells, {z_sub['strawberry_ha'].sum():.2f} ha")
    print("Excluded cells (0.00 strawberry ha):")
    for _, er in excluded_ha.iterrows():
        print(f"  {er['cell_id']} ({er['nearest_place']}, {er['distance_to_coast_km']:.2f} km coast, zone={er['zone']}): {er['strawberry_ha']:.2f} ha")

    # 2. Filter shift hours & join active strawberry cells
    era5_shift_all = era5[era5["local_hour"].isin(shift_hours)].copy()
    shift_active = era5_shift_all.merge(
        active_ha[["cell_id", "strawberry_ha", "field_count"]],
        on="cell_id",
        how="inner",
    )
    assert len(shift_active) == 11 * 184 * 9, f"Expected 18,216 active shift rows, got {len(shift_active)}"

    # 3. Compute daily tables for BOTH estimates (strictly paired)
    daily_sr = build_daily_table(
        shift_active,
        wbgt_col="wbgt_rural_corrected_degC",
        temp_col="temperature_2m_corrected_degC",
        estimate_name="station_referenced",
        cfg=cfg,
        thresholds=thresholds,
    )
    daily_gr = build_daily_table(
        shift_active,
        wbgt_col="wbgt_rural_uncorrected_degC",
        temp_col="temperature_2m_degC",
        estimate_name="grid",
        cfg=cfg,
        thresholds=thresholds,
    )

    # Diagnostic: check if any day had raw WBGT rest < §3395 nominal or < §3395 net on triggered days
    for name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
        neg_nom = int((ddf["gap_vs_nominal_rel_300"] < 0).sum())
        neg_net = int((ddf["gap_vs_net_rel_300"] < 0).sum())
        print(f"Check ({name}) REL 300 W days with wbgt_rest < §3395 nominal: {neg_nom} | < §3395 net: {neg_net}")

    # 4. Aggregate per cell and per band (strawberry-ha-weighted)
    cell_rows: List[Dict[str, Any]] = []
    band_rows: List[Dict[str, Any]] = []

    for est_name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
        for _, cr in active_ha.sort_values(["distance_to_coast_km", "cell_id"]).iterrows():
            cid = cr["cell_id"]
            sub = ddf[ddf["cell_id"] == cid]
            cell_rows.extend(summarize_group(sub, cid, f"{cid} ({cr['nearest_place']})", est_name))

        for z in ZONE_ORDER:
            sub = ddf[ddf["zone"] == z]
            band_rows.extend(summarize_group(sub, z, ZONE_LABELS[z], est_name))

        band_rows.extend(summarize_group(ddf, "all_study_area", "All Study Area (11 cells)", est_name))

    cell_summary = pd.DataFrame(cell_rows)
    band_summary = pd.DataFrame(band_rows)

    cell_summary.to_csv(m3_dir / "cell_summary_m3_2022.csv", index=False)
    band_summary.to_csv(m3_dir / "band_summary_m3_2022.csv", index=False)

    print("\n=== BAND SUMMARY (STRAWBERRY-HA-WEIGHTED, ALL 4 LIMITS, BOTH ESTIMATES) ===")
    b_disp = [
        "estimate",
        "group_id",
        "strawberry_ha",
        "limit_key",
        "season_exc_hrs",
        "season_exc_days",
        "season_3395_trigger_days",
        "season_mean_headline_gap_min",
        "season_p90_headline_gap_min",
        "exceed_day_mean_headline_gap_min",
        "max_day_headline_gap_min",
        "max_day_cell",
        "max_day_date",
    ]
    print(band_summary[b_disp].to_string(index=False))

    print("\n=== PER-CELL SUMMARY — HEADLINE REL 300 W & UPPER-END REL 415 W ===")
    c_disp = [
        "estimate",
        "group_id",
        "strawberry_ha",
        "limit_key",
        "season_exc_hrs",
        "season_exc_days",
        "season_3395_trigger_days",
        "season_mean_headline_gap_min",
        "season_p90_headline_gap_min",
        "exceed_day_mean_headline_gap_min",
        "max_day_headline_gap_min",
        "max_day_date",
    ]
    print(cell_summary[cell_summary["limit_key"].isin(["rel_300", "rel_415"])][c_disp].to_string(index=False))

    # 5. Presentation Headline Table ([min, max] ranges across station-referenced & grid)
    pres_rows: List[Dict[str, Any]] = []
    for gid, glabel in [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", "Study Area Total (11 cells)"),
    ]:
        for k, klabel in LIMIT_KEYS:
            sr = band_summary[(band_summary["estimate"] == "station_referenced") & (band_summary["group_id"] == gid) & (band_summary["limit_key"] == k)].iloc[0]
            gr = band_summary[(band_summary["estimate"] == "grid") & (band_summary["group_id"] == gid) & (band_summary["limit_key"] == k)].iloc[0]

            def rng(a: float, b: float, fmt: str = ".1f") -> str:
                lo, hi = min(a, b), max(a, b)
                return f"[{lo:{fmt}}, {hi:{fmt}}]"

            pres_rows.append(
                {
                    "band": glabel,
                    "strawberry_ha": sr["strawberry_ha"],
                    "limit": k,
                    "exc_hrs_sr": sr["season_exc_hrs"],
                    "exc_hrs_grid": gr["season_exc_hrs"],
                    "exc_hrs_range": rng(sr["season_exc_hrs"], gr["season_exc_hrs"], ".1f"),
                    "exc_days_range": rng(sr["season_exc_days"], gr["season_exc_days"], ".1f"),
                    "calosha_3395_days_range": rng(sr["season_3395_trigger_days"], gr["season_3395_trigger_days"], ".1f"),
                    "season_mean_gap_range_min": rng(sr["season_mean_headline_gap_min"], gr["season_mean_headline_gap_min"], ".2f"),
                    "season_p90_gap_range_min": rng(sr["season_p90_headline_gap_min"], gr["season_p90_headline_gap_min"], ".2f"),
                    "exceed_day_mean_gap_range_min": rng(sr["exceed_day_mean_headline_gap_min"], gr["exceed_day_mean_headline_gap_min"], ".1f"),
                    "max_day_sr": f"{sr['max_day_headline_gap_min']:.1f}m ({sr['max_day_cell']} {sr['max_day_date']})",
                    "max_day_grid": f"{gr['max_day_headline_gap_min']:.1f}m ({gr['max_day_cell']} {gr['max_day_date']})",
                }
            )
    pres_df = pd.DataFrame(pres_rows)
    pres_df.to_csv(m3_dir / "presentation_headline_table_2022.csv", index=False)
    print("\n=== PRESENTATION HEADLINE TABLE ([min, max] RANGE OF STATION-REFERENCED & GRID) ===")
    print(pres_df.to_string(index=False))

    # 6. Single Sensitivity: cell_07 (Marina) with nearest coastal station offsets
    sens_df = run_cell07_sensitivity(era5_shift_all, cell_ha, offsets_df, cimis_meta, cfg, thresholds)
    sens_df.to_csv(m3_dir / "cell07_marina_sensitivity_2022.csv", index=False)
    print(sens_df.to_string(index=False))

    # 7. Render both figures
    # Build metadata for all 13 cells (with coordinates + strawberry_ha) for Figure 1 map
    cell_coords = era5[["cell_id", "longitude", "latitude"]].drop_duplicates()
    all_cells_meta = cell_ha.merge(cell_coords, on="cell_id", how="left")

    render_fig1_rel415_map(cell_summary, all_cells_meta, dwr_gdf, cfg, m3_dir / "fig1_rel415_exceedance_map.png")
    render_fig2_grouped_bars(band_summary, m3_dir / "fig2_rest_by_band_grouped_bars.png")

    print(f"\nSaved all M3 v001 outputs (4 CSVs, 2 PNGs) -> {m3_dir}")
    print(f"M3 fast-track pipeline completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
