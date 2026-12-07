"""ECMWF/ERA5_LAND/HOURLY native-grid cell selection and hourly extraction.

Fixes the two prototype v001-v003 extraction bugs:
  1. Uses exact native crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05] (EPSG:4326) so
     coordinates are NOT shifted by (-0.05 deg S, +0.05 deg E) via getRegion(..., 11132).
  2. Selects EVERY native 0.1-deg pixel with valid season data that intersects study_geom
     OR contains any DWR strawberry field centroid.
"""

import math
import time
from typing import Any, Dict, List, Tuple

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import shape

from hiddenheat.fields.lookup import (
    NATIVE_ERA5LAND_TRANSFORM,
    build_native_cell_polygon,
    format_native_cell_id,
    native_era5land_pixel_center,
)


def select_native_era5land_cells(
    study_geom_ee: ee.Geometry,
    fields_gdf: gpd.GeoDataFrame,
    year: int,
    cfg: Dict[str, Any],
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Select every native 0.1-deg ERA5-Land pixel with valid data intersecting study_geom or containing a field centroid.

    Returns:
        Tuple of (valid_cells_df, all_candidate_audit_df).
    """
    study_poly_4326 = shape(study_geom_ee.getInfo()).buffer(0)
    fields_4326 = fields_gdf.to_crs("EPSG:4326")
    field_cent_pts = fields_gdf.to_crs(cfg["project"]["crs_analysis"]).geometry.centroid.to_crs("EPSG:4326")

    # Determine bounding box of study_geom union fields_4326
    s_minx, s_miny, s_maxx, s_maxy = study_poly_4326.bounds
    f_minx, f_miny, f_maxx, f_maxy = fields_4326.total_bounds
    minx = min(s_minx, f_minx) - 0.12
    miny = min(s_miny, f_miny) - 0.12
    maxx = max(s_maxx, f_maxx) + 0.12
    maxy = max(s_maxy, f_maxy) + 0.12

    dx, _, x0, _, dy, y0 = NATIVE_ERA5LAND_TRANSFORM
    col_min = math.floor((minx - x0) / dx)
    col_max = math.floor((maxx - x0) / dx)
    row_min = math.floor((maxy - y0) / dy)  # dy = -0.1
    row_max = math.floor((miny - y0) / dy)

    # Set of native pixel centers containing at least one DWR field centroid
    field_native_pixels = set()
    for pt in field_cent_pts:
        nlat, nlon = native_era5land_pixel_center(pt.y, pt.x)
        field_native_pixels.add((round(nlat, 1), round(nlon, 1)))

    candidates: List[Dict[str, Any]] = []
    for row in range(row_min, row_max + 1):
        lat_c = round(y0 + (row + 0.5) * dy, 4)
        for col in range(col_min, col_max + 1):
            lon_c = round(x0 + (col + 0.5) * dx, 4)
            poly = build_native_cell_polygon(lat_c, lon_c)
            inter_study = bool(poly.intersects(study_poly_4326))
            has_field = (round(lat_c, 1), round(lon_c, 1)) in field_native_pixels
            if inter_study or has_field:
                candidates.append(
                    {
                        "lat_c": lat_c,
                        "lon_c": lon_c,
                        "intersects_study_geom": inter_study,
                        "contains_field_centroid": has_field,
                    }
                )

    # Check valid 2022 season count at every candidate native pixel center in ONE batched EE reduceRegions call
    start_utc = f"{year}-05-01T07:00:00"
    end_utc = f"{year}-11-01T07:00:00"
    col_ee = (
        ee.ImageCollection(cfg["datasets"]["era5_land"]["id"])
        .filterDate(start_utc, end_utc)
        .select(["temperature_2m"])
    )
    cnt_img = col_ee.count().unmask(0).rename("valid_hrs")
    pt_feats = [
        ee.Feature(ee.Geometry.Point([c["lon_c"], c["lat_c"]]), {"idx": i})
        for i, c in enumerate(candidates)
    ]
    res = cnt_img.reduceRegions(
        collection=ee.FeatureCollection(pt_feats),
        reducer=ee.Reducer.first(),
        crs="EPSG:4326",
        crsTransform=list(NATIVE_ERA5LAND_TRANSFORM),
    ).getInfo()["features"]
    cnt_map = {int(f["properties"]["idx"]): int(f["properties"].get("first") or 0) for f in res}

    expected_hrs = int(cfg["time"]["hours_per_season"])
    for i, c in enumerate(candidates):
        c["valid_hrs"] = cnt_map.get(i, 0)
        c["has_valid_data"] = c["valid_hrs"] == expected_hrs

    audit_df = pd.DataFrame(candidates).sort_values(["lat_c", "lon_c"], ascending=[False, True]).reset_index(drop=True)
    valid_df = audit_df[audit_df["has_valid_data"]].copy().reset_index(drop=True)
    # Deterministic native-centre cell IDs, e.g. N36.9_W121.8
    valid_df["cell_id"] = [
        format_native_cell_id(float(r["lat_c"]), float(r["lon_c"]))
        for _, r in valid_df.iterrows()
    ]
    valid_df = valid_df.rename(columns={"lat_c": "latitude", "lon_c": "longitude"})
    return valid_df, audit_df


def extract_era5land_native_hourly(
    valid_cells_df: pd.DataFrame,
    year: int,
    cfg: Dict[str, Any],
) -> pd.DataFrame:
    """Extract hourly ERA5-Land weather strictly at native crsTransform (zero half-cell shift)."""
    bands_cfg = cfg["datasets"]["era5_land"]["bands"]
    bands = [
        bands_cfg["t2m"],
        bands_cfg["d2m"],
        bands_cfg["ssrd_hourly"],
        bands_cfg["sp"],
        bands_cfg["u10"],
        bands_cfg["v10"],
    ]
    dataset_id = cfg["datasets"]["era5_land"]["id"]
    tz_local = cfg["project"]["timezone_local"]
    expected_hrs = int(cfg["time"]["hours_per_season"])

    pts_coords = [[float(r["longitude"]), float(r["latitude"])] for _, r in valid_cells_df.iterrows()]
    cells_geom = ee.Geometry.MultiPoint(pts_coords)

    # Confirm bandNames on .first() per guardrail
    first_bands = ee.ImageCollection(dataset_id).first().bandNames().getInfo()
    for b in bands:
        assert b in first_bands, f"Band {b} missing from {dataset_id}!"

    month_slices = [
        ("May", f"{year}-05-01T07:00:00", f"{year}-06-01T07:00:00", 31 * 24),
        ("Jun", f"{year}-06-01T07:00:00", f"{year}-07-01T07:00:00", 30 * 24),
        ("Jul", f"{year}-07-01T07:00:00", f"{year}-08-01T07:00:00", 31 * 24),
        ("Aug", f"{year}-08-01T07:00:00", f"{year}-09-01T07:00:00", 31 * 24),
        ("Sep", f"{year}-09-01T07:00:00", f"{year}-10-01T07:00:00", 30 * 24),
        ("Oct", f"{year}-10-01T07:00:00", f"{year}-11-01T07:00:00", 31 * 24),
    ]

    all_dfs: List[pd.DataFrame] = []
    for mname, t_start, t_end, exp_imgs in month_slices:
        t0 = time.time()
        # Pre-month availability check: image count == days * 24 and all 6 required bands present
        raw_col = ee.ImageCollection(dataset_id).filterDate(t_start, t_end)
        n_imgs = int(raw_col.size().getInfo())
        if n_imgs != exp_imgs:
            raise RuntimeError(
                f"ERA5-Land availability check FAILED for {mname} {year}: "
                f"expected {exp_imgs} images (days*24), got {n_imgs}."
            )
        m_bands = raw_col.first().bandNames().getInfo()
        missing_b = [b for b in bands if b not in m_bands]
        if missing_b:
            raise RuntimeError(
                f"ERA5-Land band check FAILED for {mname} {year}: missing bands {missing_b}."
            )

        col = raw_col.select(bands)
        raw = col.getRegion(
            geometry=cells_geom,
            crs="EPSG:4326",
            crsTransform=list(NATIVE_ERA5LAND_TRANSFORM),
        ).getInfo()
        m_df = pd.DataFrame(raw[1:], columns=raw[0])
        exp_rows = len(valid_cells_df) * exp_imgs
        if len(m_df) != exp_rows:
            raise RuntimeError(
                f"ERA5-Land row count check FAILED for {mname} {year}: expected {exp_rows}, got {len(m_df)}."
            )
        print(
            f"  - {mname} {year} availability OK ({n_imgs}/{exp_imgs} imgs, 6/6 bands) "
            f"-> extracted {len(m_df):,} rows in {time.time() - t0:.2f}s"
        )
        all_dfs.append(m_df)

    df = pd.concat(all_dfs, ignore_index=True)
    df["latitude"] = df["latitude"].astype(float).round(4)
    df["longitude"] = df["longitude"].astype(float).round(4)

    # Assert ZERO half-cell shift: every extracted center lands exactly on the 0.1-deg native grid
    max_lat_err = float(np.max(np.abs(df["latitude"] - np.round(df["latitude"], 1))))
    max_lon_err = float(np.max(np.abs(df["longitude"] - np.round(df["longitude"], 1))))
    assert max_lat_err < 1e-4 and max_lon_err < 1e-4, (
        f"Non-native coordinates detected: max_lat_err={max_lat_err}, max_lon_err={max_lon_err}"
    )

    df["time_utc"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    df["time_local"] = df["time_utc"].dt.tz_convert(tz_local)

    # Map exact (lat, lon) -> cell_id from valid_cells_df
    key_df = valid_cells_df[["cell_id", "latitude", "longitude"]].copy()
    key_df["lat_key"] = key_df["latitude"].round(1)
    key_df["lon_key"] = key_df["longitude"].round(1)
    df["lat_key"] = df["latitude"].round(1)
    df["lon_key"] = df["longitude"].round(1)
    df = df.merge(key_df[["cell_id", "lat_key", "lon_key"]], on=["lat_key", "lon_key"], how="inner")
    df.drop(columns=["lat_key", "lon_key"], inplace=True)

    assert len(df) == len(valid_cells_df) * expected_hrs, (
        f"Row count mismatch: got {len(df)}, expected {len(valid_cells_df) * expected_hrs}"
    )
    return df.sort_values(["cell_id", "time_utc"]).reset_index(drop=True)


def pair_stations_to_native_cells(
    active_meta: pd.DataFrame,
    valid_cells_df: pd.DataFrame,
    crs: str,
) -> pd.DataFrame:
    """Pair each active CIMIS station to its containing native 0.1-deg pixel (or nearest valid pixel)."""
    from pyproj import Transformer

    to_3310 = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cx, cy = to_3310.transform(
        valid_cells_df["longitude"].to_numpy(dtype=float),
        valid_cells_df["latitude"].to_numpy(dtype=float),
    )
    vc = valid_cells_df.reset_index(drop=True)
    coord_to_idx: Dict[tuple, int] = {
        (round(float(r["latitude"]), 1), round(float(r["longitude"]), 1)): i
        for i, r in vc.iterrows()
    }

    rows: List[dict] = []
    for _, st in active_meta.iterrows():
        lat = float(st["latitude"])
        lon = float(st["longitude"])
        sx, sy = to_3310.transform(lon, lat)
        nlat, nlon = native_era5land_pixel_center(lat, lon)
        key = (round(nlat, 1), round(nlon, 1))
        if key in coord_to_idx:
            idx = coord_to_idx[key]
            in_containing = True
        else:
            dists = np.hypot(cx - sx, cy - sy) / 1000.0
            idx = int(np.argmin(dists))
            in_containing = False
        dist_km = float(np.hypot(cx[idx] - sx, cy[idx] - sy) / 1000.0)
        rec = dict(st)
        rec["native_pixel_lat"] = nlat
        rec["native_pixel_lon"] = nlon
        rec["paired_cell_id"] = str(vc.iloc[idx]["cell_id"])
        rec["paired_cell_lat"] = float(vc.iloc[idx]["latitude"])
        rec["paired_cell_lon"] = float(vc.iloc[idx]["longitude"])
        rec["paired_cell_place"] = str(vc.iloc[idx]["nearest_place"])
        rec["paired_in_containing_pixel"] = in_containing
        rec["dist_to_cell_km"] = round(dist_km, 2)
        rows.append(rec)

    return pd.DataFrame(rows).sort_values("distance_to_coast_km").reset_index(drop=True)
