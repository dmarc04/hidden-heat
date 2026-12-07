# Module 3: Heat-Stress Rules Engine & Regulatory Gap (`src/m3_rules/`)

Computes NIOSH (2016-106) 1-hour TWA WBGT rest minutes (300 W moderate picking & 415 W heavy; `M_rest = 115 W`, Bernard et al. 2023) and compares them against California current-rules rest (`IWC Order 14` 20 min/day + `Cal/OSHA §3395(e)` high-heat cool-down rest) across 2022 strawberry fields (`DWR 2022 MAIN_CROP == T20`, `M1 v005`) and weather (`M2 v003`, both `station-referenced` and `grid` estimates).

## Inputs (read-only)
- `config.yaml`
- `outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv` & `m1_fields_dwr_main_2022.geoparquet`
- `outputs/m2_wbgt/v003/weather_wbgt_2022.parquet` & `month_hour_offsets_2022.csv`
- `outputs/m2_wbgt/v002/cimis_station_metadata_2022.csv`

## Outputs (`outputs/m3_rules/v001/`)
- Per-cell and strawberry-ha-weighted band tables, presentation headline table, `cell_07` Marina coastal-offset sensitivity CSV, and 2 publication figures.

## How to run
```powershell
.venv\Scripts\python -m unittest -v tests/test_rest_minutes.py
.venv\Scripts\python src/m3_rules/01_run_m3_fast_track.py
```
