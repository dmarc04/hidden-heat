"""Command-line interface for Hidden Heat: `hiddenheat run --year YYYY --mode grid|station`.

Uses native ECMWF/ERA5_LAND/HOURLY crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05]
(with deterministic native-centre cell IDs, e.g., N36.9_W121.8) as the default path.
Supports both:
  - Offline / cached execution (`--cached-era5` or default cached native v004 files)
  - Live native-grid Earth Engine extraction (`--live-gee`)
"""

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import geopandas as gpd
import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.correct.bias import (
    apply_linear_scaling_correction,
    compute_month_hour_offsets,
    map_cells_to_nearest_station,
)
from hiddenheat.correct.validate import run_insample_and_loso_validation
from hiddenheat.fields.dwr import fetch_dwr_fields
from hiddenheat.fields.lookup import assign_fields_to_native_cells
from hiddenheat.fields.zones import (
    ZONE_LABELS,
    ZONE_ORDER,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    sample_distance_to_coast_km,
)
from hiddenheat.rules.gap import (
    build_daily_table,
    build_grid_only_headline_table,
    build_presentation_headline_table,
    compute_season_total_unmet_rest,
    compute_season_total_unmet_rest_grid_only,
    summarize_group,
)
from hiddenheat.rules.heatwave import find_hottest_6day_spell
from hiddenheat.rules.niosh import get_niosh_thresholds
from hiddenheat.rules.reconcile import reconcile_rel300_independent
from hiddenheat.viz.charts import render_m2_before_after, render_m3_common_days_bars
from hiddenheat.wbgt.engine import (
    compute_grid_wbgt_rural,
    compute_station_wbgt,
    derive_era5_meteorology,
)
from hiddenheat.weather.cimis import fetch_cimis_season, fetch_cimis_station_metadata
from hiddenheat.weather.ee_client import build_study_area, init_ee
from hiddenheat.weather.era5 import (
    extract_era5land_native_hourly,
    pair_stations_to_native_cells,
    select_native_era5land_cells,
)

_CORR_DROP_COLS = {
    "assigned_station_id",
    "assigned_station_name",
    "dist_to_assigned_station_km",
    "dist_cell_to_station_km",
    "wbgt_offset_C",
    "temp_offset_C",
    "t2m_offset_C",
    "offset_source",
    "used_fallback",
    "wbgt_rural_corrected_degC",
    "temperature_2m_corrected_degC",
    "station_id",
}


def _strip_correction_cols(df: pd.DataFrame) -> pd.DataFrame:
    drop_cols = [c for c in df.columns if c in _CORR_DROP_COLS or c.endswith("_x") or c.endswith("_y")]
    return df.drop(columns=drop_cols) if drop_cols else df


def extract_native_grid_live(
    year: int,
    cfg: Dict[str, Any],
    fields_geoparquet: Path,
    m2_out_dir: Path,
) -> Dict[str, Any]:
    """Run live Earth Engine native-grid ERA5-Land extraction and field assignment."""
    crs = cfg["project"]["crs_analysis"]
    tz_local = cfg["project"]["timezone_local"]
    m2_out_dir.mkdir(parents=True, exist_ok=True)

    init_ee()
    study_geom, county_count, area_km2 = build_study_area(cfg)
    print(f"Study area built ({county_count} counties, {area_km2:,.2f} km^2).")

    if fields_geoparquet is not None and fields_geoparquet.exists():
        dwr_gdf = gpd.read_parquet(fields_geoparquet).to_crs(crs)
    else:
        print(f"Fetching CA DWR {year} Final strawberry fields via ArcGIS REST...")
        dwr_gdf = fetch_dwr_fields(
            year=year,
            cfg=cfg,
            study_geom_ee=study_geom,
            out_geoparquet=fields_geoparquet,
        )
    if "field_id" not in dwr_gdf.columns:
        dwr_gdf["field_id"] = [f"dwr_{i + 1:04d}" for i in range(len(dwr_gdf))]
    if "area_ha" not in dwr_gdf.columns:
        dwr_gdf["area_ha"] = dwr_gdf.to_crs(crs).geometry.area / 1e4

    valid_cells_df, audit_df = select_native_era5land_cells(study_geom, dwr_gdf, year, cfg)
    audit_df.to_csv(m2_out_dir / f"native_cells_audit_{year}.csv", index=False)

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
    valid_cells_df.to_csv(m2_out_dir / f"native_cells_meta_{year}.csv", index=False)

    fields_assigned, per_cell_ha, sea_log = assign_fields_to_native_cells(dwr_gdf, valid_cells_df, crs)
    per_cell_ha.to_csv(m2_out_dir / f"strawberry_ha_per_native_cell_{year}.csv", index=False)
    sea_log.to_csv(m2_out_dir / f"sea_masked_borrowed_fields_log_{year}.csv", index=False)
    fields_assigned.drop(columns=["geometry"]).to_csv(m2_out_dir / f"field_to_cell_lookup_{year}.csv", index=False)
    fields_assigned.to_parquet(m2_out_dir / f"dwr_fields_with_native_cell_{year}.geoparquet", index=False)

    raw_era5 = extract_era5land_native_hourly(valid_cells_df, year, cfg)
    raw_era5 = raw_era5.merge(
        valid_cells_df[["cell_id", "nearest_place", "distance_to_coast_km", "zone"]],
        on="cell_id",
        how="left",
    )
    era5 = derive_era5_meteorology(raw_era5, tz_local=tz_local)
    era5 = compute_grid_wbgt_rural(era5, cfg)
    return {"era5": era5, "cells_df": valid_cells_df, "cell_ha": per_cell_ha, "sea_log": sea_log}


