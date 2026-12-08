# Changelog

All notable changes to **Hidden Heat** are documented in this file.

## [0.3.4] - 2026-12-07 (Station-Mode CIMIS Auto-Fetch, Key Safety & Live Cell)

### Added
- **Station-mode CIMIS auto-fetch (`src/hiddenheat/cli.py`, `src/hiddenheat/weather/cimis.py`):** In `--mode station`, missing year-specific CIMIS hourly Parquet and station metadata CSV files are fetched automatically via the CIMIS Web API (`CIMIS_APPKEY` from `.env`/environment/Colab Secrets) and saved to `outputs/pajaro_salinas/<year>/station/` (no hard-coded `v002` path; existing 2022 offline cache parity preserved). Verified end-to-end in a zero-cache clean clone (`hiddenheat run --year 2023 --mode station --live-gee` reproduces `0.48 h` adjusted / `4.92 h` raw grid and exact `band_summary_m3_2023.csv` parity).
- **CIMIS key redaction & unit test (`tests/test_station_parity_and_guards.py`):** Added `redact_cimis_secret()` to strip `appKey=...`, header tokens, and literal key values from any HTTP/JSON error message or notebook subprocess output, plus a unit test verifying missing-cache + missing-key `ConfigError` and URL/exception redaction (`29/29` tests passing locally; `26` pass / `3` skip in a fresh clone; `0` key leaks across tracked files and `logs/`).

### Changed
- **Colab demo notebook live cell (`notebooks/hidden_heat_demo.ipynb`):** Selects `LIVE_MODE = "station"` when `CIMIS_APPKEY` is available (else `"grid"`), captures subprocess stdout/stderr, and prints the last 40 redacted lines on run/error; re-executed cleanly offline (`RUN_LIVE_GEE = False`).
- **Registry reconciliation (`docs/numbers_registry.csv`, `figures/m3_v002_rest_common_days.png`):** Reconciled `2023 weather on 2022 fields` (`0.68 / 8.97 / 15.73 / 5.05 h`), added 24 `fig2b_2022_v002_*` entries (`679` total), and updated `m3_v002_rest_common_days.png` labels.

## [0.3.3] - 2026-12-07 (Final Map Polish, Colab Demo, GEE Labeler, Pipeline Reference & Privacy Scan)

### Added
- **Colab demo notebook & compatible bounds (`notebooks/hidden_heat_demo.ipynb`, `requirements-colab.txt`, `tests/fixtures/`):** Offline-first interactive demo (`4.32 MB`, executed cleanly in a fresh clean-clone venv: `69.4 s` initial install + run, `5.2 s` warm rerun; `25/25` offline tests PASS, `3` local-output tests skipped), golden 2022 `v002` summary CSV fixtures in `tests/fixtures/`, 2022 & 2023 two-panel REL 300 W + QA maps, signed `+.3f` validation formatting, data credits & licensing cell, `Open in Colab` badge in `README.md`, and optional `RUN_LIVE_GEE` cell with `google.colab.userdata` secret handling.
- **One-page pipeline reference (`docs/PIPELINE.md`):** Built directly from `src/hiddenheat/` covering all 6 stages (`fields → weather → WBGT → correction/validation → rules → maps`) with modules, CLI commands, inputs, outputs, and Mermaid diagram.

### Changed
- **Map polish (`src/hiddenheat/viz/maps.py`, 8 re-rendered maps in `figures/`):** Slide versions now show hours-only cell labels (`10.5 pt`, semi-transparent boxes so fields stay visible) with `#129`-style leader-line station labels; titles use plain language only (version tags moved to footers); terminology standardized to `moderate work (300 W)` and `heavy work (415 W)` across maps and `README.md`.
- **GEE hand-labeling tool (`tools/gee_labeler/labeling_helper.js`, `tools/gee_labeler/README.md`):** Parameterized `GEE_PROJECT_ID`, `AOI`, `YEAR`, `CLASSES`, and `EXPORT_NAME` at top of file with zero personal paths; documented independent labeling protocol, export format, and DWR pipeline status.
- **Privacy scan & pandas 4 compatibility:** Replaced all 12 personal GEE project ID hits across `PROJECT_STATE.md` and `archive/prototype_outputs/` with `<YOUR_GEE_PROJECT_ID>` (`0` privacy hits across 196 tracked files and executed notebook outputs); updated `solar.py` `dt.dayofyear` → `dt.day_of_year`.

## [0.3.2] - 2026-12-07 (Wording, Provenance Registry, Leader-Line Maps & Shared REL 300 W Scale)

