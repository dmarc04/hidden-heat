"""Standalone zero-pipeline-import reconciliation for Study Total REL 300 W headline metrics.

Re-implements NIOSH REL 300 W TWA rest, IWC Order 14 20-min baseline, and Cal/OSHA §3395(e)
net rule inline directly from config + raw hourly weather + strawberry-ha table.
"""

from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import yaml


def _independent_weighted_quantile(vals: np.ndarray, weights: np.ndarray, q: float) -> float:
    idx = np.argsort(vals)
    sv = vals[idx]
    sw = weights[idx]
    cdf = np.cumsum(sw) / np.sum(sw)
    return float(np.interp(q, cdf, sv))


def reconcile_rel300_independent(
    config_path: Path,
    weather_parquet: Path,
    cell_ha_csv: Path,
    band_summary_csv: Path,
) -> pd.DataFrame:
    """Independently recompute Study Total REL 300 W metrics and compare against band_summary_csv."""
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    tz_local = cfg["project"]["timezone_local"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    m_work = float(cfg["module3_rules"]["workloads_W"]["moderate"])
    m_rest = float(cfg["module3_rules"]["metabolic_rest_W"])
    rel_300_thresh = float(cfg["module3_rules"]["niosh"]["expected_values_C"]["moderate"]["REL"])
    iwc_min = float(cfg["module3_rules"]["baseline_rest_iwc_order_14"]["daily_minutes_9h_shift"])
    trig_c = float(cfg["module3_rules"]["baseline_rule_3395"]["trigger_air_temp_C"])
    net_hr8 = float(cfg["module3_rules"]["baseline_rule_3395"]["net_additional_at_hour8_min"])

    weather = pd.read_parquet(weather_parquet)
    ha_tbl = pd.read_csv(cell_ha_csv)
    ref_band = pd.read_csv(band_summary_csv)

    weather["time_utc"] = pd.to_datetime(weather["time_utc"], utc=True)
    weather["time_local"] = weather["time_utc"].dt.tz_convert(tz_local)
    weather["local_hour"] = weather["time_local"].dt.hour
    weather["date_pdt"] = weather["time_local"].dt.strftime("%Y-%m-%d")

    active_ha = ha_tbl[ha_tbl["strawberry_ha"] > 0][["cell_id", "strawberry_ha"]].copy()
    shift = weather[weather["local_hour"].isin(shift_hours)].merge(active_ha, on="cell_id", how="inner")

    estimate_cols = [
        ("station_referenced", "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC"),
        ("grid", "wbgt_rural_uncorrected_degC", "temperature_2m_degC"),
    ]

    comp_rows: List[Dict[str, object]] = []
    for est_name, wbgt_col, temp_col in estimate_cols:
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
            "season_p90_headline_gap_min": _independent_weighted_quantile(hgap, w_day, 0.90),
            "exceed_day_mean_headline_gap_min": float(np.sum(hgap[exc_m] * w_day[exc_m]) / np.sum(w_day[exc_m])) if np.any(exc_m) else 0.0,
            "max_day_headline_gap_min": float(np.max(hgap)),
        }

        ref_row = ref_band[
            (ref_band["estimate"] == est_name)
            & (ref_band["group_id"] == "all_study_area")
            & (ref_band["limit_key"] == "rel_300")
        ].iloc[0]

        for metric, rec_val in reconciled.items():
            ref_val = float(ref_row[metric])
            diff = rec_val - ref_val
            comp_rows.append(
                {
                    "estimate": est_name,
                    "metric": metric,
                    "pipeline_value": ref_val,
                    "independent_value": round(rec_val, 4),
                    "diff_indep_minus_pipeline": round(diff, 4),
                    "status": "MISMATCH (>0.05)" if abs(diff) > 0.05 else "MATCH",
                }
            )
    return pd.DataFrame(comp_rows)
