"""Module 1 Step 8c: Train-Block GroupKFold CV (1x vs 10x, Stratum-Weighted OOF F1) & Single-Pass Test Scoring.

Purpose:
    1. Tunes the improved binary probability Random Forest (smileRandomForest, 200 trees,
       PROBABILITY mode) strictly inside the 66 land train blocks using 5-fold GroupKFold
       (grouped by block_id) on the valid train-block NAIP hand labels.
       - Evaluates both 1x and 10x hand-label replication alongside the 16,000-pt 1:5:10
         CDL training asset (m1_train_samples_v002_2022).
       - Selects threshold t* maximizing STRATUM-WEIGHTED OOF F1 using train-block stratum
         areas A_h_train. Reports full threshold curve; if a flat plateau exists, reports
         [t_low, t_high] and picks its midpoint.
       - Keeps the better replication weight and freezes (best_weight, t*) before any test scoring.
    2. Scores all 4 models in ONE PASS on the valid test-block hand labels (183 non-unsure pts):
       - Overnight RF: sampled directly from exported asset m1_mask_rf_2022 (no retraining)
       - Overnight kNN: sampled directly from exported asset m1_mask_knn_2022 (no retraining)
       - Improved RF: frozen (RF_improved, t*) classified on sampled 64-band test embeddings
       - CDL 221 as-is: USDA/NASS/CDL/2022 cropland == 221
    3. Reports 2x2 error matrices, unweighted Precision/Recall/F1 + bootstrap 95% CIs,
       stratum-weighted Precision/Recall/F1 + stratified bootstrap 95% CIs (using aggregate
       test-block A_h weights; never prints per-point strata), and Olofsson (2014)
       area-adjusted strawberry area estimate with 95% CI.

Inputs:
    - outputs/m1_fields/v003/hand_labels_with_features.parquet
    - outputs/m1_fields/v003/stratum_areas_Ah.csv
    - outputs/m1_fields/v001/candidate_strata.csv (read ONLY point_id & stratum for aggregate weights)
    - outputs/m1_fields/v003/pixel_agreement_overnight_land_only.csv (for land-only study area)
    - Earth Engine asset: m1_train_samples_v002_2022

Outputs (outputs/m1_fields/v003/):
    - outputs/m1_fields/v003/oof_threshold_curves.csv
    - outputs/m1_fields/v003/frozen_model_config.json
    - outputs/m1_fields/v003/test_accuracy_comparison.csv
    - outputs/m1_fields/v003/area_adjusted_estimate.json

How to run:
    .venv\\Scripts\\python src/m1_fields/09_cv_tune_and_score.py
"""

import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import ee
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee

BAND_NAMES: List[str] = [f"A{i:02d}" for i in range(64)]


# ===== SECTION 1: Metric & Bootstrap Functions (Unweighted & Horvitz-Thompson Stratum-Weighted) =====

