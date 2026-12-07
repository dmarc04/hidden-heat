# Hidden Heat (Module 2 `v003`): WBGT Computation Provenance Audit

Read-only forensic audit tracing every computation step for **(A) ERA5-Land Grid (`v003`)** and **(B) CIMIS Weather Stations (`v002`/`v003`)**, with exact `file:line` ranges, verbatim code excerpts (`<= 15 lines` each), input/output variables and units, citations as written in code/docstrings/config, a computed worked example for `2022-09-06 14:00 PDT` (`cell_09` vs Station `214`), slide-table verification, and flags.

---

## Step-by-Step Pipeline Provenance (Grid vs. CIMIS Stations)

### 1. Data Pull & Time Conversion

#### (A) ERA5-Land Grid
- **File & lines:** `src/m2_wbgt/preview_pipeline.py:89-133` (raw pull saved to `outputs/m2_wbgt/v000_preview/weather_wbgt_2022.parquet`, read read-only by `run_wbgt_v001.py:339-353` and `03_bias_correct_rural_v003.py:534-544`)
- **Dataset ID:** `ECMWF/ERA5_LAND/HOURLY` (`config.yaml:58`)
- **Bands & native units:** `temperature_2m` `[K]`, `dewpoint_temperature_2m` `[K]`, `surface_solar_radiation_downwards_hourly` `[J/m² per preceding hour]`, `surface_pressure` `[Pa]`, `u_component_of_wind_10m` `[m/s]`, `v_component_of_wind_10m` `[m/s]` (`config.yaml:60-65`).
- **Timestamp convention & PDT conversion:** UTC epoch milliseconds from GEE `getRegion(..., 11132)`; `ssrd_hourly` is the de-accumulated preceding-hour `(t - 1 h, t]` energy, while state bands (`t2m`, `d2m`, `u10`, `v10`, `sp`) are instantaneous at `t`. Converted UTC → `America/Los_Angeles` (PDT = UTC−7 throughout May 1–Oct 31, 2022).
- **Inputs → Outputs:** GEE ImageCollection (`time` `[ms UTC]`, 6 bands) → `time_utc` `[UTC]`, `time_local` `[America/Los_Angeles PDT]`, 6 raw band columns.
- **Citation in code/config:** `config.yaml:58-67` (`ECMWF/ERA5_LAND/HOURLY`; `TDD §4.2 Module 2 Steps 1–5`).

```python
# src/m2_wbgt/preview_pipeline.py:115-132 (14 lines; excerpts skip print/concat boilerplate)
        col = (
            ee.ImageCollection("ECMWF/ERA5_LAND/HOURLY")
            .filterDate(start_date, end_date)
            .select(bands)
        )
        raw = col.getRegion(cells_geom, 11132).getInfo()
...
    # Convert time from epoch ms to UTC and America/Los_Angeles
    df["time_utc"] = pd.to_datetime(df["time"], unit="ms", utc=True)
    df["time_local"] = df["time_utc"].dt.tz_convert("America/Los_Angeles")
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/01_fetch_cimis_2022.py:56-71, 319-326, 363-384`
- **API Endpoint:** `https://et.water.ca.gov/StationWeb/GetDataByStationNumber` (`config.yaml:75`, May 19, 2026 CIMIS REST API, `Ocp-Apim-Subscription-Key` header, `unitOfMeasure=M`, `isHourly=true`, 60-day chunks `<= 1,440 < 1,750` records/query).
- **Data items & live confirmed metric units:** `hly-air-tmp` `(°C)`, `hly-rel-hum` `(%)`, `hly-dew-pnt` `(°C)`, `hly-sol-rad` `(W/m²)`, `hly-wind-spd` `(m/s)`.
- **Timestamp convention & PDT conversion:** Year-round **PST (UTC−8), hour-ending** (`Date` `YYYY-MM-DD`, `Hour` `0100`..`2400`). Converted via `time_utc = Date_00:00_UTC + (Hour/100 + 8) h`, then `.tz_convert("America/Los_Angeles")` (e.g., `Date=2022-09-06, Hour=1300` PST → `2022-09-06 21:00 UTC` = `2022-09-06 14:00 PDT`, covering `(13:00, 14:00]` PDT — lag `0 h` vs ERA5-Land SSRD).
- **Inputs → Outputs:** `cimis_date` `[YYYY-MM-DD PST]`, `cimis_hour` `[0100..2400 PST]` → `time_utc` `[UTC]`, `time_local` `[America/Los_Angeles PDT]`.
- **Citation in code/config:** `config.yaml:75` (`updated May 2026 CIMIS REST API`); `01_fetch_cimis_2022.py:16-28` (`TDD §4.2 Module 2 Step 6 and §7.2`).

