"""10 m to 2 m rural wind scaling using EPA ISC3 / Liljegren stability classes.

Moved verbatim from src/m2_wbgt/03_bias_correct_rural_v003.py (L164-L208).
"""

import numpy as np
import thermofeel.liljegren as tf_liljegren


def compute_wind_2m_rural(
    va_10m_mps: np.ndarray,
    cossza: np.ndarray,
    ssrd_w_m2: np.ndarray,
    min_wind_10m: float,
    rural_exp: np.ndarray,
    min_wind_2m: float,
) -> np.ndarray:
    """Scale 10 m wind [m/s] to 2 m using KNMI 0.62 m/s floor, LSRDT + RURAL_EXP, and 0.13 m/s floor.

    Args:
        va_10m_mps (np.ndarray): ERA5-Land 10 m wind speed [m/s].
        cossza (np.ndarray): Mid-hour cosine of solar zenith angle [dimensionless].
        ssrd_w_m2 (np.ndarray): Downward shortwave radiation [W/m^2].
        min_wind_10m (float): Minimum 10 m wind floor [m/s] (0.62 from config).
        rural_exp (np.ndarray): Length-6 Pasquill-Gifford A-F rural power-law exponents from config.
        min_wind_2m (float): Minimum 2 m wind floor [m/s] (0.13 from config).

    Returns:
        np.ndarray: 2 m wind speed [m/s] for direct input to thermofeel.liljegren.wbgt.
    """
    va = np.maximum(np.asarray(va_10m_mps, dtype=float), float(min_wind_10m))
    cossza = np.asarray(cossza, dtype=float)
    ssrd = np.asarray(ssrd_w_m2, dtype=float)

    daytime = cossza > 0.0
    col = np.where(
        ssrd >= 925.0,
        0,
        np.where(ssrd >= 675.0, 1, np.where(ssrd >= 175.0, 2, 3)),
    )
    col = np.where(daytime, col, 5)

    row_day = np.where(
        va >= 6.0,
        4,
        np.where(va >= 5.0, 3, np.where(va >= 3.0, 2, np.where(va >= 2.0, 1, 0))),
    )
    row_night = np.where(va >= 2.5, 2, np.where(va >= 2.0, 1, 0))
    row = np.where(daytime, row_day, row_night)

    stability_class = tf_liljegren.LSRDT[row, col]
    exp_arr = rural_exp[stability_class - 1]
    return np.maximum(va * (2.0 / 10.0) ** exp_arr, float(min_wind_2m))
