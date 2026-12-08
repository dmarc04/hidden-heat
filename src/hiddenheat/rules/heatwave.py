"""Hottest 6-day spell detector for Hidden Heat seasons.

Fixed metric (defined before running):
  1. For each active strawberry cell and each local date (May 1–Oct 31, America/Los_Angeles),
     compute daily maximum uncorrected grid WBGT (wbgt_rural_uncorrected_degC across all hours).
  2. Compute the daily strawberry-ha-weighted mean of those daily maxima across active cells.
  3. Find the 6 consecutive calendar days maximizing the 6-day rolling mean; ties break to earliest.
  4. Report shift-hour (06:00–15:00 PDT; 9 hourly periods, hour-ending 07:00–15:00) exceedance hours inside that 6-day spell.
"""

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from hiddenheat.rules.niosh import LIMIT_KEYS


def find_hottest_6day_spell(
    era5_df: pd.DataFrame,
    cell_ha_df: pd.DataFrame,
    cfg: Dict[str, Any],
    thresholds: Dict[str, float],
    wbgt_col: str = "wbgt_rural_uncorrected_degC",
    temp_col: str = "temperature_2m_degC",
) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Identify the hottest 6 consecutive May–Oct days by strawberry-ha-weighted daily max grid WBGT.

    Returns:
        Tuple of (summary_dict, daily_spell_df).
    """
    tz_local = cfg["project"]["timezone_local"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    trig_c = float(cfg["module3_rules"]["baseline_rule_3395"]["trigger_air_temp_C"])

    active_ha = cell_ha_df[cell_ha_df["strawberry_ha"] > 0][["cell_id", "strawberry_ha"]].copy()
    if active_ha.empty:
        raise ValueError("No active strawberry cells (strawberry_ha > 0) supplied.")

    df = era5_df.merge(active_ha, on="cell_id", how="inner").copy()
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    df["time_local"] = df["time_utc"].dt.tz_convert(tz_local)
    df["date_pdt"] = df["time_local"].dt.strftime("%Y-%m-%d")
    df["local_hour"] = df["time_local"].dt.hour

    # 1. Per-cell daily max grid WBGT across all hours of each May–Oct local day
    cell_daily = df.groupby(["date_pdt", "cell_id"], as_index=False).agg(
        daily_max_wbgt=(wbgt_col, "max"),
        strawberry_ha=("strawberry_ha", "first"),
    )

    # 2. Strawberry-ha-weighted mean daily max WBGT per calendar date
    tot_ha = float(active_ha["strawberry_ha"].sum())
    daily_weighted = (
        cell_daily.groupby("date_pdt", as_index=False)
        .apply(
            lambda g: pd.Series(
                {
                    "weighted_daily_max_wbgt_C": float(
                        np.sum(g["daily_max_wbgt"].to_numpy(float) * g["strawberry_ha"].to_numpy(float))
                        / np.sum(g["strawberry_ha"].to_numpy(float))
                    ),
                    "peak_cell_max_wbgt_C": float(g["daily_max_wbgt"].max()),
                }
            ),
            include_groups=False,
        )
        .sort_values("date_pdt")
        .reset_index(drop=True)
    )

    # 3. 6-consecutive-day rolling mean; verify exact 1-day spacing and break ties to earliest
    dates_dt = pd.to_datetime(daily_weighted["date_pdt"])
    vals = daily_weighted["weighted_daily_max_wbgt_C"].to_numpy(dtype=float)

    best_idx = -1
    best_mean = -1e18
    for i in range(len(daily_weighted) - 5):
        span_days = int((dates_dt.iloc[i + 5] - dates_dt.iloc[i]).days)
        if span_days != 5:
            continue
        w_mean = float(np.mean(vals[i : i + 6]))
        # Strictly greater (> best_mean) ensures ties always keep the earliest window
        if w_mean > best_mean + 1e-12:
            best_mean = w_mean
            best_idx = i

    if best_idx < 0:
        raise RuntimeError("Could not find 6 consecutive calendar days in input dataset.")

    spell_daily = daily_weighted.iloc[best_idx : best_idx + 6].copy().reset_index(drop=True)
    spell_dates = set(spell_daily["date_pdt"].tolist())
    start_date = str(spell_daily["date_pdt"].iloc[0])
    end_date = str(spell_daily["date_pdt"].iloc[-1])

    # 4. Shift-hour exceedance hours inside the 6-day spell (ha-weighted mean + raw active cell-hours)
    shift_spell = df[df["date_pdt"].isin(spell_dates) & df["local_hour"].isin(shift_hours)].copy()
    wbgt_vals = shift_spell[wbgt_col].to_numpy(dtype=float)
    temp_vals = shift_spell[temp_col].to_numpy(dtype=float)

    summary: Dict[str, Any] = {
        "start_date": start_date,
        "end_date": end_date,
        "n_days": 6,
        "n_active_cells": int(len(active_ha)),
        "strawberry_ha": round(tot_ha, 2),
        "spell_mean_weighted_daily_max_wbgt_C": round(best_mean, 3),
        "spell_peak_weighted_daily_max_wbgt_C": round(float(spell_daily["weighted_daily_max_wbgt_C"].max()), 3),
        "spell_peak_cell_wbgt_C": round(float(spell_daily["peak_cell_max_wbgt_C"].max()), 3),
        "spell_3395_cell_hrs": int((temp_vals >= trig_c).sum()),
    }

    for k, _ in LIMIT_KEYS:
        thresh = thresholds[f"{k}_C"]
        shift_spell[f"exc_{k}"] = (wbgt_vals >= thresh).astype(int)
        per_c = shift_spell.groupby("cell_id", as_index=False).agg(
            exc_hrs=(f"exc_{k}", "sum"),
            strawberry_ha=("strawberry_ha", "first"),
        )
        ha_w_hrs = float(np.sum(per_c["exc_hrs"].to_numpy(float) * per_c["strawberry_ha"].to_numpy(float)) / tot_ha)
        summary[f"spell_exc_hrs_{k}_ha_weighted"] = round(ha_w_hrs, 2)
        summary[f"spell_exc_cell_hrs_{k}"] = int(shift_spell[f"exc_{k}"].sum())

    return summary, spell_daily