```python
# src/m2_wbgt/01_fetch_cimis_2022.py:319-326 & 374-384 (15 lines combined)
        params = {
            "stationNbrs": str(station_id),
            "startDate": c_start.isoformat(),
            "endDate": c_end.isoformat(),
            "dataItems": ",".join(DATA_ITEMS),
            "unitOfMeasure": "M",
            "isHourly": "true",
        }
# Timestamp conversion (L374-384):
    hour_int = pd.to_numeric(out["cimis_hour"], errors="raise").astype(int) // 100
    base_utc = pd.to_datetime(out["cimis_date"], format="%Y-%m-%d", utc=True)
    out["time_utc"] = base_utc + pd.to_timedelta(hour_int + 8, unit="h")
    out["time_local"] = out["time_utc"].dt.tz_convert(tz_local)
```

---

### 2. Air Temperature

#### (A) ERA5-Land Grid
- **File & lines:** `src/m2_wbgt/run_wbgt_v001.py:365` (for `°C` tables); `src/m2_wbgt/03_bias_correct_rural_v003.py:568` passes native Kelvin `temperature_2m` `[K]` directly into `tf_liljegren.wbgt(t2_k=...)`.
- **Inputs → Outputs:** `temperature_2m` `[K]` → `temperature_2m_degC` `[°C]` (and native `temperature_2m` `[K]` to WBGT solver).
- **Citation in code/config:** No citation in code (standard thermodynamic offset `273.15 K`).

```python
# src/m2_wbgt/run_wbgt_v001.py:365-366
    df["temperature_2m_degC"] = df["temperature_2m"] - 273.15
    df["dewpoint_temperature_2m_degC"] = df["dewpoint_temperature_2m"] - 273.15
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/01_fetch_cimis_2022.py:66, 349, 412`; converted to Kelvin for Liljegren at `src/m2_wbgt/03_bias_correct_rural_v003.py:645` (identical to `02_validate_era5_vs_cimis.py:949`).
- **Inputs → Outputs:** CIMIS `HlyAirTmp` (`hly-air-tmp`, native `(°C)`) → `air_temp_C` `[°C]` → `air_temp_C + 273.15` `[K]` into `tf_liljegren.wbgt(t2_k=...)`.
- **Citation in code/config:** No citation in code (native CIMIS metric `°C` + `273.15` for Kelvin).

```python
# src/m2_wbgt/03_bias_correct_rural_v003.py:644-646
        tf_liljegren.wbgt(
            t2_k=paired.loc[valid_st, "air_temp_C"].to_numpy(dtype=float) + 273.15,
            rh=np.clip(paired.loc[valid_st, "rel_hum_pct"].to_numpy(dtype=float), 1.0, 100.0),
```

---

### 3. Humidity

#### (A) ERA5-Land Grid
- **File & lines:** `src/m2_wbgt/run_wbgt_v001.py:371-378` calling `.venv/Lib/site-packages/thermofeel/thermofeel.py:60-83`.
- **Formula & function:** RH `[%]` is **computed** from `temperature_2m` `[K]` and `dewpoint_temperature_2m` `[K]` via `thermofeel.calculate_relative_humidity_percent` (Magnus–Tetens over water: `es = 6.11 * 10^(7.5 * T_c / (237.3 + T_c))`, `e = 6.11 * 10^(7.5 * Td_c / (237.3 + Td_c))`, `rh = 100 * e / es`), then clipped to `[1.0, 100.0]`.
- **Form passed to WBGT solver:** **RH in percent (`[%]`, `1..100`)** via `rh=era5["relative_humidity_pct"]`.
- **Citation in code/config:** `thermofeel.py:67-69` ("Uses the Magnus-Tetens saturation vapour pressure (coefficients over water) - a different empirical form to `calculate_saturation_vapour_pressure` (Hardy 1998)").

```python
# src/m2_wbgt/run_wbgt_v001.py:371-378
    df["relative_humidity_pct"] = np.clip(
        tf.calculate_relative_humidity_percent(
            df["temperature_2m"].to_numpy(),
            df["dewpoint_temperature_2m"].to_numpy(),
        ),
        1.0,
        100.0,
    )
# .venv/Lib/site-packages/thermofeel/thermofeel.py:76-83
    t2_c = kelvin_to_celsius(t2_k)
    td_c = kelvin_to_celsius(td_k)
    es = 6.11 * 10.0 ** (7.5 * t2_c / (237.3 + t2_c))
    e = 6.11 * 10.0 ** (7.5 * td_c / (237.3 + td_c))
    rh = (e / es) * 100
    return rh
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/01_fetch_cimis_2022.py:67`; `src/m2_wbgt/03_bias_correct_rural_v003.py:646` (identical to `02_validate_era5_vs_cimis.py:950`).
- **Field read:** Read directly from CIMIS **`hly-rel-hum`** (`HlyRelHum`, native `(%)`) into `rel_hum_pct` `[%]` (CIMIS `hly-dew-pnt` is also pulled for bias diagnostics only, NOT used to derive station RH).
- **Form passed to WBGT solver:** **RH in percent (`[%]`)** via `np.clip(paired["rel_hum_pct"], 1.0, 100.0)` (`0` valid 2022 station-hours fell outside `[1, 100]`).
- **Citation in code/config:** No citation in code (direct CIMIS station measurement).

