"""Module 1 Step 8a: Merge NAIP Hand-Label Batches (b01-b06) into naip_labels_2022.

Purpose:
    Loads all 6 Earth Engine hand-label batch assets (naip_labels_2022_b01 through b06),
    deduplicates by point_id keeping the latest label (by batch number and timestamp),
    validates every point_id and block_id against m1_candidates_2022, assigns split strictly
    by block_id (from blocks_summary.csv: 189 test / 71 train), attaches Monterey Bay open-ocean
    shoreline distance and unified distance band, drops 'unsure' labels, and exports the
    merged clean FeatureCollection to projects/<GEE_PROJECT_ID>/assets/hidden_heat/naip_labels_2022.

Inputs:
    - Earth Engine assets: naip_labels_2022_b01..b06, m1_candidates_2022.
    - outputs/m1_fields/v001/benchmark/blocks_summary.csv.
    - outputs/m1_fields/v002/benchmark/block_land_fraction.csv.

Outputs:
    - Earth Engine asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/naip_labels_2022
    - outputs/m1_fields/v003/naip_labels_2022_merged.csv (valid labels + split + distance band; no CDL strata)
    - outputs/m1_fields/v003/naip_labels_2022_summary.csv

How to run:
    .venv\\Scripts\\python src/m1_fields/07_merge_labels.py

TDD Section:
    Implements §4.2 Module 1 Step 0 -> Step 8 hand-label consolidation.
"""

import ast
import sys
import time
from pathlib import Path
from typing import Dict, List

import ee
import pandas as pd

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import ZONE_LABELS, ZONE_ORDER, sample_distance_to_coast_km


# ===== SECTION 1: Load & Deduplicate Batches b01-b06 =====

def load_and_merge_batches(gee_project: str) -> pd.DataFrame:
    """Load naip_labels_2022_b01..b06 and deduplicate by point_id keeping latest."""
    rows = []
    print("--- ITEM 1: MERGING naip_labels_2022_b01..b06 ---")
    for bnum in range(1, 7):
        asset_id = f"projects/{gee_project}/assets/hidden_heat/naip_labels_2022_b{bnum:02d}"
        fc = ee.FeatureCollection(asset_id)
        feats = fc.getInfo()["features"]
        print(f"  Batch b{bnum:02d} ({asset_id}): {len(feats)} features")
        for f in feats:
            p = f["properties"]
            coords = f.get("geometry", {}).get("coordinates", [None, None])
            lon = float(p["lon"]) if p.get("lon") is not None else float(coords[0])
            lat = float(p["lat"]) if p.get("lat") is not None else float(coords[1])
            rows.append(
                {
                    "batch_num": bnum,
                    "point_id": int(p["point_id"]),
                    "block_id": int(p["block_id"]),
                    "lon": lon,
                    "lat": lat,
                    "class": str(p["class"]).strip().lower(),
                    "class_code": int(p["class_code"]) if p.get("class_code") is not None else -1,
                    "labeler_notes": str(p.get("labeler_notes") or ""),
                    "timestamp": str(p.get("timestamp") or ""),
                }
            )

    raw_df = pd.DataFrame(rows)
    print(f"Total raw rows across b01-b06 before dedup: {len(raw_df)}")

    # Deduplicate by point_id keeping the latest (highest batch_num, then latest timestamp)
    dedup_df = (
        raw_df.sort_values(["point_id", "batch_num", "timestamp"], ascending=[True, True, True])
        .drop_duplicates(subset=["point_id"], keep="last")
        .sort_values("point_id")
        .reset_index(drop=True)
    )
    print(f"Total unique point_ids after dedup:         {len(dedup_df)}")
    return dedup_df


# ===== SECTION 2: Validate Against m1_candidates_2022 & Attach Block Split / Distance Band =====

def validate_and_enrich(dedup_df: pd.DataFrame, gee_project: str, cfg: dict) -> pd.DataFrame:
    """Assert every point_id exists in m1_candidates_2022, assign split by block_id, add distance band."""
    cand_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_candidates_2022")
    cand_feats = cand_fc.getInfo()["features"]
    cand_map = {
        int(f["properties"]["point_id"]): int(f["properties"]["block_id"])
        for f in cand_feats
    }

    unknown_ids = set(dedup_df["point_id"]) - set(cand_map.keys())
    missing_ids = set(cand_map.keys()) - set(dedup_df["point_id"])
    print(f"Candidate ID verification vs m1_candidates_2022 (n={len(cand_map)}):")
    print(f"  Unknown point_ids (not in m1_candidates_2022): {len(unknown_ids)}")
    print(f"  Unlabeled candidates remaining:                {len(missing_ids)}")
    assert len(unknown_ids) == 0, f"Found unknown point_ids not in m1_candidates_2022: {unknown_ids}"

    block_mismatches = sum(
        1 for _, r in dedup_df.iterrows() if cand_map[int(r["point_id"])] != int(r["block_id"])
    )
    print(f"  point_id -> block_id mismatches:               {block_mismatches}")
    assert block_mismatches == 0, f"Found {block_mismatches} block_id mismatches!"

    # Canonical train/test split strictly by block_id from blocks_summary.csv (approved: 189 test / 71 train)
    bs_path = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "blocks_summary.csv"
    bs_df = pd.read_csv(bs_path)
    block_to_split: Dict[int, str] = {}
    for _, r in bs_df.iterrows():
        for bid in ast.literal_eval(r["list"]):
            block_to_split[int(bid)] = str(r["split"])

    dedup_df["split"] = dedup_df["block_id"].map(block_to_split)
    assert not dedup_df["split"].isna().any(), "Some block_ids missing from blocks_summary.csv!"

    # Assert zero labels fall in the 14 >90%-water blocks
    lf_path = Path(_project_root) / "outputs" / "m1_fields" / "v002" / "benchmark" / "block_land_fraction.csv"
    lf_df = pd.read_csv(lf_path)
    water_blocks = set(lf_df[lf_df["water_fraction_study_area"] > 0.90]["block_id"].astype(int))
    in_water_blocks = int(dedup_df["block_id"].isin(water_blocks).sum())
    print(f"  Labels in 14 excluded >90%-water blocks:       {in_water_blocks}")
    assert in_water_blocks == 0, f"Found {in_water_blocks} labels inside water-only blocks!"

    # Attach open-ocean shoreline distance and unified distance band via src/common/zones.py
    pts = [
        {"id": int(r["point_id"]), "longitude": float(r["lon"]), "latitude": float(r["lat"])}
        for _, r in dedup_df.iterrows()
    ]
    dist_df = sample_distance_to_coast_km(pts, cfg)
    dist_df["point_id"] = dist_df["id"].astype(int)
    dedup_df = dedup_df.merge(
        dist_df[["point_id", "distance_to_coast_km", "zone", "zone_label"]],
        on="point_id",
        how="left",
    )
    return dedup_df


