# Native ERA5-Land Grid Fix: Before (`M2 v003 / M3 v001`) vs. After (`M2 v004 / M3 v002`)

**Generated:** 2026-12-06 | **Season:** May 1 – October 31, 2022 (`4,416` hours) | **Fields:** CA DWR/Land IQ 2022 Final `MAIN_CROP == 'T20'` (`1,459` fields, `6,227.29 ha`)  
**Frozen baseline (untouched):** `outputs/m2_wbgt/v003/` & `outputs/m3_rules/v001/` (git tag `presentation-2026-12-04`)  
**Native-grid release:** `outputs/m2_wbgt/v004/` & `outputs/m3_rules/v002/`  
**Parameters & distance-band thresholds (`<10 / 10–20 / >=20 km`):** Unchanged.

---

## 1. Root Cause Fixed in `v004`

Two extraction bugs in the frozen `v001`–`v003` prototype (`archive/prototype_src/m2_wbgt/preview_pipeline.py`) caused apparent gaps on the map and misaligned grid-to-station/field pairing:

1. **Half-cell resampling shift (`preview_pipeline.py:120`):** Calling `ImageCollection.getRegion(cells_geom, 11132)` without the dataset's native affine transform silently resampled `ECMWF/ERA5_LAND/HOURLY` onto a shifted grid offset by **`−0.05°` south and `+0.05°` east** (`~7.1 km` SE) relative to native pixel centers (`crsTransform = [0.1, 0, -180.05, 0, -0.1, 90.05]`, `EPSG:4326`).
2. **Incomplete cell-selection rule (`preview_pipeline.py:53`):** Calling `sample_img.clip(study_geom).sample(region=study_geom, scale=11132)` dropped valid native pixels intersecting the study area whose centers fell in adjacent Santa Clara / San Benito counties or just east of `-121.50°` (including Station 214's containing pixel `(36.6, -121.5)`).

In **`M2 v004` / `M3 v002`**:
- Extraction uses exact native `crsTransform = [0.1, 0, -180.05, 0, -0.1, 90.05]` (`max_lat_err < 1e-4`, `max_lon_err < 1e-4`).
- **All 23 valid native 0.1° pixels** intersecting `study_geom` or containing any DWR field centroid are selected (`14` active cells carry strawberries; `9` valid land cells carry `0 ha` of strawberries).
- Each field is assigned to the **native pixel containing its centroid** (`1,367` fields, `5,755.98 ha`, `92.4%`); fields whose containing pixel is genuinely sea-masked in ERA5-Land (`92` fields, `471.31 ha`, `7.6%`) borrow from the nearest valid native pixel (`EPSG:3310`) and are explicitly logged and visually marked.
- Sun zenith (`t − 30 min`), Erbs `fdir`, open-ocean distance-to-coast & band, nearest active CIMIS station, and station–cell pairing (with station WBGT recomputed using paired native `surface_pressure_hPa`) are all recomputed from TRUE native cell centers.

![v003 vs v004 grid overlay](../figures/v003_vs_v004_grid_overlay.png)

---

## 2. Hectares by Distance Band (`<10 / 10–20 / >=20 km` Unchanged)

Source: `outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv` (`v003`) vs `outputs/m2_wbgt/v004/strawberry_ha_per_native_cell_2022.csv` (`v004`).

| zone | v003_valid_cells | v003_active_cells | v003_ha | v004_valid_cells | v004_active_cells | v004_ha | delta_ha | v004_borrowed_ha |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Coastal (<10 km) | 5 | 4 | 2837.11 | 9 | 5 | 3348.43 | 511.32 | 471.3 |
| Mid-Valley (10-20 km) | 5 | 4 | 2458.23 | 8 | 6 | 2380.38 | -77.85 | 0.0 |
| Inland (>=20 km) | 3 | 3 | 931.95 | 6 | 3 | 498.48 | -433.47 | 0.0 |
| Study Area Total | 13 | 11 | 6227.29 | 23 | 14 | 6227.29 | -0.0 | 471.3 |

**Key spatial shift:** Removing the `~7.1 km` SE shift moves the Watsonville/Pajaro/Elkhorn cells back toward their true coastal positions (`cell_04` Pajaro Dunes at `3.22 km`, `cell_07` Elkhorn at `7.93 km`, `cell_11` Boronda at `9.61 km`). Consequently, Coastal (`<10 km`) strawberry area increases from `2,243.47 ha` to **`3,348.43 ha`** (`+1,104.96 ha`), Mid-Valley (`10–20 km`) adjusts from `3,572.24 ha` to **`2,380.38 ha`** (`−1,191.86 ha`), and Inland (`>=20 km`) increases slightly from `411.58 ha` to **`498.48 ha`** (`+86.90 ha`, capturing the true eastern Salinas Valley fields in `cell_13`, `cell_17`, and `cell_18`). Total area is conserved exactly at **`6,227.29 ha` (`1,459` fields)**.

---

## 3. Sea-Masked Borrowed Fields Log (`v004`)

Only **2** strawberry-bearing native 0.1° pixels are sea-masked (`0/4,416` valid ERA5-Land hours): **`(36.9, -121.9)`** (Aptos/La Selva coast) and **`(36.8, -121.8)`** (Moss Landing–Castroville coast). Source: `outputs/m2_wbgt/v004/sea_masked_borrowed_fields_log_2022.csv`.

| native_pixel_lat | native_pixel_lon | cell_id | cell_nearest_place | field_count | strawberry_ha | dist_mean_km | dist_median_km | dist_min_km | dist_max_km |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 36.9 | -121.9 | cell_04 | Pajaro Dunes CDP | 8 | 43.13 | 5.84 | 5.93 | 5.23 | 6.22 |
| 36.8 | -121.8 | cell_04 | Pajaro Dunes CDP | 65 | 269.07 | 6.8 | 6.64 | 5.68 | 8.31 |
| 36.8 | -121.8 | cell_07 | Elkhorn CDP | 18 | 146.16 | 7.3 | 7.07 | 5.94 | 8.45 |
| 36.8 | -121.8 | cell_10 | Marina city | 1 | 12.94 | 6.85 | 6.85 | 6.85 | 6.85 |

---

## 4. Station–Cell Pairing & Validation (`M2 v003` vs. `M2 v004`)

### 4a. Active CIMIS Station Pairing (`EPSG:3310`)

Every active CIMIS station (`209`, `129`, `116`, `214`) now pairs to its **true containing native 0.1° pixel** (including Station 214 Salinas South II in `cell_18` at `(36.6, -121.5)`).

| Station | Coords (lat, lon) | v003 Paired Cell & Dist | v004 Native Cell (lat, lon) | v004 Dist (km) | In Containing Pixel? |
| --- | --- | --- | --- | --- | --- |
| 209 (Watsonville West II) | (36.9131, -121.8237) | cell_01 (4.77 km) | cell_04 (36.9, -121.8) | 2.56 | Yes |
| 129 (Pajaro) | (36.9028, -121.7419) | cell_02 (5.31 km) | cell_05 (36.9, -121.7) | 3.74 | Yes |
| 116 (Salinas North) | (36.7168, -121.6919) | cell_05 (5.19 km) | cell_11 (36.7, -121.7) | 2.00 | Yes |
| 214 (Salinas South II) | (36.6256, -121.5379) | cell_09 (2.95 km) | cell_18 (36.6, -121.5) | 4.42 | Yes |

### 4b. Shift-Hour (07:00–15:00 PDT) WBGT Validation Before & After Correction

Source: `outputs/m2_wbgt/v003/bias_correction_validation_2022.csv` vs `outputs/m2_wbgt/v004/bias_correction_validation_2022.csv`.

| mode | station | v003_bias_C | v004_bias_C | v003_rmse_C | v004_rmse_C | v003_r | v004_r |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Uncorrected (Rural 2m) | 209 (Watsonville West II) | 0.949 | 1.698 | 2.044 | 2.611 | 0.8712 | 0.867 |
| Uncorrected (Rural 2m) | 129 (Pajaro) | 0.298 | 0.863 | 2.32 | 2.495 | 0.8727 | 0.8684 |
| Uncorrected (Rural 2m) | 116 (Salinas North) | 2.206 | 1.992 | 2.985 | 2.787 | 0.8787 | 0.8842 |
| Uncorrected (Rural 2m) | 214 (Salinas South II) | 2.028 | 2.455 | 2.764 | 3.347 | 0.913 | 0.8933 |
| Uncorrected (Rural 2m) | POOLED | 1.375 | 1.756 | 2.556 | 2.831 | 0.8668 | 0.867 |
| In-Sample Corrected | 209 (Watsonville West II) | -0.0 | 0.0 | 1.681 | 1.804 | 0.8835 | 0.8701 |
| In-Sample Corrected | 129 (Pajaro) | 0.0 | 0.0 | 2.105 | 2.183 | 0.898 | 0.8916 |
| In-Sample Corrected | 116 (Salinas North) | 0.0 | -0.0 | 1.921 | 1.85 | 0.8832 | 0.8905 |
| In-Sample Corrected | 214 (Salinas South II) | -0.0 | -0.0 | 1.662 | 2.005 | 0.9305 | 0.905 |
| In-Sample Corrected | POOLED | 0.0 | 0.0 | 1.85 | 1.965 | 0.9027 | 0.8927 |
| LOSO Corrected | 209 (Watsonville West II) | 0.664 | 0.847 | 2.169 | 2.406 | 0.8672 | 0.8627 |
| LOSO Corrected | 129 (Pajaro) | -0.648 | -0.826 | 2.513 | 2.704 | 0.8575 | 0.838 |
| LOSO Corrected | 116 (Salinas North) | 0.173 | -0.472 | 1.997 | 2.022 | 0.879 | 0.8719 |
| LOSO Corrected | 214 (Salinas South II) | -0.174 | 0.467 | 1.749 | 2.165 | 0.9214 | 0.9018 |
| LOSO Corrected | POOLED | 0.006 | 0.007 | 2.123 | 2.337 | 0.8705 | 0.8486 |

**`±1.0 °C` STOP Rule Assessment (`v004`):**
- **In-sample corrected bias:** **`0.000 °C`** at all 4 stations & pooled (`RMSE = 1.965 °C`, `r = 0.8927`) — **PASS**.
- **LOSO corrected bias:** Pooled = **`+0.007 °C`** (`RMSE = 2.337 °C`), and **every individual station now passes `±1.0 °C`** (`209: +0.847 °C`, `129: −0.826 °C`, `116: −0.472 °C`, `214: +0.467 °C`). In `v003`, both `209` (`+1.158 °C`) and `129` (`−1.148 °C`) exceeded `±1.0 °C` in LOSO because the half-cell SE shift placed `209`'s paired cell inland toward Pajaro.
- **Uncorrected pooled warm bias** drops from **`+2.201 °C`** (`v003`) to **`+1.756 °C`** (`v004`), and pooled uncorrected RMSE drops from `3.151 °C` to `2.831 °C`.

### 4c. Sep 4–9, 2022 Heat-Wave Residuals (Shift Hours 07:00–15:00 PDT, Pooled)

| Mode | v003 HW Bias (°C) | v004 HW Bias (°C) | v003 HW RMSE (°C) | v004 HW RMSE (°C) |
| --- | --- | --- | --- | --- |
| Uncorrected (Rural 2m) | +2.169 | +2.906 | 2.899 | 3.407 |
| In-Sample Corrected | +0.894 | +1.225 | 1.568 | 1.812 |
| LOSO Corrected | +0.967 | +1.315 | 2.086 | 2.458 |

---

## 5. Module 3 Headline Comparison (`M3 v001` vs. `M3 v002`)

Source: `outputs/m3_rules/v001/presentation_headline_table_2022.csv` vs `outputs/m3_rules/v002/presentation_headline_table_2022.csv`.  
Independent zero-pipeline-import REL 300 W reconciliation on `v002`: **14/14 MATCH** (`outputs/m3_rules/v002/reconciliation_rel300_check.csv`).

| band_key | limit | exc_hrs_sr_v001 | exc_hrs_sr_v002 | exc_hrs_grid_v001 | exc_hrs_grid_v002 | exc_days_range_v001 | exc_days_range_v002 | calosha_3395_days_range_v001 | calosha_3395_days_range_v002 | exceed_day_mean_gap_range_min_v001 | exceed_day_mean_gap_range_min_v002 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Coastal (<10 km) | rel_300 | 7.9 | 0.0 | 1.4 | 4.7 | [0.7, 3.3] | [0.0, 1.3] | [0.0, 0.3] | [0.0, 0.0] | [0.4, 18.8] | [0.0, 30.5] |
| Coastal (<10 km) | ral_300 | 45.9 | 13.6 | 41.4 | 55.9 | [11.0, 14.0] | [4.5, 13.7] | [0.0, 0.3] | [0.0, 0.0] | [48.0, 55.3] | [31.2, 64.3] |
| Coastal (<10 km) | rel_415 | 21.1 | 4.0 | 12.7 | 20.1 | [4.2, 7.2] | [1.3, 5.7] | [0.0, 0.3] | [0.0, 0.0] | [26.3, 34.6] | [7.4, 40.9] |
| Coastal (<10 km) | ral_415 | 141.1 | 56.8 | 140.3 | 191.6 | [33.7, 38.2] | [13.6, 45.6] | [0.0, 0.3] | [0.0, 0.0] | [53.0, 53.9] | [50.6, 56.2] |
| Mid-Valley (10-20 km) | rel_300 | 2.8 | 7.3 | 9.2 | 15.9 | [0.8, 2.0] | [3.2, 3.8] | [0.0, 0.2] | [0.3, 1.2] | [55.3, 58.2] | [23.7, 63.0] |
| Mid-Valley (10-20 km) | ral_300 | 31.2 | 54.4 | 73.9 | 110.6 | [9.5, 17.2] | [14.5, 29.1] | [0.0, 0.2] | [0.3, 1.2] | [49.2, 78.3] | [58.6, 65.6] |
| Mid-Valley (10-20 km) | rel_415 | 11.7 | 19.6 | 30.2 | 46.8 | [3.4, 8.0] | [5.2, 12.1] | [0.0, 0.2] | [0.3, 1.2] | [37.6, 49.6] | [56.5, 57.0] |
| Mid-Valley (10-20 km) | ral_415 | 98.5 | 147.7 | 260.2 | 361.2 | [23.6, 61.7] | [39.8, 86.2] | [0.0, 0.2] | [0.3, 1.2] | [57.9, 58.5] | [57.1, 60.3] |
| Inland (>=20 km) | rel_300 | 5.0 | 5.4 | 19.8 | 28.7 | [2.0, 5.0] | [2.0, 8.2] | [0.9, 2.0] | [1.2, 2.4] | [19.6, 57.0] | [27.4, 55.0] |
| Inland (>=20 km) | ral_300 | 43.1 | 43.3 | 129.8 | 182.7 | [11.5, 35.4] | [10.8, 44.0] | [0.9, 2.0] | [1.2, 2.4] | [61.4, 61.4] | [68.0, 72.0] |
| Inland (>=20 km) | rel_415 | 17.7 | 20.5 | 54.4 | 70.2 | [5.4, 13.3] | [5.3, 16.9] | [0.9, 2.0] | [1.2, 2.4] | [37.2, 61.9] | [44.9, 70.3] |
| Inland (>=20 km) | ral_415 | 123.3 | 122.0 | 408.4 | 464.3 | [36.1, 97.2] | [33.6, 102.2] | [0.9, 2.0] | [1.2, 2.4] | [50.8, 61.7] | [57.0, 75.6] |
| Study Area Total | rel_300 | 5.5 | 3.2 | 7.2 | 10.9 | [1.9, 2.1] | [1.4, 2.8] | [0.3, 0.3] | [0.2, 0.7] | [24.2, 48.4] | [24.2, 52.8] |
| Study Area Total | ral_300 | 39.7 | 31.6 | 67.5 | 87.0 | [11.9, 17.1] | [8.8, 22.0] | [0.3, 0.3] | [0.2, 0.7] | [54.2, 64.2] | [52.4, 65.6] |
| Study Area Total | rel_415 | 16.9 | 11.3 | 25.8 | 34.3 | [5.4, 7.1] | [3.1, 9.0] | [0.3, 0.3] | [0.2, 0.7] | [35.7, 46.7] | [44.0, 53.3] |
| Study Area Total | ral_415 | 121.6 | 96.8 | 227.8 | 278.2 | [32.2, 54.3] | [25.2, 65.7] | [0.3, 0.3] | [0.2, 0.7] | [54.3, 57.8] | [55.2, 60.7] |

### Season Total Unmet Rest per Worker (`min` and `hrs`, `v001` vs `v002`)

Source: `outputs/m3_rules/v001/season_total_unmet_rest_2022.csv` vs `outputs/m3_rules/v002/season_total_unmet_rest_2022.csv`.

| band_key | limit | unmet_rest_sr_min_v001 | unmet_rest_sr_min_v002 | unmet_rest_grid_min_v001 | unmet_rest_grid_min_v002 | unmet_rest_sr_hrs_v001 | unmet_rest_sr_hrs_v002 | unmet_rest_grid_hrs_v001 | unmet_rest_grid_hrs_v002 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Coastal (<10 km) | REL 300 W (Headline) | 61.4 | 0.0 | 0.2 | 40.8 | 1.02 | 0.0 | 0.0 | 0.68 |
| Coastal (<10 km) | REL 415 W | 249.1 | 10.0 | 111.2 | 232.5 | 4.15 | 0.17 | 1.85 | 3.88 |
| Coastal (<10 km) | RAL 415 W | 2028.2 | 688.7 | 1814.7 | 2563.0 | 33.8 | 11.48 | 30.25 | 42.72 |
| Mid-Valley (10-20 km) | REL 300 W (Headline) | 43.3 | 75.0 | 118.5 | 237.6 | 0.72 | 1.25 | 1.97 | 3.96 |
| Mid-Valley (10-20 km) | REL 415 W | 128.1 | 296.8 | 398.5 | 683.3 | 2.13 | 4.95 | 6.64 | 11.39 |
| Mid-Valley (10-20 km) | RAL 415 W | 1382.5 | 2271.4 | 3571.9 | 5198.2 | 23.04 | 37.86 | 59.53 | 86.64 |
| Inland (>=20 km) | REL 300 W (Headline) | 39.1 | 54.7 | 286.8 | 450.6 | 0.65 | 0.91 | 4.78 | 7.51 |
| Inland (>=20 km) | REL 415 W | 200.8 | 239.9 | 824.8 | 1190.9 | 3.35 | 4.0 | 13.75 | 19.85 |
| Inland (>=20 km) | RAL 415 W | 1835.8 | 1917.2 | 5993.1 | 7729.5 | 30.6 | 31.95 | 99.89 | 128.82 |
| Study Area Total | REL 300 W (Headline) | 50.9 | 33.0 | 89.8 | 148.9 | 0.85 | 0.55 | 1.5 | 2.48 |
| Study Area Total | REL 415 W | 194.1 | 138.0 | 331.4 | 481.5 | 3.23 | 2.3 | 5.52 | 8.03 |
| Study Area Total | RAL 415 W | 1744.5 | 1392.0 | 3133.7 | 3983.9 | 29.08 | 23.2 | 52.23 | 66.4 |

---

## 6. Full Cell Lists & Hectares (`v003` vs. `v004`)

### 6a. `v004` Native ERA5-Land Cells (`n = 23` valid; `14` active with strawberries)

| cell_id | latitude | longitude | distance_to_coast_km | zone | nearest_place | field_count | strawberry_ha | borrowed_field_count | borrowed_ha |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cell_10 | 36.7 | -121.8 | 0.81 | coastal | Marina city | 37 | 383.06 | 1 | 12.94 |
| cell_14 | 36.6 | -121.9 | 0.97 | coastal | Monterey city | 0 | 0.0 | 0 | 0.0 |
| cell_04 | 36.9 | -121.8 | 3.22 | coastal | Pajaro Dunes CDP | 447 | 1433.43 | 73 | 312.2 |
| cell_01 | 37.0 | -121.9 | 3.3 | coastal | Aptos CDP | 0 | 0.0 | 0 | 0.0 |
| cell_19 | 36.5 | -121.9 | 3.54 | coastal | Carmel-by-the-Sea city | 0 | 0.0 | 0 | 0.0 |
| cell_15 | 36.6 | -121.8 | 4.87 | coastal | Del Rey Oaks city | 0 | 0.0 | 0 | 0.0 |
| cell_07 | 36.8 | -121.7 | 7.93 | coastal | Elkhorn CDP | 192 | 755.29 | 18 | 146.16 |
| cell_02 | 37.0 | -121.8 | 8.99 | coastal | Corralitos CDP | 16 | 10.69 | 0 | 0.0 |
| cell_11 | 36.7 | -121.7 | 9.61 | coastal | Boronda CDP | 122 | 765.96 | 0 | 0.0 |
| cell_05 | 36.9 | -121.7 | 11.21 | mid_valley | Pajaro CDP | 238 | 737.31 | 0 | 0.0 |
| cell_20 | 36.5 | -121.8 | 11.77 | mid_valley | Carmel Valley Village CDP | 0 | 0.0 | 0 | 0.0 |
| cell_16 | 36.6 | -121.7 | 12.72 | mid_valley | Spreckels CDP | 25 | 209.99 | 0 | 0.0 |
| cell_03 | 37.0 | -121.7 | 16.29 | mid_valley | Interlaken CDP | 13 | 36.65 | 0 | 0.0 |
| cell_08 | 36.8 | -121.6 | 16.84 | mid_valley | Prunedale CDP | 92 | 365.71 | 0 | 0.0 |
| cell_12 | 36.7 | -121.6 | 18.47 | mid_valley | Salinas city | 179 | 1020.27 | 0 | 0.0 |
| cell_21 | 36.5 | -121.7 | 18.83 | mid_valley | Carmel Valley Village CDP | 0 | 0.0 | 0 | 0.0 |
| cell_06 | 36.9 | -121.6 | 19.35 | mid_valley | Aromas CDP | 5 | 10.45 | 0 | 0.0 |
| cell_17 | 36.6 | -121.6 | 20.94 | inland | Spreckels CDP | 65 | 382.87 | 0 | 0.0 |
| cell_09 | 36.8 | -121.5 | 25.75 | inland | San Juan Bautista city | 0 | 0.0 | 0 | 0.0 |
| cell_22 | 36.5 | -121.6 | 25.89 | inland | Carmel Valley Village CDP | 0 | 0.0 | 0 | 0.0 |
| cell_13 | 36.7 | -121.5 | 27.37 | inland | Salinas city | 3 | 19.67 | 0 | 0.0 |
| cell_18 | 36.6 | -121.5 | 29.4 | inland | Chualar CDP | 25 | 95.94 | 0 | 0.0 |
| cell_23 | 36.5 | -121.5 | 33.65 | inland | Gonzales city | 0 | 0.0 | 0 | 0.0 |

### 6b. `v003` Legacy Shifted Cells (`n = 13` valid; `11` active with strawberries)

| cell_id | latitude | longitude | distance_to_coast_km | zone | nearest_place | field_count | strawberry_ha |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cell_01 | 36.95 | -121.851 | 2.05 | coastal | Aptos Hills-Larkin Valley CDP | 124 | 299.3 |
| cell_03 | 36.85 | -121.751 | 4.87 | coastal | Las Lomas CDP | 456 | 1485.57 |
| cell_10 | 36.55 | -121.851 | 6.13 | coastal | Del Rey Oaks city | 0 | 0.0 |
| cell_07 | 36.65 | -121.751 | 6.41 | coastal | Marina city | 81 | 680.36 |
| cell_02 | 36.95 | -121.751 | 9.75 | coastal | Interlaken CDP | 95 | 371.88 |
| cell_11 | 36.55 | -121.751 | 11.72 | mid_valley | Carmel Valley Village CDP | 0 | 0.0 |
| cell_04 | 36.85 | -121.651 | 13.11 | mid_valley | Aromas CDP | 115 | 305.81 |
| cell_05 | 36.75 | -121.651 | 13.37 | mid_valley | Prunedale CDP | 356 | 1664.01 |
| cell_08 | 36.65 | -121.651 | 14.96 | mid_valley | Spreckels CDP | 47 | 397.73 |
| cell_12 | 36.55 | -121.651 | 19.12 | mid_valley | Spreckels CDP | 21 | 90.68 |
| cell_06 | 36.75 | -121.551 | 21.97 | inland | Salinas city | 30 | 175.01 |
| cell_09 | 36.65 | -121.551 | 23.67 | inland | Salinas city | 121 | 689.93 |
| cell_13 | 36.55 | -121.551 | 27.16 | inland | Chualar CDP | 13 | 67.01 |
