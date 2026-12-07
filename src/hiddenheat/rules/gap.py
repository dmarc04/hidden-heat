"""Daily rest-gap aggregation, ha-weighted band summaries, and presentation tables.

Moved verbatim from src/m3_rules/01_run_m3_fast_track.py and src/m3_rules/02_m3_slide_fixes.py.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from hiddenheat.rules.calosha import compute_daily_gaps
from hiddenheat.rules.niosh import LIMIT_KEYS, compute_wbgt_rest_minutes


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
    """Compute daily NIOSH WBGT rest, Cal/OSHA §3395 + IWC Order 14 rest, and daily gaps."""
    if estimate_name == "station_referenced":
        assert "corrected" in wbgt_col and "corrected" in temp_col, "Mixed columns in station_referenced!"
    elif estimate_name == "grid":
        assert "uncorrected" in wbgt_col and "corrected" not in temp_col, "Mixed columns in grid!"

    m3 = cfg["module3_rules"]
    m_mod = float(m3["workloads_W"]["moderate"])  # 300 W
    m_hvy = float(m3["workloads_W"]["heavy"])     # 415 W
    m_rest = float(m3["metabolic_rest_W"])        # 115 W

    iwc_min = float(m3["baseline_rest_iwc_order_14"]["daily_minutes_9h_shift"])
    trig_c = float(m3["baseline_rule_3395"]["trigger_air_temp_C"])
    nom_rate = float(m3["baseline_rule_3395"]["cooldown_minutes"]) / float(m3["baseline_rule_3395"]["every_hours"])
    net_hr8 = float(m3["baseline_rule_3395"]["net_additional_at_hour8_min"])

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


def summarize_group(daily_sub: pd.DataFrame, group_id: str, group_label: str, estimate_name: str) -> List[Dict[str, Any]]:
    """Compute strawberry-ha-weighted metrics for a cell, band, or full study area."""
    cell_weights = daily_sub[["cell_id", "strawberry_ha"]].drop_duplicates()
    total_ha = float(cell_weights["strawberry_ha"].sum())
    n_cells = len(cell_weights)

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

        season_mean_wbgt_rest = float(np.sum(wbgt_arr * w_day) / np.sum(w_day))
        season_mean_curr_rest = float(np.sum(curr_arr * w_day) / np.sum(w_day))
        season_mean_hgap = float(np.sum(h_arr * w_day) / np.sum(w_day))
        season_p90_hgap = weighted_quantile(h_arr, w_day, 0.90)
        season_mean_nom_gap = float(np.sum(nom_arr * w_day) / np.sum(w_day))
        season_mean_net_gap = float(np.sum(net_arr * w_day) / np.sum(w_day))

        max_idx = int(np.argmax(h_arr))
        max_row = daily_sub.iloc[max_idx]
        max_gap_val = float(max_row[f"headline_gap_{k}"])
        max_gap_cell = str(max_row["cell_id"])
        max_gap_date = str(max_row["date_pdt"])
        max_wbgt_rest = float(max_row[f"wbgt_rest_{k}"])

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


def build_presentation_headline_table(band_summary: pd.DataFrame, n_active_cells: int) -> pd.DataFrame:
    """Build [min, max] range headline table across station-referenced and grid estimates."""
    pres_rows: List[Dict[str, Any]] = []
    for gid, glabel in [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", f"Study Area Total ({n_active_cells} cells)"),
    ]:
        for k, _ in LIMIT_KEYS:
            sr = band_summary[
                (band_summary["estimate"] == "station_referenced")
                & (band_summary["group_id"] == gid)
                & (band_summary["limit_key"] == k)
            ].iloc[0]
            gr = band_summary[
                (band_summary["estimate"] == "grid")
                & (band_summary["group_id"] == gid)
                & (band_summary["limit_key"] == k)
            ].iloc[0]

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
    return pd.DataFrame(pres_rows)


def compute_season_total_unmet_rest(
    daily_sr: pd.DataFrame,
    daily_gr: pd.DataFrame,
    n_active_cells: int,
) -> pd.DataFrame:
    """Compute ha-weighted season total unmet rest per worker (184-day sum of headline gap)."""
    limits = [("rel_300", "REL 300 W (Headline)"), ("rel_415", "REL 415 W"), ("ral_415", "RAL 415 W")]
    groups = [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", f"Study Area Total ({n_active_cells} cells)"),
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


GRID_ONLY_CAVEAT: str = (
    "Uncorrected (grid-only) — warm end of the range; "
    "in 2022 the uncorrected grid ran +1.76 °C warm vs CIMIS stations"
)


def build_grid_only_headline_table(
    daily_gr: pd.DataFrame,
    band_summary: pd.DataFrame,
    n_active_cells: int,
) -> pd.DataFrame:
    """Build grid-only headline table with exact 2-decimal exceedance hours and explicit warm-bias caveat."""
    rows: List[Dict[str, Any]] = []
    for gid, glabel in [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", f"Study Area Total ({n_active_cells} cells)"),
    ]:
        sub = daily_gr if gid == "all_study_area" else daily_gr[daily_gr["zone"] == gid]
        if sub.empty:
            continue
        cell_tot = sub.groupby("cell_id", as_index=False).agg(
            strawberry_ha=("strawberry_ha", "first"),
            trig_days=("has_3395_trigger", "sum"),
            **{f"exc_hrs_{k}": (f"exc_hrs_{k}", "sum") for k, _ in LIMIT_KEYS},
            **{f"exc_days_{k}": (f"has_exc_{k}", "sum") for k, _ in LIMIT_KEYS},
        )
        cw = cell_tot["strawberry_ha"].to_numpy(dtype=float)
        tot_ha = float(np.sum(cw))
        for k, _ in LIMIT_KEYS:
            gr = band_summary[
                (band_summary["estimate"] == "grid")
                & (band_summary["group_id"] == gid)
                & (band_summary["limit_key"] == k)
            ].iloc[0]
            exc_hrs_exact = float(np.sum(cell_tot[f"exc_hrs_{k}"].to_numpy(float) * cw) / tot_ha)
            exc_days_exact = float(np.sum(cell_tot[f"exc_days_{k}"].to_numpy(float) * cw) / tot_ha)
            trig_days_exact = float(np.sum(cell_tot["trig_days"].to_numpy(float) * cw) / tot_ha)
            rows.append(
                {
                    "estimate_label": GRID_ONLY_CAVEAT,
                    "band": glabel,
                    "strawberry_ha": round(tot_ha, 2),
                    "limit": k,
                    "exc_hrs_grid": round(exc_hrs_exact, 2),
                    "exc_hrs_grid_1dec": float(gr["season_exc_hrs"]),
                    "exc_days_grid": round(exc_days_exact, 2),
                    "calosha_3395_days_grid": round(trig_days_exact, 2),
                    "season_mean_gap_grid_min": float(gr["season_mean_headline_gap_min"]),
                    "season_p90_gap_grid_min": float(gr["season_p90_headline_gap_min"]),
                    "exceed_day_mean_gap_grid_min": float(gr["exceed_day_mean_headline_gap_min"]),
                    "max_day_grid": f"{gr['max_day_headline_gap_min']:.1f}m ({gr['max_day_cell']} {gr['max_day_date']})",
                }
            )
    return pd.DataFrame(rows)


def compute_season_total_unmet_rest_grid_only(
    daily_gr: pd.DataFrame,
    n_active_cells: int,
) -> pd.DataFrame:
    """Compute ha-weighted season total unmet rest per worker for grid-only runs."""
    limits = [("rel_300", "REL 300 W (Headline)"), ("rel_415", "REL 415 W"), ("ral_415", "RAL 415 W")]
    groups = [
        ("coastal", "Coastal (<10 km)"),
        ("mid_valley", "Mid-Valley (10–20 km)"),
        ("inland", "Inland (>=20 km)"),
        ("all_study_area", f"Study Area Total ({n_active_cells} cells)"),
    ]
    rows: List[Dict[str, Any]] = []
    for gid, glabel in groups:
        sub = daily_gr if gid == "all_study_area" else daily_gr[daily_gr["zone"] == gid]
        if sub.empty:
            continue
        for k, klabel in limits:
            cell_sum = sub.groupby("cell_id", as_index=False).agg(
                strawberry_ha=("strawberry_ha", "first"),
                season_gap_min=(f"headline_gap_{k}", "sum"),
            )
            cw = cell_sum["strawberry_ha"].to_numpy(dtype=float)
            ha_val = float(np.sum(cw))
            gr_m = float(np.sum(cell_sum["season_gap_min"].to_numpy(float) * cw) / ha_val)
            rows.append(
                {
                    "estimate_label": GRID_ONLY_CAVEAT,
                    "band": glabel,
                    "strawberry_ha": round(ha_val, 2),
                    "limit": klabel,
                    "unmet_rest_grid_min": round(gr_m, 1),
                    "unmet_rest_grid_hrs": round(gr_m / 60.0, 2),
                }
            )
    return pd.DataFrame(rows)
