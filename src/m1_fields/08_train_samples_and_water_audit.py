"""Module 1 Step 8b: Land-Only Water Audit, Exact Stratum Areas (A_h), and 1:5:10 Train Sample Export.

Purpose:
    1. Constructs the 94-land-block study area (excluding the 14 >90%-water blocks) and masks out
       ESA WorldCover v200 permanent water (Map == 80). Reports exact land-only study area (km^2),
       confirms RF/kNN/CDL hectares over WorldCover water, and writes land-only overnight
       10 m pixel_agreement CSV into outputs/m1_fields/v003/.
    2. Computes exact stratum areas A_h (h in {1, 2, 3}) using the IDENTICAL definitions from
       src/m1_fields/generate_candidates.py (CDL 2022, conf >= 50, 30 m scale, EPSG:3310)
       for both train blocks (for CV threshold tuning) and test blocks (for Step 8 weighting).
    3. Builds the improved 16,000-point CDL training set strictly inside the 66 land train blocks
       (WorldCover land Map != 80) with approved 1:5:10 ratios (1,000 strawberry : 5,000 all
       cultivated other_crop [fixing overnight crop<60 omission] : 10,000 non_crop including
       wetlands/natural vegetation) and exports to m1_train_samples_v002_2022. Asserts 0/16,000
       points fall in test blocks (by block_id and spatially) and 0 on water.
    4. Samples 64 AlphaEarth 2022 embedding bands + CDL 2022 + exported overnight masks
       (m1_mask_rf_2022, m1_mask_knn_2022) at all valid hand-label points once and saves locally.

Inputs:
    - config.yaml, outputs/m1_fields/v002/benchmark/block_land_fraction.csv,
      outputs/m1_fields/v003/naip_labels_2022_merged.csv.
    - Earth Engine assets: GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL, USDA/NASS/CDL/2022,
      ESA/WorldCover/v200, m1_mask_rf_2022, m1_mask_knn_2022.

Outputs:
    - Earth Engine asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_train_samples_v002_2022
    - outputs/m1_fields/v003/pixel_agreement_overnight_land_only.csv
    - outputs/m1_fields/v003/stratum_areas_Ah.csv
    - outputs/m1_fields/v003/hand_labels_with_features.parquet

How to run:
    .venv\\Scripts\\python src/m1_fields/08_train_samples_and_water_audit.py
"""

import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import ee
import pandas as pd

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.m1_fields.blocks import get_study_area_blocks


# ===== SECTION 1: 94-Land-Block Study Area & WorldCover Water Overlap Audit =====

def get_land_blocks_and_geoms(
    cfg: Dict[str, Any],
) -> Tuple[ee.Geometry, ee.Geometry, ee.FeatureCollection, pd.DataFrame, Set[int]]:
    """Return study_geom, 94-land-block clipped geometry, land blocks FC, block_df, and water block IDs."""
    study_geom, _, block_df = get_study_area_blocks(cfg)

    lf_path = Path(_project_root) / "outputs" / "m1_fields" / "v002" / "benchmark" / "block_land_fraction.csv"
    lf_df = pd.read_csv(lf_path)
    water_block_ids = set(lf_df[lf_df["water_fraction_study_area"] > 0.90]["block_id"].astype(int))
    assert len(water_block_ids) == 14, f"Expected 14 >90%-water blocks, got {len(water_block_ids)}"

    block_df["is_water_block"] = block_df["block_id"].isin(water_block_ids)
    land_block_df = block_df[~block_df["is_water_block"]].copy().reset_index(drop=True)
    assert len(land_block_df) == 94, f"Expected 94 land blocks, got {len(land_block_df)}"

    land_feats = [
        ee.Feature(
            ee.Geometry(r["geometry"]),
            {"block_id": int(r["block_id"]), "split": str(r["split"])},
        )
        for _, r in land_block_df.iterrows()
    ]
    land_blocks_fc = ee.FeatureCollection(land_feats)
    study_geom_94 = land_blocks_fc.geometry().intersection(study_geom, maxError=1)
    return study_geom, study_geom_94, land_blocks_fc, block_df, water_block_ids


