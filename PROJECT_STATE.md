# PROJECT_STATE (single source of progress: the agent reads this first every session)

Last updated: 2026-11-23 03:21 PT by Denise / agent

## Module status
| Module | Stage | Current version | Last checkpoint | Notes |
|---|---|---|---|---|
| Setup | Approved | v001 | 2026-11-23 | env, auth, catalog verification, export smoke test passed |
| M1 Fields | Step 0 (Labeling) | v001 | — | 260 candidates generated; labeling helper ready; waiting on Denise hand labels |
| M2 WBGT | Not started | — | — | waits on CIMIS AppKey |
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
| 2026-11-23 | 260 blind hand-label candidates (190 test / 70 train) | 75 strawberry test candidates meet >=50 target; blind asset m1_candidates_2022 |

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
| CDYE3FDQP6EGU3PS6EGEMLLT | M1 Step 6: kNN (k=7) strawberry mask to Asset | 2026-11-23 04:58 PT | ~15–20 min | RUNNING |
| QYK3KXQLO6VGF6VWFGOSWVED | M1 Step 6: RF (100) strawberry mask to Asset | 2026-11-23 04:58 PT | ~15–20 min | RUNNING |
| 7K2D6ZKNKR56PDGRLXKY5LZX | M1 Step 6: kNN (k=7) strawberry mask COG to Drive | 2026-11-23 04:58 PT | ~15–20 min | RUNNING |
| 2ST7CQK4ZHV5TREFT23VNBLX | M1 Step 6: RF (100) strawberry mask COG to Drive | 2026-11-23 04:58 PT | ~15–20 min | RUNNING |

## Current outputs
| Path | Version | What it is | Validated? |
|---|---|---|---|
| Drive: `hidden_heat_exports/hidden_heat_setup_smoke_test.csv` | v001 | Export pipeline smoke test table | Yes (COMPLETED) |
| `outputs/m1_fields/v001/candidate_strata.csv` | v001 | Secret candidate strata lookup table (260 rows) | Yes |
| `projects/dmarcenvs115c/assets/hidden_heat/m1_candidates_2022` | v001 | Blind candidate points FeatureCollection (260 pts) | Yes (COMPLETED) |

## Blockers / questions for Denise
-
