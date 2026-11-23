MODULE 2: COMPUTE HOURLY WBGT (Specify step) · prototype season 2022-05-01 to 2022-10-31

Inputs (from config.yaml):
- ECMWF/ERA5_LAND/HOURLY bands t2m, d2m, u10, v10, sp, ssrd_hourly for every ERA5-Land cell that intersects the study area (expect about 10; report the exact count)
- CIMIS hourly records, stations 209, 129, 19, 116, 214 (AppKey from .env; batch under 1,750 records per query)
- fields_2022 from Module 1, for the field-to-cell lookup

Expected outputs (outputs/m2_wbgt/v001/):
- weather_cells_2022.parquet: one row per cell × local hour, in °C, m/s, Pa, W/m², with a radiation-flag column
- cell_lookup_2022.parquet: field_id → cell_id (nearest valid cell for empty coastal cells; count reported)
- cimis_2022.parquet: QC'd station data, with gaps counted per station
- wbgt_cells_2022.parquet: Liljegren WBGT (sun-exposed), thermofeel primary, PyWBGT column for comparison
- validation table: bias and RMSE per variable and for WBGT, overall and by hour of day, grid vs station; time-alignment lag (hours) from daily radiation curves
- a one-day hourly plot for one station: grid vs station T, RH, radiation, WBGT

Steps the plan must cover (TDD §4.2):
1. Choose the extraction method (Xee, getRegion per season, or batched Export.table) and justify it in terms of speed and quota. 2. Unit conversions; wind speed from u/v; UTC → America/Los_Angeles. 3. Assert 4,416 hours. 4. Radiation sanity check (night ≈ 0, flag abnormal hours, never interpolate). 5. Solar zenith angle and direct-beam fraction: propose a method with a citation (config TODO). 6. WBGT with both libraries; publish the max absolute difference; reproduce a published reference case. 7. CIMIS fetch, QC, and alignment. 8. Validation statistics. 9. Bias correction by month × hour only if validation supports it; show before and after.

Decision rule to report: if ERA5-Land validates poorly across the fog gradient, quantify how poorly and propose Path B (RTMA for T/RH/wind + ERA5 radiation) or Path C (stations only). Don't switch paths without my approval.

Checks before the checkpoint: catalog bands confirmed; no NaNs after the coastal fill (assert); time zone correct (a plot of mean radiation by local hour peaks near local solar noon); two-library WBGT agreement within a tolerance you propose and justify.

Show me the Implementation Plan and wait for approval.
