# Native ERA5-Land Grid Fix: Reconciled Before (`M2 v003 / M3 v001`) vs. After (`M2 v004 / M3 v002`)

**Reconciled:** 2026-12-06 (Phase D) | **Season:** May 1 – October 31, 2022 (`4,416` hours) | **Fields:** CA DWR/Land IQ 2022 Final `MAIN_CROP == 'T20'` (`1,459` fields, `6,227.29 ha`)  
**Frozen baseline (untouched, Phase A parity-verified):** `outputs/m2_wbgt/v003/` & `outputs/m3_rules/v001/` (git tag `presentation-2026-12-04`)  
**Native-grid release (native-centre cell IDs `Nlat_Wlon`):** `outputs/m2_wbgt/v004/` & `outputs/m3_rules/v002/`  
**Metric definitions:** Identical for before and after per `outputs/m3_rules/v001/metric_dictionary.csv`; all parameters and `<10 / 10–20 / >=20 km` distance-band thresholds unchanged.

> [!NOTE]
> **Phase D Reconciliation Note (Why Earlier Phase C Prose/Chat Numbers Differed):**  
> In the initial Phase C draft of this document (`3a6b9e3`), the programmatic CSV tables correctly read the frozen `v003`/`v001` files, **but three hand-typed prose sentences below those tables (and the Phase C chat summary and `CHANGELOG.md`) contradicted the tables above them** by citing uncited values from memory (wrongly quoting Coastal `v003` ha as `2,243.47`, `v003` uncorrected bias as `+2.201 °C`, `v003` LOSO stations `209`/`129` as `> ±1.0 °C`, and `v001` REL 300 W exc hrs as `[6.4, 15.8]`). Every single number in this reconciled report—both tables and prose—is now interpolated programmatically from the frozen Phase A parity-checked CSVs and Parquets listed in Section 1.

---

## 1. Source File & Column Provenance Map

| Section / Metric | Before Source (File :: Column) | After Source (File :: Column) |
| --- | --- | --- |
| v003 Band & Cell Hectares | outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv :: zone, strawberry_ha, field_count | outputs/m2_wbgt/v004/strawberry_ha_per_native_cell_2022.csv :: zone, strawberry_ha, borrowed_ha, field_count |
| Sea-Masked Borrowed Fields | N/A (nearest-cell assignment in v003 did not flag sea-masked pixels) | outputs/m2_wbgt/v004/sea_masked_borrowed_fields_log_2022.csv :: native_pixel_id, cell_id, field_count, strawberry_ha, dist_*_km |
| Station–Cell Pairing | outputs/m2_wbgt/v002/cimis_station_metadata_2022.csv :: paired_cell_id, dist_to_cell_km | outputs/m2_wbgt/v004/cimis_station_metadata_native_2022.csv :: paired_cell_id, paired_in_containing_pixel, dist_to_cell_km |
| WBGT Bias, RMSE, r (Uncorr / In-Sample / LOSO) | outputs/m2_wbgt/v003/bias_correction_validation_2022.csv :: mode, station_id, wbgt_bias_C, wbgt_rmse_C, wbgt_r | outputs/m2_wbgt/v004/bias_correction_validation_2022.csv :: mode, station_id, wbgt_bias_C, wbgt_rmse_C, wbgt_r |
| Sep 4–9 Heat-Wave Residuals | outputs/m2_wbgt/v003/heatwave_sep4_9_residuals_2022.csv :: window, mode, wbgt_bias_C, wbgt_rmse_C, temp_bias_C | outputs/m2_wbgt/v004/heatwave_sep4_9_residuals_2022.csv :: window, mode, wbgt_bias_C, wbgt_rmse_C, temp_bias_C |
| §3395 Shift Cell-Hours (T2m >= 35.0 °C) | outputs/m2_wbgt/v003/weather_wbgt_2022.parquet :: temperature_2m_corrected_degC, temperature_2m_degC | outputs/m2_wbgt/v004/weather_wbgt_2022.parquet :: temperature_2m_corrected_degC, temperature_2m_degC |
| M3 Headline Exceedance & Gap Metrics | outputs/m3_rules/v001/presentation_headline_table_2022.csv & band_summary_m3_2022.csv (defs in metric_dictionary.csv) | outputs/m3_rules/v002/presentation_headline_table_2022.csv & band_summary_m3_2022.csv (identical defs) |
| Season Total Unmet Rest (min & hrs) | outputs/m3_rules/v001/season_total_unmet_rest_2022.csv :: unmet_rest_sr_min, unmet_rest_grid_min, unmet_rest_*_hrs | outputs/m3_rules/v002/season_total_unmet_rest_2022.csv :: unmet_rest_sr_min, unmet_rest_grid_min, unmet_rest_*_hrs |
| Pixel Land Fraction | N/A | 1 - area(pixel ∩ ESA WorldCover v200 open ocean) / area(pixel) in EPSG:3310 |