def compute_unweighted_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute binary TP, FP, FN, TN, Precision, Recall, and F1."""
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2.0 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": prec, "recall": rec, "f1": f1}


def compute_weighted_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    strata: np.ndarray,
    stratum_weights: Dict[int, float],
) -> Dict[str, float]:
    """Compute Horvitz-Thompson / Olofsson stratum-weighted Precision, Recall, F1, and area prop."""
    p11 = p10 = p01 = p00 = 0.0
    for h, wh in stratum_weights.items():
        mask = strata == h
        nh = int(np.sum(mask))
        if nh == 0:
            continue
        yt = y_true[mask]
        yp = y_pred[mask]
        p11 += wh * float(np.mean((yt == 1) & (yp == 1)))
        p10 += wh * float(np.mean((yt == 0) & (yp == 1)))
        p01 += wh * float(np.mean((yt == 1) & (yp == 0)))
        p00 += wh * float(np.mean((yt == 0) & (yp == 0)))

    prec = p11 / (p11 + p10) if (p11 + p10) > 0 else 0.0
    rec = p11 / (p11 + p01) if (p11 + p01) > 0 else 0.0
    f1 = 2.0 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
    sb_prop = p11 + p01
    return {
        "p11": p11,
        "p10": p10,
        "p01": p01,
        "p00": p00,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "sb_area_prop": sb_prop,
    }


def bootstrap_unweighted_ci(
    y_true: np.ndarray, y_pred: np.ndarray, n_boot: int = 2000, seed: int = 42
) -> Dict[str, Tuple[float, float]]:
    """Non-parametric percentile bootstrap 95% CIs for unweighted Precision, Recall, and F1."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    precs, recs, f1s = np.empty(n_boot), np.empty(n_boot), np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        m = compute_unweighted_metrics(y_true[idx], y_pred[idx])
        precs[b], recs[b], f1s[b] = m["precision"], m["recall"], m["f1"]
    return {
        "precision_ci": (float(np.percentile(precs, 2.5)), float(np.percentile(precs, 97.5))),
        "recall_ci": (float(np.percentile(recs, 2.5)), float(np.percentile(recs, 97.5))),
        "f1_ci": (float(np.percentile(f1s, 2.5)), float(np.percentile(f1s, 97.5))),
    }


def bootstrap_weighted_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    strata: np.ndarray,
    stratum_weights: Dict[int, float],
    n_boot: int = 2000,
    seed: int = 42,
) -> Dict[str, Tuple[float, float]]:
    """Stratified bootstrap 95% CIs (resampling within each stratum h) for weighted metrics."""
    rng = np.random.default_rng(seed)
    idx_by_h = {h: np.where(strata == h)[0] for h in sorted(stratum_weights.keys())}
    precs, recs, f1s, props = np.empty(n_boot), np.empty(n_boot), np.empty(n_boot), np.empty(n_boot)
    for b in range(n_boot):
        boot_idx = np.concatenate([rng.choice(ix, size=len(ix), replace=True) for ix in idx_by_h.values()])
        m = compute_weighted_metrics(y_true[boot_idx], y_pred[boot_idx], strata[boot_idx], stratum_weights)
        precs[b], recs[b], f1s[b], props[b] = m["precision"], m["recall"], m["f1"], m["sb_area_prop"]
    return {
        "precision_ci": (float(np.percentile(precs, 2.5)), float(np.percentile(precs, 97.5))),
        "recall_ci": (float(np.percentile(recs, 2.5)), float(np.percentile(recs, 97.5))),
        "f1_ci": (float(np.percentile(f1s, 2.5)), float(np.percentile(f1s, 97.5))),
        "sb_area_prop_ci": (float(np.percentile(props, 2.5)), float(np.percentile(props, 97.5))),
    }


def compute_olofsson_area_estimate(
    y_true: np.ndarray,
    strata: np.ndarray,
    stratum_weights: Dict[int, float],
    land_area_ha: float,
) -> Dict[str, float]:
    """Compute Olofsson et al. (2014) Eq. 10-11 unbiased strawberry area estimate and 95% CI."""
    p_hat = 0.0
    var_hat = 0.0
    for h, wh in stratum_weights.items():
        mask = strata == h
        nh = int(np.sum(mask))
        ph = float(np.mean(y_true[mask])) if nh > 0 else 0.0
        p_hat += wh * ph
        if nh > 1:
            var_hat += (wh ** 2) * (ph * (1.0 - ph) / (nh - 1))
    se_prop = math.sqrt(var_hat)
    area_ha = land_area_ha * p_hat
    se_ha = land_area_ha * se_prop
    return {
        "land_area_ha": round(land_area_ha, 2),
        "sb_area_prop": round(p_hat, 6),
        "se_prop": round(se_prop, 6),
        "area_adjusted_ha": round(area_ha, 1),
        "se_ha": round(se_ha, 1),
        "ci95_low_ha": round(max(0.0, area_ha - 1.96 * se_ha), 1),
        "ci95_high_ha": round(area_ha + 1.96 * se_ha, 1),
    }


