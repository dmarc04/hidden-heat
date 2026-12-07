"""ERA5-Land native grid geometry and field-to-cell lookup routines.

Provides both:
  1. Legacy nearest-cell centroid assignment (verbatim from 11_fetch_dwr_2022.py) for Phase A parity.
  2. Native-pixel containing-centroid assignment with sea-masked nearest-valid fallback (Phase B).
"""

import math
from typing import Any, Dict, List, Tuple

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Polygon, box

# Exact ECMWF/ERA5_LAND/HOURLY affine projection transform in EPSG:4326:
# x_edge(col) = -180.05 + 0.1 * col  -> center = -180.0 + 0.1 * col
# y_edge(row) =  90.05 - 0.1 * row   -> center =  90.0  - 0.1 * row
NATIVE_ERA5LAND_TRANSFORM: Tuple[float, float, float, float, float, float] = (
    0.1,
    0.0,
    -180.05,
    0.0,
    -0.1,
    90.05,
)


def native_era5land_pixel_center(lat_deg: float, lon_deg: float) -> Tuple[float, float]:
    """Return exact native ECMWF/ERA5_LAND/HOURLY 0.1-deg pixel center (lat_c, lon_c) containing (lat, lon)."""
    dx, _, x0, _, dy, y0 = NATIVE_ERA5LAND_TRANSFORM
    col = math.floor((float(lon_deg) - x0) / dx)
    row = math.floor((float(lat_deg) - y0) / dy)  # dy = -0.1
    lon_c = round(x0 + (col + 0.5) * dx, 4)
    lat_c = round(y0 + (row + 0.5) * dy, 4)
    return lat_c, lon_c


def format_native_cell_id(lat_c: float, lon_c: float) -> str:
    """Format a deterministic native ERA5-Land cell ID from its exact 0.1-deg centre, e.g. 'N36.9_W121.8'."""
    ns = "N" if float(lat_c) >= 0.0 else "S"
    ew = "E" if float(lon_c) >= 0.0 else "W"
    return f"{ns}{abs(float(lat_c)):.1f}_{ew}{abs(float(lon_c)):.1f}"


def build_native_cell_polygon(lat_c: float, lon_c: float) -> Polygon:
    """Build exact native 0.1-deg ERA5-Land cell polygon from native pixel edges in EPSG:4326."""
    return box(
        round(float(lon_c) - 0.05, 5),
        round(float(lat_c) - 0.05, 5),
        round(float(lon_c) + 0.05, 5),
        round(float(lat_c) + 0.05, 5),
    )


def assign_fields_nearest_legacy(
    sb_gdf: gpd.GeoDataFrame,
    cells_df: pd.DataFrame,
    crs: str = "EPSG:3310",
) -> gpd.GeoDataFrame:
    """Assign each field polygon to nearest ERA5-Land cell center by centroid (EPSG:3310).

    Moved verbatim from src/m1_fields/11_fetch_dwr_2022.py (L244-L265).
    """
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cx, cy = transformer.transform(cells_df["longitude"].to_numpy(), cells_df["latitude"].to_numpy())

    centroids = sb_gdf.to_crs(crs).geometry.centroid
    fx = centroids.x.to_numpy()
    fy = centroids.y.to_numpy()

    nearest_cids = []
    nearest_dists_km = []
    nearest_places = []
    for x, y in zip(fx, fy):
        d_km = np.sqrt((cx - x) ** 2 + (cy - y) ** 2) / 1000.0
        idx = int(np.argmin(d_km))
        nearest_cids.append(str(cells_df.iloc[idx]["cell_id"]))
        nearest_dists_km.append(round(float(d_km[idx]), 2))
        nearest_places.append(str(cells_df.iloc[idx]["nearest_place"]))

    out = sb_gdf.copy()
    out["cell_id"] = nearest_cids
    out["dist_to_cell_km"] = nearest_dists_km
    out["cell_nearest_place"] = nearest_places
    return out


