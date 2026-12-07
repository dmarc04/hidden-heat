# Hidden Heat: agent process report (append-only)

Purpose: a stage-by-stage record of how an agentic geospatial pipeline was built. It's my learning record and the source for TDD §3.3, §6 (failed methods), §8.1 (benchmarks), and the AI disclosure.

## Entry template (agent: copy it, fill it in, append with `>>`, and don't reread the whole file)
```
### <YYYY-MM-DD HH:MM PT> · <M1|M2|M3|LIT|SETUP> · <Specify|Plan|Build|Self-correct|Checkpoint> · iter <n>
- Model: <model name shown in Antigravity>
- What & why: <2–4 sentences>
- Files / versions: <paths, commit hash if any>
- Checks: <check: pass/fail (value)>
- Errors → fix: <error type: cause → fix>   (tag [TDD §6] if a method was abandoned)
- Performance: <runtime, EE task time, rows exported>   (tag [TDD §8.1])
- Usage proxy: turns <n> · tool calls <n> · files read <n> · cost class <S|M|L>
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: ____
- Learning note: <1–3 plain sentences explaining the concept behind this step>
```

## Entries

### 2026-11-23 02:25 PT · SETUP · Checkpoint · iter 1
- Model: Gemini 3.8 Flash
- What & why: Established the workspace foundation for Module 1 prototyping. Created a Python 3.12 virtual environment (Python 3.12.10, earthengine-api 1.5.4) with locked dependencies, configured strict TODO guardrails in config.py, initialized Earth Engine, verified all required catalog datasets, created the EE assets folder, and submitted an export smoke test to Drive.
- Files / versions: requirements.txt, requirements.lock.txt, src/common/config.py, src/common/ee_init.py, src/common/check_catalog.py, src/common/smoke_test.py, tests/test_config.py
- Checks: Python 3.12.10 (pass); pip check (pass); test_config.py 4 tests (pass); ee_init.py (pass, EE OK); check_catalog.py all datasets verified with 100% 2025 AlphaEarth coverage and 57 NAIP 2022 DOQQs (pass); asset folder created (pass); smoke test task submitted (pass, READY)
- Errors → fix: Sandbox blocked pip install network -> ran outside sandbox; EE date parsing on pre-1970 timestamps failed with native Python datetime on Windows -> resolved using ee.Date(...).format('YYYY-MM-dd'); initial CDL .first() check caught 1997 single band -> added 2022 prototype band inspection confirming confidence band presence for 2017-2023 [TDD §6]
- Performance: Catalog check runtime ~2 min; Smoke test export task submitted (Task ID: ZNTZV2NV74XAVRBNKXNIYOLY) [TDD §8.1]
- Usage proxy: turns 2 · tool calls 35 · files read 12 · cost class M
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: PyWBGT deferred to Colab; DWR water year vs calendar year noted; AlphaEarth 2025 pixel coverage check added.
- Learning note: Earth Engine ImageCollections span decades, and metadata or band structure can evolve across collection vintages (e.g. CDL adding confidence in 2008 and dropping it in 2024; NAIP moving from 3-band to 4-band). Checking both .first() and the prototype year ensures the pipeline does not make false assumptions about band availability.

### 2026-11-23 02:33 PT · SETUP · Checkpoint · iter 2
- Model: Gemini 3.8 Flash
- What & why: Performed final pre-approval verifications for Setup: confirmed credentials file existence, reran ee_init.py, verified export smoke test completion, inspected raw CDL 2023-2025 bands, and queried 2022 NAIP acquisition timing.
- Files / versions: PROJECT_STATE.md, logs/PROCESS_REPORT.md, logs/usage_log.csv
- Checks: credentials file exists (pass, 357 B); ee_init.py raw output (pass, "EE OK"); task ZNTZV2NV74XAVRBNKXNIYOLY (pass, COMPLETED, file: hidden_heat_setup_smoke_test.csv); CDL 2023-2025 bands extracted (pass); NAIP 2022 acquisition month verified (pass, 100% May 2022).
- Errors → fix: None.
- Performance: Task ZNTZV2NV74XAVRBNKXNIYOLY EECU usage: 0.00035 s [TDD §8.1]
- Usage proxy: turns 3 · tool calls 44 · files read 14 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: 2022 chosen for DWR ground-truth availability; CDL missing confidence in 2024+ recorded as scaling constraint; NAIP temporal limits recorded.
- Learning note: NAIP imagery over agricultural areas often has distinct campaign flight windows. Knowing that all 57 DOQQs for our study area were flown in May 2022 confirms they represent early-season canopy conditions right at harvest commencement.

### 2026-11-23 04:08 PT · M1 · Plan · iter 1
- Model: Gemini 3.8 Flash
- What & why: Updated Module 1 implementation plan with Denise's revised blind labeling protocol, 70/30 stratified 4 km block design, and decoupled sampling architecture. Verified candidate asset generation (260 features, blind properties only) and local secret strata key. Built Earth Engine Code Editor labeling helper script (src/m1_fields/labeling_helper.js).
- Files / versions: src/m1_fields/generate_candidates.py, src/m1_fields/labeling_helper.js, outputs/m1_fields/v001/candidate_strata.csv, config.yaml, PROJECT_STATE.md
- Checks: EE candidate asset exists (pass, 260 features); task 63R575HMLQEWBA7ECEB7UBVE (pass, COMPLETED); properties blind ['block_id', 'lat', 'lon', 'point_id'] (pass); candidate_strata.csv (pass, 260 rows: 100 strawberry, 100 other_crop, 60 non-crop; 75 strawberry in test); test_config.py 4 tests (pass).
- Errors → fix: Quota cut-off during previous turn -> verified completed task and output artifacts without rerunning; restored generate_candidates.py script for reproducibility.
- Performance: Candidate generation and EE export task runtime ~2 min [TDD §8.1]
- Usage proxy: turns 2 · tool calls 22 · files read 8 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Strict blind labeling protocol adopted; candidates sampled once in Python; test blocks prioritized for hand labels; 4 km spatial blocks stratified by zone and strawberry presence.
- Learning note: Generating and decoupling candidate sample coordinates from land cover attributes ensures true double-blind visual evaluation in Earth Engine Code Editor, preventing operator confirmation bias during manual aerial image interpretation.

