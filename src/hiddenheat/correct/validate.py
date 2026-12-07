"""Validation metrics (bias, RMSE, Pearson r, exceedance H/M/FA), LOSO, and heat-wave checks.

Moved verbatim from src/m2_wbgt/03_bias_correct_rural_v003.py (L210-L235, L731-L843).
"""

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from pyproj import Transformer


def calc_stats(grid: np.ndarray, obs: np.ndarray) -> Tuple[int, float, float, float]:
    """Compute valid count, mean bias (grid - obs), RMSE, and Pearson r."""
    mask = np.isfinite(grid) & np.isfinite(obs)
    n = int(mask.sum())
    if n == 0:
        return 0, float("nan"), float("nan"), float("nan")
    diff = grid[mask] - obs[mask]
    bias = float(np.mean(diff))
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    r = float(np.corrcoef(grid[mask], obs[mask])[0, 1]) if n > 2 and np.std(obs[mask]) > 0 else float("nan")
    return n, bias, rmse, r


def exceedance_stats(grid_wbgt: np.ndarray, obs_wbgt: np.ndarray, thresh_c: float) -> Dict[str, int]:
    """Compute hits, misses, false alarms, and exceedance counts using >= operator."""
    mask = np.isfinite(grid_wbgt) & np.isfinite(obs_wbgt)
    g = grid_wbgt[mask] >= thresh_c
    o = obs_wbgt[mask] >= thresh_c
    return {
        "station_hrs": int(np.sum(o)),
        "grid_hrs": int(np.sum(g)),
        "hits": int(np.sum(g & o)),
        "misses": int(np.sum((~g) & o)),
        "false_alarms": int(np.sum(g & (~o))),
    }


