"""Unit tests for CIMIS PST->PDT/DST time conversion, Salinas solar noon, and thermofeel API contract."""

import importlib.metadata
import inspect
import unittest

import numpy as np
import pandas as pd
import thermofeel.liljegren as tf_liljegren

from hiddenheat.wbgt.solar import compute_solar_zenith
from hiddenheat.weather.cimis import cimis_pst_to_utc_and_local


class TestTimeSolarAndEngine(unittest.TestCase):
    """Guards for DST alignment, astronomical solar noon, and thermofeel signature stability."""

    def test_cimis_1300_pst_converts_to_1400_pdt_in_summer(self):
        """CIMIS year-round PST 1300 on a summer date converts to 21:00 UTC and 14:00 PDT."""
        dates = pd.Series(["2022-09-06", "2022-09-06", "2022-01-15"])
        hours = pd.Series(["1300", "2400", "1300"])
        t_utc, t_loc = cimis_pst_to_utc_and_local(dates, hours, tz_local="America/Los_Angeles")

        # Summer DST (PDT = UTC-7): 1300 PST -> 21:00 UTC -> 14:00 PDT
        self.assertEqual(t_utc.iloc[0], pd.Timestamp("2022-09-06 21:00:00", tz="UTC"))
        self.assertEqual(t_loc.iloc[0].strftime("%Y-%m-%d %H:%M %Z"), "2022-09-06 14:00 PDT")

        # 2400 PST midnight rollover -> next day 08:00 UTC -> 01:00 PDT
        self.assertEqual(t_utc.iloc[1], pd.Timestamp("2022-09-07 08:00:00", tz="UTC"))
        self.assertEqual(t_loc.iloc[1].strftime("%Y-%m-%d %H:%M %Z"), "2022-09-07 01:00 PDT")

        # Winter standard time (PST = UTC-8): 1300 PST -> 21:00 UTC -> 13:00 PST
        self.assertEqual(t_loc.iloc[2].strftime("%Y-%m-%d %H:%M %Z"), "2022-01-15 13:00 PST")

    def test_2023_dst_and_salinas_solar_noon(self):
        """2023 DST transitions (Mar 12 / Nov 5) keep May 1–Oct 31 in PDT (UTC-7), solar noon near 13:07 PDT."""
        # Confirm May 1 07:00 UTC == May 1 00:00 PDT and Oct 31 23:00 PDT == Nov 1 06:00 UTC in 2023
        t_start_utc = pd.Timestamp("2023-05-01 07:00:00", tz="UTC")
        t_end_utc = pd.Timestamp("2023-11-01 06:00:00", tz="UTC")
        self.assertEqual(t_start_utc.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d %H:%M %Z"), "2023-05-01 00:00 PDT")
        self.assertEqual(t_end_utc.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d %H:%M %Z"), "2023-10-31 23:00 PDT")

        # Confirm exact 4,416 hourly timestamps May 1–Oct 31, 2023 PDT (zero DST skips inside season)
        hrs_2023 = pd.date_range("2023-05-01 07:00:00", "2023-11-01 06:00:00", freq="1h", tz="UTC")
        self.assertEqual(len(hrs_2023), 4416)
        local_2023 = hrs_2023.tz_convert("America/Los_Angeles")
        self.assertTrue(all(ts.utcoffset() == pd.Timedelta(hours=-7) for ts in local_2023))

        # Confirm 2023 CIMIS 1300 PST -> 14:00 PDT & Salinas midsummer 2023 solar noon within 5 min of 13:07 PDT
        t_utc, t_loc = cimis_pst_to_utc_and_local(pd.Series(["2023-08-15"]), pd.Series(["1300"]), tz_local="America/Los_Angeles")
        self.assertEqual(t_utc.iloc[0], pd.Timestamp("2023-08-15 21:00:00", tz="UTC"))
        self.assertEqual(t_loc.iloc[0].strftime("%Y-%m-%d %H:%M %Z"), "2023-08-15 14:00 PDT")

        salinas_lat, salinas_lon = 36.6777, -121.6555
        times_pdt = pd.date_range("2023-06-21 11:00:00", "2023-06-21 15:00:00", freq="1min", tz="America/Los_Angeles")
        cos_sza, _ = compute_solar_zenith(pd.Series(times_pdt.tz_convert("UTC")), np.full(len(times_pdt), salinas_lon), np.full(len(times_pdt), salinas_lat), offset_minutes=0.0)
        peak_pdt = times_pdt[int(np.argmax(cos_sza))]
        diff_min = abs((peak_pdt - pd.Timestamp("2023-06-21 13:07:00", tz="America/Los_Angeles")).total_seconds()) / 60.0
        self.assertLessEqual(diff_min, 5.0)

    def test_salinas_midsummer_solar_noon_within_5_minutes_of_1307_pdt(self):
        """Maximum cos(SZA) in Salinas (36.6777 N, -121.6555 W) peaks within 5 min of 13:07 PDT in midsummer."""
        salinas_lat, salinas_lon = 36.6777, -121.6555
        for day_str in ("2022-06-21", "2022-07-01"):
            times_pdt = pd.date_range(
                f"{day_str} 11:00:00",
                f"{day_str} 15:00:00",
                freq="1min",
                tz="America/Los_Angeles",
            )
            times_utc = pd.Series(times_pdt.tz_convert("UTC"))
            lats = np.full(len(times_utc), salinas_lat)
            lons = np.full(len(times_utc), salinas_lon)

            cos_sza, sza_deg = compute_solar_zenith(times_utc, lons, lats, offset_minutes=0.0)
            peak_idx = int(np.argmax(cos_sza))
            peak_pdt = times_pdt[peak_idx]
            target_pdt = pd.Timestamp(f"{day_str} 13:07:00", tz="America/Los_Angeles")
            diff_min = abs((peak_pdt - target_pdt).total_seconds()) / 60.0

            self.assertLessEqual(
                diff_min,
                5.0,
                msg=f"{day_str}: solar noon at {peak_pdt.strftime('%H:%M %Z')} (diff={diff_min:.1f} min > 5 min)",
            )
            # Midsummer solstice zenith angle at 36.68 N should be near 36.68 - 23.44 = 13.2 deg
            self.assertLess(float(sza_deg[peak_idx]), 16.0)

    def test_thermofeel_version_and_liljegren_signature_guard(self):
        """Guard exact pinned thermofeel==2.2.0 version and exact liljegren.wbgt parameter signature."""
        ver_str = importlib.metadata.version("thermofeel")
        self.assertEqual(ver_str, "2.2.0", f"Expected pinned thermofeel==2.2.0, got {ver_str}")

        sig = inspect.signature(tf_liljegren.wbgt)
        params = list(sig.parameters.keys())
        self.assertEqual(
            params,
            ["t2_k", "rh", "pressure", "speed_2m", "ssrd", "fdir", "cossza"],
            f"Unexpected thermofeel.liljegren.wbgt signature: {params}",
        )


if __name__ == "__main__":
    unittest.main()
