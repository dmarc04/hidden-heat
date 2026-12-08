# PROJECT_STATE (single source of progress: the agent reads this first every session)

Last updated: 2026-12-07 18:27 PT by Denise / agent

## Module status
| Module | Stage | Current version | Last checkpoint | Notes |
|---|---|---|---|---|
| Setup | Approved | v001 | 2026-11-23 | env, auth, catalog verification, export smoke test passed |
| M1 Fields | Approved | v005 | 2026-12-03 | Approved field map = DWR 2022 Final `MAIN_CROP == T20` (1,459 fields, 6,227.29 ha; stratum-w F1 0.743 [0.541, 0.882], w-prec 0.902, w-rec 0.632); any-col T20 (9,968 ha) kept as sensitivity note only; v005 M3 lookup, full-county check, & 4-class map complete |
| M2 WBGT | Approved (`c78b209`) | v003 | 2026-12-03 | Approved at `c78b209`. Framing: `v003` corrected = **"station-referenced estimate"** (primary); `v003` rural uncorrected = **"grid estimate"** (report `[min, max]` range; NOT an upper bound because Pajaro cells 02/03/04 rise after correction). Logged limitations: `E0=1` in Erbs, Sep 4–9 heat-wave residual `+0.9 °C` WBGT after correction, coastal LOSO `±0.65 °C` |
| M3 Rules | Fast Track `v001` Complete (pending checkpoint) | v001 | — | 6/6 unit tests passed before aggregation; 11 strawberry cells (`6,227.29 ha`; `cell_10`/`cell_11` 0 ha excluded); headline `REL 300 W` (`[5.5, 7.2]` hrs/season, exceedance-day headline gap `[24.2, 48.4]` min above IWC Order 14 20 min + §3395 net); `cell_07` Marina sensitivity + 2 figures complete; deferred Prompt 4b items pending |
| Lit review | Seeded + M1/M2 methods verified | — | — | see docs/LIT_REVIEW.md (`DWR22`, `NASS22`, `LIL08_CODE`, `TS12`/`TS13`, `EPA95`, `PVLIB_ERBS`, `BRI22`, `SPE71`) |