# ===== SECTION 2: Earth Engine Smile RF Helpers =====

def df_to_ee_fc(df: pd.DataFrame, replicate: int = 1) -> ee.FeatureCollection:
    """Convert a DataFrame with A00..A63 and is_strawberry into an EE FeatureCollection."""
    feats = []
    for rep in range(replicate):
        for _, r in df.iterrows():
            props = {b: float(r[b]) for b in BAND_NAMES}
            props["is_strawberry"] = int(r["is_strawberry"])
            props["point_id"] = int(r["point_id"])
            feats.append(ee.Feature(None, props))
    return ee.FeatureCollection(feats)


def run_oof_groupkfold_cv(
    train_df: pd.DataFrame,
    cdl_train_fc: ee.FeatureCollection,
    train_weights: Dict[int, float],
    hand_weight: int,
    n_splits: int = 5,
) -> Tuple[np.ndarray, pd.DataFrame, Dict[str, Any]]:
    """Run 5-fold block-grouped CV in EE for given hand-label replication weight."""
    gkf = GroupKFold(n_splits=n_splits)
    oof_probs = np.zeros(len(train_df), dtype=float)

    print(f"\n  Running 5-fold GroupKFold CV (hand_label_weight={hand_weight}x)...")
    for fold_idx, (tr_idx, va_idx) in enumerate(
        gkf.split(train_df, train_df["is_strawberry"], groups=train_df["block_id"])
    ):
        tr_sub = train_df.iloc[tr_idx]
        va_sub = train_df.iloc[va_idx]

        # Ensure zero block overlap between fold train and fold val
        assert set(tr_sub["block_id"]).isdisjoint(set(va_sub["block_id"])), "Fold block overlap!"

        hl_fc = df_to_ee_fc(tr_sub, replicate=hand_weight)
        combined_train = cdl_train_fc.merge(hl_fc)

        clf = (
            ee.Classifier.smileRandomForest(numberOfTrees=200, minLeafPopulation=2, seed=42)
            .setOutputMode("PROBABILITY")
            .train(features=combined_train, classProperty="is_strawberry", inputProperties=BAND_NAMES)
        )

        val_fc = df_to_ee_fc(va_sub, replicate=1)
        classified = val_fc.classify(clf).getInfo()["features"]
        prob_by_pid = {int(f["properties"]["point_id"]): float(f["properties"]["classification"]) for f in classified}
        for i_local, orig_i in enumerate(va_idx):
            pid = int(train_df.iloc[orig_i]["point_id"])
            oof_probs[orig_i] = prob_by_pid[pid]

    # Sweep thresholds t in [0.05, 0.95] (step 0.01) maximizing STRATUM-WEIGHTED OOF F1
    y_true = train_df["is_strawberry"].to_numpy(dtype=int)
    strata = train_df["stratum"].to_numpy(dtype=int)
    thresholds = np.round(np.arange(0.05, 0.951, 0.01), 2)

    curve_rows = []
    for t in thresholds:
        y_pred = (oof_probs >= t).astype(int)
        mw = compute_weighted_metrics(y_true, y_pred, strata, train_weights)
        mu = compute_unweighted_metrics(y_true, y_pred)
        curve_rows.append(
            {
                "hand_weight": hand_weight,
                "threshold": float(t),
                "oof_weighted_prec": round(mw["precision"], 4),
                "oof_weighted_rec": round(mw["recall"], 4),
                "oof_weighted_f1": round(mw["f1"], 4),
                "oof_unweighted_prec": round(mu["precision"], 4),
                "oof_unweighted_rec": round(mu["recall"], 4),
                "oof_unweighted_f1": round(mu["f1"], 4),
            }
        )
    curve_df = pd.DataFrame(curve_rows)

    max_wf1 = float(curve_df["oof_weighted_f1"].max())
    plateau = curve_df[np.isclose(curve_df["oof_weighted_f1"], max_wf1, atol=1e-9)]
    t_low = float(plateau["threshold"].min())
    t_high = float(plateau["threshold"].max())
    t_star = round((t_low + t_high) / 2.0, 4)

    # Metrics at midpoint t*
    y_pred_star = (oof_probs >= t_star).astype(int)
    mw_star = compute_weighted_metrics(y_true, y_pred_star, strata, train_weights)
    mu_star = compute_unweighted_metrics(y_true, y_pred_star)

    summary = {
        "hand_weight": hand_weight,
        "max_oof_weighted_f1": round(max_wf1, 4),
        "plateau_t_low": t_low,
        "plateau_t_high": t_high,
        "plateau_width": round(t_high - t_low, 4),
        "t_star_midpoint": t_star,
        "oof_weighted_prec_at_tstar": round(mw_star["precision"], 4),
        "oof_weighted_rec_at_tstar": round(mw_star["recall"], 4),
        "oof_weighted_f1_at_tstar": round(mw_star["f1"], 4),
        "oof_unweighted_f1_at_tstar": round(mu_star["f1"], 4),
    }
    print(f"    Result ({hand_weight}x): max OOF stratum-weighted F1 = {max_wf1:.4f} | plateau = [{t_low:.2f}, {t_high:.2f}] | midpoint t* = {t_star:.4f} | unweighted OOF F1 = {mu_star['f1']:.4f}")
    return oof_probs, curve_df, summary


