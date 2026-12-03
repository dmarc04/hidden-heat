"""Module 2 Steps 6b-7 (v002): Validate 2022 ERA5-Land Weather & WBGT Against CIMIS Stations.

Purpose:
    Validates unvalidated Module 2 v001 ERA5-Land hourly weather inputs and Liljegren WBGT
    against active 2022 CIMIS stations (209 Watsonville West II, 129 Pajaro, 116 Salinas North,
    214 Salinas South II; station 19 Castroville disconnected 2019-11-20). Performs spatial
    pairing and open-ocean shoreline distance calculation, PST->PDT hour-ending alignment and
    lag -2..+2 h solar cross-correlation, input bias/RMSE (T, RH, dewpoint, solar, 2 m wind
    under URBAN_EXP vs diagnostic RURAL_EXP, plus Sep 4-9 heat wave), unscaled 2 m station
    WBGT computation via thermofeel.liljegren.wbgt, NIOSH 415 W REL/RAL exceedance agreement,
    evaluation of the pre-set +/-1.0 degC shift-hour rule (pooled and per station), and
    renders 4 validation figures in outputs/m2_wbgt/v002/.

Inputs:
    - config.yaml: project, time, module2_wbgt, module3_rules (thresholds + shift hours [7..15]).
    - outputs/m2_wbgt/v001/weather_wbgt_2022.parquet (read-only; v001 is never modified).
    - outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv (read-only).
    - outputs/m2_wbgt/v002/cimis_station_metadata_raw_2022.csv (from Step 6a).
    - outputs/m2_wbgt/v002/cimis_hourly_2022.parquet (from Step 6a).
    - Earth Engine: ESA/WorldCover/v200 (open-ocean shoreline distance via src/common/zones.py).

Outputs (outputs/m2_wbgt/v002/):
    - cimis_station_metadata_2022.csv
    - solar_lag_correlation_2022.csv
    - input_bias_summary_2022.csv
    - hourly_bias_by_hour_2022.csv
    - wbgt_validation_summary_2022.csv
    - fig1_input_bias_by_hour.png
    - fig2_wbgt_scatter_by_station.png
    - fig3_clearsky_radiation_alignment.png
    - fig4_stations_and_era5_cells_map.png

How to run:
    .venv\\Scripts\\python src/m2_wbgt/02_validate_era5_vs_cimis.py

TDD Section:
    Implements §4.2 Module 2 Steps 6-7 and §7.2 (Weather and WBGT validation against CIMIS).
"""

import inspect
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import geopandas as gpd
import matplotlib.dates as mdates
import matplotlib.patches as mpatches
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
from src.common.ee_init import init_ee
from src.common.zones import (
    ZONE_LABELS,
    get_open_ocean_polygon_3310,
    sample_distance_to_coast_km,
)
from src.m2_wbgt.run_wbgt_v001 import (
    compute_erbs_fdir,
    compute_solar_zenith,
    get_niosh_thresholds,
)


# ===== SECTION 1: Wind Exponent Reference Audit & Diagnostic 2 m Wind Helper =====
# Prints exact thermofeel URBAN_EXP lines (confirming RURAL_EXP is absent from thermofeel),
# cites Liljegren et al. (2008) reference C code for RURAL_EXP, and computes both 2 m winds.

LILJEGREN_REF_URL = "https://github.com/mdljts/wbgt/blob/master/src/wbgt.c#L843-L858"
LILJEGREN_REF_RAW_URL = "https://raw.githubusercontent.com/mdljts/wbgt/master/src/wbgt.c"
# Exact U.S. EPA / Liljegren et al. (2008) rural stability exponents (classes A-F), wbgt.c L846:
#   rural_exp[6] = { 0.07, 0.07, 0.10, 0.15, 0.35, 0.55 }
RURAL_EXP = np.array([0.07, 0.07, 0.10, 0.15, 0.35, 0.55], dtype=float)


def print_wind_exponent_audit() -> None:
    """Print exact URBAN_EXP lines in thermofeel and confirm RURAL_EXP source."""
    print("\n--- WIND EXPONENT SOURCE AUDIT (URBAN_EXP vs RURAL_EXP) ---")
    src_file = inspect.getsourcefile(tf_liljegren)
    all_lines = Path(src_file).read_text(encoding="utf-8").splitlines()
    print(f"thermofeel liljegren module: {src_file}")
    for lineno in range(69, 73):
        print(f"  L{lineno}: {all_lines[lineno - 1]}")
    for lineno in (274, 275, 276):
        print(f"  L{lineno}: {all_lines[lineno - 1]}")

    rural_hits = [
        (i + 1, ln) for i, ln in enumerate(all_lines) if "rural" in ln.lower()
    ]
    print(f"Occurrences of 'rural' / RURAL_EXP in thermofeel/liljegren.py: {len(rural_hits)}")
    print(
        f"Diagnostic RURAL_EXP source (opened & verified): {LILJEGREN_REF_URL}\n"
        '  L845: double urban_exp[6] = { 0.15, 0.15, 0.20, 0.25, 0.30, 0.30 },\n'
        '  L846:        rural_exp[6] = { 0.07, 0.07, 0.10, 0.15, 0.35, 0.55 },'
    )


def compute_era5_wind_2m(
    va_10m_mps: np.ndarray,
    cossza: np.ndarray,
    ssrd_w_m2: np.ndarray,
    exponents: np.ndarray,
) -> np.ndarray:
    """Scale ERA5-Land 10 m wind [m/s] to 2 m using thermofeel's KNMI floor & LSRDT table.

    Args:
        va_10m_mps (np.ndarray): Raw 10 m wind speed [m/s].
        cossza (np.ndarray): Mid-hour cosine of solar zenith angle [dimensionless].
        ssrd_w_m2 (np.ndarray): Downward shortwave radiation [W/m^2].
        exponents (np.ndarray): Length-6 power-law exponent array (URBAN_EXP or RURAL_EXP).

    Returns:
        np.ndarray: Scaled 2 m wind speed [m/s], floored at MIN_SPEED (0.13 m/s).
    """
    # Apply the exact same KNMI 10 m floor (0.62 m/s) that calculate_wbgt_liljegren applies at L783
    va = np.maximum(np.asarray(va_10m_mps, dtype=float), tf_liljegren.MIN_WIND_10M)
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
    exp_arr = exponents[stability_class - 1]
    return np.maximum(va * (2.0 / 10.0) ** exp_arr, tf_liljegren.MIN_SPEED)


# ===== SECTION 2: Spatial Pairing & Open-Ocean Shoreline Distance =====
# Pairs each CIMIS station to its nearest ERA5-Land cell center in EPSG:3310 and computes
# station distance to the open Monterey Bay shoreline via src/common/zones.py.

