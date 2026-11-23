"""Module 2: ERA5-Land Hourly Extraction and WBGT Preview (2022 Prototype).

Purpose:
    Extracts hourly ERA5-Land weather data for all 13 grid cells covering the study area
    over the 2022 agricultural season (May 1–Oct 31; exactly 4,416 hours per cell).
    Converts units (K -> °C, J/m² -> W/m²), flags radiation anomalies,
    computes wet-bulb globe temperature (WBGT) using the Liljegren physical formulation
    in thermofeel with a provisional direct-beam fraction model (Erbs et al. 1982),
    and exports preview tables, exceedance metrics, and time series plots.

Inputs:
    - config.yaml: study_area, datasets.era5_land, module2_wbgt, module3_rules.
    - ECMWF/ERA5_LAND/HOURLY: 2022-05-01 to 2022-10-31.

Outputs:
    - outputs/m2_wbgt/v000_preview/weather_wbgt_2022.parquet
    - outputs/m2_wbgt/v000_preview/wbgt_timeseries_3cells.png
    - outputs/m2_wbgt/v000_preview/daylight_hours_above_rel.csv

TDD Section:
    Implements §4.2 Module 2 Steps 1–5 (Provisional Preview).
"""

import os
import sys
import math
import time
from pathlib import Path
from typing import Dict, Any, List, Tuple
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# Avoid Matplotlib cache warnings on Windows
os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import ee
import thermofeel as tf
from src.common.config import load_config
from src.common.ee_init import init_ee
from src.common.check_catalog import build_study_area


def get_era5land_cells(geom: ee.Geometry) -> Tuple[List[Dict[str, Any]], ee.Geometry]:
    """Identify the 13 ERA5-Land 0.1° grid cells intersecting the study area."""
    sample_img = ee.Image("ECMWF/ERA5_LAND/HOURLY/20220501T00").select("temperature_2m")
    cells_sample = sample_img.clip(geom).sample(region=geom, scale=11132, geometries=True)
    features = cells_sample.getInfo()["features"]

    cells = []
    pts_coords = []
    idx = 1
    for f in features:
        coords = f["geometry"]["coordinates"]
        lon, lat = coords[0], coords[1]
        pts_coords.append([lon, lat])

        # Approximate zone based on latitude
        if lat >= 36.85:
            zone = "Coastal Pajaro"
        elif lat >= 36.75:
            zone = "Castroville Margin"
        else:
            zone = "Inland Salinas"

        cells.append({
            "cell_id": f"cell_{idx:02d}",
            "longitude": lon,
            "latitude": lat,
            "zone": zone
        })
        idx += 1

    cells_fc_geom = ee.Geometry.MultiPoint(pts_coords)
    return cells, cells_fc_geom