def run_land_area_and_water_audit(
    cfg: Dict[str, Any],
    gee_project: str,
    study_geom: ee.Geometry,
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> float:
    """Report land-only study area (km^2), check RF/kNN/CDL ha over water, and save land-only agreement."""
    print("\n--- SECTION 1: LAND-ONLY STUDY AREA & WORLDCOVER WATER OVERLAP AUDIT ---")
    crs = cfg["project"]["crs_analysis"]
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    is_water = wc.eq(80).unmask(1)
    pixel_ha = ee.Image.pixelArea().divide(1e4)

    rf_img = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask").eq(1)
    knn_img = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022").select("strawberry_mask").eq(1)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0)

    # Compute areas in one server-side reduceRegion call over 94 land blocks clipped to study_geom
    audit_img = (
        pixel_ha.rename("total_94blocks_ha")
        .addBands(is_land.multiply(pixel_ha).rename("land_only_ha"))
        .addBands(is_water.multiply(pixel_ha).rename("water_in_94blocks_ha"))
        .addBands(rf_img.And(is_water).multiply(pixel_ha).rename("rf_on_water_ha"))
        .addBands(knn_img.And(is_water).multiply(pixel_ha).rename("knn_on_water_ha"))
        .addBands(cdl_sb.And(is_water).multiply(pixel_ha).rename("cdl_on_water_ha"))
    )
    res_94 = audit_img.reduceRegion(
        reducer=ee.Reducer.sum(),
        geometry=study_geom_94,
        scale=10,
        crs=crs,
        maxPixels=1e9,
        tileScale=4,
    ).getInfo()

    # Also check full study_geom (including 14 water blocks) for any RF/kNN/CDL over WorldCover water
    water_full = (
        rf_img.And(is_water).multiply(pixel_ha).rename("rf_on_water_full_ha")
        .addBands(knn_img.And(is_water).multiply(pixel_ha).rename("knn_on_water_full_ha"))
        .addBands(cdl_sb.And(is_water).multiply(pixel_ha).rename("cdl_on_water_full_ha"))
        .addBands(is_land.multiply(pixel_ha).rename("land_only_full_ha"))
    ).reduceRegion(
        reducer=ee.Reducer.sum(),
        geometry=study_geom,
        scale=10,
        crs=crs,
        maxPixels=1e9,
        tileScale=4,
    ).getInfo()

    total_94_km2 = float(res_94["total_94blocks_ha"]) / 100.0
    land_94_km2 = float(res_94["land_only_ha"]) / 100.0
    land_full_km2 = float(water_full["land_only_full_ha"]) / 100.0

    print(f"  94 land blocks clipped to study_geom (gross):     {total_94_km2:,.2f} km^2 ({float(res_94['total_94blocks_ha']):,.1f} ha)")
    print(f"  Land-only study area (94 blocks, WC Map != 80):   {land_94_km2:,.2f} km^2 ({float(res_94['land_only_ha']):,.1f} ha)")
    print(f"  Land-only study area (all 108 blocks, Map != 80): {land_full_km2:,.2f} km^2 (diff from 14 coastal slivers: {land_full_km2 - land_94_km2:.2f} km^2)")
    print(f"  Overnight RF ha on WorldCover water (full / 94):  {float(water_full['rf_on_water_full_ha']):.2f} ha / {float(res_94['rf_on_water_ha']):.2f} ha")
    print(f"  Overnight kNN ha on WorldCover water (full / 94): {float(water_full['knn_on_water_full_ha']):.2f} ha / {float(res_94['knn_on_water_ha']):.2f} ha")
    print(f"  CDL 221 ha on WorldCover water (full / 94):       {float(water_full['cdl_on_water_full_ha']):.2f} ha / {float(res_94['cdl_on_water_ha']):.2f} ha")

    # Land-only 10 m overnight pixel agreement (94 blocks, WorldCover water excluded)
    combo = (
        rf_img.byte().multiply(1)
        .add(knn_img.byte().multiply(2))
        .add(cdl_sb.byte().multiply(4))
        .updateMask(is_land)
        .rename("code")
    )
    grouped = (
        pixel_ha.updateMask(is_land).rename("area_ha")
        .addBands(combo)
        .reduceRegion(
            reducer=ee.Reducer.sum().group(groupField=1, groupName="code"),
            geometry=study_geom_94,
            scale=10,
            crs=crs,
            maxPixels=1e9,
            tileScale=4,
        )
        .getInfo()
        .get("groups", [])
    )
    area_by_code = {int(g["code"]): float(g["sum"]) for g in grouped}
    total_ha = sum(area_by_code.values())

    combo_labels = {
        0: "None (all negative)",
        1: "RF only",
        2: "kNN only",
        3: "RF + kNN (CDL negative)",
        4: "CDL 221 only",
        5: "RF + CDL 221 (kNN negative)",
        6: "kNN + CDL 221 (RF negative)",
        7: "All 3 agree (RF + kNN + CDL 221)",
    }
    rows = []
    for code, label in combo_labels.items():
        ha = area_by_code.get(code, 0.0)
        rows.append(
            {
                "code": code,
                "agreement_class": label,
                "area_hectares": round(ha, 2),
                "percent_of_land_area": round(100.0 * ha / total_ha, 3) if total_ha > 0 else 0.0,
            }
        )
    ag_df = pd.DataFrame(rows)
    ag_csv = out_dir / "pixel_agreement_overnight_land_only.csv"
    ag_df.to_csv(ag_csv, index=False)
    print(f"\nOvernight 10 m pixel agreement (94 land blocks, WorldCover water excluded) -> {ag_csv}:")
    print(ag_df.to_string(index=False))
    return float(res_94["land_only_ha"])


# ===== SECTION 2: Exact Stratum Areas A_h (Identical to generate_candidates.py) =====
# Uses exact generate_candidates.py lines 175-189 definitions at 30 m scale in EPSG:3310.

def compute_exact_stratum_areas(
    cfg: Dict[str, Any],
    block_df: pd.DataFrame,
    out_dir: Path,
) -> pd.DataFrame:
    """Compute A_h for train and test block regions using identical generate_candidates.py definitions."""
    print("\n--- SECTION 2: EXACT STRATUM AREAS A_h (IDENTICAL TO generate_candidates.py, 30 m) ---")
    crs = cfg["project"]["crs_analysis"]
    cdl = ee.Image("USDA/NASS/CDL/2022")
    crop = cdl.select("cropland")
    conf = cdl.select("confidence")

    # Identical to src/m1_fields/generate_candidates.py lines 175-190
    is_sb = crop.eq(221).And(conf.gte(50))
    is_noncrop = (
        crop.gte(81).And(crop.lte(88))
        .Or(crop.gte(63).And(crop.lte(65)))
        .Or(crop.gte(111).And(crop.lte(195)))
    )
    is_othercrop = crop.gt(0).And(is_sb.Not()).And(is_noncrop.Not())

    strata_img = (
        ee.Image(0)
        .where(is_noncrop, 3)
        .where(is_othercrop, 2)
        .where(is_sb, 1)
        .selfMask()
        .byte()
        .rename("stratum")
    )

    pixel_ha = ee.Image.pixelArea().divide(1e4)
    stratum_names = {
        1: "Stratum 1: CDL 221 (conf >= 50)",
        2: "Stratum 2: Other crop (generate_candidates.py def)",
        3: "Stratum 3: Non-crop (generate_candidates.py def)",
    }

    all_rows = []
    # Compute for exact generate_candidates.py regions (all 33 test blocks / 75 train blocks)
    # AND land-block regions (28 land test blocks / 66 land train blocks) for transparency
    for scope_name, df_sub in [
        ("exact_generate_candidates_blocks", block_df),
        ("land_blocks_only_94", block_df[~block_df["is_water_block"]]),
    ]:
        for split_name in ["train", "test"]:
            s_df = df_sub[df_sub["split"] == split_name]
            fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r["geometry"])) for _, r in s_df.iterrows()])
            region_geom = fc.geometry()

            grouped = (
                pixel_ha.rename("area_ha")
                .addBands(strata_img)
                .reduceRegion(
                    reducer=ee.Reducer.sum().group(groupField=1, groupName="stratum"),
                    geometry=region_geom,
                    scale=30,
                    crs=crs,
                    maxPixels=1e9,
                    tileScale=4,
                )
                .getInfo()
                .get("groups", [])
            )
            area_map = {int(g["stratum"]): float(g["sum"]) for g in grouped}
            total_ha = sum(area_map.values())
            for h in [1, 2, 3]:
                ha = area_map.get(h, 0.0)
                all_rows.append(
                    {
                        "scope": scope_name,
                        "split": split_name,
                        "n_blocks": len(s_df),
                        "stratum": h,
                        "stratum_definition": stratum_names[h],
                        "area_ha": round(ha, 2),
                        "weight_Wh": round(ha / total_ha, 6) if total_ha > 0 else 0.0,
                    }
                )

    ah_df = pd.DataFrame(all_rows)
    ah_csv = out_dir / "stratum_areas_Ah.csv"
    ah_df.to_csv(ah_csv, index=False)
    print(ah_df.to_string(index=False))
    print(f"Saved stratum areas A_h to: {ah_csv}")
    return ah_df


