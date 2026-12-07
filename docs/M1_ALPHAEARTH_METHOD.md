# Module 1: AlphaEarth Strawberry Mapping Method & Retirement Record (`v001–v005`)

Read-only methods provenance for the AlphaEarth-based strawberry field classifiers built in Module 1 (`v001–v003`), the transition to California DWR/Land IQ 2022 Final field polygons (`v004–v005`), and the exact code, parameters, evaluation design, and results recorded in the repository.

---

## (a) Study Area & 4 km Spatial Blocks

- **Study area geometry:** Built in `src/common/check_catalog.py:38-67` by intersecting the WGS84 bounding box (`36.55°–37.00°N, -121.90° to -121.50°W`, `config.yaml:16`) with `TIGER/2018/Counties` (`STATEFP = "06"`, `Santa Cruz` and `Monterey`, `config.yaml:17-20`).
- **4 km spatial blocks:** Constructed in California Albers (`EPSG:3310`, `4,000 m × 4,000 m`, `config.yaml:12, 94`) in `src/m1_fields/blocks.py:38-140` (and identically in `src/m1_fields/generate_candidates.py:48-143`). `108` blocks intersected the study area and were split `70/30` (`75 train / 33 test`, `random_state=42`) stratified by provisional latitude zone (`y_center > -128000`, `> -145000`, else) × CDL 2022 strawberry presence (`has_sb`).
- **Water-block exclusion (`v002`–`v005`):** Per-block land fraction was audited in `src/m1_fields/reconcile_m1.py` (`outputs/m1_fields/v002/benchmark/block_land_fraction.csv`) using `ESA/WorldCover/v200` (`Map == 80` = permanent water, `10 m`, `EPSG:3310`). **`14` blocks** (`block_id`: `3, 4, 5, 6, 7, 8, 9, 10, 11, 19, 20, 21, 22, 23`; `9 train / 5 test`, `0` hand labels) were `>90%` water and excluded in `src/m1_fields/08_train_samples_and_water_audit.py:54-78`, leaving **`94` land blocks (`66 train / 28 test`)** and a land-only study area of **`1,226.16 km²` (`122,615.90 ha`, `WC Map != 80`)**.

```python
# src/m1_fields/blocks.py:114-125 (12 lines)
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
```

```python
# src/m1_fields/08_train_samples_and_water_audit.py:60-68 (9 lines)
    lf_path = Path(_project_root) / "outputs" / "m1_fields" / "v002" / "benchmark" / "block_land_fraction.csv"
    lf_df = pd.read_csv(lf_path)
    water_block_ids = set(lf_df[lf_df["water_fraction_study_area"] > 0.90]["block_id"].astype(int))
    assert len(water_block_ids) == 14, f"Expected 14 >90%-water blocks, got {len(water_block_ids)}"

    block_df["is_water_block"] = block_df["block_id"].isin(water_block_ids)
    land_block_df = block_df[~block_df["is_water_block"]].copy().reset_index(drop=True)
    assert len(land_block_df) == 94, f"Expected 94 land blocks, got {len(land_block_df)}"
```

---

## (b) Satellite Embeddings

- **Dataset ID:** `GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL` (`config.yaml:32`).
- **Year:** `2022` (filtered `2022-01-01` to `2022-12-31`).
- **Bands:** `A00` through `A63` (`64` annual embedding bands, `config.yaml:33`).
- **Scale & mosaic:** `10 m` native resolution; tiled collection combined with `.filterBounds(...).mosaic().select(band_names)` in `src/m1_fields/03_04_export_samples.py:57-64`, `src/m1_fields/05_06_train_classify.py:90-97`, `src/m1_fields/08_train_samples_and_water_audit.py:312-319`, and `src/m1_fields/10_export_winner_and_maps.py:139-146`. For sampling at hand-label points (`08_train_samples_and_water_audit.py:445-452`), `.filterBounds(pts_fc)` was used so points in outer 4 km boundary blocks never missed an embedding tile.

```python
# src/m1_fields/05_06_train_classify.py:90-97 (8 lines)
    embeddings = (
        ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
        .filterDate("2022-01-01", "2022-12-31")
        .filterBounds(study_geom)
        .mosaic()
        .select(feature_names)
        .clip(study_geom)
    )
```

---

## (c) Training Labels & Sampling Design (`v001` vs. `v003`)

