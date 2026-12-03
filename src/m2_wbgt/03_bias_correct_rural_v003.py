"""Module 2 Step 8 (v003): Rural-Exponent Grid WBGT & Station-Referenced Bias Correction (2022).

Purpose:
    Implements Denise's approved Module 2 Step 8 protocol in a single fixed pass (no post-hoc tuning):
    1. Prints four transparency audits without modifying v001 physics: RH/esat formulas, solar zenith
       function + Salinas 2022-06-21 sanity check vs NOAA, Erbs S0/E0 constants, and core Liljegren
       globe & wet-bulb solver lines in thermofeel/liljegren.py.
    2. Recomputes 2022 hourly WBGT across all 13 ERA5-Land cells using verified EPA ISC3 / Liljegren
       RURAL_EXP ([0.07, 0.07, 0.10, 0.15, 0.35, 0.55]) with the 0.62 m/s 10 m floor and 0.13 m/s
       2 m floor, calling thermofeel.liljegren.wbgt directly (identical path to CIMIS stations).
    3. Computes mean offsets (grid - station) by month x local_hour for both WBGT and air temperature
       at the 4 active 2022 CIMIS stations (209, 129, 116, 214), pooling bins with n < 10 to each
       station's hour-of-day mean.
    4. Assigns each of the 13 ERA5-Land cells its nearest active CIMIS station's offsets (EPSG:3310)
       and writes corrected (= grid - offset; station-referenced irrigated-grass primary) alongside
       uncorrected (= upper bound) columns to outputs/m2_wbgt/v003/weather_wbgt_2022.parquet.
    5. Evaluates in-sample and leave-one-station-out (LOSO, nearest OTHER active station) shift-hour
       (07:00-15:00 PDT) WBGT/T2m residuals, 415 W REL/RAL hits/misses/false alarms, and Sep 4-9
       heat-wave residuals separately (noting non-stationarity under-correction of extremes).
    6. Compares shift-hour season exceedance hours per cell (300 W & 415 W REL/RAL) across v001
       (urban uncorrected), v003 rural uncorrected (upper bound), and v003 rural corrected
       (station-referenced primary), and renders 2 summary figures.

Inputs (read-only; v001 and v002 are never modified):
    - config.yaml
    - outputs/m2_wbgt/v001/weather_wbgt_2022.parquet
    - outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv
    - outputs/m2_wbgt/v002/cimis_hourly_2022.parquet
    - outputs/m2_wbgt/v002/cimis_station_metadata_2022.csv

Outputs (outputs/m2_wbgt/v003/):
    - weather_wbgt_2022.parquet (gitignored; retains v001, v003 rural uncorrected, v003 rural corrected)
    - cell_to_station_mapping_2022.csv
    - month_hour_offsets_2022.csv
    - bias_correction_validation_2022.csv
    - heatwave_sep4_9_residuals_2022.csv
    - cell_exceedance_comparison_3versions_2022.csv
    - fig1_wbgt_before_after_correction.png
    - fig2_exceedance_hours_by_cell_3versions.png

How to run:
    .venv\\Scripts\\python src/m2_wbgt/03_bias_correct_rural_v003.py

TDD Section:
    Implements §4.2 Module 2 Step 8, §6 (methods evolution), and §7.2 (bias correction & LOSO check).
"""

import inspect
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import thermofeel as tf
import thermofeel.liljegren as tf_liljegren
from pyproj import Transformer

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import load_config
from src.m2_wbgt.run_wbgt_v001 import (
    compute_erbs_fdir,
    compute_solar_zenith,
    get_niosh_thresholds,
)


# ===== SECTION 1: Physics & Formula Transparency Audit (Print Only, No Code Changes) =====
# Prints exact RH/esat formulas, Spencer 1971 solar zenith + Salinas 2022-06-21 check vs NOAA,
# Erbs S0/E0 constants, and Liljegren core globe & wet-bulb solver lines in thermofeel.

