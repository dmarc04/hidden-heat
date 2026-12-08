# Hidden Heat

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/dmarc04/hidden-heat/blob/master/notebooks/hidden_heat_demo.ipynb)

**Mapping occupational Wet-Bulb Globe Temperature (WBGT) and regulatory heat-rest gaps across California coastal strawberry fields (Pajaro and Northern Salinas Valleys).**

UCSC GISTAR (GIST 250) Final Project — Denise Marc, 2026.

The Technical Design Document is submitted separately for GIST 250.

---

## How this project was built

A human-directed agentic workflow, built for a course on geospatial technology applications.
- **Author (Denise Marc):** set the research question and study design, hand-labeled the validation points, reviewed, edited and approved every prompt before it was sent to the agent and every plan before it ran, made the key method decisions, and checked reported numbers against their output files.
- **Google Antigravity (Gemini models):** planned, wrote, ran and debugged the code under a plan-then-approve loop ([logs/PROCESS_REPORT.md](logs/PROCESS_REPORT.md)).
- **Anthropic Claude:** reviewed plans and outputs independently, drafted most prompts from the author's direction, checked references against original sources, and made some figures.

Errors caught along the way, including figures the agent reported that existed in no output file, are recorded in the process log. Catching and correcting them is part of what this project documents.

---

## Research Question

How often does outdoor Wet-Bulb Globe Temperature (WBGT) across Santa Cruz and Monterey County strawberry fields exceed NIOSH Recommended Exposure Limits (REL, moderate work (300 W) / heavy work (415 W)) and Recommended Alert Limits (RAL) during the May–October agricultural season, and how many minutes of recommended rest go unmet under California's current dry-bulb temperature threshold (Cal/OSHA Title 8 §3395 high-heat trigger at 95 °F / 35.0 °C plus IWC Order 14 baseline breaks)?

Results are modeled screening estimates comparing NIOSH recommended limits with current California rules — a starting point for discussion, not findings about any specific farm or worker.

---

## Repository Structure

```text
hidden-heat/
├── config/
│   └── pajaro_salinas.yaml      # Single source of parameters (no secrets or personal GEE project ID)
├── src/hiddenheat/              # Installable Python package (`hiddenheat` CLI)
│   ├── fields/                  # Study-area zones, DWR crop map, centroid-to-cell assignment
│   ├── weather/                 # Earth Engine client, native ERA5-Land extraction, CIMIS client
│   ├── wbgt/                    # Solar zenith/Erbs fdir, EPA ISC3 rural wind, thermofeel WBGT engine
│   ├── correct/                 # Month × local-hour linear-scaling bias correction & LOSO validation
│   ├── rules/                   # NIOSH REL/RAL, Cal/OSHA §3395 + IWC Order 14, rest gap, reconciliation
│   ├── viz/                     # Vector basemaps (EPSG:3310), exceedance maps, diagnostic charts
│   └── cli.py                   # `hiddenheat run --year YYYY --mode grid|station`
├── tests/                       # Unit tests (config guardrails, NIOSH/§3395 rules, native grid, parity)
├── figures/                     # Presentation & report PNG figures (frozen + native-grid comparisons)
├── docs/                        # Checked references (REFERENCES.md), pipeline reference, lit review, WBGT/M1 provenance, comparisons
├── data/sample/                 # Small offline sample data for quick smoke tests
├── tools/gee_labeler/           # Google Earth Engine visual labeling helper & candidate generator
├── notebooks/                   # Interactive analysis notebooks (index only; core logic lives in src/)
├── archive/                     # Retired AlphaEarth M1 scripts & superseded 2022 prototype CSV/JSON/MD
├── prompts/                     # Module specification prompts (AI-process record)
├── logs/                        # Process report & usage log (AI-process record)
├── .agents/                     # Scoped coding & literature rules (AI-process record)
├── outputs/                     # Git-ignored local pipeline outputs (versioned v001, v002, ...)
├── LICENSE                      # MIT License (code)
├── ATTRIBUTIONS.md              # Third-party data, regulation, and software attributions
└── CHANGELOG.md                 # Version history (including the native ERA5-Land grid fix)
```