### Added
- **Programmatic numbers registry (`scripts/build_numbers_registry.py` → `docs/numbers_registry.csv`):** `655` unique provenance-tracked entries read directly from output files and NIOSH equations (headline & band tables, field counts/ha, validation bias/RMSE/LOSO, 2022 `v004` Sep 4–9 & 2023 Oct 3–8 heat-spell residuals, station missing hours, worked example, and NIOSH thresholds).
- **Full worked-example inputs & solver components (`docs/worked_example_2022-09-06_1400.csv`):** Complete grid and CIMIS station inputs (`Ta`, `RH`, `2 m wind`, global & direct solar / `fdir`, `cos(SZA)`, pressure) and `thermofeel.liljegren` intermediates (`Tnwb`, `Tg`, `Ta` → `WBGT`) for `2022-09-06 14:00 PDT` (`214 ↔ N36.6_W121.5`, `209 ↔ N36.9_W121.8`).
- **`README.md` "Station Data Gaps" section & confirmed licenses:** Documented the QC/gap-handling rule (`0` fallback bins in 2022 and 2023; missing station hours affect only correction and validation, not the raw grid), missing-hours table per station × variable × year, and confirmed MIT (code) + CC BY 4.0 (docs & figures) licensing.

### Changed
- **Standardized wording & third-person style:** Replaced `"high end"` everywhere with `"the warmer of the two estimates"` (and updated 2023 grid-only box text); removed first-person pronouns (`our`, `we`) across `docs/`; updated stale `v003` `+0.9 °C` heat-wave residual references to `v004` `+1.225 °C` (vs. `+0.622 °C` during Oct 3–8, 2023).
- **Maps (`src/hiddenheat/viz/maps.py`, `figures/`):** Offset all 4 CIMIS station labels into open space with short crimson leader lines (zero overlap with cell labels on standard and slide versions), applied a shared `0–36 h` colour scale across years to all NIOSH REL 300 W maps (`2022 v002`, `2023 station`, `2023 grid-only`; `REL 415 W` retains its own scale), and updated `"How to read this map"` wording.

## [0.3.1] - 2026-12-07 (2023 Station Mode, Guards & Self-Explanatory Maps)

### Added
- **2023 season (May–Oct 2023; DWR 2023 crop map) station mode (`outputs/m2_wbgt/v006_2023_station/`, `outputs/m3_rules/v004_2023_station/`):** Pooled uncorrected shift-hour WBGT bias `+1.898 °C` (`RMSE = 2.836 °C`, trips `±1.0 °C` STOP rule → correction applied); LOSO transfer bias within `±0.4 °C` at every station (`209 +0.388`, `129 −0.358`, `116 −0.048`, `214 +0.046`, pooled `+0.002 °C`); Oct 3–8 hottest-spell pooled corrected residual `+0.622 °C` (vs. `+1.225 °C` in `v004` Sep 4–9, 2022); station-referenced vs raw-grid `REL 300 W` exceedance hours (`Coastal [0.0, 0.7]`, `Mid-Valley [1.0, 9.3]`, `Inland [1.6, 16.1]`, `Study [0.5, 4.9]`); independent REL 300 W reconciliation `14/14 MATCH`.
- **Self-explanatory maps (`src/hiddenheat/viz/maps.py`, `figures/`):** Added sea-mask hatching (`n = 4`), labelled CIMIS station stars on adjusted panels, plain-language panel titles (`Adjusted to ground stations (station-referenced)` / `Raw grid — the warmer of the two estimates (uncorrected)`), and `"How to read this map"` boxes (standard + 2-line `>= 14 pt` slide) across 2022 `v002` (`REL 300 W`, `REL 415 W`), 2023 grid-only (`REL 300 W`), and 2023 station-mode (`REL 300 W`) maps; updated QA figure legend and added `"How to read the maps"` + band-definition sections to `README.md`.
- **Unit tests (`tests/test_station_parity_and_guards.py`):** Added 2022 `--mode station` exact parity guard (including pre-existing `config_name` column), unwired-year `ValueError` check, and required `mode_prefix` check (`28/28` tests passing).

### Fixed
- **`cli.py` `config_name` merge collision:** Drop overlapping station metadata columns from `cimis_full` before merging with `active_meta` in `run_cached_pipeline` (verified exact parity on 2022 `v004`/`v002`).
- **`validate.py` required `mode_prefix`:** Removed legacy `"v003"` default from `run_insample_and_loso_validation`.
- **Wired years guardrail:** Updated `config/pajaro_salinas.yaml` `time.years_supported` to `[2022, 2023]` and made unwired years raise a clear `ValueError` (not `KeyError`) in `dwr.py` and `cli.py`.

## [0.3.0] - 2026-12-07 (2023 Season Grid-Only Run & Pre-TDD Polish Pass)

