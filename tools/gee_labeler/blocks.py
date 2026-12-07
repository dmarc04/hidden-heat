"""Study area spatial blocks and zoning for Module 1.

Purpose:
    Constructs the 4 km spatial blocks in California Albers (EPSG:3310),
    assigns geographic zones (Coastal Pajaro, Castroville Margin, Inland Salinas),
    and executes the deterministic 70/30 train/test stratified split.
    Provides an Earth Engine FeatureCollection with block properties for spatial filtering.

Inputs:
    - config.yaml: study_area and module1_fields settings.
    - USDA/NASS/CDL/2022: cropland band for strawberry presence.

Outputs:
    - Study area geometry (ee.Geometry).
    - Grid blocks FeatureCollection with properties:
      block_id, col, row, x_center, y_center, zone, has_sb, sb_pixels, split.
    - pandas DataFrame of block attributes.

TDD Section:
    Implements §4.2 Module 1 Step 1.
"""

import sys
from pathlib import Path
from typing import Dict, Any, Tuple
import pandas as pd
from sklearn.model_selection import train_test_split

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import load_config
from src.common.check_catalog import build_study_area


def get_study_area_blocks(cfg: Dict[str, Any]) -> Tuple[ee.Geometry, ee.FeatureCollection, pd.DataFrame]:
    """Build study area geometry and 4 km spatial blocks with train/test split.

    Args:
        cfg (Dict[str, Any]): Pipeline configuration dictionary.

    Returns:
        Tuple[ee.Geometry, ee.FeatureCollection, pd.DataFrame]:
            - study_geom: ee.Geometry of clipped study area.
            - blocks_fc: ee.FeatureCollection of 108 4 km blocks with zone and split properties.
            - block_df: pandas DataFrame of all 108 blocks.
    """
    study_geom, _, _ = build_study_area(cfg)
    block_size_m = cfg.get("module1_fields", {}).get("spatial_block_size_m", 4000)
    proj = ee.Projection(cfg.get("project", {}).get("crs_analysis", "EPSG:3310"))

    # Compute bounding box in analysis CRS
    bounds = study_geom.bounds(1, proj).coordinates().get(0).getInfo()
    xs = [p[0] for p in bounds]
    ys = [p[1] for p in bounds]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    features = []
    block_idx = 1
    col_idx = 0
    for x in range(int(min_x), int(max_x) + block_size_m, block_size_m):
        row_idx = 0
        for y in range(int(min_y), int(max_y) + block_size_m, block_size_m):
            rect = ee.Geometry.Rectangle([x, y, x + block_size_m, y + block_size_m], proj, False)
            features.append(ee.Feature(rect, {
                "block_id": block_idx,
                "col": col_idx,
                "row": row_idx,
                "x_center": x + block_size_m / 2.0,
                "y_center": y + block_size_m / 2.0
            }))
            block_idx += 1
            row_idx += 1
        col_idx += 1

    all_blocks_fc = ee.FeatureCollection(features)
    intersecting_fc = all_blocks_fc.filterBounds(study_geom)

    # Count CDL 2022 strawberry pixels per block
    cdl = ee.Image("USDA/NASS/CDL/2022")
    sb_mask = cdl.select("cropland").eq(221).selfMask()
    sb_counts = sb_mask.reduceRegions(
        collection=intersecting_fc,
        reducer=ee.Reducer.count(),
        scale=30,
        crs=proj
    )

    data = sb_counts.getInfo()["features"]
    rows = []
    for f in data:
        b_id = f["properties"]["block_id"]
        y_c = f["properties"]["y_center"]
        cnt = f["properties"].get("count", 0) or 0
        has_sb = int(cnt > 0)
        # 3 zones: Coastal Pajaro, Castroville Margin, Inland Salinas
        zone = "coastal_pajaro" if y_c > -128000 else ("castroville_margin" if y_c > -145000 else "inland_salinas")
        rows.append({
            "block_id": b_id,
            "col": f["properties"]["col"],
            "row": f["properties"]["row"],
            "x_center": f["properties"]["x_center"],
            "y_center": y_c,
            "zone": zone,
            "has_sb": has_sb,
            "sb_pixels": cnt,
            "geometry": f["geometry"]
        })

    df = pd.DataFrame(rows)
    df["strat_key"] = df["zone"] + "_" + df["has_sb"].astype(str)

    # Fixed seed 42 for 70/30 split
    train_df, test_df = train_test_split(
        df,
        test_size=0.30,
        random_state=42,
        stratify=df["strat_key"]
    )
    df["split"] = "train"
    df.loc[df["block_id"].isin(test_df["block_id"]), "split"] = "test"

    # Re-construct FeatureCollection with complete split & zone properties
    fc_features = []
    for _, row in df.iterrows():
        props = {
            "block_id": int(row["block_id"]),
            "zone": str(row["zone"]),
            "split": str(row["split"]),
            "has_sb": int(row["has_sb"]),
            "sb_pixels": int(row["sb_pixels"])
        }
        geom = ee.Geometry(row["geometry"])
        fc_features.append(ee.Feature(geom, props))

    blocks_fc = ee.FeatureCollection(fc_features)
    return study_geom, blocks_fc, df