def extract_era5land_timeseries(
    cells: List[Dict[str, Any]],
    cells_geom: ee.Geometry
) -> pd.DataFrame:
    """Extract hourly ERA5-Land records across May 1–Oct 31, 2022 (4,416 hours per cell)."""
    bands = [
        "temperature_2m",
        "dewpoint_temperature_2m",
        "surface_solar_radiation_downwards_hourly",
        "surface_pressure",
        "u_component_of_wind_10m",
        "v_component_of_wind_10m"
    ]

    # Month boundaries in UTC (America/Los_Angeles is UTC-7 in daylight saving time)
    # May 1 00:00 PDT = 2022-05-01T07:00:00 UTC
    # Oct 31 23:00 PDT = 2022-11-01T06:00:00 UTC (ends at 07:00:00 UTC)
    month_slices = [
        ("May", "2022-05-01T07:00:00", "2022-06-01T07:00:00"),
        ("Jun", "2022-06-01T07:00:00", "2022-07-01T07:00:00"),
        ("Jul", "2022-07-01T07:00:00", "2022-08-01T07:00:00"),
        ("Aug", "2022-08-01T07:00:00", "2022-09-01T07:00:00"),
        ("Sep", "2022-09-01T07:00:00", "2022-10-01T07:00:00"),
        ("Oct", "2022-10-01T07:00:00", "2022-11-01T07:00:00"),
    ]

    all_dfs = []
    print(f"Extracting hourly ERA5-Land across {len(cells)} cells over 6 months...")

    for month_name, start_date, end_date in month_slices:
        t0 = time.time()
        col = (
            ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY")
            .filterDate(start_date, end_date)
            .select(bands)
        )
        raw = col.getRegion(cells_geom, 11132).getInfo()
        header = raw[0]
        data = raw[1:]
        m_df = pd.DataFrame(data, columns=header)
        elapsed = time.time() - t0
        print(f"  - {month_name} 2022: extracted {len(m_df)} rows in {elapsed:.2f}s")
        all_dfs.append(m_df)

    df = pd.concat(all_dfs, ignore_index=True)

    # Convert time from epoch ms to UTC and America/Los_Angeles
    df["time_utc"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    df["time_local"] = df["time_utc"].dt.tz_convert("America/Los_Angeles")

    # Assign cell_id and zone from distinct ERA5-Land cell coordinates
    unique_cells = (
        df[["longitude", "latitude"]]
        .drop_duplicates()
        .sort_values(["latitude", "longitude"], ascending=[False, True])
        .reset_index(drop=True)
    )

    cell_map = {}
    zone_map = {}
    for idx, row in unique_cells.iterrows():
        coord = (row["longitude"], row["latitude"])
        cid = f"cell_{idx + 1:02d}"
        lat = row["latitude"]
        if lat >= 36.85:
            zone = "Coastal Pajaro"
        elif lat >= 36.75:
            zone = "Castroville Margin"
        else:
            zone = "Inland Salinas"
        cell_map[coord] = cid
        zone_map[coord] = zone

    coords_series = list(zip(df["longitude"], df["latitude"]))
    df["cell_id"] = [cell_map[c] for c in coords_series]
    df["zone"] = [zone_map[c] for c in coords_series]
    df.drop(columns=["id", "time"], inplace=True)

    return df


def calculate_solar_geometry_and_erbs(df: pd.DataFrame) -> pd.DataFrame:
    """Compute solar zenith angle and direct-beam fraction via Erbs et al. (1982).

    Reference:
        Erbs, D. G., Klein, S. A., & Duffie, J. A. (1982). Estimation of diffuse radiation fraction
        for hourly, daily and monthly-average global radiation. Solar Energy, 28(4), 293-302.
    """
    # Day of year and hour of day in UTC
    doy = df["time_utc"].dt.dayofyear.values
    hour_utc = df["time_utc"].dt.hour.values + df["time_utc"].dt.minute.values / 60.0

    # Solar declination angle delta (Spencer 1971 / Duffie & Beckman 2013)
    gamma = 2.0 * math.pi * (doy - 1) / 365.0
    delta = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2 * gamma)
        + 0.000907 * np.sin(2 * gamma)
        - 0.002697 * np.cos(3 * gamma)
        + 0.00148 * np.sin(3 * gamma)
    )

    # Equation of time in minutes
    eot = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2 * gamma)
        - 0.040849 * np.sin(2 * gamma)
    )

    # Solar hour angle h (radians)
    lon_deg = df["longitude"].values
    lat_rad = np.radians(df["latitude"].values)

    solar_time_min = hour_utc * 60.0 + 4.0 * lon_deg + eot
    hour_angle_rad = np.radians((solar_time_min / 4.0) - 180.0)

    # Cosine of solar zenith angle
    cos_sza = np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.cos(hour_angle_rad)
    cos_sza = np.clip(cos_sza, -1.0, 1.0)
    sza_deg = np.degrees(np.arccos(cos_sza))

    df["cos_sza"] = cos_sza
    df["solar_zenith_deg"] = sza_deg
    df["is_daylight"] = sza_deg < 89.5

    # Solar constant I0 = 1361 W/m²
    i0 = 1361.0
    i0_horizontal = np.maximum(0.0, i0 * cos_sza)

    # Surface irradiance W/m²
    ssrd_w = df["solar_radiation_W_m2"].values

    # Clearness index kt = ssrd / i0_horizontal
    with np.errstate(divide="ignore", invalid="ignore"):
        kt = np.where(i0_horizontal > 10.0, ssrd_w / i0_horizontal, 0.0)
        kt = np.clip(kt, 0.0, 1.2)

    # Diffuse fraction kd (Erbs et al. 1982 correlation)
    kd = np.where(
        kt <= 0.22,
        1.0 - 0.09 * kt,
        np.where(
            kt <= 0.80,
            0.9511 - 0.1604 * kt + 4.388 * (kt**2) - 16.638 * (kt**3) + 12.336 * (kt**4),
            0.165
        )
    )

    # Direct-beam fraction fdir = 1 - kd (clamped to [0, 0.90] per KNMI / thermofeel rules)
    fdir = np.where(df["is_daylight"], np.clip(1.0 - kd, 0.0, 0.90), 0.0)
    df["direct_beam_fraction"] = fdir

    return df