def pair_stations_to_cells(
    meta_raw: pd.DataFrame,
    cells_df: pd.DataFrame,
    cfg: Dict[str, Any],
) -> pd.DataFrame:
    """Pair each CIMIS station with its nearest ERA5-Land cell and open-ocean shoreline distance.

    Args:
        meta_raw (pd.DataFrame): Raw CIMIS station metadata from Step 6a.
        cells_df (pd.DataFrame): 13 ERA5-Land cells from outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv.
        cfg (Dict[str, Any]): Loaded config.yaml dictionary.

    Returns:
        pd.DataFrame: Enriched station metadata with nearest cell_id, pairing distance [km],
            and shoreline distance [km] / unified zone.
    """
    crs = cfg["project"]["crs_analysis"]
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    cell_x, cell_y = to_3310.transform(
        cells_df["longitude"].to_numpy(dtype=float),
        cells_df["latitude"].to_numpy(dtype=float),
    )
    st_x, st_y = to_3310.transform(
        meta_raw["longitude"].to_numpy(dtype=float),
        meta_raw["latitude"].to_numpy(dtype=float),
    )

    # Open-ocean shoreline distance from shared src/common/zones.py
    st_points = [
        {
            "id": int(r["station_id"]),
            "longitude": float(r["longitude"]),
            "latitude": float(r["latitude"]),
        }
        for _, r in meta_raw.iterrows()
    ]
    coast_df = sample_distance_to_coast_km(st_points, cfg).rename(columns={"id": "station_id"})
    coast_df["station_id"] = coast_df["station_id"].astype(int)

    out = meta_raw.merge(
        coast_df[["station_id", "distance_to_coast_km", "zone", "zone_label"]],
        on="station_id",
        how="left",
    )
    out["easting_3310_m"] = st_x
    out["northing_3310_m"] = st_y

    nearest_cells: List[str] = []
    nearest_dists_km: List[float] = []
    cell_places: List[str] = []
    cell_coast_km: List[float] = []
    cell_zones: List[str] = []

    for sx, sy in zip(st_x, st_y):
        dists_km = np.hypot(cell_x - sx, cell_y - sy) / 1000.0
        idx = int(np.argmin(dists_km))
        crow = cells_df.iloc[idx]
        nearest_cells.append(str(crow["cell_id"]))
        nearest_dists_km.append(round(float(dists_km[idx]), 2))
        cell_places.append(str(crow["nearest_place"]))
        cell_coast_km.append(float(crow["distance_to_coast_km"]))
        cell_zones.append(str(crow["zone"]))

    out["paired_cell_id"] = nearest_cells
    out["dist_to_cell_km"] = nearest_dists_km
    out["paired_cell_place"] = cell_places
    out["paired_cell_coast_km"] = cell_coast_km
    out["paired_cell_zone"] = cell_zones
    return out.sort_values("distance_to_coast_km").reset_index(drop=True)


# ===== SECTION 3: Bias, RMSE, Lag Cross-Correlation & Exceedance Helpers =====

def calc_bias_rmse(grid: np.ndarray, obs: np.ndarray) -> Tuple[int, float, float, float]:
    """Compute valid count, mean bias (grid - obs), RMSE, and Pearson r (vectorized)."""
    mask = np.isfinite(grid) & np.isfinite(obs)
    n = int(mask.sum())
    if n == 0:
        return 0, float("nan"), float("nan"), float("nan")
    diff = grid[mask] - obs[mask]
    bias = float(np.mean(diff))
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    r = float(np.corrcoef(grid[mask], obs[mask])[0, 1]) if n > 2 and np.std(obs[mask]) > 0 else float("nan")
    return n, bias, rmse, r


def compute_solar_lag_table(
    cimis_full: pd.DataFrame,
    era5_df: pd.DataFrame,
    active_meta: pd.DataFrame,
) -> pd.DataFrame:
    """Cross-correlate station solar radiation vs paired ERA5-Land cell at lags -2 to +2 h.

    Lag L shifts station timestamps by -L hours before joining to ERA5-Land timestamp t,
    so lag L compares station(t + L) against grid(t). Expected peak at L = 0 h.
    """
    rows: List[Dict[str, Any]] = []
    lags = [-2, -1, 0, 1, 2]

    for lag in lags:
        pooled_grid: List[np.ndarray] = []
        pooled_obs: List[np.ndarray] = []

        for _, mrow in active_meta.iterrows():
            sid = int(mrow["station_id"])
            cid = str(mrow["paired_cell_id"])
            sdf = cimis_full[cimis_full["station_id"] == sid][["time_utc", "sol_rad_W_m2"]].copy()
            # Shift station time by -lag so station(t + lag) aligns with grid(t)
            sdf["join_time_utc"] = sdf["time_utc"] - pd.to_timedelta(lag, unit="h")

            edf = era5_df[era5_df["cell_id"] == cid][["time_utc", "solar_radiation_W_m2"]]
            merged = edf.merge(sdf[["join_time_utc", "sol_rad_W_m2"]], left_on="time_utc", right_on="join_time_utc", how="inner")

            g = merged["solar_radiation_W_m2"].to_numpy(dtype=float)
            o = merged["sol_rad_W_m2"].to_numpy(dtype=float)
            n, bias, rmse, r = calc_bias_rmse(g, o)
            pooled_grid.append(g)
            pooled_obs.append(o)

            rows.append(
                {
                    "scope": f"Station {sid} ({mrow['config_name']})",
                    "station_id": sid,
                    "lag_hours": lag,
                    "n_pairs": n,
                    "pearson_r": round(r, 5),
                    "bias_W_m2": round(bias, 2),
                    "rmse_W_m2": round(rmse, 2),
                }
            )

        pg = np.concatenate(pooled_grid)
        po = np.concatenate(pooled_obs)
        pn, pbias, prmse, pr = calc_bias_rmse(pg, po)
        rows.append(
            {
                "scope": "POOLED (all 4 active stations)",
                "station_id": 0,
                "lag_hours": lag,
                "n_pairs": pn,
                "pearson_r": round(pr, 5),
                "bias_W_m2": round(pbias, 2),
                "rmse_W_m2": round(prmse, 2),
            }
        )

    return pd.DataFrame(rows)


def exceedance_contingency(
    grid_wbgt: np.ndarray,
    obs_wbgt: np.ndarray,
    threshold_c: float,
) -> Dict[str, Any]:
    """Compute 2x2 exceedance contingency metrics using >= threshold (consistent with v001)."""
    mask = np.isfinite(grid_wbgt) & np.isfinite(obs_wbgt)
    g = grid_wbgt[mask] >= threshold_c
    o = obs_wbgt[mask] >= threshold_c
    hits = int(np.sum(g & o))
    misses = int(np.sum((~g) & o))
    fa = int(np.sum(g & (~o)))
    cn = int(np.sum((~g) & (~o)))
    pod = hits / (hits + misses) if (hits + misses) > 0 else float("nan")
    far = fa / (hits + fa) if (hits + fa) > 0 else float("nan")
    csi = hits / (hits + misses + fa) if (hits + misses + fa) > 0 else float("nan")
    return {
        "n_valid": int(mask.sum()),
        "station_exceed": int(np.sum(o)),
        "grid_exceed": int(np.sum(g)),
        "hits": hits,
        "misses": misses,
        "false_alarms": fa,
        "correct_negatives": cn,
        "POD": round(pod, 3) if np.isfinite(pod) else np.nan,
        "FAR": round(far, 3) if np.isfinite(far) else np.nan,
        "CSI": round(csi, 3) if np.isfinite(csi) else np.nan,
    }


# ===== SECTION 4: Figure Rendering (4 Publication-Quality Validation Figures) =====

STATION_COLORS: Dict[int, str] = {
    209: "#1b9e77",  # Coastal - Watsonville West II
    129: "#2b8cbe",  # Coastal/Pajaro - Pajaro
    116: "#d95f02",  # Mid-Valley - Salinas North
    214: "#b30000",  # Inland - Salinas South II
}


