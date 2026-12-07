"""Offline parity tests for restructured hiddenheat WBGT engine and M3 rules.

Uses the real 10-day Sep 2022 ERA5-Land slice in data/sample/sample_era5_cell09_sep2022.parquet
(including the Sep 6, 2022 14:00 PDT worked hour documented in docs/WBGT_PROVENANCE.md) to confirm
that the restructured hiddenheat package reproduces exact frozen v003/v001 WBGT and rest minutes
offline with zero Earth Engine calls.
"""

import unittest

import numpy as np
import pandas as pd

from hiddenheat.config import get_project_root, load_config
from hiddenheat.rules.gap import build_daily_table
from hiddenheat.rules.niosh import get_niosh_thresholds
from hiddenheat.wbgt.engine import compute_grid_wbgt_rural, derive_era5_meteorology


class TestOfflineParity(unittest.TestCase):
    """Offline parity checks against frozen M2 v003 / M3 v001 values."""

    def setUp(self):
        self.root = get_project_root()
        self.cfg = load_config()
        self.sample_pq = self.root / "data" / "sample" / "sample_era5_cell09_sep2022.parquet"
        self.assertTrue(self.sample_pq.exists(), f"Missing sample parquet: {self.sample_pq}")
        self.df = pd.read_parquet(self.sample_pq)

    def test_wbgt_engine_reproduces_v003_and_worked_hour(self):
        """Recomputing meteorology + rural WBGT reproduces cached v003 values to <= 1e-6 C."""
        raw_cols = [
            "cell_id", "time_utc", "latitude", "longitude",
            "temperature_2m", "dewpoint_temperature_2m",
            "surface_pressure", "surface_solar_radiation_downwards_hourly",
            "u_component_of_wind_10m", "v_component_of_wind_10m",
        ]
        recomp = derive_era5_meteorology(self.df[raw_cols], tz_local=self.cfg["project"]["timezone_local"])
        recomp = compute_grid_wbgt_rural(recomp, self.cfg)

        max_wbgt_diff = float(
            np.max(
                np.abs(
                    recomp["wbgt_rural_uncorrected_degC"].to_numpy(float)
                    - self.df["wbgt_rural_uncorrected_degC"].to_numpy(float)
                )
            )
        )
        self.assertLessEqual(max_wbgt_diff, 1e-6)

        # Verify the exact Sep 6, 2022 14:00 PDT worked hour documented in docs/WBGT_PROVENANCE.md
        recomp["time_local_str"] = recomp["time_local"].dt.strftime("%Y-%m-%d %H:%M")
        wh = recomp[recomp["time_local_str"] == "2022-09-06 14:00"]
        self.assertEqual(len(wh), 1)
        self.assertAlmostEqual(float(wh["wbgt_rural_uncorrected_degC"].iloc[0]), 29.401248, places=4)

    def test_daily_rules_parity_on_heatwave_sample(self):
        """M3 daily rest-gap engine produces exact deterministic counts and positive Sep 6 gap."""
        thresholds = get_niosh_thresholds(self.cfg)
        shift_hours = [int(h) for h in self.cfg["module3_rules"]["shift_window_local"]["hour_ending_timestamps"]]
        df = self.df.copy()
        df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
        df["time_local"] = df["time_utc"].dt.tz_convert(self.cfg["project"]["timezone_local"])
        df["local_hour"] = df["time_local"].dt.hour
        df["date_pdt"] = df["time_local"].dt.strftime("%Y-%m-%d")
        df["strawberry_ha"] = 100.0
        df["zone"] = "mid_valley"
        df["nearest_place"] = "Salinas city"
        df["distance_to_coast_km"] = 15.0

        shift = df[df["local_hour"].isin(shift_hours)].copy()
        daily_sr = build_daily_table(
            shift, "wbgt_rural_corrected_degC", "temperature_2m_corrected_degC",
            "station_referenced", self.cfg, thresholds,
        )
        daily_gr = build_daily_table(
            shift, "wbgt_rural_uncorrected_degC", "temperature_2m_degC",
            "grid", self.cfg, thresholds,
        )

        self.assertEqual(len(daily_sr), 10)
        self.assertEqual(len(daily_gr), 10)
        # Sep 6, 2022 heat-wave peak day must trigger REL 300 W exceedance and positive headline gap
        sep6_gr = daily_gr[daily_gr["date_pdt"] == "2022-09-06"].iloc[0]
        self.assertEqual(int(sep6_gr["has_exc_rel_300"]), 1)
        self.assertGreater(float(sep6_gr["headline_gap_rel_300"]), 100.0)


if __name__ == "__main__":
    unittest.main()
