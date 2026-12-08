"""Unit tests for 2022 --mode station exact parity, unwired-year ValueError, and validate.py required mode_prefix."""

import contextlib
import inspect
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from hiddenheat.cli import main as cli_main
from hiddenheat.cli import resolve_station_cimis_inputs, run_cached_pipeline
from hiddenheat.config import ConfigError, get_project_root, load_config
from hiddenheat.correct.validate import run_insample_and_loso_validation
from hiddenheat.fields.dwr import get_dwr_rest_url
from hiddenheat.weather.cimis import fetch_cimis_season, redact_cimis_secret


class TestStationParityAndGuards(unittest.TestCase):
    """Guard 2022 station-mode parity, unwired-year errors, and required mode_prefix."""

    def test_2022_station_mode_reproduces_v004_v002_exact(self):
        """Rerunning 2022 --mode station (with config_name in CIMIS parquet) reproduces v004/v002 exactly."""
        root = get_project_root()
        cfg = load_config()
        v4_dir = root / "outputs/m2_wbgt/v004"
        v2_dir = root / "outputs/m3_rules/v002"
        v2_cimis = root / "outputs/m2_wbgt/v002/cimis_hourly_2022.parquet"
        if not (v4_dir / "weather_wbgt_2022.parquet").exists() or not v2_cimis.exists():
            self.skipTest("Cached 2022 v004/v002 outputs not present locally.")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            cimis_df = pd.read_parquet(v2_cimis)
            cimis_df["config_name"] = "injected_to_test_merge_fix"
            cimis_pq = tmp_p / "cimis_2022_with_config_name.parquet"
            cimis_df.to_parquet(cimis_pq, index=False)

            res = run_cached_pipeline(
                year=2022,
                mode="station",
                cfg=cfg,
                era5_input_pq=v4_dir / "weather_wbgt_2022.parquet",
                cells_meta_csv=v4_dir / "native_cells_meta_2022.csv",
                cell_ha_csv=v4_dir / "strawberry_ha_per_native_cell_2022.csv",
                out_dir=tmp_p / "m2",
                cimis_pq=cimis_pq,
                cimis_meta_csv=v4_dir / "cimis_station_metadata_native_2022.csv",
                m3_out_dir=tmp_p / "m3",
                mode_prefix="v004",
                render_charts=False,
                run_reconcile=False,
                re_pair_stations=False,
            )

        val = res["validation"]
        bs = res["band_summary"]

        # Exact DataFrame parity against locked v004 / v002 outputs
        pd.testing.assert_frame_equal(
            val.reset_index(drop=True),
            pd.read_csv(v4_dir / "bias_correction_validation_2022.csv").reset_index(drop=True),
        )
        pd.testing.assert_frame_equal(
            res["headline"].reset_index(drop=True),
            pd.read_csv(v2_dir / "presentation_headline_table_2022.csv").reset_index(drop=True),
        )
        pd.testing.assert_frame_equal(
            res["season_unmet"].reset_index(drop=True),
            pd.read_csv(v2_dir / "season_total_unmet_rest_2022.csv").reset_index(drop=True),
        )

        # Explicit assertions on key numbers
        pooled_uncorr = val[(val["mode"] == "v004_rural_uncorrected") & (val["station_id"] == 0)].iloc[0]
        self.assertAlmostEqual(float(pooled_uncorr["wbgt_bias_C"]), 1.756, places=3)

        loso = val[val["mode"] == "v004_loso_corrected"].set_index("station_id")["wbgt_bias_C"]
        self.assertAlmostEqual(float(loso.loc[209]), 0.847, places=3)
        self.assertAlmostEqual(float(loso.loc[129]), -0.826, places=3)
        self.assertAlmostEqual(float(loso.loc[116]), -0.472, places=3)
        self.assertAlmostEqual(float(loso.loc[214]), 0.467, places=3)
        self.assertAlmostEqual(float(loso.loc[0]), 0.007, places=3)

        sr_rel300 = bs[(bs["estimate"] == "station_referenced") & (bs["limit_key"] == "rel_300")].set_index("group_id")["season_exc_hrs"]
        self.assertAlmostEqual(float(sr_rel300.loc["coastal"]), 0.0, places=1)
        self.assertAlmostEqual(float(sr_rel300.loc["mid_valley"]), 7.3, places=1)
        self.assertAlmostEqual(float(sr_rel300.loc["inland"]), 5.4, places=1)
        self.assertAlmostEqual(float(sr_rel300.loc["all_study_area"]), 3.2, places=1)

        # Also verify exact 2-decimal ha-weighted SR REL 300 W hrs from cell_summary (0.00 / 7.29 / 5.42 / 3.22)
        cs = res["cell_summary"]
        ha_df = pd.read_csv(v4_dir / "strawberry_ha_per_native_cell_2022.csv")
        sr_cells = cs[(cs["estimate"] == "station_referenced") & (cs["limit_key"] == "rel_300")].merge(
            ha_df[["cell_id", "zone"]], left_on="group_id", right_on="cell_id", how="left"
        )
        for z, exp in [("coastal", 0.00), ("mid_valley", 7.29), ("inland", 5.42), ("all", 3.22)]:
            sub = sr_cells if z == "all" else sr_cells[sr_cells["zone"] == z]
            wmean = float((sub["season_exc_hrs"] * sub["strawberry_ha"]).sum() / sub["strawberry_ha"].sum())
            self.assertAlmostEqual(wmean, exp, places=2)

    def test_unwired_year_raises_clear_value_error(self):
        """Unwired years raise a clear ValueError (never KeyError) in DWR helper and CLI."""
        cfg = load_config()
        self.assertEqual(cfg["time"]["years_supported"], [2022, 2023])
        with self.assertRaises(ValueError) as ctx1:
            get_dwr_rest_url(2020, cfg)
        self.assertIn("2022", str(ctx1.exception))
        self.assertIn("fields.dwr_rest_urls", str(ctx1.exception))

        with self.assertRaises(ValueError) as ctx2:
            cli_main(["run", "--year", "2020", "--mode", "grid"])
        self.assertIn("2022", str(ctx2.exception))
        self.assertIn("fields.dwr_rest_urls", str(ctx2.exception))

    def test_validate_mode_prefix_is_required(self):
        """run_insample_and_loso_validation requires mode_prefix (no legacy 'v003' default)."""
        sig = inspect.signature(run_insample_and_loso_validation)
        self.assertIn("mode_prefix", sig.parameters)
        self.assertIs(sig.parameters["mode_prefix"].default, inspect.Parameter.empty)
        with self.assertRaises(TypeError):
            run_insample_and_loso_validation(None, None, None, "EPSG:3310", "America/Los_Angeles", 2022, [7], {})

    def test_station_mode_missing_cache_and_missing_key_raises_clear_error(self):
        """Missing CIMIS cache + missing CIMIS_APPKEY raises a clear ConfigError (never FileNotFoundError)."""
        cfg = load_config()
        self.assertNotIn("v002", inspect.getsource(resolve_station_cimis_inputs))
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            out_dir = tmp_p / "outputs" / "pajaro_salinas" / "2023" / "station"
            with (
                mock.patch("hiddenheat.weather.cimis.get_secret", return_value=None),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises(ConfigError) as ctx1:
                    resolve_station_cimis_inputs(
                        year=2023,
                        cfg=cfg,
                        root=tmp_p,
                        out_dir=out_dir,
                        live_gee=True,
                    )
                self.assertIn("CIMIS_APPKEY", str(ctx1.exception))
                self.assertIn("--mode grid", str(ctx1.exception))

                with self.assertRaises(ConfigError) as ctx2:
                    fetch_cimis_season(2023, cfg)
                self.assertIn("CIMIS_APPKEY", str(ctx2.exception))

            # Verify CIMIS appKey redaction from URLs and request exceptions
            import requests

            fake_key = "fake-cimis-secret-999"
            leaked_url = f"https://et.water.ca.gov/api/data?appKey={fake_key}&targets=209"
            redacted = redact_cimis_secret(leaked_url, fake_key)
            self.assertNotIn(fake_key, redacted)
            self.assertIn("appKey=***", redacted)

            with (
                mock.patch("hiddenheat.weather.cimis.get_secret", return_value=fake_key),
                mock.patch(
                    "hiddenheat.weather.cimis.requests.get",
                    side_effect=requests.ConnectionError(f"Failed URL: {leaked_url}"),
                ),
            ):
                with self.assertRaises(RuntimeError) as ctx3:
                    fetch_cimis_season(2023, cfg)
                self.assertNotIn(fake_key, str(ctx3.exception))
                self.assertIn("appKey=***", str(ctx3.exception))


if __name__ == "__main__":
    unittest.main()
