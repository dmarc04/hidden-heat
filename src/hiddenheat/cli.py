"""Command-line interface for Hidden Heat: `hiddenheat run --year YYYY --mode grid|station`."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.correct.bias import (
    apply_linear_scaling_correction,
    compute_month_hour_offsets,
    map_cells_to_nearest_station,
)
from hiddenheat.correct.validate import run_insample_and_loso_validation
from hiddenheat.fields.zones import ZONE_LABELS, ZONE_ORDER
from hiddenheat.rules.gap import (
    build_daily_table,
    build_presentation_headline_table,
    compute_season_total_unmet_rest,
    summarize_group,
)
from hiddenheat.rules.niosh import get_niosh_thresholds
from hiddenheat.wbgt.engine import compute_grid_wbgt_rural, compute_station_wbgt


def run_cached_pipeline(
    year: int,
    mode: str,
    cfg: dict,
    era5_input_pq: Path,
    cells_meta_csv: Path,
    cell_ha_csv: Path,
    out_dir: Path,
    cimis_pq: Optional[Path] = None,
    cimis_meta_csv: Optional[Path] = None,
) -> dict:
    """Run M2 WBGT (+ optional station bias correction) and M3 rules on cached weather inputs."""
    tz_local = cfg["project"]["timezone_local"]
    crs = cfg["project"]["crs_analysis"]
    shift_hours = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    min_bin_n = int(cfg["module2_wbgt"]["bias_correction"]["min_bin_n"])
    thresholds = get_niosh_thresholds(cfg)

    out_dir.mkdir(parents=True, exist_ok=True)
    era5 = pd.read_parquet(era5_input_pq)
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
    era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
    era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
    era5["month"] = era5["time_local"].dt.month
    era5["local_hour"] = era5["time_local"].dt.hour
    era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")

    era5 = compute_grid_wbgt_rural(era5, cfg)

    results = {"era5": era5}
    if mode == "station":
        assert cimis_pq is not None and cimis_meta_csv is not None, "Station mode requires CIMIS inputs."
        cells_df = pd.read_csv(cells_meta_csv)
        cimis_full = pd.read_parquet(cimis_pq)
        cimis_full["time_utc"] = pd.to_datetime(cimis_full["time_utc"], utc=True)
        cimis_full["time_local"] = cimis_full["time_utc"].dt.tz_convert(tz_local)
        meta_df = pd.read_csv(cimis_meta_csv)

        active_ids = sorted(cimis_full["station_id"].unique().tolist())
        active_meta = meta_df[meta_df["station_id"].isin(active_ids)].sort_values("distance_to_coast_km").reset_index(drop=True)

        cimis_season = cimis_full[cimis_full["in_season_may_oct"]].merge(
            active_meta[["station_id", "config_name", "latitude", "longitude", "distance_to_coast_km", "zone", "paired_cell_id", "dist_to_cell_km"]],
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
            paired, offsets_df, active_meta, crs, tz_local, year, shift_hours, thresholds, mode_prefix="run"
        )
        offsets_df.to_csv(out_dir / f"month_hour_offsets_{year}.csv", index=False)
        cell_map.to_csv(out_dir / f"cell_to_station_mapping_{year}.csv", index=False)
        val_df.to_csv(out_dir / f"bias_correction_validation_{year}.csv", index=False)
        hw_df.to_csv(out_dir / f"heatwave_sep4_9_residuals_{year}.csv", index=False)
        results.update({"era5": era5, "offsets": offsets_df, "cell_map": cell_map, "validation": val_df, "heatwave": hw_df, "shift_paired": shift_paired})

    era5.to_parquet(out_dir / f"weather_wbgt_{year}.parquet", index=False)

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
    cell_summary.to_csv(out_dir / f"cell_summary_m3_{year}.csv", index=False)
    band_summary.to_csv(out_dir / f"band_summary_m3_{year}.csv", index=False)
    results.update({"cell_summary": cell_summary, "band_summary": band_summary})

    if mode == "station":
        pres_df = build_presentation_headline_table(band_summary, len(active_ha))
        season_unmet = compute_season_total_unmet_rest(daily_sr, daily_gr, len(active_ha))
        pres_df.to_csv(out_dir / f"presentation_headline_table_{year}.csv", index=False)
        season_unmet.to_csv(out_dir / f"season_total_unmet_rest_{year}.csv", index=False)
        results.update({"headline": pres_df, "season_unmet": season_unmet})

    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hiddenheat", description="Hidden Heat WBGT & regulatory rest-gap CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the Hidden Heat M2+M3 pipeline for a target year and mode")
    run_p.add_argument("--year", type=int, default=2022, help="Target agricultural season year (default: 2022)")
    run_p.add_argument("--mode", choices=["grid", "station"], default="station", help="'grid' (ERA5-Land only) or 'station' (station-referenced + grid)")
    run_p.add_argument("--config", type=str, default=None, help="Path to YAML config (default: config/pajaro_salinas.yaml)")
    run_p.add_argument("--out-dir", type=str, default=None, help="Output directory (default: outputs/<region>/<year>/<mode>)")
    run_p.add_argument("--cached-era5", type=str, default=None, help="Optional cached ERA5-Land Parquet for offline run")
    run_p.add_argument("--cells-meta", type=str, default=None, help="Optional cells metadata CSV")
    run_p.add_argument("--cell-ha", type=str, default=None, help="Optional per-cell strawberry hectares CSV")
    run_p.add_argument("--cached-cimis", type=str, default=None, help="Optional cached CIMIS hourly Parquet")
    run_p.add_argument("--cimis-meta", type=str, default=None, help="Optional CIMIS station metadata CSV")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    root = get_project_root()

    if args.command == "run":
        region = cfg.get("project", {}).get("region_id", "pajaro_salinas")
        out_dir = Path(args.out_dir) if args.out_dir else root / "outputs" / region / str(args.year) / args.mode

        # Default to cached 2022 v004 (or v001/v003 fallback) if paths not explicitly provided
        era5_pq = Path(args.cached_era5) if args.cached_era5 else root / "outputs" / "m2_wbgt" / "v004" / f"weather_wbgt_{args.year}.parquet"
        cells_meta = Path(args.cells_meta) if args.cells_meta else root / "outputs" / "m2_wbgt" / "v004" / f"native_cells_meta_{args.year}.csv"
        cell_ha = Path(args.cell_ha) if args.cell_ha else root / "outputs" / "m2_wbgt" / "v004" / f"strawberry_ha_per_native_cell_{args.year}.csv"
        cimis_pq = Path(args.cached_cimis) if args.cached_cimis else root / "outputs" / "m2_wbgt" / "v002" / f"cimis_hourly_{args.year}.parquet"
        cimis_meta = Path(args.cimis_meta) if args.cimis_meta else root / "outputs" / "m2_wbgt" / "v004" / f"cimis_station_metadata_native_{args.year}.csv"

        if not era5_pq.exists():
            print(f"Cached ERA5-Land input not found at {era5_pq}. Supply --cached-era5 or run native GEE extraction first.", file=sys.stderr)
            return 2

        res = run_cached_pipeline(
            year=args.year,
            mode=args.mode,
            cfg=cfg,
            era5_input_pq=era5_pq,
            cells_meta_csv=cells_meta,
            cell_ha_csv=cell_ha,
            out_dir=out_dir,
            cimis_pq=cimis_pq if args.mode == "station" else None,
            cimis_meta_csv=cimis_meta if args.mode == "station" else None,
        )
        print(f"hiddenheat run completed cleanly -> {out_dir} (mode={args.mode}, year={args.year}, M3 rows={len(res['band_summary'])})")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
