"""Module 1 Step 8d: Export Best-F1 10 m Mask, Patch-Filtered F1 Check, Area Table, NAIP Chips & Maps.

Purpose:
    1. Reads frozen_model_config.json and exports ONLY the winning best-F1 model as a full
       10 m binary strawberry mask (50-pixel connected patch filter, WorldCover permanent water
       masked out, clipped strictly to the 94 land blocks inside study_geom, MODE pyramiding):
       - EE Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_best_2022
       - Drive COG: hidden_heat_exports/m1_mask_best_2022.tif
    2. Samples the final exported patch-filtered mask at the 183 valid test-block hand labels
       and reports patch-filtered test F1 (stratum-weighted & unweighted, 95% CIs) alongside
       the pixel-level test F1.
    3. Reports winning mask hectares by unified shoreline distance band (Coastal / Mid-Valley /
       Inland, 94 land blocks, water excluded) and Santa Cruz County subset next to CDL 221,
       Santa Cruz County's ~2,500 ac (~1,012 ha) 2022 Crop Report, and the Olofsson (2014)
       area-adjusted strawberry estimate with 95% CI. Confirms 0.00 ha over WorldCover water.
    4. Generates 3 NAIP 2022 inspection chips centred on Both / Model-only / CDL-only patches.
    5. Renders two EPSG:3310 study-area agreement PNG maps with calibrated 10 km scale bars
       (94 land blocks, WorldCover water excluded, 'Neither' in light grey):
       - 6-colour overnight agreement map (Model+CDL / RF+kNN no CDL / RF-only / kNN-only / CDL-only / Neither)
       - 4-class winner vs CDL map (Both / Model-only / CDL-only / Neither)

Inputs:
    - config.yaml, outputs/m1_fields/v003/frozen_model_config.json,
      outputs/m1_fields/v003/area_adjusted_estimate.json,
      outputs/m1_fields/v003/hand_labels_with_features.parquet,
      outputs/m1_fields/v003/stratum_areas_Ah.csv,
      outputs/m1_fields/v003/test_accuracy_comparison.csv,
      outputs/m1_fields/v001/candidate_strata.csv (ONLY point_id, stratum for aggregate weights).

Outputs (outputs/m1_fields/v003/):
    - EE Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_best_2022
    - Drive COG: hidden_heat_exports/m1_mask_best_2022.tif
    - outputs/m1_fields/v003/test_accuracy_comparison.csv (updated with patch-filtered row)
    - outputs/m1_fields/v003/best_model_area_by_band_and_county.csv
    - outputs/m1_fields/v003/naip_chip_both.png
    - outputs/m1_fields/v003/naip_chip_model_only.png
    - outputs/m1_fields/v003/naip_chip_cdl_only.png
    - outputs/m1_fields/v003/study_area_overnight_6class_map.png
    - outputs/m1_fields/v003/study_area_winner_vs_cdl_4class_map.png

How to run:
    .venv\\Scripts\\python src/m1_fields/10_export_winner_and_maps.py
"""

import io
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import ee
import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from PIL import Image
from pyproj import Transformer
from shapely.geometry import shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import importlib
from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    TIGERWEB_PLACES_SOURCE,
    ZONE_LABELS,
    ZONE_ORDER,
    compute_distance_for_3310_coords,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    sample_distance_to_coast_km,
)

_m08 = importlib.import_module("src.m1_fields.08_train_samples_and_water_audit")
_m09 = importlib.import_module("src.m1_fields.09_cv_tune_and_score")
get_land_blocks_and_geoms = _m08.get_land_blocks_and_geoms
BAND_NAMES = _m09.BAND_NAMES
bootstrap_unweighted_ci = _m09.bootstrap_unweighted_ci
bootstrap_weighted_ci = _m09.bootstrap_weighted_ci
compute_unweighted_metrics = _m09.compute_unweighted_metrics
compute_weighted_metrics = _m09.compute_weighted_metrics
df_to_ee_fc = _m09.df_to_ee_fc


# ===== SECTION 1: Build & Export Best-F1 10 m Mask (Asset + Drive COG) =====

