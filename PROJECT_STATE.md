# PROJECT_STATE (single source of progress: the agent reads this first every session)

Last updated: 2026-12-03 01:33 PT by Denise / agent

## Module status
| Module | Stage | Current version | Last checkpoint | Notes |
|---|---|---|---|---|
| Setup | Approved | v001 | 2026-11-23 | env, auth, catalog verification, export smoke test passed |
| M1 Fields | Step 8 (Scoring & Winner Export) | v003 | — | 252 valid NAIP labels merged (`naip_labels_2022`); improved RF tuned via 5-fold GroupKFold CV (10x HL, t*=0.21); 4 models scored on 183 test labels; winner `m1_mask_best_2022` exporting on EE |
| M2 WBGT | Preview v001 | v001 | — | Mid-hour zenith (t-30m), fdir=0 >85°, wind scaling audited, unified shoreline zones; waits on CIMIS AppKey |
| M3 Rules | Not started | — | — | waits on shift window, M_rest |
| Lit review | Seeded | — | — | see docs/LIT_REVIEW.md |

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

## Open decisions (each needs evidence + Denise's call)
| Decision | Options | Settled by | Status |
|---|---|---|---|
| Field-map path | A / B / C | Best F1 | open |
| Weather path | ERA5-Land / RTMA+ERA5 rad / stations | Bias, RMSE vs CIMIS | open |
| Shift window | TODO | Literature + Denise's picking experience | open |
| Resting metabolic rate M_rest | TODO | NIOSH/OSHA source | open |
| Direct-beam fraction method | TODO | Literature | open |
| CDL confidence cut-off, block size, min patch | TODO | Agent proposal + approval | open |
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
| KFMLF7Q65RSOACZP2VIBLVD5 | M1 Step 8d: winning improved RF 10 m COG to Drive (`m1_mask_best_2022.tif`) | 2026-12-03 01:23 PT | ~14 min (55% done at 01:32) | RUNNING |
| XQI7BDLT4FALGIG5TBAASSG3 | M1 Step 8d: winning improved RF 10 m Asset (`m1_mask_best_2022`, MODE pyramiding) | 2026-12-03 01:23 PT | ~12 min after Drive task | READY |

## Current outputs
| Path | Version | What it is | Validated? |
|---|---|---|---|
| Drive: `hidden_heat_exports/hidden_heat_setup_smoke_test.csv` | v001 | Export pipeline smoke test table | Yes (COMPLETED) |
| `outputs/m1_fields/v001/candidate_strata.csv` | v001 | Secret candidate strata lookup table (260 rows) | Audited (1 edge point flagged) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_candidates_2022` | v001 | Blind candidate points FeatureCollection (260 pts) | Yes (COMPLETED) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_train_samples_2022` | v001 | 9,000 CDL training samples (0 in test blocks) | Yes (COMPLETED, 0 leakage) |
| `projects/dmarcenvs115c/assets/hidden_heat/naip_labels_2022` | v003 | Merged deduplicated NAIP hand labels (252 valid: 183 test / 69 train, 8 unsure dropped) | Yes (COMPLETED) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_train_samples_v002_2022` | v003 | 16,000 1:5:10 CDL train-block samples (15,996 interior land used) | Yes (COMPLETED) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_mask_rf_2022` | v001 | 10 m RF (100 trees) 50-px filtered mask | Scored (stratum-w F1 0.224) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_mask_knn_2022` | v001 | 10 m kNN (k=7) 50-px filtered mask | Scored (stratum-w F1 0.142) |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_mask_best_2022` | v003 | Winning improved RF 10 m mask (1:5:10, 10x HL, t*=0.21, 50-px, land-only, MODE) | Exporting (`XQI7BDLT4FALGIG5TBAASSG3`) |
| `outputs/m1_fields/v002/benchmark/` | v002 | Reconciled 10 m RF/kNN/CDL zonal ha, pixel agreement (with kNN), block land fraction, unified zone map | Reconciled (diff <= 0.03 ha) |
| `outputs/m1_fields/v003/` | v003 | Merged labels, A_h table, CV curves, 4-model test accuracy table, Olofsson area estimate (3,434 ha), land-only agreement, 6-class overnight PNG map | Steps 1–3 complete; Step 4b/4c/chips/4-class map run once `XQI7BDLT4FALGIG5TBAASSG3` completes |
| `outputs/m2_wbgt/v001/` | v001 | 2022 hourly WBGT Parquet, 13-cell NIOSH 300/415 W summary, 3-cell shoreline-gradient plot | Unvalidated preview (pending CIMIS) |

## Blockers / questions for Denise
- Run `/status` in ~15–20 min to check `KFMLF7Q65RSOACZP2VIBLVD5` (Drive COG) and `XQI7BDLT4FALGIG5TBAASSG3` (Asset), then run `.venv\Scripts\python src/m1_fields/10_export_winner_and_maps.py` (~45 s) to finish patch-filtered F1, band/county table, 3 NAIP chips, and 4-class winner map.
- Critical scientific finding for TDD §6: CDL 221 itself has only 19.4% unweighted / 17.3% stratum-weighted precision and 7.9% stratum-weighted recall against May 2022 NAIP; DWR 2022 T20 polygons (Step 7) or NAIP/DWR-supervised training should be evaluated next to overcome CDL pseudo-label noise.