def assign_fields_to_native_cells(
    sb_gdf: gpd.GeoDataFrame,
    valid_cells_df: pd.DataFrame,
    crs: str = "EPSG:3310",
) -> Tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame]:
    """Assign each field to the native ERA5-Land pixel containing its centroid; if sea-masked, to nearest valid pixel.

    Args:
        sb_gdf: DWR strawberry fields GeoDataFrame (with field_id, area_ha, geometry).
        valid_cells_df: Valid native ERA5-Land cells with columns [cell_id, latitude, longitude, nearest_place,
            distance_to_coast_km, zone].
        crs: Projected analysis CRS (EPSG:3310).

    Returns:
        Tuple of:
          - enriched fields GeoDataFrame (with cell_id, dist_to_cell_km, is_sea_masked_borrowed,
            native_pixel_lat, native_pixel_lon)
          - per_cell_ha DataFrame (cell_id, field_count, strawberry_ha, borrowed_field_count, borrowed_ha)
          - sea_masked_log DataFrame (per sea-masked native pixel -> assigned valid cell summary)
    """
    gdf_3310 = sb_gdf.to_crs(crs).copy()
    centroids_3310 = gdf_3310.geometry.centroid
    fx = centroids_3310.x.to_numpy(dtype=float)
    fy = centroids_3310.y.to_numpy(dtype=float)

    to_4326 = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    flons, flats = to_4326.transform(fx, fy)

    cx, cy = to_3310.transform(
        valid_cells_df["longitude"].to_numpy(dtype=float),
        valid_cells_df["latitude"].to_numpy(dtype=float),
    )

    # Key lookup: (round(lat_c, 1), round(lon_c, 1)) -> row index in valid_cells_df
    coord_to_idx: Dict[Tuple[float, float], int] = {}
    for i, r in valid_cells_df.reset_index(drop=True).iterrows():
        coord_to_idx[(round(float(r["latitude"]), 1), round(float(r["longitude"]), 1))] = i

    vc = valid_cells_df.reset_index(drop=True)
    assigned_cids: List[str] = []
    assigned_places: List[str] = []
    assigned_dists: List[float] = []
    borrowed_flags: List[bool] = []
    nat_lats: List[float] = []
    nat_lons: List[float] = []

    for x, y, lat, lon in zip(fx, fy, flats, flons):
        nlat, nlon = native_era5land_pixel_center(lat, lon)
        nat_lats.append(nlat)
        nat_lons.append(nlon)
        key = (round(nlat, 1), round(nlon, 1))
        if key in coord_to_idx:
            idx = coord_to_idx[key]
            borrowed = False
        else:
            dists_km = np.hypot(cx - x, cy - y) / 1000.0
            idx = int(np.argmin(dists_km))
            borrowed = True
        dist_km = float(np.hypot(cx[idx] - x, cy[idx] - y) / 1000.0)
        assigned_cids.append(str(vc.iloc[idx]["cell_id"]))
        assigned_places.append(str(vc.iloc[idx]["nearest_place"]))
        assigned_dists.append(round(dist_km, 2))
        borrowed_flags.append(borrowed)

    gdf_3310["cell_id"] = assigned_cids
    gdf_3310["cell_nearest_place"] = assigned_places
    gdf_3310["dist_to_cell_km"] = assigned_dists
    gdf_3310["is_sea_masked_borrowed"] = borrowed_flags
    gdf_3310["native_pixel_lat"] = nat_lats
    gdf_3310["native_pixel_lon"] = nat_lons

    # Per-cell strawberry hectares + borrowed breakdown
    agg = gdf_3310.groupby("cell_id", as_index=False).agg(
        field_count=("field_id", "count"),
        strawberry_ha=("area_ha", "sum"),
        borrowed_field_count=("is_sea_masked_borrowed", "sum"),
        borrowed_ha=("area_ha", lambda s: float(s[gdf_3310.loc[s.index, "is_sea_masked_borrowed"]].sum())),
    )
    per_cell = (
        vc[["cell_id", "latitude", "longitude", "nearest_place", "distance_to_coast_km", "zone"]]
        .merge(agg, on="cell_id", how="left")
        .fillna({"field_count": 0, "strawberry_ha": 0.0, "borrowed_field_count": 0, "borrowed_ha": 0.0})
    )
    per_cell["field_count"] = per_cell["field_count"].astype(int)
    per_cell["borrowed_field_count"] = per_cell["borrowed_field_count"].astype(int)
    per_cell["strawberry_ha"] = per_cell["strawberry_ha"].round(2)
    per_cell["borrowed_ha"] = per_cell["borrowed_ha"].round(2)
    per_cell = per_cell.sort_values(["distance_to_coast_km", "cell_id"]).reset_index(drop=True)

    # Sea-masked borrowed log
    borrowed_df = gdf_3310[gdf_3310["is_sea_masked_borrowed"]].copy()
    if len(borrowed_df) > 0:
        sea_log = (
            borrowed_df.groupby(["native_pixel_lat", "native_pixel_lon", "cell_id", "cell_nearest_place"], as_index=False)
            .agg(
                field_count=("field_id", "count"),
                strawberry_ha=("area_ha", "sum"),
                dist_mean_km=("dist_to_cell_km", "mean"),
                dist_median_km=("dist_to_cell_km", "median"),
                dist_min_km=("dist_to_cell_km", "min"),
                dist_max_km=("dist_to_cell_km", "max"),
            )
            .sort_values(["native_pixel_lat", "native_pixel_lon", "cell_id"], ascending=[False, True, True])
            .reset_index(drop=True)
        )
        sea_log["strawberry_ha"] = sea_log["strawberry_ha"].round(2)
        sea_log["dist_mean_km"] = sea_log["dist_mean_km"].round(2)
        sea_log["dist_median_km"] = sea_log["dist_median_km"].round(2)
    else:
        sea_log = pd.DataFrame(
            columns=[
                "native_pixel_lat", "native_pixel_lon", "cell_id", "cell_nearest_place",
                "field_count", "strawberry_ha", "dist_mean_km", "dist_median_km", "dist_min_km", "dist_max_km",
            ]
        )

    return gdf_3310, per_cell, sea_log