def build_best_mask_image(
    cfg: Dict[str, Any],
    gee_project: str,
    frozen_cfg: Dict[str, Any],
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> ee.Image:
    """Build the 10 m, 50-px patch-filtered, WorldCover-water-masked winning strawberry image."""
    winner_key = frozen_cfg["winner_key"]
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    min_patch = int(cfg["module1_fields"]["min_patch_pixels"])

    if winner_key == "improved_rf_pixel":
        imp = frozen_cfg["improved_rf"]
        from src.m1_fields.blocks import get_study_area_blocks
        _, _, block_df_all = get_study_area_blocks(cfg)
        test_blocks_fc = ee.FeatureCollection(
            [ee.Feature(ee.Geometry(r["geometry"])) for _, r in block_df_all[block_df_all["split"] == "test"].iterrows()]
        )
        wc_land_band = is_land.rename("wc_land")
        raw_cdl_fc = ee.FeatureCollection(imp["train_asset"]).filter(ee.Filter.bounds(test_blocks_fc).Not())
        cdl_train_fc = (
            wc_land_band.reduceRegions(raw_cdl_fc, ee.Reducer.first(), scale=10)
            .filter(ee.Filter.eq("first", 1))
            .select(BAND_NAMES + ["is_strawberry"])
        )
        feats_df = pd.read_parquet(out_dir / "hand_labels_with_features.parquet")
        train_df = feats_df[feats_df["split"] == "train"].copy()
        hl_fc = df_to_ee_fc(train_df, replicate=int(imp["hand_label_weight"]))
        final_train_fc = cdl_train_fc.merge(hl_fc)

        clf = (
            ee.Classifier.smileRandomForest(
                numberOfTrees=int(imp["number_of_trees"]),
                minLeafPopulation=int(imp["min_leaf_population"]),
                seed=int(imp["seed"]),
            )
            .setOutputMode("PROBABILITY")
            .train(features=final_train_fc, classProperty="is_strawberry", inputProperties=BAND_NAMES)
        )

        embeddings = (
            ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
            .filterDate("2022-01-01", "2022-12-31")
            .filterBounds(study_geom_94)
            .mosaic()
            .select(BAND_NAMES)
            .clip(study_geom_94)
        )
        prob_img = embeddings.classify(clf)
        raw_sb = prob_img.gte(float(imp["t_star"])).And(is_land)
    elif winner_key == "overnight_rf_asset":
        raw_sb = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask").eq(1).And(is_land)
    elif winner_key == "overnight_knn_asset":
        raw_sb = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022").select("strawberry_mask").eq(1).And(is_land)
    else:
        raw_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land)

    # Apply 50-pixel (0.5 ha) connected patch filter and strictly zero out WorldCover water
    filtered = (
        raw_sb.updateMask(raw_sb.connectedPixelCount(min_patch, True).gte(min_patch))
        .unmask(0)
        .And(is_land)
        .clip(study_geom_94)
        .byte()
        .rename("strawberry_mask")
    )
    return filtered


def export_best_mask(
    best_img: ee.Image,
    study_geom_94: ee.Geometry,
    cfg: Dict[str, Any],
    gee_project: str,
) -> Tuple[str, str, str]:
    """Export winning 10 m mask to EE Asset (MODE pyramiding) and Drive COG."""
    print("\n--- ITEM 4a: EXPORTING BEST-F1 10 m MASK (ASSET + DRIVE COG, MODE PYRAMIDING) ---")
    crs = cfg["project"]["crs_analysis"]
    asset_id = f"projects/{gee_project}/assets/hidden_heat/m1_mask_best_2022"

    # Check if Asset already exists BEFORE submitting duplicate Drive/Asset exports
    try:
        ee.data.getAsset(asset_id)
        print(f"  Asset {asset_id} already exists; reusing materialized asset (skipping Drive & Asset re-export).")
        return asset_id, "ALREADY_EXISTS", "ALREADY_SUBMITTED"
    except Exception:
        pass

    # Submit Drive COG export (runs asynchronously)
    task_drive = ee.batch.Export.image.toDrive(
        image=best_img,
        description="m1_mask_best_2022_drive_cog",
        folder="hidden_heat_exports",
        fileNamePrefix="m1_mask_best_2022",
        region=study_geom_94,
        scale=10,
        crs=crs,
        formatOptions={"cloudOptimized": True},
        maxPixels=1e9,
    )
    task_drive.start()
    drive_tid = task_drive.id
    print(f"  Submitted Drive COG export -> hidden_heat_exports/m1_mask_best_2022.tif (TASK_ID: {drive_tid})")

    task_asset = ee.batch.Export.image.toAsset(
        image=best_img,
        description="m1_mask_best_2022_asset",
        assetId=asset_id,
        region=study_geom_94,
        scale=10,
        crs=crs,
        pyramidingPolicy={"strawberry_mask": "MODE"},
        maxPixels=1e9,
    )
    task_asset.start()
    asset_tid = task_asset.id
    print(f"  Submitted EE Asset export -> {asset_id} (TASK_ID: {asset_tid})")

    t0 = time.time()
    while True:
        status = ee.data.getOperation(f"projects/{gee_project}/operations/{asset_tid}")
        meta = status.get("metadata", {})
        state = meta.get("state", "RUNNING")
        elapsed = time.time() - t0
        if status.get("done"):
            if "error" in status:
                raise RuntimeError(f"Asset export {asset_tid} failed: {status['error']}")
            print(
                f"  Asset export SUCCEEDED in {elapsed:.1f}s "
                f"(eecu_s={meta.get('batchEecuUsageSeconds')}, TASK_ID: {asset_tid})."
            )
            return asset_id, asset_tid, drive_tid
        if elapsed > 900:
            raise TimeoutError(f"Asset export {asset_tid} exceeded 15 min wait (state={state}).")
        print(f"  [{elapsed:.0f}s] {asset_tid}: {state} (progress={meta.get('progress')})")
        time.sleep(20)


