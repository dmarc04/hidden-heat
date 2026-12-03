"""Module 2 v001: ERA5-Land Mid-Hour Radiation Timing Fix, 85° Cutoff, and Unified-Zone WBGT (2022).

Purpose:
    Recomputes 2022 hourly Liljegren WBGT across all 13 ERA5-Land cells over the Pajaro and
    northern Salinas Valleys (May 1-Oct 31, 2022; 4,416 hours/cell) with three fixes over v000_preview:
    1. Solar zenith evaluated at mid-hour (t - 30 min) to align with ERA5-Land hourly SSRD
       (mean downward shortwave radiation over the preceding hour (t - 1 h, t]).
    2. Direct-beam fraction fdir forced to 0 whenever mid-hour solar zenith > 85 deg.
    3. Distance to the open-ocean Monterey Bay shoreline (km, EPSG:3310) and ONE unified
       provisional distance-band zone rule (<10 km Coastal, 10-20 km Mid-Valley, >=20 km Inland)
       shared with Module 1, plus auditable US Census TIGERweb place labels.

Inputs:
    - config.yaml: project, study_area, time, module2_wbgt, module3_rules.
    - outputs/m2_wbgt/v000_preview/weather_wbgt_2022.parquet (read-only raw ERA5-Land bands;
      v000_preview is never modified).
    - Earth Engine: ESA/WorldCover/v200 (open-ocean shoreline distance via src/common/zones.py).
    - US Census TIGERweb Places API (nearest Incorporated Place / CDP via src/common/zones.py).

Outputs (outputs/m2_wbgt/v001/):
    - outputs/m2_wbgt/v001/weather_wbgt_2022.parquet
    - outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv
    - outputs/m2_wbgt/v001/wbgt_timeseries_3cells.png

How to run:
    .venv\\Scripts\\python src/m2_wbgt/run_wbgt_v001.py

TDD Section:
    Implements §4.2 Module 2 Steps 2-5 (v001 unvalidated preview; CIMIS validation pending).
"""

import inspect
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Tuple

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import thermofeel as tf
import thermofeel.liljegren as tf_liljegren

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    TIGERWEB_PLACES_SOURCE,
    ZONE_LABELS,
    ZONE_ORDER,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    sample_distance_to_coast_km,
)


# ===== SECTION 1: Solar Geometry & Direct-Beam Decomposition =====
# Evaluates solar zenith angle (Spencer 1971 / Duffie & Beckman 2013) at both timestamp t
# and mid-hour (t - 30 min), and computes Erbs et al. (1982) direct-beam fraction fdir.

