"""Shared shoreline distance and unified provisional zone assignment for M1 and M2.

Purpose:
    Derives the open-ocean Monterey Bay shoreline from ESA WorldCover v200 (10 m, class 80)
    using morphological opening (750 m circular kernel at 100 m in EPSG:3310) followed by
    selecting the single largest connected ocean polygon. This excludes Elkhorn Slough,
    Moss Landing Harbor, Pajaro/Salinas river mouths, and all inland lakes/reservoirs.
    Provides ONE unified provisional zone rule (<10 km Coastal, 10-20 km Mid-Valley, >=20 km Inland)
    shared by Module 1 (spatial blocks / zonal hectares) and Module 2 (ERA5-Land weather cells),
    plus nearest-place lookup from US Census TIGERweb Places (Incorporated Places & CDPs).

Inputs:
    - config.yaml: project.crs_analysis, study_area.bbox_wgs84.
    - Earth Engine: ESA/WorldCover/v200 (band: Map, class 80 = permanent water).
    - US Census TIGERweb REST API: Places_CouSub_ConCity_SubMCD (Layers 4 & 5).

Outputs:
    - Reusable functions for open-ocean distance (km), unified zone assignment, and place labels.

How to run (sanity check on Castroville, Watsonville, Salinas):
    .venv\\Scripts\\python src/common/zones.py

TDD Section:
    Supports §1.3 (Study area coast-to-inland gradient) and §2.2 (Unified zoning across M1/M2).
"""

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import ee
import pandas as pd
import requests
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import load_config
from src.common.ee_init import init_ee


# ===== SECTION 1: Unified Provisional Zone Rule =====
# Single coast-to-inland distance rule shared by Module 1 and Module 2.
# Note: config.yaml zones.method remains TODO until CIMIS afternoon-temp validation settles final zones.

ZONE_BANDS_KM: Tuple[float, float] = (10.0, 20.0)

ZONE_LABELS: Dict[str, str] = {
    "coastal": "Coastal (<10 km)",
    "mid_valley": "Mid-Valley (10-20 km)",
    "inland": "Inland (>=20 km)",
}

ZONE_ORDER: List[str] = ["coastal", "mid_valley", "inland"]


def assign_distance_zone(distance_km: float) -> str:
    """Assign a single unified provisional zone from distance to open-ocean shoreline.

    Args:
        distance_km (float): Euclidean distance to open-ocean Monterey Bay shoreline [km].

    Returns:
        str: One of 'coastal' (<10 km), 'mid_valley' (10-20 km), or 'inland' (>=20 km).
    """
    low_km, high_km = ZONE_BANDS_KM
    if distance_km < low_km:
        return "coastal"
    if distance_km < high_km:
        return "mid_valley"
    return "inland"


# ===== SECTION 2: Open-Ocean Monterey Bay Polygon & Exact Distance in EPSG:3310 =====
# Applies morphological opening to ESA/WorldCover/v200 permanent water (class 80) at 100 m,
# vectorizes the open-ocean mask in EPSG:3310, and keeps only the single largest polygon
# (Monterey Bay / Pacific Ocean), guaranteeing exclusion of all sloughs, harbors, river mouths, and lakes.

_CACHED_OCEAN_POLY: Optional[BaseGeometry] = None