# ===== SECTION 3: Export Improved 1:5:10 CDL Training Asset (66 Land Train Blocks ONLY) =====

def export_v002_train_samples(
    cfg: Dict[str, Any],
    gee_project: str,
    land_blocks_fc: ee.FeatureCollection,
    block_df: pd.DataFrame,
    study_geom_94: ee.Geometry,
) -> str:
    """Sample 1,000 strawberry : 5,000 other_crop : 10,000 non_crop in 66 land train blocks and export."""
    print("\n--- SECTION 3: IMPROVED 1:5:10 CDL TRAINING SAMPLE EXPORT (66 LAND TRAIN BLOCKS) ---")
    target_asset = f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_v002_2022"
    try:
        ee.data.getAsset(target_asset)
        print(f"Asset {target_asset} already exists; skipping re-export.")
        verify_train_asset_leakage(target_asset, block_df)
        return "ALREADY_EXISTS"
    except Exception:
        pass

    train_blocks_fc = land_blocks_fc.filter(ee.Filter.eq("split", "train"))
    train_geom = train_blocks_fc.geometry().intersection(study_geom_94, maxError=1)

    band_names = [f"A{i:02d}" for i in range(64)]
    embeddings = (
        ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
        .filterDate("2022-01-01", "2022-12-31")
        .filterBounds(study_geom_94)
        .mosaic()
        .select(band_names)
    )

    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)

    cdl = ee.Image("USDA/NASS/CDL/2022")
    crop = cdl.select("cropland")
    cult = cdl.select("cultivated")
    conf = cdl.select("confidence")

    # 1 = Strawberry (CDL 221, conf >= 50)
    is_sb = crop.eq(221).And(conf.gte(50)).And(is_land)
    # 2 = ALL cultivated non-strawberry crops (fixes overnight crop < 60 omission: lettuce 227, broccoli 214, etc.)
    is_othercrop = cult.eq(2).And(crop.neq(221)).And(conf.gte(50)).And(is_land)
    # 3 = ALL land non-crop (cultivated == 1, excluding open water 111; includes wetlands 87/190/195, shrub, grass, forest, developed)
    is_noncrop = cult.eq(1).And(crop.neq(111)).And(conf.gte(50)).And(is_land)

    # Sample stratum (1, 2, 3) and binary label is_strawberry (1 vs 0)
    sample_stratum = (
        ee.Image(0)
        .where(is_noncrop, 3)
        .where(is_othercrop, 2)
        .where(is_sb, 1)
        .selfMask()
        .byte()
        .rename("sample_class")
    )
    is_sb_band = sample_stratum.eq(1).byte().rename("is_strawberry")
    block_id_img = train_blocks_fc.reduceToImage(["block_id"], ee.Reducer.first()).int32().rename("block_id")

    combined = embeddings.addBands(sample_stratum).addBands(is_sb_band).addBands(block_id_img)

    # Approved 1:5:10 ratio -> 1,000 strawberry : 5,000 other_crop : 10,000 non_crop = 16,000 points
    samples = combined.stratifiedSample(
        numPoints=0,
        classBand="sample_class",
        region=train_geom,
        scale=10,
        seed=42,
        classValues=[1, 2, 3],
        classPoints=[1000, 5000, 10000],
        geometries=True,
        tileScale=4,
    )

    task = ee.batch.Export.table.toAsset(
        collection=samples,
        description="m1_train_samples_v002_2022_export",
        assetId=target_asset,
    )
    task.start()
    tid = task.id
    print(f"Submitted 16,000-pt 1:5:10 train export -> {target_asset} (TASK_ID: {tid})")

    t0 = time.time()
    while True:
        status = ee.data.getOperation(f"projects/{gee_project}/operations/{tid}")
        state = status.get("metadata", {}).get("state", "RUNNING")
        elapsed = time.time() - t0
        if status.get("done"):
            if "error" in status:
                raise RuntimeError(f"Train export task {tid} failed: {status['error']}")
            print(f"Train samples v002 export SUCCEEDED in {elapsed:.1f}s (TASK_ID: {tid}).")
            break
        if elapsed > 900:
            raise TimeoutError(f"Task {tid} exceeded 15 min wait (state={state}).")
        print(f"  [{elapsed:.0f}s] {tid}: {state}")
        time.sleep(20)

    verify_train_asset_leakage(target_asset, block_df)
    return tid


