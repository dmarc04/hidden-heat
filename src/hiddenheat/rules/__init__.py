"""Occupational heat-stress rules engine: NIOSH TWA, Cal/OSHA §3395, IWC Order 14, and gaps."""

from hiddenheat.rules.calosha import compute_daily_calosha_rest, compute_daily_gaps
from hiddenheat.rules.gap import (
    build_daily_table,
    build_presentation_headline_table,
    compute_season_total_unmet_rest,
    summarize_group,
    weighted_quantile,
)
from hiddenheat.rules.niosh import (
    LIMIT_KEYS,
    compute_wbgt_rest_minutes,
    get_niosh_thresholds,
    niosh_limit_c,
)

__all__ = [
    "LIMIT_KEYS",
    "get_niosh_thresholds",
    "niosh_limit_c",
    "compute_wbgt_rest_minutes",
    "compute_daily_calosha_rest",
    "compute_daily_gaps",
    "weighted_quantile",
    "build_daily_table",
    "summarize_group",
    "build_presentation_headline_table",
    "compute_season_total_unmet_rest",
]
