"""Module 1 v004 Items 4 & 5: Score DWR 2022 Against NAIP Test Labels & Run 3-Part Diagnostic.

Purpose:
    - Item 4: Scores DWR 2022 strawberry polygons (m1_fields_dwr_2022.geoparquet) at the 183
      valid test-block hand labels via exact point-in-polygon join (EPSG:3310) using the identical
      metrics, bootstrap 95% CIs (B=2000), and generate_candidates.py test-block A_h stratum
      weights from v003, outputting one unified 5-model comparison table alongside the 4 Prompt 2 models.
    - Item 5 (Label-vs-reference diagnostic; does NOT modify any labels; never prints per-point CDL strata):
      5a. Cross-tab of hand-label class x DWR crop class across all 252 valid labels.
      5b. Agreement of DWR strawberry vs CDL 221 at the same 252 valid labels (and 183 test subset).
      5c. Full list of test points where Denise's hand label and DWR disagree on strawberry
          (point_id, lon, lat, my_class, dwr_main_crop, dwr_all_crops, labeler_notes).

Inputs:
    - outputs/m1_fields/v004/m1_fields_dwr_2022.geoparquet
    - outputs/m1_fields/v004/dwr_all_crops_2022.geoparquet
    - outputs/m1_fields/v003/hand_labels_with_features.parquet
    - outputs/m1_fields/v003/test_accuracy_comparison.csv
    - outputs/m1_fields/v003/stratum_areas_Ah.csv
    - outputs/m1_fields/v001/candidate_strata.csv (read ONLY point_id, stratum for aggregate weights)

Outputs (outputs/m1_fields/v004/):
    - outputs/m1_fields/v004/test_accuracy_all_5_models.csv
    - outputs/m1_fields/v004/diag_handlabel_vs_dwr_crosstab.csv
    - outputs/m1_fields/v004/diag_dwr_vs_cdl_at_points.csv
    - outputs/m1_fields/v004/diag_test_disagreements.csv

How to run:
    .venv\\Scripts\\python src/m1_fields/12_score_and_diagnose_dwr.py
"""

import importlib
import sys
from pathlib import Path
from typing import Dict

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import load_config

_m09 = importlib.import_module("src.m1_fields.09_cv_tune_and_score")
compute_unweighted_metrics = _m09.compute_unweighted_metrics
compute_weighted_metrics = _m09.compute_weighted_metrics
bootstrap_unweighted_ci = _m09.bootstrap_unweighted_ci
bootstrap_weighted_ci = _m09.bootstrap_weighted_ci


# Official Dec 2022 DWR Modified Standard Land Use Legend code descriptions
DWR_LEGEND_LABELS: Dict[str, str] = {
    "T20": "T20 (Strawberries)",
    "T19": "T19 (Bush berries)",
    "T30": "T30 (Lettuce/Leafy greens)",
    "T4": "T4 (Cole crops)",
    "T18": "T18 (Misc truck)",
    "T16": "T16 (Flowers/Nursery)",
    "T27": "T27 (Greenhouse)",
    "T10": "T10 (Onions/Garlic)",
    "T9": "T9 (Melons/Squash/Cucumbers)",
    "T6": "T6 (Carrots)",
    "T1": "T1 (Artichokes)",
    "T7": "T7 (Celery)",
    "T8": "T8 (Lettuce)",
    "T14": "T14 (Spinach)",
    "T21": "T21 (Peppers)",
    "T22": "T22 (Broccoli)",
    "T23": "T23 (Cabbage)",
    "T24": "T24 (Cauliflower)",
    "T25": "T25 (Brussels sprouts)",
    "T31": "T31 (Potato/Sweet potato)",
    "T32": "T32 (Tomatoes)",
    "V": "V (Vineyards/Grapes)",
    "D1": "D1 (Apples)",
    "D10": "D10 (Misc deciduous)",
    "D12": "D12 (Almonds)",
    "D13": "D13 (Walnuts)",
    "C": "C (Citrus)",
    "C5": "C5 (Avocados)",
    "C6": "C6 (Olives)",
    "G": "G (Grain & hay)",
    "G6": "G6 (Misc grain & hay)",
    "P": "P (Pasture)",
    "P1": "P1 (Alfalfa)",
    "P3": "P3 (Mixed pasture)",
    "P6": "P6 (Misc grasses)",
    "F10": "F10 (Beans dry)",
    "F11": "F11 (Misc field)",
    "F16": "F16 (Corn/Sorghum)",
    "X": "X (Unclassified fallow)",
    "I": "I (Idle)",
    "I1": "I1 (Idle <3 yr)",
    "I2": "I2 (New land prep)",
    "I4": "I4 (Long-term idle)",
    "YP": "YP (Young perennial)",
    "U": "U (Urban)",
    "S": "S (Semi-agricultural)",
    "UL": "UL (Urban landscape)",
    "UNMAPPED": "Unmapped / Non-Ag (outside DWR ag polygons)",
}


