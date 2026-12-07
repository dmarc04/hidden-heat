"""Golden regression test locking the M3 v002 (native ERA5-Land v004) headline & unmet-rest tables."""

import unittest

import pandas as pd

from hiddenheat.config import get_project_root


GOLDEN_HEADLINE_V002 = {
    ("Coastal (<10 km)", "rel_300"): (0.0, 4.7, "[0.0, 1.3]", "[0.0, 0.0]", "[0.0, 30.5]"),
    ("Coastal (<10 km)", "rel_415"): (4.0, 20.1, "[1.3, 5.7]", "[0.0, 0.0]", "[7.4, 40.9]"),
    ("Mid-Valley (10–20 km)", "rel_300"): (7.3, 15.9, "[3.2, 3.8]", "[0.3, 1.2]", "[23.7, 63.0]"),
    ("Mid-Valley (10–20 km)", "rel_415"): (19.6, 46.8, "[5.2, 12.1]", "[0.3, 1.2]", "[56.5, 57.0]"),
    ("Inland (>=20 km)", "rel_300"): (5.4, 28.7, "[2.0, 8.2]", "[1.2, 2.4]", "[27.4, 55.0]"),
    ("Inland (>=20 km)", "rel_415"): (20.5, 70.2, "[5.3, 16.9]", "[1.2, 2.4]", "[44.9, 70.3]"),
    ("Study Area Total (14 cells)", "rel_300"): (3.2, 10.9, "[1.4, 2.8]", "[0.2, 0.7]", "[24.2, 52.8]"),
    ("Study Area Total (14 cells)", "ral_300"): (31.6, 87.0, "[8.8, 22.0]", "[0.2, 0.7]", "[52.4, 65.6]"),
    ("Study Area Total (14 cells)", "rel_415"): (11.3, 34.3, "[3.1, 9.0]", "[0.2, 0.7]", "[44.0, 53.3]"),
    ("Study Area Total (14 cells)", "ral_415"): (96.8, 278.2, "[25.2, 65.7]", "[0.2, 0.7]", "[55.2, 60.7]"),
}

GOLDEN_UNMET_REST_V002 = {
    ("Coastal (<10 km)", "REL 300 W (Headline)"): (0.0, 40.8),
    ("Mid-Valley (10–20 km)", "REL 300 W (Headline)"): (75.0, 237.6),
    ("Inland (>=20 km)", "REL 300 W (Headline)"): (54.7, 450.6),
    ("Study Area Total (14 cells)", "REL 300 W (Headline)"): (33.0, 148.9),
    ("Study Area Total (14 cells)", "REL 415 W"): (138.0, 481.5),
    ("Study Area Total (14 cells)", "RAL 415 W"): (1392.0, 3983.9),
}


class TestGoldenV002(unittest.TestCase):
    """Verify M3 v002 native-grid headline tables match golden locked values and use Nlat_Wlon IDs."""

    def setUp(self):
        self.root = get_project_root()
        self.fixtures_dir = self.root / "tests" / "fixtures"
        self.head_csv = self.fixtures_dir / "presentation_headline_table_2022.csv"
        self.unmet_csv = self.fixtures_dir / "season_total_unmet_rest_2022.csv"
        self.local_m3_v2 = self.root / "outputs" / "m3_rules" / "v002"

    def test_golden_v002_headline_table(self):
        """M3 v002 presentation_headline_table_2022.csv matches locked native-grid values exactly."""
        df = pd.read_csv(self.head_csv)
        self.assertEqual(len(df), 16)
        self.assertNotIn("cell_", self.head_csv.read_text(encoding="utf-8"))

        # Confirm max_day labels use native Nlat_Wlon format
        tot_r300 = df[(df["band"] == "Study Area Total (14 cells)") & (df["limit"] == "rel_300")].iloc[0]
        self.assertIn("N36.9_W121.6", str(tot_r300["max_day_sr"]))
        self.assertIn("N36.6_W121.5", str(tot_r300["max_day_grid"]))

        idx = df.set_index(["band", "limit"])
        for key, (sr_h, gr_h, days_r, trig_r, gap_r) in GOLDEN_HEADLINE_V002.items():
            row = idx.loc[key]
            self.assertAlmostEqual(float(row["exc_hrs_sr"]), sr_h, places=1, msg=f"{key} exc_hrs_sr")
            self.assertAlmostEqual(float(row["exc_hrs_grid"]), gr_h, places=1, msg=f"{key} exc_hrs_grid")
            self.assertEqual(str(row["exc_days_range"]), days_r, msg=f"{key} exc_days_range")
            self.assertEqual(str(row["calosha_3395_days_range"]), trig_r, msg=f"{key} calosha_3395_days_range")
            self.assertEqual(str(row["exceed_day_mean_gap_range_min"]), gap_r, msg=f"{key} exceed_day_mean_gap")

        local_head = self.local_m3_v2 / "presentation_headline_table_2022.csv"
        if local_head.exists():
            pd.testing.assert_frame_equal(df, pd.read_csv(local_head))

    def test_golden_v002_season_unmet_rest(self):
        """M3 v002 season_total_unmet_rest_2022.csv matches locked native-grid values exactly."""
        df_raw = pd.read_csv(self.unmet_csv)
        df = df_raw.set_index(["band", "limit"])
        for key, (sr_min, gr_min) in GOLDEN_UNMET_REST_V002.items():
            row = df.loc[key]
            self.assertAlmostEqual(float(row["unmet_rest_sr_min"]), sr_min, places=1, msg=f"{key} sr_min")
            self.assertAlmostEqual(float(row["unmet_rest_grid_min"]), gr_min, places=1, msg=f"{key} gr_min")
        local_unmet = self.local_m3_v2 / "season_total_unmet_rest_2022.csv"
        if local_unmet.exists():
            pd.testing.assert_frame_equal(df_raw, pd.read_csv(local_unmet))


if __name__ == "__main__":
    unittest.main()
