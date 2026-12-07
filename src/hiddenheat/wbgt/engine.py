"""WBGT computation engine wrapping thermofeel.liljegren.wbgt (Brimicombe et al. 2022).

Wraps thermofeel's implementation of Liljegren et al. (2008) outdoor WBGT; this module
does NOT implement the Liljegren solver itself. Logic moved verbatim from
src/m2_wbgt/run_wbgt_v001.py and src/m2_wbgt/03_bias_correct_rural_v003.py.
"""

from typing import Any, Dict

import numpy as np
import pandas as pd
import thermofeel as tf
import thermofeel.liljegren as tf_liljegren

from hiddenheat.wbgt.solar import compute_erbs_fdir, compute_solar_zenith
from hiddenheat.wbgt.wind import compute_wind_2m_rural


def derive_era5_meteorology(df: pd.DataFrame, tz_local: str = "America/Los_Angeles") -> pd.DataFrame:
    """Convert raw ERA5-Land hourly bands to physical units, mid-hour zenith, and Erbs fdir.

    Moved verbatim from src/m2_wbgt/run_wbgt_v001.py (L364-L418).
    """
    out = df.copy()
    out["time_utc"] = pd.to_datetime(out["time_utc"], utc=True)
    out["time_local"] = out["time_utc"].dt.tz_convert(tz_local)
    out["month"] = out["time_local"].dt.month
    out["local_hour"] = out["time_local"].dt.hour

    out["temperature_2m_degC"] = out["temperature_2m"] - 273.15
    out["dewpoint_temperature_2m_degC"] = out["dewpoint_temperature_2m"] - 273.15
    out["surface_pressure_hPa"] = out["surface_pressure"] / 100.0
    out["solar_radiation_W_m2"] = np.maximum(0.0, out["surface_solar_radiation_downwards_hourly"] / 3600.0)
    out["wind_speed_10m_mps"] = np.sqrt(
        out["u_component_of_wind_10m"] ** 2 + out["v_component_of_wind_10m"] ** 2
    )
    out["relative_humidity_pct"] = np.clip(
        tf.calculate_relative_humidity_percent(
            out["temperature_2m"].to_numpy(dtype=float),
            out["dewpoint_temperature_2m"].to_numpy(dtype=float),
        ),
        1.0,
        100.0,
    )

    cos_sza_mid, sza_deg_mid = compute_solar_zenith(
        out["time_utc"],
        out["longitude"].to_numpy(dtype=float),
        out["latitude"].to_numpy(dtype=float),
        offset_minutes=-30.0,
    )
    out["cos_sza_mid"] = cos_sza_mid
    out["sza_deg_mid"] = sza_deg_mid
    out["is_daylight"] = cos_sza_mid > 0.0
    out["direct_beam_fraction"] = compute_erbs_fdir(
        out["solar_radiation_W_m2"].to_numpy(dtype=float),
        cos_sza_mid,
        sza_deg_mid,
        max_zenith_deg=85.0,
    )
    return out


def compute_grid_wbgt_rural(era5_df: pd.DataFrame, cfg: Dict[str, Any]) -> pd.DataFrame:
    """Compute ERA5-Land outdoor WBGT using RURAL_EXP 2 m wind and thermofeel.liljegren.wbgt.

    Moved verbatim from src/m2_wbgt/03_bias_correct_rural_v003.py (L558-L579).
    """
    wind_cfg = cfg["module2_wbgt"]["wind_height_m"]
    min_wind_10m = float(wind_cfg["min_wind_10m_mps"])
    rural_exp = np.array(wind_cfg["exponents_A_to_F"], dtype=float)
    min_wind_2m = float(wind_cfg["min_wind_2m_mps"])

    out = era5_df.copy()
    out["wind_speed_2m_rural_mps"] = compute_wind_2m_rural(
        out["wind_speed_10m_mps"].to_numpy(),
        out["cos_sza_mid"].to_numpy(),
        out["solar_radiation_W_m2"].to_numpy(),
        min_wind_10m=min_wind_10m,
        rural_exp=rural_exp,
        min_wind_2m=min_wind_2m,
    )
    out["wbgt_rural_uncorrected_degC"] = (
        tf_liljegren.wbgt(
            t2_k=out["temperature_2m"].to_numpy(dtype=float),
            rh=out["relative_humidity_pct"].to_numpy(dtype=float),
            pressure=out["surface_pressure_hPa"].to_numpy(dtype=float),
            speed_2m=out["wind_speed_2m_rural_mps"].to_numpy(dtype=float),
            ssrd=out["solar_radiation_W_m2"].to_numpy(dtype=float),
            fdir=out["direct_beam_fraction"].to_numpy(dtype=float),
            cossza=out["cos_sza_mid"].to_numpy(dtype=float),
        )
        - 273.15
    )
    nan_rural = int(out["wbgt_rural_uncorrected_degC"].isna().sum())
    assert nan_rural == 0, f"Found {nan_rural} NaN rural WBGT values!"
    return out


def compute_station_wbgt(paired_df: pd.DataFrame) -> np.ndarray:
    """Compute CIMIS station outdoor WBGT using native 2 m wind and thermofeel.liljegren.wbgt.

    Moved verbatim from src/m2_wbgt/03_bias_correct_rural_v003.py (L623-L656).
    """
    st_cos_sza, st_sza_deg = compute_solar_zenith(
        paired_df["time_utc"],
        paired_df["longitude"].to_numpy(dtype=float),
        paired_df["latitude"].to_numpy(dtype=float),
        offset_minutes=-30.0,
    )
    st_ssrd = np.where(
        paired_df["sol_rad_W_m2"].notna(),
        np.maximum(0.0, paired_df["sol_rad_W_m2"].to_numpy(dtype=float)),
        np.nan,
    )
    st_fdir = np.where(
        np.isfinite(st_ssrd),
        compute_erbs_fdir(np.nan_to_num(st_ssrd, nan=0.0), st_cos_sza, st_sza_deg, max_zenith_deg=85.0),
        np.nan,
    )
    valid_st = (
        paired_df["air_temp_C"].notna()
        & paired_df["rel_hum_pct"].notna()
        & paired_df["sol_rad_W_m2"].notna()
        & paired_df["wind_speed_2m_mps"].notna()
        & paired_df["surface_pressure_hPa"].notna()
    ).to_numpy()
    st_wbgt = np.full(len(paired_df), np.nan, dtype=float)
    st_wbgt[valid_st] = (
        tf_liljegren.wbgt(
            t2_k=paired_df.loc[valid_st, "air_temp_C"].to_numpy(dtype=float) + 273.15,
            rh=np.clip(paired_df.loc[valid_st, "rel_hum_pct"].to_numpy(dtype=float), 1.0, 100.0),
            pressure=paired_df.loc[valid_st, "surface_pressure_hPa"].to_numpy(dtype=float),
            speed_2m=paired_df.loc[valid_st, "wind_speed_2m_mps"].to_numpy(dtype=float),
            ssrd=st_ssrd[valid_st],
            fdir=st_fdir[valid_st],
            cossza=st_cos_sza[valid_st],
        )
        - 273.15
    )
    assert int(np.isnan(st_wbgt[valid_st]).sum()) == 0
    return st_wbgt