- **CDL class 221 & confidence filter:** `USDA/NASS/CDL/2022` (`cropland == 221`). Although `config.yaml:41` provisionally listed `confidence_min: 80`, the empirical maximum CDL 221 confidence in the study area was `68`, so both `v001` (`03_04_export_samples.py:72`) and `v003` (`08_train_samples_and_water_audit.py:330`) used **`confidence >= 50`**.
- **"Other crop" and "non-crop" definitions & the `crop < 60` bug:**
  - **`v001` (`03_04_export_samples.py:72-82`):** `is_noncrop` used `cropland` in `[63–65]`, `[81–88]`, or `[111–195]` with `conf >= 50`; `is_othercrop` used **`crop.gt(0).And(crop.neq(221)).And(crop.lt(60)).And(conf.gte(50))`**. This **`crop < 60` bug** excluded almost every Salinas/Pajaro Valley specialty vegetable, berry, orchard, and vineyard crop (codes `>= 60`, e.g., vineyards `69`, broccoli `214`, celery `226`, lettuce `227`, caneberries `242`), causing `v001` classifiers to over-predict strawberries across specialty vegetable fields (`12,218–14,347 ha`).
  - **`v003` fix (`08_train_samples_and_water_audit.py:324-334`):** Replaced `crop < 60` with CDL's official `cultivated` band plus WorldCover land (`Map != 80`): `is_othercrop = cult.eq(2).And(crop.neq(221)).And(conf.gte(50)).And(is_land)` (all cultivated non-strawberry crops); `is_noncrop = cult.eq(1).And(crop.neq(111)).And(conf.gte(50)).And(is_land)` (all land non-crop including wetlands, shrub, grass, forest, developed).
- **Hand labels used for training (`v003` only):** Denise's blind NAIP 2022 hand labels (`naip_labels_2022_b01..b06`, merged in `07_merge_labels.py`, `260` candidates → `252` valid after dropping `8` `unsure`: `6` test, `2` train; `0` in water blocks; NAIP flown `2022-05-14` to `2022-05-19`). The **`69` valid train-block labels** (`outputs/m1_fields/v003/naip_labels_2022_crosstab.csv`) were: **`9` strawberry** (all `9` in Coastal `<10 km`; `0` in Mid-Valley; `0` in Inland), **`41` other_crop**, **`19` non_crop**. `v001` used `0` hand labels.
- **Sampling ratios & total training points per class:**

| Version | Training Asset / Source | Sampling Ratio (SB : Other : Non-Crop) | CDL Points by Class | Train-Block Hand Labels Added | Total Training Rows Used |
|---|---|---|---|---|---|
| `v001` (`03_04_export_samples.py:102-112`) | `m1_train_samples_2022` (75 train blocks, `scale=10`, `seed=42`) | `1 : 1 : 1` | `3,000` SB / `3,000` Other (`crop < 60` bug) / `3,000` Non-Crop (`0/9,000` test leakage) | `0` | `9,000` |
| `v003` (`08_train_samples_and_water_audit.py:352-362`; `09_cv_tune_and_score.py:346-353, 386-387`) | `m1_train_samples_v002_2022` (66 land train blocks, `scale=10`, `seed=42`) + train hand labels | `1 : 5 : 10` | `1,000` SB / `5,000` Other (`cult==2`) / `10,000` Non-Crop (`cult==1`) exported (`16,000`); `15,996` clean interior land pts retained after dropping 1 block-edge + 3 water-edge snapped pts *(exact per-class split of the 4 dropped pts: not recorded)* | `69` valid (`9` SB, `41` Other, `19` Non-Crop) × `10x` replication = `690` binary rows (`90` positive, `600` negative) | `16,686` binary rows (`15,996` CDL + `690` hand-label rows) |

```python
# src/m1_fields/03_04_export_samples.py:72-82 (v001 bug: crop.lt(60))
    is_sb = crop.eq(221).And(conf.gte(50))
    is_noncrop = (
        crop.gte(81).And(crop.lte(88))
        .Or(crop.gte(63).And(crop.lte(65)))
        .Or(crop.gte(111).And(crop.lte(195)))
    ).And(conf.gte(50))
    is_othercrop = crop.gt(0).And(crop.neq(221)).And(crop.lt(60)).And(conf.gte(50))
```

