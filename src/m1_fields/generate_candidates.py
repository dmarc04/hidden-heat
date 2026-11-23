"""Candidate point generation for NAIP 2022 hand labeling.

Purpose:
    Generates 260 stratified candidate points from CDL 2022 across the Pajaro and northern
    Salinas Valleys. Splits the study area into 4 km blocks (70% train / 30% test),
    allocating ~75% of strawberry candidates to test blocks (targeting >= 50 strawberry test labels).
    Exports blind coordinates to an Earth Engine asset and saves strata locally.

Inputs:
    - config.yaml: study_area and CDL configurations.
    - USDA/NASS/CDL/2022: cropland and confidence bands.

Outputs:
    - Earth Engine Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_candidates_2022
      (Properties strictly blind: point_id, block_id, lon, lat).
    - Local CSV: outputs/m1_fields/v001/candidate_strata.csv
      (Properties: point_id, block_id, split, stratum, cdl_confidence, lon, lat).

How to run:
    python src/m1_fields/generate_candidates.py

TDD Section:
    Implements §4.2 Module 1 Step 0 (Labeling Helper candidate generation).
"""

import sys
import math
from pathlib import Path
from typing import Dict, Any, List, Tuple
import pandas as pd
from pyproj import Transformer
from sklearn.model_selection import train_test_split

# Ensure project root is on sys.path
_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import load_config, get_secret
from src.common.ee_init import init_ee
from src.common.check_catalog import build_study_area


# ===== SECTION 1: Spatial Grid Construction & 70/30 Split =====
# Generates 4 km spatial blocks in California Albers (EPSG:3310) and stratifies by zone and CDL presence.

def generate_spatial_blocks(
    geom: ee.Geometry,
    block_size_m: int = 4000
) -> Tuple[ee.FeatureCollection, pd.DataFrame, Dict[str, Any]]:
    """Generate 4 km blocks over the study area and classify into train/test splits.

    Args:
        geom (ee.Geometry): Study area boundary.
        block_size_m (int): Grid block dimension in meters (default 4000).

    Returns:
        Tuple[ee.FeatureCollection, pd.DataFrame, Dict[str, Any]]:
            - FeatureCollection of intersecting grid blocks.
            - DataFrame with block metadata, zone, strawberry presence, and split.
            - Grid configuration dictionary with min_x, min_y, step, and (col, row)->block_id mapping.
    """
    proj = ee.Projection("EPSG:3310")
    bounds = geom.bounds(1, proj).coordinates().get(0).getInfo()
    xs = [p[0] for p in bounds]
    ys = [p[1] for p in bounds]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    features = []
    block_idx = 1
    col_row_to_id: Dict[Tuple[int, int], int] = {}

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
            col_row_to_id[(col_idx, row_idx)] = block_idx
            block_idx += 1
            row_idx += 1
        col_idx += 1

    all_blocks_fc = ee.FeatureCollection(features)
    intersecting_fc = all_blocks_fc.filterBounds(geom)

    # Count CDL strawberry pixels per block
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
        # Zone assignment: Coastal Pajaro (north), Castroville Margin (middle), Inland Salinas (south)
        zone = "coastal_pajaro" if y_c > -128000 else ("castroville_margin" if y_c > -145000 else "inland_salinas")
        rows.append({
            "block_id": b_id,
            "col": f["properties"]["col"],
            "row": f["properties"]["row"],
            "zone": zone,
            "has_sb": has_sb,
            "sb_pixels": cnt
        })

    df = pd.DataFrame(rows)
    df["strat_key"] = df["zone"] + "_" + df["has_sb"].astype(str)

    # 70/30 Stratified Split (Seed 42)
    train_df, test_df = train_test_split(
        df,
        test_size=0.30,
        random_state=42,
        stratify=df["strat_key"]
    )
    df["split"] = "train"
    df.loc[df["block_id"].isin(test_df["block_id"]), "split"] = "test"

    grid_info = {
        "min_x": min_x,
        "min_y": min_y,
        "step": block_size_m,
        "mapping": col_row_to_id
    }

    return intersecting_fc, df, grid_info