def compute_solar_zenith(
    time_utc: pd.Series,
    longitude_deg: np.ndarray,
    latitude_deg: np.ndarray,
    offset_minutes: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute cosine of solar zenith angle and solar zenith angle [deg] at UTC time + offset.

    Args:
        time_utc (pd.Series): Timezone-aware UTC timestamps.
        longitude_deg (np.ndarray): Cell longitudes [deg east].
        latitude_deg (np.ndarray): Cell latitudes [deg north].
        offset_minutes (float): Time shift in minutes (use -30.0 for preceding-hour midpoint).

    Returns:
        Tuple[np.ndarray, np.ndarray]:
            - cos_sza: Cosine of solar zenith angle [dimensionless, -1 to 1].
            - sza_deg: Solar zenith angle [degrees, 0 to 180].
    """
    t_eval = time_utc + pd.Timedelta(minutes=offset_minutes)
    doy = t_eval.dt.dayofyear.to_numpy(dtype=float)
    hour_utc = t_eval.dt.hour.to_numpy(dtype=float) + t_eval.dt.minute.to_numpy(dtype=float) / 60.0

    # Solar declination angle (Spencer 1971)
    gamma = 2.0 * math.pi * (doy - 1.0) / 365.0
    delta = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2.0 * gamma)
        + 0.000907 * np.sin(2.0 * gamma)
        - 0.002697 * np.cos(3.0 * gamma)
        + 0.00148 * np.sin(3.0 * gamma)
    )

    # Equation of time [minutes]
    eot = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2.0 * gamma)
        - 0.040849 * np.sin(2.0 * gamma)
    )

    solar_time_min = hour_utc * 60.0 + 4.0 * longitude_deg + eot
    hour_angle_rad = np.radians((solar_time_min / 4.0) - 180.0)
    lat_rad = np.radians(latitude_deg)

    cos_sza = np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.cos(hour_angle_rad)
    cos_sza = np.clip(cos_sza, -1.0, 1.0)
    sza_deg = np.degrees(np.arccos(cos_sza))
    return cos_sza, sza_deg


def compute_erbs_fdir(
    ssrd_w_m2: np.ndarray,
    cos_sza: np.ndarray,
    sza_deg: np.ndarray,
    max_zenith_deg: float = 85.0,
) -> np.ndarray:
    """Compute provisional direct-beam fraction fdir via Erbs et al. (1982) with zenith cutoff.

    Args:
        ssrd_w_m2 (np.ndarray): Downward surface shortwave radiation [W/m^2].
        cos_sza (np.ndarray): Cosine of solar zenith angle at mid-hour [dimensionless].
        sza_deg (np.ndarray): Solar zenith angle at mid-hour [deg].
        max_zenith_deg (float): Zenith threshold above which fdir is forced to 0 [deg].

    Returns:
        np.ndarray: Direct-beam fraction fdir [dimensionless, 0 to 0.90].
    """
    solar_constant_w_m2 = 1361.0
    i0_horiz = np.maximum(0.0, solar_constant_w_m2 * cos_sza)

    with np.errstate(divide="ignore", invalid="ignore"):
        kt = np.where(i0_horiz > 10.0, ssrd_w_m2 / i0_horiz, 0.0)
    kt = np.clip(kt, 0.0, 1.2)

    kd = np.where(
        kt <= 0.22,
        1.0 - 0.09 * kt,
        np.where(
            kt <= 0.80,
            0.9511 - 0.1604 * kt + 4.388 * (kt ** 2) - 16.638 * (kt ** 3) + 12.336 * (kt ** 4),
            0.165,
        ),
    )
    # Clamp to [0, 0.90] per KNMI/Liljegren operational guard, and set 0 when zenith > max_zenith_deg
    return np.where(sza_deg <= max_zenith_deg, np.clip(1.0 - kd, 0.0, 0.90), 0.0)


# ===== SECTION 2: Wind-Height Audit & NIOSH Threshold Verification =====
# Confirms 10 m -> 2 m wind scaling inside thermofeel and asserts NIOSH equation targets.

def print_wind_scaling_audit() -> None:
    """Print the exact thermofeel source lines performing 10 m -> 2 m wind scaling."""
    print("\n--- ITEM 3: WIND HEIGHT SCALING AUDIT (10 m -> 2 m) ---")
    lines_main, start_main = inspect.getsourcelines(tf.calculate_wbgt_liljegren)
    file_main = inspect.getsourcefile(tf.calculate_wbgt_liljegren)
    print(f"thermofeel entry point: {file_main}")
    for i, line in enumerate(lines_main):
        lineno = start_main + i
        if 780 <= lineno <= 793:
            print(f"  L{lineno}: {line}", end="")

    lines_w2, start_w2 = inspect.getsourcelines(tf_liljegren.wind_speed_2m)
    file_w2 = inspect.getsourcefile(tf_liljegren.wind_speed_2m)
    print(f"thermofeel 10 m -> 2 m helper: {file_w2}")
    for i, line in enumerate(lines_w2):
        lineno = start_w2 + i
        if lineno in (244, 247, 274, 275, 276):
            print(f"  L{lineno}: {line}", end="")
    print(
        "Our code passes raw 10 m wind speed (`wind_speed_10m_mps = sqrt(u10^2 + v10^2)`) "
        "directly to `tf.calculate_wbgt_liljegren(..., wind_scaling='liljegren')`; scaled ONCE inside thermofeel."
    )


def get_niosh_thresholds(cfg: Dict[str, Any]) -> Dict[str, float]:
    """Derive NIOSH REL and RAL thresholds from config.yaml and assert against expected_values_C.

    Args:
        cfg (Dict[str, Any]): Pipeline configuration dictionary.

    Returns:
        Dict[str, float]: Threshold temperatures [deg C] for 300 W and 415 W REL & RAL.
    """
    workloads = cfg["module3_rules"]["workloads_W"]
    expected = cfg["module3_rules"]["niosh"]["expected_values_C"]

    m_mod = float(workloads["moderate"])  # 300 W
    m_hvy = float(workloads["heavy"])     # 415 W

    # NIOSH (2016) Criteria equations from config.yaml
    rel_mod_eq = 56.7 - 11.5 * math.log10(m_mod)
    ral_mod_eq = 59.9 - 14.1 * math.log10(m_mod)
    rel_hvy_eq = 56.7 - 11.5 * math.log10(m_hvy)
    ral_hvy_eq = 59.9 - 14.1 * math.log10(m_hvy)

    assert round(rel_mod_eq, 1) == expected["moderate"]["REL"], f"REL 300W mismatch: {rel_mod_eq}"
    assert round(ral_mod_eq, 1) == expected["moderate"]["RAL"], f"RAL 300W mismatch: {ral_mod_eq}"
    assert round(rel_hvy_eq, 1) == expected["heavy"]["REL"], f"REL 415W mismatch: {rel_hvy_eq}"
    assert round(ral_hvy_eq, 1) == expected["heavy"]["RAL"], f"RAL 415W mismatch: {ral_hvy_eq}"

    return {
        "rel_300_C": float(expected["moderate"]["REL"]),
        "ral_300_C": float(expected["moderate"]["RAL"]),
        "rel_415_C": float(expected["heavy"]["REL"]),
        "ral_415_C": float(expected["heavy"]["RAL"]),
        "rel_300_eq_C": rel_mod_eq,
        "ral_300_eq_C": ral_mod_eq,
        "rel_415_eq_C": rel_hvy_eq,
        "ral_415_eq_C": ral_hvy_eq,
    }


# ===== SECTION 3: 3-Cell Time Series Plot (Chosen by Shoreline Distance) =====
# Selects coastal, mid-valley, and inland cells strictly by open-ocean shoreline distance
# and labels them with auditable US Census TIGERweb place names.

def render_3cell_plot(
    df: pd.DataFrame,
    summary_df: pd.DataFrame,
    thresholds: Dict[str, float],
    out_path: Path,
) -> None:
    """Plot 2022 hourly WBGT for coastal, mid-valley, and inland cells chosen by shoreline distance."""
    # Coastal: smallest positive shoreline distance in coastal band (<10 km)
    coastal_pool = summary_df[(summary_df["zone"] == "coastal") & (summary_df["distance_to_coast_km"] > 0)]
    if coastal_pool.empty:
        coastal_pool = summary_df[summary_df["zone"] == "coastal"]
    coastal_row = coastal_pool.sort_values("distance_to_coast_km").iloc[0]

    # Mid-Valley: closest to 15 km midpoint in mid_valley band (10-20 km)
    mid_pool = summary_df[summary_df["zone"] == "mid_valley"].copy()
    mid_pool["dist_to_mid"] = (mid_pool["distance_to_coast_km"] - 15.0).abs()
    mid_row = mid_pool.sort_values("dist_to_mid").iloc[0]

    # Inland: largest shoreline distance in inland band (>=20 km)
    inland_row = summary_df[summary_df["zone"] == "inland"].sort_values("distance_to_coast_km", ascending=False).iloc[0]

    selected = [
        (coastal_row, "#1f77b4"),
        (mid_row, "#2ca02c"),
        (inland_row, "#d62728"),
    ]

    rel_415 = thresholds["rel_415_C"]
    fig, axes = plt.subplots(3, 1, figsize=(14, 9.5), sharex=True, dpi=200)

    for ax, (row, color) in zip(axes, selected):
        cid = row["cell_id"]
        cdf = df[df["cell_id"] == cid].sort_values("time_local")
        label_title = (
            f"{row['zone_label']} — near {row['nearest_place']} ({row['nearest_place_dist_km']:.1f} km) | "
            f"{cid} ({row['latitude']:.3f}°N, {abs(row['longitude']):.3f}°W) | "
            f"Shoreline dist: {row['distance_to_coast_km']:.2f} km"
        )

        ax.plot(
            cdf["time_local"],
            cdf["wbgt_liljegren_degC"],
            color=color,
            linewidth=0.8,
            alpha=0.85,
            label=f"Hourly WBGT (max {row['max_wbgt_degC']:.2f} °C at {int(row['max_wbgt_local_hour']):02d}:00 PDT)",
        )

        exceed_mask = cdf["wbgt_liljegren_degC"] >= rel_415
        if exceed_mask.any():
            ax.scatter(
                cdf.loc[exceed_mask, "time_local"],
                cdf.loc[exceed_mask, "wbgt_liljegren_degC"],
                color="#b30000",
                s=8,
                zorder=4,
                label=f"WBGT >= Heavy REL ({rel_415:.1f} °C): {int(exceed_mask.sum())} hrs",
            )

        ax.axhline(
            rel_415,
            color="#b30000",
            linestyle="--",
            linewidth=1.3,
            alpha=0.9,
            label=f"NIOSH Heavy-Work REL 415 W ({rel_415:.1f} °C)",
        )
        ax.set_title(label_title, fontsize=9.5, fontweight="bold", loc="left")
        ax.set_ylabel("WBGT (°C)", fontsize=9, fontweight="bold")
        ax.set_ylim(5, 34)
        ax.legend(loc="upper left", framealpha=0.92, fontsize=8)
        ax.grid(True, linestyle=":", alpha=0.5)

    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%Y"))
    axes[-1].set_xlabel("Local Date (America/Los_Angeles)", fontsize=10, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M2 v001: 2022 Hourly WBGT Along Monterey Bay Coast-to-Inland Gradient (May 1-Oct 31)\n"
        "Unvalidated preview: mid-hour zenith (t-30 min), fdir=0 for zenith > 85°, no CIMIS validation, no shift window",
        fontsize=11,
        fontweight="bold",
        y=0.985,
    )
    fig.text(
        0.01,
        0.005,
        f"Place labels: nearest place from {TIGERWEB_PLACES_SOURCE}. Shoreline distance: ESA WorldCover v200 open ocean (EPSG:3310).",
        fontsize=7.5,
        color="#444444",
    )

    plt.tight_layout(rect=[0, 0.02, 1, 0.94])
    plt.savefig(out_path, dpi=200)
    plt.close()
    print(f"\nSaved 3-cell coast-to-inland plot to: {out_path}")


# ===== SECTION 4: Main Pipeline Execution =====

def main() -> None:
    t_start = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()

    out_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v001"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read raw ERA5-Land weather bands from v000_preview (read-only; leave v000_preview untouched)
    v000_path = Path(_project_root) / "outputs" / "m2_wbgt" / "v000_preview" / "weather_wbgt_2022.parquet"
    raw_cols = [
        "cell_id",
        "longitude",
        "latitude",
        "time_utc",
        "time_local",
        "temperature_2m",
        "dewpoint_temperature_2m",
        "surface_solar_radiation_downwards_hourly",
        "surface_pressure",
        "u_component_of_wind_10m",
        "v_component_of_wind_10m",
    ]
    df = pd.read_parquet(v000_path, columns=raw_cols)

    # Built-in assertions
    expected_hours = int(cfg["time"]["hours_per_season"])
    assert not df.isna().any().any(), "Null values found in raw ERA5-Land columns!"
    counts = df.groupby("cell_id")["time_local"].count()
    assert len(counts) == 13, f"Expected 13 cells, got {len(counts)}"
    assert (counts == expected_hours).all(), f"Expected {expected_hours} hours per cell, got:\n{counts}"
    assert str(df["time_local"].dt.tz) == cfg["project"]["timezone_local"], "Timezone mismatch!"
    print(f"Loaded {len(df)} raw ERA5-Land rows (13 cells x {expected_hours} hrs, tz={df['time_local'].dt.tz}).")

    # 2. Unit conversions
    df["temperature_2m_degC"] = df["temperature_2m"] - 273.15
    df["dewpoint_temperature_2m_degC"] = df["dewpoint_temperature_2m"] - 273.15
    df["surface_pressure_hPa"] = df["surface_pressure"] / 100.0
    # De-accumulated hourly SSRD [J/m^2 over preceding hour] -> mean irradiance [W/m^2]
    df["solar_radiation_W_m2"] = np.maximum(0.0, df["surface_solar_radiation_downwards_hourly"] / 3600.0)
    df["wind_speed_10m_mps"] = np.sqrt(df["u_component_of_wind_10m"] ** 2 + df["v_component_of_wind_10m"] ** 2)
    df["relative_humidity_pct"] = np.clip(
        tf.calculate_relative_humidity_percent(
            df["temperature_2m"].to_numpy(),
            df["dewpoint_temperature_2m"].to_numpy(),
        ),
        1.0,
        100.0,
    )

    # Radiation QC flags (vectorized, no row loops)
    neg_ssrd = df["surface_solar_radiation_downwards_hourly"] < 0
    over_const = df["solar_radiation_W_m2"] > 1361.0
    df["radiation_qc_flag"] = np.where(
        neg_ssrd, "negative_ssrd", np.where(over_const, "exceeds_solar_constant", "OK")
    )
    assert (df["solar_radiation_W_m2"] >= 0).all(), "Negative solar_radiation_W_m2!"
    print(f"Radiation QC flagged rows: {(df['radiation_qc_flag'] != 'OK').sum()} / {len(df)}")

    # 3. ITEM 1: Radiation timing — solar zenith at t vs mid-hour (t - 30 min)
    lons = df["longitude"].to_numpy(dtype=float)
    lats = df["latitude"].to_numpy(dtype=float)
    cos_sza_t, sza_deg_t = compute_solar_zenith(df["time_utc"], lons, lats, offset_minutes=0.0)
    cos_sza_mid, sza_deg_mid = compute_solar_zenith(df["time_utc"], lons, lats, offset_minutes=-30.0)

    df["cos_sza_t"] = cos_sza_t
    df["solar_zenith_deg_t"] = sza_deg_t
    df["cos_sza_mid"] = cos_sza_mid
    df["solar_zenith_deg_mid"] = sza_deg_mid
    df["is_daylight"] = sza_deg_mid < 90.0

    ssrd = df["solar_radiation_W_m2"].to_numpy(dtype=float)
    r_all_t = float(np.corrcoef(ssrd, np.maximum(0.0, cos_sza_t))[0, 1])
    r_all_mid = float(np.corrcoef(ssrd, np.maximum(0.0, cos_sza_mid))[0, 1])

    day_mask = ssrd > 0.0
    r_day_t = float(np.corrcoef(ssrd[day_mask], np.maximum(0.0, cos_sza_t[day_mask]))[0, 1])
    r_day_mid = float(np.corrcoef(ssrd[day_mask], np.maximum(0.0, cos_sza_mid[day_mask]))[0, 1])

    print("\n--- ITEM 1: RADIATION TIMING CORRELATION (SSRD vs max(0, cos(zenith))) ---")
    print(f"All 57,408 hours:        r(t) = {r_all_t:.6f}  |  r(t - 30 min) = {r_all_mid:.6f}  |  delta = {r_all_mid - r_all_t:+.6f}")
    print(f"Daytime (SSRD > 0, n={day_mask.sum()}): r(t) = {r_day_t:.6f}  |  r(t - 30 min) = {r_day_mid:.6f}  |  delta = {r_day_mid - r_day_t:+.6f}")
    assert r_all_mid > r_all_t, "Expected higher SSRD vs cos(zenith) correlation at mid-hour (t - 30 min)!"

    # 4. ITEM 2: Direct-beam cutoff fdir = 0 when mid-hour zenith > 85 deg
    fdir_89_5 = compute_erbs_fdir(ssrd, cos_sza_mid, sza_deg_mid, max_zenith_deg=89.5)
    fdir_85 = compute_erbs_fdir(ssrd, cos_sza_mid, sza_deg_mid, max_zenith_deg=85.0)
    df["direct_beam_fraction"] = fdir_85

    in_85_895 = (sza_deg_mid > 85.0) & (sza_deg_mid <= 89.5)
    fdir_changed = fdir_89_5 != fdir_85
    df["_fdir_changed"] = fdir_changed
    per_cell_changed = df.groupby("cell_id")["_fdir_changed"].sum()
    df.drop(columns=["_fdir_changed"], inplace=True)

    # 5. ITEM 3: Wind-height scaling audit
    print_wind_scaling_audit()

    # 6. Compute Liljegren WBGT (both 89.5° and 85° cutoffs to report exact WBGT impact)
    wbgt_89_5_C = tf.calculate_wbgt_liljegren(
        t2_k=df["temperature_2m"].to_numpy(),
        rh=df["relative_humidity_pct"].to_numpy(),
        pressure=df["surface_pressure_hPa"].to_numpy(),
        va=df["wind_speed_10m_mps"].to_numpy(),
        ssrd=ssrd,
        fdir=fdir_89_5,
        cossza=cos_sza_mid,
        wind_scaling="liljegren",
    ) - 273.15

    wbgt_85_C = tf.calculate_wbgt_liljegren(
        t2_k=df["temperature_2m"].to_numpy(),
        rh=df["relative_humidity_pct"].to_numpy(),
        pressure=df["surface_pressure_hPa"].to_numpy(),
        va=df["wind_speed_10m_mps"].to_numpy(),
        ssrd=ssrd,
        fdir=fdir_85,
        cossza=cos_sza_mid,
        wind_scaling="liljegren",
    ) - 273.15

    nan_count = int(np.isnan(wbgt_85_C).sum())
    wbgt_delta = wbgt_85_C - wbgt_89_5_C
    print("\n--- ITEM 2: DIRECT-BEAM CUTOFF (fdir = 0 WHEN MID-HOUR ZENITH > 85 deg) ---")
    print(f"Cell-hours with 85° < mid-hour zenith <= 89.5°: {int(in_85_895.sum())} / {len(df)}")
    print(f"Cell-hours where fdir changed (>0 -> 0):        {int(fdir_changed.sum())} / {len(df)}")
    print(
        f"Per-cell hours changed: min={int(per_cell_changed.min())}, "
        f"mean={per_cell_changed.mean():.1f}, max={int(per_cell_changed.max())}"
    )
    print(
        f"WBGT impact of 85° cutoff alone: max |delta WBGT| = {np.nanmax(np.abs(wbgt_delta)):.3f} °C, "
        f"min delta = {np.nanmin(wbgt_delta):.3f} °C"
    )
    print(f"Non-convergent NaN count in v001 WBGT: {nan_count}")
    assert nan_count == 0, f"Found {nan_count} NaN WBGT values!"

    df["wbgt_liljegren_degC"] = wbgt_85_C

    # 7. ITEM 5: Open-ocean Monterey Bay shoreline distance, unified zones, and TIGERweb place names
    unique_cells = (
        df[["cell_id", "longitude", "latitude"]]
        .drop_duplicates()
        .sort_values("cell_id")
        .reset_index(drop=True)
    )
    cell_points = [
        {"id": r["cell_id"], "longitude": r["longitude"], "latitude": r["latitude"]}
        for _, r in unique_cells.iterrows()
    ]
    coast_df = sample_distance_to_coast_km(cell_points, cfg).rename(columns={"id": "cell_id"})

    places_df = fetch_tigerweb_places(cfg)
    nearest_names, nearest_dists = [], []
    for _, r in coast_df.iterrows():
        pname, pdist = find_nearest_tiger_place(
            r["longitude"], r["latitude"], places_df, crs=cfg["project"]["crs_analysis"]
        )
        nearest_names.append(pname)
        nearest_dists.append(pdist)
    coast_df["nearest_place"] = nearest_names
    coast_df["nearest_place_dist_km"] = nearest_dists
    coast_df["place_source"] = TIGERWEB_PLACES_SOURCE

    # Merge distance, unified zone, and place onto hourly dataframe
    df = df.merge(
        coast_df[["cell_id", "distance_to_coast_km", "zone", "zone_label", "nearest_place", "nearest_place_dist_km"]],
        on="cell_id",
        how="left",
    )

    # 8. ITEM 4: Per-cell summary (NIOSH REL & RAL for 300 W and 415 W, operator >= matching v000)
    thresholds = get_niosh_thresholds(cfg)
    print("\n--- ITEM 4: PER-CELL 2022 WBGT SUMMARY (OPERATOR: WBGT >= threshold, SAME AS v000_preview) ---")
    print(
        f"Thresholds from config.yaml expected_values_C (asserted == NIOSH equations to 0.1 °C): "
        f"300 W REL={thresholds['rel_300_C']} °C (eq {thresholds['rel_300_eq_C']:.3f}), "
        f"RAL={thresholds['ral_300_C']} °C (eq {thresholds['ral_300_eq_C']:.3f}) | "
        f"415 W REL={thresholds['rel_415_C']} °C (eq {thresholds['rel_415_eq_C']:.3f}), "
        f"RAL={thresholds['ral_415_C']} °C (eq {thresholds['ral_415_eq_C']:.3f})"
    )

    # Check sensitivity between 1-decimal expected_values_C and unrounded NIOSH equations
    day_df_all = df[df["is_daylight"]]
    for label, col_exp, col_eq in [
        ("REL 300W", thresholds["rel_300_C"], thresholds["rel_300_eq_C"]),
        ("RAL 300W", thresholds["ral_300_C"], thresholds["ral_300_eq_C"]),
        ("REL 415W", thresholds["rel_415_C"], thresholds["rel_415_eq_C"]),
        ("RAL 415W", thresholds["ral_415_C"], thresholds["ral_415_eq_C"]),
    ]:
        c_exp = int((day_df_all["wbgt_liljegren_degC"] >= col_exp).sum())
        c_eq = int((day_df_all["wbgt_liljegren_degC"] >= col_eq).sum())
        print(f"  Total daylight cell-hrs >= {label}: rounded({col_exp})={c_exp}, exact_eq({col_eq:.3f})={c_eq} (diff={c_eq - c_exp:+d})")

    summary_rows = []
    for _, crow in coast_df.sort_values(["distance_to_coast_km", "cell_id"]).iterrows():
        cid = crow["cell_id"]
        cdf = df[df["cell_id"] == cid]
        day_cdf = cdf[cdf["is_daylight"]]
        eve_cdf = cdf[cdf["time_local"].dt.hour.isin([19, 20])]

        max_idx = cdf["wbgt_liljegren_degC"].idxmax()
        max_row = cdf.loc[max_idx]

        summary_rows.append(
            {
                "cell_id": cid,
                "nearest_place": crow["nearest_place"],
                "nearest_place_dist_km": crow["nearest_place_dist_km"],
                "distance_to_coast_km": crow["distance_to_coast_km"],
                "zone": crow["zone"],
                "zone_label": crow["zone_label"],
                "latitude": round(float(crow["latitude"]), 3),
                "longitude": round(float(crow["longitude"]), 3),
                "max_wbgt_degC": round(float(max_row["wbgt_liljegren_degC"]), 2),
                "max_wbgt_local_time": str(max_row["time_local"]),
                "max_wbgt_local_hour": int(max_row["time_local"].hour),
                "exceed_19_20_rel_415": int((eve_cdf["wbgt_liljegren_degC"] >= thresholds["rel_415_C"]).sum()),
                "exceed_19_20_ral_415": int((eve_cdf["wbgt_liljegren_degC"] >= thresholds["ral_415_C"]).sum()),
                "daylight_hrs_rel_300W": int((day_cdf["wbgt_liljegren_degC"] >= thresholds["rel_300_C"]).sum()),
                "daylight_hrs_ral_300W": int((day_cdf["wbgt_liljegren_degC"] >= thresholds["ral_300_C"]).sum()),
                "daylight_hrs_rel_415W": int((day_cdf["wbgt_liljegren_degC"] >= thresholds["rel_415_C"]).sum()),
                "daylight_hrs_ral_415W": int((day_cdf["wbgt_liljegren_degC"] >= thresholds["ral_415_C"]).sum()),
                "operator": ">=",
                "status": "unvalidated preview v001: mid-hour zenith (t-30m), fdir=0 >85 deg, no CIMIS validation",
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    print("\nPer-cell WBGT summary (sorted by distance_to_coast_km):")
    display_cols = [
        "cell_id",
        "nearest_place",
        "distance_to_coast_km",
        "zone",
        "max_wbgt_degC",
        "max_wbgt_local_hour",
        "exceed_19_20_rel_415",
        "exceed_19_20_ral_415",
        "daylight_hrs_rel_300W",
        "daylight_hrs_ral_300W",
        "daylight_hrs_rel_415W",
        "daylight_hrs_ral_415W",
    ]
    print(summary_df[display_cols].to_string(index=False))

    print("\nWeather cells per unified provisional distance band:")
    band_counts = summary_df.groupby("zone")["cell_id"].count().reindex(ZONE_ORDER, fill_value=0)
    for z in ZONE_ORDER:
        print(f"  {ZONE_LABELS[z]}: {int(band_counts[z])} cells")
    assert (band_counts > 0).all(), "One or more distance bands have 0 weather cells!"

    # 9. Save outputs to outputs/m2_wbgt/v001/
    parquet_out = out_dir / "weather_wbgt_2022.parquet"
    csv_out = out_dir / "cell_wbgt_summary_2022.csv"
    plot_out = out_dir / "wbgt_timeseries_3cells.png"

    df.to_parquet(parquet_out, index=False)
    summary_df.to_csv(csv_out, index=False)
    print(f"\nSaved Parquet ({len(df)} rows) to: {parquet_out}")
    print(f"Saved summary CSV to: {csv_out}")

    render_3cell_plot(df, summary_df, thresholds, plot_out)
    print(f"\nM2 v001 completed cleanly in {time.time() - t_start:.1f}s.")


if __name__ == "__main__":
    main()
