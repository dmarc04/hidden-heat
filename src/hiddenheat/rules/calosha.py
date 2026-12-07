"""California Cal/OSHA §3395(e) & IWC Wage Order 14-2001 §12 daily rest rules.

Moved verbatim from src/m3_rules/rest_minutes.py (L104-L172).
"""

from typing import Tuple

import numpy as np


def compute_daily_calosha_rest(
    shift_air_temp_c: np.ndarray,
    trigger_temp_c: float = 35.0,
    iwc_baseline_min: float = 20.0,
    nominal_min_per_triggered_hr: float = 5.0,
    net_additional_min_if_triggered: float = 10.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute daily Cal/OSHA §3395(e) & IWC Order 14 rest minutes across days (vectorized)."""
    arr = np.asarray(shift_air_temp_c, dtype=float)
    squeeze = arr.ndim == 1
    if squeeze:
        arr = arr[np.newaxis, :]

    triggered_hrs = np.sum(arr >= float(trigger_temp_c), axis=1).astype(int)
    nominal_rest_min = triggered_hrs.astype(float) * float(nominal_min_per_triggered_hr)
    net_additional_min = np.where(triggered_hrs >= 1, float(net_additional_min_if_triggered), 0.0)
    current_rules_min = float(iwc_baseline_min) + net_additional_min

    if squeeze:
        return (
            int(triggered_hrs[0]),
            float(nominal_rest_min[0]),
            float(net_additional_min[0]),
            float(current_rules_min[0]),
        )
    return triggered_hrs, nominal_rest_min, net_additional_min, current_rules_min


def compute_daily_gaps(
    daily_wbgt_rest_min: np.ndarray,
    daily_current_rules_min: np.ndarray,
    daily_calosha_nominal_min: np.ndarray,
    daily_calosha_net_min: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute headline and secondary daily rest-minute gaps [min/worker-day]."""
    wbgt = np.asarray(daily_wbgt_rest_min, dtype=float)
    headline_gap = np.maximum(0.0, wbgt - np.asarray(daily_current_rules_min, dtype=float))
    gap_vs_nominal = wbgt - np.asarray(daily_calosha_nominal_min, dtype=float)
    gap_vs_net = wbgt - np.asarray(daily_calosha_net_min, dtype=float)
    return headline_gap, gap_vs_nominal, gap_vs_net
