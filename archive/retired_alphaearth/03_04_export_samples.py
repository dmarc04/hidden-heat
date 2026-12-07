"""Module 1 Steps 3 & 4: Training sample assembly and batch asset export.

Purpose:
    Extracts 10 m AlphaEarth 2022 embeddings (bands A00..A63) for CDL 2022 pseudo-labels
    strictly within the 75 spatial train blocks.
    Samples 3,000 points per class (Strawberry, Other Crop, Non-Crop; seed=42)
    and submits a batch table export to an Earth Engine asset.

Inputs:
    - config.yaml: study_area, module1_fields settings.
    - GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL: 2022 mosaic (A00..A63).
    - USDA/NASS/CDL/2022: cropland, confidence.

Outputs:
    - Earth Engine Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_train_samples_2022
      (Properties: A00..A63, stratum, block_id).

TDD Section:
    Implements §4.2 Module 1 Steps 3 and 4.
"""

import sys
import time
from pathlib import Path

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import load_config, get_secret
from src.common.ee_init import init_ee
from src.m1_fields.blocks import get_study_area_blocks


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")
    target_asset = f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_2022"

    print("Checking if training sample asset already exists...")
    try:
        asset_info = ee.data.getAsset(target_asset)
        print(f"Asset already exists: {target_asset}")
        return
    except Exception:
        print(f"Asset {target_asset} does not exist yet. Proceeding with export.")

    print("Loading study area blocks and filtering train blocks...")
    study_geom, blocks_fc, block_df = get_study_area_blocks(cfg)
    train_blocks = blocks_fc.filter(ee.Filter.eq("split", "train"))
    train_geom = train_blocks.geometry()

    print("Preparing 2022 AlphaEarth 64-band embedding mosaic...")
    band_names = [f"A{i:02d}" for i in range(64)]
    embeddings = (
        ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
        .filterDate("2022-01-01", "2022-12-31")
        .filterBounds(study_geom)
        .mosaic()
        .select(band_names)
    )

    print("Preparing CDL 2022 training strata in train blocks...")
    cdl = ee.Image("USDA/NASS/CDL/2022")
    crop = cdl.select("cropland")
    conf = cdl.select("confidence")

    # Strawberry: CDL 221 with confidence >= 50 (empirically confirmed upper bound in study area is 68)
    is_sb = crop.eq(221).And(conf.gte(50))

    # Non-crop: urban, forest/shrub/barren, water/wetland with confidence >= 50
    is_noncrop = (
        crop.gte(81).And(crop.lte(88))
        .Or(crop.gte(63).And(crop.lte(65)))
        .Or(crop.gte(111).And(crop.lte(195)))
    ).And(conf.gte(50))

    # Other crop: agricultural cropland, excluding strawberries and non-crop, with confidence >= 50
    is_othercrop = crop.gt(0).And(crop.neq(221)).And(crop.lt(60)).And(conf.gte(50))

    strata = (
        ee.Image(0)
        .where(is_noncrop, 3)
        .where(is_othercrop, 2)
        .where(is_sb, 1)
        .selfMask()
        .rename("stratum")
    )

    # Rasterize block_id
    block_id_img = train_blocks.reduceToImage(
        properties=["block_id"],
        reducer=ee.Reducer.first()
    ).rename("block_id")

    combined = embeddings.addBands(strata).addBands(block_id_img)

    print("Extracting 3,000 samples per class across train blocks (scale=10m, seed=42)...")
    samples = combined.stratifiedSample(
        numPoints=0,
        classBand="stratum",
        region=train_geom,
        scale=10,
        seed=42,
        classValues=[1, 2, 3],
        classPoints=[3000, 3000, 3000],
        geometries=True,
        tileScale=4
    )

    task_desc = "m1_train_samples_2022_export"
    print(f"Submitting batch table export task to: {target_asset}")
    task = ee.batch.Export.table.toAsset(
        collection=samples,
        description=task_desc,
        assetId=target_asset
    )
    task.start()
    task_id = task.id
    print(f"TASK_ID: {task_id}")

    # Monitor up to 15 minutes (per rule 4)
    start_time = time.time()
    max_wait_sec = 15 * 60
    print(f"Monitoring task {task_id} (up to 15 minutes)...")

    while True:
        elapsed = time.time() - start_time
        status = ee.data.getOperation(f"projects/{gee_project}/operations/{task_id}")
        done = status.get("done", False)
        metadata = status.get("metadata", {})
        state = metadata.get("state", "RUNNING")

        print(f"[{elapsed:.0f}s] State: {state}")
        if done:
            if "error" in status:
                raise RuntimeError(f"EE Task {task_id} failed: {status['error']}")
            print(f"Task completed successfully in {elapsed:.1f}s!")
            break

        if elapsed > max_wait_sec:
            print(f"Task {task_id} exceeded 15 minute wait threshold. State: {state}. Continuing asynchronously.")
            break

        time.sleep(20)


if __name__ == "__main__":
    main()