def print_physics_transparency_audits(tz_local: str) -> None:
    """Print the 4 requested physics/source audits without changing any underlying formulas."""
    print("\n" + "=" * 78)
    print("PHYSICS & FORMULA TRANSPARENCY AUDIT (PRINT ONLY, NO CODE CHANGES)")
    print("=" * 78)

    # (1) RH / saturation vapour pressure formula and constants
    print("\n--- AUDIT (1): RH & SATURATION VAPOUR PRESSURE FORMULAS ---")
    rh_file = inspect.getsourcefile(tf.calculate_relative_humidity_percent)
    rh_lines, rh_start = inspect.getsourcelines(tf.calculate_relative_humidity_percent)
    print(f"thermofeel RH entry: {rh_file} (lines {rh_start}-{rh_start + len(rh_lines) - 1})")
    for i, ln in enumerate(rh_lines):
        if i < 6 or "return" in ln or "svp" in ln or "vapour" in ln or "es" in ln or "=" in ln:
            print(f"  L{rh_start + i}: {ln}", end="")
    if hasattr(tf, "calculate_saturation_vapour_pressure"):
        svp_file = inspect.getsourcefile(tf.calculate_saturation_vapour_pressure)
        svp_lines, svp_start = inspect.getsourcelines(tf.calculate_saturation_vapour_pressure)
        print(f"thermofeel SVP helper: {svp_file} (lines {svp_start}-{svp_start + len(svp_lines) - 1})")
        for i, ln in enumerate(svp_lines):
            if i < 4 or "return" in ln or "exp" in ln or "=" in ln:
                print(f"  L{svp_start + i}: {ln}", end="")
    lil_file = inspect.getsourcefile(tf_liljegren)
    lil_all = Path(lil_file).read_text(encoding="utf-8").splitlines()
    print(f"Liljegren internal esat (Buck 1981): {lil_file} (lines 74-78)")
    for lineno in range(74, 79):
        print(f"  L{lineno}: {lil_all[lineno - 1]}")

    # (2) Solar zenith function + Salinas 2022-06-21 sanity check vs NOAA (~13:07 PDT, ~76.8 deg)
    print("\n--- AUDIT (2): SOLAR ZENITH FUNCTION & SALINAS 2022-06-21 SANITY CHECK ---")
    sz_file = inspect.getsourcefile(compute_solar_zenith)
    sz_lines, sz_start = inspect.getsourcelines(compute_solar_zenith)
    print(f"Function: compute_solar_zenith in {sz_file} (lines {sz_start}-{sz_start + len(sz_lines) - 1})")
    print("Formulas: Spencer (1971) Fourier series for declination & equation of time + Duffie & Beckman (2013) spherical hour angle.")
    # Evaluate 1-minute grid on 2022-06-21 PDT for Salinas (36.6777 N, -121.6555 W)
    salinas_lat, salinas_lon = 36.6777, -121.6555
    times_pdt = pd.date_range("2022-06-21 00:00:00", "2022-06-21 23:59:00", freq="min", tz=tz_local)
    times_utc = times_pdt.tz_convert("UTC")
    cos_sza_s, sza_s = compute_solar_zenith(
        pd.Series(times_utc),
        np.full(len(times_utc), salinas_lon, dtype=float),
        np.full(len(times_utc), salinas_lat, dtype=float),
        offset_minutes=0.0,
    )
    min_idx = int(np.argmin(sza_s))
    noon_pdt = times_pdt[min_idx]
    min_sza = float(sza_s[min_idx])
    max_elev = 90.0 - min_sza
    print(
        f"Salinas ({salinas_lat:.4f}°N, {salinas_lon:.4f}°W) on 2022-06-21 (1-min check):\n"
        f"  Computed solar noon:    {noon_pdt.strftime('%H:%M PDT')} (NOAA benchmark: ~13:07 PDT)\n"
        f"  Computed min zenith:    {min_sza:.2f}° -> max elevation: {max_elev:.2f}° (NOAA benchmark: ~76.8°)"
    )

    # (3) S0 and E0 in Erbs clearness index
    print("\n--- AUDIT (3): ERBS CLEARNESS INDEX S0 & E0 CONSTANTS ---")
    erbs_file = inspect.getsourcefile(compute_erbs_fdir)
    erbs_lines, erbs_start = inspect.getsourcelines(compute_erbs_fdir)
    print(f"Function: compute_erbs_fdir in {erbs_file} (lines {erbs_start}-{erbs_start + len(erbs_lines) - 1})")
    for i, ln in enumerate(erbs_lines):
        lineno = erbs_start + i
        if 141 <= lineno <= 158:
            print(f"  L{lineno}: {ln}", end="")
    print(
        "  S0 = 1361.0 W/m^2 (TSI); E0 = 1.0 (Earth-Sun eccentricity correction not applied in v001/v002; "
        "actual Spencer 1971 E0 spans 0.967 in early July to 1.015 on Oct 31, i.e., -3.3% to +1.5%)."
    )

    # (4) Core globe-temperature and natural-wet-bulb lines in thermofeel/liljegren.py
    print("\n--- AUDIT (4): CORE GLOBE & NATURAL WET-BULB SOLVER LINES (thermofeel/liljegren.py) ---")
    print(f"Source: {lil_file}")
    print("  [solve_globe energy balance, L170-186]:")
    for lineno in range(170, 187):
        print(f"  L{lineno}: {lil_all[lineno - 1]}")
    print("  [solve_wetbulb energy balance, L217-240]:")
    for lineno in range(217, 241):
        print(f"  L{lineno}: {lil_all[lineno - 1]}")
    print("  [wbgt combination, L305-314]:")
    for lineno in range(305, len(lil_all) + 1):
        print(f"  L{lineno}: {lil_all[lineno - 1]}")


