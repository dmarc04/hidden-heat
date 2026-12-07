"""Module 3 Core Calculations: NIOSH 1-Hour TWA Rest Minutes & Cal/OSHA §3395 / IWC Order 14 Rules.

Purpose:
    Provides vectorized NumPy/pandas implementations of:
    1. NIOSH (2016-106) REL & RAL time-weighted average (TWA) rest minutes per working hour
       following Bernard, Flach & Ashley (2023, doi:10.1093/annweh/wxac083), assuming rest
       in the same thermal environment (no shade credit) and single-layer clothing.
    2. California current-rules baseline rest per worker-day:
       - IWC Wage Order 14-2001 §12 baseline paid rest: 20 min/day in a 9-h shift window
         (10 min per 4 work hours; unpaid meal period excluded).
       - Cal/OSHA §3395(e) high-heat preventative cool-down rest (trigger: air temp >= 35.0 °C / 95 °F):
         * NOMINAL: 5 min per triggered shift hour (10 min per 2 h of triggered time).
         * NET ADDITIONAL: 0 min within the first 8 h (may coincide with IWC Order 14 breaks)
           + 10 min at the end of hour 8 if any shift hour triggered (>= 35.0 °C).
       - Current-rules total rest = 20 + §3395 net additional.
    3. Daily rest-minute gap per worker-day:
       - HEADLINE gap = max(0, sum(WBGT rest) - current-rules rest).
       - Secondary gaps vs §3395 nominal and vs §3395 net additional.

Inputs:
    - Hourly WBGT [deg C], hourly air temperature [deg C], workload M_work [W], M_rest [W].

Outputs:
    - Reusable vectorized functions imported by src/m3_rules/01_run_m3_fast_track.py
      and verified by tests/test_rest_minutes.py.

How to run unit tests:
    .venv\\Scripts\\python -m unittest tests/test_rest_minutes.py

TDD Section:
    Implements §5.1 (NIOSH TWA rest minutes & Cal/OSHA §3395 rules engine).
"""

import math
from typing import Tuple

import numpy as np


# ===== SECTION 1: NIOSH (2016) Limits & 1-Hour TWA Rest Minutes =====
# REL = 56.7 - 11.5 * log10(M) (acclimatized); RAL = 59.9 - 14.1 * log10(M) (unacclimatized).

def niosh_limit_c(m_watts: float, limit_type: str = "REL") -> float:
    """Compute exact NIOSH (2016-106) WBGT limit [deg C] for metabolic rate M [W].

    Args:
        m_watts (float): Metabolic rate M [W].
        limit_type (str): 'REL' (acclimatized) or 'RAL' (unacclimatized).

    Returns:
        float: NIOSH WBGT threshold [deg C].
    """
    lt = limit_type.upper()
    if lt == "REL":
        return 56.7 - 11.5 * math.log10(float(m_watts))
    if lt == "RAL":
        return 59.9 - 14.1 * math.log10(float(m_watts))
    raise ValueError(f"limit_type must be 'REL' or 'RAL', got {limit_type!r}")


def compute_wbgt_rest_minutes(
    wbgt_c: np.ndarray,
    m_work_w: float,
    m_rest_w: float = 115.0,
    limit_type: str = "REL",
) -> np.ndarray:
    """Compute NIOSH 1-hour TWA rest minutes per working hour [min/h, 0..60] (vectorized).

    Derivation (NIOSH 2016-106; Bernard, Flach & Ashley 2023):
        M_allow = 10 ** ((56.7 - WBGT) / 11.5)  [REL]
        M_allow = 10 ** ((59.9 - WBGT) / 14.1)  [RAL]
        f = clip((M_allow - M_rest) / (M_work - M_rest), 0, 1)
        rest_min = 60 * (1 - f)
        - WBGT <= limit(M_work) -> M_allow >= M_work -> f = 1 -> 0 min rest.
        - M_allow <= M_rest -> f = 0 -> 60 min rest.

    Args:
        wbgt_c (np.ndarray): Hourly WBGT [deg C].
        m_work_w (float): Working metabolic rate M_work [W] (300 W moderate; 415 W heavy).
        m_rest_w (float): Resting metabolic rate M_rest [W] (115 W sitting, OSHA table).
        limit_type (str): 'REL' (acclimatized) or 'RAL' (unacclimatized).

    Returns:
        np.ndarray: Required rest minutes per working hour [min, 0.0 to 60.0].
    """
    wbgt_arr = np.asarray(wbgt_c, dtype=float)
    lt = limit_type.upper()
    if lt == "REL":
        m_allow = np.power(10.0, (56.7 - wbgt_arr) / 11.5)
    elif lt == "RAL":
        m_allow = np.power(10.0, (59.9 - wbgt_arr) / 14.1)
    else:
        raise ValueError(f"limit_type must be 'REL' or 'RAL', got {limit_type!r}")

    work_frac = np.clip((m_allow - float(m_rest_w)) / (float(m_work_w) - float(m_rest_w)), 0.0, 1.0)
    rest_min = 60.0 * (1.0 - work_frac)
    return np.where(np.isfinite(wbgt_arr), rest_min, np.nan)