---

## 2. Root Cause Fixed in `v004`

Two extraction bugs in the frozen `v001`–`v003` prototype (`archive/prototype_src/m2_wbgt/preview_pipeline.py`) shifted grid cells and omitted valid border pixels:

1. **Half-cell resampling shift (`preview_pipeline.py:120`):** Calling `ImageCollection.getRegion(cells_geom, 11132)` without the dataset's native affine transform silently reported the 13 extracted cells offset by **`−0.05°` south and `+0.05°` east** (`~7.1 km` SE) relative to their true native pixel centres (`crsTransform = [0.1, 0, -180.05, 0, -0.1, 90.05]`, `EPSG:4326`). Bit-for-bit timeseries matching (`max|ΔT2m| = 0.000e+00 K` across all `4,416` hours) confirms that each `v003` cell `C01`–`C13` held the exact hourly values of the native pixel `0.05°` north and `0.05°` west of its reported coordinate (Table 4).
2. **Incomplete cell-selection rule (`preview_pipeline.py:53`):** `sample_img.clip(study_geom).sample(region=study_geom, scale=11132)` dropped **10 valid native pixels** intersecting `study_geom` whose centres fell in adjacent counties or east of `-121.50°` (including Station `214`'s containing pixel `N36.6_W121.5`, plus `N36.9_W121.6` Aromas and `N36.7_W121.5` east Salinas).

![v003 vs v004 grid overlay](../figures/v003_vs_v004_grid_overlay.png)

---

## 3. Hectares by Distance Band (`<10 / 10–20 / >=20 km` Unchanged)

- **Before (`v003`):** `outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv :: zone, strawberry_ha`
- **After (`v004`):** `outputs/m2_wbgt/v004/strawberry_ha_per_native_cell_2022.csv :: zone, strawberry_ha, borrowed_ha`

| Band | v003 Valid / Active | v003 ha (m1_fields/v005) | v004 Valid / Active | v004 ha (m2_wbgt/v004) | Delta ha (v004 - v003) | v004 Borrowed ha |
| --- | --- | --- | --- | --- | --- | --- |
| Coastal (<10 km) | 5 / 4 | 2,837.11 | 9 / 5 | 3,348.43 | +511.32 | 471.30 |
| Mid-Valley (10-20 km) | 5 / 4 | 2,458.23 | 8 / 6 | 2,380.38 | -77.85 | 0.00 |
| Inland (>=20 km) | 3 / 3 | 931.95 | 6 / 3 | 498.48 | -433.47 | 0.00 |
| Study Area Total | 13 / 11 | 6,227.29 | 23 / 14 | 6,227.29 | +0.00 | 471.30 |

**Programmatic summary:** Removing the `~7.1 km` SE shift increases Coastal (`<10 km`) strawberry area from **`2,837.11 ha`** to **`3,348.43 ha`** (`+511.32 ha`), adjusts Mid-Valley (`10–20 km`) from **`2,458.23 ha`** to **`2,380.38 ha`** (`-77.85 ha`), and reduces Inland (`>=20 km`) from **`931.95 ha`** to **`498.48 ha`** (`-433.47 ha`). Total strawberry area is conserved at **`6,227.29 ha`** (`1,459` fields: `1,367` direct containing-pixel fields = `5,755.98 ha`; `92` sea-masked-borrowed fields = `471.31 ha`).

### Sea-Masked Borrowed Fields Log (`outputs/m2_wbgt/v004/sea_masked_borrowed_fields_log_2022.csv`)

| native_pixel_id | native_pixel_lat | native_pixel_lon | cell_id | cell_nearest_place | field_count | strawberry_ha | dist_mean_km | dist_median_km | dist_min_km | dist_max_km |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N36.9_W121.9 | 36.9 | -121.9 | N36.9_W121.8 | Pajaro Dunes CDP | 8 | 43.13 | 5.84 | 5.93 | 5.23 | 6.22 |
| N36.8_W121.8 | 36.8 | -121.8 | N36.9_W121.8 | Pajaro Dunes CDP | 65 | 269.07 | 6.8 | 6.64 | 5.68 | 8.31 |
| N36.8_W121.8 | 36.8 | -121.8 | N36.8_W121.7 | Elkhorn CDP | 18 | 146.16 | 7.3 | 7.07 | 5.94 | 8.45 |
| N36.8_W121.8 | 36.8 | -121.8 | N36.7_W121.8 | Marina city | 1 | 12.94 | 6.85 | 6.85 | 6.85 | 6.85 |

---

## 4. Complete Native `v004` Cell Table (`n = 23` Valid Pixels; Crosswalk to `v003` C-IDs)

Every `v004` cell is named by its exact native 0.1° pixel centre (`Nlat_Wlon`). The final column identifies which `v003` `C-ID` (if any) held the exact same underlying ERA5-Land pixel timeseries (verified offline by `max|ΔT2m| = 0.000e+00 K` across all `4,416` hours between `outputs/m2_wbgt/v003/weather_wbgt_2022.parquet` and `outputs/m2_wbgt/v004/weather_wbgt_2022.parquet`).

| Native Cell ID | Centre (lat, lon) | Land Frac | Dist to Coast (km) | Band | Strawberry ha | Borrowed ha | Nearest CIMIS Station | v003 C-ID (Same Native Pixel) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N37.0_W121.9 | (37.0, -121.9) | 0.869 | 3.30 | Coastal (<10 km) | 0.00 | 0.00 | 209 (Watsonville West II, 11.8 km) | C01 |
| N37.0_W121.8 | (37.0, -121.8) | 1.000 | 8.99 | Coastal (<10 km) | 10.69 | 0.00 | 209 (Watsonville West II, 9.9 km) | C02 |
| N37.0_W121.7 | (37.0, -121.7) | 1.000 | 16.29 | Mid-Valley (10-20 km) | 36.65 | 0.00 | 129 (Pajaro, 11.4 km) | None (dropped in v003) |
| N36.9_W121.8 | (36.9, -121.8) | 0.874 | 3.22 | Coastal (<10 km) | 1433.43 | 312.20 | 209 (Watsonville West II, 2.6 km) | C03 |
| N36.9_W121.7 | (36.9, -121.7) | 1.000 | 11.21 | Mid-Valley (10-20 km) | 737.31 | 0.00 | 129 (Pajaro, 3.7 km) | C04 |
| N36.9_W121.6 | (36.9, -121.6) | 1.000 | 19.35 | Mid-Valley (10-20 km) | 10.45 | 0.00 | 129 (Pajaro, 12.6 km) | None (dropped in v003) |
| N36.8_W121.7 | (36.8, -121.7) | 1.000 | 7.93 | Coastal (<10 km) | 755.29 | 146.16 | 116 (Salinas North, 9.3 km) | C05 |
| N36.8_W121.6 | (36.8, -121.6) | 1.000 | 16.84 | Mid-Valley (10-20 km) | 365.71 | 0.00 | 116 (Salinas North, 12.3 km) | C06 |
| N36.8_W121.5 | (36.8, -121.5) | 1.000 | 25.75 | Inland (>=20 km) | 0.00 | 0.00 | 116 (Salinas North, 19.4 km) | None (dropped in v003) |
| N36.7_W121.8 | (36.7, -121.8) | 0.620 | 0.81 | Coastal (<10 km) | 383.06 | 12.94 | 116 (Salinas North, 9.8 km) | C07 |
| N36.7_W121.7 | (36.7, -121.7) | 1.000 | 9.61 | Coastal (<10 km) | 765.96 | 0.00 | 116 (Salinas North, 2.0 km) | C08 |
| N36.7_W121.6 | (36.7, -121.6) | 1.000 | 18.47 | Mid-Valley (10-20 km) | 1020.27 | 0.00 | 116 (Salinas North, 8.4 km) | C09 |
| N36.7_W121.5 | (36.7, -121.5) | 1.000 | 27.37 | Inland (>=20 km) | 19.67 | 0.00 | 214 (Salinas South II, 8.9 km) | None (dropped in v003) |
| N36.6_W121.9 | (36.6, -121.9) | 0.647 | 0.97 | Coastal (<10 km) | 0.00 | 0.00 | 116 (Salinas North, 22.7 km) | C10 |
| N36.6_W121.8 | (36.6, -121.8) | 0.965 | 4.87 | Coastal (<10 km) | 0.00 | 0.00 | 116 (Salinas North, 16.2 km) | C11 |
| N36.6_W121.7 | (36.6, -121.7) | 1.000 | 12.72 | Mid-Valley (10-20 km) | 209.99 | 0.00 | 116 (Salinas North, 13.0 km) | C12 |
| N36.6_W121.6 | (36.6, -121.6) | 1.000 | 20.94 | Inland (>=20 km) | 382.87 | 0.00 | 214 (Salinas South II, 6.2 km) | C13 |
| N36.6_W121.5 | (36.6, -121.5) | 1.000 | 29.40 | Inland (>=20 km) | 95.94 | 0.00 | 214 (Salinas South II, 4.4 km) | None (dropped in v003) |
| N36.5_W121.9 | (36.5, -121.9) | 0.862 | 3.54 | Coastal (<10 km) | 0.00 | 0.00 | 116 (Salinas North, 30.4 km) | None (dropped in v003) |
| N36.5_W121.8 | (36.5, -121.8) | 1.000 | 11.77 | Mid-Valley (10-20 km) | 0.00 | 0.00 | 116 (Salinas North, 26.0 km) | None (dropped in v003) |
| N36.5_W121.7 | (36.5, -121.7) | 1.000 | 18.83 | Mid-Valley (10-20 km) | 0.00 | 0.00 | 214 (Salinas South II, 20.1 km) | None (dropped in v003) |
| N36.5_W121.6 | (36.5, -121.6) | 1.000 | 25.89 | Inland (>=20 km) | 0.00 | 0.00 | 214 (Salinas South II, 15.0 km) | None (dropped in v003) |
| N36.5_W121.5 | (36.5, -121.5) | 1.000 | 33.65 | Inland (>=20 km) | 0.00 | 0.00 | 214 (Salinas South II, 14.4 km) | None (dropped in v003) |

---

## 5. Station–Cell Pairing, STOP Rule & Validation (`M2 v003` vs. `M2 v004`)

### 5a. Active CIMIS Station Pairing (`EPSG:3310`)

Sources: `outputs/m2_wbgt/v002/cimis_station_metadata_2022.csv :: paired_cell_id, dist_to_cell_km` vs `outputs/m2_wbgt/v004/cimis_station_metadata_native_2022.csv :: paired_cell_id, dist_to_cell_km, paired_in_containing_pixel`.

| Station | Coords (lat, lon) | v003 Paired C-ID (Actual Native Pixel) | v004 Native Cell | Containing Pixel? |
| --- | --- | --- | --- | --- |
| 209 (Watsonville West II) | (36.9131, -121.8237) | C01 (N37.0_W121.9; 4.77 km) | N36.9_W121.8 (2.56 km) | Yes |
| 129 (Pajaro) | (36.9028, -121.7419) | C02 (N37.0_W121.8; 5.31 km) | N36.9_W121.7 (3.74 km) | Yes |
| 116 (Salinas North) | (36.7168, -121.6919) | C05 (N36.8_W121.7; 5.19 km) | N36.7_W121.7 (2.00 km) | Yes |
| 214 (Salinas South II) | (36.6256, -121.5379) | C09 (N36.7_W121.6; 2.95 km) | N36.6_W121.5 (4.42 km) | Yes |

### 5b. Shift-Hour (06:00–15:00 PDT; 9 hourly periods, hour-ending 07:00–15:00) WBGT Validation (`v003` vs. `v004`)

Sources: `outputs/m2_wbgt/v003/bias_correction_validation_2022.csv` vs `outputs/m2_wbgt/v004/bias_correction_validation_2022.csv` (`:: mode, station_id, n_wbgt, wbgt_bias_C, wbgt_rmse_C, wbgt_r`).

| Mode | Station | n | v003 Bias (°C) | v004 Bias (°C) | v003 RMSE (°C) | v004 RMSE (°C) | v003 r | v004 r |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Uncorrected (Rural 2 m) | 209 (Watsonville West II) | 1640 | +0.949 | +1.698 | 2.044 | 2.611 | 0.8712 | 0.8670 |
| Uncorrected (Rural 2 m) | 129 (Pajaro) | 1618 | +0.298 | +0.863 | 2.320 | 2.495 | 0.8727 | 0.8684 |
| Uncorrected (Rural 2 m) | 116 (Salinas North) | 1642 | +2.206 | +1.992 | 2.985 | 2.787 | 0.8787 | 0.8842 |
| Uncorrected (Rural 2 m) | 214 (Salinas South II) | 1652 | +2.028 | +2.455 | 2.764 | 3.347 | 0.9130 | 0.8933 |
| Uncorrected (Rural 2 m) | POOLED | 6552 | +1.375 | +1.756 | 2.556 | 2.831 | 0.8668 | 0.8670 |
| In-Sample Corrected (0 by construction) | 209 (Watsonville West II) | 1640 | -0.000 | +0.000 | 1.681 | 1.804 | 0.8835 | 0.8701 |
| In-Sample Corrected (0 by construction) | 129 (Pajaro) | 1618 | +0.000 | +0.000 | 2.105 | 2.183 | 0.8980 | 0.8916 |
| In-Sample Corrected (0 by construction) | 116 (Salinas North) | 1642 | +0.000 | -0.000 | 1.921 | 1.850 | 0.8832 | 0.8905 |
| In-Sample Corrected (0 by construction) | 214 (Salinas South II) | 1652 | -0.000 | -0.000 | 1.662 | 2.005 | 0.9305 | 0.9050 |
| In-Sample Corrected (0 by construction) | POOLED | 6552 | +0.000 | +0.000 | 1.850 | 1.965 | 0.9027 | 0.8927 |
| LOSO Corrected (Transfer Test) | 209 (Watsonville West II) | 1640 | +0.664 | +0.847 | 2.169 | 2.406 | 0.8672 | 0.8627 |
| LOSO Corrected (Transfer Test) | 129 (Pajaro) | 1618 | -0.648 | -0.826 | 2.513 | 2.704 | 0.8575 | 0.8380 |
| LOSO Corrected (Transfer Test) | 116 (Salinas North) | 1642 | +0.173 | -0.472 | 1.997 | 2.022 | 0.8790 | 0.8719 |
| LOSO Corrected (Transfer Test) | 214 (Salinas South II) | 1652 | -0.174 | +0.467 | 1.749 | 2.165 | 0.9214 | 0.9018 |
| LOSO Corrected (Transfer Test) | POOLED | 6552 | +0.006 | +0.007 | 2.123 | 2.337 | 0.8705 | 0.8486 |

**Reframed `±1.0 °C` STOP Rule & Spatial Transfer Assessment:**
1. **Uncorrected Pooled Shift-Hour Bias (STOP Rule Criterion):** The `±1.0 °C` STOP rule tests whether **uncorrected** ERA5-Land WBGT can be used without bias correction.
   - Frozen `v003`: pooled uncorrected shift-hour bias = **`+1.375 °C`** (`RMSE = 2.556 °C`, `r = 0.8668`) → **trips `±1.0 °C`**, so month × hour linear-scaling correction is applied.
   - Native `v004`: pooled uncorrected shift-hour bias = **`+1.756 °C`** (`RMSE = 2.831 °C`, `r = 0.8670`) → **still trips `±1.0 °C`**, so month × hour correction remains required and is applied identically.
   - *Why uncorrected bias changed from `+1.375 °C` to `+1.756 °C`:* All **4** active stations changed native pixel when the half-cell shift was removed (`209: N37.0_W121.9 → N36.9_W121.8`, `+0.949 → +1.698 °C`; `129: N37.0_W121.8 → N36.9_W121.7`, `+0.298 → +0.863 °C`; `116: N36.8_W121.7 → N36.7_W121.7`, `+2.206 → +1.992 °C`; `214: N36.7_W121.6 → N36.6_W121.5`, `+2.028 → +2.455 °C`). Because `v003` paired `209`, `129`, and `214` to cooler pixels north/west (more than offsetting `116`'s `-0.214 °C` drop), pairing every station to its true containing native pixel reveals the true local warm bias.
2. **In-Sample Corrected Bias (`0.000 °C` by Construction):** Subtracting each station's own month × local-hour mean residual sets in-sample mean bias to **`0.000 °C`** mathematically in both `v003` (`RMSE = 1.850 °C`, `r = 0.9027`) and `v004` (`RMSE = 1.965 °C`, `r = 0.8927`).
3. **Out-of-Sample Spatial Transfer Test (LOSO — Nearest Other Station):**
   - `v003` per-station LOSO bias: `209 +0.664 °C`, `129 -0.648 °C`, `116 +0.173 °C`, `214 -0.174 °C`; pooled **`+0.006 °C`** (`RMSE = 2.123 °C`). All 4 stations were already within `±1.0 °C` in `v003`.
   - `v004` per-station LOSO bias: `209 +0.847 °C`, `129 -0.826 °C`, `116 -0.472 °C`, `214 +0.467 °C`; pooled **`+0.007 °C`** (`RMSE = 2.337 °C`). All 4 stations remain within `±1.0 °C` under spatial transfer.

---

## 6. Sep 4–9, 2022 Heat-Wave Residuals & Cal/OSHA §3395 Cell-Hours (`v003` vs. `v004`)

### 6a. Sep 4–9 Heat-Wave Pooled Residuals

Sources: `outputs/m2_wbgt/v003/heatwave_sep4_9_residuals_2022.csv` vs `outputs/m2_wbgt/v004/heatwave_sep4_9_residuals_2022.csv` (`:: window, mode, n, wbgt_bias_C, wbgt_rmse_C, temp_bias_C`, `station_id == 0`).

| Window | Mode | n | v003 WBGT Bias (°C) | v004 WBGT Bias (°C) | v003 WBGT RMSE (°C) | v004 WBGT RMSE (°C) | v003 T2m Bias (°C) | v004 T2m Bias (°C) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sep 4–9 Shift (06:00–15:00 PDT, hr-ending 07–15) | Uncorrected (Rural 2 m) | 200 | +2.169 | +2.906 | 2.899 | 3.407 | +2.858 | +3.878 |
| Sep 4–9 Shift (06:00–15:00 PDT, hr-ending 07–15) | In-Sample Corrected (0 by construction) | 200 | +0.894 | +1.225 | 1.568 | 1.812 | +1.520 | +1.936 |
| Sep 4–9 Shift (06:00–15:00 PDT, hr-ending 07–15) | LOSO Corrected (Transfer Test) | 200 | +0.967 | +1.315 | 2.086 | 2.458 | +1.649 | +2.083 |
| Sep 4–9 Daylight | Uncorrected (Rural 2 m) | 272 | +2.202 | +2.985 | 2.886 | 3.462 | +2.597 | +3.662 |
| Sep 4–9 Daylight | In-Sample Corrected (0 by construction) | 272 | +1.074 | +1.410 | 1.728 | 2.001 | +1.579 | +2.005 |
| Sep 4–9 Daylight | LOSO Corrected (Transfer Test) | 272 | +1.126 | +1.474 | 2.090 | 2.441 | +1.677 | +2.114 |

### 6b. Cal/OSHA §3395 Trigger Cell-Hours (`T2m >= 35.0 °C`, Shift `06:00–15:00 PDT`; 9 hourly periods, hour-ending `07:00–15:00`)

Sources: `outputs/m2_wbgt/v003/weather_wbgt_2022.parquet` vs `outputs/m2_wbgt/v004/weather_wbgt_2022.parquet` (`:: temperature_2m_corrected_degC, temperature_2m_degC`).

| Scope | v003 SR cell-hrs (T2m_corr >= 35 °C) | v004 SR cell-hrs (T2m_corr >= 35 °C) | v003 Grid cell-hrs (T2m >= 35 °C) | v004 Grid cell-hrs (T2m >= 35 °C) | Total shift cell-hrs (v003 / v004) |
| --- | --- | --- | --- | --- | --- |
| Active strawberry cells (v003: 11 cells / v004: 14 cells) | 12 | 22 | 18 | 51 | 18,216 / 23,184 |
| All valid ERA5-Land cells (v003: 13 cells / v004: 23 cells) | 12 | 35 | 18 | 96 | 21,528 / 38,088 |

---

## 7. Module 3 Headline Comparison (`M3 v001` vs. `M3 v002`)

Sources: `outputs/m3_rules/v001/presentation_headline_table_2022.csv` (`v001`, 11 active cells) vs `outputs/m3_rules/v002/presentation_headline_table_2022.csv` (`v002`, 14 active cells).  
Identical metric definitions per `outputs/m3_rules/v001/metric_dictionary.csv`. Independent zero-pipeline-import REL 300 W reconciliation on `v002`: **14/14 MATCH** (`outputs/m3_rules/v002/reconciliation_rel300_check.csv`).

| Band | limit | exc_hrs_sr_v001 | exc_hrs_sr_v002 | exc_hrs_grid_v001 | exc_hrs_grid_v002 | exc_hrs_range_v001 | exc_hrs_range_v002 | exc_days_range_v001 | exc_days_range_v002 | calosha_3395_days_range_v001 | calosha_3395_days_range_v002 | exceed_day_mean_gap_range_min_v001 | exceed_day_mean_gap_range_min_v002 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Coastal (<10 km) | rel_300 | 7.9 | 0.0 | 1.4 | 4.7 | [1.4, 7.9] | [0.0, 4.7] | [0.7, 3.3] | [0.0, 1.3] | [0.0, 0.3] | [0.0, 0.0] | [0.4, 18.8] | [0.0, 30.5] |
| Coastal (<10 km) | ral_300 | 45.9 | 13.6 | 41.4 | 55.9 | [41.4, 45.9] | [13.6, 55.9] | [11.0, 14.0] | [4.5, 13.7] | [0.0, 0.3] | [0.0, 0.0] | [48.0, 55.3] | [31.2, 64.3] |
| Coastal (<10 km) | rel_415 | 21.1 | 4.0 | 12.7 | 20.1 | [12.7, 21.1] | [4.0, 20.1] | [4.2, 7.2] | [1.3, 5.7] | [0.0, 0.3] | [0.0, 0.0] | [26.3, 34.6] | [7.4, 40.9] |
| Coastal (<10 km) | ral_415 | 141.1 | 56.8 | 140.3 | 191.6 | [140.3, 141.1] | [56.8, 191.6] | [33.7, 38.2] | [13.6, 45.6] | [0.0, 0.3] | [0.0, 0.0] | [53.0, 53.9] | [50.6, 56.2] |
| Mid-Valley (10-20 km) | rel_300 | 2.8 | 7.3 | 9.2 | 15.9 | [2.8, 9.2] | [7.3, 15.9] | [0.8, 2.0] | [3.2, 3.8] | [0.0, 0.2] | [0.3, 1.2] | [55.3, 58.2] | [23.7, 63.0] |
| Mid-Valley (10-20 km) | ral_300 | 31.2 | 54.4 | 73.9 | 110.6 | [31.2, 73.9] | [54.4, 110.6] | [9.5, 17.2] | [14.5, 29.1] | [0.0, 0.2] | [0.3, 1.2] | [49.2, 78.3] | [58.6, 65.6] |
| Mid-Valley (10-20 km) | rel_415 | 11.7 | 19.6 | 30.2 | 46.8 | [11.7, 30.2] | [19.6, 46.8] | [3.4, 8.0] | [5.2, 12.1] | [0.0, 0.2] | [0.3, 1.2] | [37.6, 49.6] | [56.5, 57.0] |
| Mid-Valley (10-20 km) | ral_415 | 98.5 | 147.7 | 260.2 | 361.2 | [98.5, 260.2] | [147.7, 361.2] | [23.6, 61.7] | [39.8, 86.2] | [0.0, 0.2] | [0.3, 1.2] | [57.9, 58.5] | [57.1, 60.3] |
| Inland (>=20 km) | rel_300 | 5.0 | 5.4 | 19.8 | 28.7 | [5.0, 19.8] | [5.4, 28.7] | [2.0, 5.0] | [2.0, 8.2] | [0.9, 2.0] | [1.2, 2.4] | [19.6, 57.0] | [27.4, 55.0] |
| Inland (>=20 km) | ral_300 | 43.1 | 43.3 | 129.8 | 182.7 | [43.1, 129.8] | [43.3, 182.7] | [11.5, 35.4] | [10.8, 44.0] | [0.9, 2.0] | [1.2, 2.4] | [61.4, 61.4] | [68.0, 72.0] |
| Inland (>=20 km) | rel_415 | 17.7 | 20.5 | 54.4 | 70.2 | [17.7, 54.4] | [20.5, 70.2] | [5.4, 13.3] | [5.3, 16.9] | [0.9, 2.0] | [1.2, 2.4] | [37.2, 61.9] | [44.9, 70.3] |
| Inland (>=20 km) | ral_415 | 123.3 | 122.0 | 408.4 | 464.3 | [123.3, 408.4] | [122.0, 464.3] | [36.1, 97.2] | [33.6, 102.2] | [0.9, 2.0] | [1.2, 2.4] | [50.8, 61.7] | [57.0, 75.6] |
| Study Area Total | rel_300 | 5.5 | 3.2 | 7.2 | 10.9 | [5.5, 7.2] | [3.2, 10.9] | [1.9, 2.1] | [1.4, 2.8] | [0.3, 0.3] | [0.2, 0.7] | [24.2, 48.4] | [24.2, 52.8] |
| Study Area Total | ral_300 | 39.7 | 31.6 | 67.5 | 87.0 | [39.7, 67.5] | [31.6, 87.0] | [11.9, 17.1] | [8.8, 22.0] | [0.3, 0.3] | [0.2, 0.7] | [54.2, 64.2] | [52.4, 65.6] |
| Study Area Total | rel_415 | 16.9 | 11.3 | 25.8 | 34.3 | [16.9, 25.8] | [11.3, 34.3] | [5.4, 7.1] | [3.1, 9.0] | [0.3, 0.3] | [0.2, 0.7] | [35.7, 46.7] | [44.0, 53.3] |
| Study Area Total | ral_415 | 121.6 | 96.8 | 227.8 | 278.2 | [121.6, 227.8] | [96.8, 278.2] | [32.2, 54.3] | [25.2, 65.7] | [0.3, 0.3] | [0.2, 0.7] | [54.3, 57.8] | [55.2, 60.7] |

**Study Area Total highlights (`6,227.29 ha`):**
- **REL 300 W (Headline, `28.2 °C`):** `v001` = **`[5.5, 7.2]`** exc hrs (`SR 5.5`, `Grid 7.2`) → `v002` = **`[3.2, 10.9]`** exc hrs (`SR 3.2`, `Grid 10.9`).
- **REL 415 W (Heavy, `26.6 °C`):** `v001` = **`[16.9, 25.8]`** exc hrs (`SR 16.9`, `Grid 25.8`) → `v002` = **`[11.3, 34.3]`** exc hrs (`SR 11.3`, `Grid 34.3`).

### Season Total Unmet Rest per Worker (`min` and `hrs`, `v001` vs. `v002`)

Sources: `outputs/m3_rules/v001/season_total_unmet_rest_2022.csv` vs `outputs/m3_rules/v002/season_total_unmet_rest_2022.csv` (`:: unmet_rest_sr_min, unmet_rest_grid_min, unmet_rest_sr_hrs, unmet_rest_grid_hrs`).

| Band | limit | unmet_rest_sr_min_v001 | unmet_rest_sr_min_v002 | unmet_rest_grid_min_v001 | unmet_rest_grid_min_v002 | unmet_rest_sr_hrs_v001 | unmet_rest_sr_hrs_v002 | unmet_rest_grid_hrs_v001 | unmet_rest_grid_hrs_v002 |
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