# ===== SECTION 2: Sample Final Patch-Filtered Mask at Test Points =====

def score_exported_patch_filtered_mask(
    asset_id: str,
    out_dir: Path,
) -> Dict[str, Any]:
    """Sample final exported 50-px patch-filtered mask at the 183 valid test points and score."""
    print("\n--- ITEM 4b: SCORING FINAL EXPORTED PATCH-FILTERED MASK AT TEST POINTS ---")
    test_df = pd.read_parquet(out_dir / "test_predictions_pixel.parquet")
    strata_key = pd.read_csv(
        Path(_project_root) / "outputs" / "m1_fields" / "v001" / "candidate_strata.csv",
        usecols=["point_id", "stratum"],
    )
    test_df = test_df.merge(strata_key, on="point_id", how="inner")

    ah_df = pd.read_csv(out_dir / "stratum_areas_Ah.csv")
    test_ah = ah_df[(ah_df["scope"] == "exact_generate_candidates_blocks") & (ah_df["split"] == "test")].set_index("stratum")
    test_weights = {int(h): float(test_ah.loc[h, "weight_Wh"]) for h in [1, 2, 3]}

    pts_fc = ee.FeatureCollection(
        [
            ee.Feature(ee.Geometry.Point([float(r["lon"]), float(r["lat"])]), {"point_id": int(r["point_id"])})
            for _, r in test_df.iterrows()
        ]
    )
    best_mask = ee.Image(asset_id).select("strawberry_mask").eq(1).unmask(0).byte().rename("best_patch_mask")
    sampled = best_mask.reduceRegions(pts_fc, reducer=ee.Reducer.first(), scale=10).getInfo()["features"]
    pred_map = {int(f["properties"]["point_id"]): int(f["properties"].get("first") or 0) for f in sampled}

    y_true = test_df["is_strawberry"].to_numpy(dtype=int)
    strata = test_df["stratum"].to_numpy(dtype=int)
    y_pred = test_df["point_id"].map(pred_map).to_numpy(dtype=int)

    mu = compute_unweighted_metrics(y_true, y_pred)
    ci_u = bootstrap_unweighted_ci(y_true, y_pred, n_boot=2000, seed=42)
    mw = compute_weighted_metrics(y_true, y_pred, strata, test_weights)
    ci_w = bootstrap_weighted_ci(y_true, y_pred, strata, test_weights, n_boot=2000, seed=42)

    row = {
        "model_key": "best_model_patch_filtered_asset",
        "model_name": "Winner 10 m Patch-Filtered Asset (m1_mask_best_2022, >=50 px)",
        "tp": mu["tp"],
        "fp": mu["fp"],
        "fn": mu["fn"],
        "tn": mu["tn"],
        "unw_prec": round(mu["precision"], 4),
        "unw_prec_ci95": f"[{ci_u['precision_ci'][0]:.3f}, {ci_u['precision_ci'][1]:.3f}]",
        "unw_rec": round(mu["recall"], 4),
        "unw_rec_ci95": f"[{ci_u['recall_ci'][0]:.3f}, {ci_u['recall_ci'][1]:.3f}]",
        "unw_f1": round(mu["f1"], 4),
        "unw_f1_ci95": f"[{ci_u['f1_ci'][0]:.3f}, {ci_u['f1_ci'][1]:.3f}]",
        "w_prec": round(mw["precision"], 4),
        "w_prec_ci95": f"[{ci_w['precision_ci'][0]:.3f}, {ci_w['precision_ci'][1]:.3f}]",
        "w_rec": round(mw["recall"], 4),
        "w_rec_ci95": f"[{ci_w['recall_ci'][0]:.3f}, {ci_w['recall_ci'][1]:.3f}]",
        "w_f1": round(mw["f1"], 4),
        "w_f1_ci95": f"[{ci_w['f1_ci'][0]:.3f}, {ci_w['f1_ci'][1]:.3f}]",
        "w_f1_ci_low": round(ci_w["f1_ci"][0], 4),
        "w_f1_ci_high": round(ci_w["f1_ci"][1], 4),
    }

    acc_csv = out_dir / "test_accuracy_comparison.csv"
    acc_df = pd.read_csv(acc_csv)
    acc_df = acc_df[acc_df["model_key"] != "best_model_patch_filtered_asset"]
    acc_df = pd.concat([acc_df, pd.DataFrame([row])], ignore_index=True)
    acc_df.to_csv(acc_csv, index=False)

    print("Pixel-level vs Final 50-px Patch-Filtered Asset Comparison:")
    comp = acc_df[acc_df["model_key"].isin(["improved_rf_pixel", "best_model_patch_filtered_asset"])]
    print(comp[["model_key", "tp", "fp", "fn", "tn", "unw_f1", "unw_f1_ci95", "w_prec", "w_rec", "w_f1", "w_f1_ci95"]].to_string(index=False))
    return row


