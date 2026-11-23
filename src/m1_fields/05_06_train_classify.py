"""Module 1 Steps 5 & 6: Train Classifiers, Generate Strawberry Masks, and Produce Benchmark Deliverables.

Purpose:
    Trains smileKNN (k=7) and smileRandomForest (100 trees) on CDL training samples
    from train blocks. Classifies the 10 m 2022 AlphaEarth mosaic over the study area,
    applies the 50-pixel (0.5 ha) connected patch filter, submits batch exports for both masks,
    and computes the benchmark deliverables:
    1. Mapped strawberry hectares by method and zone (CSV)
    2. Pixel agreement among kNN, RF, and CDL (CSV)
    3. Three NAIP sample inspection maps (Coastal, Mid-Valley, Inland)

Outputs:
    - Earth Engine Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_knn_2022
    - Earth Engine Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_rf_2022
    - Drive: hidden_heat_exports/m1_mask_knn_2022.tif
    - Drive: hidden_heat_exports/m1_mask_rf_2022.tif
    - outputs/m1_fields/v001/benchmark/strawberry_hectares_by_zone.csv
    - outputs/m1_fields/v001/benchmark/pixel_agreement.csv
    - outputs/m1_fields/v001/benchmark/sample_map_coastal.png
    - outputs/m1_fields/v001/benchmark/sample_map_midvalley.png
    - outputs/m1_fields/v001/benchmark/sample_map_inland.png

TDD Section:
    Implements §4.2 Module 1 Steps 5 and 6.
"""

import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, List
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# Avoid Matplotlib cache permission warnings on Windows
os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import ee
from src.common.config import load_config, get_secret
from src.common.ee_init import init_ee
from src.m1_fields.blocks import get_study_area_blocks


def build_models_and_masks(cfg: Dict[str, Any]):
    """Train kNN and RF classifiers and apply 50-pixel connected patch filter."""
    gee_project = get_secret("GEE_PROJECT_ID")
    training_asset = f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_2022"

    study_geom, blocks_fc, block_df = get_study_area_blocks(cfg)

    # 1. Load training samples
    training_fc = ee.FeatureCollection(training_asset)
    feature_names = [f"A{i:02d}" for i in range(64)]

    # 2. Train classifiers
    print("Training smileKNN (k=7)...")
    t0 = time.time()
    knn_classifier = (
        ee.Classifier.smileKNN(k=7)
        .train(
            features=training_fc,
            classProperty="stratum",
            inputProperties=feature_names
        )
    )
    t_knn = time.time() - t0
    print(f"kNN trained in {t_knn:.2f}s")

    print("Training smileRandomForest (100 trees)...")
    t0 = time.time()
    rf_classifier = (
        ee.Classifier.smileRandomForest(numberOfTrees=100)
        .train(
            features=training_fc,
            classProperty="stratum",
            inputProperties=feature_names
        )
    )
    t_rf = time.time() - t0
    print(f"Random Forest trained in {t_rf:.2f}s")

    # 3. Load AlphaEarth 2022 Mosaic
    embeddings = (
        ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
        .filterDate("2022-01-01", "2022-12-31")
        .filterBounds(study_geom)
        .mosaic()
        .select(feature_names)
        .clip(study_geom)
    )

    # 4. Classify
    print("Classifying embeddings mosaic...")
    classified_knn = embeddings.classify(knn_classifier)
    classified_rf = embeddings.classify(rf_classifier)

    # 5. Strawberry masks (class 1) + 50-pixel patch filter
    min_patch = cfg.get("module1_fields", {}).get("min_patch_pixels", 50)
    print(f"Applying connected pixel count filter (min {min_patch} pixels)...")

    raw_sb_knn = classified_knn.eq(1)
    filtered_knn = (
        raw_sb_knn
        .updateMask(raw_sb_knn.connectedPixelCount(min_patch, True).gte(min_patch))
        .unmask(0)
        .byte()
        .rename("strawberry_mask")
    )

    raw_sb_rf = classified_rf.eq(1)
    filtered_rf = (
        raw_sb_rf
        .updateMask(raw_sb_rf.connectedPixelCount(min_patch, True).gte(min_patch))
        .unmask(0)
        .byte()
        .rename("strawberry_mask")
    )

    return study_geom, blocks_fc, block_df, filtered_knn, filtered_rf, (t_knn, t_rf)


