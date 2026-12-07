# Changelog

All notable changes to **Hidden Heat** are documented in this file.

## [0.2.0] - 2026-12-06 (Restructure & Native-Grid Fix)

### Added
- Installable Python package `src/hiddenheat/` (`fields`, `weather`, `wbgt`, `correct`, `rules`, `viz`) with CLI entrypoint `hiddenheat run --year YYYY --mode grid|station`.
- Region-parameterized configuration at `config/pajaro_salinas.yaml` (adds `time.year`, `fields.field_definition`, and `datasets.era5_land.native_transform`; removes hard-coded personal `GEE_PROJECT_ID`).
- `LICENSE` (MIT for code), `ATTRIBUTIONS.md` (third-party data/software terms & CC BY 4.0 notice), `pyproject.toml`, `data/sample/`, `figures/`, and `archive/`.
- Offline parity verification gate confirming verbatim parity between the restructured package and frozen `M2 v003` / `M3 v001` outputs prior to native-grid extraction.

### Changed
- Renamed WBGT wrapper module to `src/hiddenheat/wbgt/engine.py` (wrapping `thermofeel.liljegren.wbgt`).
- Moved `GEE_PROJECT_ID` out of tracked source code and YAML config into `.env` (user-supplied).
- Ignored `outputs/` in `.gitignore` while preserving presentation figures in `figures/` and prototype CSV/JSON/MD provenance in `archive/prototype_outputs/`.

*(Native-grid `M2 v004` / `M3 v002` fix details appended upon Phase B/C completion.)*

## [0.1.0] - 2026-12-04 (`presentation-2026-12-04` freeze)

- Frozen GIST 250 presentation prototype on tag `presentation-2026-12-04` and branch `prototype` (`133577f`).
- Includes M1 (`v005` DWR `MAIN_CROP == 'T20'` fields), M2 (`v001`–`v003` ERA5-Land rural wind + CIMIS month × hour bias correction), M3 (`v001` NIOSH REL/RAL vs Cal/OSHA §3395 rest-gap analysis and independent reconciliation), and presentation basemap figures.
