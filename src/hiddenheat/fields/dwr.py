"""DWR/Land IQ Statewide Crop Mapping field fetcher, county clipper, and filter."""

from pathlib import Path
from typing import Any, Dict, Optional

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from shapely.geometry import shape


def filter_dwr_fields(gdf: gpd.GeoDataFrame, field_definition: str = "main_crop_t20") -> gpd.GeoDataFrame:
    """Filter DWR strawberry polygons according to config field_definition.

    Args:
        gdf: DWR strawberry GeoDataFrame (containing MAIN_CROP and/or crop columns).
        field_definition: 'main_crop_t20' (approved M1 v005) or 'any_col_t20' (sensitivity).
    """
    fd = str(field_definition).strip().lower()
    if fd == "main_crop_t20":
        out = (
            gdf[gdf["MAIN_CROP"].fillna("").astype(str).str.strip().str.upper() == "T20"]
            .copy()
            .reset_index(drop=True)
        )
    elif fd == "any_col_t20":
        crop_cols = [c for c in ["MAIN_CROP", "CROPTYP1", "CROPTYP2", "CROPTYP3", "CROPTYP4", "SEN_CROP", "EMRG_CROP"] if c in gdf.columns]
        mask = pd.Series(False, index=gdf.index)
        for col in crop_cols:
            mask |= gdf[col].fillna("").astype(str).str.strip().str.upper() == "T20"
        out = gdf[mask].copy().reset_index(drop=True)
    else:
        raise ValueError(
            f"Unsupported field_definition={field_definition!r}; expected 'main_crop_t20' or 'any_col_t20'."
        )
    out["field_id"] = np.arange(1, len(out) + 1, dtype=int)
    return out


def load_dwr_fields(geoparquet_path: Path, cfg: Dict[str, Any]) -> gpd.GeoDataFrame:
    """Load DWR strawberry GeoParquet in analysis CRS and apply field_definition."""
    crs = cfg["project"]["crs_analysis"]
    field_def = cfg.get("fields", {}).get("field_definition", "main_crop_t20")
    gdf = gpd.read_parquet(geoparquet_path).to_crs(crs)
    return filter_dwr_fields(gdf, field_definition=field_def)


def get_dwr_rest_url(year: int, cfg: Dict[str, Any]) -> str:
    """Resolve the official CA DWR Final Crop Mapping ArcGIS MapServer URL for `year`."""
    urls = cfg.get("fields", {}).get("dwr_rest_urls", {})
    url = urls.get(int(year)) or urls.get(str(year))
    if not url:
        wired = sorted(int(k) for k in urls.keys())
        raise ValueError(
            f"Year {year} is not wired in config['fields']['dwr_rest_urls'] (wired and tested: {wired}). "
            "DWR MAIN_CROP also exists for 2019–2021 — add the year's REST URL to config "
            "fields.dwr_rest_urls (and time.years_supported) to enable (untested)."
        )
    return str(url)