## Approved decisions (don't change without Denise's OK)
| Date | Decision | Reason / evidence |
|---|---|---|
| 2026-11-13 | TDD Draft 2 outranks the other documents | Newest design document |
| 2026-11-13 | Season May 1–Oct 31 | Local heat waves come in Sep–Oct (NWS Monterey); TDD §6.1 |
| 2026-11-13 | thermofeel primary, PyWBGT cross-check | pip install; ECMWF maintained; TDD §4.1 |
| 2026-11-13 | Use the de-accumulated hourly SSRD band; no manual differencing | EE catalog; TDD §6.1 |
| 2026-11-13 | NIOSH (not ACGIH) limits | ACGIH is paywalled; TDD §6.1 |
| 2026-11-23 | PyWBGT deferred to Colab | Local Windows C compiler dependency avoided; cross-check run in Colab for M2 |
| 2026-11-23 | DWR WY2022 covers Oct 1 2021 to Sep 30 2022 | Covers planting and May–Sep harvest but not Oct (WY2023). Check DWR metadata on year definition. |
| 2026-11-23 | AlphaEarth 2025 fallback to Path B (CDL) if incomplete | Verified via study area pixel coverage percentage check |
| 2026-11-23 | Prototype year 2022 chosen for DWR map availability | State crop mapping exists for 2022 (DWR/Land IQ) to provide reference field polygons; TDD §1.3 |
| 2026-11-23 | CDL scaling constraint (2024+) | CDL has confidence band for 2017–2023 but dropped it in 2024–2025 (10 m, cropland only); scaling past 2023 cannot rely on confidence filtering |
| 2026-11-23 | NAIP collection temporal boundary | USDA/NAIP/DOQQ ends 2023-11-17; 2022 prototype imagery was acquired entirely in May 2022 (57 DOQQs) |
| 2026-11-23 | CDL confidence_min 80, block 4 km, min patch 50 px, kNN 7, RF 100 | Approved provisionally; yields 8,985 strawberry training pixels in train blocks |
| 2026-11-23 | 108 total 4 km blocks (75 train / 33 test) | Stratified by zone and CDL strawberry presence; zero block overlap |
| 2026-11-23 | 260 blind hand-label candidates (189 test / 71 train by block_id) | 1 edge pixel (point_id 64, 0.59 m into train block 81) flagged in audit; assign split strictly by block_id in Step 8 |
| 2026-12-03 | Unified provisional distance bands (<10 / 10–20 / >=20 km) | Open-ocean Monterey Bay shoreline via ESA WorldCover v200 (750 m opening, EPSG:3310); excludes Elkhorn Slough/harbors/river mouths; config zones.method remains TODO until CIMIS |
| 2026-12-03 | M2 mid-hour solar timing (t - 30 min) + fdir=0 for zenith > 85° | Aligns with ERA5-Land preceding-hour SSRD (r: 0.943 -> 0.974 daytime); eliminates sunset spikes (0 hrs at 19-20 PDT >= 415 W REL) |
| 2026-12-03 | M2 exceedance operator `>=` (consistent with v000) | Applied to config.yaml NIOSH REL & RAL for 300 W and 415 W |
| 2026-12-03 | Exclude 14 >90%-water blocks from all M1 areas and maps | Land-only 94-block study area = 1,226.16 km^2 (WC Map != 80) |
| 2026-12-03 | Retire AlphaEarth/CDL models [TDD §6]; adopt DWR/Land IQ 2022 Final as M1 field map | All AlphaEarth/CDL models <= 0.31 test F1 (CDL 221 w-prec 17.3%, w-rec 7.9%); DWR 2022 Final (T20 verified via Dec 2022 legend PDF) achieves 0.671 stratum-w F1 (0.743 for MAIN_CROP==T20) |
| 2026-12-03 | M1 checkpoint approved: final field map = DWR 2022 Final `MAIN_CROP == T20` (`v005`) | 1,459 fields (6,227.29 ha), stratum-w F1 0.743 (w-prec 0.902, w-rec 0.632); full-county DWR/report ratio 0.905 (Santa Cruz), 1.196 (Monterey), 1.141 combined (gross field vs net harvested area); any-col T20 (9,968 ha) kept as sensitivity note only |
| 2026-12-03 | Approved hour-ending shift convention (`06:00–15:00` = timestamps `07:00–15:00` PDT) | Written into `config.yaml` (`hour_ending_timestamps: [7..15]`, sensitivity `[6..14]` & `[8..16]`) so M2 validation and M3 use identical definitions |
| 2026-12-03 | CIMIS QC policy (M2 `v002`) | Drop Severe/synthetic/unverified flags (`M, S, I, N, A, E, Q, P, T, H, L`); retain `Y` and `R` subject to physical sanity bounds so Sep 4–9 heat-wave peaks are not dropped; CIMIS #19 (Castroville) disconnected 2019-11-20 |
| 2026-12-03 | M2 checkpoint approved (`c78b209`) & output framing revised | `v003` corrected = **"station-referenced estimate"** (primary); `v003` rural uncorrected = **"grid estimate"**; report `[min, max]` range (do NOT call grid an upper bound because Pajaro cells 02/03/04 rise after correction). Limitations logged: `E0=1` in Erbs; `+0.9 °C` Sep 4–9 heat-wave residual; `±0.65 °C` coastal LOSO |
| 2026-12-03 | M3 rules parameters & baseline rest locked (`v001`) | `M_work = 300 W` (OSHA picking = headline REL) & `415 W` (heavy = upper end), `M_rest = 115 W` (OSHA rest sitting); IWC Order 14 baseline = `20 min/day` in 9-h shift + `§3395(e)` net (`10 min` at end of hr 8 if any shift hr `>= 35.0 °C`); headline gap = `max(0, WBGT rest - current_rules)`; strict estimate pairing; daily totals ignore afternoon break timing |