def decode_dwr_code(code: str) -> str:
    """Map raw DWR crop code to human-readable Dec 2022 DWR legend label."""
    c = str(code or "").strip().upper()
    if not c or c in ("NONE", "NAN", "****", "UNMAPPED"):
        return DWR_LEGEND_LABELS["UNMAPPED"]
    return DWR_LEGEND_LABELS.get(c, c)


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    crs = cfg["project"]["crs_analysis"]

    v003_dir = Path(_project_root) / "outputs" / "m1_fields" / "v003"
    v004_dir = Path(_project_root) / "outputs" / "m1_fields" / "v004"

    # Load all 252 valid hand labels (with CDL 221 sampled, NO strata printed)
    labels_df = pd.read_parquet(
        v003_dir / "hand_labels_with_features.parquet",
        columns=["point_id", "block_id", "lon", "lat", "class", "is_strawberry", "split", "zone", "distance_to_coast_km", "labeler_notes", "cdl_221"],
    )
    pts_gdf = gpd.GeoDataFrame(
        labels_df,
        geometry=[Point(lon, lat) for lon, lat in zip(labels_df["lon"], labels_df["lat"])],
        crs="EPSG:4326",
    ).to_crs(crs)

    # Load DWR strawberry polygons & DWR all-crops polygons
    dwr_sb_gdf = gpd.read_parquet(v004_dir / "m1_fields_dwr_2022.geoparquet")
    dwr_all_gdf = gpd.read_parquet(v004_dir / "dwr_all_crops_2022.geoparquet")

    # 1. Exact point-in-polygon join against DWR all-crops (and DWR strawberry flag)
    keep_dwr_cols = ["MAIN_CROP", "CROPTYP1", "CROPTYP2", "CROPTYP3", "CROPTYP4", "SEN_CROP", "EMRG_CROP", "is_dwr_strawberry", "geometry"]
    joined = gpd.sjoin(pts_gdf, dwr_all_gdf[keep_dwr_cols], how="left", predicate="intersects")
    # If any point touches a shared polygon boundary, keep the strawberry polygon first (deterministic)
    joined["is_dwr_strawberry"] = joined["is_dwr_strawberry"].fillna(0).astype(int)
    joined = (
        joined.sort_values(["point_id", "is_dwr_strawberry"], ascending=[True, False])
        .drop_duplicates(subset=["point_id"], keep="first")
        .sort_values("point_id")
        .reset_index(drop=True)
    )

    # Cross-verify against m1_fields_dwr_2022.geoparquet directly
    sb_join = gpd.sjoin(pts_gdf[["point_id", "geometry"]], dwr_sb_gdf[["field_id", "geometry"]], how="left", predicate="intersects")
    sb_pids = set(sb_join.dropna(subset=["field_id"])["point_id"].astype(int))
    joined["dwr_sb_direct"] = joined["point_id"].isin(sb_pids).astype(int)
    assert (joined["is_dwr_strawberry"] == joined["dwr_sb_direct"]).all(), "Mismatch between all-crops T20 flag and strawberry GeoParquet!"

    def _combine_all_crops(r: pd.Series) -> str:
        vals = []
        for col in ["MAIN_CROP", "CROPTYP1", "CROPTYP2", "CROPTYP3", "CROPTYP4", "SEN_CROP", "EMRG_CROP"]:
            v = str(r[col] or "").strip().upper()
            if v and v not in ("NONE", "NAN", "****"):
                vals.append(f"{col}={v}")
        return "; ".join(vals) if vals else "Unmapped / Non-Ag"

    joined["dwr_main_decoded"] = joined["MAIN_CROP"].apply(decode_dwr_code)
    joined["dwr_all_crops"] = joined.apply(_combine_all_crops, axis=1)

    # ===== ITEM 4: Score DWR 2022 at the 183 Valid Test-Block Hand Labels =====
    print("--- ITEM 4: SCORING DWR 2022 ON 183 VALID TEST-BLOCK HAND LABELS (UNIFIED 5-MODEL TABLE) ---")
    strata_key = pd.read_csv(
        Path(_project_root) / "outputs" / "m1_fields" / "v001" / "candidate_strata.csv",
        usecols=["point_id", "stratum"],
    )
    ah_df = pd.read_csv(v003_dir / "stratum_areas_Ah.csv")
    test_ah = ah_df[(ah_df["scope"] == "exact_generate_candidates_blocks") & (ah_df["split"] == "test")].set_index("stratum")
    test_weights = {int(h): float(test_ah.loc[h, "weight_Wh"]) for h in [1, 2, 3]}

    test_df = joined[joined["split"] == "test"].merge(strata_key, on="point_id", how="inner").reset_index(drop=True)
    assert len(test_df) == 183, f"Expected 183 valid test labels, got {len(test_df)}"

    y_true = test_df["is_strawberry"].to_numpy(dtype=int)
    y_pred_dwr = test_df["is_dwr_strawberry"].to_numpy(dtype=int)
    strata_test = test_df["stratum"].to_numpy(dtype=int)

    mu = compute_unweighted_metrics(y_true, y_pred_dwr)
    ci_u = bootstrap_unweighted_ci(y_true, y_pred_dwr, n_boot=2000, seed=42)
    mw = compute_weighted_metrics(y_true, y_pred_dwr, strata_test, test_weights)
    ci_w = bootstrap_weighted_ci(y_true, y_pred_dwr, strata_test, test_weights, n_boot=2000, seed=42)

    dwr_row = {
        "model_key": "dwr_2022_polygons",
        "model_name": "DWR/Land IQ 2022 Final (any crop col == T20)",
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

    prev_4 = pd.read_csv(v003_dir / "test_accuracy_comparison.csv")
    all_5 = pd.concat([prev_4, pd.DataFrame([dwr_row])], ignore_index=True)
    all_5_csv = v004_dir / "test_accuracy_all_5_models.csv"
    all_5.to_csv(all_5_csv, index=False)

    print("\nUnified 5-Model Error Matrices & Unweighted Accuracy (n=183 test labels, 95% Bootstrap CIs, B=2000):")
    print(all_5[["model_key", "tp", "fp", "fn", "tn", "unw_prec", "unw_prec_ci95", "unw_rec", "unw_rec_ci95", "unw_f1", "unw_f1_ci95"]].to_string(index=False))

    print("\nUnified 5-Model Stratum-Weighted Accuracy (test A_h weights, 95% Stratified Bootstrap CIs, B=2000):")
    print(all_5[["model_key", "w_prec", "w_prec_ci95", "w_rec", "w_rec_ci95", "w_f1", "w_f1_ci95"]].to_string(index=False))
    print(f"Saved unified 5-model table -> {all_5_csv}")

    # ===== ITEM 5a: Cross-tab of Hand-Label Class x DWR Crop Class (All 252 Valid Labels) =====
    print("\n--- ITEM 5a: CROSS-TAB OF HAND-LABEL CLASS x DWR CROP CLASS (ALL 252 VALID LABELS) ---")
    # Flag if a non-T20 MAIN_CROP polygon still has T20 in a multi-crop column
    joined["dwr_diag_class"] = np.where(
        (joined["is_dwr_strawberry"] == 1) & (joined["MAIN_CROP"].fillna("").str.strip().str.upper() != "T20"),
        joined["dwr_main_decoded"] + " [+multi-crop T20]",
        joined["dwr_main_decoded"],
    )
    ct_5a = pd.crosstab(joined["dwr_diag_class"], joined["class"], margins=True, margins_name="Total")
    ct_5a_sorted = pd.concat(
        [ct_5a.drop(index="Total").sort_values("Total", ascending=False), ct_5a.loc[["Total"]]]
    )
    ct_5a_csv = v004_dir / "diag_handlabel_vs_dwr_crosstab.csv"
    ct_5a_sorted.to_csv(ct_5a_csv)
    print(ct_5a_sorted.to_string())
    print(f"Saved cross-tab -> {ct_5a_csv}")

    # ===== ITEM 5b: Agreement of DWR Strawberry vs CDL 221 at the 252 Valid Points =====
    print("\n--- ITEM 5b: AGREEMENT OF DWR STRAWBERRY (T20) vs CDL 221 AT VALID HAND-LABEL POINTS ---")
    rows_5b = []
    for sub_name, sub_df in [("All 252 valid labels", joined), ("183 test-block valid labels", joined[joined["split"] == "test"])]:
        dwr_v = sub_df["is_dwr_strawberry"].to_numpy(dtype=int)
        cdl_v = sub_df["cdl_221"].to_numpy(dtype=int)
        both = int(np.sum((dwr_v == 1) & (cdl_v == 1)))
        dwr_only = int(np.sum((dwr_v == 1) & (cdl_v == 0)))
        cdl_only = int(np.sum((dwr_v == 0) & (cdl_v == 1)))
        neither = int(np.sum((dwr_v == 0) & (cdl_v == 0)))
        oa = (both + neither) / len(sub_df)
        jacc = both / (both + dwr_only + cdl_only) if (both + dwr_only + cdl_only) > 0 else 0.0
        rows_5b.append(
            {
                "subset": sub_name,
                "n": len(sub_df),
                "both_dwr_and_cdl": both,
                "dwr_only": dwr_only,
                "cdl_only": cdl_only,
                "neither": neither,
                "overall_agreement": round(oa, 4),
                "jaccard_positive": round(jacc, 4),
            }
        )
    df_5b = pd.DataFrame(rows_5b)
    csv_5b = v004_dir / "diag_dwr_vs_cdl_at_points.csv"
    df_5b.to_csv(csv_5b, index=False)
    print(df_5b.to_string(index=False))
    print(f"Saved DWR vs CDL point agreement -> {csv_5b}")

    # ===== ITEM 5c: List Test Points Where Hand Label and DWR Disagree on Strawberry =====
    print("\n--- ITEM 5c: TEST POINTS WHERE DENISE'S HAND LABEL AND DWR DISAGREE ON STRAWBERRY (FOR POST-HOC REVIEW) ---")
    test_all = joined[joined["split"] == "test"].copy()
    disagree = test_all[test_all["is_strawberry"] != test_all["is_dwr_strawberry"]].copy()
    disagree["disagreement_type"] = np.where(
        disagree["is_strawberry"] == 1,
        "Denise=strawberry, DWR=not_T20",
        "Denise=not_strawberry, DWR=T20",
    )
    out_cols_5c = [
        "point_id",
        "lon",
        "lat",
        "class",
        "dwr_diag_class",
        "dwr_all_crops",
        "disagreement_type",
        "labeler_notes",
    ]
    disagree_out = disagree[out_cols_5c].rename(columns={"class": "my_class", "dwr_diag_class": "dwr_class"})
    disagree_out = disagree_out.sort_values(["disagreement_type", "point_id"]).reset_index(drop=True)
    csv_5c = v004_dir / "diag_test_disagreements.csv"
    disagree_out.to_csv(csv_5c, index=False)
    print(f"Total test disagreements: {len(disagree_out)} / 183 ({disagree_out['disagreement_type'].value_counts().to_dict()})")
    print(disagree_out[["point_id", "lon", "lat", "my_class", "dwr_class", "dwr_all_crops", "labeler_notes"]].to_string(index=False))
    print(f"Saved test disagreements list -> {csv_5c}")


if __name__ == "__main__":
    main()