---

### 4. Surface Air Pressure

#### (A) ERA5-Land Grid
- **File & lines:** `src/m2_wbgt/run_wbgt_v001.py:367`; passed at `src/m2_wbgt/03_bias_correct_rural_v003.py:570`.
- **Inputs → Outputs:** ERA5-Land `surface_pressure` `[Pa]` ÷ `100.0` → `surface_pressure_hPa` `[hPa]`.
- **Citation in code/config:** `config.yaml:64` (`surface_pressure # Pa`).

```python
# src/m2_wbgt/run_wbgt_v001.py:367
    df["surface_pressure_hPa"] = df["surface_pressure"] / 100.0
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/03_bias_correct_rural_v003.py:601-619, 647` (identical to `02_validate_era5_vs_cimis.py:858-878, 951`).
- **Source:** CIMIS does **not** report barometric pressure; station WBGT uses the **paired nearest ERA5-Land cell's hourly `surface_pressure_hPa` `[hPa]`** joined on `(paired_cell_id, time_utc)` (NOT a constant and NOT an elevation formula).
- **Inputs → Outputs:** Paired cell `surface_pressure_hPa` `[hPa]` → `tf_liljegren.wbgt(pressure=...)` `[hPa]`.
- **Citation in code/config:** No citation in code (per Denise's M2 Steps 6–7 spec: "Use ERA5 surface pressure from the paired cell").

```python
# src/m2_wbgt/03_bias_correct_rural_v003.py:601-619 (excerpt) & 647
    paired = cimis_season.merge(
        era5[["cell_id", "time_utc", ..., "surface_pressure_hPa", ...]],
        left_on=["paired_cell_id", "time_utc"],
        right_on=["cell_id", "time_utc"],
        how="inner",
    )
# Passed to Liljegren at L647:
            pressure=paired.loc[valid_st, "surface_pressure_hPa"].to_numpy(dtype=float),
```

---

### 5. Solar Radiation (GHI)

#### (A) ERA5-Land Grid
- **File & lines:** `src/m2_wbgt/run_wbgt_v001.py:368-369`; passed at `src/m2_wbgt/03_bias_correct_rural_v003.py:572`.
- **De-accumulation & conversion:** Uses Earth Engine's pre-de-accumulated hourly band `surface_solar_radiation_downwards_hourly` `[J/m² per hour]` (no manual differencing) ÷ `3600.0`, floored at `0.0` → `solar_radiation_W_m2` `[W/m²]`.
- **Citation in code/config:** `config.yaml:65` (`J/m² per hour (de-accumulated; no manual differencing)`).

```python
# src/m2_wbgt/run_wbgt_v001.py:368-369
    # De-accumulated hourly SSRD [J/m^2 over preceding hour] -> mean irradiance [W/m^2]
    df["solar_radiation_W_m2"] = np.maximum(0.0, df["surface_solar_radiation_downwards_hourly"] / 3600.0)
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/01_fetch_cimis_2022.py:69, 324`; `src/m2_wbgt/03_bias_correct_rural_v003.py:629, 649`.
- **Field & native unit:** CIMIS `hly-sol-rad` (`HlySolRad`), requested with `unitOfMeasure=M`, confirmed live API unit **`(W/m²)`** — no unit conversion needed (`np.maximum(0.0, ...)` guard applied; `0` negative values observed in 2022).
- **Inputs → Outputs:** `sol_rad_W_m2` `[W/m²]` → `st_ssrd` `[W/m²]` into Erbs and `tf_liljegren.wbgt(ssrd=...)`.
- **Citation in code/config:** No citation in code (live CIMIS API metric unit `(W/m²)` confirmed in `01_fetch_cimis_2022.py`).

```python
# src/m2_wbgt/03_bias_correct_rural_v003.py:629
    st_ssrd = np.where(paired["sol_rad_W_m2"].notna(), np.maximum(0.0, paired["sol_rad_W_m2"].to_numpy(dtype=float)), np.nan)
```

---

### 6. Wind Speed (10 m → 2 m vs. Native 2 m)

#### (A) ERA5-Land Grid (`v003` Rural Profile)
- **File & lines:** `src/m2_wbgt/run_wbgt_v001.py:370` (vector magnitude); `src/m2_wbgt/03_bias_correct_rural_v003.py:164-207, 558-565` (10 m → 2 m rural scaling); stability table `.venv/Lib/site-packages/thermofeel/liljegren.py:60-69`.
- **Step-by-step math:**
  1. `wind_speed_10m_mps = sqrt(u10² + v10²)` `[m/s]`.
  2. Floor 10 m wind at `min_wind_10m = 0.62 m/s` (`config.yaml:106`).
  3. Choose Pasquill–Gifford stability class `1..6` (A–F) via `tf_liljegren.LSRDT[row, col]`:
     - `daytime = (cos_sza_mid > 0.0)`
     - `col`: daytime `0` (`ssrd >= 925`), `1` (`>= 675`), `2` (`>= 175`), `3` (`< 175`); nighttime `5`.
     - `row`: daytime `4` (`va >= 6`), `3` (`>= 5`), `2` (`>= 3`), `1` (`>= 2`), `0` (`< 2`); nighttime `2` (`>= 2.5`), `1` (`>= 2.0`), `0` (`< 2.0`).
  4. Look up `RURAL_EXP = [0.07, 0.07, 0.10, 0.15, 0.35, 0.55]` (`config.yaml:108`) at `stability_class - 1`.
  5. Scale `u2 = max(va * (2.0 / 10.0) ** exponent, 0.13)` `[m/s]` (`min_wind_2m = 0.13 m/s`, `config.yaml:109`).
- **Inputs → Outputs:** `u_component_of_wind_10m`, `v_component_of_wind_10m` `[m/s]` → `wind_speed_10m_mps` `[m/s]` → `wind_speed_2m_rural_mps` `[m/s]`.
- **Citation in code/config:** `config.yaml:106-109` (`thermofeel/KNMI` `0.62 m/s`; `EPA ISC3 Vol II (EPA-454/B-95-003b) & Liljegren et al. (2008) wbgt.c L846 [EPA95, LIL08_CODE]`; `Liljegren Reynolds-number floor 0.13 m/s`); `liljegren.py:57-59` (`Liljegren et al. 2008; Kong & Huber 2022 PyWBGT`).

```python
# src/m2_wbgt/03_bias_correct_rural_v003.py:185-207 (condensed: exact logic lines)
    va = np.maximum(np.asarray(va_10m_mps, dtype=float), float(min_wind_10m))
    daytime = cossza > 0.0
    col = np.where(ssrd >= 925.0, 0, np.where(ssrd >= 675.0, 1, np.where(ssrd >= 175.0, 2, 3)))
    col = np.where(daytime, col, 5)
    row_day = np.where(va >= 6.0, 4, np.where(va >= 5.0, 3, np.where(va >= 3.0, 2, np.where(va >= 2.0, 1, 0))))
    row_night = np.where(va >= 2.5, 2, np.where(va >= 2.0, 1, 0))
    row = np.where(daytime, row_day, row_night)
    stability_class = tf_liljegren.LSRDT[row, col]
    exp_arr = rural_exp[stability_class - 1]
    return np.maximum(va * (2.0 / 10.0) ** exp_arr, float(min_wind_2m))
```

#### (B) CIMIS Stations
- **File & lines:** `src/m2_wbgt/01_fetch_cimis_2022.py:70`; `src/m2_wbgt/03_bias_correct_rural_v003.py:648` (identical to `02_validate_era5_vs_cimis.py:952`).
- **Field & measurement height:** CIMIS `hly-wind-spd` (`HlyWindSpd`, native `(m/s)`), measured at **2.0 m** standard CIMIS anemometer height.
- **Height scaling / floor applied:** **NO height scaling** and **NO `0.62 m/s` floor** are applied. Passed directly to `tf_liljegren.wbgt(speed_2m=...)`, where Liljegren's internal Reynolds-number floor `MIN_SPEED = 0.13 m/s` (`liljegren.py:130, 141`) is the only floor (`0` valid 2022 station-hours had wind `< 0.13 m/s`).
- **Citation in code/config:** `02_validate_era5_vs_cimis.py:914-917` (audit printout confirming `thermofeel.liljegren.wbgt` takes `speed_2m` directly).

---

### 7. Sun Position & Direct/Diffuse Split (`cos_sza` and `fdir`)

- **Shared functions used by BOTH Grid and Stations:**
  - `compute_solar_zenith` (`src/m2_wbgt/run_wbgt_v001.py:70-121`)
  - `compute_erbs_fdir` (`src/m2_wbgt/run_wbgt_v001.py:124-158`)
- **Confirmation of mid-hour (`t − 30 min`) timestamp and `85°` cutoff:**
  - **Grid:** `run_wbgt_v001.py:393` calls `compute_solar_zenith(df["time_utc"], lons, lats, offset_minutes=-30.0)` and `L416` calls `compute_erbs_fdir(ssrd, cos_sza_mid, sza_deg_mid, max_zenith_deg=85.0)` (stored as `cos_sza_mid`, `direct_beam_fraction` in `v001` and reused verbatim in `v003` at `03_bias_correct_rural_v003.py:573-574`).
  - **Stations:** `03_bias_correct_rural_v003.py:623-634` (identical to `02_validate_era5_vs_cimis.py:920-931`) calls `compute_solar_zenith(paired["time_utc"], station_lon, station_lat, offset_minutes=-30.0)` and `compute_erbs_fdir(..., max_zenith_deg=85.0)` at each station's exact `(longitude, latitude)`.
- **Inputs → Outputs:** `time_utc` `[UTC]`, `longitude` `[deg]`, `latitude` `[deg]` → `cos_sza_mid` `[dimensionless]`, `sza_deg_mid` `[deg]`; + `ssrd` `[W/m²]` → `fdir` `[dimensionless, 0..0.90]` (forced to `0.0` when `sza_deg_mid > 85.0°`).
- **Citations in code/config:** `run_wbgt_v001.py:67-68, 93, 130, 157` (`Spencer 1971 / Duffie & Beckman 2013`; `Erbs et al. (1982)`; `KNMI/Liljegren operational guard`); `config.yaml:112` (`pvlib.irradiance.erbs max_zenith=87 [PVLIB_ERBS]`).

```python
# src/m2_wbgt/run_wbgt_v001.py:89-121 (key lines, 15 lines)
    t_eval = time_utc + pd.Timedelta(minutes=offset_minutes)
    doy = t_eval.dt.dayofyear.to_numpy(dtype=float)
    hour_utc = t_eval.dt.hour.to_numpy(dtype=float) + t_eval.dt.minute.to_numpy(dtype=float) / 60.0
    gamma = 2.0 * math.pi * (doy - 1.0) / 365.0
    delta = (0.006918 - 0.399912 * np.cos(gamma) + 0.070257 * np.sin(gamma)
             - 0.006758 * np.cos(2.0 * gamma) + 0.000907 * np.sin(2.0 * gamma)
             - 0.002697 * np.cos(3.0 * gamma) + 0.00148 * np.sin(3.0 * gamma))
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(gamma) - 0.032077 * np.sin(gamma)
                    - 0.014615 * np.cos(2.0 * gamma) - 0.040849 * np.sin(2.0 * gamma))
    solar_time_min = hour_utc * 60.0 + 4.0 * longitude_deg + eot
    hour_angle_rad = np.radians((solar_time_min / 4.0) - 180.0)
    lat_rad = np.radians(latitude_deg)
    cos_sza = np.clip(np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.cos(hour_angle_rad), -1.0, 1.0)
    sza_deg = np.degrees(np.arccos(cos_sza))
    return cos_sza, sza_deg
```

```python
# src/m2_wbgt/run_wbgt_v001.py:141-158 (15 lines)
    solar_constant_w_m2 = 1361.0
    i0_horiz = np.maximum(0.0, solar_constant_w_m2 * cos_sza)
    with np.errstate(divide="ignore", invalid="ignore"):
        kt = np.where(i0_horiz > 10.0, ssrd_w_m2 / i0_horiz, 0.0)
    kt = np.clip(kt, 0.0, 1.2)
    kd = np.where(
        kt <= 0.22, 1.0 - 0.09 * kt,
        np.where(
            kt <= 0.80,
            0.9511 - 0.1604 * kt + 4.388 * (kt ** 2) - 16.638 * (kt ** 3) + 12.336 * (kt ** 4),
            0.165,
        ),
    )
    return np.where(sza_deg <= max_zenith_deg, np.clip(1.0 - kd, 0.0, 0.90), 0.0)
```

---

### 8. WBGT Function Call & Double Wind-Scaling Audit (CRITICAL)

- **Exact function called by BOTH Grid (`v003`) and Stations (`v002` & `v003`):**
  `thermofeel.liljegren.wbgt` (`.venv/Lib/site-packages/thermofeel/liljegren.py:279-314`), NOT public `thermofeel.calculate_wbgt_liljegren`.
- **Full signature from installed `thermofeel` v2.2.0 (`liljegren.py:279-287`):**
  ```python
  def wbgt(
      t2_k: ArrayLike,
      rh: ArrayLike,
      pressure: ArrayLike,
      speed_2m: ArrayLike,
      ssrd: ArrayLike,
      fdir: ArrayLike,
      cossza: ArrayLike,
  ) -> np.ndarray:
  ```
- **Argument mapping:**

| Argument (Expected Unit) | (A) ERA5-Land Grid (`03_bias_correct_rural_v003.py:566-577`) | (B) CIMIS Stations (`03_bias_correct_rural_v003.py:643-654`) |
|---|---|---|
| `t2_k` `[K]` | `era5["temperature_2m"]` `[K]` | `paired["air_temp_C"] + 273.15` `[K]` |
| `rh` `[%]` | `era5["relative_humidity_pct"]` `[%]` | `np.clip(paired["rel_hum_pct"], 1.0, 100.0)` `[%]` |
| `pressure` `[hPa]` | `era5["surface_pressure_hPa"]` `[hPa]` | Paired cell `paired["surface_pressure_hPa"]` `[hPa]` |
| `speed_2m` `[m/s]` | `era5["wind_speed_2m_rural_mps"]` `[m/s]` | `paired["wind_speed_2m_mps"]` `[m/s]` |
| `ssrd` `[W/m²]` | `era5["solar_radiation_W_m2"]` `[W/m²]` | `st_ssrd` (`max(0, sol_rad_W_m2)`) `[W/m²]` |
| `fdir` `[0..1]` | `era5["direct_beam_fraction"]` | `st_fdir` (Erbs `>85° -> 0`) |
| `cossza` `[-1..1]` | `era5["cos_sza_mid"]` | `st_cos_sza` (mid-hour `t - 30 min`) |
| Return → Output | `wbgt(...) - 273.15` → `wbgt_rural_uncorrected_degC` `[°C]` | `wbgt(...) - 273.15` → `wbgt_station_C` `[°C]` |

- **CRITICAL DOUBLE-SCALING CHECK (verified from installed `liljegren.py:279-314`):**
  - `thermofeel.liljegren.wbgt()` does **NOT** call `wind_speed_2m()`, does **NOT** apply `URBAN_EXP` or any power-law height scaling, and does **NOT** apply `MIN_WIND_10M = 0.62 m/s`. Its docstring (`L290`) explicitly states: ``speed_2m is the wind already scaled to 2 m.`` It passes `speed_2m` unmodified to `solve_globe` and `solve_wetbulb` (`L309-310`), which apply only `np.maximum(speed, MIN_SPEED)` (`MIN_SPEED = 0.13 m/s`, `L130, L141`).
  - **Verdict:** **NEITHER the `v003` 2 m rural grid wind NOR the 2 m CIMIS station wind is scaled a second time.** *(Note: public `thermofeel.calculate_wbgt_liljegren()` at `thermofeel.py:783-793` DOES internally scale 10 m → 2 m via `URBAN_EXP`; it was used only in earlier `v000_preview` and `v001` with raw 10 m ERA5-Land wind, never with 2 m wind.)*

---

### 9. Inside the Installed `thermofeel` Liljegren Solver

- **File:** `.venv/Lib/site-packages/thermofeel/liljegren.py` (`thermofeel` v2.2.0)
- **Stated references in installed package:** `liljegren.py:24-25` explicitly cites **Liljegren et al. (2008)** (`https://doi.org/10.1080/15459620802310770`) and **Kong and Huber (2022)** (`https://doi.org/10.1029/2021EF002334`), noting transcription from Liljegren's reference C code (`github.com/mdljts/wbgt`). **Brimicombe et al. (2022)** (`SoftwareX 18:101005`) is the citation for the `thermofeel` library (`config.yaml:101`, `docs/LIT_REVIEW.md`), not printed inside `liljegren.py` itself.

```python
# .venv/Lib/site-packages/thermofeel/liljegren.py:74-77 & 121-124 (esat & atmospheric emissivity)
def esat(tk: ArrayLike) -> np.ndarray:
    """Saturation vapour pressure over liquid water [hPa], Buck (1981)."""
    y = (tk - 273.15) / (tk - 32.18)
    return 1.004 * 6.1121 * np.exp(17.502 * y)

def emis_atm(tk: ArrayLike, rh: ArrayLike) -> np.ndarray:
    """Clear-sky atmospheric emissivity; rh as fraction (Oke 2nd ed.)."""
    e = rh * esat(tk)
    return 0.575 * e**0.143
```

```python
# .venv/Lib/site-packages/thermofeel/liljegren.py:170-184 (solve_globe energy balance, 15 lines)
    for _ in range(MAX_ITER):
        tref = 0.5 * (tg_prev + ta)
        h = h_sphere_in_air(tref, pair, speed)
        tg_new = (
            0.5 * (emis * ta**4 + EMIS_SFC * tsfc**4)
            - h / (STEFANB * EMIS_GLOBE) * (tg_prev - ta)
            + solar
            / (2.0 * STEFANB * EMIS_GLOBE)
            * (1.0 - ALB_GLOBE)
            * (beam + 1.0 + ALB_SFC)
        ) ** 0.25
        now = (~converged) & (np.abs(tg_new - tg_prev) < CONVERGENCE)
        result = np.where(now, tg_new - 273.15, result)
        converged = converged | now
        tg_prev = np.where(converged, tg_prev, 0.9 * tg_prev + 0.1 * tg_new)
```

```python
# .venv/Lib/site-packages/thermofeel/liljegren.py:220-234 (solve_wetbulb energy balance, 15 lines)
        fatm = STEFANB * EMIS_WICK * (
            0.5 * (emis * ta**4 + EMIS_SFC * tsfc**4) - tw_prev**4
        ) + (1.0 - ALB_WICK) * solar * (
            (1.0 - fdir) * (1.0 + 0.25 * D_WICK / L_WICK)
            + fdir * ((np.tan(sza) / np.pi) + 0.25 * D_WICK / L_WICK)
            + ALB_SFC
        )
        ewick = esat(tw_prev)
        density = pair * 100.0 / (R_AIR * tref)
        sc = viscosity(tref) / (density * diffusivity(tref, pair))
        tw_new = (
            ta
            - evap(tref) / RATIO * (ewick - eair) / (pair - ewick) * (PR / sc) ** 0.56
            + (fatm / h) * rad
        )
```

```python
# .venv/Lib/site-packages/thermofeel/liljegren.py:303-314 (final WBGT combination, 12 lines)
    rh_frac = rh / 100.0

    # KNMI direct-beam guards: clamp to [0, 0.9] and zero below the horizon.
    fdir = np.clip(fdir, 0.0, 0.9)
    fdir = np.where(cossza < CZA_MIN, 0.0, fdir)

    tg_c = solve_globe(t2_k, rh_frac, pressure, speed_2m, ssrd, fdir, cossza)
    tnwb_c = solve_wetbulb(t2_k, rh_frac, pressure, speed_2m, ssrd, fdir, cossza, 1.0)
    t2_c = kelvin_to_celsius(t2_k)

    wbgt_c = 0.1 * t2_c + 0.2 * tg_c + 0.7 * tnwb_c
    return celsius_to_kelvin(wbgt_c)
```

---

## Worked Example: `2022-09-06 14:00 PDT` (`21:00 UTC`) — `cell_09` vs. Station `214` (Salinas South II)

Computed directly from `outputs/m2_wbgt/v003/weather_wbgt_2022.parquet`, `outputs/m2_wbgt/v002/cimis_hourly_2022.parquet`, and `outputs/m2_wbgt/v003/month_hour_offsets_2022.csv` (distance between `cell_09` and Station `214` = `2.95 km`):

| Intermediate Quantity | (A) ERA5-Land `cell_09` (`36.6502°N, -121.5506°W`) | (B) CIMIS Station `214` (`36.6256°N, -121.5379°W`, `46.63 m` elev., Grass) |
|---|---|---|
| Raw timestamp | `2022-09-06 21:00:00 UTC` → `14:00 PDT` | `Date=2022-09-06, Hour=1300 PST` → `21:00 UTC` = `14:00 PDT` |
| Air temperature `Ta` | `307.5940 K` → **`34.4440 °C`** | **`29.5000 °C`** (`302.6500 K`, QC: blank) |
| Dewpoint `Td` | `287.9987 K` → **`14.8487 °C`** | **`14.8000 °C`** (QC: blank; diagnostic only) |
| Relative humidity `RH` | **`30.9761%`** (Magnus–Tetens from `Ta, Td`) | **`41.0000%`** (measured directly, QC: blank; Magnus–Tetens check `40.83%`) |
| Surface pressure `P` | `98,760.51 Pa` → **`987.6051 hPa`** | **`987.6051 hPa`** (borrowed from paired `cell_09`) |
| Solar radiation `GHI` | `3,165,362.0 J/m² ÷ 3600` → **`879.2672 W/m²`** | **`825.0000 W/m²`** (measured directly in `W/m²`, QC: blank) |
| Mid-hour `cos(sza)` / `sza` (`13:30 PDT`) | **`0.862043`** / **`30.4532°`** | **`0.862236`** / **`30.4314°`** |
| Erbs clearness `kt` / `fdir` (`S0=1361, E0=1`) | `kt = 0.749435` → **`fdir = 0.816442`** | `kt = 0.703023` → **`fdir = 0.760654`** |
| Raw wind speed | `u10 = 2.5393`, `v10 = 0.1930` → **`2.5467 m/s`** (10 m; `> 0.62` floor) | **`6.7400 m/s`** (measured at 2 m, QC: blank) |
| Stability class & `2 m` wind `u2` | `LSRDT[row=1, col=1] = class 2 (B)`, `RURAL_EXP = 0.07` → **`2.2753 m/s`** | No height scaling → **`6.7400 m/s`** (`> 0.13` internal floor) |
| `esat(Ta)` (Buck 1981) / `emis_atm` | `54.7681 hPa` / `0.8620` | `41.3964 hPa` / `0.8620` |
| Globe temperature `Tg` | **`48.5964 °C`** | **`38.4172 °C`** |
| Natural wet-bulb `Tnwb` | **`23.1965 °C`** | **`20.7837 °C`** |
| **WBGT (uncorrected)** `0.1Ta + 0.2Tg + 0.7Tnwb` | **`29.401248 °C`** *(v001 urban was `29.6548 °C`)* | **`25.182030 °C`** |
| Stored in `outputs/m2_wbgt/v003/` | **`29.401248 °C`** (**exact match, diff `0.00e+00`**) | N/A (station reference) |
| Month × hour offset (`Sep`, `hr=14`, Stn `214`, `n=30`) | `wbgt_offset = +1.640824 °C` (`temp_offset = +0.712990 °C`) | — |
| **WBGT (station-referenced corrected)** | `29.401248 − 1.640824` = **`27.760424 °C`** *(stored `27.760424 °C`, diff `0.00e+00`)* | Residual vs Stn `214`: **`+4.22 °C`** (grid) / **`+2.58 °C`** (corrected) |

---

## Slide Table Verification

| Draft Slide Row | Status | Verified / Corrected Wording |
|---|---|---|
| Air temp: grid = 2 m temp K→°C; stations = measured. | **CONFIRMED** | Accurate (`temperature_2m - 273.15`; CIMIS `hly-air-tmp` measured in °C at 1.5 m; both passed to Liljegren in K). |
| Humidity: grid = from 2 m dewpoint via Magnus–Tetens; stations = measured directly. | **CONFIRMED** | Accurate (grid: `thermofeel.calculate_relative_humidity_percent` Magnus–Tetens from 2 m T & Td; stations: CIMIS `hly-rel-hum` directly in %). |
| Wind: grid = 10 m wind scaled to 2 m with rural stability exponents (EPA ISC3); stations = measured at 2 m, no conversion. | **CONFIRMED** | Accurate (grid also applies KNMI `0.62 m/s` 10 m floor before scaling and `0.13 m/s` 2 m floor; stations have no height scaling and no 10 m floor). |
| Sunlight: grid = hourly energy ÷ 3600 → W/m²; stations = measured. | **CONFIRMED** | Accurate (grid: de-accumulated preceding-hour `ssrd_hourly / 3600.0`; stations: CIMIS `hly-sol-rad` native `W/m²`). |
| Pressure: grid = surface pressure; stations = (state actual source). | **CORRECTED** | **Pressure: grid = ERA5-Land surface pressure (Pa → hPa); stations = paired ERA5-Land cell surface pressure (hPa; CIMIS does not measure pressure).** |
| Clock: grid UTC → PDT; stations PST → PDT. | **CONFIRMED** | Accurate (grid UTC → PDT; stations year-round PST hour-ending `0100–2400` → UTC → PDT, verified lag `0 h` vs ERA5-Land SSRD). |
| Wet bulb and globe: not recorded by either source; computed by the Liljegren model. | **CONFIRMED** | Accurate (`thermofeel.liljegren.solve_globe` and `solve_wetbulb`, called via `thermofeel.liljegren.wbgt`). |
| Sun position Spencer 1971 at mid-hour; direct/diffuse Erbs et al. 1982; WBGT = 0.7 wet bulb + 0.2 globe + 0.1 air. | **CONFIRMED** | Accurate (`t − 30 min` mid-hour zenith; Erbs 1982 with `85°` cutoff, `S0 = 1361 W/m²`, `E0 = 1`; exact `0.7·Tnwb + 0.2·Tg + 0.1·Ta` at `liljegren.py:313`). |

---

## Flags (Audit Observations — Not Fixed)

1. **Asymmetric low-wind floor (grid vs. stations):** Grid 2 m wind applies KNMI's `MIN_WIND_10M = 0.62 m/s` floor before power-law scaling (`4,284 / 57,408` cell-hours = `7.46%` floored, raising daytime calm 2 m wind to `~0.49–0.56 m/s`), whereas station 2 m wind enters `thermofeel.liljegren.wbgt` directly without a 10 m floor (`168` valid 2022 station-hours have `wind_2m < 0.487 m/s`; `0` hours hit the internal `0.13 m/s` Reynolds floor).
2. **Two saturation vapour pressure equations in the grid chain:** Grid RH is derived from `t2m`/`d2m` via Magnus–Tetens (`thermofeel.py:79-81`), then converted back to vapour pressure inside Liljegren via Buck 1981 `esat` (`liljegren.py:74-77`). Impact is negligible (`< 0.01 °C` WBGT), and `thermofeel.py:67-69` documents the different formula.
3. **Borrowed ERA5-Land cell pressure for stations (elevation mismatch):** Station `214` sits at `46.63 m` on the valley floor while paired `cell_09` (~11 km cell touching foothill terrain) yields `987.6 hPa` (~20 hPa lower than valley-floor pressure; negligible `< 0.04 °C` WBGT impact).
4. **Omitted Earth–Sun eccentricity (`E0 = 1.0`) in Erbs `kt`:** `compute_erbs_fdir` sets `i0_horiz = 1361.0 * cos_sza` without `E0` (`0.967–1.015` across May–Oct, i.e., `−3.3%` to `+1.5%`).
5. **Instantaneous vs. hour-ending timing on state variables:** ERA5-Land `SSRD` matches CIMIS hour-ending `(t−1 h, t]` means at lag `0 h`, whereas ERA5-Land `t2m`, `d2m`, `u10`, `v10`, `sp` are instantaneous snapshots at `t` (~30-min offset vs CIMIS hourly averages).
6. **Air temperature sensor height:** ERA5-Land `temperature_2m` is modeled at `2.0 m`, whereas CIMIS `hly-air-tmp` is measured at `1.5 m` over irrigated grass.
7. **Worked-example heat-wave residual:** On `2022-09-06 14:00 PDT`, Station `214` recorded `6.74 m/s` valley wind vs `2.28 m/s` in `cell_09` (`Tg = 38.4 °C` vs `48.6 °C`), leaving a `+2.58 °C` WBGT residual even after subtracting the September 14:00 mean offset (`+1.64 °C`), illustrating why monthly mean offsets under-correct extreme heat-wave peaks.
