"""Bias correction (month x local_hour linear scaling) and validation (in-sample, LOSO, heat wave)."""

from hiddenheat.correct.bias import (
    apply_linear_scaling_correction,
    compute_month_hour_offsets,
    map_cells_to_nearest_station,
)
from hiddenheat.correct.validate import (
    calc_stats,
    exceedance_stats,
    run_heatwave_residuals,
    run_insample_and_loso_validation,
)

__all__ = [
    "compute_month_hour_offsets",
    "map_cells_to_nearest_station",
    "apply_linear_scaling_correction",
    "calc_stats",
    "exceedance_stats",
    "run_insample_and_loso_validation",
    "run_heatwave_residuals",
]
