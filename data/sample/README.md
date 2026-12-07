# Offline Sample Data

Compact real 2022 slices extracted from cached Hidden Heat outputs for offline unit tests and smoke tests (no synthetic data):

- `sample_era5_cell09_sep2022.parquet` — 10-day hourly ERA5-Land slice (2022-09-01 to 2022-09-10 PDT, `cell_09` from `M2 v003`, including the Sep 6 14:00 PDT worked hour documented in `docs/WBGT_PROVENANCE.md`).
- `sample_dwr_fields_20.csv` — 20 real DWR 2022 `MAIN_CROP == 'T20'` strawberry field centroids and areas (`EPSG:3310` & WGS84) spanning valid coastal, inland, and sea-masked coastal pixels.