def render_fig1_bias_by_hour(
    hourly_df: pd.DataFrame,
    active_meta: pd.DataFrame,
    shift_hours: List[int],
    out_path: Path,
) -> None:
    """Render 2x2 small multiples of input bias (grid - station) by PDT hour of day."""
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.0), sharex=True, dpi=200)
    panels = [
        ("air_temp_C", "Air Temperature Bias (°C)", "Grid − Station (°C)"),
        ("rel_hum_pct", "Relative Humidity Bias (%)", "Grid − Station (%)"),
        ("sol_rad_W_m2", "Solar Radiation Bias (W/m²)", "Grid − Station (W/m²)"),
        ("wind_2m_urban_mps", "2 m Wind Speed Bias (m/s) [URBAN_EXP vs RURAL_EXP]", "Grid − Station (m/s)"),
    ]

    for ax, (var_key, title, ylabel) in zip(axes.flat, panels):
        # Shaded shift-hour window (hour-ending timestamps 07..15 PDT)
        ax.axvspan(min(shift_hours) - 0.5, max(shift_hours) + 0.5, color="#fff3cd", alpha=0.65, zorder=0, label="Shift window (07–15 PDT)" if var_key == "air_temp_C" else None)
        ax.axhline(0.0, color="#333333", linestyle="--", linewidth=1.0, zorder=1)

        for _, mrow in active_meta.iterrows():
            sid = int(mrow["station_id"])
            sub = hourly_df[(hourly_df["station_id"] == sid) & (hourly_df["variable"] == var_key)].sort_values("local_hour")
            lbl = f"{sid} {mrow['config_name']} ({mrow['distance_to_coast_km']:.1f} km)"
            ax.plot(
                sub["local_hour"],
                sub["bias"],
                color=STATION_COLORS[sid],
                linewidth=1.8,
                marker="o",
                markersize=3.2,
                label=lbl,
            )

        # Bold pooled line
        pool = hourly_df[(hourly_df["station_id"] == 0) & (hourly_df["variable"] == var_key)].sort_values("local_hour")
        ax.plot(pool["local_hour"], pool["bias"], color="#111111", linewidth=2.4, linestyle="-", label="Pooled mean (4 stations)")

        # On wind panel, overlay pooled RURAL_EXP diagnostic line
        if var_key == "wind_2m_urban_mps":
            pool_r = hourly_df[(hourly_df["station_id"] == 0) & (hourly_df["variable"] == "wind_2m_rural_mps")].sort_values("local_hour")
            ax.plot(
                pool_r["local_hour"],
                pool_r["bias"],
                color="#6a3d9a",
                linewidth=2.2,
                linestyle="--",
                label="Pooled RURAL_EXP (diagnostic)",
            )

        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=9.5, fontweight="bold")
        ax.set_xticks(range(0, 24, 3))
        ax.set_xlim(-0.5, 23.5)
        ax.grid(True, linestyle=":", alpha=0.55)
        if var_key in ("air_temp_C", "wind_2m_urban_mps"):
            ax.legend(loc="best", fontsize=7.6, framealpha=0.92)

    for ax in axes[1, :]:
        ax.set_xlabel("Local Hour Ending (PDT, America/Los_Angeles)", fontsize=9.5, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M2 v002: Hourly Input Bias (ERA5-Land Grid − CIMIS Station, May 1–Oct 31, 2022)\n"
        "Shaded band = approved hour-ending shift window (07:00–15:00 PDT, covering 06:00–15:00); CIMIS #19 Castroville inactive since Nov 2019",
        fontsize=11,
        fontweight="bold",
        y=0.985,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    plt.savefig(out_path, dpi=200)
    plt.close()


def render_fig2_wbgt_scatter(
    paired_df: pd.DataFrame,
    active_meta: pd.DataFrame,
    wbgt_summary: pd.DataFrame,
    rel_c: float,
    ral_c: float,
    shift_hours: List[int],
    out_path: Path,
) -> None:
    """Render 2x2 grid vs station WBGT scatter plots with 1:1, REL (26.6), and RAL (23.0) lines."""
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 10.5), sharex=True, sharey=True, dpi=200)

    for ax, (_, mrow) in zip(axes.flat, active_meta.iterrows()):
        sid = int(mrow["station_id"])
        sdf = paired_df[(paired_df["station_id"] == sid) & paired_df["wbgt_station_C"].notna()]
        is_shift = sdf["local_hour"].isin(shift_hours)
        other = sdf[~is_shift]
        shift = sdf[is_shift]

        ax.scatter(
            other["wbgt_station_C"],
            other["wbgt_liljegren_degC"],
            s=7,
            alpha=0.20,
            color="#999999",
            edgecolors="none",
            label="Non-shift hours",
        )
        ax.scatter(
            shift["wbgt_station_C"],
            shift["wbgt_liljegren_degC"],
            s=11,
            alpha=0.55,
            color=STATION_COLORS[sid],
            edgecolors="none",
            label="Shift hours (07–15 PDT)",
        )

        # 1:1 line and NIOSH Heavy (415 W) thresholds
        ax.plot([4, 34], [4, 34], color="#222222", linestyle="-", linewidth=1.2, label="1:1 line")
        ax.axvline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1)
        ax.axhline(ral_c, color="#e6ab02", linestyle="--", linewidth=1.1, label=f"Heavy RAL ({ral_c:.1f} °C)")
        ax.axvline(rel_c, color="#b30000", linestyle="--", linewidth=1.2)
        ax.axhline(rel_c, color="#b30000", linestyle="--", linewidth=1.2, label=f"Heavy REL ({rel_c:.1f} °C)")

        srow = wbgt_summary[wbgt_summary["station_id"] == sid].iloc[0]
        flag_txt = "PASS" if abs(srow["shift_bias_C"]) <= 1.0 else "FLAG (> ±1.0 °C)"
        ax.text(
            0.03,
            0.96,
            f"Shift n = {int(srow['shift_n'])}\n"
            f"Shift bias = {srow['shift_bias_C']:+.2f} °C ({flag_txt})\n"
            f"Shift RMSE = {srow['shift_rmse_C']:.2f} °C\n"
            f"Cell: {mrow['paired_cell_id']} ({mrow['dist_to_cell_km']:.1f} km)",
            transform=ax.transAxes,
            va="top",
            ha="left",
            fontsize=8.3,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", alpha=0.90, edgecolor="#cccccc"),
        )
        ax.set_title(
            f"CIMIS {sid}: {mrow['config_name']} (coast: {mrow['distance_to_coast_km']:.1f} km)",
            fontsize=10,
            fontweight="bold",
        )
        ax.set_xlim(4, 34)
        ax.set_ylim(4, 34)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, linestyle=":", alpha=0.5)

    axes[0, 0].legend(loc="lower right", fontsize=7.6, framealpha=0.92)
    for ax in axes[1, :]:
        ax.set_xlabel("CIMIS Station Liljegren WBGT (°C, unscaled 2 m wind)", fontsize=9.5, fontweight="bold")
    for ax in axes[:, 0]:
        ax.set_ylabel("ERA5-Land v001 Liljegren WBGT (°C)", fontsize=9.5, fontweight="bold")

    fig.suptitle(
        "Hidden Heat M2 v002: Grid vs Station Liljegren WBGT (May 1–Oct 31, 2022)\n"
        "CIMIS stations sit over irrigated grass; ERA5-Land represents ~11 km grid cell average",
        fontsize=11,
        fontweight="bold",
        y=0.985,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    plt.savefig(out_path, dpi=200)
    plt.close()


def render_fig3_clearsky_day(
    paired_df: pd.DataFrame,
    active_meta: pd.DataFrame,
    clear_day_str: str,
    lag0_map: Dict[int, float],
    out_path: Path,
) -> None:
    """Plot clear-sky day diurnal solar radiation curves (CIMIS station vs paired ERA5-Land cell)."""
    day_df = paired_df[paired_df["time_local"].dt.strftime("%Y-%m-%d") == clear_day_str].copy()
    fig, axes = plt.subplots(2, 2, figsize=(13.0, 8.2), sharex=True, sharey=True, dpi=200)

    for ax, (_, mrow) in zip(axes.flat, active_meta.iterrows()):
        sid = int(mrow["station_id"])
        sub = day_df[day_df["station_id"] == sid].sort_values("time_local")
        hrs = sub["local_hour"].to_numpy()
        ax.plot(
            hrs,
            sub["sol_rad_W_m2"],
            color=STATION_COLORS[sid],
            linewidth=2.2,
            marker="o",
            markersize=3.8,
            label=f"CIMIS {sid} observed (PST→PDT hour-ending)",
        )
        ax.plot(
            hrs,
            sub["solar_radiation_W_m2"],
            color="#222222",
            linewidth=1.9,
            linestyle="--",
            marker="s",
            markersize=3.2,
            label=f"ERA5-Land {mrow['paired_cell_id']} (SSRD/3600, preceding hr)",
        )
        peak_obs = float(sub["sol_rad_W_m2"].max())
        peak_grid = float(sub["solar_radiation_W_m2"].max())
        ax.set_title(
            f"CIMIS {sid} ({mrow['config_name']}) vs {mrow['paired_cell_id']} | Season lag-0 r = {lag0_map[sid]:.4f}",
            fontsize=9.5,
            fontweight="bold",
        )
        ax.text(
            0.03,
            0.94,
            f"Day peak: Station {peak_obs:.0f} vs Grid {peak_grid:.0f} W/m²",
            transform=ax.transAxes,
            va="top",
            fontsize=8.2,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.88, edgecolor="#cccccc"),
        )
        ax.set_xlim(0, 23)
        ax.set_xticks(range(0, 24, 3))
        ax.set_ylim(-25, 1260)
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.legend(loc="upper right", fontsize=7.5, framealpha=0.92)

    for ax in axes[1, :]:
        ax.set_xlabel("Local Hour Ending (PDT, America/Los_Angeles)", fontsize=9.5, fontweight="bold")
    for ax in axes[:, 0]:
        ax.set_ylabel("Downward Shortwave Radiation (W/m²)", fontsize=9.5, fontweight="bold")

    fig.suptitle(
        f"Hidden Heat M2 v002: Clear-Sky Solar Radiation Alignment Verification ({clear_day_str} PDT)\n"
        "Confirms lag = 0 h alignment between CIMIS PST hour-ending (converted to PDT) and ERA5-Land preceding-hour SSRD",
        fontsize=11,
        fontweight="bold",
        y=0.985,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=200)
    plt.close()


