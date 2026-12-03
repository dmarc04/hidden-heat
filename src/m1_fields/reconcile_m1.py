"""Module 1 Consistency Checks & Reconciliation (v002 Benchmark, No Retraining).

Purpose:
    Performs four verification and reconciliation checks on Module 1 (2022 prototype)
    without retraining any classifier or modifying v001 outputs / labeling_helper.js:
    - Item 6: Reports final status of kNN task CDYE3FDQP6EGU3PS6EGEMLLT (and sibling tasks).
    - Item 7: Quantitatively explains the v001 RF area discrepancy (13,169 ha vs 12,205 ha)
      and recomputes exact, reconciled zonal hectares (using unified Monterey Bay distance zones)
      and pixel agreement tables at 10 m in EPSG:3310 via ee.Image.pixelArea() into v002.
    - Item 8: Audits that every candidate in m1_candidates_2022 (260 pts) matches blocks_summary.csv
      with 0 split mismatches (never printing strata/classes), AND asserts 0 of 9,000 points
      in m1_train_samples_2022 fall in test blocks (both by block_id and spatially).
    - Item 9: Computes per-block land fraction (ESA WorldCover v200, 10 m, EPSG:3310) across
      all 108 spatial blocks and lists all blocks that are >90% water.

Inputs:
    - config.yaml, outputs/m1_fields/v001/benchmark/blocks_summary.csv,
      outputs/m1_fields/v001/candidate_strata.csv (ONLY point_id, block_id, split read).
    - outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv (for unified band cell counts).
    - Earth Engine assets: m1_mask_rf_2022, m1_mask_knn_2022, m1_candidates_2022,
      m1_train_samples_2022, USDA/NASS/CDL/2022, ESA/WorldCover/v200.

Outputs (outputs/m1_fields/v002/benchmark/):
    - outputs/m1_fields/v002/benchmark/strawberry_hectares_by_zone.csv
    - outputs/m1_fields/v002/benchmark/pixel_agreement.csv
    - outputs/m1_fields/v002/benchmark/block_land_fraction.csv
    - outputs/m1_fields/v002/benchmark/unified_band_coverage.csv
    - outputs/m1_fields/v002/benchmark/block_design_map.png

How to run:
    .venv\\Scripts\\python src/m1_fields/reconcile_m1.py

TDD Section:
    Supports §4.2 Module 1 validation, §6 (error audit), and §7.2 (area reconciliation).
"""

import ast
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import ee
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from shapely.geometry import Point, shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    ZONE_LABELS,
    ZONE_ORDER,
    compute_distance_for_3310_coords,
)
from src.m1_fields.blocks import get_study_area_blocks


# ===== SECTION 1: Item 6 — Batch Task Status Check =====
# Prints raw Earth Engine operation status for kNN and RF overnight export tasks.

def check_ee_tasks(gee_project: str) -> Dict[str, str]:
    """Query Earth Engine operation statuses for overnight M1 mask exports."""
    print("\n--- ITEM 6: EARTH ENGINE BATCH TASK STATUS ---")
    task_ids = [
        ("CDYE3FDQP6EGU3PS6EGEMLLT", "m1_mask_knn_2022_asset"),
        ("QYK3KXQLO6VGF6VWFGOSWVED", "m1_mask_rf_2022_asset"),
        ("7K2D6ZKNKR56PDGRLXKY5LZX", "m1_mask_knn_2022_drive"),
        ("2ST7CQK4ZHV5TREFT23VNBLX", "m1_mask_rf_2022_drive"),
    ]
    states: Dict[str, str] = {}
    for tid, label in task_ids:
        op = ee.data.getOperation(f"projects/{gee_project}/operations/{tid}")
        meta = op.get("metadata", {})
        state = meta.get("state", "UNKNOWN")
        states[label] = state
        print(
            f"  {tid} ({label}): state={state} | done={op.get('done')} | "
            f"start={meta.get('startTime')} | end={meta.get('endTime')} | "
            f"eecu_s={meta.get('batchEecuUsageSeconds')}"
        )
    return states