```python
# src/m1_fields/08_train_samples_and_water_audit.py:329-334 (v003 fix: cultivated band + land)
    # 1 = Strawberry (CDL 221, conf >= 50)
    is_sb = crop.eq(221).And(conf.gte(50)).And(is_land)
    # 2 = ALL cultivated non-strawberry crops (fixes overnight crop < 60 omission: lettuce 227, broccoli 214, etc.)
    is_othercrop = cult.eq(2).And(crop.neq(221)).And(conf.gte(50)).And(is_land)
    # 3 = ALL land non-crop (cultivated == 1, excluding open water 111; includes wetlands 87/190/195, shrub, grass, forest, developed)
    is_noncrop = cult.eq(1).And(crop.neq(111)).And(conf.gte(50)).And(is_land)
```

---

## (d) Classifiers & Tuning

- **`v001` Overnight kNN (`src/m1_fields/05_06_train_classify.py:65-72`):**
  - Call: `ee.Classifier.smileKNN(k=7).train(features=training_fc, classProperty="stratum", inputProperties=feature_names)` (3-class `stratum` in `{1, 2, 3}`, `64` bands `A00..A63`).
  - `metric` and `searchMethod`: not explicitly set in code (Earth Engine defaults: `EUCLIDEAN` distance, `AUTO` search; no tuning).
- **`v001` Overnight RF (`src/m1_fields/05_06_train_classify.py:78-85`):**
  - Call: `ee.Classifier.smileRandomForest(numberOfTrees=100).train(features=training_fc, classProperty="stratum", inputProperties=feature_names)` (3-class `stratum`).
  - `variablesPerSplit`, `minLeafPopulation`, `bagFraction`, `maxNodes`, `seed`: not explicitly set in code (Earth Engine defaults; no tuning).
- **`v003` Improved Binary Probability RF (`src/m1_fields/09_cv_tune_and_score.py:206-283, 357-392` and `10_export_winner_and_maps.py:129-137`):**
  - Call: `ee.Classifier.smileRandomForest(numberOfTrees=200, minLeafPopulation=2, seed=42).setOutputMode("PROBABILITY").train(features=final_train_fc, classProperty="is_strawberry", inputProperties=BAND_NAMES)`.
  - `variablesPerSplit`, `bagFraction`, `maxNodes`: not explicitly set in code (Earth Engine defaults).
  - **Tuning:** 5-fold block-grouped cross-validation (`sklearn.model_selection.GroupKFold(n_splits=5)` grouped by `block_id`, `0` block overlap) strictly inside the `66` land train blocks comparing `1x` vs `10x` hand-label replication, sweeping probability threshold `t` in `[0.05, 0.95]` (step `0.01`) on train-block stratum-weighted out-of-fold (OOF) F1 (`outputs/m1_fields/v003/frozen_model_config.json`):
    - `1x` replication: max OOF weighted F1 = `0.3960` at `t* = 0.24` (unweighted OOF F1 = `0.3871`).
    - `10x` replication: max OOF weighted F1 = `0.5976` at `t* = 0.21` (weighted prec `0.5291`, rec `0.6865`; unweighted OOF F1 = `0.4242`).
    - Frozen before any test scoring: `hand_label_weight = 10x`, `t* = 0.21`.

```python
# src/m1_fields/05_06_train_classify.py:65-85 (v001 kNN & RF calls, condensed to 12 lines)
    knn_classifier = ee.Classifier.smileKNN(k=7).train(
        features=training_fc, classProperty="stratum", inputProperties=feature_names
    )
    rf_classifier = ee.Classifier.smileRandomForest(numberOfTrees=100).train(
        features=training_fc, classProperty="stratum", inputProperties=feature_names
    )
```

```python
# src/m1_fields/10_export_winner_and_maps.py:129-137 & 147-148 (v003 Improved RF, 11 lines)
        clf = (
            ee.Classifier.smileRandomForest(
                numberOfTrees=int(imp["number_of_trees"]),
                minLeafPopulation=int(imp["min_leaf_population"]),
                seed=int(imp["seed"]),
            )
            .setOutputMode("PROBABILITY")
            .train(features=final_train_fc, classProperty="is_strawberry", inputProperties=BAND_NAMES)
        )
        prob_img = embeddings.classify(clf)
        raw_sb = prob_img.gte(float(imp["t_star"])).And(is_land)
```

---