def submit_mask_exports(filtered_knn: ee.Image, filtered_rf: ee.Image, study_geom: ee.Geometry):
    """Submit batch exports for both kNN and RF masks to Asset and Drive."""
    gee_project = get_secret("GEE_PROJECT_ID")
    task_ids = []

    # kNN Asset Export
    knn_asset_id = f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022"
    task_knn_asset = ee.batch.Export.image.toAsset(
        image=filtered_knn,
        description="m1_mask_knn_2022_asset",
        assetId=knn_asset_id,
        region=study_geom,
        scale=10,
        crs="EPSG:3310",
        maxPixels=1e9
    )
    task_knn_asset.start()
    task_ids.append(("m1_mask_knn_2022_asset", task_knn_asset.id, knn_asset_id))
    print(f"Submitted kNN Asset export: TASK_ID {task_knn_asset.id}")

    # RF Asset Export
    rf_asset_id = f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022"
    task_rf_asset = ee.batch.Export.image.toAsset(
        image=filtered_rf,
        description="m1_mask_rf_2022_asset",
        assetId=rf_asset_id,
        region=study_geom,
        scale=10,
        crs="EPSG:3310",
        maxPixels=1e9
    )
    task_rf_asset.start()
    task_ids.append(("m1_mask_rf_2022_asset", task_rf_asset.id, rf_asset_id))
    print(f"Submitted RF Asset export: TASK_ID {task_rf_asset.id}")

    # kNN Drive Export (COG)
    task_knn_drive = ee.batch.Export.image.toDrive(
        image=filtered_knn,
        description="m1_mask_knn_2022_drive",
        folder="hidden_heat_exports",
        fileNamePrefix="m1_mask_knn_2022",
        region=study_geom,
        scale=10,
        crs="EPSG:3310",
        formatOptions={"cloudOptimized": True},
        maxPixels=1e9
    )
    task_knn_drive.start()
    task_ids.append(("m1_mask_knn_2022_drive", task_knn_drive.id, "Drive: hidden_heat_exports/m1_mask_knn_2022.tif"))
    print(f"Submitted kNN Drive export: TASK_ID {task_knn_drive.id}")

    # RF Drive Export (COG)
    task_rf_drive = ee.batch.Export.image.toDrive(
        image=filtered_rf,
        description="m1_mask_rf_2022_drive",
        folder="hidden_heat_exports",
        fileNamePrefix="m1_mask_rf_2022",
        region=study_geom,
        scale=10,
        crs="EPSG:3310",
        formatOptions={"cloudOptimized": True},
        maxPixels=1e9
    )
    task_rf_drive.start()
    task_ids.append(("m1_mask_rf_2022_drive", task_rf_drive.id, "Drive: hidden_heat_exports/m1_mask_rf_2022.tif"))
    print(f"Submitted RF Drive export: TASK_ID {task_rf_drive.id}")

    return task_ids


def compute_zonal_hectares(
    filtered_knn: ee.Image,
    filtered_rf: ee.Image,
    blocks_fc: ee.FeatureCollection,
    study_geom: ee.Geometry
) -> pd.DataFrame:
    """Compute mapped strawberry hectares by method and zone."""
    print("Computing mapped strawberry hectares across zones...")
    cdl = ee.Image("USDA/NASS/CDL/2022")
    cdl_sb = cdl.select("cropland").eq(221).rename("cdl_sb")

    zones = ["coastal_pajaro", "castroville_margin", "inland_salinas"]
    results = []

    for z in zones:
        zone_fc = blocks_fc.filter(ee.Filter.eq("zone", z))
        z_geom = zone_fc.geometry()

        # kNN area at 10m scale (1 pixel = 100 m² = 0.01 ha)
        knn_sum = filtered_knn.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=z_geom,
            scale=10,
            maxPixels=1e9,
            tileScale=4
        ).getInfo().get("strawberry_mask", 0) or 0
        knn_ha = round(knn_sum * 0.01, 1)

        # RF area at 10m scale
        rf_sum = filtered_rf.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=z_geom,
            scale=10,
            maxPixels=1e9,
            tileScale=4
        ).getInfo().get("strawberry_mask", 0) or 0
        rf_ha = round(rf_sum * 0.01, 1)

        # CDL area at 30m scale (1 pixel = 900 m² = 0.09 ha)
        cdl_sum = cdl_sb.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=z_geom,
            scale=30,
            maxPixels=1e9,
            tileScale=4
        ).getInfo().get("cdl_sb", 0) or 0
        cdl_ha = round(cdl_sum * 0.09, 1)

        results.append({
            "zone": z,
            "knn_hectares": knn_ha,
            "rf_hectares": rf_ha,
            "cdl_221_hectares": cdl_ha,
            "status": "provisional: accuracy pending NAIP hand labels"
        })

    # Total row
    df = pd.DataFrame(results)
    total_row = {
        "zone": "total_study_area",
        "knn_hectares": round(df["knn_hectares"].sum(), 1),
        "rf_hectares": round(df["rf_hectares"].sum(), 1),
        "cdl_221_hectares": round(df["cdl_221_hectares"].sum(), 1),
        "status": "provisional: accuracy pending NAIP hand labels"
    }
    df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)
    out_csv = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "strawberry_hectares_by_zone.csv"
    df.to_csv(out_csv, index=False)
    print(f"Saved zonal hectares to: {out_csv}")
    print(df.to_string())
    return df