# ===== SECTION 2: Stratified Candidate Point Sampling =====
# Samples candidate points from CDL 2022: Strawberry (conf >= 50), Other Crop, Non-Crop.

def sample_candidates(
    geom: ee.Geometry,
    blocks_fc: ee.FeatureCollection,
    block_df: pd.DataFrame,
    grid_info: Dict[str, Any],
    seed: int = 42
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Sample candidate points from CDL 2022 stratified across Train and Test blocks.

    Args:
        geom (ee.Geometry): Study area geometry.
        blocks_fc (ee.FeatureCollection): Grid blocks FeatureCollection.
        block_df (pd.DataFrame): Block partition DataFrame.
        grid_info (Dict[str, Any]): Grid mathematical metadata.
        seed (int): Fixed random seed.

    Returns:
        Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
            - Blind candidate feature dictionaries for Earth Engine asset export.
            - Local metadata dictionaries including stratum and split for candidate_strata.csv.
    """
    cdl = ee.Image("USDA/NASS/CDL/2022")
    crop = cdl.select("cropland")
    conf = cdl.select("confidence")

    # Define Strata: 1 = Strawberry (conf >= 50), 2 = Other Crop, 3 = Non-Crop
    is_sb = crop.eq(221).And(conf.gte(50))
    is_noncrop = (
        crop.gte(81).And(crop.lte(88))  # Urban / Developed
        .Or(crop.gte(63).And(crop.lte(65)))  # Forest / Shrub / Barren
        .Or(crop.gte(111).And(crop.lte(195)))  # Water / Wetlands / Herbaceous
    )
    is_othercrop = crop.gt(0).And(is_sb.Not()).And(is_noncrop.Not())

    strata_img = (
        ee.Image(0)
        .where(is_noncrop, 3)
        .where(is_othercrop, 2)
        .where(is_sb, 1)
        .selfMask()
        .rename("stratum")
    )

    combined_img = strata_img.addBands(conf.rename("confidence"))

    # Separate Test and Train block geometries
    test_block_ids = block_df[block_df["split"] == "test"]["block_id"].tolist()
    train_block_ids = block_df[block_df["split"] == "train"]["block_id"].tolist()

    test_fc = blocks_fc.filter(ee.Filter.inList("block_id", test_block_ids))
    train_fc = blocks_fc.filter(ee.Filter.inList("block_id", train_block_ids))

    test_geom = test_fc.geometry()
    train_geom = train_fc.geometry()

    # Sampling allocation: Test: 75 SB, 70 Other, 45 Non-Crop; Train: 25 SB, 30 Other, 15 Non-Crop
    test_samples = combined_img.stratifiedSample(
        numPoints=0,
        classBand="stratum",
        region=test_geom,
        scale=30,
        seed=seed,
        classValues=[1, 2, 3],
        classPoints=[75, 70, 45],
        geometries=True
    )

    train_samples = combined_img.stratifiedSample(
        numPoints=0,
        classBand="stratum",
        region=train_geom,
        scale=30,
        seed=seed + 1,
        classValues=[1, 2, 3],
        classPoints=[25, 30, 15],
        geometries=True
    )

    test_list = test_samples.getInfo()["features"]
    train_list = train_samples.getInfo()["features"]

    blind_records = []
    strata_records = []
    point_id = 1

    # Fast client-side coordinate transformation: EPSG:4326 -> EPSG:3310
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3310", always_xy=True)
    min_x = grid_info["min_x"]
    min_y = grid_info["min_y"]
    step = grid_info["step"]
    col_row_map = grid_info["mapping"]

    def process_samples(sample_list: List[Dict[str, Any]], split_name: str) -> None:
        nonlocal point_id
        for s in sample_list:
            coords = s["geometry"]["coordinates"]
            lon, lat = coords[0], coords[1]
            stratum = s["properties"]["stratum"]
            confidence = s["properties"]["confidence"]

            # Mathematical block_id lookup in 0.001 ms (no EE API calls inside loop)
            x_m, y_m = transformer.transform(lon, lat)
            col = int((x_m - min_x) // step)
            row = int((y_m - min_y) // step)
            b_id = col_row_map.get((col, row), -1)

            blind_records.append({
                "point_id": point_id,
                "block_id": b_id,
                "lon": round(lon, 6),
                "lat": round(lat, 6)
            })

            strata_records.append({
                "point_id": point_id,
                "block_id": b_id,
                "split": split_name,
                "stratum": stratum,
                "stratum_name": "strawberry" if stratum == 1 else ("other_crop" if stratum == 2 else "non_crop"),
                "cdl_confidence": confidence,
                "lon": round(lon, 6),
                "lat": round(lat, 6)
            })
            point_id += 1

    print(f"Assigning blocks to {len(test_list)} test candidate points...")
    process_samples(test_list, "test")
    print(f"Assigning blocks to {len(train_list)} train candidate points...")
    process_samples(train_list, "train")

    return blind_records, strata_records


# ===== SECTION 3: Orchestration & Export Handler =====
# Coordinates block splitting, candidate sampling, local CSV writing, and Earth Engine asset export.

def main() -> None:
    """Run candidate point generation workflow."""
    init_ee()
    cfg = load_config()
    project_id = get_secret("GEE_PROJECT_ID", required=True)

    print("\n=== Module 1 Step 0: Candidate Point Generation ===")
    geom, county_count, area_km2 = build_study_area(cfg)
    print(f"Study Area: {cfg['study_area']['name']} ({area_km2} km², {county_count} counties)")

    # 1. Blocks & 70/30 Split
    print("\n[1/3] Generating 4 km spatial blocks and 70/30 stratified split...")
    blocks_fc, block_df, grid_info = generate_spatial_blocks(geom, block_size_m=4000)

    train_blocks = block_df[block_df["split"] == "train"]
    test_blocks = block_df[block_df["split"] == "test"]

    print(f"Total 4 km blocks: {len(block_df)}")
    print(f"Train blocks: {len(train_blocks)} (with SB: {train_blocks['has_sb'].sum()}, SB pixels: {train_blocks['sb_pixels'].sum()})")
    print(f"Test blocks: {len(test_blocks)} (with SB: {test_blocks['has_sb'].sum()}, SB pixels: {test_blocks['sb_pixels'].sum()})")

    # 2. Candidate Sampling
    print("\n[2/3] Sampling 260 stratified candidate points from CDL 2022 (seed=42)...")
    blind_records, strata_records = sample_candidates(geom, blocks_fc, block_df, grid_info, seed=42)

    strata_df = pd.DataFrame(strata_records)
    print("\nCandidate Point Distribution by Split and Stratum:")
    print(pd.crosstab(strata_df["split"], strata_df["stratum_name"], margins=True))

    # 3. Local CSV Output
    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v001"
    out_dir.mkdir(parents=True, exist_ok=True)
    strata_csv_path = out_dir / "candidate_strata.csv"
    strata_df.to_csv(strata_csv_path, index=False)
    print(f"\n[3/3] Saved secret candidate strata to: {strata_csv_path}")

    # 4. Earth Engine Asset Export (Strictly Blind Properties)
    asset_id = f"projects/{project_id}/assets/hidden_heat/m1_candidates_2022"
    print(f"\nSubmitting Earth Engine Asset Export to: {asset_id}")

    ee_features = [
        ee.Feature(
            ee.Geometry.Point([r["lon"], r["lat"]]),
            {
                "point_id": r["point_id"],
                "block_id": r["block_id"],
                "lon": r["lon"],
                "lat": r["lat"]
            }
        )
        for r in blind_records
    ]
    candidate_fc = ee.FeatureCollection(ee_features)

    task = ee.batch.Export.table.toAsset(
        collection=candidate_fc,
        description="m1_candidates_2022_export",
        assetId=asset_id
    )
    task.start()
    status = task.status()
    print(f"Submitted Candidate Asset Task: ID={status.get('id')}, State={status.get('state')}")
    print(f"Asset path: {asset_id}")


if __name__ == "__main__":
    main()
