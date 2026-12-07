"""Unit Tests for Module 3 Rest-Minute Rules Engine (NIOSH TWA & Cal/OSHA §3395 / IWC Order 14).

Purpose:
    Verifies all 6 required hand-computed cases (a)-(f) plus baseline current-rules headline gap
    BEFORE running any spatial or seasonal aggregation:
    (a) WBGT below NIOSH limit -> 0 min rest
    (b) WBGT just above NIOSH limit -> small positive rest matching exact formula
    (c) WBGT well above NIOSH limit -> intermediate rest matching exact formula
    (d) M_allow <= M_rest -> 60 min/h (full hour rest)
    (e) Air temperature exactly 35.0 °C (95 °F) -> triggers §3395 (operator >=)
    (f) 9-hour shift with one 95 °F hour -> §3395 net additional = 10 min, nominal = 5 min,
        current-rules rest = 30 min (IWC Order 14 20 min + 10 min net)

How to run:
    .venv\\Scripts\\python -m unittest -v tests/test_rest_minutes.py
"""

import math
import unittest

import numpy as np

from hiddenheat.rules.calosha import compute_daily_calosha_rest
from hiddenheat.rules.gap import compute_daily_gaps
from hiddenheat.rules.niosh import compute_wbgt_rest_minutes, niosh_limit_c


class TestRestMinutes(unittest.TestCase):
    """Hand-computed unit tests for Module 3 rules engine (TDD §5.1)."""

    def test_a_below_limit_zero_rest(self):
        """(a) WBGT below limit gives exactly 0.0 min rest for both 300 W and 415 W (REL & RAL)."""
        for m_work in (300.0, 415.0):
            for lt in ("REL", "RAL"):
                lim = niosh_limit_c(m_work, lt)
                rest = compute_wbgt_rest_minutes(np.array([lim - 5.0, lim - 0.1, lim]), m_work, 115.0, lt)
                np.testing.assert_allclose(rest, [0.0, 0.0, 0.0], atol=1e-12)

    def test_b_just_above_limit(self):
        """(b) WBGT 0.5 °C above REL 300 W and REL 415 W matches hand formula exactly."""
        # REL 300 W limit = 56.7 - 11.5 * log10(300) = 28.2131036 °C; test at 28.7 °C
        wbgt_300 = 28.7
        m_allow_300 = 10.0 ** ((56.7 - wbgt_300) / 11.5)
        expected_300 = 60.0 * (1.0 - (m_allow_300 - 115.0) / (300.0 - 115.0))
        got_300 = float(compute_wbgt_rest_minutes(np.array([wbgt_300]), 300.0, 115.0, "REL")[0])
        self.assertAlmostEqual(got_300, expected_300, places=9)
        self.assertGreater(got_300, 0.0)
        self.assertLess(got_300, 15.0)

        # REL 415 W limit = 26.597813 °C; test at 27.1 °C
        wbgt_415 = 27.1
        m_allow_415 = 10.0 ** ((56.7 - wbgt_415) / 11.5)
        expected_415 = 60.0 * (1.0 - (m_allow_415 - 115.0) / (415.0 - 115.0))
        got_415 = float(compute_wbgt_rest_minutes(np.array([wbgt_415]), 415.0, 115.0, "REL")[0])
        self.assertAlmostEqual(got_415, expected_415, places=9)

    def test_c_well_above_limit(self):
        """(c) WBGT well above limit (30.5 °C REL 300 W, 29.5 °C REL 415 W, 27.5 °C RAL 415 W)."""
        cases = [
            (30.5, 300.0, "REL", 56.7, 11.5),
            (29.5, 415.0, "REL", 56.7, 11.5),
            (27.5, 415.0, "RAL", 59.9, 14.1),
        ]
        for wbgt_val, m_work, lt, a, b in cases:
            m_allow = 10.0 ** ((a - wbgt_val) / b)
            expected = 60.0 * (1.0 - (m_allow - 115.0) / (m_work - 115.0))
            got = float(compute_wbgt_rest_minutes(np.array([wbgt_val]), m_work, 115.0, lt)[0])
            self.assertAlmostEqual(got, expected, places=9)
            self.assertGreater(got, 20.0)
            self.assertLess(got, 60.0)

    def test_d_m_allow_le_m_rest_full_hour_rest(self):
        """(d) M_allow <= M_rest (WBGT >= limit(115 W): 33.00 °C REL, 30.84 °C RAL) -> 60.0 min/h."""
        rel_115 = niosh_limit_c(115.0, "REL")  # 33.00059 °C
        ral_115 = niosh_limit_c(115.0, "RAL")  # 30.84426 °C
        for m_work in (300.0, 415.0):
            r_rel = compute_wbgt_rest_minutes(np.array([rel_115, rel_115 + 2.0]), m_work, 115.0, "REL")
            r_ral = compute_wbgt_rest_minutes(np.array([ral_115, ral_115 + 2.0]), m_work, 115.0, "RAL")
            np.testing.assert_allclose(r_rel, [60.0, 60.0], atol=1e-12)
            np.testing.assert_allclose(r_ral, [60.0, 60.0], atol=1e-12)

    def test_e_air_temp_exact_35_0_triggers(self):
        """(e) Air temperature exactly 35.0 °C triggers §3395 (>=), while 34.99 °C does not."""
        shift_exact = np.array([22.0, 24.0, 27.0, 29.0, 31.0, 33.0, 34.0, 34.99, 35.0])
        trig, nom, net, curr = compute_daily_calosha_rest(shift_exact)
        self.assertEqual(trig, 1)
        self.assertAlmostEqual(nom, 5.0)
        self.assertAlmostEqual(net, 10.0)
        self.assertAlmostEqual(curr, 30.0)

        shift_below = np.array([22.0, 24.0, 27.0, 29.0, 31.0, 33.0, 34.0, 34.99, 34.99])
        trig0, nom0, net0, curr0 = compute_daily_calosha_rest(shift_below)
        self.assertEqual(trig0, 0)
        self.assertAlmostEqual(nom0, 0.0)
        self.assertAlmostEqual(net0, 0.0)
        self.assertAlmostEqual(curr0, 20.0)

    def test_f_nine_hour_shift_one_95F_hour_and_headline_gap(self):
        """(f) 9-h shift with one 95 °F (35.0 °C) hour -> net = 10 min, nominal = 5 min, current = 30 min."""
        temps_9h = np.array([18.0, 21.0, 25.0, 28.0, 31.0, 33.0, 34.5, 35.5, 34.0])
        self.assertEqual(len(temps_9h), 9)
        trig, nom, net, curr = compute_daily_calosha_rest(temps_9h)
        self.assertEqual(trig, 1)
        self.assertAlmostEqual(nom, 5.0)
        self.assertAlmostEqual(net, 10.0)
        self.assertAlmostEqual(curr, 30.0)

        # Headline gap = max(0, wbgt_rest - current_rules_rest); check both shortfall and surplus days
        h_gap, nom_gap, net_gap = compute_daily_gaps(
            np.array([45.0, 12.0]),
            np.array([30.0, 30.0]),
            np.array([5.0, 5.0]),
            np.array([10.0, 10.0]),
        )
        np.testing.assert_allclose(h_gap, [15.0, 0.0], atol=1e-12)
        np.testing.assert_allclose(nom_gap, [40.0, 7.0], atol=1e-12)
        np.testing.assert_allclose(net_gap, [35.0, 2.0], atol=1e-12)


if __name__ == "__main__":
    unittest.main()
