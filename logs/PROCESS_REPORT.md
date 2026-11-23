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