### 2026-11-23 04:16 PT · M1 · Step 0 · iter 2
- Model: Gemini 3.8 Flash
- What & why: Upgraded labeling_helper.js with multi-batch export architecture (naip_labels_2022_b01, b02...) and dynamic resume-loader to prevent Earth Engine task overwrite errors. Analyzed and reported test/train block counts by zone (coastal, margin, inland). Marked unverified citations UNVERIFIED per course AI policy in plan and docs/LIT_REVIEW.md.
- Files / versions: src/m1_fields/labeling_helper.js, src/m1_fields/generate_candidates.py, docs/LIT_REVIEW.md, module1_implementation_plan.md, PROJECT_STATE.md
- Checks: multi-batch export and resume in labeling_helper.js (pass); block distribution by zone: coastal (11 test / 13 train), margin (6 test / 10 train), inland (8 test / 13 train) (pass); parameter table citations marked UNVERIFIED (pass); test_config.py 4 tests (pass).
- Errors → fix: Earth Engine table export fails if asset ID already exists -> switched to numbered batch assets (b01, b02...) and automated loader merging in Code Editor script [TDD §6].
- Performance: candidate generation and multi-batch asset design verified [TDD §8.1].
- Usage proxy: turns 3 · tool calls 33 · files read 12 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Multi-batch export adopted to prevent EE overwrite failures; unverified citations marked UNVERIFIED to uphold research integrity; candidate blocks partitioned by coastal, mid-valley, and inland zones.
- Learning note: Earth Engine export tasks enforce asset immutability, failing outright rather than overwriting existing table assets. Decomposing iterative labeling into sequential numbered batches (b01, b02...) combined with dynamic collection merging provides robust crash-recovery and uninterrupted resumability in the Code Editor.

### 2026-11-23 04:35 PT · M1 · Step 0 · iter 3
- Model: Gemini 3.8 Flash
- What & why: Fixed Earth Engine Code Editor JavaScript bugs in labeling_helper.js: corrected ee.data.listAssets signature, transitioned resume logic to load the single authoritative latest cumulative batch, added coordinate property export and geometry fallback, replaced alert dialogs with an in-panel milestone banner, and implemented deterministic seeded shuffling (seed 42) while hiding point_id from the UI to protect double-blind evaluation.
- Files / versions: src/m1_fields/labeling_helper.js
- Checks: listAssets signature updated (pass); cumulative batch loader (pass); highlight layer vis params {min: 1, max: 2} (pass); seeded shuffle distribution verified across 260 points (pass).
- Errors → fix: [TDD §6] ee.data.listAssets({parent: ...}) converted object to string "[object Object]" leading to missing public asset error -> fixed to ee.data.listAssets(folder, {}, callback); sequential point_id correlated with CDL stratum -> fixed with seed 42 Fisher-Yates shuffle and UI obfuscation.
- Performance: Code Editor client startup optimized by loading only the single authoritative latest batch [TDD §8.1].
- Usage proxy: turns 4 · tool calls 42 · files read 15 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Corrected Code Editor API signature; authoritative single-batch resume adopted; strict double-blind order randomization enforced.
- Learning note: In the Earth Engine JavaScript API, ee.data.listAssets expects positional parameters (folderPath, paramsObject, callback) rather than a single config dictionary. Passing an object as the first parameter causes string coercion to '[object Object]', which GEE prepends with the public asset root.

