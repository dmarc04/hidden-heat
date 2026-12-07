"""DWR/Land IQ Statewide Crop Mapping field loader & filter."""

from pathlib import Path
from typing import Any, Dict

import geopandas as gpd
import numpy as np


def filter_dwr_fields(gdf: gpd.GeoDataFrame, field_definition: str = "main_crop_t20") -> gpd.GeoDataFrame:
    """Filter DWR strawberry polygons according to config field_definition.

    Args:
        gdf: DWR strawberry GeoDataFrame (containing MAIN_CROP and/or t20_sources).
        field_definition: 'main_crop_t20' (approved M1 v005) or 'any_col_t20' (sensitivity).
    """
    fd = str(field_definition).strip().lower()
    if fd == "main_crop_t20":
        out = gdf[gdf["MAIN_CROP"].fillna("").astype(str).str.strip().str.upper() == "T20"].copy().reset_index(drop=True)
    elif fd == "any_col_t20":
        out = gdf.copy().reset_index(drop=True)
    else:
        raise ValueError(f"Unsupported field_definition={field_definition!r}; expected 'main_crop_t20' or 'any_col_t20'.")
    out["field_id"] = np.arange(1, len(out) + 1, dtype=int)
    return out


def load_dwr_fields(geoparquet_path: Path, cfg: Dict[str, Any]) -> gpd.GeoDataFrame:
    """Load DWR strawberry GeoParquet in analysis CRS and apply field_definition."""
    crs = cfg["project"]["crs_analysis"]
    field_def = cfg.get("fields", {}).get("field_definition", "main_crop_t20")
    gdf = gpd.read_parquet(geoparquet_path).to_crs(crs)
    return filter_dwr_fields(gdf, field_definition=field_def)
