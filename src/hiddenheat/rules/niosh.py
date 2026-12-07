"""NIOSH (2016-106) WBGT REL/RAL thresholds and 1-hour TWA rest minutes (Bernard et al. 2023).

Moved verbatim from src/m3_rules/rest_minutes.py and src/m2_wbgt/run_wbgt_v001.py.
"""

import math
from typing import Any, Dict, List, Tuple

import numpy as np

LIMIT_KEYS: List[Tuple[str, str]] = [
    ("rel_300", "REL 300 W (28.2 °C, Headline)"),
    ("ral_300", "RAL 300 W (25.0 °C)"),
    ("rel_415", "REL 415 W (26.6 °C)"),
    ("ral_415", "RAL 415 W (23.0 °C)"),
]


def niosh_limit_c(m_watts: float, limit_type: str = "REL") -> float:
    """Compute exact NIOSH (2016-106) WBGT limit [deg C] for metabolic rate M [W]."""
    lt = limit_type.upper()
    if lt == "REL":
        return 56.7 - 11.5 * math.log10(float(m_watts))
    if lt == "RAL":
        return 59.9 - 14.1 * math.log10(float(m_watts))
    raise ValueError(f"limit_type must be 'REL' or 'RAL', got {limit_type!r}")


def get_niosh_thresholds(cfg: Dict[str, Any]) -> Dict[str, float]:
    """Derive NIOSH REL and RAL thresholds from config and assert against expected_values_C."""
    workloads = cfg["module3_rules"]["workloads_W"]
    expected = cfg["module3_rules"]["niosh"]["expected_values_C"]

    m_mod = float(workloads["moderate"])  # 300 W
    m_hvy = float(workloads["heavy"])     # 415 W

    rel_mod_eq = 56.7 - 11.5 * math.log10(m_mod)
    ral_mod_eq = 59.9 - 14.1 * math.log10(m_mod)
    rel_hvy_eq = 56.7 - 11.5 * math.log10(m_hvy)
    ral_hvy_eq = 59.9 - 14.1 * math.log10(m_hvy)

    assert round(rel_mod_eq, 1) == expected["moderate"]["REL"], f"REL 300W mismatch: {rel_mod_eq}"
    assert round(ral_mod_eq, 1) == expected["moderate"]["RAL"], f"RAL 300W mismatch: {ral_mod_eq}"
    assert round(rel_hvy_eq, 1) == expected["heavy"]["REL"], f"REL 415W mismatch: {rel_hvy_eq}"
    assert round(ral_hvy_eq, 1) == expected["heavy"]["RAL"], f"RAL 415W mismatch: {ral_hvy_eq}"

    return {
        "rel_300_C": float(expected["moderate"]["REL"]),
        "ral_300_C": float(expected["moderate"]["RAL"]),
        "rel_415_C": float(expected["heavy"]["REL"]),
        "ral_415_C": float(expected["heavy"]["RAL"]),
        "rel_300_eq_C": rel_mod_eq,
        "ral_300_eq_C": ral_mod_eq,
        "rel_415_eq_C": rel_hvy_eq,
        "ral_415_eq_C": ral_hvy_eq,
    }


def compute_wbgt_rest_minutes(
    wbgt_c: np.ndarray,
    m_work_w: float,
    m_rest_w: float = 115.0,
    limit_type: str = "REL",
) -> np.ndarray:
    """Compute NIOSH 1-hour TWA rest minutes per working hour [min/h, 0..60] (vectorized)."""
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