### 2026-11-23 05:15 PT � M1/M2 � Build � iter 1
- Model: Gemini 3.8 Flash
- What & why: Executed the overnight 2022 prototype benchmark end-to-end. Built spatial block design, AlphaEarth 2022 mosaic, assembled 9,000 CDL training points across train blocks, trained smileKNN (k=7) and smileRandomForest (100 trees), exported 10 m strawberry masks with 50-pixel connected filter, and generated all M1 benchmark deliverables (block map, 3 NAIP sample inspection maps, zonal hectares, pixel agreement). Extracted hourly ERA5-Land weather across 13 grid cells for May 1�Oct 31, 2022 (asserting 4,416 hours per cell), and computed Liljegren WBGT via thermofeel with Erbs et al. (1982) direct-beam fraction.
- Files / versions: src/m1_fields/blocks.py, src/m1_fields/01_block_design.py, src/m1_fields/03_04_export_samples.py, src/m1_fields/compute_benchmark_tables.py, src/m1_fields/render_benchmark_maps.py, src/m2_wbgt/preview_pipeline.py, outputs/m1_fields/v001/benchmark/*, outputs/m2_wbgt/v000_preview/*, outputs/OVERNIGHT_SUMMARY.md
- Checks: Block split (pass, 108 blocks: 75 train / 33 test); training samples export W267WMNXTCMZCHZQEKKRUYZM (pass, 9,000 pts); RF asset export QYK3KXQLO6VGF6VWFGOSWVED (pass, COMPLETED); M1 benchmark outputs (pass, all 6 deliverables generated); ERA5-Land hourly assertion (pass, exactly 4,416 hours for all 13 cells); radiation QC (pass, 0 negative hours, 0 solar constant exceedances); Parquet table (pass, 57,408 rows).
- Errors -> fix: Export table failed with null geometry -> set geometries=True; CDL strawberry confidence never exceeds 68 in study area -> adjusted threshold from 80 to 50 [TDD �6]; interactive kNN reduceRegion timed out after 5m -> relied on batch export cluster and computed metrics from materialized RF asset [TDD �6]; M2 cell coordinate float match -> indexed directly from unique coordinates in DataFrame.
- Performance: M1 Block design 25s; Training samples export 121s; RF mask export 2,679 EECU-s (~4 min); kNN mask export running (task CDYE3FDQP6EGU3PS6EGEMLLT); M2 extraction 12s (57,408 records); WBGT calculation 15s. [TDD �8.1]
- Usage proxy: turns 8 � tool calls 62 � files read 18 � cost class L
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Overnight 2022 prototype benchmark approved.
- Learning note: Specialty crop classes like strawberries often exhibit significantly lower confidence scores in national land cover products like CDL due to spectral similarities with other plastic-mulched vegetable crops. Checking the empirical distribution of confidence scores in the study area prevents accidental zero-sample queries.

### 2026-12-03 00:40 PT � M2/M1 � Build � iter 1
- Model: Gemini 4
- What & why: Fixed M2 radiation timing (mid-hour zenith t - 30 min) and low-sun direct-beam spike (fdir = 0 for zenith > 85 deg), audited 10 m -> 2 m wind scaling in thermofeel, built ONE shared open-ocean Monterey Bay shoreline distance & unified provisional zone module (<10 / 10-20 / >=20 km) using ESA WorldCover v200 morphological opening and US Census TIGERweb place labels, checked kNN/RF batch task completion, reconciled M1 RF/kNN/CDL areas at native 10 m EPSG:3310 into v002 (no retraining), audited candidate splits & 9,000-point training leakage, and computed per-block land fraction across all 108 blocks.
- Files / versions: src/common/zones.py, src/m2_wbgt/run_wbgt_v001.py, src/m1_fields/reconcile_m1.py, outputs/m2_wbgt/v001/*, outputs/m1_fields/v002/benchmark/*, PROJECT_STATE.md
- Checks: WorldCover bands ['Map'] (pass); shoreline landmarks Castroville 3.67 km / Watsonville 7.12 km / Salinas 13.96 km / Elkhorn Slough 3.12 km (pass); SSRD vs cos(zenith) r(t-30m)=0.9844 > r(t)=0.9677 (pass); fdir cutoff 1,487/57,408 hrs changed, max |dWBGT|=6.74 C, 0 NaNs (pass); 19-20 PDT heavy REL exceedances = 0 across all 13 cells (pass); kNN asset task CDYE3FDQP6EGU3PS6EGEMLLT SUCCEEDED (pass); v002 RF/kNN/CDL zonal vs agreement reconciliation diff <= 0.03 ha (pass); m1_train_samples_2022 in test blocks = 0/9,000 by block_id and spatially (pass); candidate split check caught 1 edge-pixel mismatch (point_id 64, 0.59 m inside train block 81; 0/108 block split mismatches); 14 blocks >90% water (0 candidates).
- Errors -> fix: EE chained fastDistanceTransform + connectedPixelCount(1024) at 50 m ran >2 min -> replaced with morphological opening (750 m at 100 m) + reduceToVectors + largest polygon (Monterey Bay) in Shapely (~5 s) [TDD �6]; v001 RF area 30 m mismatch (+995.65 ha) traced to integer byte pyramidingPolicy='MEAN' rounding 0/1 boundary pixels upward at 30 m + missing crs='EPSG:3310' -> fixed at native 10 m EPSG:3310 via ee.Image.pixelArea() [TDD �6]; point_id 64 fell 0.59 m across block border during 30 m CDL stratifiedSample -> flagged to assign split strictly by block_id in Step 8 [TDD �6].
- Performance: zones.py 5 s; M2 v001 rerun 4.5 s (57,408 rows); M1 reconcile_m1.py 22.2 s; kNN asset export CDYE3FDQP6EGU3PS6EGEMLLT 35m 24s (75,404 EECU-s); RF asset export QYK3KXQLO6VGF6VWFGOSWVED 3m 30s (2,679 EECU-s) [TDD �8.1]
- Usage proxy: turns 3 � tool calls 28 � files read 9 � cost class M
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Approved <10/10-20/>=20 km provisional distance bands, WorldCover v200 open-ocean shoreline, v002 versioning, 9,000-point leakage assertion, TIGERweb place labels, and >= operator.
- Learning note: Two subtle geospatial traps appeared and were caught by validation checks: (1) aligning instantaneous solar zenith with ERA5-Land preceding-hour averaged radiation (t - 30 min) and gating fdir above 85 deg zenith eliminates multi-degree sunset WBGT artifacts; (2) downsampling an integer 0/1 mask stored with MEAN pyramiding inflates patch boundaries by ~8% because fractional 0.5 boundary averages round up to 1.

### 2026-12-03 01:35 PT � M1 � Build (Step 8 / v003) � iter 1
- Model: Gemini 4
- What & why: Merged Denise's 6 NAIP hand-label batches (naip_labels_2022_b01-b06 -> naip_labels_2022, 252 valid after dropping 8 unsure), computed land-only study area (94 land blocks, WorldCover water excluded) and audited overnight RF/kNN/CDL water overlap, computed exact generate_candidates.py A_h stratum areas, built and exported improved 1:5:10 CDL train-block samples (m1_train_samples_v002_2022, fixing overnight crop<60 omission and including wetlands/natural vegetation), tuned binary probability RF via 5-fold GroupKFold CV on train blocks comparing 1x vs 10x hand-label replication on stratum-weighted OOF F1, scored all 4 models in ONE PASS on the 183 valid test labels (sampling exported overnight RF/kNN assets directly), selected improved RF per overlapping-CI rule, submitted full 10 m Asset + Drive COG exports (MODE pyramiding), and rendered the 6-class overnight EPSG:3310 study-area map.
- Files / versions: src/m1_fields/07_merge_labels.py, src/m1_fields/08_train_samples_and_water_audit.py, src/m1_fields/09_cv_tune_and_score.py, src/m1_fields/10_export_winner_and_maps.py, outputs/m1_fields/v003/*, PROJECT_STATE.md
- Checks: Merge dedup 1,010 -> 260 -> 252 valid (8 unsure dropped), 0 unknown point_ids, 0 block mismatches, 0 in 14 water blocks (pass); land-only 94-block area = 1,226.16 km^2 (pass); overnight water overlap RF=35.38 ha / kNN=117.15 ha / CDL=1.51 ha (flagged -> masked to 0 in v003); v002 train export 16,000 pts -> 15,996 clean interior land pts (0 test leakage, 0 water); 5-fold CV 10x (OOF w-F1 0.5976, t*=0.21) > 1x (OOF w-F1 0.3960, t*=0.24) (pass); test scoring (n=183): overnight RF w-F1 0.224 [0.063,0.469], improved RF w-F1 0.151 [0.032,0.321] (highest w-precision 0.334), overnight kNN w-F1 0.142 [0.042,0.331], CDL w-F1 0.109 [0.057,0.179]; Olofsson area-adjusted estimate = 3,434.2 ha (95% CI [2,066.4, 4,802.1] ha).
- Errors -> fix: Overnight is_othercrop used crop < 60, omitting lettuce (227), broccoli (214), celery (226), caneberries (242), vineyards (69) -> fixed using cultivated == 2 [TDD �6]; 1/16,000 train sample touched shared block edge and 3 touched WC water edge due to grid snapping -> filtered server-side before training (15,996 clean); sampleRegions dropped 3/252 hand labels when embeddings filtered to study_geom_94 -> switched to filterBounds(pts_fc) + reduceRegions(first) (252/252 valid); CDL 221 itself has only 19.4% unweighted / 17.3% stratum-weighted precision and 7.9% stratum-weighted recall against May 2022 NAIP, limiting all CDL-supervised models [TDD �6].
- Performance: Merge 35.5 s (W6SQAFUIWDBLF7CBC2WAVKED, 0.004 EECU-s); v002 train export 121.3 s (U3RSSQHN6754DORFQCL6Q3BL, 2,668 EECU-s); 5-fold CV + test scoring 232.6 s; Winner exports submitted: KFMLF7Q65RSOACZP2VIBLVD5 (Drive COG, RUNNING 55%) & XQI7BDLT4FALGIG5TBAASSG3 (Asset, READY) [TDD �8.1]
- Usage proxy: turns 5 � tool calls 29 � files read 9 � cost class L
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Approved 1:5:10 ratios, CV-selected 1x vs 10x weight, stratum-weighted OOF/test F1, overlapping-CI tie-break to improved RF, exported-asset scoring of overnight RF/kNN, 6-class overnight + 4-class winner maps.
- Learning note: Evaluating models on independent blind NAIP labels with Horvitz-Thompson stratum weights exposed that CDL 221 itself is noisy for Central Coast strawberries (17.3% weighted precision, 7.9% weighted recall, vs Olofsson area-adjusted 3,434 ha). Training on noisy pseudo-labels caps F1 regardless of classifier architecture, motivating DWR 2022 T20 polygons or pure ground-truth supervision next.

### 2026-12-03 02:05 PT � M1 � Build (v004 DWR Field Map) � iter 1
- Model: Gemini 4
- What & why: Retired all AlphaEarth/CDL classifiers as a TDD �6 finding (all test F1 <= 0.31 with overlapping CIs; CDL 221 itself only 17.3% stratum-weighted precision / 7.9% recall; only 9 train-block strawberry labels made t* unstable) and adopted California DWR / Land IQ 2022 Final Statewide Crop Mapping (i15_Crop_Mapping_2022) as the Module 1 field map. Queried DWR REST service strictly for study-area bbox (10,231 polygons, DataStatus=Final), verified T20=Strawberries from the official Dec 2022 DWR Modified Standard Land Use Legend PDF (p. 4), selected all polygons with T20 in any crop column (2,056 polygons, 9,967.82 ha across 94 land blocks), uploaded m1_fields_dwr_2022 to EE, saved 0.997 MB GeoParquet and M3 field-to-cell lookup (13 ERA5-Land cells), verified actual NAIP flight dates at the 252 labels (2022-05-14 to 2022-05-19), scored DWR in a unified 5-model table, ran the 3-part label-vs-DWR diagnostic, and rendered the 4-class DWR-vs-CDL EPSG:3310 map and 2 NAIP chips.
- Files / versions: src/m1_fields/11_fetch_dwr_2022.py, src/m1_fields/12_score_and_diagnose_dwr.py, src/m1_fields/13_dwr_maps_and_chips.py, outputs/m1_fields/v004/*, .gitignore, PROJECT_STATE.md
- Checks: DWR REST Final verified (DataStatus={'Final': 10231}); T20 confirmed in Dec 2022 DWR legend PDF p. 4 (pass); NAIP 2022 dates at 252 labels = 2022-05-14 to 2022-05-19 across 44 DOQQs (pass); m1_fields_dwr_2022 EE asset upload SUCCEEDED with 2,056 features matching 0.997 MB GeoParquet (pass); 5-model test scoring (n=183): DWR any-col T20 stratum-w F1 = 0.671 [0.465,0.817] (w-prec 0.715, w-rec 0.632; unw F1 0.597 [0.444,0.732]) vs all AlphaEarth/CDL <= 0.224 w-F1 (pass); Diagnostic 5a/5c exposed 14/17 test FPs are CROPTYP1=T20 (fall 2021 beds rotated to spring 2022 lettuce/cole/grain before May NAIP; MAIN_CROP==T20 alone gives 6,227 ha, Santa Cruz 941 ha [2,324 ac vs ~2,500 ac report], w-prec 0.902, w-F1 0.743 [0.541,0.882]).
- Errors -> fix: gis.water.ca.gov/arcgis/rest/services/Planning only listed Parcels directly -> resolved official Final i15_Crop_Mapping_2022 MapServer via DWR AGOL item 8b0555ad7cb14dcab66901925427228a / CNRA open data portal; initial 2 NAIP chips used same seed=42 landing 180 m apart -> changed cdl_only seed=107 for distinct scenes; AlphaEarth/CDL models retired [TDD �6]; WY2022 CROPTYP1 fall-2021 rotation overlap documented [TDD �6].
- Performance: DWR bbox REST fetch + lookup + EE asset upload (PARLIO2OOAJCMSGCTYOOH4GI) 176.3 s; 5-model scoring & diagnostics 5 s; 4-class map & 2 NAIP chips 29.6 s; archived improved RF tasks KFMLF7Q65RSOACZP2VIBLVD5 & XQI7BDLT4FALGIG5TBAASSG3 both SUCCEEDED [TDD �8.1]
- Usage proxy: turns 3 � tool calls 24 � files read 8 � cost class M
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Retired AlphaEarth/CDL models; adopted DWR 2022 Final field map; verified NAIP dates; added M3 field-to-cell lookup; tracked <2 MB m1_fields_dwr_2022.geoparquet.
- Learning note: Cross-tabulating independent May 2022 NAIP hand labels against DWR multi-crop fields uncovered a key water-year phenology artifact: DWR WY2022 CROPTYP1 captures Oct-Dec 2021 tail-end strawberry beds that were rotated to lettuce or cole crops before May 2022, whereas MAIN_CROP==T20 isolates the active spring-summer 2022 harvest footprint (raising weighted precision from 71.5% to 90.2%).

### 2026-12-03 02:22 PT · M1 · Checkpoint · iter 6
- Model: Gemini 4
- What & why: Completed Module 1 checkpoint approval close-out (005) using DWR/Land IQ 2022 Final MAIN_CROP == 'T20' (1,459 fields, 6,227.29 ha; any-column T20 9,967.82 ha retained as sensitivity note only). Rebuilt the Module 3 field-to-cell lookup and per-cell / distance-band / Santa Cruz subset summaries, ran a full-county DWR REST cross-check against official 2022 County Agricultural Commissioners' strawberry acreage (USDA NASS/CDFA CSV), and updated the 4-class DWR-vs-CDL map and 10 m agreement table in EPSG:3310.
- Files / versions: src/m1_fields/14_v005_main_crop_closeout.py, outputs/m1_fields/v005/ (m1_fields_dwr_main_2022.geoparquet 0.729 MB, ield_to_cell_lookup.csv, strawberry_ha_per_era5_cell.csv, dwr_main_2022_area_by_band_and_county.csv, county_crop_report_comparison.csv, pixel_agreement_dwr_main_vs_cdl.csv, study_area_dwr_main_vs_cdl_4class_map.png), .gitignore, PROJECT_STATE.md, docs/LIT_REVIEW.md
- Checks: v005 lookup total = 1,459 fields / 6,227.29 ha across 13 cells (pass); GeoParquet 0.729 MB < 2 MB (pass); full-county DWR vs 2022 Crop Report ratios: Santa Cruz 0.905 (2,325.8 vs 2,570 ac), Monterey 1.196 (13,161.5 vs 11,000 ac), combined 1.141 (15,487.3 vs 13,570 ac, gross field vs net harvested area) (pass); 10 m land-only sum = 122,615.90 ha = 1,226.16 km² (pass); 4-class PNG visually inspected (pass)
- Errors → fix: None during v005 close-out execution.
- Performance: 14_v005_main_crop_closeout.py completed end-to-end (lookup rebuild + full-county REST query + EE 10 m agreement + PNG map) in 20.6 s; 0 new EE batch tasks needed (reused m1_fields_dwr_2022 with server-side MAIN_CROP == 'T20' filter) [TDD §8.1]
- Usage proxy: turns 4 · tool calls 15 · files read 8 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: M1 checkpoint approved — DWR 2022 Final MAIN_CROP == T20 adopted as final Module 1 field map; any-column T20 kept as sensitivity note only.
- Learning note: Comparing remote-sensing crop polygons against county agricultural commissioner crop reports checks external validity at the county scale; expecting a DWR/report ratio slightly above 1.0 (~1.14 combined) reflects the difference between gross mapped field area (which includes margins, headlands, and turn rows) and net harvested acres reported by growers.
### 2026-12-03 03:07 PT · M2 · Build (Steps 6-7, v002) · iter 1
- Model: Gemini 4
- What & why: Validated 2022 ERA5-Land weather inputs and v001 Liljegren WBGT against CIMIS stations (209 Watsonville West II, 129 Pajaro, 116 Salinas North, 214 Salinas South II; #19 Castroville disconnected 2019-11-20) without applying bias correction or altering v001 [TDD §7.2]. Migrated the CIMIS client to the May 19, 2026 StationWeb REST API (Ocp-Apim-Subscription-Key header), wrote Denise's approved hour-ending shift convention ([7..15] PDT with [6..14] and [8..16] sensitivity windows) into config.yaml, verified lag-0 solar alignment ( = 0.9707 pooled), compared URBAN_EXP vs verified Liljegren RURAL_EXP 2 m wind, computed unscaled 2 m station WBGT via 	hermofeel.liljegren.wbgt, evaluated NIOSH 415 W REL/RAL exceedances, and generated 4 validation figures in outputs/m2_wbgt/v002/.
- Files / versions: config.yaml, src/m2_wbgt/01_fetch_cimis_2022.py, src/m2_wbgt/02_validate_era5_vs_cimis.py, outputs/m2_wbgt/v002/ (9 CSVs + 4 PNGs; cimis_hourly_2022.parquet local/gitignored), PROJECT_STATE.md, docs/LIT_REVIEW.md
- Checks: 	ests/test_config.py 4/4 (pass); CIMIS batching <=1,440 < 1,750 recs/call & live metric units confirmed (pass); 0 duplicate timestamps & 0 physical-bound drops (pass); peak solar cross-correlation at lag 0 h for all 4 stations & pooled  = 0.9707 (pass); station WBGT 0 NaNs via unscaled 	hermofeel.liljegren.wbgt (pass); **pre-set ±1.0 °C rule: FAIL / STOP** — pooled shift-hour (07–15 PDT) WBGT bias = +1.585 °C (RMSE 2.684 °C; literal 06–15 check +1.515 °C); 3/4 stations flagged (209 +1.149 °C, 116 +2.420 °C, 214 +2.248 °C; 129 PASS +0.503 °C) [TDD §7.2]; all 4 PNG figures visually verified (pass)
- Errors → fix: (1) Legacy et.water.ca.gov/api/data returned F5 WAF "Request Rejected" / Azure APIM 404 because CIMIS migrated to modular StationWeb endpoints with Ocp-Apim-Subscription-Key header on May 19, 2026 → verified official docs at cimis.water.ca.gov/web-api/ and updated config.yaml +  1_fetch_cimis_2022.py [TDD §7.2]; (2) station_id merge dtype (int64 vs object from zones.py) → cast to int; (3) minor legend/label overlap on Fig 3 & Fig 4 → adjusted y-limit and upper-right legend placement, re-rendered and re-verified.
- Performance:  1_fetch_cimis_2022.py 28.3 s (20 chunked GETs, 17,760 raw hourly rows);  2_validate_era5_vs_cimis.py 5.7 s (1 interactive EE shoreline query, 0 EE batch tasks, 17,452 valid WBGT pairs, 4 PNGs) [TDD §8.1]
- Usage proxy: turns 8 · tool calls 33 · files read 14 · cost class M
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Pre-set ±1.0 °C STOP rule triggered (+1.585 °C pooled shift WBGT bias); stopped for Denise's decision on bias correction vs accepting v001 with irrigated-grass caveat, and URBAN_EXP vs RURAL_EXP wind exponent.
- Learning note: Validating reanalysis against station networks reveals both physical model limits (coarse ~11 km ERA5-Land smooths out Monterey Bay morning fog and Salinas Valley afternoon sea-breeze winds) and representativeness differences (CIMIS sits over cool, moist irrigated grass rather than warm plastic-mulched strawberry beds).
### 2026-12-03 14:30 PT · M2 · Build (Step 8, v003) · iter 1
- Model: Gemini 4
- What & why: Implemented Denise's approved M2 Step 8 protocol in a single fixed pass [TDD §7.2] [TDD §6]: switched 13-cell ERA5-Land 10 m -> 2 m wind scaling from 	hermofeel's hardcoded URBAN_EXP to verified EPA ISC3 / Liljegren RURAL_EXP ( .62 m/s 10 m floor -> [0.07, 0.07, 0.10, 0.15, 0.35, 0.55] ->  .13 m/s 2 m floor -> 	hermofeel.liljegren.wbgt directly, matching stations); computed month × local_hour additive linear-scaling offsets (grid − station) for WBGT and air temperature from the 4 active 2022 CIMIS stations (209, 129, 116, 214,   bins < 10); assigned nearest-station offsets (EPSG:3310) to all 13 cells (outputs/m2_wbgt/v003/, keeping both station-referenced primary and rural-uncorrected upper-bound series); ran in-sample, leave-one-station-out (LOSO), and Sep 4–9 heat-wave residual checks; printed all 4 physics transparency audits (RH/esat, Salinas 2022-06-21 solar noon check vs NOAA, Erbs S0/E0, Liljegren core lines); added verified TS12/TS13, EPA95, PVLIB_ERBS, BRI22, and SPE71 entries to docs/LIT_REVIEW.md.
- Files / versions: config.yaml, docs/LIT_REVIEW.md, PROJECT_STATE.md, src/m2_wbgt/03_bias_correct_rural_v003.py, outputs/m2_wbgt/v003/ (5 CSVs + 2 PNGs; weather_wbgt_2022.parquet local/gitignored)
- Checks: 	ests/test_config.py 4/4 (pass); Salinas 2022-06-21 solar check = 13:08 PDT, max elevation 76.77° vs NOAA ~13:07 PDT, ~76.8° (pass); rural WBGT   NaNs & exact 002 station exceedance match (41 REL, 451 RAL) (pass); min(n)=21 across 576 month × hour bins (  fallback bins) (pass); pooled shift WBGT bias: +1.375 °C (RMSE 2.556 °C) rural uncorrected ->  .000 °C (RMSE 1.850 °C) in-sample / +0.006 °C (RMSE 2.123 °C, all 4 stations within ±0.67 °C) LOSO (pass); Sep 4–9 HW shift WBGT residual = +0.894 °C in-sample / +0.967 °C LOSO (confirms non-stationarity under-correction per Teutschbein & Seibert 2013 HESS) [TDD §7.2]; ig1 & ig2 visually verified (pass)
- Errors → fix: Minor layout polish on ig1 (added box_inches='tight' to clear bottom x-label) and ig2 (moved legend above top panel to uncover Coastal zone header); 0 code/math errors. [TDD §6]: retired URBAN_EXP grid scaling in favor of RURAL_EXP for open farmland (-0.210 °C mean shift-hour WBGT change).
- Performance:  3_bias_correct_rural_v003.py completed in 5.5 s (100% local, 0 EE calls, 0 batch tasks, 57,408 hourly rows written) [TDD §8.1]
- Usage proxy: turns 4 · tool calls 21 · files read 6 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: Approved RURAL_EXP ( .62 m/s -> RURAL_EXP ->  .13 m/s) and 1-pass month × local_hour linear-scaling bias correction (ural_corrected = station-referenced irrigated-grass primary; ural_uncorrected = upper bound).
- Learning note: Leave-one-station-out cross-validation tests whether bias offsets transfer to unmonitored cells: Salinas Valley offsets transfer within ±0.17 °C across 17 km, while Pajaro–Watsonville microclimate contrast yields ±0.66 °C, and a monthly mean offset leaves ~+0.9 °C during extreme heat waves—illustrating why reporting both station-referenced and uncorrected upper-bound series is honest geospatial practice.
### 2026-12-03 22:07 PT · M3 · Build (Fast Track v001) · iter 1
- Model: Gemini 4
- What & why: Recorded Module 2 checkpoint approval (c78b209) with revised [min, max] framing (station-referenced estimate primary vs grid estimate, not "upper bound") and logged M2 limitations (E0=1 in Erbs, +0.9 °C Sep 4–9 heat-wave residual, ±0.65 °C coastal LOSO). Implemented Module 3 Fast Track (outputs/m3_rules/v001/) [TDD §5.1] [TDD §7.3]: vectorized NIOSH 1-h TWA rest minutes (M_work = 300 W moderate picking headline & 415 W heavy; M_rest = 115 W; REL & RAL), California current-rules rest (IWC Order 14 20 min/day + Cal/OSHA §3395(e) net additional 10 min at end of hr 8 when any shift hr >= 35.0 °C), and headline daily gap max(0, WBGT rest − current_rules) (retaining §3395 nominal & net as secondary columns; noting daily totals ignore afternoon break timing). Strictly paired temperatures by estimate across 11 strawberry-bearing cells (6,227.29 ha; cell_10 & cell_11 0 ha excluded), ran cell_07 (Marina) coastal-offset sensitivity (donor 129 Pajaro vs 116 Salinas North), generated 2 figures and presentation deliverables.
- Files / versions: config.yaml, PROJECT_STATE.md, src/m3_rules/rest_minutes.py, src/m3_rules/01_run_m3_fast_track.py, src/m3_rules/README.md, 	ests/test_rest_minutes.py, outputs/m3_rules/v001/ (4 CSVs + 2 PNGs)
- Checks: 	ests/test_config.py 4/4 & 	ests/test_rest_minutes.py 6/6 (a)-(f) passed BEFORE aggregation ( .43 s, pass); active strawberry ha = 6,227.29 ha across 11 cells & cell_10/cell_11 =  .00 ha excluded (pass); strict estimate pairing asserted &   NaNs (pass);   days with wbgt_rest < §3395 nominal or net (pass); both figures (ig1_rel415_exceedance_map.png, ig2_rest_by_band_grouped_bars.png) visually verified (pass)
- Errors → fix: Minor visual polish on Fig 1 (spaced Easting ticks to 10 km & tightened C10/C11 "no strawberries" boxes) and Fig 2 (moved IWC Order 14 20-min baseline label into top legend to clear Inland bars); 0 code or math errors.
- Performance:  1_run_m3_fast_track.py completed in 2.7 s (100% local, 0 EE calls, 0 batch tasks, 18,216 active shift cell-hours -> 2,024 cell-days x 2 estimates x 4 limits) [TDD §8.1]
- Usage proxy: turns 4 · tool calls 19 · files read 6 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: M2 checkpoint approved (c78b209, revised [min, max] framing); approved M3 fast-track with IWC Order 14 20-min baseline rest, REL 300 W headline limit, strict estimate pairing, grouped bars, shared-scale map, and cell_07 Marina sensitivity.
- Learning note: Including California's existing IWC Order 14 baseline breaks (20 min/day) isolates the true regulatory shortfall (max(0, WBGT rest − current_rules)): while seasonal averages look small because heat waves are episodic, on exceedance days workers face 24–48 min/day of unmet rest at moderate picking (300 W REL) and 36–47 min/day at heavy work (415 W REL) even though §3395 triggers almost never fire ( .3 days/season).
### 2026-12-03 22:29 PT · M3 · Self-correct & Reconcile (v001 Slide Fixes) · iter 2
- Model: Gemini 4
- What & why: Added non-overwriting slide deliverables and a genuinely independent reconciliation check to outputs/m3_rules/v001/ without changing any M3 calculation or parameter [TDD §7.2]. Built ig2b_rest_common_days.png (conditioning Current CA rules, REL 300 W, and REL 415 W on the SAME common day set = cell-days with any REL 415 W exceedance, resolving the different-day-set comparison artifact), season_total_unmet_rest_2022.csv (184-day cumulative headline gap per worker for REL 300, REL 415, RAL 415), metric_dictionary.csv, ig1b_rel300_exceedance_map.png (2-panel REL 300 W map with shared scale & axes in km), and standalone  3_reconcile_rel300_independent.py (zero M3 imports; inline NIOSH REL 300 W, IWC 20 min, §3395 net, and strict column pairing verified).
- Files / versions: src/m3_rules/02_m3_slide_fixes.py, src/m3_rules/03_reconcile_rel300_independent.py, outputs/m3_rules/v001/fig2b_rest_common_days.png, outputs/m3_rules/v001/fig1b_rel300_exceedance_map.png, outputs/m3_rules/v001/season_total_unmet_rest_2022.csv, outputs/m3_rules/v001/metric_dictionary.csv, outputs/m3_rules/v001/reconciliation_rel300_check.csv, PROJECT_STATE.md
- Checks: Common-day monotonicity REL 415 W >= REL 300 W on all 6 band × estimate groups & strict REL 415 W superset assertion (pass); independent Study Total REL 300 W reconciliation (14/14 metrics): ounded_diff == 0.0 when rounded to and_summary_m3_2022.csv precision (raw |diff| <= 0.0500 purely from 1-decimal CSV display rounding on and_summary_m3_2022.csv; neither code path edited per guardrail #2) [TDD §7.2]; ig2b & ig1b visually verified (pass)
- Errors → fix: Initial digit-prefixed module import (rom src.m3_rules.01_...) in  2_m3_slide_fixes.py raised SyntaxError -> switched to importlib.import_module.
- Performance:  2_m3_slide_fixes.py 2.4 s;  3_reconcile_rel300_independent.py <1 s (100% local, 0 EE calls) [TDD §8.1]
- Usage proxy: turns 2 · tool calls 12 · files read 2 · cost class S
- Denise's quota reading: ____ (from /usage or the desktop usage panel)
- Denise's decision & reason: M3 calculations accepted; required common-day Fig 2b, REL 300 W map in km, season total unmet rest table, metric dictionary, and standalone zero-import reconciliation check.
- Learning note: Conditioning multiple workload bars on a single common day set (the REL 415 W exceedance superset) prevents conditional-mean inversion, and checking outputs with an independent zero-import script separates true calculation bugs from harmless CSV display rounding.
### 2026-12-06 19:01 PT � M2/M3 � Build � iter 1
- Model: Gemini (Antigravity)
- What & why: Restructured repo into installable `hiddenheat` package (Phase A, 0.000e+00 offline parity vs M2 v003/M3 v001) and executed Phase B native-grid ERA5-Land fix (M2 v004 / M3 v002) using exact crsTransform=[0.1,0,-180.05,0,-0.1,90.05], selecting all 23 valid 2022 pixels intersecting study_geom or containing DWR MAIN_CROP==T20 centroids, and logging 92 sea-masked-borrowed fields (471.31 ha).
- Files / versions: `src/hiddenheat/`, `config/pajaro_salinas.yaml`, `outputs/m2_wbgt/v004/`, `outputs/m3_rules/v002/` (v003/v001 untouched)
- Checks: Phase A parity PASS (max|diff|=0.000e+00 across 57,408 hourly rows & all M2/M3 tables); Station 214 native center (36.6,-121.5) PASS; M2 v004 STOP rule (+/-1.0 C) PASS in-sample (0.000 C) & LOSO (pooled +0.007 C, max station 0.847 C); M3 v002 independent REL 300 W reconciliation 14/14 MATCH.
- Errors -> fix: init_ee() signature & build_study_area() 3-tuple unpack -> fixed in run_native_v004.py; get_niosh_thresholds key `rel_415_C` & pooled station_id==0 -> fixed cleanly.
- Performance: 23 cells x 4,416 hrs = 101,568 hourly rows extracted from GEE in 13.5 s [TDD �8.1].
- Usage proxy: turns 12 � tool calls 35 � files read 12 � cost class M
- Denise's quota reading: ____
- Denise's decision & reason: ____
- Learning note: Calling Earth Engine `getRegion(..., 11132)` without the dataset's native affine `crsTransform` silently resamples onto a shifted pixel grid (-0.05 deg S, +0.05 deg E); passing exact `crs` and `crsTransform` guarantees bit-exact native pixels and brought every CIMIS station inside its true containing pixel and within the +/-1.0 C LOSO threshold.

### 2026-12-06 19:07 PT � M2/M3 � Checkpoint � iter 1
- Model: Gemini (Antigravity)
- What & why: Generated Phase C before/after comparison report (`docs/NATIVE_GRID_COMPARISON_v004.md`), `v003`-vs-`v004` grid overlay figure, 4 redrawn `M3 v002` basemap maps with sea-masked-borrowed coastal fields marked, updated `CHANGELOG.md`, and added 5 new unit tests covering native ERA5-Land pixel centers (including Station 214 -> (36.6,-121.5)), valid-vs-sea-masked field assignment, and offline WBGT/rules parity.
- Files / versions: `docs/NATIVE_GRID_COMPARISON_v004.md`, `CHANGELOG.md`, `figures/v003_vs_v004_grid_overlay.png`, `figures/m3_v002_*`, `figures/m2_v004_*`, `src/hiddenheat/viz/maps.py`, `tests/test_native_grid.py`, `tests/test_parity.py`
- Checks: 15/15 unit tests PASS (0.40 s); visual inspection via read_file PASS after polishing Aptos/Watsonville/Salinas label offsets; frozen v003/v001 outputs untouched.
- Errors -> fix: Town/cell label collisions on Aptos/Watsonville/Salinas -> added explicit `CELL_LABEL_NUDGE` and updated `CITY_STYLE_STD` in `maps.py`.
- Performance: 5 high-DPI vector basemaps rendered offline in ~18 s; unit test suite 0.40 s [TDD �8.1].
- Usage proxy: turns 7 � tool calls 20 � files read 10 � cost class S
- Denise's quota reading: ____
- Denise's decision & reason: ____
- Learning note: Pairing automated numeric reconciliation with visual map inspection catches cartographic overlaps that unit tests cannot see, while keeping the frozen prototype tag intact provides a permanent before/after audit trail.

### 2026-12-06 19:52 PT � M2/M3 � Checkpoint � iter 1
- Model: Gemini (Antigravity)
- What & why: Completed Phase D reconciliation with zero EE calls: regenerated `docs/NATIVE_GRID_COMPARISON_v004.md` programmatically from frozen Phase A parity-checked `v003`/`v001` CSVs/Parquets with explicit `file :: column` provenance, corrected Phase C prose/chat discrepancies, reframed the �1.0 �C STOP rule around uncorrected pooled shift-hour bias (+1.375 �C v003 vs +1.756 �C v004) with LOSO as the spatial transfer test, renamed all 23 v004 cells to `Nlat_Wlon` with a bit-exact `v003` C-ID crosswalk, added Sep 4�9 heat-wave residuals & �3395 cell-hours, created `docs/WBGT_ENGINE.md`, moved native-grid logic behind `hiddenheat run`, and added 5 new unit tests (CIMIS PST->PDT/DST, Salinas midsummer solar noon, thermofeel>=2.2 signature guard, golden v002 headline & unmet-rest tables).
- Files / versions: `docs/NATIVE_GRID_COMPARISON_v004.md`, `docs/WBGT_ENGINE.md`, `docs/README.md`, `CHANGELOG.md`, `src/hiddenheat/cli.py`, `src/hiddenheat/run_native_v004.py`, `src/hiddenheat/fields/lookup.py`, `src/hiddenheat/weather/era5.py`, `src/hiddenheat/weather/cimis.py`, `src/hiddenheat/viz/maps.py`, `figures/*`, `tests/test_time_and_engine.py`, `tests/test_golden_v002.py`, `tests/test_native_grid.py`
- Checks: `hiddenheat run` v004/v002 reproduction max|diff|=0.000e+00 across all 8 output files; v003<->v004 native pixel crosswalk max|dT|=0.000e+00 K; zero legacy cell_NN IDs in v004/v002; 20/20 unit tests PASS (0.37 s); maps visually inspected via read_file.
- Errors -> fix: Phase C prose had uncited hand-typed numbers contradicting its own programmatic tables -> replaced all prose scalars with direct DataFrame interpolation and added explicit Reconciliation Note.
- Performance: Full offline v004/v002 rerun via `hiddenheat run` ~11 s; 20/20 tests 0.37 s [TDD �8.1].
- Usage proxy: turns 8 � tool calls 22 � files read 12 � cost class S
- Denise's quota reading: ____
- Denise's decision & reason: ____
- Learning note: Never hand-type summary numbers in prose or chat�interpolate every narrative value directly from the verified CSVs so prose and tables can never drift apart, and always test the STOP rule on the uncorrected bias criterion it actually governs.

### 2026-12-07 00:08 PT � M1/M2/M3 � Checkpoint � iter 1
- Model: Gemini (Antigravity)
- What & why: Completed Step 4 additions (per-year DWR Final REST fetcher, monthly ERA5-Land availability check in interactive native-grid extraction, grid-only M3 headline/unmet-rest tables & 1-panel standard/slide maps with warm-bias caveat, hottest-6-day spell helper, 2023 DST/solar-noon tests, and README EE batch-export scaling note). Passed 100% exact 2022 parity gate before running Water Year 2023 grid-only (DWR 2023 Final MAIN_CROP==T20: 1,538 fields, 6,754.86 ha, 15 active cells; ERA5-Land May�Oct 2023: 4,416/4,416 hrs) and ran 2022 coastal Station-209 sensitivity.
- Files / versions: `config/pajaro_salinas.yaml`, `src/hiddenheat/fields/dwr.py`, `src/hiddenheat/weather/era5.py`, `src/hiddenheat/rules/gap.py`, `src/hiddenheat/rules/heatwave.py`, `src/hiddenheat/cli.py`, `src/hiddenheat/viz/maps.py`, `README.md`, `figures/m3_2023_grid_rel300_exceedance_map_basemap*.png`, `tests/test_time_and_engine.py`, `tests/test_step4_parity.py`, `outputs/{m1_fields/v006_2023, m2_wbgt/v005_2023_grid, m3_rules/v003_2023_grid, m3_rules/v002_sensitivity_coast209}`
- Checks: 2022 live DWR parity PASS (1,459 flds, 6,227.29 ha, diff 0); 2022 grid-only parity PASS (4.73/15.93/28.73/10.93 hrs, 148.9 min); 2022 hottest 6-day spell exact Sep 4�9; 2023 availability PASS (4,416/4,416 imgs, 6/6 bands); 2022 coast-209 sensitivity delta=0.00 hrs; 24/24 unit tests PASS; maps visually inspected via read_file.
- Errors -> fix: Standard 2023 map suptitle & slide footer slightly clipped at horizontal edges -> wrapped onto clean multi-line strings in `maps.py` and re-verified visually.
- Performance: 2023 ERA5-Land 23 cells x 4,416 hrs extracted month-by-month in 16.6 s; 24/24 tests in 1.86 s [TDD �8.1].
- Usage proxy: turns 10 � tool calls 26 � files read 8 � cost class M
- Denise's quota reading: ____
- Denise's decision & reason: ____
- Learning note: Running a strict 2022 parity gate on every new multi-year component (DWR REST fetcher, grid-only M3 tables, hottest-6-day detector) proves that 2023 vs 2022 differences reflect genuine meteorology and crop footprint shifts rather than code drift.

## 2026-12-07 | Polish Pass (Pre-TDD) | Done
- **What was done:** Proved 2022 coastal Station-209 sensitivity ran (max|dWBGT|=2.007 C, +0.299 C mean); computed 2023 grid weather on 2022 field set ( .68 / 8.97 / 15.73 / 5.05 hrs); relabelled "Water Year 2023" -> "2023 season (May-Oct 2023; DWR 2023 crop map)" across maps/docs; tested optional 2023 --mode station (CIMIS fetched 17,952 rows cleanly, skipped run per rule due to 1-line config_name merge collision in cli.py:201); updated README.md (flagging DWR dwr_rest_urls [2022, 2023] config discrepancy instead of writing 2019-2023), ATTRIBUTIONS.md, PROJECT_STATE.md, CHANGELOG.md; audited push readiness (  secret hits,   files > 50 MB); grepped 003 reads; added native lattice + station-in-polygon unit test (25/25 PASS); rendered & verified docs/figures/qa_native_grid_stations_2022.png; confirmed   hits for "federal limits".
- **Checks:** python -m unittest discover -s tests -v -> 25/25 PASS; QA & 2023 maps visually verified.
- **Usage proxies:** ~14 tool calls (across compaction), cost class M.


## 2026-12-07 | 2023 Station Mode, Guards & Self-Explanatory Maps (v0.3.1) | Done
- **What was done:** Applied cli.py config_name merge fix, removed alidate.py 003 default, updated config 	ime.years_supported to [2022, 2023] with clear ValueError for unwired years; proved 2022 --mode station bit-exact parity (+1.756 C, LOSO,  .00/7.29/5.42/3.22); ran 2023 --mode station into 006_2023_station / 004_2023_station (+1.898 C uncorrected bias, LOSO within +/-0.4 C, Oct 3-8 residual +0.622 C, SR vs grid REL 300 W [0.0, 0.7] / [1.0, 9.3] / [1.6, 16.1] / [0.5, 4.9]); audited band definitions (cell-zone 3,832.53/2,418.87/503.46 = 56.74% coastal in M3 everywhere), station edge distances, ERA5-Land sea mask (wc_v200 <=0.438 masked vs >=0.612 valid) + borrowing rule, and Sep 6 2022 14:00 PDT worked example; updated all standard + slide maps with sea-mask hatching, CIMIS stars, plain titles, and 'How to read this map' boxes; updated README.md, PROJECT_STATE.md, CHANGELOG.md.
- **Checks:** python -m unittest discover -s tests -v -> 28/28 PASS; all standard + slide + QA maps visually verified.
- **Usage proxies:** ~24 tool calls, cost class M.


## 2026-12-07 | Wording, Provenance Registry, Leader-Line Maps & Shared REL 300 Scale (v0.3.2) | Done
- **What was done:** Confirmed MIT (code) + CC BY 4.0 (docs/figures) in LICENSE & README.md; replaced 'high end' everywhere with 'the warmer of the two estimates'; removed all first-person pronouns across docs/; updated stale 003 +0.9 C comparison to 004 +1.225 C (vs 2023 +0.622 C); saved complete worked-example inputs & solver components to docs/worked_example_2022-09-06_1400.csv; added 'Station Data Gaps' section to README.md + audited Station 209 2023 monthly missing wind & min n_wbgt; built scripts/build_numbers_registry.py -> docs/numbers_registry.csv (655 unique file-derived entries); updated all 8 REL 300/415 maps (standard + slide) with leader-line CIMIS labels, shared  -36 h REL 300 W colour scale across years, and updated 'How to read' boxes.
- **Checks:** python -m unittest discover -s tests -v -> 28/28 PASS; all re-rendered maps visually verified; zero remaining 'high end' or prose first-person hits.
- **Usage proxies:** ~21 tool calls, cost class M.


## 2026-12-07 | Final Polish + Prototype Extras (v0.3.3) | Done
- **What was done:** Polished all 8 maps (slide hours-only 10.5 pt semi-transparent boxes + #129-style leader labels, plain titles with version tags in footers, moderate work (300 W) / heavy work (415 W) terminology); built & tested 
otebooks/hidden_heat_demo.ipynb (2.65 MB) + equirements-colab.txt + README Colab badge in a fresh clean-clone venv (69.4 s initial / 6.5 s warm, 23 pass / 5 local-output skip,   leaks); parameterized 	ools/gee_labeler/labeling_helper.js + README; wrote one-page docs/PIPELINE.md; replaced all 12 personal GEE project ID hits across PROJECT_STATE.md and rchive/prototype_outputs/ with <YOUR_GEE_PROJECT_ID> (  hits across 196 files); updated solar.py dt.day_of_year, README.md, CHANGELOG.md, PROJECT_STATE.md.
- **Checks:** python -m unittest discover -s tests -v -> 28/28 PASS (0 skipped); privacy scan -> 0 hits across 196 tracked files + executed notebook.
- **Usage proxies:** ~26 tool calls, cost class M.


## 2026-12-07 | Notebook Follow-ups & Golden Fixtures | Done
- **What was done:** Copied 2022 002 golden summary CSVs (4.8 KB) into 	ests/fixtures/ and updated 	ests/test_golden_v002.py so both run in a fresh clone; updated README.md Testing line (skipped=3 in fresh clone, 28/28 in working copy); updated demo notebook validation table to '{value:+.3f}', added 2023 two-panel REL 300 W map after 2022 map (3 embedded maps), and added Data Credits & Licensing cell; re-executed in clean clone outside sandbox (5.2 s, 4.32 MB, OK (skipped=3),   leaks).
- **Checks:** Full working-copy suite 28/28 PASS (  skipped); privacy scan   hits.
- **Usage proxies:** ~8 tool calls, cost class S.

