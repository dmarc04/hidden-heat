"""Print provenance-backed v002 native-grid tables (station crosswalk, unmet rest, common-day fig2b, per-cell REL 300 W).

Used as the reproducible table generator for Hidden Heat TDD numbers.

How to run:
    .venv\\Scripts\\python.exe scripts/print_v002_tables.py
"""

from pathlib import Path

import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.rules.gap import build_daily_table
from hiddenheat.rules.niosh import get_niosh_thresholds
from hiddenheat.viz.charts import render_m3_common_days_bars


def main() -> None:
    root = get_project_root()
    m2_v2 = root / "outputs" / "m2_wbgt" / "v002"
    m2_v3 = root / "outputs" / "m2_wbgt" / "v003"
    m2_v4 = root / "outputs" / "m2_wbgt" / "v004"
    m3_v2 = root / "outputs" / "m3_rules" / "v002"

    print("=== 1. PER-STATION v003 vs v004 PAIRED NATIVE PIXEL ===")
    st3 = pd.read_csv(m2_v2 / "cimis_station_metadata_2022.csv")
    st4 = pd.read_csv(m2_v4 / "cimis_station_metadata_native_2022.csv")
    xw = pd.read_csv(m3_v2 / "native_cells_crosswalk_v004.csv")
    v3_val = pd.read_csv(m2_v3 / "bias_correction_validation_2022.csv")
    v4_val = pd.read_csv(m2_v4 / "bias_correction_validation_2022.csv")
    u3 = v3_val[v3_val["mode"] == "v003_rural_uncorrected"].set_index("station_id")
    u4 = v4_val[v4_val["mode"] == "v004_rural_uncorrected"].set_index("station_id")

    c3_to_nat = {
        r["v003 C-ID (Same Native Pixel)"].replace("C", "cell_"): r["Native Cell ID"]
        for _, r in xw.iterrows()
        if str(r["v003 C-ID (Same Native Pixel)"]).startswith("C")
    }
    st3_m = st3[st3["station_id"].isin([209, 129, 116, 214])].set_index("station_id")
    for _, r4 in st4.iterrows():
        sid = int(r4["station_id"])
        c3 = str(st3_m.loc[sid, "paired_cell_id"])
        c3_short = c3.replace("cell_", "C")
        d3 = float(st3_m.loc[sid, "dist_to_cell_km"])
        d4 = float(r4["dist_to_cell_km"])
        b3 = float(u3.loc[sid, "wbgt_bias_C"])
        b4 = float(u4.loc[sid, "wbgt_bias_C"])
        print(
            f"  {sid} ({r4['config_name']:19s}): v003 {c3_short} -> {c3_to_nat[c3]} "
            f"({d3:.2f} km, bias {b3:+.3f} C) | v004 {r4['paired_cell_id']} ({d4:.2f} km, bias {b4:+.3f} C)"
        )

    print("\n=== 2. v002 SEASON TOTAL UNMET REST (outputs/m3_rules/v002/season_total_unmet_rest_2022.csv) ===")
    print(pd.read_csv(m3_v2 / "season_total_unmet_rest_2022.csv").to_string(index=False))

    print("\n=== 3. v002 PER-CELL REL 300 W EXCEEDANCE HOURS (outputs/m3_rules/v002/cell_summary_m3_2022.csv) ===")
    cs = pd.read_csv(m3_v2 / "cell_summary_m3_2022.csv")
    r300 = cs[cs["limit_key"] == "rel_300"].pivot(
        index=["group_id", "group_label", "strawberry_ha"],
        columns="estimate",
        values="season_exc_hrs",
    ).reset_index()
    ha4 = pd.read_csv(m2_v4 / "strawberry_ha_per_native_cell_2022.csv")[
        ["cell_id", "nearest_place", "distance_to_coast_km", "zone", "borrowed_ha"]
    ]
    r300 = r300.merge(ha4, left_on="group_id", right_on="cell_id", how="left").sort_values(
        ["distance_to_coast_km", "group_id"]
    )
    print(
        r300[
            [
                "group_id",
                "nearest_place",
                "zone",
                "distance_to_coast_km",
                "strawberry_ha",
                "borrowed_ha",
                "station_referenced",
                "grid",
            ]
        ].to_string(index=False)
    )

    print("\n=== 4. v002 COMMON-DAY REST TABLE (FIG 2B VALUES) ===")
    cfg = load_config()
    th = get_niosh_thresholds(cfg)
    w4 = pd.read_parquet(m2_v4 / "weather_wbgt_2022.parquet")
    w4["time_utc"] = pd.to_datetime(w4["time_utc"], utc=True)
    w4["time_local"] = w4["time_utc"].dt.tz_convert(cfg["project"]["timezone_local"])
    w4["local_hour"] = w4["time_local"].dt.hour
    w4["date_pdt"] = w4["time_local"].dt.strftime("%Y-%m-%d")
    shift_hrs = [int(h) for h in cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
    act = pd.read_csv(m2_v4 / "strawberry_ha_per_native_cell_2022.csv")
    act = act[act["strawberry_ha"] > 0]
    sh = w4[w4["local_hour"].isin(shift_hrs)].merge(act[["cell_id", "strawberry_ha"]], on="cell_id", how="inner")
    dsr = build_daily_table(sh, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC", "station_referenced", cfg, th)
    dgr = build_daily_table(sh, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", cfg, th)
    fig2b_df = render_m3_common_days_bars(dsr, dgr, m3_v2 / "fig2b_rest_common_days.png", version_tag="M3 v002 (Native Grid)")
    fig2b_df.to_csv(m3_v2 / "common_day_rest_fig2b_2022.csv", index=False)
    print(fig2b_df.to_string(index=False))


if __name__ == "__main__":
    main()
