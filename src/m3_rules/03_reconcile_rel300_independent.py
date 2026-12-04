"""Independent Reconciliation Check for Study Total REL 300 W Headline Row (M3 v001).

Purpose:
    Genuinely independent verification of the Study Total REL 300 W headline row in
    outputs/m3_rules/v001/band_summary_m3_2022.csv. Imports ZERO M3 pipeline functions
    (no rest_minutes.py, no 01_run_m3_fast_track.py, no src.common helpers). Reads
    config.yaml, outputs/m2_wbgt/v003/weather_wbgt_2022.parquet, and
    outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv directly, re-implements the
    NIOSH REL 300 W TWA rest formula, IWC Order 14 20-min baseline, and Cal/OSHA §3395(e)
    net rule inline, prints exact input columns read per estimate, and compares every
    reconciled value against M3 v001. Flags any absolute difference > 0.01 without
    editing either code path.

How to run:
    .venv\\Scripts\\python src/m3_rules/03_reconcile_rel300_independent.py

TDD Section:
    Implements §7.2 (Independent calculation reconciliation).
"""

import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import yaml


def independent_weighted_quantile(vals: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Standalone weighted quantile q in [0, 1] over 1D arrays."""
    idx = np.argsort(vals)
    sv = vals[idx]
    sw = weights[idx]
    cdf = np.cumsum(sw) / np.sum(sw)
    return float(np.interp(q, cdf, sv))


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    root = Path(__file__).resolve().parents[2]

    # 1. Read config.yaml directly (no src imports)
    with open(root / "config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    tz_local = cfg["project"]["timezone_local"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    m_work = float(cfg["module3_rules"]["workloads_W"]["moderate"])        # 300.0 W
    m_rest = float(cfg["module3_rules"]["metabolic_rest_W"])               # 115.0 W
    rel_300_thresh = float(cfg["module3_rules"]["niosh"]["expected_values_C"]["moderate"]["REL"])  # 28.2 C
    iwc_min = float(cfg["module3_rules"]["baseline_rest_iwc_order_14"]["daily_minutes_9h_shift"])  # 20.0
    trig_c = float(cfg["module3_rules"]["baseline_rule_3395"]["trigger_air_temp_C"])               # 35.0
    net_hr8 = float(cfg["module3_rules"]["baseline_rule_3395"]["net_additional_at_hour8_min"])     # 10.0

    # 2. Load raw M2 v003 hourly weather + M1 v005 strawberry-ha lookup directly
    weather = pd.read_parquet(root / "outputs" / "m2_wbgt" / "v003" / "weather_wbgt_2022.parquet")
    ha_tbl = pd.read_csv(root / "outputs" / "m1_fields" / "v005" / "strawberry_ha_per_era5_cell.csv")
    v001_band = pd.read_csv(root / "outputs" / "m3_rules" / "v001" / "band_summary_m3_2022.csv")

    weather["time_utc"] = pd.to_datetime(weather["time_utc"], utc=True)
    weather["time_local"] = weather["time_utc"].dt.tz_convert(tz_local)
    weather["local_hour"] = weather["time_local"].dt.hour
    weather["date_pdt"] = weather["time_local"].dt.strftime("%Y-%m-%d")

    active_ha = ha_tbl[ha_tbl["strawberry_ha"] > 0][["cell_id", "strawberry_ha"]].copy()
    shift = weather[weather["local_hour"].isin(shift_hours)].merge(active_ha, on="cell_id", how="inner")

    print("=== INDEPENDENT RECONCILIATION: STUDY TOTAL REL 300 W (NO M3 IMPORTS) ===")
    print(f"Config values read directly: shift_hours={shift_hours}, M_work={m_work} W, M_rest={m_rest} W, REL_300={rel_300_thresh} C, IWC={iwc_min} min, trig={trig_c} C, net_hr8={net_hr8} min")
    print(f"Active cells={len(active_ha)}, total_ha={active_ha['strawberry_ha'].sum():.2f}, shift_rows={len(shift)}")

    estimate_cols = [
        ("station_referenced", "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC"),
        ("grid", "wbgt_rural_uncorrected_degC", "temperature_2m_degC"),
    ]

    comp_rows: List[Dict[str, object]] = []
    any_mismatch = False

    for est_name, wbgt_col, temp_col in estimate_cols:
        print(f"\nConfirmed columns read for '{est_name}': WBGT='{wbgt_col}', AirTemp='{temp_col}'")

        # Inline NIOSH REL 300 W formula (NIOSH 2016-106 / Bernard et al. 2023)
        wbgt_vals = shift[wbgt_col].to_numpy(dtype=float)
        temp_vals = shift[temp_col].to_numpy(dtype=float)
        m_allow = np.power(10.0, (56.7 - wbgt_vals) / 11.5)
        f_work = np.clip((m_allow - m_rest) / (m_work - m_rest), 0.0, 1.0)
        hr_rest = 60.0 * (1.0 - f_work)
        hr_exc = (wbgt_vals >= rel_300_thresh).astype(int)
        hr_trig = (temp_vals >= trig_c).astype(int)

        tmp = pd.DataFrame(
            {
                "cell_id": shift["cell_id"].to_numpy(),
                "date_pdt": shift["date_pdt"].to_numpy(),
                "strawberry_ha": shift["strawberry_ha"].to_numpy(dtype=float),
                "hr_exc": hr_exc,
                "hr_rest": hr_rest,
                "hr_trig": hr_trig,
            }
        )

        # Daily totals per cell-day (11 cells x 184 days = 2,024 cell-days)
        daily = tmp.groupby(["cell_id", "date_pdt"], as_index=False).agg(
            strawberry_ha=("strawberry_ha", "first"),
            exc_hrs=("hr_exc", "sum"),
            wbgt_rest=("hr_rest", "sum"),
            trig_hrs=("hr_trig", "sum"),
        )
        daily["has_exc"] = (daily["exc_hrs"] >= 1).astype(int)
        daily["has_trig"] = (daily["trig_hrs"] >= 1).astype(int)
        daily["curr_rules"] = iwc_min + np.where(daily["trig_hrs"] >= 1, net_hr8, 0.0)
        daily["headline_gap"] = np.maximum(0.0, daily["wbgt_rest"] - daily["curr_rules"])

        # Per-cell season totals -> ha-weighted study-area means
        cell_tot = daily.groupby("cell_id", as_index=False).agg(
            strawberry_ha=("strawberry_ha", "first"),
            exc_hrs=("exc_hrs", "sum"),
            exc_days=("has_exc", "sum"),
            trig_days=("has_trig", "sum"),
        )
        cw = cell_tot["strawberry_ha"].to_numpy(dtype=float)
        tot_ha = float(np.sum(cw))
        w_day = daily["strawberry_ha"].to_numpy(dtype=float)
        hgap = daily["headline_gap"].to_numpy(dtype=float)
        exc_m = daily["has_exc"].to_numpy() == 1

        reconciled = {
            "season_exc_hrs": float(np.sum(cell_tot["exc_hrs"].to_numpy() * cw) / tot_ha),
            "season_exc_days": float(np.sum(cell_tot["exc_days"].to_numpy() * cw) / tot_ha),
            "season_3395_trigger_days": float(np.sum(cell_tot["trig_days"].to_numpy() * cw) / tot_ha),
            "season_mean_headline_gap_min": float(np.sum(hgap * w_day) / np.sum(w_day)),
            "season_p90_headline_gap_min": independent_weighted_quantile(hgap, w_day, 0.90),
            "exceed_day_mean_headline_gap_min": float(np.sum(hgap[exc_m] * w_day[exc_m]) / np.sum(w_day[exc_m])),
            "max_day_headline_gap_min": float(np.max(hgap)),
        }

        ref_row = v001_band[
            (v001_band["estimate"] == est_name)
            & (v001_band["group_id"] == "all_study_area")
            & (v001_band["limit_key"] == "rel_300")
        ].iloc[0]

        for metric, rec_val in reconciled.items():
            v1_val = float(ref_row[metric])
            # Match v001 CSV rounding precision when checking rounding vs true discrepancy
            diff = rec_val - v1_val
            flag = "MISMATCH (>0.01)" if abs(diff) > 0.01 else "MATCH (<=0.01)"
            if abs(diff) > 0.01:
                any_mismatch = True
            comp_rows.append(
                {
                    "estimate": est_name,
                    "metric": metric,
                    "m3_v001_value": v1_val,
                    "independent_value": round(rec_val, 4),
                    "diff_indep_minus_v001": round(diff, 4),
                    "status": flag,
                }
            )

    comp_df = pd.DataFrame(comp_rows)
    out_csv = root / "outputs" / "m3_rules" / "v001" / "reconciliation_rel300_check.csv"
    comp_df.to_csv(out_csv, index=False)
    print("\nSide-by-side Reconciliation Table (Study Total REL 300 W):")
    print(comp_df.to_string(index=False))

    if any_mismatch:
        print("\n[STOP] Reconciliation found a difference > 0.01 — halting per guardrail #2!")
        sys.exit(2)
    else:
        print(f"\n[PASS] All {len(comp_df)} Study Total REL 300 W metrics reconciled within <= 0.01 (max |diff| = {comp_df['diff_indep_minus_v001'].abs().max():.4f}).")


if __name__ == "__main__":
    main()