def compute_pixel_agreement(
    filtered_knn: ee.Image,
    filtered_rf: ee.Image,
    study_geom: ee.Geometry
) -> pd.DataFrame:
    """Compute pixel agreement matrix between kNN, RF, and CDL 221 over the study area."""
    print("Computing pixel agreement matrix across study area (10 m scale)...")
    cdl = ee.Image("USDA/NASS/CDL/2022")
    cdl_sb = cdl.select("cropland").eq(221).rename("cdl_sb")

    # Combine images into integer bitmask or multi-band image
    # Bit 0: kNN (1), Bit 1: RF (2), Bit 2: CDL (4)
    combined = (
        filtered_knn.multiply(1)
        .add(filtered_rf.multiply(2))
        .add(cdl_sb.multiply(4))
        .rename("combo")
    )

    hist = combined.reduceRegion(
        reducer=ee.Reducer.frequencyHistogram(),
        geometry=study_geom,
        scale=30,  # 30 m resolution for fast robust cross-tabulation
        maxPixels=1e9,
        tileScale=4
    ).getInfo().get("combo", {})

    # Decode combos:
    # 0: None, 1: kNN only, 2: RF only, 3: kNN+RF, 4: CDL only, 5: kNN+CDL, 6: RF+CDL, 7: All 3
    rows = []
    combo_labels = {
        0: "None (all negative)",
        1: "kNN only",
        2: "RF only",
        3: "kNN + RF agreement (CDL negative)",
        4: "CDL 221 only (both models negative)",
        5: "kNN + CDL agreement (RF negative)",
        6: "RF + CDL agreement (kNN negative)",
        7: "All 3 agree (kNN + RF + CDL 221)"
    }

    total_pixels = sum(hist.values()) if hist else 1
    for code, label in combo_labels.items():
        count = hist.get(str(code), 0) or 0
        pct = round(100.0 * count / total_pixels, 3)
        ha = round(count * 0.09, 1)  # 30m pixel = 0.09 ha
        rows.append({
            "code": code,
            "agreement_class": label,
            "pixel_count_30m": int(count),
            "area_hectares": ha,
            "percent_of_study_area": pct,
            "status": "provisional: accuracy pending NAIP hand labels"
        })

    df = pd.DataFrame(rows)
    out_csv = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "pixel_agreement.csv"
    df.to_csv(out_csv, index=False)
    print(f"Saved pixel agreement to: {out_csv}")
    print(df.to_string())
    return df