### Added
- **2023 season (May–Oct 2023; DWR 2023 crop map) grid-only run (`v006_2023` / `v005_2023_grid` / `v003_2023_grid`):** Live CA DWR ArcGIS REST fetcher (`src/hiddenheat/fields/dwr.py`, `1,538` fields / `6,754.86 ha` across `15` active native pixels, `95` sea-masked borrowed = `517.91 ha`; verified 100% exact against frozen 2022 DWR `1,459` fields / `6,227.29 ha`), month-by-month ERA5-Land native-grid extraction (`4,416/4,416` hours, availability-checked), uncorrected grid-only M3 tables (`REL 300 W` exceedance hours: Coastal `0.72`, Mid-Valley `9.27`, Inland `16.08`, Study Area Total `4.92`; holding 2022 fields fixed: `0.68 / 8.97 / 15.73 / 5.05`), hottest 6-day spell check (`2023-10-03`–`2023-10-08`), and 1-panel standard + slide maps (`figures/m3_2023_grid_rel300_exceedance_map_basemap*.png`).
- **2022 Coastal Station-209 sensitivity (`outputs/m3_rules/v002_sensitivity_coast209/`):** Re-pairing coastal cells from Station `116` to Station `209` shifted shift-hour corrected WBGT (`+0.299 °C` mean, `max|ΔWBGT| = 2.007 °C`, Elkhorn `N36.8_W121.7` near-threshold `[27.2, 28.2)` hrs `4 → 6`) with zero additional hours crossing `28.2 °C` (`SR REL 300 W` unchanged: `0.00` coastal, `3.22` study total).
- **Half-cell fix close-out QA figure & lattice unit test:** Added [docs/figures/qa_native_grid_stations_2022.png](docs/figures/qa_native_grid_stations_2022.png) (23 valid native pixels, 4 hatched sea-masked pixels, 2022 fields, 4 CIMIS stations + containing-pixel centre links) and `test_native_lattice_and_stations_inside_paired_pixel_polygons` in `tests/test_native_grid.py` (`25/25` unit tests passing).
- **Exact `thermofeel==2.2.0` pin & provenance scripts:** Pinned `thermofeel==2.2.0` in `pyproject.toml` and `requirements.txt` with exact version + 7-arg signature guard in `tests/test_time_and_engine.py`; archived `scripts/print_v002_tables.py`.

### Changed
- Relabelled 2023 season references from `"Water Year 2023"` to `"2023 season (May–Oct 2023; DWR 2023 crop map)"` across maps (`src/hiddenheat/viz/maps.py`, `figures/README.md`), `PROJECT_STATE.md`, and `CHANGELOG.md` (versioned output folder names untouched).
- Expanded `README.md` (main vs cycling fields, retired AlphaEarth `F1 = 0.654` & USDA CDL note, `thermofeel 2.2.0` engine & guard, run-modes table + `--live-gee`, Earth Engine account/Cloud project requirement) and `ATTRIBUTIONS.md` (Google Earth Engine, Copernicus ERA5-Land licence statement, DWR 2023 Final).

## [0.2.0] - 2026-12-06 (Package Restructure & Native ERA5-Land Grid Fix)

### Added
- Installable Python package `src/hiddenheat/` (`fields`, `weather`, `wbgt`, `correct`, `rules`, `viz`, `run_native_v004`) with CLI entrypoint `hiddenheat run --year YYYY --mode grid|station`.
- Region-parameterized configuration at `config/pajaro_salinas.yaml` (adds `time.year`, `fields.field_definition`, and `datasets.era5_land.native_transform`; removes hard-coded personal `GEE_PROJECT_ID`).
- `LICENSE` (MIT for code), `ATTRIBUTIONS.md` (third-party data/software terms & CC BY 4.0 notice), `pyproject.toml`, `data/sample/`, `figures/`, and `archive/`.
- Offline parity verification gate (`Phase A`) confirming bit-exact parity (`max|diff| = 0.000e+00` across all 57,408 hourly rows and every M2/M3 CSV) between the restructured package and frozen `M2 v003` / `M3 v001` outputs prior to native-grid extraction.
- Native-grid comparison report ([docs/NATIVE_GRID_COMPARISON_v004.md](docs/NATIVE_GRID_COMPARISON_v004.md)), `v003`-vs-`v004` grid overlay figure, and redrawn M3 `v002` basemap figures marking sea-masked-borrowed coastal fields.
- Unit tests for native ERA5-Land pixel centers (including Station `214` → `(36.6, -121.5)`), valid-vs-sea-masked field assignment (`tests/test_native_grid.py`), and offline WBGT/rules parity (`tests/test_parity.py`).