def process_weather_and_wbgt(df: pd.DataFrame) -> pd.DataFrame:
    """Convert units, apply radiation QC, and calculate WBGT with thermofeel."""
    print("Converting units and computing meteorological variables...")

    # Unit conversions
    df["temperature_2m_degC"] = df["temperature_2m"] - 273.15
    df["dewpoint_temperature_2m_degC"] = df["dewpoint_temperature_2m"] - 273.15
    df["surface_pressure_hPa"] = df["surface_pressure"] / 100.0
    df["solar_radiation_W_m2"] = np.maximum(0.0, df["surface_solar_radiation_downwards_hourly"] / 3600.0)
    df["wind_speed_10m_mps"] = np.sqrt(df["u_component_of_wind_10m"]**2 + df["v_component_of_wind_10m"]**2)

    # Relative humidity [%] via thermofeel
    df["relative_humidity_pct"] = tf.calculate_relative_humidity_percent(
        df["temperature_2m"].values,
        df["dewpoint_temperature_2m"].values
    )
    df["relative_humidity_pct"] = np.clip(df["relative_humidity_pct"].values, 1.0, 100.0)

    # Radiation QC
    print("Performing radiation quality control...")
    qc_flags = []
    for _, row in df.iterrows():
        flags = []
        if row["surface_solar_radiation_downwards_hourly"] < 0:
            flags.append("negative_ssrd")
        if row["solar_radiation_W_m2"] > 1361.0:
            flags.append("exceeds_solar_constant")
        qc_flags.append(";".join(flags) if flags else "OK")
    df["radiation_qc_flag"] = qc_flags

    # Solar geometry and Erbs direct beam fraction
    df = calculate_solar_geometry_and_erbs(df)

    # Calculate WBGT (Liljegren formulation) via thermofeel
    print("Computing WBGT using thermofeel calculate_wbgt_liljegren...")
    wbgt_k = tf.calculate_wbgt_liljegren(
        t2_k=df["temperature_2m"].values,
        rh=df["relative_humidity_pct"].values,
        pressure=df["surface_pressure_hPa"].values,
        va=df["wind_speed_10m_mps"].values,
        ssrd=df["solar_radiation_W_m2"].values,
        fdir=df["direct_beam_fraction"].values,
        cossza=df["cos_sza"].values,
        wind_scaling="liljegren"
    )

    df["wbgt_liljegren_degC"] = wbgt_k - 273.15
    df["wbgt_exceeds_rel"] = df["wbgt_liljegren_degC"] >= 26.6  # NIOSH Heavy Work REL (26.6 °C)

    return df


