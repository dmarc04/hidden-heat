# Hidden Heat WBGT Engine (`src/hiddenheat/wbgt/`)

Technical reference for how Hidden Heat computes outdoor sun-exposed Wet-Bulb Globe Temperature (WBGT) for both **(A) native `ECMWF/ERA5_LAND/HOURLY` grid cells** and **(B) CIMIS agricultural weather stations**. Distilled from the line-by-line forensic audit in [WBGT_PROVENANCE.md](WBGT_PROVENANCE.md) and updated for the restructured `src/hiddenheat/` package (`v0.2.0` / `M2 v004`).

---

## 1. Architecture & Solver Contract

Hidden Heat **does not re-implement the Liljegren et al. (2008) heat-balance equations** from scratch. Instead, [src/hiddenheat/wbgt/engine.py](../src/hiddenheat/wbgt/engine.py) wraps **`thermofeel.liljegren.wbgt`** (pinned strictly to **`thermofeel==2.2.0`**, Brimicombe et al., 2022):

```python
thermofeel.liljegren.wbgt(
    t2_k,      # 2 m air temperature [K]
    rh,        # 2 m relative humidity [%, clipped to 1..100]
    pressure,  # surface barometric pressure [hPa]
    speed_2m,  # 2 m wind speed [m/s, floor 0.13 m/s]
    ssrd,      # downward shortwave solar irradiance [W/m^2, >= 0]
    fdir,      # direct-beam fraction of ssrd [0..1]
    cossza,    # cosine of solar zenith angle [-1..1]
) -> wbgt_K    # returned in Kelvin; converted via wbgt_K - 273.15 -> deg C
```

This exact 7-parameter signature and exact pinned package version (`2.2.0`) are guarded automatically by [tests/test_time_and_engine.py](../tests/test_time_and_engine.py).

---

## 2. Step-by-Step Inputs & Conversions

| Step | ERA5-Land Grid (`weather/era5.py` → `wbgt/engine.py`) | CIMIS Stations (`weather/cimis.py` → `wbgt/engine.py`) | Module & Citation |
| --- | --- | --- | --- |
| **1. Extraction & time** | `ECMWF/ERA5_LAND/HOURLY` extracted at native `crsTransform = [0.1, 0, -180.05, 0, -0.1, 90.05]` (`EPSG:4326`), `time` (ms UTC) → `America/Los_Angeles` (PDT = UTC−7 May–Oct). | CIMIS REST API (`unitOfMeasure=M`, `isHourly=true`); year-round **PST (UTC−8), hour-ending** (`0100..2400`). Converted via `time_utc = Date_00:00_UTC + (Hour/100 + 8) h` → `America/Los_Angeles` (`1300 PST` → `14:00 PDT`, lag 0 h vs ERA5 SSRD). | `weather/era5.py`, `weather/cimis.py` |
| **2. Air temperature** | Native `temperature_2m` `[K]` passed directly to `t2_k`; `temperature_2m - 273.15` for `°C`. | `hly-air-tmp` `[°C]` → `air_temp_C + 273.15` `[K]`. | `wbgt/engine.py` |
| **3. Relative humidity** | Computed from `t2m` `[K]` and `d2m` `[K]` via `thermofeel.calculate_relative_humidity_percent` (Magnus–Tetens over water), clipped to `[1.0, 100.0]` `[%]`. | Read directly from CIMIS `hly-rel-hum` `[%]`, clipped to `[1.0, 100.0]`. | `wbgt/engine.py` (thermofeel Magnus–Tetens) |
| **4. Surface pressure** | `surface_pressure` `[Pa] / 100.0` → `[hPa]`. | CIMIS does not measure pressure; paired from the station's containing native ERA5-Land pixel `surface_pressure_hPa` `[hPa]`. | `wbgt/engine.py`, `weather/era5.py` |
| **5. Solar radiation** | `max(0, surface_solar_radiation_downwards_hourly [J/m²] / 3600.0)` → `[W/m²]`. | `hly-sol-rad` `[W/m²]`, clamped `>= 0`. | `wbgt/engine.py` |
| **6. Solar zenith & `fdir`** | Mid-hour (`t − 30 min`) astronomical zenith (`Spencer, 1971` declination & equation of time) at cell centre `(lat, lon)`; Erbs et al. (1982) piecewise diffuse fraction (`kt = ssrd / (1367 * cos_sza)`), `fdir = 0` when `sza > 85°` or `cos_sza <= 0`. | Identical `compute_solar_zenith(t - 30 min)` and `compute_erbs_fdir` evaluated at each station's `(lat, lon)`. | `wbgt/solar.py` (Spencer 1971; Erbs et al. 1982; pvlib `max_zenith` precedent) |
| **7. 2 m wind speed** | `u10, v10` → scalar `u10_spd`, floored at `0.62 m/s` (`thermofeel`/KNMI floor), then scaled `10 m → 2 m` using EPA ISC3 **rural** Pasquill–Gifford stability exponents `[0.07, 0.07, 0.10, 0.15, 0.35, 0.55]` (`EPA-454/B-95-003b`; Liljegren `wbgt.c`), floored at `0.13 m/s`. | Measured directly at 2 m (`hly-wind-spd` `[m/s]`), floored at `0.13 m/s` (no 10 m → 2 m height conversion). | `wbgt/wind.py` (EPA 1995; Liljegren et al. 2008) |

---

## 3. Bias Correction & Dual Estimates (`src/hiddenheat/correct/`)

Because ERA5-Land exhibits a warm pooled shift-hour WBGT bias (`+1.756 °C` in `v004`, tripping the `±1.0 °C` uncorrected-bias STOP rule), Hidden Heat computes additive **month × local-hour** linear-scaling offsets (`Teutschbein & Seibert, 2012`; `min_bin_n = 10` pooling fallback to station hour-of-day mean) for both WBGT and 2 m air temperature from the 4 active CIMIS stations (`209`, `129`, `116`, `214`), assigning every native cell to its nearest active CIMIS station in `EPSG:3310`. Every downstream Module 3 metric is reported as a dual-estimate range:

- **`station_referenced` (Primary):** `wbgt_rural_corrected_degC` paired with `temperature_2m_corrected_degC`.
- **`grid` (Uncorrected sensitivity):** `wbgt_rural_uncorrected_degC` paired with `temperature_2m_degC`.

---

## 4. Known Modeling Assumptions & Limitations

1. **Solar constant eccentricity:** `compute_erbs_fdir` uses `I0 = 1367 W/m²` with eccentricity factor `E0 = 1` (max ±3.3% seasonal variation in `kt`, negligible effect on WBGT).
2. **Non-stationarity during extreme heat waves:** Mean month × hour scaling removes seasonal mean bias (`0.000 °C` in-sample by construction; `+0.007 °C` pooled LOSO) but under-corrects extreme heat-wave peaks such as Sep 4–9, 2022 (`+1.225 °C` in-sample / `+1.315 °C` LOSO residual in `v004`, consistent with Teutschbein & Seibert, 2013).
3. **Reference surface contrast:** CIMIS stations sit over irrigated reference grass while ERA5-Land 0.1° pixels average mixed agricultural, urban, and coastal land cover; reporting both `station_referenced` and `grid` bounds this uncertainty.
4. **Worked-hour verification:** Verified bit-for-bit on `2022-09-06 14:00 PDT` (`29.401248 °C` uncorrected rural WBGT on `v003 cell_09` / `N36.7_W121.6`) in [tests/test_parity.py](../tests/test_parity.py) and [WBGT_PROVENANCE.md](WBGT_PROVENANCE.md).