def render_fig4_station_cell_map(
    meta_df: pd.DataFrame,
    cells_df: pd.DataFrame,
    cfg: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render EPSG:3310 map of CIMIS stations, ERA5-Land cell centers, pairing lines, 10 km scale bar, north arrow."""
    crs = cfg["project"]["crs_analysis"]
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    # Load 94 land-only study blocks & DWR MAIN_CROP == T20 fields for clean spatial context
    blocks_csv = Path(_project_root) / "outputs" / "m1_fields" / "v002" / "benchmark" / "block_land_fraction.csv"
    dwr_pq = Path(_project_root) / "outputs" / "m1_fields" / "v005" / "m1_fields_dwr_main_2022.geoparquet"
    dwr_gdf = gpd.read_parquet(dwr_pq).to_crs(crs)

    ocean_poly = get_open_ocean_polygon_3310(cfg)
    ocean_gdf = gpd.GeoDataFrame(geometry=[ocean_poly], crs=crs)

    # Study bbox in EPSG:3310
    bbox = cfg["study_area"]["bbox_wgs84"]
    bx, by = to_3310.transform(
        [bbox["west"], bbox["east"], bbox["east"], bbox["west"]],
        [bbox["south"], bbox["south"], bbox["north"], bbox["north"]],
    )
    xmin, xmax = min(bx) - 3500, max(bx) + 4500
    ymin, ymax = min(by) - 3500, max(by) + 3500

    cx, cy = to_3310.transform(cells_df["longitude"].to_numpy(), cells_df["latitude"].to_numpy())
    cells_plot = cells_df.copy()
    cells_plot["x"] = cx
    cells_plot["y"] = cy

    fig, ax = plt.subplots(figsize=(10.0, 10.5), dpi=200)
    ax.set_facecolor("#f0efe9")

    # Open Monterey Bay ocean
    ocean_gdf.plot(ax=ax, facecolor="#cde6f5", edgecolor="#5b9bd5", linewidth=1.1, zorder=1)

    # Approved DWR MAIN_CROP == T20 strawberry fields (subtle background context)
    dwr_gdf.plot(ax=ax, facecolor="#d9ead3", edgecolor="#8ab87c", linewidth=0.25, alpha=0.85, zorder=2)

    # ERA5-Land 13 cell centers colored by shoreline distance band
    zone_colors = {"coastal": "#1f78b4", "mid_valley": "#33a02c", "inland": "#e31a1c"}
    for z, zc in zone_colors.items():
        zsub = cells_plot[cells_plot["zone"] == z]
        ax.scatter(
            zsub["x"],
            zsub["y"],
            s=85,
            marker="s",
            facecolor=zc,
            edgecolor="#111111",
            linewidth=0.8,
            zorder=4,
            label=f"ERA5-Land cell: {ZONE_LABELS[z]} (n={len(zsub)})",
        )
    for _, crow in cells_plot.iterrows():
        ax.annotate(
            crow["cell_id"].replace("cell_", "C"),
            (crow["x"], crow["y"]),
            xytext=(5, 4),
            textcoords="offset points",
            fontsize=7.6,
            color="#222222",
            fontweight="bold",
            zorder=5,
        )

    # Pairing lines & CIMIS stations
    cell_xy_map = {r["cell_id"]: (r["x"], r["y"]) for _, r in cells_plot.iterrows()}
    label_offsets = {
        209: (-168, -28),
        129: (14, 14),
        19: (-160, -8),
        116: (14, -22),
        214: (-175, -24),
    }

    active_plotted = False
    inactive_plotted = False
    for _, mrow in meta_df.iterrows():
        sid = int(mrow["station_id"])
        sx, sy = float(mrow["easting_3310_m"]), float(mrow["northing_3310_m"])
        px, py = cell_xy_map[mrow["paired_cell_id"]]
        is_act = str(mrow["is_active"]).lower() == "true"

        if is_act:
            ax.plot([sx, px], [sy, py], color="#111111", linestyle="--", linewidth=1.3, zorder=6)
            ax.scatter(
                sx,
                sy,
                s=220,
                marker="*",
                facecolor="#ffd92f",
                edgecolor="#111111",
                linewidth=1.1,
                zorder=7,
                label="Active 2022 CIMIS station (n=4)" if not active_plotted else None,
            )
            active_plotted = True
            tag = f"CIMIS {sid}: {mrow['config_name']}\n({mrow['distance_to_coast_km']:.1f} km coast -> {mrow['paired_cell_id']}, {mrow['dist_to_cell_km']:.1f} km)"
        else:
            ax.scatter(
                sx,
                sy,
                s=110,
                marker="X",
                facecolor="#888888",
                edgecolor="#111111",
                linewidth=0.9,
                zorder=7,
                label="Inactive CIMIS station (#19, disc. 2019)" if not inactive_plotted else None,
            )
            inactive_plotted = True
            tag = f"CIMIS {sid}: {mrow['config_name']}\n(Inactive since Nov 2019)"

        dx, dy = label_offsets.get(sid, (8, 8))
        ax.annotate(
            tag,
            (sx, sy),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=7.6,
            fontweight="bold" if is_act else "normal",
            color="#111111" if is_act else "#555555",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", alpha=0.90, edgecolor="#444444" if is_act else "#aaaaaa"),
            arrowprops=dict(arrowstyle="-", color="#666666", lw=0.8),
            zorder=8,
        )

    # DWR legend proxy — placed in upper-right empty land corner so C10/C11 at bottom remain fully visible
    dwr_patch = mpatches.Patch(facecolor="#d9ead3", edgecolor="#8ab87c", label="DWR 2022 MAIN_CROP == T20 strawberries")
    handles, labels = ax.get_legend_handles_labels()
    handles.append(dwr_patch)
    labels.append("DWR 2022 MAIN_CROP == T20 strawberries")
    ax.legend(handles=handles, labels=labels, loc="upper right", fontsize=7.8, framealpha=0.94)

    # 10 km scale bar in EPSG:3310 (meters) — placed in lower-left ocean margin away from C10
    sb_x = xmin + 1800
    sb_y = ymin + 8200
    ax.add_patch(mpatches.Rectangle((sb_x, sb_y), 5000, 900, facecolor="#111111", edgecolor="#111111", zorder=9))
    ax.add_patch(mpatches.Rectangle((sb_x + 5000, sb_y), 5000, 900, facecolor="white", edgecolor="#111111", zorder=9))
    ax.text(sb_x, sb_y - 900, "0", ha="center", va="top", fontsize=8.5, fontweight="bold", zorder=9)
    ax.text(sb_x + 5000, sb_y - 900, "5", ha="center", va="top", fontsize=8.5, fontweight="bold", zorder=9)
    ax.text(sb_x + 10000, sb_y - 900, "10 km", ha="center", va="top", fontsize=8.5, fontweight="bold", zorder=9)

    # North arrow — placed in upper-left over Monterey Bay clear of all data & legend
    na_x = xmin + 4500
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
        zorder=9,
    )

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9.5, fontweight="bold")
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9.5, fontweight="bold")
    ax.set_title(
        "Hidden Heat M2 v002: CIMIS Validation Stations & Paired ERA5-Land Cell Centers (2022)\n"
        "Open-ocean shoreline via ESA WorldCover v200 | Nearest-cell pairing in EPSG:3310",
        fontsize=10.8,
        fontweight="bold",
    )
    ax.grid(True, linestyle=":", alpha=0.45)
    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()


# ===== SECTION 5: Main Validation Pipeline =====

def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()

    v001_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v001"
    v002_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v002"
    v002_dir.mkdir(parents=True, exist_ok=True)

    tz_local = cfg["project"]["timezone_local"]
    year = int(cfg["time"]["prototype_year"])
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    shift_hours_6_15 = list(range(6, 16))
    thresholds = get_niosh_thresholds(cfg)
    rel_415 = thresholds["rel_415_C"]  # 26.6 degC
    ral_415 = thresholds["ral_415_C"]  # 23.0 degC

    print(f"Approved hour-ending shift timestamps from config.yaml: {shift_hours} PDT (9 hrs covering 06:00-15:00)")
    print(f"One-line check shift timestamps: {shift_hours_6_15} PDT (10 timestamps 06:00-15:00)")
    print(f"NIOSH Heavy (415 W) thresholds from config.yaml: REL = {rel_415} °C, RAL = {ral_415} °C (operator: >=)")

    # 1. Load v001 ERA5-Land and Step 6a CIMIS data
    era5_df = pd.read_parquet(v001_dir / "weather_wbgt_2022.parquet")
    cells_df = pd.read_csv(v001_dir / "cell_wbgt_summary_2022.csv")
    meta_raw = pd.read_csv(v002_dir / "cimis_station_metadata_raw_2022.csv")
    cimis_full = pd.read_parquet(v002_dir / "cimis_hourly_2022.parquet")

    # Ensure time_utc is tz-aware UTC on both
    era5_df["time_utc"] = pd.to_datetime(era5_df["time_utc"], utc=True)
    era5_df["time_local"] = era5_df["time_utc"].dt.tz_convert(tz_local)
    cimis_full["time_utc"] = pd.to_datetime(cimis_full["time_utc"], utc=True)
    cimis_full["time_local"] = cimis_full["time_utc"].dt.tz_convert(tz_local)

    # 2. Spatial Pairing & Open-Ocean Shoreline Distance
    print("\n--- ITEM 2A: STATION-TO-CELL PAIRING & OPEN-OCEAN SHORELINE DISTANCE (EPSG:3310) ---")
    meta_df = pair_stations_to_cells(meta_raw, cells_df, cfg)
    meta_df.to_csv(v002_dir / "cimis_station_metadata_2022.csv", index=False)
    disp_meta_cols = [
        "station_id",
        "config_name",
        "ground_cover",
        "is_active",
        "disconnect_date",
        "latitude",
        "longitude",
        "distance_to_coast_km",
        "zone",
        "paired_cell_id",
        "dist_to_cell_km",
        "paired_cell_place",
    ]
    print(meta_df[disp_meta_cols].to_string(index=False))

    active_ids = sorted(cimis_full["station_id"].unique().tolist())
    active_meta = meta_df[meta_df["station_id"].isin(active_ids)].sort_values("distance_to_coast_km").reset_index(drop=True)
    inactive_meta = meta_df[~meta_df["station_id"].isin(active_ids)]
    for _, irow in inactive_meta.iterrows():
        print(
            f"\n[NOTE] Station {int(irow['station_id'])} ({irow['config_name']}) was INACTIVE in 2022 "
            f"(DisconnectDate = {irow['disconnect_date']}); excluded from validation, continuing with {len(active_meta)} active stations."
        )

    # 3. Time Alignment Explanation & Solar Lag Cross-Correlation (-2 to +2 h)
    print("\n--- ITEM 2B: TIME ALIGNMENT & SOLAR RADIATION LAG CROSS-CORRELATION (-2 to +2 h) ---")
    print(
        "Alignment convention:\n"
        "  - CIMIS hourly timestamps are PST (UTC-8), hour-ending (0100..2400), year-round.\n"
        "  - Converted to UTC via time_utc = Date_00:00_UTC + (Hour/100 + 8) h, then to America/Los_Angeles (PDT = UTC-7).\n"
        "  - Example: CIMIS Date=2022-07-15 Hour=1300 PST covers (12:00, 13:00] PST = (13:00, 14:00] PDT, ending at 14:00 PDT (21:00 UTC).\n"
        "  - ERA5-Land SSRD at timestamp t is the mean downward shortwave radiation over the preceding hour (t - 1 h, t].\n"
        "  - Therefore CIMIS hour-ending radiation and ERA5-Land SSRD align at lag = 0 h on time_utc / time_local.\n"
        "  - Note: ERA5-Land t2m/d2m/u10/v10 are instantaneous at t, whereas CIMIS T/RH/wind are (t - 1 h, t] means (~30 min offset)."
    )
    lag_df = compute_solar_lag_table(cimis_full, era5_df, active_meta)
    lag_df.to_csv(v002_dir / "solar_lag_correlation_2022.csv", index=False)
    print("\nSolar radiation lag cross-correlation (station(t + lag) vs ERA5-Land(t)):")
    print(lag_df.to_string(index=False))

    lag0_map: Dict[int, float] = {}
    for _, mrow in active_meta.iterrows():
        sid = int(mrow["station_id"])
        sub_l = lag_df[lag_df["station_id"] == sid]
        best_row = sub_l.loc[sub_l["pearson_r"].idxmax()]
        lag0_map[sid] = float(sub_l[sub_l["lag_hours"] == 0]["pearson_r"].iloc[0])
        print(f"  Best lag Station {sid} ({mrow['config_name']}): lag = {int(best_row['lag_hours']):+d} h (r = {best_row['pearson_r']:.5f})")
    pool_l = lag_df[lag_df["station_id"] == 0]
    best_pool = pool_l.loc[pool_l["pearson_r"].idxmax()]
    print(f"  Best lag POOLED: lag = {int(best_pool['lag_hours']):+d} h (r = {best_pool['pearson_r']:.5f})")
    assert int(best_pool["lag_hours"]) == 0, f"Expected pooled peak solar correlation at lag 0, got {best_pool['lag_hours']}"

    # 4. Build Lag-0 Paired Season Dataset (May 1 00:00 .. Oct 31 23:00 PDT)
    cimis_season = cimis_full[cimis_full["in_season_may_oct"]].copy()
    cimis_season = cimis_season.merge(
        active_meta[["station_id", "config_name", "latitude", "longitude", "distance_to_coast_km", "zone", "paired_cell_id", "dist_to_cell_km"]],
        on="station_id",
        how="inner",
    )
    paired_df = cimis_season.merge(
        era5_df[
            [
                "cell_id",
                "time_utc",
                "temperature_2m_degC",
                "dewpoint_temperature_2m_degC",
                "relative_humidity_pct",
                "surface_pressure_hPa",
                "solar_radiation_W_m2",
                "wind_speed_10m_mps",
                "cos_sza_mid",
                "solar_zenith_deg_mid",
                "is_daylight",
                "wbgt_liljegren_degC",
            ]
        ],
        left_on=["paired_cell_id", "time_utc"],
        right_on=["cell_id", "time_utc"],
        how="inner",
    )
    paired_df["local_hour"] = paired_df["time_local"].dt.hour
    assert len(paired_df) == len(active_meta) * int(cfg["time"]["hours_per_season"]), (
        f"Expected {len(active_meta) * 4416} paired rows, got {len(paired_df)}"
    )

    # 5. Wind Exponent Audit + Compute ERA5 2 m Wind (URBAN_EXP & diagnostic RURAL_EXP)
    print_wind_exponent_audit()
    paired_df["era5_wind_2m_urban_mps"] = compute_era5_wind_2m(
        paired_df["wind_speed_10m_mps"].to_numpy(),
        paired_df["cos_sza_mid"].to_numpy(),
        paired_df["solar_radiation_W_m2"].to_numpy(),
        tf_liljegren.URBAN_EXP,
    )
    # Cross-check exact equality against thermofeel.liljegren.wind_speed_2m with KNMI 10 m floor
    ref_urban = tf_liljegren.wind_speed_2m(
        np.maximum(paired_df["wind_speed_10m_mps"].to_numpy(), tf_liljegren.MIN_WIND_10M),
        paired_df["cos_sza_mid"].to_numpy(),
        paired_df["solar_radiation_W_m2"].to_numpy(),
    )
    assert np.allclose(paired_df["era5_wind_2m_urban_mps"].to_numpy(), ref_urban, atol=1e-12), "URBAN_EXP mismatch!"

    paired_df["era5_wind_2m_rural_mps"] = compute_era5_wind_2m(
        paired_df["wind_speed_10m_mps"].to_numpy(),
        paired_df["cos_sza_mid"].to_numpy(),
        paired_df["solar_radiation_W_m2"].to_numpy(),
        RURAL_EXP,
    )

    # 6. Compute Station WBGT (UNSCALED 2 m CIMIS wind via thermofeel.liljegren.wbgt)
    print("\n--- ITEM 4A: STATION WBGT COMPUTATION (NO DOUBLE WIND-SCALING AUDIT) ---")
    wbgt_fn_file = inspect.getsourcefile(tf_liljegren.wbgt)
    wbgt_fn_lines, wbgt_fn_start = inspect.getsourcelines(tf_liljegren.wbgt)
    print(f"Exact station WBGT call: thermofeel.liljegren.wbgt(t2_k, rh, pressure, speed_2m=cimis_wind_2m_mps, ssrd, fdir, cossza)")
    print(f"Source: {wbgt_fn_file} (lines {wbgt_fn_start}-{wbgt_fn_start + len(wbgt_fn_lines) - 1})")
    for i, ln in enumerate(wbgt_fn_lines[:15]):
        print(f"  L{wbgt_fn_start + i}: {ln}", end="")
    print("Note: thermofeel.liljegren.wbgt takes speed_2m directly (bypasses calculate_wbgt_liljegren 10m->2m scaling).")

    # Station solar geometry at exact station lon/lat and mid-hour (t - 30 min), Erbs fdir with >85 deg cutoff (identical to v001)
    st_cos_sza, st_sza_deg = compute_solar_zenith(
        paired_df["time_utc"],
        paired_df["longitude"].to_numpy(dtype=float),
        paired_df["latitude"].to_numpy(dtype=float),
        offset_minutes=-30.0,
    )
    st_ssrd_clean = np.where(paired_df["sol_rad_W_m2"].notna(), np.maximum(0.0, paired_df["sol_rad_W_m2"].to_numpy(dtype=float)), np.nan)
    st_fdir = np.where(
        np.isfinite(st_ssrd_clean),
        compute_erbs_fdir(np.nan_to_num(st_ssrd_clean, nan=0.0), st_cos_sza, st_sza_deg, max_zenith_deg=85.0),
        np.nan,
    )

    valid_wbgt_mask = (
        paired_df["air_temp_C"].notna()
        & paired_df["rel_hum_pct"].notna()
        & paired_df["sol_rad_W_m2"].notna()
        & paired_df["wind_speed_2m_mps"].notna()
        & paired_df["surface_pressure_hPa"].notna()
    ).to_numpy()

    calm_lt_05 = int((paired_df.loc[valid_wbgt_mask, "wind_speed_2m_mps"] < 0.5).sum())
    calm_lt_013 = int((paired_df.loc[valid_wbgt_mask, "wind_speed_2m_mps"] < 0.13).sum())
    print(f"Valid station-hours for WBGT: {int(valid_wbgt_mask.sum())} / {len(paired_df)}")
    print(f"Calm CIMIS 2 m wind hours (<0.5 m/s): {calm_lt_05} ({100.0 * calm_lt_05 / valid_wbgt_mask.sum():.1f}%); (<0.13 m/s MIN_SPEED floor): {calm_lt_013}")

    st_wbgt = np.full(len(paired_df), np.nan, dtype=float)
    st_wbgt[valid_wbgt_mask] = (
        tf_liljegren.wbgt(
            t2_k=paired_df.loc[valid_wbgt_mask, "air_temp_C"].to_numpy(dtype=float) + 273.15,
            rh=np.clip(paired_df.loc[valid_wbgt_mask, "rel_hum_pct"].to_numpy(dtype=float), 1.0, 100.0),
            pressure=paired_df.loc[valid_wbgt_mask, "surface_pressure_hPa"].to_numpy(dtype=float),
            speed_2m=paired_df.loc[valid_wbgt_mask, "wind_speed_2m_mps"].to_numpy(dtype=float),
            ssrd=st_ssrd_clean[valid_wbgt_mask],
            fdir=st_fdir[valid_wbgt_mask],
            cossza=st_cos_sza[valid_wbgt_mask],
        )
        - 273.15
    )
    nan_wbgt = int(np.isnan(st_wbgt[valid_wbgt_mask]).sum())
    print(f"Non-convergent NaN count in station WBGT on valid inputs: {nan_wbgt}")
    assert nan_wbgt == 0, f"Found {nan_wbgt} NaN station WBGT values!"
    paired_df["wbgt_station_C"] = st_wbgt

    # 7. Input Bias & RMSE Summary (Shift [7..15], Daylight, All Hours, Sep 4-9 Heat Wave)
    var_specs = [
        ("air_temp_C", "temperature_2m_degC", "air_temp_C", "°C"),
        ("rel_hum_pct", "relative_humidity_pct", "rel_hum_pct", "%"),
        ("dew_point_C", "dewpoint_temperature_2m_degC", "dew_point_C", "°C"),
        ("sol_rad_W_m2", "solar_radiation_W_m2", "sol_rad_W_m2", "W/m²"),
        ("wind_2m_urban_mps", "era5_wind_2m_urban_mps", "wind_speed_2m_mps", "m/s"),
        ("wind_2m_rural_mps", "era5_wind_2m_rural_mps", "wind_speed_2m_mps", "m/s"),
        ("wbgt_C", "wbgt_liljegren_degC", "wbgt_station_C", "°C"),
    ]

    hw_start = pd.Timestamp(f"{year}-09-04 00:00:00", tz=tz_local)
    hw_end = pd.Timestamp(f"{year}-09-09 23:00:00", tz=tz_local)
    is_hw = (paired_df["time_local"] >= hw_start) & (paired_df["time_local"] <= hw_end)

    windows = {
        "shift_07_15": paired_df["local_hour"].isin(shift_hours),
        "daylight": paired_df["is_daylight"],
        "all_hours": pd.Series(True, index=paired_df.index),
        "heatwave_sep4_9_shift": is_hw & paired_df["local_hour"].isin(shift_hours),
        "heatwave_sep4_9_daylight": is_hw & paired_df["is_daylight"],
    }

    summary_rows: List[Dict[str, Any]] = []
    for wname, wmask in windows.items():
        wdf = paired_df[wmask]
        for vkey, gcol, ocol, unit in var_specs:
            # Per station
            for _, mrow in active_meta.iterrows():
                sid = int(mrow["station_id"])
                sub = wdf[wdf["station_id"] == sid]
                n, bias, rmse, r = calc_bias_rmse(sub[gcol].to_numpy(dtype=float), sub[ocol].to_numpy(dtype=float))
                summary_rows.append(
                    {
                        "window": wname,
                        "station_id": sid,
                        "station_name": mrow["config_name"],
                        "variable": vkey,
                        "unit": unit,
                        "n": n,
                        "grid_mean": round(float(np.nanmean(sub[gcol].to_numpy(dtype=float)[np.isfinite(sub[ocol].to_numpy(dtype=float))])), 3),
                        "station_mean": round(float(np.nanmean(sub[ocol].to_numpy(dtype=float))), 3),
                        "bias_grid_minus_station": round(bias, 3),
                        "rmse": round(rmse, 3),
                        "pearson_r": round(r, 4),
                    }
                )
            # Pooled
            n, bias, rmse, r = calc_bias_rmse(wdf[gcol].to_numpy(dtype=float), wdf[ocol].to_numpy(dtype=float))
            valid_o = np.isfinite(wdf[ocol].to_numpy(dtype=float)) & np.isfinite(wdf[gcol].to_numpy(dtype=float))
            summary_rows.append(
                {
                    "window": wname,
                    "station_id": 0,
                    "station_name": "POOLED",
                    "variable": vkey,
                    "unit": unit,
                    "n": n,
                    "grid_mean": round(float(np.mean(wdf[gcol].to_numpy(dtype=float)[valid_o])), 3),
                    "station_mean": round(float(np.mean(wdf[ocol].to_numpy(dtype=float)[valid_o])), 3),
                    "bias_grid_minus_station": round(bias, 3),
                    "rmse": round(rmse, 3),
                    "pearson_r": round(r, 4),
                }
            )

    input_bias_df = pd.DataFrame(summary_rows)
    input_bias_df.to_csv(v002_dir / "input_bias_summary_2022.csv", index=False)

    print("\n--- ITEM 3A: INPUT BIAS & RMSE — SHIFT HOURS (07:00-15:00 PDT, COVERING 06:00-15:00) ---")
    print(input_bias_df[(input_bias_df["window"] == "shift_07_15") & (input_bias_df["variable"] != "wbgt_C")].to_string(index=False))

    print("\n--- ITEM 3B: INPUT BIAS & RMSE — ALL DAYLIGHT HOURS (mid-hour zenith < 90 deg) ---")
    print(input_bias_df[(input_bias_df["window"] == "daylight") & (input_bias_df["variable"] != "wbgt_C")].to_string(index=False))

    print("\n--- ITEM 3C: SEP 4-9, 2022 HEAT WAVE — AIR TEMP & SOLAR RADIATION BIAS & RMSE ---")
    hw_vars = ["air_temp_C", "sol_rad_W_m2", "wbgt_C"]
    print(
        input_bias_df[
            input_bias_df["window"].isin(["heatwave_sep4_9_shift", "heatwave_sep4_9_daylight"])
            & input_bias_df["variable"].isin(hw_vars)
        ].to_string(index=False)
    )

    # 8. Hourly Bias & RMSE by Hour of Day (00-23 PDT)
    hourly_rows: List[Dict[str, Any]] = []
    for hr in range(24):
        hdf = paired_df[paired_df["local_hour"] == hr]
        for vkey, gcol, ocol, unit in var_specs:
            for _, mrow in active_meta.iterrows():
                sid = int(mrow["station_id"])
                sub = hdf[hdf["station_id"] == sid]
                n, bias, rmse, r = calc_bias_rmse(sub[gcol].to_numpy(dtype=float), sub[ocol].to_numpy(dtype=float))
                hourly_rows.append(
                    {
                        "local_hour": hr,
                        "station_id": sid,
                        "station_name": mrow["config_name"],
                        "variable": vkey,
                        "unit": unit,
                        "n": n,
                        "bias": round(bias, 3),
                        "rmse": round(rmse, 3),
                    }
                )
            n, bias, rmse, r = calc_bias_rmse(hdf[gcol].to_numpy(dtype=float), hdf[ocol].to_numpy(dtype=float))
            hourly_rows.append(
                {
                    "local_hour": hr,
                    "station_id": 0,
                    "station_name": "POOLED",
                    "variable": vkey,
                    "unit": unit,
                    "n": n,
                    "bias": round(bias, 3),
                    "rmse": round(rmse, 3),
                }
            )
    hourly_df = pd.DataFrame(hourly_rows)
    hourly_df.to_csv(v002_dir / "hourly_bias_by_hour_2022.csv", index=False)

    print("\n--- ITEM 4B: POOLED GRID vs STATION WBGT BIAS & RMSE BY HOUR OF DAY (PDT) ---")
    wbgt_hr_pool = hourly_df[(hourly_df["station_id"] == 0) & (hourly_df["variable"] == "wbgt_C")].sort_values("local_hour")
    print(wbgt_hr_pool[["local_hour", "n", "bias", "rmse"]].to_string(index=False))

    # 9. WBGT Validation Summary, Exceedance Agreement & Pre-Set +/-1.0 degC Rule
    wbgt_rows: List[Dict[str, Any]] = []
    shift_df = paired_df[paired_df["local_hour"].isin(shift_hours)]
    shift_6_15_df = paired_df[paired_df["local_hour"].isin(shift_hours_6_15)]
    day_df = paired_df[paired_df["is_daylight"]]

    for sid, sname, dist_c in list(
        zip(active_meta["station_id"], active_meta["config_name"], active_meta["distance_to_coast_km"])
    ) + [(0, "POOLED", np.nan)]:
        s_sh = shift_df if sid == 0 else shift_df[shift_df["station_id"] == sid]
        s_sh6 = shift_6_15_df if sid == 0 else shift_6_15_df[shift_6_15_df["station_id"] == sid]
        s_dy = day_df if sid == 0 else day_df[day_df["station_id"] == sid]

        n_sh, b_sh, r_sh, corr_sh = calc_bias_rmse(s_sh["wbgt_liljegren_degC"].to_numpy(), s_sh["wbgt_station_C"].to_numpy())
        n_sh6, b_sh6, r_sh6, _ = calc_bias_rmse(s_sh6["wbgt_liljegren_degC"].to_numpy(), s_sh6["wbgt_station_C"].to_numpy())
        n_dy, b_dy, r_dy, corr_dy = calc_bias_rmse(s_dy["wbgt_liljegren_degC"].to_numpy(), s_dy["wbgt_station_C"].to_numpy())

        rel_c_stats = exceedance_contingency(s_sh["wbgt_liljegren_degC"].to_numpy(), s_sh["wbgt_station_C"].to_numpy(), rel_415)
        ral_c_stats = exceedance_contingency(s_sh["wbgt_liljegren_degC"].to_numpy(), s_sh["wbgt_station_C"].to_numpy(), ral_415)

        rule_status = "PASS (within +/-1.0 C)" if abs(b_sh) <= 1.0 else "FLAG (EXCEEDS +/-1.0 C)"
        wbgt_rows.append(
            {
                "station_id": int(sid),
                "station_name": sname,
                "distance_to_coast_km": dist_c,
                "shift_n": n_sh,
                "shift_bias_C": round(b_sh, 3),
                "shift_rmse_C": round(r_sh, 3),
                "shift_r": round(corr_sh, 4),
                "rule_1C_status": rule_status,
                "check_06_15_bias_C": round(b_sh6, 3),
                "check_06_15_rmse_C": round(r_sh6, 3),
                "daylight_bias_C": round(b_dy, 3),
                "daylight_rmse_C": round(r_dy, 3),
                "rel26_6_station_hrs": rel_c_stats["station_exceed"],
                "rel26_6_grid_hrs": rel_c_stats["grid_exceed"],
                "rel26_6_hits": rel_c_stats["hits"],
                "rel26_6_misses": rel_c_stats["misses"],
                "rel26_6_false_alarms": rel_c_stats["false_alarms"],
                "ral23_0_station_hrs": ral_c_stats["station_exceed"],
                "ral23_0_grid_hrs": ral_c_stats["grid_exceed"],
                "ral23_0_hits": ral_c_stats["hits"],
                "ral23_0_misses": ral_c_stats["misses"],
                "ral23_0_false_alarms": ral_c_stats["false_alarms"],
            }
        )

    wbgt_summary = pd.DataFrame(wbgt_rows)
    wbgt_summary.to_csv(v002_dir / "wbgt_validation_summary_2022.csv", index=False)

    print("\n--- ITEM 4C: WBGT VALIDATION & PRE-SET +/-1.0 C RULE (SHIFT HOURS 07:00-15:00 PDT) ---")
    print(
        wbgt_summary[
            [
                "station_id",
                "station_name",
                "distance_to_coast_km",
                "shift_n",
                "shift_bias_C",
                "shift_rmse_C",
                "shift_r",
                "rule_1C_status",
                "daylight_bias_C",
                "daylight_rmse_C",
            ]
        ].to_string(index=False)
    )

    pooled_row = wbgt_summary[wbgt_summary["station_id"] == 0].iloc[0]
    print(
        f"\nOne-line check (literal 06:00-15:00 PDT, 10 timestamps): "
        f"POOLED shift WBGT bias = {pooled_row['check_06_15_bias_C']:+.3f} °C, RMSE = {pooled_row['check_06_15_rmse_C']:.3f} °C"
    )
    print("\n--- ITEM 4D: EXCEEDANCE AGREEMENT DURING SHIFT HOURS (07:00-15:00 PDT, operator >=) ---")
    print(
        wbgt_summary[
            [
                "station_id",
                "station_name",
                "rel26_6_station_hrs",
                "rel26_6_grid_hrs",
                "rel26_6_hits",
                "rel26_6_misses",
                "rel26_6_false_alarms",
                "ral23_0_station_hrs",
                "ral23_0_grid_hrs",
                "ral23_0_hits",
                "ral23_0_misses",
                "ral23_0_false_alarms",
            ]
        ].to_string(index=False)
    )

    print("\n--- PRE-SET +/-1.0 C DECISION RULE VERDICT ---")
    pooled_bias = float(pooled_row["shift_bias_C"])
    if abs(pooled_bias) <= 1.0:
        print(
            f"POOLED RESULT: PASS — pooled shift-hour (07-15 PDT) WBGT bias = {pooled_bias:+.3f} °C (within +/-1.0 °C). "
            "Per pre-set rule, v001 is accepted as is and bias is reported as uncertainty."
        )
    else:
        print(
            f"POOLED RESULT: STOP / EXCEEDS +/-1.0 °C — pooled shift-hour (07-15 PDT) WBGT bias = {pooled_bias:+.3f} °C. "
            "Per pre-set rule, STOP and report to Denise for bias-correction decision."
        )
    flagged = wbgt_summary[(wbgt_summary["station_id"] != 0) & (wbgt_summary["shift_bias_C"].abs() > 1.0)]
    if len(flagged) > 0:
        print("Per-station flags (> +/-1.0 °C):")
        for _, frow in flagged.iterrows():
            print(f"  FLAG: Station {int(frow['station_id'])} ({frow['station_name']}) shift WBGT bias = {frow['shift_bias_C']:+.3f} °C")
    else:
        print("Per-station flags (> +/-1.0 °C): NONE — all 4 active stations individually within +/-1.0 °C.")

    # 10. Select Objective Clear-Sky Day (June-July day with complete data & highest mean daily solar rad)
    june_july = paired_df[paired_df["time_local"].dt.month.isin([6, 7])].copy()
    june_july["date_pdt"] = june_july["time_local"].dt.strftime("%Y-%m-%d")
    day_stats = (
        june_july.groupby("date_pdt")
        .agg(
            n_obs=("sol_rad_W_m2", lambda s: int(s.notna().sum())),
            mean_sol=("sol_rad_W_m2", "mean"),
            min_station_peak=("sol_rad_W_m2", lambda s: float(s.max())),
        )
        .reset_index()
    )
    day_stats = day_stats[day_stats["n_obs"] == len(active_meta) * 24].sort_values("mean_sol", ascending=False)
    clear_day_str = str(day_stats.iloc[0]["date_pdt"])
    print(f"\nObjective clear-sky verification day selected: {clear_day_str} PDT (mean 24-h solar = {day_stats.iloc[0]['mean_sol']:.1f} W/m²)")

    # 11. Render all 4 Figures
    render_fig1_bias_by_hour(hourly_df, active_meta, shift_hours, v002_dir / "fig1_input_bias_by_hour.png")
    render_fig2_wbgt_scatter(paired_df, active_meta, wbgt_summary, rel_415, ral_415, shift_hours, v002_dir / "fig2_wbgt_scatter_by_station.png")
    render_fig3_clearsky_day(paired_df, active_meta, clear_day_str, lag0_map, v002_dir / "fig3_clearsky_radiation_alignment.png")
    render_fig4_station_cell_map(meta_df, cells_df, cfg, v002_dir / "fig4_stations_and_era5_cells_map.png")

    print(f"\nSaved all 4 figures & 5 validation CSVs to: {v002_dir}")
    print(f"M2 v002 validation pipeline completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