def run_cached_pipeline(
    year: int,
    mode: str,
    cfg: Dict[str, Any],
    era5_input_pq: Path,
    cells_meta_csv: Path,
    cell_ha_csv: Path,
    out_dir: Path,
    cimis_pq: Optional[Path] = None,
    cimis_meta_csv: Optional[Path] = None,
    m3_out_dir: Optional[Path] = None,
    mode_prefix: str = "v004",
    render_charts: bool = False,
    run_reconcile: bool = False,
    re_pair_stations: bool = False,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run M2 WBGT (+ optional station bias correction) and M3 rules on cached weather inputs."""
    tz_local = cfg["project"]["timezone_local"]
    crs = cfg["project"]["crs_analysis"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    min_bin_n = int(cfg["module2_wbgt"]["bias_correction"]["min_bin_n"])
    thresholds = get_niosh_thresholds(cfg)

    m2_out = out_dir
    m3_out = m3_out_dir if m3_out_dir is not None else out_dir
    m2_out.mkdir(parents=True, exist_ok=True)
    m3_out.mkdir(parents=True, exist_ok=True)

    era5 = _strip_correction_cols(pd.read_parquet(era5_input_pq))
    era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
    era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
    era5["month"] = era5["time_local"].dt.month
    era5["local_hour"] = era5["time_local"].dt.hour
    era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")

    era5 = compute_grid_wbgt_rural(era5, cfg)

    results: Dict[str, Any] = {"era5": era5}
    if mode == "station":
        assert cimis_pq is not None and cimis_meta_csv is not None, "Station mode requires CIMIS inputs."
        cells_df = pd.read_csv(cells_meta_csv)
        cimis_full = pd.read_parquet(cimis_pq)
        cimis_full["time_utc"] = pd.to_datetime(cimis_full["time_utc"], utc=True)
        cimis_full["time_local"] = cimis_full["time_utc"].dt.tz_convert(tz_local)
        meta_df = pd.read_csv(cimis_meta_csv)

        active_ids = sorted(cimis_full["station_id"].unique().tolist())
        active_meta = meta_df[meta_df["station_id"].isin(active_ids)].sort_values("distance_to_coast_km").reset_index(drop=True)
        if re_pair_stations or "paired_cell_id" not in active_meta.columns:
            active_meta = pair_stations_to_native_cells(active_meta, cells_df, crs)
            active_meta.to_csv(m2_out / f"cimis_station_metadata_native_{year}.csv", index=False)

        meta_cols = ["station_id", "config_name", "latitude", "longitude", "distance_to_coast_km", "zone", "paired_cell_id", "dist_to_cell_km"]
        overlap = [c for c in meta_cols if c != "station_id" and c in cimis_full.columns]
        cimis_season = cimis_full[cimis_full["in_season_may_oct"]].drop(columns=overlap).merge(
            active_meta[meta_cols],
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

        offsets_df = compute_month_hour_offsets(paired, min_bin_n=min_bin_n)
        cell_map = map_cells_to_nearest_station(cells_df, active_meta, crs)
        era5 = apply_linear_scaling_correction(era5, cell_map, offsets_df)
        val_df, hw_df, shift_paired = run_insample_and_loso_validation(
            paired, offsets_df, active_meta, crs, tz_local, year, shift_hours, thresholds, mode_prefix=mode_prefix
        )
        offsets_df.to_csv(m2_out / f"month_hour_offsets_{year}.csv", index=False)
        cell_map.to_csv(m2_out / f"cell_to_station_mapping_{year}.csv", index=False)
        val_df.to_csv(m2_out / f"bias_correction_validation_{year}.csv", index=False)
        hw_df.to_csv(m2_out / f"heatwave_sep4_9_residuals_{year}.csv", index=False)
        if render_charts:
            render_m2_before_after(
                shift_paired,
                rel_c=thresholds["rel_415_C"],
                ral_c=thresholds["ral_415_C"],
                out_path=m2_out / "fig1_wbgt_before_after_correction.png",
                version_tag=f"M2 {mode_prefix} (Native Grid)",
            )
        results.update({"era5": era5, "offsets": offsets_df, "cell_map": cell_map, "validation": val_df, "heatwave": hw_df, "shift_paired": shift_paired})

    weather_out_pq = m2_out / f"weather_wbgt_{year}.parquet"
    era5.to_parquet(weather_out_pq, index=False)

    # Module 3 rules
    cell_ha = pd.read_csv(cell_ha_csv)
    active_ha = cell_ha[cell_ha["strawberry_ha"] > 0].copy()
    shift_all = era5[era5["local_hour"].isin(shift_hours)].copy()
    shift_active = shift_all.merge(
        active_ha[["cell_id", "nearest_place", "distance_to_coast_km", "zone", "strawberry_ha"]],
        on="cell_id",
        how="inner",
        suffixes=("_era5", ""),
    )
    for col in ("nearest_place", "distance_to_coast_km", "zone"):
        if f"{col}_era5" in shift_active.columns and col not in shift_active.columns:
            shift_active[col] = shift_active[f"{col}_era5"]

    daily_gr = build_daily_table(shift_active, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", cfg, thresholds)
    est_pairs = [("grid", daily_gr)]
    if mode == "station":
        daily_sr = build_daily_table(shift_active, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, thresholds)
        est_pairs = [("station_referenced", daily_sr), ("grid", daily_gr)]

    cell_rows, band_rows = [], []
    for est_name, ddf in est_pairs:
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
    cell_summary.to_csv(m3_out / f"cell_summary_m3_{year}.csv", index=False)
    band_summary_path = m3_out / f"band_summary_m3_{year}.csv"
    band_summary.to_csv(band_summary_path, index=False)
    results.update({"cell_summary": cell_summary, "band_summary": band_summary})

    if mode == "station":
        pres_df = build_presentation_headline_table(band_summary, len(active_ha))
        season_unmet = compute_season_total_unmet_rest(daily_sr, daily_gr, len(active_ha))
        pres_df.to_csv(m3_out / f"presentation_headline_table_{year}.csv", index=False)
        season_unmet.to_csv(m3_out / f"season_total_unmet_rest_{year}.csv", index=False)
        if render_charts:
            render_m3_common_days_bars(daily_sr, daily_gr, m3_out / "fig2b_rest_common_days.png", version_tag="M3 v002 (Native Grid)")
        if run_reconcile:
            cfg_p = config_path if config_path is not None else get_project_root() / "config" / "pajaro_salinas.yaml"
            recon_df = reconcile_rel300_independent(cfg_p, weather_out_pq, cell_ha_csv, band_summary_path)
            recon_df.to_csv(m3_out / "reconciliation_rel300_check.csv", index=False)
            assert bool((recon_df["status"] == "MATCH").all()), "Independent REL 300 W reconciliation failed!"
            results["reconciliation"] = recon_df
        results.update({"headline": pres_df, "season_unmet": season_unmet})
    else:
        grid_head = build_grid_only_headline_table(daily_gr, band_summary, len(active_ha))
        grid_unmet = compute_season_total_unmet_rest_grid_only(daily_gr, len(active_ha))
        hw_summary, hw_daily = find_hottest_6day_spell(era5, active_ha, cfg, thresholds)
        grid_head.to_csv(m3_out / f"grid_only_headline_table_{year}.csv", index=False)
        grid_unmet.to_csv(m3_out / f"grid_only_season_unmet_rest_{year}.csv", index=False)
        pd.DataFrame([hw_summary]).to_csv(m3_out / f"hottest_6day_spell_summary_{year}.csv", index=False)
        hw_daily.to_csv(m3_out / f"hottest_6day_spell_daily_{year}.csv", index=False)
        results.update({
            "grid_headline": grid_head,
            "grid_season_unmet": grid_unmet,
            "hottest_6day_summary": hw_summary,
            "hottest_6day_daily": hw_daily,
        })

    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hiddenheat", description="Hidden Heat WBGT & regulatory rest-gap CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the Hidden Heat native-grid M2+M3 pipeline for a target year and mode")
    run_p.add_argument("--year", type=int, default=2022, help="Target agricultural season year (default: 2022)")
    run_p.add_argument("--mode", choices=["grid", "station"], default="station", help="'grid' (ERA5-Land only) or 'station' (station-referenced + grid)")
    run_p.add_argument("--config", type=str, default=None, help="Path to YAML config (default: config/pajaro_salinas.yaml)")
    run_p.add_argument("--out-dir", type=str, default=None, help="Output directory (default: outputs/<region>/<year>/<mode>)")
    run_p.add_argument("--m3-out-dir", type=str, default=None, help="Optional separate M3 output directory")
    run_p.add_argument("--live-gee", action="store_true", help="Run live native-grid Earth Engine extraction instead of using cached inputs")
    run_p.add_argument("--fields-geoparquet", type=str, default=None, help="DWR fields GeoParquet for --live-gee")
    run_p.add_argument("--cached-era5", type=str, default=None, help="Cached ERA5-Land Parquet for offline run")
    run_p.add_argument("--cells-meta", type=str, default=None, help="Cells metadata CSV")
    run_p.add_argument("--cell-ha", type=str, default=None, help="Per-cell strawberry hectares CSV")
    run_p.add_argument("--cached-cimis", type=str, default=None, help="Cached CIMIS hourly Parquet")
    run_p.add_argument("--cimis-meta", type=str, default=None, help="CIMIS station metadata CSV")
    run_p.add_argument("--mode-prefix", type=str, default="v004", help="Validation mode label prefix (default: v004)")
    run_p.add_argument("--render-charts", action="store_true", help="Also render M2 before/after and M3 common-days charts")
    run_p.add_argument("--reconcile", action="store_true", help="Run independent zero-pipeline-import REL 300 W reconciliation")
    return parser


def resolve_station_cimis_inputs(
    year: int,
    cfg: Dict[str, Any],
    root: Path,
    out_dir: Path,
    cached_cimis_arg: Optional[str] = None,
    cimis_meta_arg: Optional[str] = None,
    live_gee: bool = False,
) -> tuple[Path, Path, bool]:
    """Resolve year-specific CIMIS hourly + metadata paths, fetching live via CIMIS API if absent."""
    out_dir.mkdir(parents=True, exist_ok=True)
    year_cimis_pq = out_dir / f"cimis_hourly_{year}.parquet"
    year_meta_csv = out_dir / f"cimis_station_metadata_{year}.csv"

    # 1. Resolve year-specific hourly CIMIS parquet (no hard-coded version folder)
    if cached_cimis_arg:
        cimis_pq = Path(cached_cimis_arg)
        if not cimis_pq.exists():
            raise FileNotFoundError(f"Specified --cached-cimis file not found: {cimis_pq}")
    elif year_cimis_pq.exists():
        cimis_pq = year_cimis_pq
    else:
        local_matches = (
            sorted((root / "outputs" / "m2_wbgt").glob(f"*/cimis_hourly_{year}.parquet"))
            if (not live_gee and (root / "outputs" / "m2_wbgt").exists())
            else []
        )
        if local_matches:
            cimis_pq = local_matches[0]
        else:
            print(f"CIMIS hourly cache not found for {year}; fetching via CIMIS Web API -> {year_cimis_pq} ...")
            cimis_df = fetch_cimis_season(year, cfg)
            if cimis_df.empty:
                raise RuntimeError(f"CIMIS Web API returned zero hourly records for {year}.")
            cimis_df.to_parquet(year_cimis_pq, index=False)
            cimis_pq = year_cimis_pq

    # 2. Resolve CIMIS station metadata CSV
    re_pair = live_gee
    if cimis_meta_arg:
        cimis_meta = Path(cimis_meta_arg)
        if not cimis_meta.exists():
            raise FileNotFoundError(f"Specified --cimis-meta file not found: {cimis_meta}")
    elif year_meta_csv.exists():
        cimis_meta = year_meta_csv
        re_pair = True
    else:
        local_meta = (
            sorted((root / "outputs" / "m2_wbgt").glob(f"*/cimis_station_metadata_native_{year}.csv"))
            + sorted((root / "outputs" / "m2_wbgt").glob(f"*/cimis_station_metadata_{year}.csv"))
            if (not live_gee and (root / "outputs" / "m2_wbgt").exists())
            else []
        )
        if local_meta:
            cimis_meta = local_meta[0]
        else:
            print(f"CIMIS station metadata not found for {year}; fetching via CIMIS Web API -> {year_meta_csv} ...")
            meta_df = fetch_cimis_station_metadata(cfg)
            meta_df.to_csv(year_meta_csv, index=False)
            cimis_meta = year_meta_csv
            re_pair = True

    return cimis_pq, cimis_meta, re_pair


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    root = get_project_root()

    if args.command == "run":
        supported_years = [int(y) for y in cfg.get("time", {}).get("years_supported", [])]
        if supported_years and int(args.year) not in supported_years:
            raise ValueError(
                f"Year {args.year} is not wired in config (wired and tested: {sorted(supported_years)}). "
                "DWR MAIN_CROP also exists for 2019–2021 — add the year's REST URL to config "
                "fields.dwr_rest_urls and time.years_supported to enable (untested)."
            )
        region = cfg.get("project", {}).get("region_id", "pajaro_salinas")
        out_dir = Path(args.out_dir) if args.out_dir else root / "outputs" / region / str(args.year) / args.mode
        m3_out_dir = Path(args.m3_out_dir) if args.m3_out_dir else None

        if args.live_gee:
            fields_pq = Path(args.fields_geoparquet) if args.fields_geoparquet else out_dir / f"m1_fields_dwr_main_{args.year}.geoparquet"
            live_res = extract_native_grid_live(args.year, cfg, fields_pq, out_dir)
            era5_pq = out_dir / f"weather_wbgt_{args.year}.parquet"
            live_res["era5"].to_parquet(era5_pq, index=False)
            cells_meta = out_dir / f"native_cells_meta_{args.year}.csv"
            cell_ha = out_dir / f"strawberry_ha_per_native_cell_{args.year}.csv"
            re_pair = True
        else:
            era5_pq = Path(args.cached_era5) if args.cached_era5 else root / "outputs" / "m2_wbgt" / "v004" / f"weather_wbgt_{args.year}.parquet"
            cells_meta = Path(args.cells_meta) if args.cells_meta else root / "outputs" / "m2_wbgt" / "v004" / f"native_cells_meta_{args.year}.csv"
            cell_ha = Path(args.cell_ha) if args.cell_ha else root / "outputs" / "m2_wbgt" / "v004" / f"strawberry_ha_per_native_cell_{args.year}.csv"
            re_pair = False
            if not era5_pq.exists():
                print(f"Cached ERA5-Land input not found at {era5_pq}. Supply --cached-era5 or pass --live-gee.", file=sys.stderr)
                return 2

        cimis_pq = None
        cimis_meta = None
        if args.mode == "station":
            cimis_pq, cimis_meta, re_pair_cimis = resolve_station_cimis_inputs(
                year=args.year,
                cfg=cfg,
                root=root,
                out_dir=out_dir,
                cached_cimis_arg=args.cached_cimis,
                cimis_meta_arg=args.cimis_meta,
                live_gee=args.live_gee,
            )
            re_pair = re_pair or re_pair_cimis

        res = run_cached_pipeline(
            year=args.year,
            mode=args.mode,
            cfg=cfg,
            era5_input_pq=era5_pq,
            cells_meta_csv=cells_meta,
            cell_ha_csv=cell_ha,
            out_dir=out_dir,
            cimis_pq=cimis_pq,
            cimis_meta_csv=cimis_meta,
            m3_out_dir=m3_out_dir,
            mode_prefix=args.mode_prefix,
            render_charts=args.render_charts,
            run_reconcile=args.reconcile,
            re_pair_stations=re_pair,
            config_path=Path(args.config) if args.config else None,
        )
        print(f"hiddenheat run completed cleanly -> {out_dir} (mode={args.mode}, year={args.year}, M3 rows={len(res['band_summary'])})")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