## (e) Post-Processing, Patch Filter & Area Calculation (`MEAN` Pyramiding Bug)

- **Binary mask & patch filter:** Both `v001` (`05_06_train_classify.py:108-124`) and `v003` (`10_export_winner_and_maps.py:157-164`) convert strawberry predictions to a `0/1` byte image (`strawberry_mask`) and drop connected patches smaller than **`50` pixels (`0.5 ha` at `10 m`)** using 8-connected `connectedPixelCount(50, True).gte(50)`. `v003` additionally applied `.And(is_land).clip(study_geom_94)` so permanent water (`WC Map == 80`) was strictly `0.00 ha`.
- **`MEAN` pyramiding bug (caught in `v002` reconciliation, `src/m1_fields/reconcile_m1.py:118-161`):**
  - `05_06_train_classify.py:136-160` exported `m1_mask_knn_2022` and `m1_mask_rf_2022` without specifying `pyramidingPolicy`, so Earth Engine defaulted to **`pyramidingPolicy="MEAN"`** on an integer `0/1` byte band.
  - When `compute_benchmark_tables.py:81-89` downsampled `m1_mask_rf_2022` to `30 m` (`rf_img.reproject(crs="EPSG:3310", scale=30)`) and ran `reduceRegion` without `crs="EPSG:3310"`, mixed `0/1` boundary pixels averaged `>= 0.5` and rounded upward to `1`, inflating RF area by **`+995.65 ha` (`+8.15%`)** (`13,169.1 ha` in `v001/pixel_agreement.csv` vs `12,205.4 ha` in `v001/strawberry_hectares_by_zone.csv` vs true `12,218.30 ha` across all 108 blocks).
- **Fix (`v002`–`v005`):** All raster areas from `v002` onward were computed at native **`10 m`** in **`EPSG:3310`** using **`ee.Image.pixelArea().divide(1e4)`** (`reconcile_m1.py:114-124, 189-196`; `08_train_samples_and_water_audit.py:94-116`; `10_export_winner_and_maps.py:325-356`), reconciling zonal totals and pixel agreement to `<= 0.03 ha`. In `v003` (`10_export_winner_and_maps.py:210`), `m1_mask_best_2022` was exported with explicit `pyramidingPolicy={"strawberry_mask": "MODE"}`.

```python
# src/m1_fields/10_export_winner_and_maps.py:157-164 & 203-212 (15 lines combined)
    filtered = (
        raw_sb.updateMask(raw_sb.connectedPixelCount(min_patch, True).gte(min_patch))
        .unmask(0)
        .And(is_land)
        .clip(study_geom_94)
        .byte()
        .rename("strawberry_mask")
    )
# Export with MODE pyramiding (L203-212):
    task_asset = ee.batch.Export.image.toAsset(
        image=best_img, description="m1_mask_best_2022_asset", assetId=asset_id,
        region=study_geom_94, scale=10, crs=crs,
        pyramidingPolicy={"strawberry_mask": "MODE"}, maxPixels=1e9,
    )
```

---

## (f) Blind Evaluation, Stratum Weighting, Bootstrap CIs & Olofsson Area

- **Blind test set (`07_merge_labels.py:92-145, 220-245`; `09_cv_tune_and_score.py:296-336`):** `260` stratified candidates were generated from CDL 2022 (`generate_candidates.py:204-225`) and exported strictly blind (`point_id, block_id, lon, lat` only). Split was assigned strictly by `block_id` (`189 test / 71 train`, correcting `point_id 64` which snapped `0.59 m` across a block edge into train block `81`). After Denise labeled all `260` points on May 2022 NAIP (`b01–b06`) and dropped `8` `unsure` (`6` test, `2` train), **`183` valid blind test labels** remained across `28` land test blocks: **`30` strawberry, `102` other_crop, `51` non_crop** (`71` from Stratum 1, `67` from Stratum 2, `45` from Stratum 3).
- **Horvitz–Thompson stratum weights (`08_train_samples_and_water_audit.py:201-285`, `outputs/m1_fields/v003/stratum_areas_Ah.csv`):** Exact stratum areas `A_h` (`30 m`, `EPSG:3310`, matching `generate_candidates.py:175-190`) in the test blocks were:
  - Stratum 1 (CDL 221, `conf >= 50`): `465.72 ha` → **`W_1 = 0.011278`**
  - Stratum 2 (Other crop): `4,458.76 ha` → **`W_2 = 0.107972`**
  - Stratum 3 (Non-crop): `36,370.98 ha` → **`W_3 = 0.880750`**