def generate_deliverables(df: pd.DataFrame):
    """Generate Parquet table, time series plot for 3 cells, and exceedance CSV."""
    out_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v000_preview"

    # 1. Weather + WBGT Parquet table
    parquet_path = out_dir / "weather_wbgt_2022.parquet"
    df.to_parquet(parquet_path, index=False)
    print(f"Saved Parquet table ({len(df)} rows) to: {parquet_path}")

    # 2. Exceedance CSV (Daylight hours above REL per cell)
    summary_rows = []
    cells = sorted(df["cell_id"].unique())
    for cid in cells:
        cdf = df[df["cell_id"] == cid]
        total_hrs = len(cdf)
        daylight_df = cdf[cdf["is_daylight"]]
        daylight_hrs = len(daylight_df)
        hrs_above_rel = int((cdf["wbgt_liljegren_degC"] >= 26.6).sum())
        daylight_above_rel = int((daylight_df["wbgt_liljegren_degC"] >= 26.6).sum())
        pct_daylight_above = round(100.0 * daylight_above_rel / daylight_hrs, 2) if daylight_hrs > 0 else 0.0

        # Afternoon mean WBGT (12:00 to 17:00 local time)
        afternoon_df = cdf[cdf["time_local"].dt.hour.between(12, 17)]
        mean_afternoon_wbgt = round(afternoon_df["wbgt_liljegren_degC"].mean(), 2)
        max_wbgt = round(cdf["wbgt_liljegren_degC"].max(), 2)

        summary_rows.append({
            "cell_id": cid,
            "zone": cdf["zone"].iloc[0],
            "latitude": round(cdf["latitude"].iloc[0], 3),
            "longitude": round(cdf["longitude"].iloc[0], 3),
            "total_season_hours": total_hrs,
            "daylight_hours": daylight_hrs,
            "total_hours_above_rel_26_6": hrs_above_rel,
            "daylight_hours_above_rel_26_6": daylight_above_rel,
            "pct_daylight_hours_above_rel": pct_daylight_above,
            "mean_afternoon_wbgt_degC": mean_afternoon_wbgt,
            "max_wbgt_degC": max_wbgt,
            "status": "unvalidated preview: no CIMIS validation, no shift window, provisional direct-beam handling"
        })

    summary_df = pd.DataFrame(summary_rows)
    csv_path = out_dir / "daylight_hours_above_rel.csv"
    summary_df.to_csv(csv_path, index=False)
    print(f"Saved daylight exceedance summary to: {csv_path}")
    print(summary_df.to_string())

    # 3. Hourly WBGT Time Series Plot for 3 Cells against REL (26.6 °C)
    # Pick 1 Coastal, 1 Mid-Valley, 1 Inland cell
    coastal_cell = df[df["zone"] == "Coastal Pajaro"]["cell_id"].iloc[0]
    midvalley_cell = df[df["zone"] == "Castroville Margin"]["cell_id"].iloc[0]
    inland_cell = df[df["zone"] == "Inland Salinas"]["cell_id"].iloc[0]
    selected_cells = [
        (coastal_cell, "Coastal Pajaro (Watsonville)", "#1f77b4"),
        (midvalley_cell, "Castroville Margin (Bay Margin)", "#2ca02c"),
        (inland_cell, "Inland Salinas (Salinas North)", "#d62728")
    ]

    fig, axes = plt.subplots(3, 1, figsize=(14, 9), sharex=True, dpi=200)

    for i, (cid, label, color) in enumerate(selected_cells):
        ax = axes[i]
        cdf = df[df["cell_id"] == cid].sort_values("time_local")

        # Plot WBGT
        ax.plot(
            cdf["time_local"],
            cdf["wbgt_liljegren_degC"],
            color=color,
            linewidth=0.8,
            alpha=0.85,
            label=f"{label} ({cid}) Hourly WBGT"
        )

        # Highlight exceedance points
        exceed_mask = cdf["wbgt_liljegren_degC"] >= 26.6
        if exceed_mask.any():
            ax.scatter(
                cdf.loc[exceed_mask, "time_local"],
                cdf.loc[exceed_mask, "wbgt_liljegren_degC"],
                color="#b30000",
                s=6,
                zorder=4,
                label=f"Exceeds Heavy REL (n={exceed_mask.sum()} hrs)"
            )

        # NIOSH Heavy Work REL Reference Line (26.6 °C)
        ax.axhline(26.6, color="#b30000", linestyle="--", linewidth=1.4, alpha=0.9, label="NIOSH Heavy-Work REL (26.6 °C)")

        ax.set_ylabel("WBGT (°C)", fontsize=9, fontweight="bold")
        ax.set_ylim(5, 36)
        ax.legend(loc="upper left", framealpha=0.9, fontsize=8)
        ax.grid(True, linestyle=":", alpha=0.5)

    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%Y"))
    axes[-1].set_xlabel("Local Date (America/Los_Angeles)", fontsize=10, fontweight="bold")

    fig.suptitle(
        "Hidden Heat: 2022 Season Hourly WBGT Preview (May 1–Oct 31)\n"
        "Unvalidated preview: no CIMIS validation, no shift window, provisional direct-beam handling (Erbs et al. 1982)",
        fontsize=11, fontweight="bold", y=0.98
    )

    plt.tight_layout()
    plot_path = out_dir / "wbgt_timeseries_3cells.png"
    plt.savefig(plot_path, dpi=200)
    plt.close()
    print(f"Saved time series plot to: {plot_path}")


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()

    print("=== Module 2: ERA5-Land Extraction and WBGT Preview ===")
    study_geom, _, _ = build_study_area(cfg)

    print("1. Identifying ERA5-Land grid cells...")
    cells, cells_geom = get_era5land_cells(study_geom)
    print(f"Found {len(cells)} ERA5-Land cells over study area.")

    print("2. Extracting hourly time series (May 1–Oct 31, 2022)...")
    df = extract_era5land_timeseries(cells, cells_geom)

    # Assert 4,416 hours per cell
    print("3. Validating hourly coverage assertions...")
    hours_per_cell = df.groupby("cell_id")["time_local"].count()
    expected_hours = cfg.get("time", {}).get("hours_per_season", 4416)
    print("Hours per cell summary:")
    print(hours_per_cell.describe())

    for cid, cnt in hours_per_cell.items():
        assert cnt == expected_hours, f"Assertion failed: {cid} has {cnt} hours, expected {expected_hours}!"
    print(f"ASSERTION PASSED: All {len(cells)} cells have exactly {expected_hours} hours!")

    print("4. Computing meteorological variables and WBGT...")
    df = process_weather_and_wbgt(df)

    print("5. Generating preview deliverables...")
    generate_deliverables(df)

    print("\nModule 2 WBGT preview completed successfully!")


if __name__ == "__main__":
    main()
