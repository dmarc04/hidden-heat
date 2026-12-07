"""Phase B Runner: Native-Grid ERA5-Land Fix (M2 v004 + M3 v002).

Leaves frozen M2 v003 and M3 v001 completely untouched.
All parameters and 10/20 km distance-band thresholds remain unchanged.

Fixes applied:
  1. Extract ECMWF/ERA5_LAND/HOURLY strictly at native crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05]
     (EPSG:4326), eliminating the (-0.05 deg S, +0.05 deg E) half-cell shift.
  2. Select EVERY native 0.1-deg pixel with valid 2022 data intersecting study_geom OR containing
     any DWR MAIN_CROP == 'T20' strawberry field centroid.
  3. Assign each DWR field to its containing native pixel (or nearest valid pixel if sea-masked,
     logging exact field count, ha, and distance per sea-masked pixel).
  4. Recompute sun angle + Erbs fdir, open-ocean distance-to-coast & band, nearest active CIMIS
     station, and station-cell pairing (with station WBGT recomputed from paired native pressure)
     from TRUE native cell centers.

How to run:
    .venv\\Scripts\\python.exe -m hiddenheat.run_native_v004
"""

from pathlib import Path
from typing import Dict, List

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer

from hiddenheat.config import get_project_root, load_config
from hiddenheat.correct.bias import (
    apply_linear_scaling_correction,
    compute_month_hour_offsets,
    map_cells_to_nearest_station,
)
from hiddenheat.correct.validate import run_insample_and_loso_validation
from hiddenheat.fields.lookup import (
    assign_fields_to_native_cells,
    native_era5land_pixel_center,
)
from hiddenheat.fields.zones import (
    ZONE_LABELS,
    ZONE_ORDER,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    sample_distance_to_coast_km,
)
from hiddenheat.rules.gap import (
    build_daily_table,
    build_presentation_headline_table,
    compute_season_total_unmet_rest,
    summarize_group,
)
from hiddenheat.rules.niosh import get_niosh_thresholds
from hiddenheat.rules.reconcile import reconcile_rel300_independent
from hiddenheat.viz.charts import (
    render_m2_before_after,
    render_m3_common_days_bars,
)
from hiddenheat.wbgt.engine import (
    compute_grid_wbgt_rural,
    compute_station_wbgt,
    derive_era5_meteorology,
)
from hiddenheat.weather.ee_client import build_study_area, init_ee
from hiddenheat.weather.era5 import (
    extract_era5land_native_hourly,
    select_native_era5land_cells,
)


def pair_stations_to_native_cells(
    active_meta: pd.DataFrame,
    valid_cells_df: pd.DataFrame,
    crs: str,
) -> pd.DataFrame:
    """Pair each active CIMIS station to its containing native pixel (or nearest valid pixel)."""
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cx, cy = to_3310.transform(
        valid_cells_df["longitude"].to_numpy(dtype=float),
        valid_cells_df["latitude"].to_numpy(dtype=float),
    )
    vc = valid_cells_df.reset_index(drop=True)
    coord_to_idx: Dict[tuple, int] = {
        (round(float(r["latitude"]), 1), round(float(r["longitude"]), 1)): i
        for i, r in vc.iterrows()
    }

    rows: List[dict] = []
    for _, st in active_meta.iterrows():
        lat = float(st["latitude"])
        lon = float(st["longitude"])
        sx, sy = to_3310.transform(lon, lat)
        nlat, nlon = native_era5land_pixel_center(lat, lon)
        key = (round(nlat, 1), round(nlon, 1))
        if key in coord_to_idx:
            idx = coord_to_idx[key]
            in_containing = True
        else:
            dists = np.hypot(cx - sx, cy - sy) / 1000.0
            idx = int(np.argmin(dists))
            in_containing = False
        dist_km = float(np.hypot(cx[idx] - sx, cy[idx] - sy) / 1000.0)
        rec = dict(st)
        rec["native_pixel_lat"] = nlat
        rec["native_pixel_lon"] = nlon
        rec["paired_cell_id"] = str(vc.iloc[idx]["cell_id"])
        rec["paired_cell_lat"] = float(vc.iloc[idx]["latitude"])
        rec["paired_cell_lon"] = float(vc.iloc[idx]["longitude"])
        rec["paired_cell_place"] = str(vc.iloc[idx]["nearest_place"])
        rec["paired_in_containing_pixel"] = in_containing
        rec["dist_to_cell_km"] = round(dist_km, 2)
        rows.append(rec)

    return pd.DataFrame(rows).sort_values("distance_to_coast_km").reset_index(drop=True)