- **Precision, Recall, F1 & Bootstrap CIs (`09_cv_tune_and_score.py:64-151`):** Both unweighted and Horvitz–Thompson stratum-weighted Precision, Recall, and F1 were computed in a single pass (`09_cv_tune_and_score.py:394-455`; DWR scored identically in `12_score_and_diagnose_dwr.py:168-223`), with percentile `95%` bootstrap CIs (`B = 2,000`, `seed = 42`; stratified resampling within each stratum `h` for weighted metrics).
- **Olofsson et al. (2014) area-adjusted estimate (`09_cv_tune_and_score.py:154-181, 458-472`; `outputs/m1_fields/v003/area_adjusted_estimate.json`):** Using Eq. 10–11 over the `122,615.90 ha` land-only study area: estimated strawberry proportion `p_hat = 0.028008` (`SE = 0.005692`) → **`3,434.2 ha`** (`SE = 697.9 ha`; analytical `95% CI [2,066.4, 4,802.1] ha`; stratified bootstrap `95% CI [2,167.5, 4,779.0] ha`).

```python
# src/m1_fields/09_cv_tune_and_score.py:82-99 (stratum-weighted metrics, 15 lines)
    p11 = p10 = p01 = p00 = 0.0
    for h, wh in stratum_weights.items():
        mask = strata == h
        nh = int(np.sum(mask))
        if nh == 0:
            continue
        yt, yp = y_true[mask], y_pred[mask]
        p11 += wh * float(np.mean((yt == 1) & (yp == 1)))
        p10 += wh * float(np.mean((yt == 0) & (yp == 1)))
        p01 += wh * float(np.mean((yt == 1) & (yp == 0)))
        p00 += wh * float(np.mean((yt == 0) & (yp == 0)))
    prec = p11 / (p11 + p10) if (p11 + p10) > 0 else 0.0
    rec = p11 / (p11 + p01) if (p11 + p01) > 0 else 0.0
    f1 = 2.0 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
```

---

## (g) Module 1 Version History (`v001–v005`)

| Version | Git Commit | What Changed | Why | Best Stratum-Weighted Test F1 (`n = 183`) |
|---|---|---|---|---|
| `v001` | `68fea63`, `acd9988`, `824f816` | Built `108` 4 km blocks, `260` blind NAIP candidates, `9,000`-pt `1:1:1` CDL train set (`crop < 60` bug), overnight `smileKNN (k=7)` & `smileRandomForest (100 trees)` `10 m` masks with `50`-px filter. | Initial 2022 prototype benchmark before NAIP labeling completed. | Pending NAIP labels *(later scored in `v003`: RF `0.224`, kNN `0.142`)* |
| `v002` | `0d60348` | No retraining; caught & fixed `MEAN` pyramiding `+995.65 ha` area discrepancy with native `10 m` `EPSG:3310` `pixelArea()`, audited `0/9,000` test leakage, flagged `point_id 64` boundary snap, identified `14` `>90%`-water blocks. | Reconcile `v001` area mismatch and audit split integrity before scoring. | Same masks as `v001` (still pending NAIP labels) |
| `v003` | `0ab3118` | Merged `252` valid NAIP labels (`183` test / `69` train), excluded `14` water blocks (`94` land blocks), fixed `crop < 60` via `cultivated == 2`, built `1:5:10` (`15,996` clean CDL pts) + `10x` train hand labels, tuned `200`-tree probability RF (`t* = 0.21`), scored 4 models in one pass, exported `m1_mask_best_2022` (`MODE` pyramiding). | Fix `v001` class-definition/imbalance bugs and score all models blindly. | Overnight RF `0.224`, Improved RF `0.151`, kNN `0.142`, CDL `0.109` *(all `<= 0.224`)* |
| `v004` | `ca90813` | Retired AlphaEarth/CDL classifiers (`TDD §6`); fetched DWR/Land IQ 2022 Final polygons (`T20` in any crop col: `2,056` fields, `9,967.82 ha`), verified `T20` legend & NAIP dates (`May 14–19`), ran 5-model scoring + disagreement diagnostics. | All AlphaEarth/CDL models failed accuracy bar; diagnostics exposed `14/17` DWR FPs were `CROPTYP1 = T20` fall-2021 rotated beds. | DWR any-column `T20`: `0.671` `[0.465, 0.817]` |
| `v005` | `c759fab` | Restricted DWR 2022 Final to **`MAIN_CROP == 'T20'`** (`1,459` fields, `6,227.29 ha`), rebuilt M3 field-to-cell lookup, ran full-county Crop Report cross-check (`0.905` Santa Cruz, `1.196` Monterey, `1.141` combined), rendered 4-class map. | Isolate active spring–summer 2022 harvest footprint; approved as final M1 field map. | **DWR `MAIN_CROP == T20`: `0.743` `[0.541, 0.882]`** |