# ===== SECTION 2: Rural-Exponent 2 m Wind & Statistical Helpers =====

def compute_wind_2m_rural(
    va_10m_mps: np.ndarray,
    cossza: np.ndarray,
    ssrd_w_m2: np.ndarray,
    min_wind_10m: float,
    rural_exp: np.ndarray,
    min_wind_2m: float,
) -> np.ndarray:
    """Scale 10 m wind [m/s] to 2 m using KNMI 0.62 m/s floor, LSRDT + RURAL_EXP, and 0.13 m/s floor.

    Args:
        va_10m_mps (np.ndarray): ERA5-Land 10 m wind speed [m/s].
        cossza (np.ndarray): Mid-hour cosine of solar zenith angle [dimensionless].
        ssrd_w_m2 (np.ndarray): Downward shortwave radiation [W/m^2].
        min_wind_10m (float): Minimum 10 m wind floor [m/s] (0.62 from config.yaml).
        rural_exp (np.ndarray): Length-6 Pasquill-Gifford A-F rural power-law exponents from config.yaml.
        min_wind_2m (float): Minimum 2 m wind floor [m/s] (0.13 from config.yaml).

    Returns:
        np.ndarray: 2 m wind speed [m/s] for direct input to thermofeel.liljegren.wbgt.
    """
    va = np.maximum(np.asarray(va_10m_mps, dtype=float), float(min_wind_10m))
    cossza = np.asarray(cossza, dtype=float)
    ssrd = np.asarray(ssrd_w_m2, dtype=float)

    daytime = cossza > 0.0
    col = np.where(
        ssrd >= 925.0,
        0,
        np.where(ssrd >= 675.0, 1, np.where(ssrd >= 175.0, 2, 3)),
    )
    col = np.where(daytime, col, 5)

    row_day = np.where(
        va >= 6.0,
        4,
        np.where(va >= 5.0, 3, np.where(va >= 3.0, 2, np.where(va >= 2.0, 1, 0))),
    )
    row_night = np.where(va >= 2.5, 2, np.where(va >= 2.0, 1, 0))
    row = np.where(daytime, row_day, row_night)

    stability_class = tf_liljegren.LSRDT[row, col]
    exp_arr = rural_exp[stability_class - 1]
    return np.maximum(va * (2.0 / 10.0) ** exp_arr, float(min_wind_2m))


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


# ===== SECTION 3: Month x Local-Hour Offset Computation & Nearest-Station Mapping =====