def run_insample_and_loso_validation(
    paired_df: pd.DataFrame,
    offsets_df: pd.DataFrame,
    active_meta: pd.DataFrame,
    crs: str,
    tz_local: str,
    year: int,
    shift_hours: List[int],
    thresholds: Dict[str, float],
    mode_prefix: str = "v003",
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Evaluate uncorrected, in-sample corrected, and LOSO corrected shift-hour WBGT & T2m."""
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    sx, sy = to_3310.transform(active_meta["longitude"].to_numpy(dtype=float), active_meta["latitude"].to_numpy(dtype=float))
    loso_map: Dict[int, Tuple[int, str, float]] = {}
    for i, srow in active_meta.iterrows():
        sid = int(srow["station_id"])
        dists = np.hypot(sx - sx[i], sy - sy[i]) / 1000.0
        dists[i] = np.inf
        j = int(np.argmin(dists))
        other = active_meta.iloc[j]
        loso_map[sid] = (int(other["station_id"]), str(other["config_name"]), round(float(dists[j]), 2))

    paired = paired_df.copy()
    paired["loso_donor_station_id"] = paired["station_id"].map(lambda s: loso_map[int(s)][0])
    paired = paired.merge(
        offsets_df[["station_id", "month", "local_hour", "wbgt_offset_C", "temp_offset_C"]].rename(
            columns={"wbgt_offset_C": "insample_wbgt_off", "temp_offset_C": "insample_temp_off"}
        ),
        on=["station_id", "month", "local_hour"],
        how="left",
    )
    paired = paired.merge(
        offsets_df[["station_id", "month", "local_hour", "wbgt_offset_C", "temp_offset_C"]].rename(
            columns={
                "station_id": "loso_donor_station_id",
                "wbgt_offset_C": "loso_wbgt_off",
                "temp_offset_C": "loso_temp_off",
            }
        ),
        on=["loso_donor_station_id", "month", "local_hour"],
        how="left",
    )
    paired["wbgt_insample_corrected_degC"] = paired["wbgt_rural_uncorrected_degC"] - paired["insample_wbgt_off"]
    paired["temp_insample_corrected_degC"] = paired["temperature_2m_degC"] - paired["insample_temp_off"]
    paired["wbgt_loso_corrected_degC"] = paired["wbgt_rural_uncorrected_degC"] - paired["loso_wbgt_off"]
    paired["temp_loso_corrected_degC"] = paired["temperature_2m_degC"] - paired["loso_temp_off"]

    hw_start = pd.Timestamp(f"{year}-09-04 00:00:00", tz=tz_local)
    hw_end = pd.Timestamp(f"{year}-09-09 23:00:00", tz=tz_local)
    paired["is_heatwave"] = (paired["time_local"] >= hw_start) & (paired["time_local"] <= hw_end)

    shift_paired = paired[paired["local_hour"].isin(shift_hours)].copy()
    modes = [
        (f"{mode_prefix}_rural_uncorrected", "wbgt_rural_uncorrected_degC", "temperature_2m_degC"),
        (f"{mode_prefix}_insample_corrected", "wbgt_insample_corrected_degC", "temp_insample_corrected_degC"),
        (f"{mode_prefix}_loso_corrected", "wbgt_loso_corrected_degC", "temp_loso_corrected_degC"),
    ]
    val_rows: List[Dict[str, Any]] = []
    for mode_name, wcol, tcol in modes:
        for sid, sname in list(zip(active_meta["station_id"], active_meta["config_name"])) + [(0, "POOLED")]:
            sub = shift_paired if sid == 0 else shift_paired[shift_paired["station_id"] == sid]
            nw, bw, rw, corrw = calc_stats(sub[wcol].to_numpy(), sub["wbgt_station_C"].to_numpy())
            nt, bt, rt, _ = calc_stats(sub[tcol].to_numpy(), sub["air_temp_C"].to_numpy())
            rel_s = exceedance_stats(sub[wcol].to_numpy(), sub["wbgt_station_C"].to_numpy(), thresholds["rel_415_C"])
            ral_s = exceedance_stats(sub[wcol].to_numpy(), sub["wbgt_station_C"].to_numpy(), thresholds["ral_415_C"])
            val_rows.append(
                {
                    "mode": mode_name,
                    "station_id": int(sid),
                    "station_name": sname,
                    "n_wbgt": nw,
                    "wbgt_bias_C": round(bw, 3),
                    "wbgt_rmse_C": round(rw, 3),
                    "wbgt_r": round(corrw, 4),
                    "temp_bias_C": round(bt, 3),
                    "temp_rmse_C": round(rt, 3),
                    "rel26_6_stn": rel_s["station_hrs"],
                    "rel26_6_grid": rel_s["grid_hrs"],
                    "rel26_6_H": rel_s["hits"],
                    "rel26_6_M": rel_s["misses"],
                    "rel26_6_FA": rel_s["false_alarms"],
                    "ral23_0_stn": ral_s["station_hrs"],
                    "ral23_0_grid": ral_s["grid_hrs"],
                    "ral23_0_H": ral_s["hits"],
                    "ral23_0_M": ral_s["misses"],
                    "ral23_0_FA": ral_s["false_alarms"],
                }
            )
    val_df = pd.DataFrame(val_rows)
    hw_df = run_heatwave_residuals(paired, active_meta, shift_hours, modes)
    return val_df, hw_df, shift_paired


def run_heatwave_residuals(
    paired: pd.DataFrame,
    active_meta: pd.DataFrame,
    shift_hours: List[int],
    modes: List[Tuple[str, str, str]],
) -> pd.DataFrame:
    """Compute Sep 4-9 heat-wave residuals for shift and daylight hours."""
    hw_rows: List[Dict[str, Any]] = []
    for wlabel, wmask in [
        ("heatwave_sep4_9_shift_07_15", paired["is_heatwave"] & paired["local_hour"].isin(shift_hours)),
        ("heatwave_sep4_9_daylight", paired["is_heatwave"] & paired["is_daylight"]),
    ]:
        hsub_all = paired[wmask]
        for mode_name, wcol, tcol in modes:
            for sid, sname in list(zip(active_meta["station_id"], active_meta["config_name"])) + [(0, "POOLED")]:
                sub = hsub_all if sid == 0 else hsub_all[hsub_all["station_id"] == sid]
                nw, bw, rw, _ = calc_stats(sub[wcol].to_numpy(), sub["wbgt_station_C"].to_numpy())
                nt, bt, rt, _ = calc_stats(sub[tcol].to_numpy(), sub["air_temp_C"].to_numpy())
                hw_rows.append(
                    {
                        "window": wlabel,
                        "mode": mode_name,
                        "station_id": int(sid),
                        "station_name": sname,
                        "n": nw,
                        "wbgt_bias_C": round(bw, 3),
                        "wbgt_rmse_C": round(rw, 3),
                        "temp_bias_C": round(bt, 3),
                        "temp_rmse_C": round(rt, 3),
                    }
                )
    return pd.DataFrame(hw_rows)