---

## Quick Start

### 1. Environment & Package Installation

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e . --no-deps
```

### 2. Credentials (`.env`)

Requires an Earth Engine account and a Google Cloud project registered for Earth Engine. Copy `.env.example` to `.env` (git-ignored) and supply **your own** credentials:

- `GEE_PROJECT_ID`: Your personal Google Earth Engine Cloud project ID (each user supplies their own; no personal project ID is hard-coded in tracked code or config).
- `CIMIS_APPKEY`: Your free California Irrigation Management Information System (CIMIS) Web API application key from https://cimis.water.ca.gov/ (required for `--mode station`; not needed for `--mode grid`).

### 3. CLI Usage & Run Modes

| Mode | Command | Requirements | Output & Caveat |
| --- | --- | --- | --- |
| **Station mode (`--mode station`)** | `hiddenheat run --year 2022 --mode station` | Earth Engine + `CIMIS_APPKEY` in `.env` | Produces dual estimates: station-referenced (primary, bias-corrected to CIMIS) and uncorrected grid. |
| **Grid mode (`--mode grid`)** | `hiddenheat run --year 2023 --mode grid` | Earth Engine only (no CIMIS key needed) | Raw grid — the warmer of the two estimates (uncorrected; averaged `+1.76 °C` above nearby CIMIS stations in 2022 and `+1.90 °C` in 2023). |

- **Supported Years:** Wired and tested: **2022, 2023** (`time.years_supported: [2022, 2023]`). DWR `MAIN_CROP` also exists for **2019–2021** — add the year's REST URL to `config/pajaro_salinas.yaml` (`fields.dwr_rest_urls` and `time.years_supported`) to enable (untested). Requesting an unwired year raises a clear `ValueError` rather than `KeyError`.
- **`--live-gee`:** Fetches CA DWR Final strawberry fields via ArcGIS REST (when no local GeoParquet is present) and extracts monthly `ECMWF/ERA5_LAND/HOURLY` directly from Earth Engine at native `crsTransform` with pre-month image-count and band availability checks. Without `--live-gee`, `hiddenheat run` executes offline against cached inputs (defaulting to `outputs/m2_wbgt/v004/`).

Run the unit test suite:

```bash
python -m unittest discover -s tests -v
```

In a fresh clone, 3 tests that need large local outputs (hourly Parquets, field GeoParquet) are skipped; all 29 run in the full working copy.

---

## Key Methods & Prototype Summary

- **Fields (Module 1 — Main vs. Cycling Crop):** A field counts as strawberry when DWR's main crop is strawberries (`MAIN_CROP == 'T20'`): **1,459 fields, 6,227 ha** in 2022 (stratum-weighted F1 = 0.743 [0.541, 0.882], unweighted F1 = 0.755 [0.609, 0.870] on 183 blind May 2022 NAIP test labels; see [docs/M1_ALPHAEARTH_METHOD.md](docs/M1_ALPHAEARTH_METHOD.md)). Counting a field if strawberries appear in any crop slot (fields cycling in and out of strawberries) gives **2,056 fields, 9,968 ha** (stratum-weighted F1 = 0.671 [0.465, 0.817]) — kept as an upper-bound sensitivity (`field_definition: any_col_t20`).
- **AlphaEarth & CDL Fallback:** AlphaEarth satellite embeddings trained on CDL 221 pseudo-labels were benchmarked for field mapping and retired (best stratum-weighted blind-test F1 = 0.224 [0.063, 0.469] for Overnight RF; unweighted test F1 ≤ 0.311 across all AlphaEarth/CDL models on 183 blind May 2022 NAIP test labels; see [docs/M1_ALPHAEARTH_METHOD.md](docs/M1_ALPHAEARTH_METHOD.md)). They are annual summaries, so a field rotated mid-year blends both crops. USDA CDL is the suggested fallback outside California (not implemented).
- **Weather & WBGT Engine (Module 2):** Hourly `ECMWF/ERA5_LAND/HOURLY` (May 1–Oct 31, 4,416 hours) extracted month-by-month at native `crsTransform` with pre-month availability checks, mid-hour (`t − 30 min`) Erbs (1982) diffuse/direct decomposition, and EPA ISC3 rural wind-height scaling (`10 m → 2 m`, 0.13 m/s floor). *(For larger study areas or multi-year runs, Earth Engine batch export via `toAsset` is the recommended scaling route.)* WBGT uses `thermofeel.liljegren.wbgt` from `thermofeel 2.2.0` — an internal function, pinned exactly; a test checks the version and 7-argument signature. See [docs/WBGT_ENGINE.md](docs/WBGT_ENGINE.md), [docs/WBGT_PROVENANCE.md](docs/WBGT_PROVENANCE.md), and [CHANGELOG.md](CHANGELOG.md).
- **Distance-Band Definition (Cell Zone vs. Field Centroid):** All Module 3 exposure and rest-gap summaries (`band_summary_m3_*.csv`, `presentation_headline_table_*.csv`, `season_total_unmet_rest_*.csv`) group strawberry hectares by the distance band (`Coastal <10 km`, `Mid-Valley 10–20 km`, `Inland >=20 km` from the ESA WorldCover v200 open-ocean shoreline) of each field's **assigned native ERA5-Land `0.1°` pixel centre** (`strawberry_ha_per_native_cell_*.csv :: zone`), because weather and exceedance hours are defined at the pixel level. (By contrast, the standalone Module 1 field-inventory summary `dwr_main_2022_area_by_band_and_county.csv` classifies each field polygon by its own centroid distance to the shoreline.)
- **Regulatory Rest-Gap Engine (Module 3):** Evaluates 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00) shifts under NIOSH (2016) REL/RAL time-weighted average work/rest equations versus Cal/OSHA Title 8 §3395 (≥ 95 °F / 35.0 °C trigger: +10 min net / +5 min nominal per 2 h) plus IWC Order 14 baseline breaks (20 min).
- Key results and their source files: [docs/numbers_registry.csv](docs/numbers_registry.csv) (regenerate with `scripts/build_numbers_registry.py`).

---

## Station Data Gaps

- **QC & gap-handling rule (identical in 2022 and 2023):** Any CIMIS hourly observation carrying a severe/synthetic/unverified QC flag (`M, S, I, N, A, E, Q, P, T, H, L`) or falling outside physical bounds is set to missing (`NaN`); no gap filling or interpolation is performed. A station hour is dropped from WBGT pairing if any required input (`air_temp_C`, `rel_hum_pct`, `sol_rad_W_m2`, or `wind_speed_2m_mps`) is missing. Month × local-hour bias bins with fewer than `10` valid pairs fall back to the station's seasonal hour-of-day mean; **`0` fallback bins were triggered in 2022 (`min n_wbgt = 21`) and `0` in 2023 (`min n_wbgt = 19`)**.
- **Scope of impact:** Missing station hours affect only the correction and validation, not the raw grid.

| Year | CIMIS Station | Missing `T` / `RH` / `Td` (hrs) | Missing Solar (hrs) | Missing 2 m Wind (hrs) | Missing Any WBGT Input (hrs / 4,416) |
| --- | --- | ---: | ---: | ---: | ---: |
| 2022 | `209` Watsonville West II | 20 / 20 / 20 | 0 | 15 | 35 |
| 2022 | `129` Pajaro | 40 / 40 / 40 | 0 | 43 | 83 |
| 2022 | `116` Salinas North | 5 / 5 / 5 | 0 | 54 | 59 |
| 2022 | `214` Salinas South II | 34 / 34 / 34 | 0 | 1 | 35 |
| 2023 | `209` Watsonville West II | 1 / 1 / 1 | 0 | 325 | 326 |
| 2023 | `129` Pajaro | 0 / 0 / 0 | 0 | 73 | 73 |
| 2023 | `116` Salinas North | 5 / 5 / 5 | 0 | 45 | 50 |
| 2023 | `214` Salinas South II | 0 / 0 / 0 | 0 | 14 | 14 |

---

## How to Read the Maps

### Single-Panel Raw Grid Maps (e.g., 2023 Grid-Only)
- Each square = one ERA5-Land weather pixel (~9 × 11 km). Colour = hours over the NIOSH moderate work (300 W) limit (WBGT ≥ 28.2 °C), 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00), May–Oct (colour scale shared across years: 0–36 h).
- Hatched blue squares: no weather data — ERA5-Land treats these pixels as mostly water. Blue fields there use the nearest land pixel's weather.
- Raw grid — not adjusted to ground stations. It averaged ~1.8–1.9 °C above nearby CIMIS stations (2022: +1.76 °C; 2023: +1.90 °C), so these hours are likely on the warm side.
- Small-acreage cells carry little weight — check the `ha` label.

### Two-Panel Comparison Maps (Station-Adjusted vs. Raw Grid)
- **Adjusted panel (`Adjusted to ground stations (station-referenced)`):** Each pixel is lowered by its nearest CIMIS station's typical gap (grid minus station) for that month and hour — e.g., `0.2 to 2.5 °C` on September afternoons in 2022 (`1.0 to 1.7 °C` in 2023). This fixes the grid's average error, not extremes. Red stars mark the four active CIMIS stations.
- **Read the two panels as a range:** adjusted = lower estimate, raw grid = the warmer of the two estimates.
- **Hatched blue:** no weather data (mostly water); blue fields use the nearest land pixel.
- **Shared colour scale:** All NIOSH REL 300 W maps share a single 0–36 h colour scale across years; REL 415 W maps use their own scale.

---

## Limitations

1. **Grid resolution:** ERA5-Land is 0.1° (~11 km), averaging across microclimates within each cell; two coastal pixels with strawberry fields are sea-masked in ERA5-Land and borrow weather from the nearest valid native pixel (logged explicitly in `v004`).
2. **Station non-stationarity:** Mean month × hour linear scaling reduces seasonal bias near zero but under-corrects extreme heat-wave peaks (`+1.225 °C` pooled corrected residual during Sep 4–9, 2022 in `v004`; `+0.622 °C` during Oct 3–8, 2023 in `v006_2023_station`).
3. **WBGT solver & solar constants:** `thermofeel` uses solar constant `E0 = 1` in the Erbs clearness index and hourly averages rather than sub-hourly peak gusts; results are reported alongside both station-referenced and uncorrected grid estimates.
4. **Shift assumption:** Analysis uses a fixed 06:00–15:00 PDT (9 hourly periods, hour-ending 07:00–15:00) shift and standardized moderate work (300 W) / heavy work (415 W) metabolic rates.

---

## References & AI Disclosure

- Final checked reference list: [docs/REFERENCES.md](docs/REFERENCES.md) (slide-deck citation map and AI disclosure: [docs/REFERENCES_presentation.md](docs/REFERENCES_presentation.md)).
- AI process record: see **How this project was built** above, plus [logs/PROCESS_REPORT.md](logs/PROCESS_REPORT.md), [prompts/](prompts/), and [.agents/](.agents/).

---

## License

- **Code:** [MIT License](LICENSE) (`Copyright (c) 2026 Denise Marc`).
- **Documentation and Figures (`docs/`, `figures/`):** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Third-party data keep their own licenses — see [ATTRIBUTIONS.md](ATTRIBUTIONS.md).