# ===== SECTION 3: Band + Santa Cruz County Area Table (with Area-Adjusted Estimate) =====

def compute_winner_area_table(
    cfg: Dict[str, Any],
    asset_id: str,
    study_geom_94: ee.Geometry,
    block_df: pd.DataFrame,
    out_dir: Path,
) -> pd.DataFrame:
    """Compute winning mask and CDL 221 ha by distance band + Santa Cruz County subset (water excluded)."""
    print("\n--- ITEM 4c: WINNING MASK AREA BY DISTANCE BAND & SANTA CRUZ COUNTY CHECK ---")
    crs = cfg["project"]["crs_analysis"]
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    is_water = wc.eq(80).unmask(1)
    pixel_ha = ee.Image.pixelArea().divide(1e4)

    best_mask = ee.Image(asset_id).select("strawberry_mask").eq(1).unmask(0)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land)

    # Confirm 0.00 ha on WorldCover water
    on_water_ha = float(
        best_mask.And(is_water).multiply(pixel_ha)
        .reduceRegion(ee.Reducer.sum(), study_geom_94, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo().get("strawberry_mask", 0.0)
    )
    print(f"  Winner mask hectares on WorldCover water (Map == 80): {on_water_ha:.4f} ha")
    assert on_water_ha == 0.0, f"Expected 0.0 ha on water, got {on_water_ha}"

    # Assign unified shoreline zones to the 94 land blocks
    land_df = block_df[~block_df["is_water_block"]].copy()
    coords_3310 = [(int(r["block_id"]), float(r["x_center"]), float(r["y_center"])) for _, r in land_df.iterrows()]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "block_id"})
    land_df = land_df.drop(columns=["zone"]).merge(dist_df, on="block_id", how="left")

    area_stack = (
        best_mask.And(is_land).multiply(pixel_ha).rename("winner_ha")
        .addBands(cdl_sb.multiply(pixel_ha).rename("cdl_ha"))
        .addBands(is_land.multiply(pixel_ha).rename("land_ha"))
    )

    rows = []
    for z in ZONE_ORDER:
        z_sub = land_df[land_df["zone"] == z]
        z_fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r["geometry"])) for _, r in z_sub.iterrows()])
        z_geom = z_fc.geometry().intersection(study_geom_94, maxError=1)
        res = area_stack.reduceRegion(ee.Reducer.sum(), z_geom, scale=10, crs=crs, maxPixels=1e9, tileScale=4).getInfo()
        w_ha = float(res.get("winner_ha") or 0.0)
        c_ha = float(res.get("cdl_ha") or 0.0)
        l_ha = float(res.get("land_ha") or 0.0)
        rows.append(
            {
                "region": ZONE_LABELS[z],
                "land_blocks": len(z_sub),
                "land_area_km2": round(l_ha / 100.0, 2),
                "winner_ha": round(w_ha, 2),
                "winner_acres": round(w_ha * 2.47105, 1),
                "cdl_221_ha": round(c_ha, 2),
                "cdl_221_acres": round(c_ha * 2.47105, 1),
                "reference_note": "",
            }
        )

    # Total land-only study area + Olofsson area-adjusted estimate
    with open(out_dir / "area_adjusted_estimate.json", "r", encoding="utf-8") as f:
        area_est = json.load(f)

    tot_w = sum(r["winner_ha"] for r in rows)
    tot_c = sum(r["cdl_221_ha"] for r in rows)
    tot_l = sum(r["land_area_km2"] for r in rows)
    rows.append(
        {
            "region": "Total Land-Only Study Area (94 blocks)",
            "land_blocks": len(land_df),
            "land_area_km2": round(tot_l, 2),
            "winner_ha": round(tot_w, 2),
            "winner_acres": round(tot_w * 2.47105, 1),
            "cdl_221_ha": round(tot_c, 2),
            "cdl_221_acres": round(tot_c * 2.47105, 1),
            "reference_note": (
                f"Olofsson area-adjusted: {area_est['area_adjusted_ha']:,.1f} ha "
                f"(95% CI [{area_est['ci95_low_ha']:,.1f}, {area_est['ci95_high_ha']:,.1f}] ha; "
                f"boot [{area_est['boot_ci95_low_ha']:,.1f}, {area_est['boot_ci95_high_ha']:,.1f}] ha)"
            ),
        }
    )

    # Santa Cruz County subset inside study_geom_94 for apples-to-apples comparison vs ~2,500 ac (~1,012 ha)
    sc_county = (
        ee.FeatureCollection(cfg["study_area"]["clip_counties"]["collection"])
        .filter(ee.Filter.eq("STATEFP", cfg["study_area"]["clip_counties"]["statefp"]))
        .filter(ee.Filter.eq("NAME", "Santa Cruz"))
        .geometry()
    )
    sc_geom = sc_county.intersection(study_geom_94, maxError=1)
    res_sc = area_stack.reduceRegion(ee.Reducer.sum(), sc_geom, scale=10, crs=crs, maxPixels=1e9, tileScale=4).getInfo()
    sc_w = float(res_sc.get("winner_ha") or 0.0)
    sc_c = float(res_sc.get("cdl_ha") or 0.0)
    sc_l = float(res_sc.get("land_ha") or 0.0)
    rows.append(
        {
            "region": "Santa Cruz County subset (in study area)",
            "land_blocks": -1,
            "land_area_km2": round(sc_l / 100.0, 2),
            "winner_ha": round(sc_w, 2),
            "winner_acres": round(sc_w * 2.47105, 1),
            "cdl_221_ha": round(sc_c, 2),
            "cdl_221_acres": round(sc_c * 2.47105, 1),
            "reference_note": "2022 Santa Cruz County Crop Report: ~2,500 acres (~1,012 ha)",
        }
    )

    out_df = pd.DataFrame(rows)
    out_csv = out_dir / "best_model_area_by_band_and_county.csv"
    out_df.to_csv(out_csv, index=False)
    print(out_df.to_string(index=False))
    print(f"Saved band & county area table to: {out_csv}")
    return out_df


