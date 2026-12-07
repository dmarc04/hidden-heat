"""Step 4 Parity Tests (2022 Reproduction Before 2023 Run):
  1. DWR 2022 MAIN_CROP == 'T20' parity (1,459 fields, 6,227.29 ha).
  2. Grid-only mode on 2022 reproduces v002 grid column exactly:
     REL 300 W exceedance hrs coastal 4.73 / mid 15.93 / inland 28.73 / study 10.93;
     season unmet REL 300 grid 148.9 min.
  3. Hottest-6-day helper deterministic tie-breaking (ties -> earliest) and 2022 check.
"""

import unittest
from pathlib import Path

import geopandas as gpd
import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.fields.dwr import filter_dwr_fields
from hiddenheat.rules.gap import (
    GRID_ONLY_CAVEAT,
    build_daily_table,
    build_grid_only_headline_table,
    compute_season_total_unmet_rest_grid_only,
    summarize_group,
)
from hiddenheat.rules.heatwave import find_hottest_6day_spell
from hiddenheat.rules.niosh import get_niosh_thresholds


class TestStep4Parity(unittest.TestCase):
    """Verify every new Step 4 component reproduces 2022 v004/v002 exactly before 2023."""

    def setUp(self):
        self.root = get_project_root()
        self.cfg = load_config()
        self.thresholds = get_niosh_thresholds(self.cfg)

    def test_1_dwr_2022_main_crop_t20_counts_and_area(self):
        """DWR 2022 MAIN_CROP == 'T20' filter yields exact 1,459 fields and 6,227.29 ha."""
        gp = self.root / "outputs" / "m1_fields" / "v005" / "m1_fields_dwr_main_2022.geoparquet"
        if not gp.exists():
            self.skipTest("Local git-ignored outputs/m1_fields/v005 not present.")
        gdf = gpd.read_parquet(gp).to_crs(self.cfg["project"]["crs_analysis"])
        filt = filter_dwr_fields(gdf, "main_crop_t20")
        self.assertEqual(len(filt), 1459)
        self.assertAlmostEqual(float((filt.geometry.area / 1e4).sum()), 6227.29, places=2)

    def test_2_grid_only_mode_reproduces_2022_v002_exact(self):
        """Grid-only M3 tables on 2022 v004 reproduce coastal 4.73 / mid 15.93 / inland 28.73 / study 10.93 & 148.9 min."""
        w_pq = self.root / "outputs" / "m2_wbgt" / "v004" / "weather_wbgt_2022.parquet"
        ha_csv = self.root / "outputs" / "m2_wbgt" / "v004" / "strawberry_ha_per_native_cell_2022.csv"
        if not (w_pq.exists() and ha_csv.exists()):
            self.skipTest("Local git-ignored outputs/m2_wbgt/v004 not present.")

        tz_local = self.cfg["project"]["timezone_local"]
        shift_hours = [int(h) for h in self.cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]

        era5 = pd.read_parquet(w_pq)
        era5["time_utc"] = pd.to_datetime(era5["time_utc"], utc=True)
        era5["time_local"] = era5["time_utc"].dt.tz_convert(tz_local)
        era5["local_hour"] = era5["time_local"].dt.hour
        era5["date_pdt"] = era5["time_local"].dt.strftime("%Y-%m-%d")

        ha_df = pd.read_csv(ha_csv)
        active_ha = ha_df[ha_df["strawberry_ha"] > 0].copy()
        shift_active = era5[era5["local_hour"].isin(shift_hours)].merge(
            active_ha[["cell_id", "strawberry_ha"]], on="cell_id", how="inner"
        )
        daily_gr = build_daily_table(
            shift_active, "wbgt_rural_uncorrected_degC", "temperature_2m_degC", "grid", self.cfg, self.thresholds
        )
        band_rows = []
        for z, zl in [("coastal", "Coastal (<10 km)"), ("mid_valley", "Mid-Valley (10-20 km)"), ("inland", "Inland (>=20 km)")]:
            band_rows.extend(summarize_group(daily_gr[daily_gr["zone"] == z], z, zl, "grid"))
        band_rows.extend(summarize_group(daily_gr, "all_study_area", f"All Study Area ({len(active_ha)} cells)", "grid"))
        band_summary = pd.DataFrame(band_rows)

        grid_head = build_grid_only_headline_table(daily_gr, band_summary, len(active_ha))
        grid_unmet = compute_season_total_unmet_rest_grid_only(daily_gr, len(active_ha))

        self.assertTrue((grid_head["estimate_label"] == GRID_ONLY_CAVEAT).all())
        r300 = grid_head[grid_head["limit"] == "rel_300"].set_index("band")
        self.assertAlmostEqual(float(r300.loc["Coastal (<10 km)", "exc_hrs_grid"]), 4.73, places=2)
        self.assertAlmostEqual(float(r300.loc["Mid-Valley (10–20 km)", "exc_hrs_grid"]), 15.93, places=2)
        self.assertAlmostEqual(float(r300.loc["Inland (>=20 km)", "exc_hrs_grid"]), 28.73, places=2)
        self.assertAlmostEqual(float(r300.loc["Study Area Total (14 cells)", "exc_hrs_grid"]), 10.93, places=2)

        unmet_r300 = grid_unmet[
            (grid_unmet["band"] == "Study Area Total (14 cells)")
            & (grid_unmet["limit"] == "REL 300 W (Headline)")
        ].iloc[0]
        self.assertAlmostEqual(float(unmet_r300["unmet_rest_grid_min"]), 148.9, places=1)

    def test_3_hottest_6day_helper_ties_earliest_and_2022_window(self):
        """Hottest-6-day helper breaks ties to earliest window and runs deterministically on 2022."""
        # Synthetic tie test: two identical 6-day hot spells (Jul 10-15 and Aug 10-15) -> must pick Jul 10-15
        days = pd.date_range("2023-07-01 21:00:00", periods=50, freq="1D", tz="UTC")
        wbgt_vals = [20.0] * 50
        for i in range(9, 15):   # Jul 10..15
            wbgt_vals[i] = 30.0
        for i in range(40, 46):  # Aug 10..15 (exact tie)
            wbgt_vals[i] = 30.0
        syn = pd.DataFrame({
            "cell_id": ["N36.9_W121.8"] * 50,
            "time_utc": days,
            "wbgt_rural_uncorrected_degC": wbgt_vals,
            "temperature_2m_degC": [25.0] * 50,
        })
        syn_ha = pd.DataFrame({"cell_id": ["N36.9_W121.8"], "strawberry_ha": [100.0]})
        summ_syn, _ = find_hottest_6day_spell(syn, syn_ha, self.cfg, self.thresholds)
        self.assertEqual(summ_syn["start_date"], "2023-07-10")
        self.assertEqual(summ_syn["end_date"], "2023-07-15")
        self.assertAlmostEqual(summ_syn["spell_mean_weighted_daily_max_wbgt_C"], 30.0, places=3)

        # Also verify deterministic run on 2022 v004
        w_pq = self.root / "outputs" / "m2_wbgt" / "v004" / "weather_wbgt_2022.parquet"
        ha_csv = self.root / "outputs" / "m2_wbgt" / "v004" / "strawberry_ha_per_native_cell_2022.csv"
        if w_pq.exists() and ha_csv.exists():
            summ_22, daily_22 = find_hottest_6day_spell(
                pd.read_parquet(w_pq), pd.read_csv(ha_csv), self.cfg, self.thresholds
            )
            self.assertEqual(len(daily_22), 6)
            self.assertEqual(summ_22["n_days"], 6)
            self.assertGreater(summ_22["spell_mean_weighted_daily_max_wbgt_C"], 25.0)


if __name__ == "__main__":
    unittest.main()