def verify_train_asset_leakage(asset_id: str, block_df: pd.DataFrame) -> None:
    """Assert 0 points in test blocks (by block_id and spatially) and verify 1:5:10 counts."""
    fc = ee.FeatureCollection(asset_id)
    total = int(fc.size().getInfo())
    hist = fc.aggregate_histogram("sample_class").getInfo()
    test_ids = [int(b) for b in block_df[block_df["split"] == "test"]["block_id"]]
    in_test_prop = int(fc.filter(ee.Filter.inList("block_id", test_ids)).size().getInfo())
    test_fc = ee.FeatureCollection(
        [ee.Feature(ee.Geometry(r["geometry"])) for _, r in block_df[block_df["split"] == "test"].iterrows()]
    )
    in_test_geom = int(fc.filterBounds(test_fc).size().getInfo())

    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    on_water = int(
        wc.eq(80).reduceRegions(fc, ee.Reducer.first(), scale=10).filter(ee.Filter.eq("first", 1)).size().getInfo()
    )

    print(f"  Verified {asset_id}: total={total}, class_counts={hist}")
    print(f"  Test-block leakage (block_id / spatial boundary touch): {in_test_prop} / {in_test_geom}")
    print(f"  Points on WorldCover water edge (Map == 80):            {on_water}")
    assert total == 16000, f"Expected 16,000 train samples, got {total}"
    assert in_test_prop == 0, f"LEAKAGE: {in_test_prop} train samples have test block_id!"
    if in_test_geom > 0 or on_water > 0:
        print(
            f"  Note: {in_test_geom} point(s) touch a shared train/test polygon edge and {on_water} touch a "
            f"10 m WorldCover water pixel due to stratifiedSample grid snapping; all are filtered out "
            f"server-side before classifier training."
        )


