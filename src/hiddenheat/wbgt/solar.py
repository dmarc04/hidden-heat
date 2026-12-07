"""Solar geometry (Spencer 1971) and direct-beam decomposition (Erbs et al. 1982).

Moved verbatim from src/m2_wbgt/run_wbgt_v001.py (L70-L158).
"""

import math
from typing import Tuple

import numpy as np
import pandas as pd


def compute_solar_zenith(
    time_utc: pd.Series,
    longitude_deg: np.ndarray,
    latitude_deg: np.ndarray,
    offset_minutes: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute cosine of solar zenith angle and solar zenith angle [deg] at UTC time + offset.

    Args:
        time_utc (pd.Series): Timezone-aware UTC timestamps.
        longitude_deg (np.ndarray): Cell longitudes [deg east].
        latitude_deg (np.ndarray): Cell latitudes [deg north].
        offset_minutes (float): Time shift in minutes (use -30.0 for preceding-hour midpoint).

    Returns:
        Tuple[np.ndarray, np.ndarray]:
            - cos_sza: Cosine of solar zenith angle [dimensionless, -1 to 1].
            - sza_deg: Solar zenith angle [degrees, 0 to 180].
    """
    t_eval = time_utc + pd.Timedelta(minutes=offset_minutes)
    doy = t_eval.dt.day_of_year.to_numpy(dtype=float)
    hour_utc = t_eval.dt.hour.to_numpy(dtype=float) + t_eval.dt.minute.to_numpy(dtype=float) / 60.0

    # Solar declination angle (Spencer 1971)
    gamma = 2.0 * math.pi * (doy - 1.0) / 365.0
    delta = (
        0.006918
        - 0.399912 * np.cos(gamma)
        + 0.070257 * np.sin(gamma)
        - 0.006758 * np.cos(2.0 * gamma)
        + 0.000907 * np.sin(2.0 * gamma)
        - 0.002697 * np.cos(3.0 * gamma)
        + 0.00148 * np.sin(3.0 * gamma)
    )

    # Equation of time [minutes]
    eot = 229.18 * (
        0.000075
        + 0.001868 * np.cos(gamma)
        - 0.032077 * np.sin(gamma)
        - 0.014615 * np.cos(2.0 * gamma)
        - 0.040849 * np.sin(2.0 * gamma)
    )

    solar_time_min = hour_utc * 60.0 + 4.0 * longitude_deg + eot
    hour_angle_rad = np.radians((solar_time_min / 4.0) - 180.0)
    lat_rad = np.radians(latitude_deg)

    cos_sza = np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.cos(hour_angle_rad)
    cos_sza = np.clip(cos_sza, -1.0, 1.0)
    sza_deg = np.degrees(np.arccos(cos_sza))
    return cos_sza, sza_deg


def compute_erbs_fdir(
    ssrd_w_m2: np.ndarray,
    cos_sza: np.ndarray,
    sza_deg: np.ndarray,
    max_zenith_deg: float = 85.0,
) -> np.ndarray:
    """Compute provisional direct-beam fraction fdir via Erbs et al. (1982) with zenith cutoff.

    Args:
        ssrd_w_m2 (np.ndarray): Downward surface shortwave radiation [W/m^2].
        cos_sza (np.ndarray): Cosine of solar zenith angle at mid-hour [dimensionless].
        sza_deg (np.ndarray): Solar zenith angle at mid-hour [deg].
        max_zenith_deg (float): Zenith threshold above which fdir is forced to 0 [deg].

    Returns:
        np.ndarray: Direct-beam fraction fdir [dimensionless, 0 to 0.90].
    """
    solar_constant_w_m2 = 1361.0
    i0_horiz = np.maximum(0.0, solar_constant_w_m2 * cos_sza)

    with np.errstate(divide="ignore", invalid="ignore"):
        kt = np.where(i0_horiz > 10.0, ssrd_w_m2 / i0_horiz, 0.0)
    kt = np.clip(kt, 0.0, 1.2)

    kd = np.where(
        kt <= 0.22,
        1.0 - 0.09 * kt,
        np.where(
            kt <= 0.80,
            0.9511 - 0.1604 * kt + 4.388 * (kt ** 2) - 16.638 * (kt ** 3) + 12.336 * (kt ** 4),
            0.165,
        ),
    )
    # Clamp to [0, 0.90] per KNMI/Liljegren operational guard, and set 0 when zenith > max_zenith_deg
    return np.where(sza_deg <= max_zenith_deg, np.clip(1.0 - kd, 0.0, 0.90), 0.0)