def fetch_dwr_fields(
    year: int,
    cfg: Dict[str, Any],
    study_geom_ee: Any = None,
    clip_poly_3310: Any = None,
    chunk_size: int = 500,
    out_geoparquet: Optional[Path] = None,
) -> gpd.GeoDataFrame:
    """Fetch CA DWR/Land IQ Final strawberry fields for `year` via ArcGIS REST and clip to study area.

    Queries strictly within study_area.bbox_wgs84 (no statewide download), projects to
    crs_analysis (EPSG:3310), repairs invalid polygons via make_valid(), clips to the
    Santa Cruz + Monterey county-clipped study_geom, computes area_ha, and applies
    config['fields']['field_definition'] (default: MAIN_CROP == 'T20').
    """
    crs = cfg["project"]["crs_analysis"]
    field_def = str(cfg.get("fields", {}).get("field_definition", "main_crop_t20")).strip().lower()
    subclass = str(cfg.get("fields", {}).get("strawberry_subclass", "T20")).strip().upper()
    rest_url = get_dwr_rest_url(year, cfg)
    bbox = cfg["study_area"]["bbox_wgs84"]
    env_str = f"{bbox['west']},{bbox['south']},{bbox['east']},{bbox['north']}"

    # Query filter: restrict server-side to MAIN_CROP = 'T20' when using approved main_crop_t20
    where_clause = f"MAIN_CROP = '{subclass}'" if field_def == "main_crop_t20" else "1=1"

    id_resp = requests.get(
        f"{rest_url}/query",
        params={
            "where": where_clause,
            "geometry": env_str,
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "returnIdsOnly": "true",
            "f": "json",
        },
        timeout=30,
    )
    id_resp.raise_for_status()
    id_json = id_resp.json()
    if "error" in id_json:
        raise RuntimeError(f"DWR {year} REST query error: {id_json['error']}")
    oids = sorted(id_json.get("objectIds") or [])
    if not oids:
        raise RuntimeError(f"Zero DWR {year} polygons returned for bbox with where={where_clause!r}")

    # Inspect layer schema so we request only columns present in this year's schema
    meta_resp = requests.get(rest_url, params={"f": "json"}, timeout=20)
    meta_resp.raise_for_status()
    avail_fields = {f["name"] for f in meta_resp.json().get("fields", [])}
    desired_fields = [
        "OBJECTID", "DataStatus", "UniqueID", "SYMB_CLASS", "MULTIUSE",
        "CLASS1", "SUBCLASS1", "CLASS2", "SUBCLASS2", "CLASS3", "SUBCLASS3", "CLASS4", "SUBCLASS4",
        "MAIN_CROP", "MAIN_CROP_DATE", "CROPTYP1", "ADOY1", "CROPTYP2", "ADOY2",
        "CROPTYP3", "ADOY3", "CROPTYP4", "ADOY4",
        "SEN_CROP", "ADOY_SEN", "EMRG_CROP", "ADOY_EMRG", "COUNTY", "ACRES", "LIQ_REPORT",
    ]
    out_fields = ",".join(f for f in desired_fields if f in avail_fields)

    all_features = []
    for start in range(0, len(oids), chunk_size):
        chunk = oids[start : start + chunk_size]
        resp = requests.post(
            f"{rest_url}/query",
            data={
                "objectIds": ",".join(str(x) for x in chunk),
                "outFields": out_fields,
                "returnGeometry": "true",
                "outSR": 4326,
                "f": "geojson",
            },
            timeout=60,
        )
        resp.raise_for_status()
        gj = resp.json()
        if "error" in gj:
            raise RuntimeError(f"DWR {year} feature chunk error: {gj['error']}")
        all_features.extend(gj.get("features", []))

    assert len(all_features) == len(oids), f"Fetched {len(all_features)} != {len(oids)} OBJECTIDs!"
    gdf = gpd.GeoDataFrame.from_features(all_features, crs="EPSG:4326").to_crs(crs)
    gdf["geometry"] = gdf["geometry"].make_valid()

    # Build county-clipped study geometry in EPSG:3310
    if clip_poly_3310 is None:
        assert study_geom_ee is not None, "Either study_geom_ee or clip_poly_3310 must be supplied."
        clip_poly_3310 = gpd.GeoSeries([shape(study_geom_ee.getInfo())], crs="EPSG:4326").to_crs(crs).iloc[0].buffer(0)

    clipped = gpd.clip(gdf, clip_poly_3310)
    clipped = clipped[~clipped.geometry.is_empty].copy().reset_index(drop=True)
    clipped["area_ha"] = clipped.geometry.area / 1e4
    sb_gdf = filter_dwr_fields(clipped, field_definition=field_def)

    if out_geoparquet is not None:
        out_geoparquet.parent.mkdir(parents=True, exist_ok=True)
        sb_gdf.to_parquet(out_geoparquet, index=False)

    return sb_gdf