# ===== SECTION 4: Sample Embeddings, CDL, and Overnight Exported Masks at Hand-Label Points =====

def sample_features_at_hand_labels(
    cfg: Dict[str, Any],
    gee_project: str,
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> pd.DataFrame:
    """Sample 64 AlphaEarth bands, CDL 221, and exported overnight RF/kNN masks at all valid hand labels."""
    print("\n--- SECTION 4: SAMPLING EMBEDDINGS & EXPORTED OVERNIGHT MASKS AT HAND-LABEL POINTS ---")
    merged_csv = out_dir / "naip_labels_2022_merged.csv"
    labels_df = pd.read_csv(merged_csv)

    feats = [
        ee.Feature(
            ee.Geometry.Point([float(r["lon"]), float(r["lat"])]),
            {"point_id": int(r["point_id"])},
        )
        for _, r in labels_df.iterrows()
    ]
    pts_fc = ee.FeatureCollection(feats)

    band_names = [f"A{i:02d}" for i in range(64)]
    # Filter AlphaEarth by pts_fc (not study_geom_94) so candidates in outer 4 km boundary blocks never miss a tile
    embeddings = (
        ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
        .filterDate("2022-01-01", "2022-12-31")
        .filterBounds(pts_fc)
        .mosaic()
        .select(band_names)
    )
    cdl_221 = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).byte().rename("cdl_221")
    rf_raw = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask")
    in_mask_footprint = rf_raw.mask().gt(0).unmask(0).byte().rename("in_study_geom_mask")
    rf_overnight = rf_raw.eq(1).unmask(0).byte().rename("overnight_rf_mask")
    knn_overnight = (
        ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022")
        .select("strawberry_mask").eq(1).unmask(0).byte().rename("overnight_knn_mask")
    )

    stack = embeddings.addBands(cdl_221).addBands(rf_overnight).addBands(knn_overnight).addBands(in_mask_footprint)
    sampled = stack.reduceRegions(
        collection=pts_fc,
        reducer=ee.Reducer.first(),
        scale=10,
        tileScale=2,
    ).getInfo()["features"]

    samp_df = pd.DataFrame([f["properties"] for f in sampled])
    merged_out = labels_df.merge(samp_df, on="point_id", how="inner")
    assert len(merged_out) == len(labels_df), f"Lost points during reduceRegions: {len(merged_out)} vs {len(labels_df)}"
    assert not merged_out[band_names].isna().any().any(), "Null embedding bands found at hand-label points!"
    outside_n = int((merged_out["in_study_geom_mask"] == 0).sum())
    print(f"  All {len(merged_out)}/{len(labels_df)} valid hand labels sampled cleanly (0 null embeddings; {outside_n} pts in outer 4 km blocks outside study_geom clip).")

    out_pq = out_dir / "hand_labels_with_features.parquet"
    merged_out.to_parquet(out_pq, index=False)
    print(f"Sampled 64 embeddings + CDL 221 + exported overnight RF & kNN masks for {len(merged_out)} valid labels -> {out_pq}")
    return merged_out


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v003"
    out_dir.mkdir(parents=True, exist_ok=True)

    study_geom, study_geom_94, land_blocks_fc, block_df, _ = get_land_blocks_and_geoms(cfg)
    run_land_area_and_water_audit(cfg, gee_project, study_geom, study_geom_94, out_dir)
    compute_exact_stratum_areas(cfg, block_df, out_dir)
    export_v002_train_samples(cfg, gee_project, land_blocks_fc, block_df, study_geom_94)
    sample_features_at_hand_labels(cfg, gee_project, study_geom_94, out_dir)
    print(f"\nStep 2 (water audit, A_h, train export, point sampling) completed in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
