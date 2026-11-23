# PROJECT_STATE (single source of progress: the agent reads this first every session)

Last updated: 2026-11-23 03:21 PT by Denise / agent

## Module status
| Module | Stage | Current version | Last checkpoint | Notes |
|---|---|---|---|---|
| Setup | Approved | v001 | 2026-11-23 | env, auth, catalog verification, export smoke test passed |
| M1 Fields | Not started | — | — | waits on NAIP hand labels |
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

## Current outputs
| Path | Version | What it is | Validated? |
|---|---|---|---|
| Drive: `hidden_heat_exports/hidden_heat_setup_smoke_test.csv` | v001 | Export pipeline smoke test table | Yes (COMPLETED) |

## Blockers / questions for Denise
-
