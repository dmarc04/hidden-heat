"""Month x local-hour linear-scaling bias correction and cell-to-station mapping.

Moved verbatim from src/m2_wbgt/03_bias_correct_rural_v003.py (L239-L329, L696-L720).
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd
from pyproj import Transformer


def compute_month_hour_offsets(
    paired_df: pd.DataFrame,
    min_bin_n: int,
) -> pd.DataFrame:
    """Compute mean (grid - station) offsets by station x month x local_hour for WBGT and T2m.

    Bins with n < min_bin_n fall back to that station's seasonal hour-of-day mean.
    """
    df = paired_df.copy()
    df["month"] = df["time_local"].dt.month
    df["local_hour"] = df["time_local"].dt.hour
    df["wbgt_diff"] = df["wbgt_rural_uncorrected_degC"] - df["wbgt_station_C"]
    df["temp_diff"] = df["temperature_2m_degC"] - df["air_temp_C"]

    # Seasonal hour-of-day fallback means per station
    hr_fallback = (
        df.groupby(["station_id", "local_hour"], as_index=False)
        .agg(
            wbgt_hr_mean=("wbgt_diff", "mean"),
            temp_hr_mean=("temp_diff", "mean"),
        )
    )

    mh = (
        df.groupby(["station_id", "config_name", "month", "local_hour"], as_index=False)
        .agg(
            n_wbgt=("wbgt_diff", lambda s: int(s.notna().sum())),
            wbgt_raw_offset=("wbgt_diff", "mean"),
            n_temp=("temp_diff", lambda s: int(s.notna().sum())),
            temp_raw_offset=("temp_diff", "mean"),
        )
        .merge(hr_fallback, on=["station_id", "local_hour"], how="left")
    )

    mh["wbgt_used_fallback"] = mh["n_wbgt"] < min_bin_n
    mh["temp_used_fallback"] = mh["n_temp"] < min_bin_n
    mh["wbgt_offset_C"] = np.where(mh["wbgt_used_fallback"], mh["wbgt_hr_mean"], mh["wbgt_raw_offset"])
    mh["temp_offset_C"] = np.where(mh["temp_used_fallback"], mh["temp_hr_mean"], mh["temp_raw_offset"])

    return mh[
        [
            "station_id",
            "config_name",
            "month",
            "local_hour",
            "n_wbgt",
            "wbgt_offset_C",
            "wbgt_used_fallback",
            "n_temp",
            "temp_offset_C",
            "temp_used_fallback",
        ]
    ].sort_values(["station_id", "month", "local_hour"]).reset_index(drop=True)


def map_cells_to_nearest_station(
    cells_df: pd.DataFrame,
    active_meta: pd.DataFrame,
    crs: str,
) -> pd.DataFrame:
    """Assign each ERA5-Land cell to its nearest active CIMIS station in EPSG:3310."""
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cx, cy = to_3310.transform(cells_df["longitude"].to_numpy(dtype=float), cells_df["latitude"].to_numpy(dtype=float))
    sx, sy = to_3310.transform(active_meta["longitude"].to_numpy(dtype=float), active_meta["latitude"].to_numpy(dtype=float))

    rows: List[Dict[str, Any]] = []
    for i, crow in cells_df.iterrows():
        dists_km = np.hypot(sx - cx[i], sy - cy[i]) / 1000.0
        j = int(np.argmin(dists_km))
        srow = active_meta.iloc[j]
        rows.append(
            {
                "cell_id": str(crow["cell_id"]),
                "nearest_place": str(crow["nearest_place"]),
                "cell_coast_km": float(crow["distance_to_coast_km"]),
                "cell_zone": str(crow["zone"]),
                "assigned_station_id": int(srow["station_id"]),
                "assigned_station_name": str(srow["config_name"]),
                "station_coast_km": float(srow["distance_to_coast_km"]),
                "dist_cell_to_station_km": round(float(dists_km[j]), 2),
            }
        )
    return pd.DataFrame(rows).sort_values(["cell_coast_km", "cell_id"]).reset_index(drop=True)


def apply_linear_scaling_correction(
    era5_df: pd.DataFrame,
    cell_map: pd.DataFrame,
    offsets_df: pd.DataFrame,
) -> pd.DataFrame:
    """Attach nearest-station month x local_hour offsets and compute corrected WBGT & T2m."""
    out = era5_df.merge(
        cell_map[["cell_id", "assigned_station_id", "assigned_station_name", "dist_cell_to_station_km"]],
        on="cell_id",
        how="left",
    )
    out = out.merge(
        offsets_df[
            [
                "station_id",
                "month",
                "local_hour",
                "n_wbgt",
                "wbgt_offset_C",
                "wbgt_used_fallback",
                "n_temp",
                "temp_offset_C",
                "temp_used_fallback",
            ]
        ].rename(columns={"station_id": "assigned_station_id"}),
        on=["assigned_station_id", "month", "local_hour"],
        how="left",
    )
    out["wbgt_rural_corrected_degC"] = out["wbgt_rural_uncorrected_degC"] - out["wbgt_offset_C"]
    out["temperature_2m_corrected_degC"] = out["temperature_2m_degC"] - out["temp_offset_C"]
    assert not out[["wbgt_rural_corrected_degC", "temperature_2m_corrected_degC"]].isna().any().any(), "Null corrected values!"
    return out
