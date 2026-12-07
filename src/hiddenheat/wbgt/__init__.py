"""WBGT physics wrappers: solar geometry, rural wind scaling, and thermofeel engine."""

from hiddenheat.wbgt.engine import compute_grid_wbgt_rural, compute_station_wbgt
from hiddenheat.wbgt.solar import compute_erbs_fdir, compute_solar_zenith
from hiddenheat.wbgt.wind import compute_wind_2m_rural

__all__ = [
    "compute_solar_zenith",
    "compute_erbs_fdir",
    "compute_wind_2m_rural",
    "compute_grid_wbgt_rural",
    "compute_station_wbgt",
]