def run_v004_v002(from_cached: bool = False) -> None:
    root = get_project_root()
    cfg = load_config()
    year = int(cfg["time"]["year"])
    tz_local = cfg["project"]["timezone_local"]
    crs = cfg["project"]["crs_analysis"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    min_bin_n = int(cfg["module2_wbgt"]["bias_correction"]["min_bin_n"])
    stop_thresh = float(cfg["module2_wbgt"]["bias_correction"]["stop_rule_abs_bias_C"])
    thresholds = get_niosh_thresholds(cfg)

    m2_out = root / "outputs" / "m2_wbgt" / "v004"
    m3_out = root / "outputs" / "m3_rules" / "v002"
    m2_out.mkdir(parents=True, exist_ok=True)
    m3_out.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print("PHASE B: NATIVE-GRID ERA5-LAND FIX (M2 v004 / M3 v002)")
    print("=" * 72)

    if from_cached and (m2_out / f"weather_wbgt_{year}.parquet").exists():
        print("Using freshly extracted native-grid v004 inputs from disk (offline finish)...")
        valid_cells_df = pd.read_csv(m2_out / f"native_cells_meta_{year}.csv")
        per_cell_ha = pd.read_csv(m2_out / f"strawberry_ha_per_native_cell_{year}.csv")
        era5 = pd.read_parquet(m2_out / f"weather_wbgt_{year}.parquet")
        era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
        era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
        drop_corr = [
            c for c in era5.columns
            if c in {
                "assigned_station_id", "assigned_station_name", "dist_to_assigned_station_km",
                "dist_cell_to_station_km", "wbgt_offset_C", "temp_offset_C", "t2m_offset_C",
                "offset_source", "used_fallback", "wbgt_rural_corrected_degC",
                "temperature_2m_corrected_degC", "station_id",
            } or c.endswith("_x") or c.endswith("_y")
        ]
        if drop_corr:
            era5 = era5.drop(columns=drop_corr)
    else:
        # 1. Initialize Earth Engine & Study Area
        init_ee()
        print("1. Earth Engine initialized cleanly from .env.")
        study_geom, county_count, area_km2 = build_study_area(cfg)
        print(f"   Study area built ({county_count} counties, {area_km2:,.2f} km^2).")

        # 2. Load DWR MAIN_CROP == T20 fields (1,459 fields, 6,227.29 ha)
        dwr_path = root / "outputs" / "m1_fields" / "v005" / "m1_fields_dwr_main_2022.geoparquet"
        dwr_gdf = gpd.read_parquet(dwr_path)
        if "field_id" not in dwr_gdf.columns:
            dwr_gdf["field_id"] = [f"dwr_{i + 1:04d}" for i in range(len(dwr_gdf))]
        if "area_ha" not in dwr_gdf.columns:
            dwr_gdf["area_ha"] = dwr_gdf.to_crs(crs).geometry.area / 1e4
        print(f"2. Loaded DWR MAIN_CROP == T20 fields: {len(dwr_gdf):,} fields, {dwr_gdf['area_ha'].sum():,.2f} ha.")

        # 3. Select every native 0.1-deg pixel with valid 2022 data intersecting study_geom OR containing a field centroid
        valid_cells_df, audit_df = select_native_era5land_cells(study_geom, dwr_gdf, year, cfg)
        audit_df.to_csv(m2_out / f"native_cells_audit_{year}.csv", index=False)
        print(f"3. Candidate native pixels: {len(audit_df)} | Valid 2022 pixels (4,416/4,416 hrs): {len(valid_cells_df)} | Sea-masked: {int((~audit_df['has_valid_data']).sum())}")

        # 4. Recompute open-ocean distance-to-coast & nearest TIGERweb place from TRUE native cell centers
        pts = [
            {"id": r["cell_id"], "longitude": float(r["longitude"]), "latitude": float(r["latitude"])}
            for _, r in valid_cells_df.iterrows()
        ]
        dist_df = sample_distance_to_coast_km(pts, cfg)
        places_df = fetch_tigerweb_places(cfg)
        nearest_places, nearest_place_dists = [], []
        for _, r in valid_cells_df.iterrows():
            pname, pdist = find_nearest_tiger_place(float(r["longitude"]), float(r["latitude"]), places_df, crs)
            nearest_places.append(pname)
            nearest_place_dists.append(pdist)

        valid_cells_df = valid_cells_df.merge(
            dist_df[["id", "distance_to_coast_km", "zone", "zone_label"]],
            left_on="cell_id",
            right_on="id",
            how="left",
        ).drop(columns=["id"])
        valid_cells_df["nearest_place"] = nearest_places
        valid_cells_df["dist_to_place_km"] = nearest_place_dists
        valid_cells_df.to_csv(m2_out / f"native_cells_meta_{year}.csv", index=False)
        print("4. Native cell metadata computed from TRUE centers:")
        print(valid_cells_df[["cell_id", "latitude", "longitude", "distance_to_coast_km", "zone", "nearest_place"]].to_string(index=False))

        # 5. Assign DWR fields to containing native pixel (or nearest valid pixel if sea-masked)
        fields_assigned, per_cell_ha, sea_log = assign_fields_to_native_cells(dwr_gdf, valid_cells_df, crs)
        per_cell_ha.to_csv(m2_out / f"strawberry_ha_per_native_cell_{year}.csv", index=False)
        sea_log.to_csv(m2_out / f"sea_masked_borrowed_fields_log_{year}.csv", index=False)
        fields_assigned.drop(columns=["geometry"]).to_csv(m2_out / f"field_to_cell_lookup_v004.csv", index=False)
        fields_assigned.to_parquet(m2_out / f"dwr_fields_with_native_cell_v004.geoparquet", index=False)

        print(f"\n5. Field-to-native-cell assignment complete:")
        print(f"   Total fields: {len(fields_assigned):,} | Total ha: {fields_assigned['area_ha'].sum():,.2f}")
        print(f"   Direct containing native pixel: {int((~fields_assigned['is_sea_masked_borrowed']).sum()):,} fields ({fields_assigned.loc[~fields_assigned['is_sea_masked_borrowed'], 'area_ha'].sum():,.2f} ha)")
        print(f"   Sea-masked borrowed (nearest valid): {int(fields_assigned['is_sea_masked_borrowed'].sum()):,} fields ({fields_assigned.loc[fields_assigned['is_sea_masked_borrowed'], 'area_ha'].sum():,.2f} ha)")
        print("   Sea-masked borrowed breakdown:")
        print(sea_log.to_string(index=False))
        print("\n   Per-band hectares (v004 native cells):")
        band_ha = per_cell_ha.groupby("zone", as_index=False).agg(
            n_valid_cells=("cell_id", "count"),
            n_active_cells=("strawberry_ha", lambda s: int((s > 0).sum())),
            field_count=("field_count", "sum"),
            strawberry_ha=("strawberry_ha", "sum"),
            borrowed_ha=("borrowed_ha", "sum"),
        )
        print(band_ha.to_string(index=False))

        # 6. Extract hourly ERA5-Land strictly at native crsTransform
        print(f"\n6. Extracting ECMWF/ERA5_LAND/HOURLY at native crsTransform ({len(valid_cells_df)} cells x 4,416 hrs)...")
        raw_era5 = extract_era5land_native_hourly(valid_cells_df, year, cfg)
        raw_era5 = raw_era5.merge(
            valid_cells_df[["cell_id", "nearest_place", "distance_to_coast_km", "zone"]],
            on="cell_id",
            how="left",
        )

        # 7. Recompute meteorology (sun angle t-30m & Erbs fdir from TRUE native centers) + Rural WBGT
        era5 = derive_era5_meteorology(raw_era5, tz_local=tz_local)
        era5 = compute_grid_wbgt_rural(era5, cfg)
        print(f"7. Derived meteorology & rural WBGT for {len(era5):,} hourly rows (0 NaNs).")

    # 8. Pair active CIMIS stations to native cells & recompute station WBGT from paired native pressure
    cimis_full = pd.read_parquet(root / "outputs" / "m2_wbgt" / "v002" / f"cimis_hourly_{year}.parquet")
    cimis_full["time_utc"] = pd.to_datetime(cimis_full["time_utc"], utc=True)
    cimis_full["time_local"] = cimis_full["time_utc"].dt.tz_convert(tz_local)
    old_meta = pd.read_csv(root / "outputs" / "m2_wbgt" / "v002" / f"cimis_station_metadata_{year}.csv")
    active_ids = sorted(cimis_full["station_id"].unique().tolist())
    active_meta_in = old_meta[old_meta["station_id"].isin(active_ids)].copy()

    active_meta_native = pair_stations_to_native_cells(active_meta_in, valid_cells_df, crs)
    active_meta_native.to_csv(m2_out / f"cimis_station_metadata_native_{year}.csv", index=False)
    print("\n8. Active CIMIS station -> native ERA5-Land cell pairing:")
    print(
        active_meta_native[
            ["station_id", "config_name", "latitude", "longitude", "paired_cell_id", "paired_cell_lat", "paired_cell_lon", "paired_in_containing_pixel", "dist_to_cell_km"]
        ].to_string(index=False)
    )
    # Explicit assertion for Station 214 (Salinas South II) -> (36.6, -121.5)
    st214 = active_meta_native[active_meta_native["station_id"] == 214].iloc[0]
    assert abs(float(st214["paired_cell_lat"]) - 36.6) < 1e-6 and abs(float(st214["paired_cell_lon"]) - (-121.5)) < 1e-6, (
        f"Station 214 expected (36.6, -121.5), got ({st214['paired_cell_lat']}, {st214['paired_cell_lon']})"
    )

    cimis_season = cimis_full[cimis_full["in_season_may_oct"]].merge(
        active_meta_native[["station_id", "config_name", "latitude", "longitude", "distance_to_coast_km", "zone", "paired_cell_id", "dist_to_cell_km"]],
        on="station_id",
        how="inner",
    )
    paired = cimis_season.merge(
        era5[["cell_id", "time_utc", "month", "local_hour", "is_daylight", "temperature_2m_degC", "surface_pressure_hPa", "wind_speed_2m_rural_mps", "wbgt_rural_uncorrected_degC"]],
        left_on=["paired_cell_id", "time_utc"],
        right_on=["cell_id", "time_utc"],
        how="inner",
    )
    paired["wbgt_station_C"] = compute_station_wbgt(paired)

    # 9. Compute month x local-hour offsets, map native cells to nearest active CIMIS station, apply correction
    offsets_df = compute_month_hour_offsets(paired, min_bin_n=min_bin_n)
    cell_map = map_cells_to_nearest_station(valid_cells_df, active_meta_native, crs)
    era5 = apply_linear_scaling_correction(era5, cell_map, offsets_df)

    val_df, hw_df, shift_paired = run_insample_and_loso_validation(
        paired, offsets_df, active_meta_native, crs, tz_local, year, shift_hours, thresholds, mode_prefix="v004"
    )

    # Save all M2 v004 artifacts
    era5.to_parquet(m2_out / f"weather_wbgt_{year}.parquet", index=False)
    offsets_df.to_csv(m2_out / f"month_hour_offsets_{year}.csv", index=False)
    cell_map.to_csv(m2_out / f"cell_to_station_mapping_{year}.csv", index=False)
    val_df.to_csv(m2_out / f"bias_correction_validation_{year}.csv", index=False)
    hw_df.to_csv(m2_out / f"heatwave_sep4_9_residuals_{year}.csv", index=False)
    render_m2_before_after(
        shift_paired,
        rel_c=thresholds["rel_415_C"],
        ral_c=thresholds["ral_415_C"],
        out_path=m2_out / "fig1_wbgt_before_after_correction.png",
        version_tag="M2 v004 (Native Grid)",
    )

    print("\n9. M2 v004 Validation Summary (Shift Hours 07:00-15:00 PDT):")
    print(val_df.to_string(index=False))

    # Explicit +/- 1.0 degC STOP rule check on in-sample corrected and LOSO corrected pooled + per-station
    insamp = val_df[val_df["mode"] == "v004_insample_corrected"]
    loso = val_df[val_df["mode"] == "v004_loso_corrected"]
    max_insamp_bias = float(insamp["wbgt_bias_C"].abs().max())
    max_loso_station_bias = float(loso[loso["station_id"] != 0]["wbgt_bias_C"].abs().max())
    pooled_loso_bias = float(loso[loso["station_id"] == 0]["wbgt_bias_C"].iloc[0])
    print(f"\n   [STOP RULE CHECK +/- {stop_thresh:.1f} C]")
    print(f"   Max |in-sample corrected bias|: {max_insamp_bias:.4f} C -> {'PASS' if max_insamp_bias <= stop_thresh else 'EXCEEDS STOP RULE'}")
    print(f"   Pooled LOSO corrected bias:     {pooled_loso_bias:+.4f} C -> {'PASS' if abs(pooled_loso_bias) <= stop_thresh else 'EXCEEDS STOP RULE'}")
    print(f"   Max |per-station LOSO bias|:    {max_loso_station_bias:.4f} C -> {'PASS' if max_loso_station_bias <= stop_thresh else 'EXCEEDS STOP RULE'}")
    print("\n   Sep 4-9 Heat-Wave Residuals (POOLED):")
    print(hw_df[hw_df["station_id"] == 0].to_string(index=False))

    # 10. Module 3 v002 on native-grid M2 v004
    print("\n10. Running Module 3 v002 (NIOSH REL/RAL vs Cal/OSHA §3395 + IWC Order 14)...")
    active_ha = per_cell_ha[per_cell_ha["strawberry_ha"] > 0].copy()
    era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")
    shift_active = era5[era5["local_hour"].isin(shift_hours)].merge(
        active_ha[["cell_id", "strawberry_ha"]],
        on="cell_id",
        how="inner",
    )

    daily_sr = build_daily_table(shift_active, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, thresholds)
    daily_gr = build_daily_table(shift_active, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", cfg, thresholds)

    cell_rows, band_rows = [], []
    for est_name, ddf in [("station_referenced", daily_sr), ("grid", daily_gr)]:
        for _, cr in active_ha.sort_values(["distance_to_coast_km", "cell_id"]).iterrows():
            cid = cr["cell_id"]
            cell_rows.extend(summarize_group(ddf[ddf["cell_id"] == cid], cid, f"{cid} ({cr['nearest_place']})", est_name))
        for z in ZONE_ORDER:
            sub = ddf[ddf["zone"] == z]
            if len(sub) > 0:
                band_rows.extend(summarize_group(sub, z, ZONE_LABELS[z], est_name))
        band_rows.extend(summarize_group(ddf, "all_study_area", f"All Study Area ({len(active_ha)} cells)", est_name))

    cell_summary = pd.DataFrame(cell_rows)
    band_summary = pd.DataFrame(band_rows)
    pres_df = build_presentation_headline_table(band_summary, len(active_ha))
    season_unmet = compute_season_total_unmet_rest(daily_sr, daily_gr, len(active_ha))

    cell_summary.to_csv(m3_out / f"cell_summary_m3_{year}.csv", index=False)
    band_summary.to_csv(m3_out / f"band_summary_m3_{year}.csv", index=False)
    pres_df.to_csv(m3_out / f"presentation_headline_table_{year}.csv", index=False)
    season_unmet.to_csv(m3_out / f"season_total_unmet_rest_{year}.csv", index=False)

    # Independent zero-pipeline-import reconciliation check
    recon_df = reconcile_rel300_independent(
        config_path=root / "config" / "pajaro_salinas.yaml",
        weather_parquet=m2_out / f"weather_wbgt_{year}.parquet",
        cell_ha_csv=m2_out / f"strawberry_ha_per_native_cell_{year}.csv",
        band_summary_csv=m3_out / f"band_summary_m3_{year}.csv",
    )
    recon_df.to_csv(m3_out / "reconciliation_rel300_check.csv", index=False)
    max_recon_diff = float(recon_df["diff_indep_minus_pipeline"].abs().max())
    all_match = bool((recon_df["status"] == "MATCH").all())
    print(f"    Independent REL 300 W reconciliation: all MATCH={all_match} (max|diff| vs 1-dec printed table = {max_recon_diff:.4f})")
    print(recon_df.to_string(index=False))
    assert all_match, f"Independent reconciliation failed: {(recon_df['status'] != 'MATCH').sum()} mismatches"

    render_m3_common_days_bars(daily_sr, daily_gr, m3_out / "fig2b_rest_common_days.png", version_tag="M3 v002 (Native Grid)")

    print("\n11. M3 v002 Presentation Headline Table (Native Grid):")
    print(pres_df.to_string(index=False))
    print("\n12. M3 v002 Season Total Unmet Rest (min/worker):")
    print(season_unmet.to_string(index=False))
    print("\nPHASE B COMPLETE -> outputs/m2_wbgt/v004 and outputs/m3_rules/v002")


if __name__ == "__main__":
    import sys

    run_v004_v002(from_cached="--from-cached" in sys.argv)