---

## (h) Model Comparison Results (`n = 183` Blind Test Labels, `94` Land Blocks)

Sources: `outputs/m1_fields/v004/test_accuracy_all_5_models.csv`, `outputs/m1_fields/v003/pixel_agreement_overnight_land_only.csv`, `outputs/m1_fields/v004/dwr_2022_area_by_band_and_county.csv`, `outputs/m1_fields/v005/dwr_main_2022_area_by_band_and_county.csv`, and `PROJECT_STATE.md:9, 36` (verified against `m1_fields_dwr_main_2022.geoparquet` using identical `09_cv_tune_and_score.py` functions, `B = 2,000`, `seed = 42`).

| Model | Stratum-Weighted F1 `[95% CI]` | W-Precision `[95% CI]` | W-Recall `[95% CI]` | Unweighted F1 `[95% CI]` (`TP/FP/FN/TN`) | Mapped Area (ha, `94` land blocks) |
|---|---|---|---|---|---|
| Overnight kNN (`k=7`, `1:1:1`, `50`-px) | `0.142 [0.042, 0.331]` | `0.094 [0.026, 0.312]` | `0.287 [0.106, 0.506]` | `0.311 [0.182, 0.429]` (`14/46/16/107`) | `14,212.52` *(108-block v002: `14,346.64`)* |
| Overnight RF (`100` trees, `1:1:1`, `50`-px) | `0.224 [0.063, 0.469]` | `0.195 [0.047, 0.580]` | `0.264 [0.081, 0.473]` | `0.270 [0.135, 0.400]` (`10/34/20/119`) | `12,171.02` *(108-block v002: `12,218.30`)* |
| Improved RF (`200` trees, `1:5:10`, `10x` HL, `t*=0.21`, pixel-level) | `0.151 [0.032, 0.321]` | `0.334 [0.083, 0.606]` | `0.097 [0.020, 0.231]` | `0.254 [0.109, 0.394]` (`8/25/22/128`) | *Not recorded (retired before post-export area run)* |
| CDL 221 as-is (`USDA/NASS/CDL/2022`) | `0.109 [0.057, 0.179]` | `0.173 [0.089, 0.282]` | `0.079 [0.041, 0.145]` | `0.275 [0.155, 0.388]` (`14/58/16/95`) | `1,326.60` *(108-block v002: `1,328.11`)* |
| DWR 2022 Final (any crop col `== T20`) | `0.671 [0.465, 0.817]` | `0.715 [0.496, 0.894]` | `0.632 [0.401, 0.838]` | `0.597 [0.444, 0.732]` (`20/17/10/136`) | `9,967.82` (`2,056` polygons) |
| **DWR 2022 Final (`MAIN_CROP == T20`, Adopted)** | **`0.743 [0.541, 0.882]`** | **`0.902 [0.719, 1.000]`** | **`0.632 [0.401, 0.838]`** | **`0.755 [0.609, 0.870]`** (`20/3/10/150`) | **`6,227.29`** (`1,459` fields) |

*Reference benchmarks: Olofsson (2014) area-adjusted estimate from the `183` blind test labels = `3,434.2 ha` (`95% CI [2,066.4, 4,802.1] ha`); full-county 2022 County Crop Reports (USDA NASS/CDFA) = `1,040.0 ha` Santa Cruz + `4,451.5 ha` Monterey (`5,491.6 ha` net harvested vs `6,267.5 ha` full-county DWR `MAIN_CROP == T20` gross field area, ratio `1.141`).*

---

## (i) Why AlphaEarth Was Retired (Plain Language)

