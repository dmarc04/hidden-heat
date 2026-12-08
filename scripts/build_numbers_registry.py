"""Build docs/numbers_registry.csv strictly from pipeline output files and NIOSH formulas.

Usage:
    python scripts/build_numbers_registry.py

Every numeric value is read programmatically from saved CSV/Parquet/GeoParquet outputs
or computed directly from config parameters — never hand-typed.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import geopandas as gpd
import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.rules.gap import build_daily_table
from hiddenheat.rules.niosh import get_niosh_thresholds


def build_registry(root: Path | None = None) -> pd.DataFrame:
    """Assemble the complete numbers registry from verified project output files."""
    root = root or get_project_root()
    cfg = load_config()
    tz_local = cfg["project"]["timezone_local"]
    shift_hrs = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]

    rows: List[Dict[str, Any]] = []

    def add(key: str, value: Any, unit: str, decimals: int, source_file: str, column: str, row_filter: str) -> None:
        if isinstance(value, (float, int)) and not isinstance(value, bool):
            val_out: Any = int(round(value)) if decimals == 0 else round(float(value), decimals)
        else:
            val_out = value
        rows.append({
            "key": key,
            "value": val_out,
            "unit": unit,
            "decimals": decimals,
            "source_file": source_file,
            "column": column,
            "row_filter": row_filter,
        })

    # ------------------------------------------------------------------
    # 1. NIOSH REL / RAL thresholds from NIOSH (2016) equations & config
    # ------------------------------------------------------------------
    r_cfg = cfg["module3_rules"]
    m_mod = float(r_cfg["workloads_W"]["moderate"])
    m_hvy = float(r_cfg["workloads_W"]["heavy"])
    m_rest = float(r_cfg["metabolic_rest_W"])
    for label, m_w in [("300w", m_mod), ("415w", m_hvy), ("115w_rest", m_rest)]:
        rel_c = 56.7 - 11.5 * math.log10(m_w)
        ral_c = 59.9 - 14.1 * math.log10(m_w)
        add(f"niosh_rel_{label}_C", rel_c, "degC", 2, "config/pajaro_salinas.yaml", "module3_rules.workloads_W / metabolic_rest_W", f"56.7 - 11.5*log10({m_w:.0f})")
        add(f"niosh_ral_{label}_C", ral_c, "degC", 2, "config/pajaro_salinas.yaml", "module3_rules.workloads_W / metabolic_rest_W", f"59.9 - 14.1*log10({m_w:.0f})")
    add("calosha_3395_trigger_C", float(r_cfg["baseline_rule_3395"]["trigger_air_temp_C"]), "degC", 1, "config/pajaro_salinas.yaml", "module3_rules.baseline_rule_3395.trigger_air_temp_C", "config")
    add("iwc_order14_baseline_rest_min", float(r_cfg["baseline_rest_iwc_order_14"]["daily_minutes_9h_shift"]), "min/day", 0, "config/pajaro_salinas.yaml", "module3_rules.baseline_rest_iwc_order_14.daily_minutes_9h_shift", "config")

    # ------------------------------------------------------------------
    # 2. Field counts & hectares (2022 v004/v005 & 2023 v005_2023_grid)
    # ------------------------------------------------------------------
    for yr, cell_ha_rel, fld_rel in [
        (2022, "outputs/m2_wbgt/v004/strawberry_ha_per_native_cell_2022.csv", "outputs/m2_wbgt/v004/dwr_fields_with_native_cell_v004.geoparquet"),
        (2023, "outputs/m2_wbgt/v005_2023_grid/strawberry_ha_per_native_cell_2023.csv", "outputs/m2_wbgt/v005_2023_grid/dwr_fields_with_native_cell_2023.geoparquet"),
    ]:
        ch = pd.read_csv(root / cell_ha_rel)
        fg = gpd.read_parquet(root / fld_rel)
        active = ch[ch["strawberry_ha"] > 0]
        add(f"fields_{yr}_count_total", int(len(fg)), "fields", 0, fld_rel, "field_id", "all MAIN_CROP==T20")
        add(f"fields_{yr}_ha_total", float(ch["strawberry_ha"].sum()), "ha", 2, cell_ha_rel, "strawberry_ha", "all cells")
        add(f"fields_{yr}_active_cells", int(len(active)), "cells", 0, cell_ha_rel, "cell_id", "strawberry_ha>0")
        add(f"fields_{yr}_borrowed_count", int(ch["borrowed_field_count"].sum()), "fields", 0, cell_ha_rel, "borrowed_field_count", "all cells")
        add(f"fields_{yr}_borrowed_ha", float(ch["borrowed_ha"].sum()), "ha", 2, cell_ha_rel, "borrowed_ha", "all cells")
        tot_ha = float(ch["strawberry_ha"].sum())
        for z in ["coastal", "mid_valley", "inland"]:
            z_ha = float(ch[ch["zone"] == z]["strawberry_ha"].sum())
            add(f"fields_{yr}_cellzone_{z}_ha", z_ha, "ha", 2, cell_ha_rel, "strawberry_ha", f"zone=={z}")
            add(f"fields_{yr}_cellzone_{z}_pct", 100.0 * z_ha / tot_ha, "pct", 2, cell_ha_rel, "strawberry_ha", f"zone=={z} / total")

    # 2022 any-col T20 sensitivity + M1 v005 field-centroid bands
    any_rel = "outputs/m1_fields/v004/m1_fields_dwr_2022.geoparquet"
    if (root / any_rel).exists():
        g_any = gpd.read_parquet(root / any_rel)
        add("fields_2022_anycol_count", int(len(g_any)), "fields", 0, any_rel, "geometry", "any crop col == T20")
        add("fields_2022_anycol_ha", float(g_any.to_crs(cfg["project"]["crs_analysis"]).geometry.area.sum() / 1e4), "ha", 2, any_rel, "geometry.area", "any crop col == T20")
    m1_band_rel = "outputs/m1_fields/v005/dwr_main_2022_area_by_band_and_county.csv"
    if (root / m1_band_rel).exists():
        m1b = pd.read_csv(root / m1_band_rel)
        for region_txt, slug in [("Coastal (<10 km)", "coastal"), ("Mid-Valley (10-20 km)", "mid_valley"), ("Inland (>=20 km)", "inland")]:
            sub = m1b[m1b["region"] == region_txt]
            if len(sub):
                add(f"fields_2022_centroid_{slug}_ha", float(sub["dwr_main_ha"].iloc[0]), "ha", 2, m1_band_rel, "dwr_main_ha", f"region=={region_txt}")

    # ------------------------------------------------------------------
    # 3. M3 Band summaries, headlines & season unmet rest (2022 v002; 2023 station + grid-only)
    # ------------------------------------------------------------------
    m3_specs = [
        ("2022_v002", "outputs/m3_rules/v002/band_summary_m3_2022.csv", "outputs/m3_rules/v002/season_total_unmet_rest_2022.csv"),
        ("2023_station", "outputs/m3_rules/v004_2023_station/band_summary_m3_2023.csv", "outputs/m3_rules/v004_2023_station/season_total_unmet_rest_2023.csv"),
        ("2023_grid_only", "outputs/m3_rules/v003_2023_grid/band_summary_m3_2023.csv", "outputs/m3_rules/v003_2023_grid/grid_only_season_unmet_rest_2023.csv"),
    ]
    for tag, bs_rel, su_rel in m3_specs:
        bs = pd.read_csv(root / bs_rel)
        for _, r in bs.iterrows():
            est = str(r["estimate"])
            gid = str(r["group_id"])
            lim = str(r["limit_key"])
            rf = f"estimate=={est} & group_id=={gid} & limit_key=={lim}"
            add(f"m3_{tag}_{est}_{gid}_{lim}_exc_hrs", float(r["season_exc_hrs"]), "hrs/season", 1, bs_rel, "season_exc_hrs", rf)
            add(f"m3_{tag}_{est}_{gid}_{lim}_exc_days", float(r["season_exc_days"]), "days/season", 1, bs_rel, "season_exc_days", rf)
            if lim == "rel_300":
                add(f"m3_{tag}_{est}_{gid}_3395_days", float(r["season_3395_trigger_days"]), "days/season", 1, bs_rel, "season_3395_trigger_days", rf)
                add(f"m3_{tag}_{est}_{gid}_rel300_exc_day_gap_min", float(r["exceed_day_mean_headline_gap_min"]), "min/day", 1, bs_rel, "exceed_day_mean_headline_gap_min", rf)

        su = pd.read_csv(root / su_rel)
        for _, r in su.iterrows():
            band_slug = str(r["band"]).split(" (")[0].lower().replace("-", "_").replace(" ", "_")
            lim_slug = str(r["limit"]).split(" (")[0].lower().replace(" ", "_")
            rf = f"band=={r['band']} & limit=={r['limit']}"
            if "unmet_rest_sr_min" in su.columns:
                add(f"m3_{tag}_sr_{band_slug}_{lim_slug}_unmet_min", float(r["unmet_rest_sr_min"]), "min/season", 1, su_rel, "unmet_rest_sr_min", rf)
            if "unmet_rest_grid_min" in su.columns:
                add(f"m3_{tag}_grid_{band_slug}_{lim_slug}_unmet_min", float(r["unmet_rest_grid_min"]), "min/season", 1, su_rel, "unmet_rest_grid_min", rf)

    # 2023 weather on 2022 field set via exact M3 pipeline function (build_daily_table + get_niosh_thresholds)
    w23_rel = "outputs/m2_wbgt/v005_2023_grid/weather_wbgt_2023.parquet"
    ha22_rel = "outputs/m2_wbgt/v004/strawberry_ha_per_native_cell_2022.csv"
    w23 = pd.read_parquet(root / w23_rel)
    w23["time_utc"] = pd.to_datetime(w23["time_utc"], utc=True)
    w23["time_local"] = w23["time_utc"].dt.tz_convert(tz_local)
    w23["local_hour"] = w23["time_local"].dt.hour
    w23["date_pdt"] = w23["time_local"].dt.strftime("%Y-%m-%d")
    ha22 = pd.read_csv(root / ha22_rel)
    act22_ha = ha22[ha22["strawberry_ha"] > 0].copy()
    sh23 = w23[w23["local_hour"].isin(shift_hrs)].merge(
        act22_ha[["cell_id", "nearest_place", "distance_to_coast_km", "zone", "strawberry_ha"]],
        on="cell_id",
        how="inner",
        suffixes=("_era5", ""),
    )
    thresholds = get_niosh_thresholds(cfg)
    daily_23_on_22 = build_daily_table(sh23, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", cfg, thresholds)
    cell_exc_23_on_22 = daily_23_on_22.groupby("cell_id", as_index=False).agg(
        exc_rel_300=("exc_hrs_rel_300", "sum"),
        strawberry_ha=("strawberry_ha", "first"),
        zone=("zone", "first"),
    )
    for z in ["coastal", "mid_valley", "inland", "all_study_area"]:
        sub = cell_exc_23_on_22 if z == "all_study_area" else cell_exc_23_on_22[cell_exc_23_on_22["zone"] == z]
        wmean = float((sub["exc_rel_300"] * sub["strawberry_ha"]).sum() / sub["strawberry_ha"].sum())
        add(f"m3_2023_weather_on_2022_fields_{z}_rel300_hrs", wmean, "hrs/season", 2, f"{w23_rel} x {ha22_rel}", "exc_hrs_rel_300 (build_daily_table >= 28.2 C) * strawberry_ha", f"zone=={z}")

    # Common-day rest values (fig2b, 2022 v002) per estimate x band
    fig2b_rel = "outputs/m3_rules/v002/common_day_rest_fig2b_2022.csv"
    if (root / fig2b_rel).exists():
        f2b = pd.read_csv(root / fig2b_rel)
        for _, r in f2b.iterrows():
            est = str(r["estimate"])
            bnd = str(r["band"])
            rf = f"estimate=={est} & band=={bnd}"
            add(f"fig2b_2022_v002_{est}_{bnd}_days", float(r["ha_days"]), "days", 1, fig2b_rel, "ha_days", rf)
            add(f"fig2b_2022_v002_{est}_{bnd}_curr_min", float(r["curr"]), "min/day", 1, fig2b_rel, "curr", rf)
            add(f"fig2b_2022_v002_{est}_{bnd}_r300_min", float(r["r300"]), "min/day", 1, fig2b_rel, "r300", rf)
            add(f"fig2b_2022_v002_{est}_{bnd}_r415_min", float(r["r415"]), "min/day", 1, fig2b_rel, "r415", rf)

    # Exact 2-dec 2022 SR & grid REL 300 W hrs from cell_summary
    cs22_rel = "outputs/m3_rules/v002/cell_summary_m3_2022.csv"
    cs22 = pd.read_csv(root / cs22_rel)
    for est in ["station_referenced", "grid"]:
        sc = cs22[(cs22["estimate"] == est) & (cs22["limit_key"] == "rel_300")].merge(
            ha22[["cell_id", "zone"]], left_on="group_id", right_on="cell_id", how="left"
        )
        for z in ["coastal", "mid_valley", "inland", "all_study_area"]:
            sub = sc if z == "all_study_area" else sc[sc["zone"] == z]
            wmean = float((sub["season_exc_hrs"] * sub["strawberry_ha"]).sum() / sub["strawberry_ha"].sum())
            add(f"m3_2022_v002_{est}_{z}_rel300_hrs_exact2d", wmean, "hrs/season", 2, cs22_rel, "season_exc_hrs (ha-weighted)", f"estimate=={est} & zone=={z}")

    # ------------------------------------------------------------------
    # 4. Validation: pooled + per-station bias, RMSE, r, LOSO (2022 & 2023)
    # ------------------------------------------------------------------
    for yr, val_rel in [
        (2022, "outputs/m2_wbgt/v004/bias_correction_validation_2022.csv"),
        (2023, "outputs/m2_wbgt/v006_2023_station/bias_correction_validation_2023.csv"),
    ]:
        vdf = pd.read_csv(root / val_rel)
        for _, r in vdf.iterrows():
            m_slug = "uncorr" if "uncorrected" in str(r["mode"]) else ("insample" if "insample" in str(r["mode"]) else "loso")
            st_slug = "pooled" if int(r["station_id"]) == 0 else f"stn{int(r['station_id'])}"
            rf = f"mode=={r['mode']} & station_id=={int(r['station_id'])}"
            add(f"val_{yr}_{m_slug}_{st_slug}_n", int(r["n_wbgt"]), "hrs", 0, val_rel, "n_wbgt", rf)
            add(f"val_{yr}_{m_slug}_{st_slug}_wbgt_bias_C", float(r["wbgt_bias_C"]), "degC", 3, val_rel, "wbgt_bias_C", rf)
            add(f"val_{yr}_{m_slug}_{st_slug}_wbgt_rmse_C", float(r["wbgt_rmse_C"]), "degC", 3, val_rel, "wbgt_rmse_C", rf)
            add(f"val_{yr}_{m_slug}_{st_slug}_wbgt_r", float(r["wbgt_r"]), "dimensionless", 4, val_rel, "wbgt_r", rf)
            add(f"val_{yr}_{m_slug}_{st_slug}_temp_bias_C", float(r["temp_bias_C"]), "degC", 3, val_rel, "temp_bias_C", rf)

    # ------------------------------------------------------------------
    # 5. Heat-spell residuals (2022 v004 Sep 4-9 & 2023 Oct 3-8)
    # ------------------------------------------------------------------
    hw22_rel = "outputs/m2_wbgt/v004/heatwave_sep4_9_residuals_2022.csv"
    hw22 = pd.read_csv(root / hw22_rel)
    hw22_sh = hw22[hw22["window"] == "heatwave_sep4_9_shift_07_15"]
    for _, r in hw22_sh.iterrows():
        m_slug = "uncorr" if "uncorrected" in str(r["mode"]) else ("insample" if "insample" in str(r["mode"]) else "loso")
        st_slug = "pooled" if int(r["station_id"]) == 0 else f"stn{int(r['station_id'])}"
        rf = f"window==heatwave_sep4_9_shift_07_15 & mode=={r['mode']} & station_id=={int(r['station_id'])}"
        add(f"hw_2022_sep4_9_{m_slug}_{st_slug}_wbgt_bias_C", float(r["wbgt_bias_C"]), "degC", 3, hw22_rel, "wbgt_bias_C", rf)
        add(f"hw_2022_sep4_9_{m_slug}_{st_slug}_wbgt_rmse_C", float(r["wbgt_rmse_C"]), "degC", 3, hw22_rel, "wbgt_rmse_C", rf)

    hw23_rel = "outputs/m2_wbgt/v006_2023_station/heatwave_oct3_8_residuals_2023.csv"
    hw23 = pd.read_csv(root / hw23_rel)
    for _, r in hw23.iterrows():
        m_slug = "uncorr" if "uncorrected" in str(r["mode"]) else ("insample" if "insample" in str(r["mode"]) else "loso")
        st_slug = "pooled" if int(r["station_id"]) == 0 else f"stn{int(r['station_id'])}"
        rf = f"mode=={r['mode']} & station_id=={int(r['station_id'])}"
        add(f"hw_2023_oct3_8_{m_slug}_{st_slug}_wbgt_bias_C", float(r["wbgt_bias_C"]), "degC", 3, hw23_rel, "wbgt_bias_C", rf)
        add(f"hw_2023_oct3_8_{m_slug}_{st_slug}_wbgt_rmse_C", float(r["wbgt_rmse_C"]), "degC", 3, hw23_rel, "wbgt_rmse_C", rf)

    # ------------------------------------------------------------------
    # 6. Station missing hours (2022 & 2023) + Sep 14:00 offsets + 209 monthly
    # ------------------------------------------------------------------
    vars_chk = ["air_temp_C", "rel_hum_pct", "dew_point_C", "sol_rad_W_m2", "wind_speed_2m_mps"]
    for yr, pq_rel, off_rel in [
        (2022, "outputs/m2_wbgt/v002/cimis_hourly_2022.parquet", "outputs/m2_wbgt/v004/month_hour_offsets_2022.csv"),
        (2023, "outputs/m2_wbgt/v005_2023_station/cimis_hourly_2023.parquet", "outputs/m2_wbgt/v006_2023_station/month_hour_offsets_2023.csv"),
    ]:
        cdf = pd.read_parquet(root / pq_rel)
        cdf = cdf[cdf["in_season_may_oct"]].copy()
        for sid, g in cdf.groupby("station_id"):
            miss_rows = 4416 - len(g)
            for v in vars_chk:
                n_miss = int(g[v].isna().sum()) + miss_rows
                add(f"cimis_{yr}_stn{int(sid)}_miss_{v}", n_miss, "hrs", 0, pq_rel, v, f"in_season_may_oct & station_id=={int(sid)} (isna)")
            any_m = int(g[["air_temp_C", "rel_hum_pct", "sol_rad_W_m2", "wind_speed_2m_mps"]].isna().any(axis=1).sum()) + miss_rows
            add(f"cimis_{yr}_stn{int(sid)}_miss_any_wbgt_input", any_m, "hrs", 0, pq_rel, "T,RH,sol,wind", f"in_season_may_oct & station_id=={int(sid)} (any isna)")

        odf = pd.read_csv(root / off_rel)
        add(f"offsets_{yr}_wbgt_fallback_bins", int(odf["wbgt_used_fallback"].sum()), "bins", 0, off_rel, "wbgt_used_fallback", "all 576 bins")
        add(f"offsets_{yr}_wbgt_min_n", int(odf["n_wbgt"].min()), "hrs/bin", 0, off_rel, "n_wbgt", "all 576 bins")
        sep14 = odf[(odf["month"] == 9) & (odf["local_hour"] == 14)]
        for _, r in sep14.iterrows():
            add(f"offset_{yr}_sep14_stn{int(r['station_id'])}_wbgt_C", float(r["wbgt_offset_C"]), "degC", 4, off_rel, "wbgt_offset_C", f"month==9 & local_hour==14 & station_id=={int(r['station_id'])}")
        add(f"offset_{yr}_sep14_min_wbgt_C", float(sep14["wbgt_offset_C"].min()), "degC", 2, off_rel, "wbgt_offset_C", "month==9 & local_hour==14 (min)")
        add(f"offset_{yr}_sep14_max_wbgt_C", float(sep14["wbgt_offset_C"].max()), "degC", 2, off_rel, "wbgt_offset_C", "month==9 & local_hour==14 (max)")

        if yr == 2023:
            cdf["time_utc"] = pd.to_datetime(cdf["time_utc"], utc=True)
            cdf["month"] = cdf["time_utc"].dt.tz_convert(tz_local).dt.month
            g209 = cdf[cdf["station_id"] == 209]
            o209 = odf[odf["station_id"] == 209]
            for m in range(5, 11):
                add(f"cimis_2023_stn209_m{m:02d}_miss_wind_hrs", int(g209[g209["month"] == m]["wind_speed_2m_mps"].isna().sum()), "hrs", 0, pq_rel, "wind_speed_2m_mps", f"station_id==209 & month=={m}")
                add(f"offsets_2023_stn209_m{m:02d}_min_n_wbgt", int(o209[o209["month"] == m]["n_wbgt"].min()), "hrs/bin", 0, off_rel, "n_wbgt", f"station_id==209 & month=={m}")

    # ------------------------------------------------------------------
    # 7. Worked example (2022-09-06 14:00 PDT)
    # ------------------------------------------------------------------
    we_rel = "docs/worked_example_2022-09-06_1400.csv"
    we = pd.read_csv(root / we_rel)
    we_cols = [
        ("air_temp_C", "degC", 4),
        ("rel_hum_pct", "pct", 4),
        ("wind_2m_mps", "m/s", 4),
        ("solar_global_W_m2", "W/m2", 4),
        ("fdir", "dimensionless", 6),
        ("solar_direct_W_m2", "W/m2", 4),
        ("cos_zenith", "dimensionless", 6),
        ("pressure_hPa", "hPa", 4),
        ("engine_Tnwb_C", "degC", 4),
        ("engine_Tg_C", "degC", 4),
        ("engine_Ta_C", "degC", 4),
        ("wbgt_C", "degC", 4),
        ("sep14_wbgt_offset_C", "degC", 4),
        ("wbgt_corrected_C", "degC", 4),
        ("hour_gap_grid_minus_stn_C", "degC", 4),
        ("residual_corr_minus_stn_C", "degC", 4),
    ]
    for _, r in we.iterrows():
        prefix = f"worked_{r['pair']}_{r['side']}"
        rf = f"pair=={r['pair']} & side=={r['side']}"
        for col, unit, dec in we_cols:
            if pd.notna(r[col]):
                add(f"{prefix}_{col}", float(r[col]), unit, dec, we_rel, col, rf)

    reg = pd.DataFrame(rows)
    assert reg["key"].is_unique, f"Duplicate registry keys found: {reg[reg['key'].duplicated()]['key'].tolist()}"
    return reg


def main() -> int:
    root = get_project_root()
    reg = build_registry(root)
    out = root / "docs" / "numbers_registry.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    reg.to_csv(out, index=False)
    print(f"Wrote {out.relative_to(root)} ({len(reg)} rows, {reg['key'].nunique()} unique keys).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