# ===== SECTION 3: Main CV Tuning, Freezing & Single-Pass Test Scoring =====

def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v003"
    feats_df = pd.read_parquet(out_dir / "hand_labels_with_features.parquet")

    # Read ONLY point_id & stratum internally for aggregate Horvitz-Thompson weighting (NEVER print per-point strata)
    strata_key = pd.read_csv(
        Path(_project_root) / "outputs" / "m1_fields" / "v001" / "candidate_strata.csv",
        usecols=["point_id", "stratum"],
    )
    df = feats_df.merge(strata_key, on="point_id", how="inner")
    assert len(df) == len(feats_df), "Stratum key merge mismatch!"

    train_df = df[df["split"] == "train"].copy().reset_index(drop=True)
    test_df = df[df["split"] == "test"].copy().reset_index(drop=True)
    assert set(train_df["block_id"]).isdisjoint(set(test_df["block_id"])), "Train/test block overlap!"
    print(f"Loaded valid hand labels: train={len(train_df)} pts ({train_df['block_id'].nunique()} blocks), test={len(test_df)} pts ({test_df['block_id'].nunique()} blocks).")

    # Load exact generate_candidates.py stratum areas A_h (30 m scale, EPSG:3310)
    ah_df = pd.read_csv(out_dir / "stratum_areas_Ah.csv")
    ah_exact = ah_df[ah_df["scope"] == "exact_generate_candidates_blocks"].copy()

    train_ah = ah_exact[ah_exact["split"] == "train"].set_index("stratum")
    test_ah = ah_exact[ah_exact["split"] == "test"].set_index("stratum")
    train_weights = {int(h): float(train_ah.loc[h, "weight_Wh"]) for h in [1, 2, 3]}
    test_weights = {int(h): float(test_ah.loc[h, "weight_Wh"]) for h in [1, 2, 3]}

    # Print aggregate A_h + n_h tables (NO per-point strata printed)
    print("\n--- EXACT STRATUM AREAS A_h & AGGREGATE VALID COUNTS (generate_candidates.py defs, 30 m) ---")
    for sp_name, sp_ah, sp_df in [("train", train_ah, train_df), ("test", test_ah, test_df)]:
        rows = []
        for h in [1, 2, 3]:
            nh = int((sp_df["stratum"] == h).sum())
            rows.append(
                {
                    "split": sp_name,
                    "stratum": h,
                    "definition": sp_ah.loc[h, "stratum_definition"],
                    "area_A_h_ha": float(sp_ah.loc[h, "area_ha"]),
                    "weight_W_h": float(sp_ah.loc[h, "weight_Wh"]),
                    "valid_n_h": nh,
                }
            )
        print(pd.DataFrame(rows).to_string(index=False))

    # Load improved 16,000-pt 1:5:10 CDL train asset and filter out any shared-edge or water-edge points
    cdl_train_asset = f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_v002_2022"
    from src.m1_fields.blocks import get_study_area_blocks
    _, _, block_df_all = get_study_area_blocks(cfg)
    test_blocks_fc = ee.FeatureCollection(
        [ee.Feature(ee.Geometry(r["geometry"])) for _, r in block_df_all[block_df_all["split"] == "test"].iterrows()]
    )
    wc_land = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").neq(80).unmask(0).rename("wc_land")
    raw_cdl_fc = ee.FeatureCollection(cdl_train_asset).filter(ee.Filter.bounds(test_blocks_fc).Not())
    cdl_train_fc = (
        wc_land.reduceRegions(raw_cdl_fc, ee.Reducer.first(), scale=10)
        .filter(ee.Filter.eq("first", 1))
        .select(BAND_NAMES + ["is_strawberry"])
    )
    clean_n = int(cdl_train_fc.size().getInfo())
    print(f"Clean CDL train-block samples (0 touching test blocks, 0 on WC water): {clean_n} / 16000")

    # ITEM 2: 5-fold GroupKFold CV comparing 1x and 10x hand-label replication
    print("\n--- ITEM 2: TRAIN-BLOCK GROUPKFOLD CV (1x vs 10x HAND-LABEL WEIGHT, STRATUM-WEIGHTED OOF F1) ---")
    _, curve_1x, sum_1x = run_oof_groupkfold_cv(train_df, cdl_train_fc, train_weights, hand_weight=1)
    _, curve_10x, sum_10x = run_oof_groupkfold_cv(train_df, cdl_train_fc, train_weights, hand_weight=10)

    all_curves = pd.concat([curve_1x, curve_10x], ignore_index=True)
    all_curves.to_csv(out_dir / "oof_threshold_curves.csv", index=False)

    print("\nOOF Threshold Curve Summary (1x vs 10x, sampled every 0.05 + peaks):")
    for hw, cdf in [(1, curve_1x), (10, curve_10x)]:
        sub = cdf[cdf["threshold"].isin([0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60, 0.70, 0.80, 0.90])]
        print(f"  [hand_weight={hw}x]")
        print(sub[["threshold", "oof_weighted_prec", "oof_weighted_rec", "oof_weighted_f1", "oof_unweighted_f1"]].to_string(index=False))

    # Select better weight strictly on train-block stratum-weighted OOF F1
    if sum_10x["max_oof_weighted_f1"] > sum_1x["max_oof_weighted_f1"]:
        chosen = sum_10x
    elif sum_1x["max_oof_weighted_f1"] > sum_10x["max_oof_weighted_f1"]:
        chosen = sum_1x
    else:
        chosen = sum_10x if sum_10x["oof_unweighted_f1_at_tstar"] >= sum_1x["oof_unweighted_f1_at_tstar"] else sum_1x

    best_weight = int(chosen["hand_weight"])
    t_star = float(chosen["t_star_midpoint"])
    print(
        f"\nFROZEN IMPROVED RF CONFIG (before any test evaluation): "
        f"hand_weight={best_weight}x | t*={t_star:.4f} (plateau [{chosen['plateau_t_low']:.2f}, {chosen['plateau_t_high']:.2f}]) | "
        f"OOF stratum-weighted F1={chosen['oof_weighted_f1_at_tstar']:.4f}"
    )

    # Fit FINAL FROZEN RF on 16,000 CDL train samples + best_weight * ALL 69 valid train hand labels
    all_train_hl_fc = df_to_ee_fc(train_df, replicate=best_weight)
    final_train_fc = cdl_train_fc.merge(all_train_hl_fc)
    frozen_rf = (
        ee.Classifier.smileRandomForest(numberOfTrees=200, minLeafPopulation=2, seed=42)
        .setOutputMode("PROBABILITY")
        .train(features=final_train_fc, classProperty="is_strawberry", inputProperties=BAND_NAMES)
    )

    # ITEM 3: SINGLE-PASS SCORING ON THE 183 VALID TEST-BLOCK HAND LABELS
    print("\n--- ITEM 3: SINGLE-PASS SCORING ON TEST-BLOCK HAND LABELS (n=183 valid / 189 test candidates) ---")
    test_ee_fc = df_to_ee_fc(test_df, replicate=1)
    test_classified = test_ee_fc.classify(frozen_rf).getInfo()["features"]
    prob_map = {int(f["properties"]["point_id"]): float(f["properties"]["classification"]) for f in test_classified}
    test_df["improved_rf_prob"] = test_df["point_id"].map(prob_map)
    test_df["improved_rf_pred"] = (test_df["improved_rf_prob"] >= t_star).astype(int)

    y_true_test = test_df["is_strawberry"].to_numpy(dtype=int)
    strata_test = test_df["stratum"].to_numpy(dtype=int)

    # 4 models scored in ONE pass:
    # - Overnight RF & kNN sampled directly from exported assets (NO retraining)
    # - Improved RF classified on sampled 64-band test embeddings at frozen t*
    # - CDL 221 as-is
    models = [
        ("overnight_rf_asset", "Overnight RF (exported m1_mask_rf_2022)", test_df["overnight_rf_mask"].to_numpy(dtype=int)),
        ("overnight_knn_asset", "Overnight kNN (exported m1_mask_knn_2022)", test_df["overnight_knn_mask"].to_numpy(dtype=int)),
        ("improved_rf_pixel", f"Improved RF (1:5:10, {best_weight}x HL, t*={t_star:.2f})", test_df["improved_rf_pred"].to_numpy(dtype=int)),
        ("cdl_221_asis", "CDL 221 as-is (USDA/NASS/CDL/2022)", test_df["cdl_221"].to_numpy(dtype=int)),
    ]

    result_rows = []
    for key, label, y_pred in models:
        mu = compute_unweighted_metrics(y_true_test, y_pred)
        ci_u = bootstrap_unweighted_ci(y_true_test, y_pred, n_boot=2000, seed=42)
        mw = compute_weighted_metrics(y_true_test, y_pred, strata_test, test_weights)
        ci_w = bootstrap_weighted_ci(y_true_test, y_pred, strata_test, test_weights, n_boot=2000, seed=42)

        result_rows.append(
            {
                "model_key": key,
                "model_name": label,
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
        )

    res_df = pd.DataFrame(result_rows)
    res_df.to_csv(out_dir / "test_accuracy_comparison.csv", index=False)

    print("\nError Matrices & Unweighted Accuracy (95% Bootstrap CIs, B=2000):")
    print(res_df[["model_key", "tp", "fp", "fn", "tn", "unw_prec", "unw_prec_ci95", "unw_rec", "unw_rec_ci95", "unw_f1", "unw_f1_ci95"]].to_string(index=False))

    print("\nStratum-Weighted Accuracy (Horvitz-Thompson test A_h weights; 95% Stratified Bootstrap CIs, B=2000):")
    print(res_df[["model_key", "w_prec", "w_prec_ci95", "w_rec", "w_rec_ci95", "w_f1", "w_f1_ci95"]].to_string(index=False))

    # Area-adjusted strawberry area estimate (Olofsson 2014 Eq. 10-11) scaled to land-only study area
    ag_land = pd.read_csv(out_dir / "pixel_agreement_overnight_land_only.csv")
    land_only_ha = float(ag_land["area_hectares"].sum())
    area_est = compute_olofsson_area_estimate(y_true_test, strata_test, test_weights, land_only_ha)
    # Also compute stratified bootstrap 95% CI on area-adjusted ha
    boot_area_ci = bootstrap_weighted_ci(y_true_test, test_df["improved_rf_pred"].to_numpy(dtype=int), strata_test, test_weights, n_boot=2000, seed=42)["sb_area_prop_ci"]
    area_est["boot_ci95_low_ha"] = round(land_only_ha * boot_area_ci[0], 1)
    area_est["boot_ci95_high_ha"] = round(land_only_ha * boot_area_ci[1], 1)
    print(
        f"\nOlofsson (2014) Area-Adjusted Strawberry Estimate (land-only {land_only_ha:,.1f} ha): "
        f"{area_est['area_adjusted_ha']:,.1f} ha | "
        f"Analytical 95% CI: [{area_est['ci95_low_ha']:,.1f}, {area_est['ci95_high_ha']:,.1f}] ha | "
        f"Bootstrap 95% CI: [{area_est['boot_ci95_low_ha']:,.1f}, {area_est['boot_ci95_high_ha']:,.1f}] ha"
    )
    with open(out_dir / "area_adjusted_estimate.json", "w", encoding="utf-8") as f:
        json.dump(area_est, f, indent=2)

    # Winner selection per Denise's rule:
    # Stratum-weighted test F1; if top models' 95% CIs overlap substantially, prefer improved RF.
    ranked = res_df.sort_values("w_f1", ascending=False).reset_index(drop=True)
    top_row = ranked.iloc[0]
    imp_row = res_df[res_df["model_key"] == "improved_rf_pixel"].iloc[0]

    # Overlap check between top model and improved RF
    overlap_low = max(float(top_row["w_f1_ci_low"]), float(imp_row["w_f1_ci_low"]))
    overlap_high = min(float(top_row["w_f1_ci_high"]), float(imp_row["w_f1_ci_high"]))
    ci_overlaps = overlap_high > overlap_low

    if top_row["model_key"] == "improved_rf_pixel":
        winner_key = "improved_rf_pixel"
        winner_reason = f"Highest stratum-weighted test F1 ({imp_row['w_f1']:.4f})."
    elif ci_overlaps:
        winner_key = "improved_rf_pixel"
        winner_reason = (
            f"Top stratum-weighted F1 was {top_row['model_key']} ({top_row['w_f1']:.4f}, CI {top_row['w_f1_ci95']}), "
            f"whose 95% CI overlaps substantially with improved_rf ({imp_row['w_f1']:.4f}, CI {imp_row['w_f1_ci95']}); "
            f"per approved rule, preferring improved_rf."
        )
    else:
        winner_key = str(top_row["model_key"])
        winner_reason = f"Highest stratum-weighted test F1 ({top_row['w_f1']:.4f}) with non-overlapping 95% CI."

    print(f"\nSELECTED WINNER FOR STEP 4 EXPORT: {winner_key}")
    print(f"  Reason: {winner_reason}")

    frozen_cfg = {
        "winner_key": winner_key,
        "winner_reason": winner_reason,
        "improved_rf": {
            "train_asset": cdl_train_asset,
            "cdl_ratios": "1:5:10 (1000 strawberry : 5000 other_crop : 10000 non_crop)",
            "number_of_trees": 200,
            "min_leaf_population": 2,
            "seed": 42,
            "hand_label_weight": best_weight,
            "t_star": t_star,
            "cv_summary_1x": sum_1x,
            "cv_summary_10x": sum_10x,
        },
        "test_n_valid": int(len(test_df)),
        "train_n_valid": int(len(train_df)),
    }
    with open(out_dir / "frozen_model_config.json", "w", encoding="utf-8") as f:
        json.dump(frozen_cfg, f, indent=2)

    # Save test predictions (WITHOUT stratum column!) for downstream patch-filtered comparison
    test_df.drop(columns=["stratum"]).to_parquet(out_dir / "test_predictions_pixel.parquet", index=False)
    print(f"\nStep 3 (CV tuning + single-pass test scoring) completed in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