# ===== SECTION 4: 3 NAIP 2022 Chips (Both / Model-only / CDL-only) =====

def fetch_png(ee_img: ee.Image, region: ee.Geometry, dimensions: int = 600, crs: str = None) -> Image.Image:
    """Download PNG thumbnail from Earth Engine."""
    params: Dict[str, Any] = {"region": region, "dimensions": dimensions, "format": "png"}
    if crs:
        params["crs"] = crs
    url = ee_img.getThumbURL(params)
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content))


def generate_3_naip_chips(
    cfg: Dict[str, Any],
    asset_id: str,
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> None:
    """Locate 1 clear patch each for Both, Model-only, and CDL-only and render 3 NAIP chips."""
    print("\n--- ITEM 5: GENERATING 3 NAIP CHIPS (BOTH / MODEL-ONLY / CDL-ONLY) ---")
    crs = cfg["project"]["crs_analysis"]
    proj = ee.Projection(crs)
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)

    best_mask = ee.Image(asset_id).select("strawberry_mask").eq(1).unmask(0).And(is_land)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land)
    naip_col = ee.ImageCollection("USDA/NAIP/DOQQ").filterDate("2022-01-01", "2022-12-31")

    # Erode slightly (20 m) to pick solid patch interiors rather than 1-pixel borders
    both_core = best_mask.And(cdl_sb).focalMin(20, "square", "meters").rename("core")
    model_only_core = best_mask.And(cdl_sb.Not()).focalMin(20, "square", "meters").rename("core")
    cdl_only_core = best_mask.Not().And(cdl_sb).focalMin(20, "square", "meters").rename("core")

    chip_specs = [
        ("both", "Both (Winner + CDL 221)", both_core),
        ("model_only", "Model-Only (Winner = 1, CDL = 0)", model_only_core),
        ("cdl_only", "CDL-Only (Winner = 0, CDL = 1)", cdl_only_core),
    ]

    places_df = fetch_tigerweb_places(cfg)
    for key, title, core_img in chip_specs:
        # Sample 1 valid interior pixel center (fallback to un-eroded if core is empty)
        pt_fc = core_img.selfMask().stratifiedSample(
            numPoints=1, classBand="core", region=study_geom_94, scale=30, seed=42, geometries=True
        )
        feats = pt_fc.getInfo()["features"]
        if not feats:
            fallback = (best_mask.And(cdl_sb) if key == "both" else (best_mask.And(cdl_sb.Not()) if key == "model_only" else best_mask.Not().And(cdl_sb))).rename("core")
            feats = fallback.selfMask().stratifiedSample(
                numPoints=1, classBand="core", region=study_geom_94, scale=30, seed=42, geometries=True
            ).getInfo()["features"]

        lon, lat = feats[0]["geometry"]["coordinates"]
        dist_km = float(sample_distance_to_coast_km([{"id": key, "longitude": lon, "latitude": lat}], cfg)["distance_to_coast_km"].iloc[0])
        pname, pdist = find_nearest_tiger_place(lon, lat, places_df, crs=crs)

        pt = ee.Geometry.Point([lon, lat])
        box = pt.buffer(550).bounds(1, proj)  # ~1.1 km x 1.1 km chip

        naip_vis = naip_col.filterBounds(box).mosaic().select(["R", "G", "B"]).visualize(min=0, max=255)
        win_vis = naip_vis.blend(best_mask.clip(box).selfMask().visualize(palette=["#00bcd4"], opacity=0.55))
        cdl_vis = naip_vis.blend(cdl_sb.clip(box).selfMask().visualize(palette=["#ff6f00"], opacity=0.55))

        # Combined overlay: Both=green, Model-only=cyan, CDL-only=orange
        cls4 = (
            ee.Image(0)
            .where(best_mask.And(cdl_sb.Not()), 1)
            .where(best_mask.Not().And(cdl_sb), 2)
            .where(best_mask.And(cdl_sb), 3)
            .clip(box)
            .selfMask()
        )
        ov_vis = naip_vis.blend(cls4.visualize(min=1, max=3, palette=["#00bcd4", "#ff6f00", "#00e676"], opacity=0.55))

        img_naip = fetch_png(naip_vis, box, dimensions=550)
        img_win = fetch_png(win_vis, box, dimensions=550)
        img_cdl = fetch_png(cdl_vis, box, dimensions=550)
        img_ov = fetch_png(ov_vis, box, dimensions=550)

        fig, axes = plt.subplots(1, 4, figsize=(17.5, 4.7), dpi=200)
        axes[0].imshow(img_naip); axes[0].set_title("NAIP 2022 True Color (0.6 m)", fontsize=9.5, fontweight="bold")
        axes[1].imshow(img_win); axes[1].set_title("Winner 10 m Mask (Cyan)", fontsize=9.5, fontweight="bold")
        axes[2].imshow(img_cdl); axes[2].set_title("CDL 221 30 m (Orange)", fontsize=9.5, fontweight="bold")
        axes[3].imshow(img_ov); axes[3].set_title("Overlay (Green=Both, Cyan=Model, Orange=CDL)", fontsize=9.0, fontweight="bold")
        for ax in axes:
            ax.plot(img_naip.size[0] / 2.0, img_naip.size[1] / 2.0, "+", color="#ffff00", markersize=11, markeredgewidth=1.8)
            ax.axis("off")

        fig.suptitle(
            f"NAIP 2022 Audit Chip — Centred on {title}\n"
            f"Near {pname} ({pdist:.1f} km) | {lat:.4f}°N, {abs(lon):.4f}°W | Shoreline dist: {dist_km:.2f} km (~1.1 km box)",
            fontsize=10.5,
            fontweight="bold",
            y=0.98,
        )
        fig.text(0.01, 0.01, f"Place label: nearest place from {TIGERWEB_PLACES_SOURCE}. Yellow crosshair = chip center.", fontsize=7.5, color="#444444")
        out_png = out_dir / f"naip_chip_{key}.png"
        plt.tight_layout(rect=[0, 0.03, 1, 0.91])
        plt.savefig(out_png, dpi=200)
        plt.close()
        print(f"  Saved chip ({key}) at ({lat:.4f}, {lon:.4f}) near {pname} -> {out_png}")


