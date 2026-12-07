# Hidden Heat

**Mapping occupational Wet-Bulb Globe Temperature (WBGT) and regulatory heat-rest gaps across California coastal strawberry fields (Pajaro and Northern Salinas Valleys).**

UCSC GISTAR (GIST 250) Final Project — Denise Marc, 2026.

---

## Research Question

How often does outdoor Wet-Bulb Globe Temperature (WBGT) across Santa Cruz and Monterey County strawberry fields exceed NIOSH Recommended Exposure Limits (REL, 300 W moderate harvest / 415 W heavy effort) and Recommended Alert Limits (RAL) during the May–October agricultural season, and how many minutes of recommended rest go unmet under California's current dry-bulb temperature threshold (Cal/OSHA Title 8 §3395 high-heat trigger at 95 °F / 35.0 °C plus IWC Order 14 baseline breaks)?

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
├── docs/                        # Project brief, lit review, WBGT/M1 provenance, references, comparisons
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
| **Grid mode (`--mode grid`)** | `hiddenheat run --year 2023 --mode grid` | Earth Engine only (no CIMIS key needed) | Uncorrected (grid-only) — warm end of the range (`+1.76 °C` pooled shift-hour bias vs CIMIS stations in 2022). |

- **Supported Years:** Wired and tested: **2022, 2023** (`time.years_supported: [2022, 2023]`). DWR `MAIN_CROP` also exists for **2019–2021** — add the year's REST URL to `config/pajaro_salinas.yaml` (`fields.dwr_rest_urls` and `time.years_supported`) to enable (untested). Requesting an unwired year raises a clear `ValueError` rather than `KeyError`.
- **`--live-gee`:** Fetches CA DWR Final strawberry fields via ArcGIS REST (when no local GeoParquet is present) and extracts monthly `ECMWF/ERA5_LAND/HOURLY` directly from Earth Engine at native `crsTransform` with pre-month image-count and band availability checks. Without `--live-gee`, `hiddenheat run` executes offline against cached inputs (defaulting to `outputs/m2_wbgt/v004/`).

Run the unit test suite:

```bash
python -m unittest discover -s tests -v
```

---

## Key Methods & Prototype Summary

- **Fields (Module 1 — Main vs. Cycling Crop):** A field counts as strawberry when DWR's main crop is strawberries (`MAIN_CROP == 'T20'`): **1,459 fields, 6,227 ha** in 2022 (F1 = 0.869 [0.808, 0.922] on 183 blind NAIP test labels). Counting a field if strawberries appear in any crop slot (fields cycling in and out of strawberries) gives **2,056 fields, 9,968 ha** — kept as an upper-bound sensitivity (`field_definition: any_col_t20`).
- **AlphaEarth & CDL Fallback:** AlphaEarth satellite embeddings were benchmarked for field mapping (F1 = 0.654) and retired (see [docs/M1_ALPHAEARTH_METHOD.md](docs/M1_ALPHAEARTH_METHOD.md)). They are annual summaries, so a field rotated mid-year blends both crops. USDA CDL is the suggested fallback outside California (not implemented).
- **Weather & WBGT Engine (Module 2):** Hourly `ECMWF/ERA5_LAND/HOURLY` (May 1–Oct 31, 4,416 hours) extracted month-by-month at native `crsTransform` with pre-month availability checks, mid-hour (`t − 30 min`) Erbs (1982) diffuse/direct decomposition, and EPA ISC3 rural wind-height scaling (`10 m → 2 m`, 0.13 m/s floor). *(For larger study areas or multi-year runs, Earth Engine batch export via `toAsset` is the recommended scaling route.)* WBGT uses `thermofeel.liljegren.wbgt` from `thermofeel 2.2.0` — an internal function, pinned exactly; a test checks the version and 7-argument signature. See [docs/WBGT_ENGINE.md](docs/WBGT_ENGINE.md), [docs/WBGT_PROVENANCE.md](docs/WBGT_PROVENANCE.md), and [CHANGELOG.md](CHANGELOG.md).
- **Distance-Band Definition (Cell Zone vs. Field Centroid):** All Module 3 exposure and rest-gap summaries (`band_summary_m3_*.csv`, `presentation_headline_table_*.csv`, `season_total_unmet_rest_*.csv`) group strawberry hectares by the distance band (`Coastal <10 km`, `Mid-Valley 10–20 km`, `Inland >=20 km` from the ESA WorldCover v200 open-ocean shoreline) of each field's **assigned native ERA5-Land `0.1°` pixel centre** (`strawberry_ha_per_native_cell_*.csv :: zone`), because weather and exceedance hours are defined at the pixel level. (By contrast, the standalone Module 1 field-inventory summary `dwr_main_2022_area_by_band_and_county.csv` classifies each field polygon by its own centroid distance to the shoreline.)
- **Regulatory Rest-Gap Engine (Module 3):** Evaluates 06:00–15:00 PDT shifts (hour-ending 07:00–15:00, 9 h) under NIOSH (2016) REL/RAL time-weighted average work/rest equations versus Cal/OSHA Title 8 §3395 (≥ 95 °F / 35.0 °C trigger: +10 min net / +5 min nominal per 2 h) plus IWC Order 14 baseline breaks (20 min).