All AlphaEarth strawberry classifiers were retired because **every model trained from CDL pseudo-labels scored poorly on the independent blind NAIP test set** (stratum-weighted F1 `0.14–0.22`, with overlapping `95%` CIs), far below California DWR/Land IQ's official 2022 field map (`MAIN_CROP == T20` F1 `0.743`, precision `90.2%`). The root failure was not the AlphaEarth embeddings themselves — it was the training labels: USDA CDL 2022 misclassified most Central Coast strawberry fields (`F1 = 0.109`, weighted precision `17.3%`, weighted recall `7.9%`), and the `66` train blocks contained only `9` hand-labeled strawberry points (all coastal), too few to override `15,996` noisy CDL labels or stabilize the probability threshold `t*`. Adopting DWR `MAIN_CROP == T20` replaced a noisy `12,000–14,000 ha` over-mapped mask with `1,459` verified field polygons (`6,227.29 ha`) that matched both blind May 2022 NAIP imagery and county crop reports (`ratio 1.14` gross vs net harvested).

---

## Lessons & Future Work

### Key Lessons Learned
1. **A classifier is only as good as its training labels:** CDL 2022 had a stratum-weighted strawberry F1 of just **`0.109`** against blind May 2022 NAIP labels (`17.3%` precision, `7.9%` recall), and overlapped DWR `MAIN_CROP == T20` on only **`389.56 ha`** (`~390 ha`, `outputs/m1_fields/v005/pixel_agreement_dwr_main_vs_cdl.csv`) out of `6,227.29 ha` mapped by DWR and `1,326.60 ha` mapped by CDL. Training AlphaEarth on CDL taught the models CDL's errors.
2. **Too few train-block positive hand labels:** Because `75%` of strawberry candidates were allocated to the blind test blocks to achieve reliable accuracy CIs, only **`9`** valid strawberry hand labels fell in the train blocks — all `9` in the Coastal `<10 km` band (`0` Mid-Valley, `0` Inland). Replicating `9` coastal points `10x` boosted in-block CV (`0.598`) but could not generalize to unseen Mid-Valley and Inland test blocks (`test F1 = 0.151`, recall `9.7%`).
3. **In-year crop rotation vs. annual embeddings:** Central Coast beds routinely rotate within a single water year (e.g., fall strawberries rotated to spring lettuce/cole crops — exposed by `14/17` DWR any-column test false positives having `CROPTYP1 = T20` while `MAIN_CROP` was lettuce/cole/grain). An annual summary embedding blends all crops grown in the calendar year into one vector, making May-only harvest footprints harder to separate from rotated fields.
4. **Validation checkpoints caught five real bugs before downstream heat analysis:**
   - The `v001` `crop < 60` filter omitting specialty vegetables (`lettuce 227`, `broccoli 214`, `celery 226`, `vineyards 69`);
   - Integer `0/1` `MEAN` pyramiding inflating `30 m` RF area by `+995.65 ha` (`+8.15%`);
   - `14` `>90%`-water coastal blocks and `35–117 ha` of overnight predictions falling on WorldCover permanent water;
   - `point_id 64` snapping `0.59 m` across a train/test block boundary during `30 m` `stratifiedSample`;
   - DWR `WY2022` any-column `T20` capturing fall-2021 rotated beds (`9,968 ha`) vs active spring–summer `MAIN_CROP == T20` (`6,227 ha`).

### Future Work
1. **California multi-year transfer with DWR supervision:** Train an AlphaEarth classifier directly on **DWR 2022 Final `MAIN_CROP == T20` field polygons** (high-precision, multi-band coverage across Coastal, Mid-Valley, and Inland zones) instead of CDL, and test temporal transfer to years without a published DWR crop map (e.g., `2017`, `2024–2025`), validating against independent NAIP/Planet imagery.
2. **Outside California (where no DWR map exists):** Restrict CDL training to high-confidence core pixels only where CDL has verified regional accuracy, pair with a balanced local ground-truth or high-resolution photo-interpretation sample across all sub-regions, and always score blindly before scaling.
3. **Seasonal / multi-year features:** Supplement annual AlphaEarth embeddings with **seasonal (spring–summer vs. fall) Sentinel-2 / PlanetScope phenology features** (e.g., plastic-mulch brightness/SWIR and green-up timing across May–Oct) to distinguish active summer strawberry beds from rotated fall/winter beds.