# ===== SECTION 3: Drop Unsure, Report Cross-Tabs & Export Merged Asset =====

def export_merged_asset(valid_df: pd.DataFrame, gee_project: str) -> str:
    """Export merged valid (non-unsure) hand labels to EE asset naip_labels_2022."""
    target_asset = f"projects/{gee_project}/assets/hidden_heat/naip_labels_2022"
    try:
        ee.data.getAsset(target_asset)
        print(f"Asset {target_asset} already exists; skipping re-export.")
        return "ALREADY_EXISTS"
    except Exception:
        pass

    features: List[ee.Feature] = []
    for _, r in valid_df.iterrows():
        geom = ee.Geometry.Point([float(r["lon"]), float(r["lat"])])
        features.append(
            ee.Feature(
                geom,
                {
                    "point_id": int(r["point_id"]),
                    "block_id": int(r["block_id"]),
                    "lon": float(r["lon"]),
                    "lat": float(r["lat"]),
                    "class": str(r["class"]),
                    "is_strawberry": int(r["class"] == "strawberry"),
                    "split": str(r["split"]),
                    "zone": str(r["zone"]),
                    "distance_to_coast_km": float(r["distance_to_coast_km"]),
                    "labeler_notes": str(r["labeler_notes"]),
                    "source_batch": int(r["batch_num"]),
                },
            )
        )

    out_fc = ee.FeatureCollection(features)
    task = ee.batch.Export.table.toAsset(
        collection=out_fc,
        description="naip_labels_2022_merged_export",
        assetId=target_asset,
    )
    task.start()
    tid = task.id
    print(f"Submitted merged labels export -> {target_asset} (TASK_ID: {tid})")

    t0 = time.time()
    while True:
        status = ee.data.getOperation(f"projects/{gee_project}/operations/{tid}")
        state = status.get("metadata", {}).get("state", "RUNNING")
        if status.get("done"):
            if "error" in status:
                raise RuntimeError(f"Export task {tid} failed: {status['error']}")
            print(f"Merged asset export SUCCEEDED in {time.time() - t0:.1f}s (TASK_ID: {tid}).")
            return tid
        if time.time() - t0 > 300:
            print(f"Task {tid} still {state} after 5 min; continuing.")
            return tid
        time.sleep(10)


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v003"
    out_dir.mkdir(parents=True, exist_ok=True)

    dedup_df = load_and_merge_batches(gee_project)
    enriched_df = validate_and_enrich(dedup_df, gee_project, cfg)

    # Report unsure dropped
    unsure_df = enriched_df[enriched_df["class"] == "unsure"]
    valid_df = enriched_df[enriched_df["class"] != "unsure"].copy().reset_index(drop=True)
    valid_df["is_strawberry"] = (valid_df["class"] == "strawberry").astype(int)

    print(f"\nUnsure labels dropped: {len(unsure_df)} total ({unsure_df['split'].value_counts().to_dict()})")
    print(f"Valid labels retained: {len(valid_df)} total ({valid_df['split'].value_counts().to_dict()})")

    # Cross-tab: class x split x distance band
    print("\nValid label counts by class x split x distance band:")
    ct = pd.crosstab(
        [valid_df["split"], valid_df["zone"]],
        valid_df["class"],
        margins=True,
        margins_name="Total",
    )
    print(ct.to_string())

    # Also print compact split x class summary
    print("\nValid label counts by split x class:")
    print(pd.crosstab(valid_df["split"], valid_df["class"], margins=True, margins_name="Total").to_string())

    # Save local CSVs (contains only Denise's hand labels + spatial metadata, zero CDL strata)
    merged_csv = out_dir / "naip_labels_2022_merged.csv"
    valid_df.to_csv(merged_csv, index=False)
    ct.to_csv(out_dir / "naip_labels_2022_crosstab.csv")
    print(f"\nSaved valid merged labels ({len(valid_df)} rows) to: {merged_csv}")

    export_merged_asset(valid_df, gee_project)
    print(f"Step 1 completed in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
