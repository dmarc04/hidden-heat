"""Shared shoreline distance and unified distance-band zone assignment.

Moved verbatim from src/common/zones.py.
"""

import math
from typing import Any, Dict, List, Optional, Tuple

import ee
import pandas as pd
import requests
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry

ZONE_BANDS_KM: Tuple[float, float] = (10.0, 20.0)

ZONE_LABELS: Dict[str, str] = {
    "coastal": "Coastal (<10 km)",
    "mid_valley": "Mid-Valley (10-20 km)",
    "inland": "Inland (>=20 km)",
}

ZONE_ORDER: List[str] = ["coastal", "mid_valley", "inland"]

_CACHED_OCEAN_POLY: Optional[BaseGeometry] = None

TIGERWEB_PLACES_SOURCE = (
    "US Census TIGERweb Places_CouSub_ConCity_SubMCD (Layers 4 Incorporated Places & 5 CDPs)"
)


def assign_distance_zone(distance_km: float) -> str:
    """Assign unified distance band from Euclidean distance to open-ocean shoreline."""
    low_km, high_km = ZONE_BANDS_KM
    if distance_km < low_km:
        return "coastal"
    if distance_km < high_km:
        return "mid_valley"
    return "inland"


def get_open_ocean_polygon_3310(
    cfg: Dict[str, Any],
    scale_m: int = 100,
    opening_radius_m: int = 750,
) -> BaseGeometry:
    """Extract the open-ocean Monterey Bay polygon in California Albers (EPSG:3310)."""
    global _CACHED_OCEAN_POLY
    if _CACHED_OCEAN_POLY is not None:
        return _CACHED_OCEAN_POLY

    crs = cfg["project"]["crs_analysis"]
    bbox = cfg["study_area"]["bbox_wgs84"]

    padded_region = ee.Geometry.BBox(
        bbox["west"] - 0.15,
        bbox["south"] - 0.08,
        bbox["east"] + 0.03,
        bbox["north"] + 0.08,
    )

    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    water_binary = wc.eq(80).unmask(1).clip(padded_region)

    open_ocean = (
        water_binary.focalMin(radius=opening_radius_m, kernelType="circle", units="meters")
        .focalMax(radius=opening_radius_m, kernelType="circle", units="meters")
        .gt(0)
        .selfMask()
        .byte()
    )

    ocean_fc = open_ocean.reduceToVectors(
        geometry=padded_region,
        crs=crs,
        scale=scale_m,
        geometryType="polygon",
        eightConnected=True,
        maxPixels=1e8,
        bestEffort=False,
    )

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
    """Compute exact Euclidean distance (km, EPSG:3310) from WGS84 points to open-ocean shoreline."""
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
    """Compute open-ocean shoreline distance (km) directly for EPSG:3310 (id, x, y) coordinates."""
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


def fetch_tigerweb_places(cfg: Dict[str, Any]) -> pd.DataFrame:
    """Fetch official Census Incorporated Places and CDPs intersecting the study area bbox."""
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
    """Find nearest US Census TIGERweb Place to a WGS84 coordinate in EPSG:3310."""
    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    x, y = transformer.transform(lon, lat)
    dists_km = (
        ((places_df["x_3310"] - x) ** 2 + (places_df["y_3310"] - y) ** 2).apply(math.sqrt) / 1000.0
    )
    idx = dists_km.idxmin()
    return str(places_df.loc[idx, "name"]), round(float(dists_km.loc[idx]), 2)