---

## How to Read the Maps

### Single-Panel Raw Grid Maps (e.g., 2023 Grid-Only)
- Each square = one ERA5-Land weather pixel (~9 × 11 km). Colour = hours over the NIOSH moderate-work limit (WBGT ≥ 28.2 °C), 7 am–3 pm, May–Oct.
- Hatched blue squares: no weather data — ERA5-Land treats these pixels as mostly water. Blue fields there use the nearest land pixel's weather.
- Raw grid, not adjusted to ground stations: in 2022 it ran ~1.8 °C warmer than CIMIS stations (and ~1.9 °C warmer in 2023), so read these hours as the high end.
- Small-acreage cells carry little weight — check the `ha` label.

### Two-Panel Comparison Maps (Station-Adjusted vs. Raw Grid)
- **Adjusted panel (`Adjusted to ground stations (station-referenced)`):** Each pixel is shifted by its nearest CIMIS station's typical grid-minus-station gap for that month and hour (e.g., `+0.2 to +2.5 °C` on September 14:00 afternoons in 2022; `+1.0 to +1.7 °C` in 2023). This fixes the grid's average error, not extremes. Red stars mark the four active CIMIS stations.
- **Read the two panels as a range:** adjusted = lower end, raw grid = high end.
- **Hatched blue:** no weather data (mostly water); blue fields use the nearest land pixel.

---

## Limitations

1. **Grid resolution:** ERA5-Land is 0.1° (~11 km), averaging across microclimates within each cell; two coastal pixels with strawberry fields are sea-masked in ERA5-Land and borrow weather from the nearest valid native pixel (logged explicitly in `v004`).
2. **Station non-stationarity:** Mean month × hour linear scaling reduces seasonal bias near zero but under-corrects extreme heat-wave peaks (e.g., Sep 4–9, 2022).
3. **WBGT solver & solar constants:** `thermofeel` uses solar constant `E0 = 1` in the Erbs clearness index and hourly averages rather than sub-hourly peak gusts; results are reported alongside both station-referenced and uncorrected grid estimates.
4. **Shift assumption:** Analysis uses a fixed 06:00–15:00 PDT 9-hour shift and standardized 300 W (moderate) / 415 W (heavy) metabolic rates.

---

## References & AI Disclosure

- Full APA 7 reference list and claim-to-citation traceability: [docs/REFERENCES_presentation.md](docs/REFERENCES_presentation.md).
- AI process record: see [logs/PROCESS_REPORT.md](logs/PROCESS_REPORT.md), [prompts/](prompts/), and [.agents/](.agents/). Denise Marc designed the research architecture, wrote module specifications, audited every decision, and verified spatial outputs; Google Antigravity (Gemini) assisted with code authoring, execution, and debugging under human approval gates; Anthropic Claude assisted with methodological critique and planning review.

---

## Licensing

- **Code:** Licensed under the [MIT License](LICENSE).
- **Documentation and Figures (`docs/`, `figures/`):** Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Third-Party Data and Software:** Remain under their original licenses and terms of use; see [ATTRIBUTIONS.md](ATTRIBUTIONS.md).