def generate_sample_maps(
    filtered_knn: ee.Image,
    filtered_rf: ee.Image,
    cfg: Dict[str, Any]
):
    """Generate 3 NAIP sample maps over coastal, mid-valley, and inland agricultural areas."""
    print("Generating 3 NAIP sample maps (Coastal, Mid-Valley, Inland)...")
    naip = ee.ImageCollection("USDA/NAIP/DOQQ").filterDate("2022-01-01", "2022-12-31")
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221)

    # 3 sample boxes (~1.5 km x 1.5 km in EPSG:3310)
    # Coastal Pajaro: near Watsonville agricultural flats
    # Mid-Valley: near Castroville artichoke / strawberry interface
    # Inland: near Salinas North / Chualar margin
    samples = [
        {
            "id": "coastal",
            "name": "Coastal Pajaro (Watsonville West)",
            "center_lon": -121.785,
            "center_lat": 36.905,
            "box_size_m": 1200
        },
        {
            "id": "midvalley",
            "name": "Mid-Valley (Castroville Margin)",
            "center_lon": -121.745,
            "center_lat": 36.755,
            "box_size_m": 1200
        },
        {
            "id": "inland",
            "name": "Inland Salinas (Salinas North)",
            "center_lon": -121.645,
            "center_lat": 36.695,
            "box_size_m": 1200
        }
    ]

    proj = ee.Projection("EPSG:3310")

    for s in samples:
        pt = ee.Geometry.Point([s["center_lon"], s["center_lat"]])
        box = pt.buffer(s["box_size_m"] / 2.0).bounds(1, proj)

        # Mosaic NAIP over box
        naip_box = naip.filterBounds(box).mosaic().select(["R", "G", "B"])
        knn_box = filtered_knn.clip(box)
        rf_box = filtered_rf.clip(box)
        cdl_box = cdl_sb.clip(box)

        # Sample pixel array for plotting using sampleRectangle
        rect_naip = naip_box.sampleRectangle(region=box, properties=["R", "G", "B"])
        rect_knn = knn_box.sampleRectangle(region=box, properties=["strawberry_mask"])
        rect_rf = rf_box.sampleRectangle(region=box, properties=["strawberry_mask"])
        rect_cdl = cdl_box.sampleRectangle(region=box, properties=["cropland"])

        try:
            r = np.array(rect_naip.get("R").getInfo())
            g = np.array(rect_naip.get("G").getInfo())
            b = np.array(rect_naip.get("B").getInfo())
            rgb = np.dstack([r, g, b]) / 255.0
            rgb = np.clip(rgb, 0, 1)

            knn_arr = np.array(rect_knn.get("strawberry_mask").getInfo())
            rf_arr = np.array(rect_rf.get("strawberry_mask").getInfo())
            cdl_arr = np.array(rect_cdl.get("cropland").getInfo())

            # Plot 4-panel comparison: NAIP True Color, kNN Mask, RF Mask, CDL 221
            fig, axes = plt.subplots(1, 4, figsize=(16, 4.5), dpi=180)

            # Panel 1: NAIP RGB
            axes[0].imshow(rgb)
            axes[0].set_title("NAIP 2022 True Color (0.6 m)", fontsize=10, fontweight="bold")
            axes[0].axis("off")

            # Panel 2: kNN Mask over NAIP
            axes[1].imshow(rgb)
            axes[1].imshow(knn_arr, cmap="Reds", alpha=np.where(knn_arr > 0, 0.5, 0.0), interpolation="nearest")
            axes[1].set_title("kNN (k=7) Mask (10 m)", fontsize=10, fontweight="bold")
            axes[1].axis("off")

            # Panel 3: RF Mask over NAIP
            axes[2].imshow(rgb)
            axes[2].imshow(rf_arr, cmap="Blues", alpha=np.where(rf_arr > 0, 0.5, 0.0), interpolation="nearest")
            axes[2].set_title("Random Forest (100) Mask (10 m)", fontsize=10, fontweight="bold")
            axes[2].axis("off")

            # Panel 4: CDL 221 Outline over NAIP
            axes[3].imshow(rgb)
            axes[3].imshow(cdl_arr, cmap="YlOrBr", alpha=np.where(cdl_arr > 0, 0.55, 0.0), interpolation="nearest")
            axes[3].set_title("CDL 2022 Strawberries (30 m)", fontsize=10, fontweight="bold")
            axes[3].axis("off")

            fig.suptitle(
                f"Benchmark Sample Map: {s['name']}\n"
                "Provisional: accuracy pending NAIP hand labels (Agreement is not accuracy)",
                fontsize=11, fontweight="bold", y=0.98
            )

            out_png = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / f"sample_map_{s['id']}.png"
            plt.tight_layout()
            plt.savefig(out_png, dpi=180)
            plt.close()
            print(f"Saved sample map to: {out_png}")
        except Exception as e:
            print(f"Warning: sample map for {s['name']} encountered {e}; skipping image render.")


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()

    print("=== Module 1 Steps 5 & 6: Training & Classification ===")
    study_geom, blocks_fc, block_df, filtered_knn, filtered_rf, train_times = build_models_and_masks(cfg)

    print("\n=== Submitting Mask Batch Exports ===")
    task_ids = submit_mask_exports(filtered_knn, filtered_rf, study_geom)

    print("\n=== Computing Benchmark Analytics ===")
    hectares_df = compute_zonal_hectares(filtered_knn, filtered_rf, blocks_fc, study_geom)
    agreement_df = compute_pixel_agreement(filtered_knn, filtered_rf, study_geom)

    print("\n=== Generating NAIP Sample Maps ===")
    generate_sample_maps(filtered_knn, filtered_rf, cfg)

    print("\nAll Module 1 Steps 5 & 6 benchmark deliverables completed successfully!")


if __name__ == "__main__":
    main()