def get_open_ocean_polygon_3310(
    cfg: Dict[str, Any],
    scale_m: int = 100,
    opening_radius_m: int = 750,
) -> BaseGeometry:
    """Extract the open-ocean Monterey Bay polygon in California Albers (EPSG:3310).

    Args:
        cfg (Dict[str, Any]): Pipeline configuration dictionary from config.yaml.
        scale_m (int): Processing pixel spacing in EPSG:3310 [m]. Default 100 m.
        opening_radius_m (int): Circular morphological opening radius [m]. Default 750 m
            (removes water features narrower than ~1.5 km: Elkhorn Slough, Moss Landing
            Harbor, Pajaro & Salinas river mouths, inland lakes).

    Returns:
        BaseGeometry: Shapely polygon of the open Monterey Bay ocean in EPSG:3310 [meters].
    """
    global _CACHED_OCEAN_POLY
    if _CACHED_OCEAN_POLY is not None:
        return _CACHED_OCEAN_POLY

    crs = cfg["project"]["crs_analysis"]
    bbox = cfg["study_area"]["bbox_wgs84"]

    # Pad west into Monterey Bay so morphological erosion never shrinks the western bbox boundary
    padded_region = ee.Geometry.BBox(
        bbox["west"] - 0.15,
        bbox["south"] - 0.08,
        bbox["east"] + 0.03,
        bbox["north"] + 0.08,
    )

    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    water_binary = wc.eq(80).unmask(1).clip(padded_region)

    # Morphological opening: erode narrow channels/sloughs/harbors, then dilate back to open beach edge
    open_ocean = (
        water_binary.focalMin(radius=opening_radius_m, kernelType="circle", units="meters")
        .focalMax(radius=opening_radius_m, kernelType="circle", units="meters")
        .gt(0)
        .selfMask()
        .byte()
    )

    # Vectorize in EPSG:3310 (100 m) and retrieve the single largest polygon (= Pacific / Monterey Bay)
    ocean_fc = open_ocean.reduceToVectors(
        geometry=padded_region,
        crs=crs,
        scale=scale_m,
        geometryType="polygon",
        eightConnected=True,
        maxPixels=1e8,
        bestEffort=False,
    )

    # EE getInfo returns GeoJSON in WGS84 unless geometry is transformed; reproject vertices to EPSG:3310
    feats = ocean_fc.getInfo()["features"]
    assert len(feats) > 0, "Failed to extract open-ocean polygon from ESA/WorldCover/v200!"

    import geopandas as gpd

    geoms_4326 = [shape(f["geometry"]) for f in feats]
    polys_3310 = list(gpd.GeoSeries(geoms_4326, crs="EPSG:4326").to_crs(crs))
    ocean_poly = max(polys_3310, key=lambda g: g.area)
    _CACHED_OCEAN_POLY = ocean_poly
    return ocean_poly


def sample_distance_to_coast_km(
    points: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    scale_m: int = 100,
    opening_radius_m: int = 750,
) -> pd.DataFrame:
    """Compute exact Euclidean distance (km, EPSG:3310) from WGS84 points to open-ocean shoreline.

    Args:
        points (List[Dict[str, Any]]): Each dict must contain 'id', 'longitude', and 'latitude' [deg].
        cfg (Dict[str, Any]): Pipeline configuration dictionary.
        scale_m (int): Shoreline vectorization pixel size [m].
        opening_radius_m (int): Morphological opening radius [m].

    Returns:
        pd.DataFrame: Columns ['id', 'longitude', 'latitude', 'distance_to_coast_km', 'zone', 'zone_label'].
    """
    ocean_poly = get_open_ocean_polygon_3310(
        cfg, scale_m=scale_m, opening_radius_m=opening_radius_m
    )
    crs = cfg["project"]["crs_analysis"]
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

    rows = []
    for p in points:
        lon = float(p["longitude"])
        lat = float(p["latitude"])
        x, y = transformer.transform(lon, lat)
        dist_km = Point(x, y).distance(ocean_poly) / 1000.0
        zone = assign_distance_zone(dist_km)
        rows.append(
            {
                "id": str(p["id"]),
                "longitude": lon,
                "latitude": lat,
                "distance_to_coast_km": round(dist_km, 2),
                "zone": zone,
                "zone_label": ZONE_LABELS[zone],
            }
        )
    return pd.DataFrame(rows)


def compute_distance_for_3310_coords(
    coords_3310: List[Tuple[Any, float, float]],
    cfg: Dict[str, Any],
) -> pd.DataFrame:
    """Compute open-ocean shoreline distance (km) directly for EPSG:3310 (id, x, y) coordinates.

    Args:
        coords_3310 (List[Tuple[Any, float, float]]): List of (id, x_m, y_m) tuples in EPSG:3310.
        cfg (Dict[str, Any]): Pipeline configuration dictionary.

    Returns:
        pd.DataFrame: Columns ['id', 'distance_to_coast_km', 'zone', 'zone_label'].
    """
    ocean_poly = get_open_ocean_polygon_3310(cfg)
    rows = []
    for item_id, x, y in coords_3310:
        dist_km = Point(float(x), float(y)).distance(ocean_poly) / 1000.0
        zone = assign_distance_zone(dist_km)
        rows.append(
            {
                "id": item_id,
                "distance_to_coast_km": round(dist_km, 2),
                "zone": zone,
                "zone_label": ZONE_LABELS[zone],
            }
        )
    return pd.DataFrame(rows)