## Open decisions (each needs evidence + Denise's call)
| Decision | Options | Settled by | Status |
|---|---|---|---|
| Field-map path | A / B / C / DWR 2022 Final | Best F1 + crop-report check | closed (DWR 2022 Final `MAIN_CROP == T20`, v005) |
| Weather path / M2 bias correction | `v003` station-referenced (primary) + grid estimate (`[min, max]` range) | M2 checkpoint approved (`c78b209`) | closed (`v003` approved) |
| Wind exponent (10 m -> 2 m) | `RURAL_EXP` (`[0.07, 0.07, 0.10, 0.15, 0.35, 0.55]`) | Approved by Denise (`EPA95`, `LIL08_CODE`) | closed (`config.yaml` updated) |
| Shift window | `06:00–15:00` PDT (`[7..15]` hour-ending; sensitivity `[6..14]`, `[8..16]`) | Approved by Denise for M2 v002/v003 & M3 | closed (`config.yaml` updated) |
| Resting metabolic rate M_rest | `115 W` (OSHA workload table, rest sitting) | Approved by Denise (`M3 v001`) | closed (`config.yaml` updated) |
| Direct-beam fraction method | Erbs (1982) mid-hour zenith + `85°` cutoff (`pvlib` `max_zenith=87` precedent) | Approved in `v001`–`v003` (`PVLIB_ERBS`) | closed (`config.yaml` updated) |
| CDL confidence cut-off, block size, min patch | TODO | Agent proposal + approval | closed (archived — AlphaEarth/CDL retired TDD §6) |
| Zones | HUC10 / distance bands | Separation of station afternoon temperatures | open |

## Pending Earth Engine tasks
| Task ID | Description | Submitted | Expected | Status |
|---|---|---|---|---|
| ZNTZV2NV74XAVRBNKXNIYOLY | Setup smoke test: 1-point CSV to Drive (`hidden_heat_setup_smoke_test.csv`) | 2026-11-23 02:24 PT | ~2–5 min | COMPLETED |
| 63R575HMLQEWBA7ECEB7UBVE | M1 Step 0: candidate point asset export (260 pts) | 2026-11-23 03:49 PT | ~2 min | COMPLETED |
| BDCD4AKFMMAVU6XX6YH6NRKO | M1 Step 4: training sample asset export (null geom test) | 2026-11-23 04:53 PT | ~2–5 min | FAILED (null geometry) |
| W267WMNXTCMZCHZQEKKRUYZM | M1 Step 4: training sample asset export (9,000 pts with geom) | 2026-11-23 04:54 PT | ~2 min | COMPLETED |
| CDYE3FDQP6EGU3PS6EGEMLLT | M1 Step 6: kNN (k=7) strawberry mask to Asset | 2026-11-23 04:58 PT | 35m 24s (75,404 EECU-s) | COMPLETED |
| QYK3KXQLO6VGF6VWFGOSWVED | M1 Step 6: RF (100) strawberry mask to Asset | 2026-11-23 04:58 PT | 3m 30s (2,679 EECU-s) | COMPLETED |
| 7K2D6ZKNKR56PDGRLXKY5LZX | M1 Step 6: kNN (k=7) strawberry mask COG to Drive | 2026-11-23 04:58 PT | 32m 40s (75,750 EECU-s) | COMPLETED |
| 2ST7CQK4ZHV5TREFT23VNBLX | M1 Step 6: RF (100) strawberry mask COG to Drive | 2026-11-23 04:58 PT | 5m 28s (3,135 EECU-s) | COMPLETED |
| W6SQAFUIWDBLF7CBC2WAVKED | M1 Step 8a: merged NAIP hand labels (`naip_labels_2022`, 252 valid pts) | 2026-12-03 01:08 PT | 31s (0.004 EECU-s) | COMPLETED |
| U3RSSQHN6754DORFQCL6Q3BL | M1 Step 8b: improved 1:5:10 CDL train samples (`m1_train_samples_v002_2022`, 16k pts) | 2026-12-03 01:09 PT | 121s (2,668 EECU-s) | COMPLETED |
| KFMLF7Q65RSOACZP2VIBLVD5 | M1 Step 8d: improved RF 10 m COG to Drive (`m1_mask_best_2022.tif`) [archived; RF retired] | 2026-12-03 01:23 PT | ~14 min | COMPLETED |
| XQI7BDLT4FALGIG5TBAASSG3 | M1 Step 8d: improved RF 10 m Asset (`m1_mask_best_2022`) [archived; RF retired] | 2026-12-03 01:23 PT | ~12 min | COMPLETED |
| PARLIO2OOAJCMSGCTYOOH4GI | M1 v004: DWR 2022 Final strawberry fields Asset (`m1_fields_dwr_2022`, 2,056 polygons) | 2026-12-03 01:59 PT | 133 s | COMPLETED |