# ===== SECTION 2: Cal/OSHA §3395(e) & IWC Order 14 Daily Rest Rules =====
# Evaluates daily triggered hours (>= 35.0 C), nominal rest (5 min/triggered hr),
# net additional rest (10 min at end of hr 8 if any shift hr triggered), and current-rules total.

def compute_daily_calosha_rest(
    shift_air_temp_c: np.ndarray,
    trigger_temp_c: float = 35.0,
    iwc_baseline_min: float = 20.0,
    nominal_min_per_triggered_hr: float = 5.0,
    net_additional_min_if_triggered: float = 10.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute daily Cal/OSHA §3395(e) & IWC Order 14 rest minutes across days (vectorized).

    Args:
        shift_air_temp_c (np.ndarray): 2D array of shape (n_days, n_shift_hours) [deg C],
            or 1D array of shape (n_shift_hours,) for a single day.
        trigger_temp_c (float): High-heat air temperature trigger [deg C] (35.0 C = 95 F, >=).
        iwc_baseline_min (float): CA IWC Order 14 baseline rest [min/day] (20 min in 9-h window).
        nominal_min_per_triggered_hr (float): §3395 nominal rate [min/triggered hr] (5.0 = 10 min / 2 h).
        net_additional_min_if_triggered (float): §3395 net additional rest at end of hr 8 [min] (10.0).

    Returns:
        Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
            - triggered_hrs: Count of shift hours with air_temp_C >= trigger_temp_c [hrs/day].
            - nominal_rest_min: §3395 nominal rest [min/day] = 5 * triggered_hrs.
            - net_additional_min: §3395 net additional rest [min/day] = 10 if triggered_hrs >= 1 else 0.
            - current_rules_min: Total current-rules rest [min/day] = 20 + net_additional_min.
    """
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
    """Compute headline and secondary daily rest-minute gaps [min/worker-day].

    Args:
        daily_wbgt_rest_min (np.ndarray): Sum of hourly NIOSH WBGT rest over shift [min/day].
        daily_current_rules_min (np.ndarray): IWC Order 14 (20 min) + §3395 net [min/day].
        daily_calosha_nominal_min (np.ndarray): §3395 nominal rest [min/day].
        daily_calosha_net_min (np.ndarray): §3395 net additional rest [min/day].

    Returns:
        Tuple[np.ndarray, np.ndarray, np.ndarray]:
            - headline_gap_min: max(0, wbgt_rest - current_rules_rest) [min/day].
            - gap_vs_nominal_min: wbgt_rest - calosha_nominal [min/day] (secondary).
            - gap_vs_net_min: wbgt_rest - calosha_net [min/day] (secondary).
    """
    wbgt = np.asarray(daily_wbgt_rest_min, dtype=float)
    headline_gap = np.maximum(0.0, wbgt - np.asarray(daily_current_rules_min, dtype=float))
    gap_vs_nominal = wbgt - np.asarray(daily_calosha_nominal_min, dtype=float)
    gap_vs_net = wbgt - np.asarray(daily_calosha_net_min, dtype=float)
    return headline_gap, gap_vs_nominal, gap_vs_net