# ===== SECTION 3: Auditable Place Names via US Census TIGERweb Places =====
# Queries official Incorporated Places (Layer 4) and CDPs (Layer 5) so plot labels are never invented.

TIGERWEB_PLACES_SOURCE = (
    "US Census TIGERweb Places_CouSub_ConCity_SubMCD (Layers 4 Incorporated Places & 5 CDPs)"
)


def fetch_tigerweb_places(cfg: Dict[str, Any]) -> pd.DataFrame:
    """Fetch official Census Incorporated Places and CDPs intersecting the study area bbox.

    Args:
        cfg (Dict[str, Any]): Pipeline configuration dictionary.

    Returns:
        pd.DataFrame: Columns ['name', 'basename', 'place_type', 'longitude', 'latitude', 'x_3310', 'y_3310'].
    """
    bbox = cfg["study_area"]["bbox_wgs84"]
    envelope = f"{bbox['west'] - 0.05},{bbox['south'] - 0.05},{bbox['east'] + 0.05},{bbox['north'] + 0.05}"
    base_url = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer"

    records = []
    for layer_id, place_type in [(4, "Incorporated Place"), (5, "CDP")]:
        resp = requests.get(
            f"{base_url}/{layer_id}/query",
            params={
                "geometry": envelope,
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "NAME,BASENAME,CENTLAT,CENTLON",
                "returnGeometry": "false",
                "f": "json",
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        for feat in data.get("features", []):
            attrs = feat["attributes"]
            records.append(
                {
                    "name": attrs["NAME"],
                    "basename": attrs["BASENAME"],
                    "place_type": place_type,
                    "latitude": float(attrs["CENTLAT"]),
                    "longitude": float(attrs["CENTLON"]),
                }
            )

    places_df = pd.DataFrame(records).drop_duplicates(subset=["name"]).reset_index(drop=True)
    transformer = Transformer.from_crs("EPSG:4326", cfg["project"]["crs_analysis"], always_xy=True)
    xs, ys = transformer.transform(places_df["longitude"].values, places_df["latitude"].values)
    places_df["x_3310"] = xs
    places_df["y_3310"] = ys
    return places_df


def find_nearest_tiger_place(
    lon: float,
    lat: float,
    places_df: pd.DataFrame,
    crs: str = "EPSG:3310",
) -> Tuple[str, float]:
    """Find nearest US Census TIGERweb Place to a WGS84 coordinate in EPSG:3310.

    Args:
        lon (float): Longitude [deg].
        lat (float): Latitude [deg].
        places_df (pd.DataFrame): Output of fetch_tigerweb_places().
        crs (str): Projected CRS for Euclidean distance. Default 'EPSG:3310'.

    Returns:
        Tuple[str, float]: (place_name, distance_to_place_km).
    """
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    x, y = transformer.transform(lon, lat)
    dists_km = (
        ((places_df["x_3310"] - x) ** 2 + (places_df["y_3310"] - y) ** 2).apply(math.sqrt) / 1000.0
    )
    idx = dists_km.idxmin()
    return str(places_df.loc[idx, "name"]), round(float(dists_km.loc[idx]), 2)


# ===== SECTION 4: Landmark Sanity Check =====
# Verifies open-ocean shoreline distances on Castroville, Watsonville, Salinas, and Elkhorn Slough.

def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()

    wc_bands = ee.ImageCollection("ESA/WorldCover/v200").first().bandNames().getInfo()
    print(f"ESA/WorldCover/v200 bandNames: {wc_bands}")

    ocean_poly = get_open_ocean_polygon_3310(cfg)
    print(f"Open-ocean Monterey Bay polygon area (EPSG:3310): {ocean_poly.area / 1e6:.2f} km^2")

    landmarks = [
        {"id": "Castroville", "latitude": 36.765, "longitude": -121.758},
        {"id": "Watsonville", "latitude": 36.910, "longitude": -121.757},
        {"id": "Salinas", "latitude": 36.677, "longitude": -121.655},
        {"id": "Elkhorn_Slough_interior_check", "latitude": 36.815, "longitude": -121.755},
    ]

    df = sample_distance_to_coast_km(landmarks, cfg)
    print("\nOpen-ocean shoreline distance sanity check (WorldCover v200, 750 m opening, EPSG:3310):")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
