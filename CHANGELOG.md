# Changelog

All notable changes to **Hidden Heat** are documented in this file.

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