## Current outputs
| Path | Version | What it is | Validated? |
|---|---|---|---|
| Drive: `hidden_heat_exports/hidden_heat_setup_smoke_test.csv` | v001 | Export pipeline smoke test table | Yes (COMPLETED) |
| `outputs/m1_fields/v001/candidate_strata.csv` | v001 | Secret candidate strata lookup table (260 rows) | Audited (1 edge point flagged) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_candidates_2022` | v001 | Blind candidate points FeatureCollection (260 pts) | Yes (COMPLETED) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_train_samples_2022` | v001 | 9,000 CDL training samples (0 in test blocks) | Yes (COMPLETED, 0 leakage) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/naip_labels_2022` | v003 | Merged deduplicated NAIP hand labels (252 valid: 183 test / 69 train, 8 unsure dropped; NAIP flown 2022-05-14 to 2022-05-19) | Yes (COMPLETED) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_train_samples_v002_2022` | v003 | 16,000 1:5:10 CDL train-block samples (15,996 interior land used) | Yes (COMPLETED; RF retired TDD §6) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_rf_2022` | v001 | 10 m RF (100 trees) 50-px filtered mask | Scored (stratum-w F1 0.224; retired) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_knn_2022` | v001 | 10 m kNN (k=7) 50-px filtered mask | Scored (stratum-w F1 0.142; retired) |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_mask_best_2022` | v003 | Improved RF 10 m mask (1:5:10, 10x HL, t*=0.21) | COMPLETED; retired TDD §6 |
| `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022` | v004/v005 | DWR/Land IQ 2022 Final strawberries (`T20` any crop col, 2,056 polygons; filter `MAIN_CROP == 'T20'` gives the approved 1,459 fields / 6,227.29 ha) | Approved (`MAIN_CROP == T20` F1 0.743) |
| `outputs/m1_fields/v004/` | v004 | Any-col `T20` sensitivity GeoParquet (0.997 MB), 5-model test accuracy table, 3-part diagnostic CSVs, 4-class any-col map, 2 NAIP chips | Complete (sensitivity archive) |
| `outputs/m1_fields/v005/` | v005 | **Approved M1 close-out (`MAIN_CROP == T20`):** `m1_fields_dwr_main_2022.geoparquet` (0.729 MB), `field_to_cell_lookup.csv`, `strawberry_ha_per_era5_cell.csv`, `dwr_main_2022_area_by_band_and_county.csv`, `county_crop_report_comparison.csv`, `pixel_agreement_dwr_main_vs_cdl.csv`, `study_area_dwr_main_vs_cdl_4class_map.png` | Approved (2026-12-03) |
| `outputs/m1_fields/v002/benchmark/` | v002 | Reconciled 10 m RF/kNN/CDL zonal ha, pixel agreement (with kNN), block land fraction, unified zone map | Reconciled (diff <= 0.03 ha) |
| `outputs/m1_fields/v003/` | v003 | Merged labels, A_h table, CV curves, 4-model test accuracy table, Olofsson area estimate (3,434 ha), land-only agreement, 6-class overnight PNG map | Complete (archived TDD §6) |
| `outputs/m2_wbgt/v001/` | v001 | 2022 hourly WBGT Parquet, 13-cell NIOSH 300/415 W summary, 3-cell shoreline-gradient plot | Validated in v002 (pooled shift bias +1.585 °C; STOP pending Denise's call) |
| `outputs/m2_wbgt/v002/` | v002 | 2022 CIMIS validation: station metadata, QC flag tables (overall + Sep 4–9), completeness, lag correlation, input bias, hourly bias, WBGT validation & exceedance summary, 4 PNG figures (`fig1`–`fig4`), `cimis_hourly_2022.parquet` (local) | Complete (STOP rule triggered: +1.585 °C > ±1.0 °C) |
| `outputs/m2_wbgt/v003/` | v003 | **Approved M2 (`c78b209`):** `weather_wbgt_2022.parquet` (local; station-referenced primary + grid estimate for WBGT & T2m), `cell_to_station_mapping_2022.csv`, `month_hour_offsets_2022.csv`, `bias_correction_validation_2022.csv`, `heatwave_sep4_9_residuals_2022.csv`, `cell_exceedance_comparison_3versions_2022.csv`, `fig1`–`fig2` PNGs | Approved (2026-12-03) |
| `outputs/m3_rules/v001/` | v001 | **M3 Fast Track (`v001`, frozen on `presentation-2026-12-04`):** `cell_summary_m3_2022.csv`, `band_summary_m3_2022.csv`, `presentation_headline_table_2022.csv`, `cell07_marina_sensitivity_2022.csv`, `season_total_unmet_rest_2022.csv`, `metric_dictionary.csv`, `reconciliation_rel300_check.csv`, `fig1_rel415_exceedance_map.png`, `fig1b_rel300_exceedance_map.png`, `fig2_rest_by_band_grouped_bars.png`, `fig2b_rest_common_days.png` | Reconciled (6/6 unit tests + independent REL 300 W check: 0.0 rounded diff) |
| `outputs/m2_wbgt/v004/` | v004 | **Native-Grid ERA5-Land Fix (`v004`, native-centre IDs `Nlat_Wlon`):** `weather_wbgt_2022.parquet` (23 valid native 0.1° pixels × 4,416 hrs = 101,568 rows, zero half-cell shift), `native_cells_meta_2022.csv`, `native_cells_audit_2022.csv`, `strawberry_ha_per_native_cell_2022.csv`, `sea_masked_borrowed_fields_log_2022.csv` (92 fields / 471.31 ha), `cimis_station_metadata_native_2022.csv` (4/4 stations inside containing pixel), `bias_correction_validation_2022.csv`, `heatwave_sep4_9_residuals_2022.csv`, `month_hour_offsets_2022.csv`, `cell_to_station_mapping_2022.csv`, `fig1_wbgt_before_after_correction.png` | Complete (uncorrected pooled bias +1.756 °C trips ±1.0 °C STOP rule → correction applied; in-sample 0.000 °C by construction; LOSO transfer pooled +0.007 °C, max station 0.847 °C) |
| `outputs/m3_rules/v002/` | v002 | **M3 Native-Grid (`v002`, native-centre IDs `Nlat_Wlon`):** `cell_summary_m3_2022.csv` (14 active native cells, 6,227.29 ha), `band_summary_m3_2022.csv`, `presentation_headline_table_2022.csv`, `season_total_unmet_rest_2022.csv`, `reconciliation_rel300_check.csv` (14/14 MATCH), `fig2b_rest_common_days.png` | Approved (`9f67890` / `c2310ce`) |
| `outputs/m3_rules/v002_sensitivity_coast209/` | v002 sens | **2022 Coastal Station-209 Sensitivity:** re-paired coastal cells corrected by Station 116 (`N36.8_W121.7` Elkhorn + `N36.7_W121.8` Marina; also tested incl. `N36.7_W121.7` Boronda) to Station 209; confirmed shift-hour WBGT shifted (`+0.299 °C` mean, `max\|ΔWBGT\| = 2.007 °C`, Elkhorn `[27.2, 28.2)` hrs `4 -> 6`), while SR REL 300 W `>= 28.2 °C` remained unchanged (`0.00` coastal, `3.22` study total) | Verified (primary untouched) |
| `outputs/m1_fields/v006_2023/`, `outputs/m2_wbgt/v005_2023_grid/`, `outputs/m3_rules/v003_2023_grid/` | Step 4 (2023 grid) | **2023 season (May–Oct 2023; DWR 2023 crop map), Grid-Only (`Uncorrected`):** DWR 2023 Final `MAIN_CROP == 'T20'` (`1,538` fields, `6,754.86 ha` — cell-zone bands: `3,832.53 / 2,418.87 / 503.46 ha`, `15` active native cells, `95` borrowed = `517.91 ha`); ERA5-Land May–Oct 2023 (`4,416/4,416` hrs); grid-only headline (`0.7 / 9.3 / 16.1 / 4.9` hrs; on 2022 fields: `0.68 / 8.97 / 15.73 / 5.05` hrs) & unmet-rest tables; hottest 6-day spell `2023-10-03`–`2023-10-08`; 1-panel standard + slide maps with sea-mask hatching & `"How to read"` box | Approved (`3d87704`) + Polish Pass complete |
| `outputs/m2_wbgt/v006_2023_station/`, `outputs/m3_rules/v004_2023_station/` | 2023 station | **2023 season (May–Oct 2023; DWR 2023 crop map), Station Mode:** 4 active CIMIS stations (`0` fallback bins, `min_n_wbgt = 19`); pooled uncorrected shift-hour WBGT bias **`+1.898 °C`** (`RMSE = 2.836 °C`, trips `±1.0 °C` STOP rule → correction applied); LOSO transfer `209 +0.388 / 129 −0.358 / 116 −0.048 / 214 +0.046 / pooled +0.002 °C`; Oct 3–8 corrected pooled residual `+0.622 °C` (vs. `v004` 2022 Sep 4–9 `+1.225 °C`); SR vs grid `REL 300 W` hrs: Coastal `[0.0, 0.7]`, Mid-Valley `[1.0, 9.3]`, Inland `[1.6, 16.1]`, Study `[0.5, 4.9]`; 2-panel standard + slide maps (shared `0–36 h` scale) | Approved (`b661af0`) + `v0.3.2` wording/maps/registry complete |
| `docs/numbers_registry.csv`, `docs/worked_example_2022-09-06_1400.csv` | `v0.3.4` | **Provenance registry & worked example:** `679` output-derived numbers (`scripts/build_numbers_registry.py`, incl. reconciled `2023 weather on 2022 fields` `5.05 h` and `fig2b_2022_v002_*` common-day rest); complete grid & station inputs + `thermofeel` `Tnwb`/`Tg`/`Ta` components for `2022-09-06 14:00 PDT` (`214 ↔ N36.6_W121.5`, `209 ↔ N36.9_W121.8`) | Verified (`29/29` unit tests PASS) |
| `notebooks/hidden_heat_demo.ipynb`, `requirements-colab.txt`, `tests/fixtures/`, `docs/PIPELINE.md`, `tools/gee_labeler/` | `v0.3.4` | **Colab demo, station auto-fetch, golden fixtures, pipeline reference & GEE labeler:** Station-mode CLI auto-fetches missing year-specific CIMIS hourly + metadata into `outputs/pajaro_salinas/<year>/station/` with `appKey` redaction (verified live in zero-cache clean clone: `2023` adjusted `0.48 h`, raw grid `4.92 h`); executed demo notebook (auto `LIVE_MODE`, 40-line stdout/stderr capture, clean-clone offline verified `26` pass / `3` skip, `0` key/privacy leaks); golden 2022 `v002` CSV fixtures; `docs/PIPELINE.md`; `tools/gee_labeler/`; 8 polished maps | Verified (`29/29` local tests PASS, `0` key/privacy hits across 200 files) |
| `docs/figures/qa_native_grid_stations_2022.png` | Polish Pass | **Half-cell fix QA figure:** 23 valid native ERA5-Land `0.1°` pixels (`Nlat_Wlon`), 4 sea-masked hatched pixels (all 4 hatched; 2 hold fields), 2022 DWR fields (direct vs borrowed), 4 CIMIS stations + containing-pixel centre links (`2.00–4.42 km`) | Visually verified; `29/29` unit tests PASS |

## Blockers / questions for Denise
- **`v0.3.4` station-mode auto-fetch, reference audit, and pre-submission polish complete and committed locally (NO remote push); privacy scan 0 hits; 29/29 tests PASS; ready for Denise's push approval.**
- **Deferred to post-approval:** shift-window `[6..14]`/`[8..16]` & DWR any-column sensitivity, PyWBGT Colab cross-check, and 2017–2025 scaling.