### Fixed (`M2 v004` / `M3 v002`; frozen `v003` / `v001` untouched)
- **Eliminated half-cell ERA5-Land resampling shift (`preview_pipeline.py:120`):** The frozen prototype called `ImageCollection.getRegion(cells_geom, 11132)` without the dataset's native affine transform, silently shifting extracted cell coordinates by **`−0.05°` south and `+0.05°` east** (`~7.1 km` SE). `src/hiddenheat/weather/era5.py` now extracts `ECMWF/ERA5_LAND/HOURLY` strictly at native `crs="EPSG:4326"` and `crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05]` (`max_lat_err < 1e-4`, `max_lon_err < 1e-4`), building cell polygons directly from native `±0.05°` pixel edges.
- **Fixed incomplete cell-selection rule (`preview_pipeline.py:53`):** The frozen prototype's `clip(study_geom).sample(region=study_geom, scale=11132)` dropped valid border cells whose centers lay just outside `study_geom` (including Station `214`'s containing cell `(36.6, -121.5)`). `v004` selects all **23 valid native 0.1° pixels** (`14` active with strawberries, `9` with `0 ha`) intersecting `study_geom` or containing any DWR `MAIN_CROP == 'T20'` field centroid.
- **Explicit containing-pixel assignment & sea-masked coastal fallback:** Fields are assigned to the native pixel containing their centroid (`1,367` fields, `5,755.98 ha`, `92.4%`); fields inside genuinely sea-masked ERA5-Land coastal pixels (`(36.9, -121.9)` and `(36.8, -121.8)`: `92` fields, `471.31 ha`, `7.6%`) borrow from the nearest valid native pixel (`EPSG:3310`), logged in `sea_masked_borrowed_fields_log_2022.csv` and distinctly marked on `M3 v002` maps.
- **Native-centre cell IDs & CLI integration:** All 23 valid native `v004` pixels are named by exact native centre (`N37.0_W121.9` .. `N36.5_W121.5`) across `v004`/`v002` outputs, maps, and docs. Native-grid extraction and station-referenced/grid pipeline execution now live directly behind `hiddenheat run --year YYYY --mode grid|station`.
- **Station pairing, uncorrected STOP rule, & LOSO transfer (`v003` vs. `v004`):** All 4 active CIMIS stations changed their underlying native pixel when the half-cell shift was removed (`209: N37.0_W121.9 → N36.9_W121.8`; `129: N37.0_W121.8 → N36.9_W121.7`; `116: N36.8_W121.7 → N36.7_W121.7`; `214: N36.7_W121.6 → N36.6_W121.5`), and all 4 now pair inside their true containing native pixel (`2.00–4.42 km` from centre). Because `v003`'s shifted extraction paired `209`, `129`, and `214` to cooler cells north/west (while pairing `116` one row north to `N36.8_W121.7`, where its bias fell slightly from `+2.206` to `+1.992 °C`), true local uncorrected pooled shift-hour WBGT bias is **`+1.756 °C`** (`RMSE = 2.831 °C`) in `v004` vs **`+1.375 °C`** (`RMSE = 2.556 °C`) in `v003` — both trip the `±1.0 °C` uncorrected-bias STOP rule, so month × hour linear-scaling correction is applied in both versions. In-sample corrected bias is `0.000 °C` by construction; out-of-sample LOSO transfer bias remains within `±1.0 °C` at every station in both versions (`v003`: `209 +0.664`, `129 −0.648`, `116 +0.173`, `214 −0.174`, pooled `+0.006 °C`; `v004`: `209 +0.847`, `129 −0.826`, `116 −0.472`, `214 +0.467`, pooled `+0.007 °C`).

### Changed
- Renamed WBGT wrapper module to `src/hiddenheat/wbgt/engine.py` (wrapping `thermofeel.liljegren.wbgt`).
- Moved `GEE_PROJECT_ID` out of tracked code and YAML config into `.env` (user-supplied).
- Ignored `outputs/` in `.gitignore` while preserving presentation figures in `figures/` and prototype CSV/JSON/MD provenance in `archive/prototype_outputs/`.

## [0.1.0] - 2026-12-04 (`presentation-2026-12-04` freeze)

- Frozen GIST 250 presentation prototype on tag `presentation-2026-12-04` and branch `prototype` (`133577f`).
- Includes M1 (`v005` DWR `MAIN_CROP == 'T20'` fields), M2 (`v001`–`v003` ERA5-Land rural wind + CIMIS month × hour bias correction), M3 (`v001` NIOSH REL/RAL vs Cal/OSHA §3395 rest-gap analysis and independent reconciliation), and presentation basemap figures.