# ===== SECTION 5: Two EPSG:3310 Study-Area Agreement Maps with Calibrated 10 km Scale Bars =====

def draw_10km_scale_bar(ax: plt.Axes, x0: float, y0: float) -> None:
    """Draw a calibrated 10 km (10,000 m) scale bar on an EPSG:3310 axes."""
    bar_h = 750.0
    # 0-5 km black, 5-10 km white with black outline
    ax.add_patch(mpatches.Rectangle((x0, y0), 5000.0, bar_h, facecolor="#111111", edgecolor="#111111", linewidth=1.0, zorder=10))
    ax.add_patch(mpatches.Rectangle((x0 + 5000.0, y0), 5000.0, bar_h, facecolor="#ffffff", edgecolor="#111111", linewidth=1.0, zorder=10))
    ax.text(x0, y0 - 650, "0", ha="center", va="top", fontsize=8, fontweight="bold", zorder=10)
    ax.text(x0 + 5000.0, y0 - 650, "5", ha="center", va="top", fontsize=8, fontweight="bold", zorder=10)
    ax.text(x0 + 10000.0, y0 - 650, "10 km", ha="center", va="top", fontsize=8, fontweight="bold", zorder=10)


def render_study_area_maps(
    cfg: Dict[str, Any],
    gee_project: str,
    best_asset_id: str,
    study_geom_94: ee.Geometry,
    block_df: pd.DataFrame,
    out_dir: Path,
) -> None:
    """Render 6-colour overnight agreement map & 4-class winner-vs-CDL map in EPSG:3310 with 10 km scale bars."""
    print("\n--- RENDERING STUDY-AREA AGREEMENT MAPS (EPSG:3310, 10 km SCALE BAR, 94 LAND BLOCKS) ---")
    crs = cfg["project"]["crs_analysis"]
    proj = ee.Projection(crs)
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)

    # Exact EPSG:3310 bounding rectangle of the 94-land-block clipped study area
    bounds_3310 = study_geom_94.bounds(1, proj).coordinates().get(0).getInfo()
    xs = [p[0] for p in bounds_3310]
    ys = [p[1] for p in bounds_3310]
    min_x, max_x = min(xs) - 1000.0, max(xs) + 1000.0
    min_y, max_y = min(ys) - 1000.0, max(ys) + 1000.0
    rect_3310 = ee.Geometry.Rectangle([min_x, min_y, max_x, max_y], proj, False)

    rf_ov = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask").eq(1).unmask(0)
    knn_ov = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022").select("strawberry_mask").eq(1).unmask(0)
    best_m = ee.Image(best_asset_id).select("strawberry_mask").eq(1).unmask(0)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0)

    # Land mask restricted to 94 land blocks inside study_geom
    land_mask_94 = is_land.clip(study_geom_94).selfMask()

    # Build unified distance-zone outlines for visual reference on the maps
    land_df = block_df[~block_df["is_water_block"]].copy()
    coords_3310 = [(int(r["block_id"]), float(r["x_center"]), float(r["y_center"])) for _, r in land_df.iterrows()]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "block_id"})
    land_df = land_df.drop(columns=["zone"]).merge(dist_df, on="block_id", how="left")
    land_gdf = gpd.GeoDataFrame(land_df.drop(columns=["geometry"]), geometry=[shape(g) for g in land_df["geometry"]], crs=crs)

    # ---- MAP A: 6-Colour Overnight Agreement Map ----
    # 0=Neither (light grey), 1=CDL-only, 2=kNN-only, 3=RF-only, 4=RF+kNN (no CDL), 5=Model+CDL (Both)
    cls6 = (
        ee.Image(0)
        .where(cdl_sb.And(rf_ov.Not()).And(knn_ov.Not()), 1)
        .where(knn_ov.And(rf_ov.Not()).And(cdl_sb.Not()), 2)
        .where(rf_ov.And(knn_ov.Not()).And(cdl_sb.Not()), 3)
        .where(rf_ov.And(knn_ov).And(cdl_sb.Not()), 4)
        .where(cdl_sb.And(rf_ov.Or(knn_ov)), 5)
        .updateMask(land_mask_94)
    )
    palette6 = ["#e0e0e0", "#ff7f00", "#e7298a", "#377eb8", "#7570b3", "#1b9e77"]
    vis6 = cls6.visualize(min=0, max=5, palette=palette6)
    img6 = fetch_png(vis6, rect_3310, dimensions=1200, crs=crs)

    fig, ax = plt.subplots(figsize=(10, 11.5), dpi=220)
    ax.set_facecolor("#d9edf7")  # Subtle ocean/outside-study-area tint
    ax.imshow(img6, extent=[min_x, max_x, min_y, max_y], origin="upper", interpolation="nearest")

    # Overlay subtle distance-band outlines
    for z, ls in [("coastal", ":"), ("mid_valley", "--"), ("inland", "-.")]:
        z_gdf = land_gdf[land_gdf["zone"] == z]
        if not z_gdf.empty:
            z_gdf.dissolve().boundary.plot(ax=ax, color="#333333", linewidth=0.9, linestyle=ls, alpha=0.65)

    draw_10km_scale_bar(ax, min_x + 2500.0, min_y + 2600.0)
    ax.annotate("N", xy=(max_x - 3500.0, max_y - 2500.0), xytext=(max_x - 3500.0, max_y - 6800.0),
                ha="center", va="center", fontsize=11, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.8))

    legend_handles6 = [
        mpatches.Patch(color="#1b9e77", label="Both: Model (RF and/or kNN) + CDL 221"),
        mpatches.Patch(color="#7570b3", label="RF + kNN agree (CDL negative)"),
        mpatches.Patch(color="#377eb8", label="RF-only"),
        mpatches.Patch(color="#e7298a", label="kNN-only"),
        mpatches.Patch(color="#ff7f00", label="CDL 221-only"),
        mpatches.Patch(color="#e0e0e0", label="Neither (land)"),
    ]
    ax.legend(handles=legend_handles6, loc="lower left", bbox_to_anchor=(0.01, 0.08), framealpha=0.94, fontsize=8.5, title="Overnight 10 m Agreement", title_fontsize=9)
    ax.set_xlim(min_x, max_x)
    ax.set_ylim(min_y, max_y)
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.set_title(
        "Hidden Heat 2022: Overnight 6-Class Agreement Map (RF vs kNN vs CDL 221)\n"
        "94 Land Blocks (14 >90%-water blocks & WorldCover water excluded) | EPSG:3310",
        fontsize=11, fontweight="bold", pad=10,
    )
    ax.grid(True, linestyle=":", alpha=0.4)
    out6 = out_dir / "study_area_overnight_6class_map.png"
    plt.tight_layout()
    plt.savefig(out6, dpi=220)
    plt.close()
    print(f"  Saved 6-class overnight agreement map -> {out6}")

    # ---- MAP B: 4-Class Winner vs CDL Map ----
    # 0=Neither (light grey), 1=CDL-only (orange), 2=Model-only (blue), 3=Both (emerald)
    cls4 = (
        ee.Image(0)
        .where(cdl_sb.And(best_m.Not()), 1)
        .where(best_m.And(cdl_sb.Not()), 2)
        .where(best_m.And(cdl_sb), 3)
        .updateMask(land_mask_94)
    )
    palette4 = ["#e0e0e0", "#e66101", "#2166ac", "#1b9e77"]
    vis4 = cls4.visualize(min=0, max=3, palette=palette4)
    img4 = fetch_png(vis4, rect_3310, dimensions=1200, crs=crs)

    fig, ax = plt.subplots(figsize=(10, 11.5), dpi=220)
    ax.set_facecolor("#d9edf7")
    ax.imshow(img4, extent=[min_x, max_x, min_y, max_y], origin="upper", interpolation="nearest")

    for z, ls in [("coastal", ":"), ("mid_valley", "--"), ("inland", "-.")]:
        z_gdf = land_gdf[land_gdf["zone"] == z]
        if not z_gdf.empty:
            z_gdf.dissolve().boundary.plot(ax=ax, color="#333333", linewidth=0.9, linestyle=ls, alpha=0.65)

    draw_10km_scale_bar(ax, min_x + 2500.0, min_y + 2600.0)
    ax.annotate("N", xy=(max_x - 3500.0, max_y - 2500.0), xytext=(max_x - 3500.0, max_y - 6800.0),
                ha="center", va="center", fontsize=11, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.8))

    legend_handles4 = [
        mpatches.Patch(color="#1b9e77", label="Both (Winner + CDL 221)"),
        mpatches.Patch(color="#2166ac", label="Model-only (Winner = 1, CDL = 0)"),
        mpatches.Patch(color="#e66101", label="CDL-only (Winner = 0, CDL = 1)"),
        mpatches.Patch(color="#e0e0e0", label="Neither (land)"),
    ]
    ax.legend(handles=legend_handles4, loc="lower left", bbox_to_anchor=(0.01, 0.08), framealpha=0.94, fontsize=8.5, title="Winner vs CDL 221 (10 m)", title_fontsize=9)
    ax.set_xlim(min_x, max_x)
    ax.set_ylim(min_y, max_y)
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.set_title(
        "Hidden Heat 2022: Best-F1 Model (m1_mask_best_2022) vs USDA CDL 221\n"
        "94 Land Blocks (14 >90%-water blocks & WorldCover water excluded) | EPSG:3310",
        fontsize=11, fontweight="bold", pad=10,
    )
    ax.grid(True, linestyle=":", alpha=0.4)
    out4 = out_dir / "study_area_winner_vs_cdl_4class_map.png"
    plt.tight_layout()
    plt.savefig(out4, dpi=220)
    plt.close()
    print(f"  Saved 4-class winner vs CDL map -> {out4}")


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v003"
    with open(out_dir / "frozen_model_config.json", "r", encoding="utf-8") as f:
        frozen_cfg = json.load(f)

    _, study_geom_94, _, block_df, _ = get_land_blocks_and_geoms(cfg)
    best_img = build_best_mask_image(cfg, gee_project, frozen_cfg, study_geom_94, out_dir)
    asset_id, asset_tid, drive_tid = export_best_mask(best_img, study_geom_94, cfg, gee_project)

    # Record task IDs in frozen_model_config.json
    frozen_cfg["export_asset_id"] = asset_id
    frozen_cfg["export_asset_task_id"] = asset_tid
    frozen_cfg["export_drive_task_id"] = drive_tid
    with open(out_dir / "frozen_model_config.json", "w", encoding="utf-8") as f:
        json.dump(frozen_cfg, f, indent=2)

    score_exported_patch_filtered_mask(asset_id, out_dir)
    compute_winner_area_table(cfg, asset_id, study_geom_94, block_df, out_dir)
    generate_3_naip_chips(cfg, asset_id, study_geom_94, out_dir)
    render_study_area_maps(cfg, gee_project, asset_id, study_geom_94, block_df, out_dir)
    print(f"\nStep 4 & 5 (export winner, patch-filtered F1, areas, 3 NAIP chips, 2 maps) completed in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