def compute_month_hour_offsets(
    paired_df: pd.DataFrame,
    min_bin_n: int,
) -> pd.DataFrame:
    """Compute mean (grid - station) offsets by station x month x local_hour for WBGT and T2m.

    Bins with n < min_bin_n fall back to that station's seasonal hour-of-day mean.

    Args:
        paired_df (pd.DataFrame): Lag-0 paired season dataframe (4 active stations x 4,416 hrs).
        min_bin_n (int): Minimum valid sample count per (station, month, hour) bin (10 from config.yaml).

    Returns:
        pd.DataFrame: 576-row offset table (4 stations x 6 months x 24 local hours).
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


# ===== SECTION 4: Validation Figures (2 Clean Publication-Grade Figures) =====

def render_fig1_before_after(
    shift_paired: pd.DataFrame,
    rel_c: float,
    ral_c: float,
    out_path: Path,
) -> None:
    """Render 3-panel pooled shift-hour WBGT scatter: Uncorrected vs In-Sample vs LOSO Corrected."""
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 6.1), sharex=True, sharey=True, dpi=200)
    panels = [
        (
            "wbgt_rural_uncorrected_degC",
            "Before: v003 Rural Uncorrected\n(Upper Bound — Plastic-Mulch Sensitivity)",
            "#d95f02",
        ),
        (
            "wbgt_insample_corrected_degC",
            "After: v003 Rural Corrected (In-Sample)\n(Station-Referenced / Irrigated Grass — Primary)",
            "#1b9e77",
        ),
        (
            "wbgt_loso_corrected_degC",
            "After: v003 Rural Corrected (LOSO)\n(Nearest OTHER Station — Spatial Transfer Check)",
            "#2b8cbe",
        ),
    ]

    is_hw = shift_paired["is_heatwave"].to_numpy()
    obs = shift_paired["wbgt_station_C"].to_numpy()

    for ax, (col, title, color) in zip(axes, panels):
        grid = shift_paired[col].to_numpy()
        valid = np.isfinite(grid) & np.isfinite(obs)
        normal = valid & (~is_hw)
        hw = valid & is_hw

        ax.scatter(obs[normal], grid[normal], s=8, alpha=0.28, color=color, edgecolors="none", label="Regular shift hrs (07–15 PDT)")
        ax.scatter(obs[hw], grid[hw], s=18, alpha=0.85, color="#b30000", marker="^", edgecolors="white", linewidths=0.25, label="Sep 4–9 heat wave")

        ax.plot([5, 33], [5, 33], color="#222222", linewidth=1.2, label="1:1 line")
        ax.axvline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1)
        ax.axhline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1, label=f"Heavy RAL ({ral_c:.1f} °C)")
        ax.axvline(rel_c, color="#99000d", linestyle="--", linewidth=1.1)
        ax.axhline(rel_c, color="#99000d", linestyle="--", linewidth=1.1, label=f"Heavy REL ({rel_c:.1f} °C)")

        n, b, rmse, r = calc_stats(grid, obs)
        _, b_hw, rmse_hw, _ = calc_stats(grid[hw], obs[hw])
        ax.text(
            0.03,
            0.97,
            f"All shift n = {n:,}\n"
            f"Bias = {b:+.2f} °C | RMSE = {rmse:.2f} °C\n"
            f"r = {r:.3f}\n"
            f"Sep 4–9 HW bias = {b_hw:+.2f} °C",
            transform=ax.transAxes,
            va="top",
            ha="left",
            fontsize=8.3,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", alpha=0.92, edgecolor="#cccccc"),
        )
        ax.set_title(title, fontsize=9.8, fontweight="bold")
        ax.set_xlim(5, 33)
        ax.set_ylim(5, 33)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.set_xlabel("CIMIS Station Liljegren WBGT (°C, 2 m wind)", fontsize=9.2, fontweight="bold")

    axes[0].set_ylabel("ERA5-Land Grid Liljegren WBGT (°C)", fontsize=9.2, fontweight="bold")
    axes[0].legend(loc="lower right", fontsize=7.6, framealpha=0.92)

    fig.suptitle(
        "Hidden Heat M2 v003: Pooled Grid vs CIMIS Station WBGT Before & After Month × Hour Linear-Scaling Correction\n"
        "Shift hours 07:00–15:00 PDT (covering 06:00–15:00), May 1–Oct 31, 2022 (4 active stations); mean offset under-corrects Sep 4–9 extremes",
        fontsize=10.8,
        fontweight="bold",
        y=0.985,
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.90])
    plt.savefig(out_path, dpi=200, bbox_inches="tight", pad_inches=0.18)
    plt.close()


def render_fig2_exceedance_bars(
    exc_df: pd.DataFrame,
    rel_c: float,
    ral_c: float,
    out_path: Path,
) -> None:
    """Render 2-panel grouped bar chart of 415 W REL and RAL shift-hour exceedance hours per cell."""
    df = exc_df.sort_values(["distance_to_coast_km", "cell_id"]).reset_index(drop=True)
    x = np.arange(len(df))
    w = 0.26

    labels = [
        f"{r['cell_id'].replace('cell_', 'C')}\n{r['distance_to_coast_km']:.1f} km\n{r['nearest_place'].replace(' CDP', '').replace(' city', '')[:14]}"
        for _, r in df.iterrows()
    ]

    fig, axes = plt.subplots(2, 1, figsize=(14.5, 8.8), sharex=True, dpi=200)
    specs = [
        (
            f"NIOSH Heavy-Work REL (415 W, WBGT >= {rel_c:.1f} °C) — Shift Hours 07:00–15:00 PDT",
            "v001_rel_415",
            "v003_uncorr_rel_415",
            "v003_corr_rel_415",
        ),
        (
            f"NIOSH Heavy-Work RAL (415 W, WBGT >= {ral_c:.1f} °C) — Shift Hours 07:00–15:00 PDT",
            "v001_ral_415",
            "v003_uncorr_ral_415",
            "v003_corr_ral_415",
        ),
    ]

    for ax, (title, c_v1, c_un, c_co) in zip(axes, specs):
        b1 = ax.bar(x - w, df[c_v1], width=w, color="#8c96c6", edgecolor="#333333", linewidth=0.5, label="v001 Urban Uncorrected (baseline)")
        b2 = ax.bar(x, df[c_un], width=w, color="#e66101", edgecolor="#333333", linewidth=0.5, label="v003 Rural Uncorrected (upper bound: plastic-mulch sensitivity)")
        b3 = ax.bar(x + w, df[c_co], width=w, color="#1b9e77", edgecolor="#333333", linewidth=0.5, label="v003 Rural Corrected (station-referenced / irrigated grass — primary)")

        # Annotate exact integer bar heights cleanly
        ymax = max(10, float(df[[c_v1, c_un, c_co]].to_numpy().max()))
        ax.set_ylim(0, ymax * 1.18)
        for bars in (b1, b2, b3):
            for bar in bars:
                h = int(round(bar.get_height()))
                if h > 0:
                    ax.text(
                        bar.get_x() + bar.get_width() / 2.0,
                        h + ymax * 0.015,
                        str(h),
                        ha="center",
                        va="bottom",
                        fontsize=7.2,
                        color="#222222",
                    )

        # Zone dividers (Coastal <10 km | Mid-Valley 10-20 km | Inland >=20 km)
        n_coast = int((df["zone"] == "coastal").sum())
        n_mid = int((df["zone"] == "mid_valley").sum())
        ax.axvline(n_coast - 0.5, color="#555555", linestyle=":", linewidth=1.2)
        ax.axvline(n_coast + n_mid - 0.5, color="#555555", linestyle=":", linewidth=1.2)
        ax.text(n_coast / 2.0 - 0.5, ymax * 1.10, "Coastal (<10 km)", ha="center", va="top", fontsize=8.5, fontweight="bold", color="#1f78b4")
        ax.text(n_coast + n_mid / 2.0 - 0.5, ymax * 1.10, "Mid-Valley (10–20 km)", ha="center", va="top", fontsize=8.5, fontweight="bold", color="#33a02c")
        ax.text(n_coast + n_mid + (len(df) - n_coast - n_mid) / 2.0 - 0.5, ymax * 1.10, "Inland (>=20 km)", ha="center", va="top", fontsize=8.5, fontweight="bold", color="#b30000")

        ax.set_title(title, fontsize=10.5, fontweight="bold", loc="left")
        ax.set_ylabel("Season Exceedance Hours", fontsize=9.5, fontweight="bold")
        ax.grid(True, axis="y", linestyle=":", alpha=0.55)

    handles, leg_labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        leg_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.935),
        ncol=3,
        fontsize=8.3,
        framealpha=0.95,
    )
    axes[-1].set_xticks(x)
    axes[-1].set_xticklabels(labels, fontsize=8.0)
    axes[-1].set_xlabel("ERA5-Land Grid Cell (ordered by open-ocean Monterey Bay shoreline distance)", fontsize=9.5, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M2 v003: 2022 Season Shift-Hour WBGT Exceedances per Cell Across 3 Model Versions (May 1–Oct 31)\n"
        "Primary = station-referenced (irrigated grass); Rural Uncorrected = upper bound (plastic-mulch beds may run warmer)",
        fontsize=11.0,
        fontweight="bold",
        y=0.99,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.895])
    plt.savefig(out_path, dpi=200)
    plt.close()


# ===== SECTION 5: Main Pipeline Execution =====

def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()

    tz_local = cfg["project"]["timezone_local"]
    crs = cfg["project"]["crs_analysis"]
    year = int(cfg["time"]["prototype_year"])
    expected_hours = int(cfg["time"]["hours_per_season"])
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    thresholds = get_niosh_thresholds(cfg)

    wind_cfg = cfg["module2_wbgt"]["wind_height_m"]
    min_wind_10m = float(wind_cfg["min_wind_10m_mps"])
    rural_exp = np.array(wind_cfg["exponents_A_to_F"], dtype=float)
    min_wind_2m = float(wind_cfg["min_wind_2m_mps"])
    min_bin_n = int(cfg["module2_wbgt"]["bias_correction"]["min_bin_n"])

    # 0. Transparency Audits (print only, no code changes)
    print_physics_transparency_audits(tz_local)

    v001_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v001"
    v002_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v002"
    v003_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v003"
    v003_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load read-only v001 ERA5-Land and v002 CIMIS tables
    era5 = pd.read_parquet(v001_dir / "weather_wbgt_2022.parquet")
    cells_df = pd.read_csv(v001_dir / "cell_wbgt_summary_2022.csv")
    cimis_full = pd.read_parquet(v002_dir / "cimis_hourly_2022.parquet")
    meta_df = pd.read_csv(v002_dir / "cimis_station_metadata_2022.csv")

    era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
    era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
    era5["month"] = era5["time_local"].dt.month
    era5["local_hour"] = era5["time_local"].dt.hour
    era5.rename(columns={"wbgt_liljegren_degC": "wbgt_v001_urban_uncorrected_degC"}, inplace=True)

    cimis_full["time_utc"] = pd.to_datetime(cimis_full["time_utc"], utc=True)
    cimis_full["time_local"] = cimis_full["time_utc"].dt.tz_convert(tz_local)

    active_ids = sorted(cimis_full["station_id"].unique().tolist())
    active_meta = meta_df[meta_df["station_id"].isin(active_ids)].sort_values("distance_to_coast_km").reset_index(drop=True)

    # 2. Step 1: Recompute all 13 ERA5-Land cells with RURAL_EXP via thermofeel.liljegren.wbgt
    print("\n" + "=" * 78)
    print("STEP 1: RECOMPUTE 13-CELL ERA5-LAND WBGT WITH RURAL_EXP (v003)")
    print("=" * 78)
    print(f"Wind config from config.yaml: min_wind_10m={min_wind_10m} m/s -> RURAL_EXP={rural_exp.tolist()} -> min_wind_2m={min_wind_2m} m/s")
    era5["wind_speed_2m_rural_mps"] = compute_wind_2m_rural(
        era5["wind_speed_10m_mps"].to_numpy(),
        era5["cos_sza_mid"].to_numpy(),
        era5["solar_radiation_W_m2"].to_numpy(),
        min_wind_10m=min_wind_10m,
        rural_exp=rural_exp,
        min_wind_2m=min_wind_2m,
    )
    era5["wbgt_rural_uncorrected_degC"] = (
        tf_liljegren.wbgt(
            t2_k=era5["temperature_2m"].to_numpy(dtype=float),
            rh=era5["relative_humidity_pct"].to_numpy(dtype=float),
            pressure=era5["surface_pressure_hPa"].to_numpy(dtype=float),
            speed_2m=era5["wind_speed_2m_rural_mps"].to_numpy(dtype=float),
            ssrd=era5["solar_radiation_W_m2"].to_numpy(dtype=float),
            fdir=era5["direct_beam_fraction"].to_numpy(dtype=float),
            cossza=era5["cos_sza_mid"].to_numpy(dtype=float),
        )
        - 273.15
    )
    nan_rural = int(era5["wbgt_rural_uncorrected_degC"].isna().sum())
    assert nan_rural == 0, f"Found {nan_rural} NaN rural WBGT values!"
    delta_ru = era5["wbgt_rural_uncorrected_degC"] - era5["wbgt_v001_urban_uncorrected_degC"]
    delta_ru_shift = delta_ru[era5["local_hour"].isin(shift_hours)]
    print(
        f"Rural vs Urban WBGT shift across all 57,408 cell-hours: mean = {delta_ru.mean():+.3f} °C, "
        f"min = {delta_ru.min():+.3f} °C, max = {delta_ru.max():+.3f} °C (0 NaNs)"
    )
    print(
        f"Rural vs Urban WBGT shift during shift hours (07-15 PDT): mean = {delta_ru_shift.mean():+.3f} °C, "
        f"min = {delta_ru_shift.min():+.3f} °C, max = {delta_ru_shift.max():+.3f} °C"
    )

    # 3. Step 2: Pair active CIMIS stations, compute unscaled station WBGT, and build month x local_hour offsets
    print("\n" + "=" * 78)
    print("STEP 2: MONTH x LOCAL_HOUR MEAN OFFSETS (GRID - STATION) FOR WBGT & AIR TEMP")
    print("=" * 78)
    cimis_season = cimis_full[cimis_full["in_season_may_oct"]].copy()
    cimis_season = cimis_season.merge(
        active_meta[["station_id", "config_name", "latitude", "longitude", "distance_to_coast_km", "zone", "paired_cell_id", "dist_to_cell_km"]],
        on="station_id",
        how="inner",
    )
    paired = cimis_season.merge(
        era5[
            [
                "cell_id",
                "time_utc",
                "month",
                "local_hour",
                "is_daylight",
                "temperature_2m_degC",
                "surface_pressure_hPa",
                "wind_speed_2m_rural_mps",
                "wbgt_v001_urban_uncorrected_degC",
                "wbgt_rural_uncorrected_degC",
            ]
        ],
        left_on=["paired_cell_id", "time_utc"],
        right_on=["cell_id", "time_utc"],
        how="inner",
    )
    assert len(paired) == len(active_meta) * expected_hours

    # Station WBGT (exact same unscaled 2 m wind path as v002)
    st_cos_sza, st_sza_deg = compute_solar_zenith(
        paired["time_utc"],
        paired["longitude"].to_numpy(dtype=float),
        paired["latitude"].to_numpy(dtype=float),
        offset_minutes=-30.0,
    )
    st_ssrd = np.where(paired["sol_rad_W_m2"].notna(), np.maximum(0.0, paired["sol_rad_W_m2"].to_numpy(dtype=float)), np.nan)
    st_fdir = np.where(
        np.isfinite(st_ssrd),
        compute_erbs_fdir(np.nan_to_num(st_ssrd, nan=0.0), st_cos_sza, st_sza_deg, max_zenith_deg=85.0),
        np.nan,
    )
    valid_st = (
        paired["air_temp_C"].notna()
        & paired["rel_hum_pct"].notna()
        & paired["sol_rad_W_m2"].notna()
        & paired["wind_speed_2m_mps"].notna()
        & paired["surface_pressure_hPa"].notna()
    ).to_numpy()
    st_wbgt = np.full(len(paired), np.nan, dtype=float)
    st_wbgt[valid_st] = (
        tf_liljegren.wbgt(
            t2_k=paired.loc[valid_st, "air_temp_C"].to_numpy(dtype=float) + 273.15,
            rh=np.clip(paired.loc[valid_st, "rel_hum_pct"].to_numpy(dtype=float), 1.0, 100.0),
            pressure=paired.loc[valid_st, "surface_pressure_hPa"].to_numpy(dtype=float),
            speed_2m=paired.loc[valid_st, "wind_speed_2m_mps"].to_numpy(dtype=float),
            ssrd=st_ssrd[valid_st],
            fdir=st_fdir[valid_st],
            cossza=st_cos_sza[valid_st],
        )
        - 273.15
    )
    assert int(np.isnan(st_wbgt[valid_st]).sum()) == 0
    paired["wbgt_station_C"] = st_wbgt

    # Sanity assertion: reproduce exact v002 station shift-hour 415 W exceedance counts (41 REL, 451 RAL)
    sh_check = paired[paired["local_hour"].isin(shift_hours)]
    st_rel_cnt = int((sh_check["wbgt_station_C"] >= thresholds["rel_415_C"]).sum())
    st_ral_cnt = int((sh_check["wbgt_station_C"] >= thresholds["ral_415_C"]).sum())
    assert st_rel_cnt == 41 and st_ral_cnt == 451, f"Station exceedance mismatch vs v002: REL={st_rel_cnt}, RAL={st_ral_cnt}"
    print(f"Verified exact v002 station WBGT match (shift-hr 415 W exceedances: REL={st_rel_cnt}, RAL={st_ral_cnt}).")

    offsets_df = compute_month_hour_offsets(paired, min_bin_n=min_bin_n)
    offsets_df.to_csv(v003_dir / "month_hour_offsets_2022.csv", index=False)

    print(
        f"Month x local_hour bins (4 stations x 6 months x 24 hrs = {len(offsets_df)} bins): "
        f"n_wbgt min={int(offsets_df['n_wbgt'].min())}, max={int(offsets_df['n_wbgt'].max())}, "
        f"pooled_fallback(n<{min_bin_n})={int(offsets_df['wbgt_used_fallback'].sum())} | "
        f"n_temp min={int(offsets_df['n_temp'].min())}, max={int(offsets_df['n_temp'].max())}, "
        f"pooled_fallback(n<{min_bin_n})={int(offsets_df['temp_used_fallback'].sum())}"
    )

    # Print compact station x month mean shift-hour (07-15 PDT) offsets & min bin n
    shift_off = offsets_df[offsets_df["local_hour"].isin(shift_hours)]
    wbgt_piv = shift_off.pivot_table(index=["station_id", "config_name"], columns="month", values="wbgt_offset_C", aggfunc="mean").round(2)
    temp_piv = shift_off.pivot_table(index=["station_id", "config_name"], columns="month", values="temp_offset_C", aggfunc="mean").round(2)
    n_piv = shift_off.pivot_table(index=["station_id", "config_name"], columns="month", values="n_wbgt", aggfunc="min")
    print("\nMean shift-hour (07-15 PDT) WBGT offset (grid_rural - station, °C) by station x month:")
    print(wbgt_piv.to_string())
    print("\nMean shift-hour (07-15 PDT) Air Temp offset (grid - station, °C) by station x month:")
    print(temp_piv.to_string())
    print("\nMinimum valid n per shift-hour bin (n_wbgt) by station x month:")
    print(n_piv.to_string())

    # 4. Step 3 & 4: Assign nearest active station (EPSG:3310) to all 13 ERA5-Land cells & apply correction
    print("\n" + "=" * 78)
    print("STEP 3 & 4: CELL -> NEAREST ACTIVE STATION MAPPING (EPSG:3310) & BIAS CORRECTION")
    print("=" * 78)
    cell_map = map_cells_to_nearest_station(cells_df, active_meta, crs)
    cell_map.to_csv(v003_dir / "cell_to_station_mapping_2022.csv", index=False)
    print(cell_map.to_string(index=False))

    era5 = era5.merge(
        cell_map[["cell_id", "assigned_station_id", "assigned_station_name", "dist_cell_to_station_km"]],
        on="cell_id",
        how="left",
    )
    era5 = era5.merge(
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
    era5["wbgt_rural_corrected_degC"] = era5["wbgt_rural_uncorrected_degC"] - era5["wbgt_offset_C"]
    era5["temperature_2m_corrected_degC"] = era5["temperature_2m_degC"] - era5["temp_offset_C"]
    assert not era5[["wbgt_rural_corrected_degC", "temperature_2m_corrected_degC"]].isna().any().any(), "Null corrected values!"

    parquet_out = v003_dir / "weather_wbgt_2022.parquet"
    era5.to_parquet(parquet_out, index=False)
    print(f"\nSaved v003 hourly Parquet ({len(era5)} rows, uncorrected + corrected WBGT & T2m) -> {parquet_out}")

    # 5. Step 5: In-Sample & Leave-One-Station-Out (LOSO) Checks + Sep 4-9 Heat-Wave Residuals
    print("\n" + "=" * 78)
    print("STEP 5: IN-SAMPLE & LEAVE-ONE-STATION-OUT (LOSO) VALIDATION + HEAT-WAVE RESIDUALS")
    print("=" * 78)

    # Determine nearest OTHER active station (EPSG:3310) for each active station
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
        print(f"  LOSO donor: Station {sid} ({srow['config_name']}) <- Station {other['station_id']} ({other['config_name']}, {dists[j]:.2f} km)")

    # Attach in-sample and LOSO offsets onto paired station dataframe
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
    val_rows: List[Dict[str, Any]] = []
    modes = [
        ("v003_rural_uncorrected", "wbgt_rural_uncorrected_degC", "temperature_2m_degC"),
        ("v003_insample_corrected", "wbgt_insample_corrected_degC", "temp_insample_corrected_degC"),
        ("v003_loso_corrected", "wbgt_loso_corrected_degC", "temp_loso_corrected_degC"),
    ]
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
    val_df.to_csv(v003_dir / "bias_correction_validation_2022.csv", index=False)
    print("\nShift-hour (07:00-15:00 PDT) WBGT & Air Temp validation — Uncorrected vs In-Sample vs LOSO:")
    print(val_df.to_string(index=False))

    # Heat-wave Sep 4-9 residuals separately (shift & daylight)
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
    hw_df = pd.DataFrame(hw_rows)
    hw_df.to_csv(v003_dir / "heatwave_sep4_9_residuals_2022.csv", index=False)
    print("\nSep 4-9, 2022 Heat-Wave Residuals (demonstrating mean-offset under-correction of extremes):")
    print(hw_df[hw_df["window"] == "heatwave_sep4_9_shift_07_15"].to_string(index=False))

    # 6. Step 6: Season Exceedance Hours per Cell (Shift 07-15 PDT; 300 W & 415 W REL/RAL; 3 Versions)
    print("\n" + "=" * 78)
    print("STEP 6: SEASON SHIFT-HOUR (07-15 PDT) EXCEEDANCES PER CELL — 3 VERSIONS")
    print("=" * 78)
    era5_shift = era5[era5["local_hour"].isin(shift_hours)]
    exc_rows: List[Dict[str, Any]] = []
    for _, cm in cell_map.iterrows():
        cid = cm["cell_id"]
        sub = era5_shift[era5_shift["cell_id"] == cid]
        row: Dict[str, Any] = {
            "cell_id": cid,
            "nearest_place": cm["nearest_place"],
            "distance_to_coast_km": cm["cell_coast_km"],
            "zone": cm["cell_zone"],
            "assigned_station_id": int(cm["assigned_station_id"]),
        }
        for prefix, col in [
            ("v001", "wbgt_v001_urban_uncorrected_degC"),
            ("v003_uncorr", "wbgt_rural_uncorrected_degC"),
            ("v003_corr", "wbgt_rural_corrected_degC"),
        ]:
            vals = sub[col].to_numpy()
            row[f"{prefix}_rel_300"] = int(np.sum(vals >= thresholds["rel_300_C"]))
            row[f"{prefix}_ral_300"] = int(np.sum(vals >= thresholds["ral_300_C"]))
            row[f"{prefix}_rel_415"] = int(np.sum(vals >= thresholds["rel_415_C"]))
            row[f"{prefix}_ral_415"] = int(np.sum(vals >= thresholds["ral_415_C"]))
        exc_rows.append(row)

    exc_df = pd.DataFrame(exc_rows)
    exc_df.to_csv(v003_dir / "cell_exceedance_comparison_3versions_2022.csv", index=False)
    print(exc_df.to_string(index=False))

    # Cal/OSHA 95 F (35.0 C) air-temp shift-hour check (uncorrected vs corrected)
    t95_c = (95.0 - 32.0) * 5.0 / 9.0
    t_uncorr_95 = int((era5_shift["temperature_2m_degC"] >= t95_c).sum())
    t_corr_95 = int((era5_shift["temperature_2m_corrected_degC"] >= t95_c).sum())
    print(
        f"\nCal/OSHA §3395 air-temp >= 95°F (35.0°C) shift cell-hours (13 cells): "
        f"uncorrected={t_uncorr_95} (max {era5_shift['temperature_2m_degC'].max():.2f} °C), "
        f"station-referenced corrected={t_corr_95} (max {era5_shift['temperature_2m_corrected_degC'].max():.2f} °C)"
    )

    # 7. Render both figures
    render_fig1_before_after(
        shift_paired,
        thresholds["rel_415_C"],
        thresholds["ral_415_C"],
        v003_dir / "fig1_wbgt_before_after_correction.png",
    )
    render_fig2_exceedance_bars(
        exc_df,
        thresholds["rel_415_C"],
        thresholds["ral_415_C"],
        v003_dir / "fig2_exceedance_hours_by_cell_3versions.png",
    )

    print(f"\nSaved all v003 outputs (Parquet, 5 CSVs, 2 PNGs) -> {v003_dir}")
    print(f"M2 v003 completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