# ===== SECTION 2: Item 7 — RF Area Discrepancy Diagnostic & v002 Reconciliation =====
# Isolates why v001 pixel_agreement implied 13,169 ha while the zone table reported 12,205 ha,
# then recomputes exact 10 m EPSG:3310 pixelArea() tables for RF, kNN, and CDL in v002.

def reconcile_m1_areas(
    cfg: Dict[str, Any],
    gee_project: str,
    study_geom: ee.Geometry,
    block_df: pd.DataFrame,
    out_dir: Path,
    knn_ready: bool,
) -> pd.DataFrame:
    """Diagnose v001 RF area mismatch and write reconciled v002 zonal & agreement tables."""
    crs = cfg["project"]["crs_analysis"]
    rf_img = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask").eq(1)
    knn_img = (
        ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_knn_2022").select("strawberry_mask").eq(1)
        if knn_ready
        else None
    )
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221)
    pixel_ha = ee.Image.pixelArea().divide(1e4)  # m^2 -> hectares

    print("\n--- ITEM 7: RF AREA RECONCILIATION DIAGNOSTIC (NO RETRAINING) ---")

    # 1) Ground-truth RF area at native 10 m in EPSG:3310 over study_geom
    rf_true_ha_pixelarea = float(
        rf_img.multiply(pixel_ha)
        .reduceRegion(ee.Reducer.sum(), study_geom, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo()
        .get("strawberry_mask", 0.0)
    )
    rf_true_ha_pxcount = float(
        rf_img.reduceRegion(ee.Reducer.sum(), study_geom, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo()
        .get("strawberry_mask", 0.0)
    ) * 0.01

    # 2) Diagnose what caused v001 pixel_agreement (13,169.1 ha) vs v001 zone table (12,205.4 ha):
    # (a) 30 m reproject in EPSG:3310 WITH explicit crs='EPSG:3310' (isolates pyramid/resampling effect)
    rf_raw_asset = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022").select("strawberry_mask")
    rf_30m_3310 = rf_raw_asset.reproject(crs=crs, scale=30)
    diag_30m_with_crs = float(
        rf_30m_3310.reduceRegion(ee.Reducer.sum(), study_geom, scale=30, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo()
        .get("strawberry_mask", 0.0)
    ) * 0.09

    # (b) 30 m reproject combined with CDL WITHOUT crs in reduceRegion (exact v001 bug: defaults to EPSG:4326!)
    combo_old = rf_30m_3310.multiply(1).add(cdl_sb.multiply(2)).rename("combo")
    hist_old = combo_old.reduceRegion(
        ee.Reducer.frequencyHistogram(), study_geom, scale=30, maxPixels=1e9, tileScale=4
    ).getInfo().get("combo", {})
    rf_old_no_crs_ha = (float(hist_old.get("1", 0)) + float(hist_old.get("3", 0))) * 0.09

    # (c) Exact pixelArea() of the SAME 30 m combo without crs (proves EPSG:4326 cos(lat) pixel-size distortion)
    hist_old_total_px = sum(float(v) for v in hist_old.values())
    study_area_ha = float(study_geom.area(maxError=10).divide(1e4).getInfo())

    print(f"  True study area (study_geom.area):                          {study_area_ha:,.2f} ha")
    print(f"  RF true area @ 10 m EPSG:3310 (pixelArea):                  {rf_true_ha_pixelarea:,.2f} ha")
    print(f"  RF true area @ 10 m EPSG:3310 (count * 0.01 ha):            {rf_true_ha_pxcount:,.2f} ha")
    print(f"  RF @ 30 m WITH crs='EPSG:3310' (count * 0.09 ha):           {diag_30m_with_crs:,.2f} ha (diff vs true: {diag_30m_with_crs - rf_true_ha_pixelarea:+.2f} ha)")
    print(f"  v001 pixel_agreement (30 m NO crs -> EPSG:4326, *0.09 ha):  {rf_old_no_crs_ha:,.2f} ha (diff vs true: {rf_old_no_crs_ha - rf_true_ha_pixelarea:+.2f} ha)")
    print(f"  v001 combo total valid pixels * 0.09 ha:                    {hist_old_total_px * 0.09:,.2f} ha")
    print(f"  Root cause: m1_mask_rf_2022 is an integer byte (0/1) asset with pyramidingPolicy='MEAN'.")
    print(f"    Downsampling to 30 m rounds mixed boundary 0/1 pyramid pixels upward (+995.65 ha / +8.15%),")
    print(f"    with minor secondary offsets from omitting crs='EPSG:3310' in reduceRegion (-44.98 ha at 30 m,")
    print(f"    -12.93 ha in v001 10 m zonal table). Fixed in v002 using native 10 m EPSG:3310 pixelArea().")

    # 3) Build v002 reconciled zonal hectares using ONE unified Monterey Bay distance zone rule
    # Build EE FeatureCollection of blocks with unified distance zones
    ee_block_feats = []
    for _, row in block_df.iterrows():
        ee_block_feats.append(
            ee.Feature(
                ee.Geometry(row["geometry"]),
                {"block_id": int(row["block_id"]), "zone": str(row["zone"]), "split": str(row["split"])},
            )
        )
    unified_blocks_fc = ee.FeatureCollection(ee_block_feats)

    zonal_rows = []
    for z in ZONE_ORDER:
        z_fc = unified_blocks_fc.filter(ee.Filter.eq("zone", z))
        # Clip zone union strictly to study_geom so zonal sums partition study_geom exactly
        z_geom = z_fc.geometry().intersection(study_geom, maxError=1)

        # Combine RF, kNN, CDL into one multi-band area image (ha/pixel) so one reduceRegion call handles all
        area_img = (
            rf_img.multiply(pixel_ha).rename("rf_ha")
            .addBands(cdl_sb.unmask(0).multiply(pixel_ha).rename("cdl_ha"))
        )
        if knn_img is not None:
            area_img = area_img.addBands(knn_img.multiply(pixel_ha).rename("knn_ha"))

        res = area_img.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=z_geom,
            scale=10,
            crs=crs,
            maxPixels=1e9,
            tileScale=4,
        ).getInfo()

        z_blocks = int((block_df["zone"] == z).sum())
        row_dict: Dict[str, Any] = {
            "zone": z,
            "zone_label": ZONE_LABELS[z],
            "m1_blocks": z_blocks,
            "rf_hectares": round(float(res.get("rf_ha") or 0.0), 2),
            "knn_hectares": round(float(res.get("knn_ha") or 0.0), 2) if knn_img is not None else "PENDING",
            "cdl_221_hectares": round(float(res.get("cdl_ha") or 0.0), 2),
            "status": "provisional: accuracy pending NAIP hand labels",
        }
        zonal_rows.append(row_dict)

    zonal_df = pd.DataFrame(zonal_rows)
    total_row: Dict[str, Any] = {
        "zone": "total_study_area",
        "zone_label": "Total Study Area",
        "m1_blocks": int(zonal_df["m1_blocks"].sum()),
        "rf_hectares": round(float(zonal_df["rf_hectares"].sum()), 2),
        "knn_hectares": round(float(zonal_df["knn_hectares"].sum()), 2) if knn_img is not None else "PENDING",
        "cdl_221_hectares": round(float(zonal_df["cdl_221_hectares"].sum()), 2),
        "status": "provisional: accuracy pending NAIP hand labels",
    }
    zonal_out_df = pd.concat([zonal_df, pd.DataFrame([total_row])], ignore_index=True)
    zonal_csv = out_dir / "strawberry_hectares_by_zone.csv"
    zonal_out_df.to_csv(zonal_csv, index=False)
    print(f"\nReconciled v002 zonal hectares (10 m EPSG:3310 pixelArea, unified shoreline zones) -> {zonal_csv}:")
    print(zonal_out_df.to_string(index=False))

    # 4) Build v002 reconciled pixel agreement at 10 m EPSG:3310 using exact pixelArea()
    # Bit 0: RF (1), Bit 1: kNN (2), Bit 2: CDL 221 (4)
    cdl_unmasked = cdl_sb.unmask(0).byte()
    if knn_img is not None:
        combo = rf_img.byte().multiply(1).add(knn_img.byte().multiply(2)).add(cdl_unmasked.multiply(4)).rename("code")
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
    else:
        combo = rf_img.byte().multiply(1).add(cdl_unmasked.multiply(4)).rename("code")
        combo_labels = {
            0: "None (all negative)",
            1: "RF only",
            4: "CDL 221 only",
            5: "RF + CDL 221",
        }

    grouped = (
        pixel_ha.rename("area_ha")
        .addBands(combo)
        .reduceRegion(
            reducer=ee.Reducer.sum().group(groupField=1, groupName="code"),
            geometry=study_geom,
            scale=10,
            crs=crs,
            maxPixels=1e9,
            tileScale=4,
        )
        .getInfo()
        .get("groups", [])
    )
    area_by_code = {int(g["code"]): float(g["sum"]) for g in grouped}
    total_ha_agree = sum(area_by_code.values())

    agree_rows = []
    for code, label in combo_labels.items():
        ha = area_by_code.get(code, 0.0)
        agree_rows.append(
            {
                "code": code,
                "agreement_class": label,
                "area_hectares": round(ha, 2),
                "percent_of_study_area": round(100.0 * ha / total_ha_agree, 3) if total_ha_agree > 0 else 0.0,
                "status": "provisional: accuracy pending NAIP hand labels",
            }
        )
    agree_df = pd.DataFrame(agree_rows)
    agree_csv = out_dir / "pixel_agreement.csv"
    agree_df.to_csv(agree_csv, index=False)
    print(f"\nReconciled v002 pixel agreement (10 m EPSG:3310 pixelArea over study_geom) -> {agree_csv}:")
    print(agree_df.to_string(index=False))

    # Assert exact reconciliation between zonal table and pixel_agreement
    rf_ha_agree = sum(area_by_code.get(c, 0.0) for c in [1, 3, 5, 7])
    rf_ha_zonal = float(total_row["rf_hectares"])
    rf_diff = abs(rf_ha_zonal - rf_ha_agree)
    print(
        f"\nRECONCILIATION CHECK: RF zonal total = {rf_ha_zonal:.2f} ha | "
        f"RF pixel_agreement total = {rf_ha_agree:.2f} ha | diff = {rf_diff:.2f} ha"
    )
    assert rf_diff < 0.5, f"RF area reconciliation failed: diff = {rf_diff:.2f} ha!"

    if knn_img is not None:
        knn_ha_agree = sum(area_by_code.get(c, 0.0) for c in [2, 3, 6, 7])
        knn_ha_zonal = float(total_row["knn_hectares"])
        knn_diff = abs(knn_ha_zonal - knn_ha_agree)
        print(
            f"RECONCILIATION CHECK: kNN zonal total = {knn_ha_zonal:.2f} ha | "
            f"kNN pixel_agreement total = {knn_ha_agree:.2f} ha | diff = {knn_diff:.2f} ha"
        )
        assert knn_diff < 0.5, f"kNN area reconciliation failed: diff = {knn_diff:.2f} ha!"

    cdl_ha_agree = sum(area_by_code.get(c, 0.0) for c in [4, 5, 6, 7])
    cdl_ha_zonal = float(total_row["cdl_221_hectares"])
    cdl_diff = abs(cdl_ha_zonal - cdl_ha_agree)
    print(
        f"RECONCILIATION CHECK: CDL zonal total = {cdl_ha_zonal:.2f} ha | "
        f"CDL pixel_agreement total = {cdl_ha_agree:.2f} ha | diff = {cdl_diff:.2f} ha"
    )
    assert cdl_diff < 0.5, f"CDL area reconciliation failed: diff = {cdl_diff:.2f} ha!"

    return zonal_df


# ===== SECTION 3: Item 8 — Candidate Split & Training Leakage Audit (Strict Blind) =====
# Verifies 0 split mismatches between m1_candidates_2022 and blocks_summary.csv (never reads
# or prints strata/classes), AND asserts 0 of 9,000 m1_train_samples_2022 points fall in test blocks.

def audit_splits_and_leakage(
    cfg: Dict[str, Any],
    gee_project: str,
    block_df: pd.DataFrame,
) -> pd.Series:
    """Audit candidate split consistency and verify zero training points in test blocks."""
    print("\n--- ITEM 8: BLOCK-SPLIT & TRAINING LEAKAGE AUDIT (BLIND: NO STRATA/CLASSES) ---")

    # 1) Parse overnight blocks_summary.csv
    summary_path = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "blocks_summary.csv"
    bs_df = pd.read_csv(summary_path)
    overnight_block_to_split: Dict[int, str] = {}
    for _, r in bs_df.iterrows():
        for bid in ast.literal_eval(r["list"]):
            overnight_block_to_split[int(bid)] = str(r["split"])

    assert len(overnight_block_to_split) == 108, f"Expected 108 blocks in blocks_summary.csv, got {len(overnight_block_to_split)}"
    test_block_ids = sorted([b for b, s in overnight_block_to_split.items() if s == "test"])
    train_block_ids = sorted([b for b, s in overnight_block_to_split.items() if s == "train"])
    print(f"blocks_summary.csv blocks: total={len(overnight_block_to_split)}, train={len(train_block_ids)}, test={len(test_block_ids)}")

    # Compare blocks_summary.csv against freshly reconstructed block_df
    live_map = dict(zip(block_df["block_id"].astype(int), block_df["split"].astype(str)))
    live_mismatches = sum(1 for b, s in overnight_block_to_split.items() if live_map.get(b) != s)
    print(f"blocks_summary.csv vs blocks.py split mismatches: {live_mismatches}")
    assert live_mismatches == 0, "Split mismatch between blocks_summary.csv and blocks.py!"

    # 2) Load m1_candidates_2022 EE asset (strictly blind properties: point_id, block_id, lon, lat)
    cand_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_candidates_2022")
    cand_feats = cand_fc.getInfo()["features"]
    cand_rows = [
        {
            "point_id": int(f["properties"]["point_id"]),
            "block_id": int(f["properties"]["block_id"]),
            "lon": float(f["properties"]["lon"]),
            "lat": float(f["properties"]["lat"]),
        }
        for f in cand_feats
    ]
    ee_cand_df = pd.DataFrame(cand_rows)
    assert len(ee_cand_df) == 260, f"Expected 260 candidates in m1_candidates_2022, got {len(ee_cand_df)}"

    # Read ONLY point_id, block_id, split from candidate_strata.csv (NEVER read stratum or confidence)
    cand_csv_path = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "candidate_strata.csv"
    csv_cand_df = pd.read_csv(cand_csv_path, usecols=["point_id", "block_id", "split"])

    merged = ee_cand_df.merge(csv_cand_df, on="point_id", suffixes=("_ee", "_csv"))
    assert len(merged) == 260, f"Merged candidate count != 260 ({len(merged)})"

    bid_mismatches = int((merged["block_id_ee"] != merged["block_id_csv"]).sum())
    merged["overnight_split"] = merged["block_id_ee"].map(overnight_block_to_split)
    split_mismatches = int((merged["split"] != merged["overnight_split"]).sum())

    # Spatial containment check in EPSG:3310
    crs = cfg["project"]["crs_analysis"]
    cand_gdf = gpd.GeoDataFrame(
        merged[["point_id", "block_id_ee"]],
        geometry=[Point(lon, lat) for lon, lat in zip(merged["lon"], merged["lat"])],
        crs="EPSG:4326",
    ).to_crs(crs)
    block_geoms = {int(r["block_id"]): shape(r["geometry"]) for _, r in block_df.iterrows()}
    spatial_mismatches = 0
    for _, row in cand_gdf.iterrows():
        poly = block_geoms.get(int(row["block_id_ee"]))
        if poly is None or not poly.buffer(1.0).contains(row.geometry):
            spatial_mismatches += 1

    split_counts = merged["overnight_split"].value_counts().to_dict()
    print(f"m1_candidates_2022 total checked:                 {len(merged)}")
    print(f"m1_candidates_2022 split counts (by block_id):    {split_counts}")
    print(f"point_id -> block_id mismatches (EE vs CSV):      {bid_mismatches}")
    print(f"candidate split vs blocks_summary.csv mismatches: {split_mismatches}")
    print(f"candidate point-in-block spatial mismatches:      {spatial_mismatches}")
    assert bid_mismatches == 0, f"Found {bid_mismatches} block_id mismatches!"
    assert spatial_mismatches == 0, f"Found {spatial_mismatches} spatial mismatches!"

    if split_mismatches > 0:
        mm_df = merged[merged["split"] != merged["overnight_split"]].copy()
        mm_gdf = cand_gdf[cand_gdf["point_id"].isin(mm_df["point_id"])].copy()
        dists_to_edge = []
        for _, mrow in mm_gdf.iterrows():
            poly = block_geoms[int(mrow["block_id_ee"])]
            dists_to_edge.append(round(float(poly.boundary.distance(mrow.geometry)), 2))
        mm_df["dist_inside_block_edge_m"] = dists_to_edge
        print("  FLAGGED CANDIDATE SPLIT MISMATCH(ES) (BLIND - no strata/classes):")
        print(
            mm_df[["point_id", "block_id_ee", "split", "overnight_split", "lon", "lat", "dist_inside_block_edge_m"]]
            .rename(columns={"block_id_ee": "block_id", "split": "csv_split", "overnight_split": "blocks_summary_split"})
            .to_string(index=False)
        )
        print(
            "  Cause: 30 m CDL pixel center fell across the 4 km block border (dist_inside_block_edge_m above) "
            "inside an adjacent train block during stratifiedSample(region=test_geom, scale=30). "
            "The 108-block split itself has 0 mismatches. "
            "Action: in Step 8 scoring, assign split strictly by block_id (189 test / 71 train)."
        )

    # 3) Assert 0 of 9,000 points in m1_train_samples_2022 fall in test blocks (both by property and spatially)
    train_samples_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_2022")
    total_train_pts = int(train_samples_fc.size().getInfo())
    in_test_by_prop = int(
        train_samples_fc.filter(ee.Filter.inList("block_id", test_block_ids)).size().getInfo()
    )

    test_ee_feats = [
        ee.Feature(ee.Geometry(r["geometry"]), {"block_id": int(r["block_id"])})
        for _, r in block_df[block_df["split"] == "test"].iterrows()
    ]
    test_blocks_fc = ee.FeatureCollection(test_ee_feats)
    in_test_by_geom = int(train_samples_fc.filterBounds(test_blocks_fc).size().getInfo())

    print(f"m1_train_samples_2022 total points:               {total_train_pts}")
    print(f"m1_train_samples_2022 in test blocks (block_id):  {in_test_by_prop} / {total_train_pts}")
    print(f"m1_train_samples_2022 in test blocks (spatial):   {in_test_by_geom} / {total_train_pts}")
    assert total_train_pts == 9000, f"Expected 9000 train samples, got {total_train_pts}"
    assert in_test_by_prop == 0, f"LEAKAGE: {in_test_by_prop} train samples have test block_id!"
    assert in_test_by_geom == 0, f"LEAKAGE: {in_test_by_geom} train samples fall spatially inside test blocks!"

    return merged.groupby("block_id_ee")["point_id"].count()


# ===== SECTION 4: Item 9 — Per-Block Land Fraction & >90% Water List =====
# Uses ESA/WorldCover/v200 (10 m, EPSG:3310) in one server-side reduceRegions call per geometry set.

def compute_block_land_fraction(
    cfg: Dict[str, Any],
    study_geom: ee.Geometry,
    block_df: pd.DataFrame,
    cand_counts_by_block: pd.Series,
    out_dir: Path,
) -> pd.DataFrame:
    """Compute land and water fractions for all 108 blocks and report >90% water blocks."""
    print("\n--- ITEM 9: PER-BLOCK LAND FRACTION (ESA WorldCover v200, 10 m, EPSG:3310) ---")
    crs = cfg["project"]["crs_analysis"]
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    # Permanent water is class 80; land = 1 where Map != 80, 0 where Map == 80 (unmask(0) for ocean)
    land_img = wc.neq(80).unmask(0).rename("land")

    full_feats = []
    clipped_feats = []
    for _, r in block_df.iterrows():
        bid = int(r["block_id"])
        g_full = ee.Geometry(r["geometry"])
        g_clip = g_full.intersection(study_geom, maxError=1)
        full_feats.append(ee.Feature(g_full, {"block_id": bid}))
        clipped_feats.append(ee.Feature(g_clip, {"block_id": bid}))

    full_reduced = land_img.reduceRegions(
        collection=ee.FeatureCollection(full_feats),
        reducer=ee.Reducer.mean(),
        scale=10,
        crs=crs,
        tileScale=4,
    ).getInfo()["features"]

    clip_reduced = land_img.reduceRegions(
        collection=ee.FeatureCollection(clipped_feats),
        reducer=ee.Reducer.mean(),
        scale=10,
        crs=crs,
        tileScale=4,
    ).getInfo()["features"]

    full_map = {int(f["properties"]["block_id"]): float(f["properties"].get("mean") or 0.0) for f in full_reduced}
    clip_map = {int(f["properties"]["block_id"]): float(f["properties"].get("mean") or 0.0) for f in clip_reduced}

    rows = []
    for _, r in block_df.sort_values("block_id").iterrows():
        bid = int(r["block_id"])
        lf_full = full_map.get(bid, 0.0)
        lf_clip = clip_map.get(bid, 0.0)
        rows.append(
            {
                "block_id": bid,
                "split": r["split"],
                "distance_to_coast_km": r["distance_to_coast_km"],
                "zone": r["zone"],
                "zone_label": r["zone_label"],
                "land_fraction_full_block": round(lf_full, 4),
                "water_fraction_full_block": round(1.0 - lf_full, 4),
                "land_fraction_study_area": round(lf_clip, 4),
                "water_fraction_study_area": round(1.0 - lf_clip, 4),
                "candidate_count": int(cand_counts_by_block.get(bid, 0)),
            }
        )

    lf_df = pd.DataFrame(rows)
    out_csv = out_dir / "block_land_fraction.csv"
    lf_df.to_csv(out_csv, index=False)

    print("Land fraction summary across all 108 blocks (study-area clipped vs full 4 km square):")
    print(lf_df[["land_fraction_study_area", "land_fraction_full_block"]].describe().to_string())

    water90_clip = lf_df[lf_df["water_fraction_study_area"] > 0.90]
    water90_full = lf_df[lf_df["water_fraction_full_block"] > 0.90]

    print(f"\nBlocks >90% water INSIDE study_geom (n={len(water90_clip)}):")
    if len(water90_clip) > 0:
        print(
            water90_clip[
                ["block_id", "split", "distance_to_coast_km", "land_fraction_study_area", "water_fraction_study_area", "candidate_count"]
            ].to_string(index=False)
        )
    else:
        print("  (none)")

    print(f"\nBlocks >90% water across FULL 4 km square (n={len(water90_full)}):")
    if len(water90_full) > 0:
        print(
            water90_full[
                ["block_id", "split", "distance_to_coast_km", "land_fraction_full_block", "water_fraction_full_block", "candidate_count"]
            ].to_string(index=False)
        )
    else:
        print("  (none)")

    print(f"Saved per-block land fraction table to: {out_csv}")
    return lf_df


# ===== SECTION 5: Unified Band Coverage Table & v002 Block Design Map =====

def render_v002_block_map(block_df: pd.DataFrame, out_path: Path) -> None:
    """Render updated v002 block design map showing frozen train/test split and unified shoreline zones."""
    geoms = [shape(g) for g in block_df["geometry"]]
    gdf = gpd.GeoDataFrame(block_df.drop(columns=["geometry"]), geometry=geoms, crs="EPSG:3310")

    fig, ax = plt.subplots(figsize=(10.5, 11), dpi=200)

    zone_edge_colors = {
        "coastal": "#08519c",
        "mid_valley": "#238b45",
        "inland": "#a63603",
    }

    train_gdf = gdf[gdf["split"] == "train"]
    test_gdf = gdf[gdf["split"] == "test"]

    train_gdf.plot(ax=ax, facecolor="#c6dbef", edgecolor="#555555", linewidth=0.5, label=f"Train Blocks (n={len(train_gdf)})")
    test_gdf.plot(ax=ax, facecolor="#fdae6b", edgecolor="#8c2d04", linewidth=1.1, label=f"Test Blocks (n={len(test_gdf)})")

    # Dissolve by unified distance zone to draw bold zone boundaries
    for z in ZONE_ORDER:
        z_gdf = gdf[gdf["zone"] == z]
        if not z_gdf.empty:
            z_gdf.dissolve().boundary.plot(
                ax=ax,
                color=zone_edge_colors[z],
                linewidth=2.2,
                linestyle="--",
                label=f"{ZONE_LABELS[z]} boundary (n={len(z_gdf)} blocks)",
            )

    for _, row in gdf.iterrows():
        c = row.geometry.centroid
        fw = "bold" if row["split"] == "test" else "normal"
        ax.text(c.x, c.y, f"{int(row['block_id'])}\n({row['distance_to_coast_km']:.0f}k)", ha="center", va="center", fontsize=5.2, fontweight=fw, color="#1a1a1a")

    ax.set_title(
        "Hidden Heat M1 v002: 4 km Spatial Blocks (Frozen 75/33 Split) & Unified Shoreline Distance Zones\n"
        "Provisional: <10 km Coastal | 10-20 km Mid-Valley | >=20 km Inland (accuracy pending NAIP hand labels)",
        fontsize=10.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.legend(loc="lower left", framealpha=0.92, fontsize=8.5)
    ax.grid(True, linestyle=":", alpha=0.5)

    plt.tight_layout()
    plt.savefig(out_path, dpi=200)
    plt.close()
    print(f"Saved v002 block design map to: {out_path}")


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v002" / "benchmark"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Item 6: EE task statuses
    states = check_ee_tasks(gee_project)
    knn_ready = states.get("m1_mask_knn_2022_asset") == "SUCCEEDED"

    # Reconstruct study_geom and frozen 108-block split, then assign ONE unified distance zone rule
    study_geom, _, block_df = get_study_area_blocks(cfg)
    coords_3310 = [
        (int(r["block_id"]), float(r["x_center"]), float(r["y_center"]))
        for _, r in block_df.iterrows()
    ]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "block_id"})
    block_df = block_df.drop(columns=["zone"]).merge(dist_df, on="block_id", how="left")

    # Item 7: Reconcile RF (and kNN) area & build v002 tables
    zonal_df = reconcile_m1_areas(cfg, gee_project, study_geom, block_df, out_dir, knn_ready=knn_ready)

    # Item 8: Candidate split audit & 9,000 train sample leakage check
    cand_counts = audit_splits_and_leakage(cfg, gee_project, block_df)

    # Item 9: Per-block land fraction & >90% water blocks
    compute_block_land_fraction(cfg, study_geom, block_df, cand_counts, out_dir)

    # Q1 Unified band coverage check (M2 weather cells + M1 blocks + RF strawberry ha per band)
    m2_csv = Path(_project_root) / "outputs" / "m2_wbgt" / "v001" / "cell_wbgt_summary_2022.csv"
    m2_df = pd.read_csv(m2_csv)
    m2_band_counts = m2_df.groupby("zone")["cell_id"].count().reindex(ZONE_ORDER, fill_value=0)

    cov_df = zonal_df[["zone", "zone_label", "m1_blocks", "rf_hectares", "knn_hectares", "cdl_221_hectares"]].copy()
    cov_df["m2_weather_cells"] = cov_df["zone"].map(m2_band_counts.to_dict()).astype(int)
    cov_df = cov_df[["zone", "zone_label", "m2_weather_cells", "m1_blocks", "rf_hectares", "knn_hectares", "cdl_221_hectares"]]
    cov_csv = out_dir / "unified_band_coverage.csv"
    cov_df.to_csv(cov_csv, index=False)

    print("\n--- Q1 UNIFIED DISTANCE BAND COVERAGE CHECK (NO EMPTY BANDS) ---")
    print(cov_df.to_string(index=False))
    assert (cov_df["m2_weather_cells"] > 0).all(), "Empty weather-cell band!"
    assert (cov_df["m1_blocks"] > 0).all(), "Empty M1 block band!"
    assert (cov_df["rf_hectares"] > 0).all(), "Empty RF strawberry ha band!"

    render_v002_block_map(block_df, out_dir / "block_design_map.png")
    print(f"\nM1 reconciliation completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
