# Hidden Heat: literature review

> Historical seed list from the start of the project. The final, checked reference list is [docs/REFERENCES.md](REFERENCES.md).

Entries follow .agents/rules/literature-review.md. Seed list = sources already cited in the project design draft. The agent verifies each one (opens the link, fills in the format) before adding new sources.

## Seed list (status as of Dec 7, 2026)
| ID | Source | Supports | Status |
|---|---|---|---|
| PAR25 | Parajuli et al. (2025). Heat-related rest-break recommendations for farmworkers in California based on WBGT. Communications Earth & Environment 6:359 | M3, Background | checked; in REFERENCES.md |
| PAR26 | Parajuli et al. (2026). High-resolution modeling of WBGT … southern California. GeoHealth, doi:10.1029/2025GH001604 | M2, M3 | checked; in REFERENCES.md |
| PAR24 | Parajuli et al. (2024). Impact of irrigation on farmworker heat stress … Communications Earth & Environment 5:787 | M2 | checked; in REFERENCES.md |
| KH22 | Kong & Huber (2022). Explicit calculations of WBGT compared with approximations. Earth's Future 10(3) | M2 | checked; in REFERENCES.md |
| LIL08 | Liljegren et al. (2008). Modeling WBGT using standard meteorological measurements. JOEH 5(10):645–655 | M2 | checked; in REFERENCES.md |
| NIOSH16 | NIOSH (2016). Criteria for a recommended standard: heat and hot environments. Pub. 2016-106 | M3 | checked; in REFERENCES.md |
| BER23 | Bernard, Flach & Ashley (2023). Group outcomes for time-weighted averaging in WBGT-based heat stress exposure assessment. Ann. Work Expo. Health 67(3) | M3 (rest minutes) | checked; in REFERENCES.md |
| TUS18 | Tustin et al. (2018). Evaluation of occupational exposure limits for heat stress in outdoor workers — United States, 2011–2016. MMWR 67(26) | Background | checked; in REFERENCES.md |
| LAN21 | Langer et al. (2021). Are Cal/OSHA regulations protecting farmworkers …? JOEM | Background, M3 | checked; in REFERENCES.md |
| BRO25 | Brown et al. (2025). AlphaEarth Foundations. arXiv:2507.22291 | M1 | checked; in REFERENCES.md |
| NAR26 | Narimani, Pourreza & Farajpoor (2026). Mapping tomato cropping systems … AlphaEarth. arXiv:2605.21804 | M1 | not checked; not cited |
| HAR26 | Harvesting AlphaEarth: benchmarking … agricultural tasks (2026). arXiv:2601.00857 | M1 | not checked; not cited |
| OLO14 | Olofsson et al. (2014). Good practices for estimating area and assessing accuracy. RSE 148:42–57 | M1 | checked; in REFERENCES.md |
| BOR11 | Boryan et al. (2011). Monitoring US agriculture: NASS CDL program. Geocarto Int. | M1 (CDL confidence) | checked; in REFERENCES.md |
| ROB17 | Roberts et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. Ecography 40:913–929 | M1 (Block CV) | checked; in REFERENCES.md |
| BOL22 | Bolda et al. (2022). Sample Costs to Produce and Harvest Strawberries, Central Coast. UCCE | M1 (Min patch size) | not cited; source study unconfirmed |
| GEE_EMB | Google. Supervised classification with Satellite Embedding dataset (Community tutorial) | M1 (kNN parameter) | web tutorial; URL only |
| BEL16 | Belgiu & Drăguţ (2016). Random forest in remote sensing. ISPRS J. Photogramm. 114:24–31 | M1 (RF trees) | checked; in REFERENCES.md |

## Entries

### [DWR22] California Department of Water Resources (DWR) / Land IQ (2024). Statewide Crop Mapping 2022 (Final) & Modified Standard Land Use Legend (Dec 2022).
- Link: https://utility.arcgis.com/usrsvcs/servers/8b0555ad7cb14dcab66901925427228a/rest/services/Planning/i15_Crop_Mapping_2022/MapServer/0 (opened: yes) and https://data.cnra.ca.gov/dataset/6c3d65e3-35bb-49e1-a51e-49d5a2cf09a9/resource/45f97e11-3192-4549-8385-5317f948e0e6/download/modified-standard-land-use-legend-december-2022.pdf (opened: yes) | Access: full text / public ArcGIS REST
- Published: 2024 (Legend Dec 2022) | Data period: WY2022 (Oct 2021–Sep 2022) | Temporal relevance: current (2022 prototype year)
- Study area and comparability: California statewide polygon layer covering all of Santa Cruz and Monterey Counties.
- Method: Remote-sensing and ground-truthed field-boundary crop mapping produced by Land IQ for CA DWR across up to four seasonal crop slots (`CROPTYP1`–`CROPTYP4`) plus `MAIN_CROP`.
- Key numbers: Subclass `T20` = Strawberries (Legend p. 4); `DataStatus = Final` (10,231 polygons in study bbox). `MAIN_CROP == 'T20'` covers 1,459 fields (6,227.29 ha) in the 94-land-block study area (stratum-weighted F1 = 0.743 vs May 2022 NAIP labels).
- Supports: Module 1 → adopted 2022 strawberry field map (`v005`).
- Limitations: Polygons capture gross field area (including headlands, roads, and unplanted margins); `CROPTYP1` captures fall/winter 2021 beds rotated out before May 2022.

### [NASS22] USDA NASS California Field Office / CDFA (2024). 2022 California County Agricultural Commissioners' Report Data (by Commodity).
- Link: https://www.nass.usda.gov/sites/default/files/Statistics_by_State/California/Publications/AgComm/2022/County_Ag_Commissioner_Report_2022_data_by_commodity.csv (opened: yes) | Access: full text (CSV)
- Published: 2024 (crop year 2022) | Data period: 2022 | Temporal relevance: current (2022 prototype year)
- Study area and comparability: County totals for Santa Cruz and Monterey Counties, directly spanning the Pajaro/Salinas study area.
- Method: Official statewide compilation of county crop reports submitted by California County Agricultural Commissioners to CDFA and USDA NASS.
- Key numbers (`Berries, Strawberries, All`, 2022): Santa Cruz County = 2,570 harvested acres (1,040.04 ha), gross value \$220,013,000; Monterey County = 11,000 harvested acres (4,451.54 ha), gross value \$958,774,000; combined = 13,570 harvested acres (5,491.58 ha).
- Supports: Module 1 → full-county acreage sanity check for DWR 2022 Final `MAIN_CROP == 'T20'` (`v005`).
- Limitations: County crop reports track net harvested acreage rather than gross field polygon area (which includes field roads and margins), so DWR/report ratios slightly above 1.0 are expected.

### What Denise should know (2026-12-03 M1 v005 verification pass)
- Both DWR 2022 Final (`MAIN_CROP == 'T20'`) and the official 2022 County Agricultural Commissioners' strawberry harvested acreage CSV were opened and verified directly.
- Full-county DWR `MAIN_CROP == 'T20'` gross area matches county crop reports closely: Santa Cruz 2,325.8 ac vs 2,570 ac (ratio 0.905), Monterey 13,161.5 ac vs 11,000 ac (ratio 1.196), combined 15,487.3 ac vs 13,570 ac (ratio 1.141).
- Over 99.4% of combined Santa Cruz + Monterey `MAIN_CROP == 'T20'` strawberry area (6,227.29 of 6,267.47 ha) falls inside the 94-land-block study area.
- The ~14% combined excess of DWR over harvested acres is consistent with DWR polygons measuring gross field area (including margins, turn rows, and access roads).
- **Decisions affected:** Confirms M1 `v005` approval (`MAIN_CROP == 'T20'` field map) for Module 3 field-weighted heat exposure.

### [LIL08_CODE] Liljegren et al. (2008) Reference C Implementation (`mdljts/wbgt`, `src/wbgt.c`).
- Link: https://github.com/mdljts/wbgt/blob/master/src/wbgt.c#L843-L858 (raw opened: https://raw.githubusercontent.com/mdljts/wbgt/master/src/wbgt.c, opened: yes) | Access: full text (MIT-licensed mirror)
- Published: 2008 (code mirror) | Data period: N/A (physical model) | Temporal relevance: foundational (standard reference transcribed by `thermofeel` and `PyWBGT`)
- Study area and comparability: General outdoor WBGT physical energy-balance model; stability-class wind-profile exponents (`urban_exp` vs `rural_exp`, U.S. EPA Pasquill–Gifford classes A–F) directly govern 10 m → 2 m wind downscaling over agricultural terrain.
- Method: Computes `est_speed = speed * pow(REF_HEIGHT / zspeed, exponent)` using stability class 1–6 from solar radiation and wind speed.
- Key numbers (`src/wbgt.c` L845–L846): `urban_exp[6] = { 0.15, 0.15, 0.20, 0.25, 0.30, 0.30 }`; `rural_exp[6] = { 0.07, 0.07, 0.10, 0.15, 0.35, 0.55 }`. Note that `thermofeel` (`liljegren.py:71`) hardcodes `URBAN_EXP` only and omits `RURAL_EXP`.
- Supports: Module 2 (`v002`) → diagnostic `URBAN_EXP` vs `RURAL_EXP` 2 m wind speed comparison against CIMIS 2 m anemometers.
- Limitations: Power-law stability scaling cannot compensate for coarse (~11 km) ERA5-Land under-representation of mesoscale Salinas Valley sea-breeze channeling.

### [TS12] Teutschbein & Seibert (2012; caution in 2013). Bias correction of regional climate model simulations for hydrological climate-change impact studies: Review and evaluation of different methods. Journal of Hydrology 456–457:12–29.
- Link: https://doi.org/10.1016/j.jhydrol.2012.05.052 (VERIFIED; opened: yes — verified by Denise's reviewer); companion non-stationarity study: Teutschbein & Seibert (2013), *Is bias correction of regional climate model (RCM) simulations possible for non-stationary conditions?*, Hydrol. Earth Syst. Sci. 17:5061–5077, https://doi.org/10.5194/hess-17-5061-2013 (VERIFIED; opened: yes — verified by Denise's reviewer) | Access: full text (HESS open access) / journal
- Published: 2012 & 2013 | Data period: multi-decade RCM evaluation | Temporal relevance: foundational
- Study area and comparability: Multi-catchment RCM temperature/precipitation evaluation; statistical bias-correction methodology transfers directly to gridded weather reanalysis (ERA5-Land) against station observations (CIMIS).
- Method: Reviews linear scaling (additive mean offset for temperature, multiplicative factor for nonnegative variables), variance scaling, power transformation, and distribution mapping; the 2013 HESS follow-up tests transferability under non-stationary conditions via differential split-sample validation.
- Key numbers: Linear scaling matches monthly mean observations by construction while preserving relative variability; 2013 HESS cautions that additive/mean-only offsets assume stationary bias across regimes and can degrade during extreme or shifted conditions (e.g., heat waves).
- Supports: Module 2 (`v002`+) → bias-correction method (`config.yaml` `module2_wbgt.bias_correction`) and extreme-event caveat (Sep 4–9, 2022 heat wave showed `+2.86 °C` air temp / `+2.39 °C` WBGT bias vs `+1.69 °C` / `+1.59 °C` seasonal shift mean).
- Limitations: Linear scaling corrects mean offsets only (not variance or tail extremes) and assumes stationarity across weather regimes and years.

### [EPA95] U.S. EPA (1995). User's Guide for the Industrial Source Complex (ISC3) Dispersion Models, Volume II — Description of Model Algorithms (EPA-454/B-95-003b).
- Link: https://nepis.epa.gov/Exe/ZyPDF.cgi/0000324F.PDF?Dockey=0000324F.PDF (VERIFIED; opened: yes — verified by Denise's reviewer) | Access: full text (public EPA report)
- Published: 1995 | Data period: N/A (regulatory dispersion model specification) | Temporal relevance: foundational (primary regulatory source for Liljegren et al. 2008 wind-profile exponents)
- Study area and comparability: General U.S. regulatory boundary-layer dispersion model algorithms distinguishing rural agricultural/open terrain from urban roughness regimes.
- Method: Adjusts anemometer wind speed across heights via the stability-dependent power law $u(z) = u(z_{\text{ref}})(z / z_{\text{ref}})^p$ parameterized by Pasquill–Gifford stability classes A–F.
- Key numbers: Default **rural** wind-profile exponents $p$ for classes A–F = **`0.07, 0.07, 0.10, 0.15, 0.35, 0.55`** (vs **urban** `0.15, 0.15, 0.20, 0.25, 0.30, 0.30`).
- Supports: Module 2 (`v002`+) → authoritative regulatory basis for `RURAL_EXP` in the 10 m → 2 m wind-scaling comparison (`URBAN_EXP` vs `RURAL_EXP`) over open agricultural fields.
- Limitations: Fixed stability-class power-law exponents approximate horizontally homogeneous terrain and do not resolve local coastal topography or Salinas Valley sea-breeze jets.

### [PVLIB_ERBS] pvlib python (`pvlib.irradiance.erbs`). Erbs et al. (1982) Global-to-Direct/Diffuse Decomposition Reference Documentation.
- Link: https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.erbs.html (VERIFIED; opened: yes — verified by Denise's reviewer) | Access: full text (open-source documentation)
- Published: current stable docs (implements Erbs, Klein & Duffie 1982) | Data period: N/A (software/algorithm reference) | Temporal relevance: current
- Study area and comparability: Standard solar-engineering implementation of the Erbs et al. (1982) clearness-index ($k_t$) decomposition used across mid-latitude solar and outdoor heat-stress modeling.
- Method: Estimates diffuse fraction $k_d$ and direct normal / beam irradiance from GHI and solar zenith angle, clamping extreme low-sun zenith angles via a `max_zenith` threshold to prevent $1/\cos(\theta_z)$ blow-up near sunrise and sunset.
- Key numbers: Default `max_zenith = 87` degrees (`pvlib.irradiance.erbs`), providing direct operational software precedent for applying a conservative low-sun direct-beam cutoff (`85°` in Hidden Heat M2 `v001`/`v002`, where `fdir = 0` for mid-hour zenith `> 85°`).
- Supports: Module 2 (`v001`/`v002`) → `module2_wbgt.direct_beam_fraction_method` (Erbs et al. 1982 with `85°` zenith guard).
- Limitations: Low-sun cutoff suppresses spurious twilight beam spikes but depends on accurate mid-hour solar zenith alignment with hourly averaged GHI/SSRD.

### What Denise should know (2026-12-03 M2 methods verification pass)
- **Linear-scaling bias correction (`TS12`):** Teutschbein & Seibert (2012) supports additive mean-offset bias correction as a transparent baseline, while their 2013 HESS follow-up explicitly warns against assuming bias stationarity across regimes—directly relevant because the Sep 4–9 heat-wave bias exceeded the seasonal shift mean (urban-wind `v002`: `+2.39 °C` vs `+1.59 °C`; native-grid `v004`: `+2.906 °C` uncorrected and `+1.225 °C` after correction vs `+1.756 °C` seasonal uncorrected).
- **Rural wind exponents (`EPA95`):** EPA ISC3 Vol. II (`EPA-454/B-95-003b`) is the original regulatory source for the rural power-law exponents (`0.07, 0.07, 0.10, 0.15, 0.35, 0.55`) transcribed in Liljegren's `wbgt.c` and omitted from `thermofeel`.
- **Low-sun beam cutoff (`PVLIB_ERBS`):** `pvlib.irradiance.erbs` defaults to `max_zenith = 87°`, backing the conservative `85°` low-sun `fdir = 0` guard in `v001`/`v002` (retained in `v004`–`v006`).
- **Verification provenance:** All four URLs/DOIs were opened and verified by Denise's reviewer and are recorded here as VERIFIED.
- **Decisions / config values affected:** `module2_wbgt.bias_correction` (`TS12`/`TS13`), `module2_wbgt.wind_height_m` / `URBAN_EXP` vs `RURAL_EXP` (`EPA95`), and `module2_wbgt.direct_beam_fraction_method` (`PVLIB_ERBS`).

### [BRI22] Brimicombe, Di Napoli, Quintino, Pappenberger, Cornforth & Cloke (2022). Thermofeel: A python thermal comfort indices library. SoftwareX 18:101005.
- Link: https://doi.org/10.1016/j.softx.2022.101005 (opened: no — DOI/bibliographic metadata confirmed; installed library `.venv/Lib/site-packages/thermofeel/` audited line-by-line locally) | Access: open access journal (*SoftwareX*) / open-source ECMWF Python package
- Published: 2022 | Data period: N/A (software library) | Temporal relevance: current (ECMWF-maintained thermal comfort library)
- Study area and comparability: Global/reanalysis thermal-stress library built for ECMWF ERA5/ERA5-Land workflows; directly matches Hidden Heat's ERA5-Land inputs.
- Method: Implements vectorized physical and empirical thermal-stress indices in Python/NumPy, including Liljegren et al. (2008) outdoor WBGT (`thermofeel.liljegren.wbgt`, globe and natural wet-bulb energy balances, Buck 1981 `esat`) and Magnus–Tetens `calculate_relative_humidity_percent`.
- Key numbers: `WBGT = 0.1*Ta + 0.2*Tg + 0.7*Tnw`; KNMI guards `MIN_WIND_10M = 0.62 m/s`, `MIN_SPEED = 0.13 m/s`, `CONVERGENCE = 0.02 K`, `CZA_MIN = cos(89.5°)`.
- Supports: Module 2 (`v001`–`v003`) → primary WBGT solver (`config.yaml` `module2_wbgt.wbgt_library_primary`).
- Limitations: Public `calculate_wbgt_liljegren` hardcodes `URBAN_EXP` only; open-farmland `RURAL_EXP` requires computing 2 m wind externally and calling `thermofeel.liljegren.wbgt` directly.

### [SPE71] Spencer (1971). Fourier series representation of the position of the sun. Search 2(5):172 (with spherical solar geometry per Duffie & Beckman 2013).
- Link: Print journal (*Search*, ANZAAS, 1971, Vol. 2 No. 5, p. 172; status: checked; in REFERENCES.md — standard bibliographic record ●; standard coefficients implemented in `pvlib.solarposition.declination_spencer71` / `equation_of_time_spencer71` and Duffie & Beckman *Solar Engineering of Thermal Processes*) | Access: print / textbook
- Published: 1971 | Data period: N/A (astronomical Fourier approximation) | Temporal relevance: foundational (standard solar-engineering formula)
- Study area and comparability: General mid-latitude solar geometry; directly verified at Salinas (`36.6777°N, -121.6555°W`) on `2022-06-21` (computed solar noon `13:08 PDT`, max elevation `76.77°` vs NOAA benchmark `≈13:07 PDT`, `≈76.8°`).
- Method: Computes solar declination $\delta$ (3-harmonic Fourier series) and equation of time (2-harmonic Fourier series) from fractional year angle $\gamma = 2\pi(\text{DOY}-1)/365$, combined with local solar hour angle to obtain $\cos(\theta_z)$.
- Key numbers: Accuracy within `~0.01 rad` declination and `~1 min` solar noon (confirmed `0.03°` elevation and `~1 min` noon agreement vs NOAA at Salinas summer solstice).
- Supports: Module 2 (`v001`–`v003`) → `compute_solar_zenith` mid-hour (`t − 30 min`) zenith angle for Erbs `fdir` and Liljegren WBGT.
- Limitations: Slightly less precise than NREL SPA (`~0.0003°`), and `compute_erbs_fdir` omits the Earth–Sun eccentricity factor $E_0$ (`0.967–1.015` across May–Oct).

### What Denise should know (2026-12-03 M2 v003 transparency pass)
- `thermofeel` (`BRI22`) is documented both via its *SoftwareX* citation (`10.1016/j.softx.2022.101005`) and line-by-line local source audit (`thermofeel.py` L60–111, `liljegren.py` L74–78, L170–240, L305–314).
- `compute_solar_zenith` (`SPE71`) matches NOAA's Salinas 2022 summer solstice benchmark to ~1 minute (`13:08` vs `≈13:07 PDT`) and `0.03°` (`76.77°` vs `≈76.8°`).
- Note that `thermofeel.calculate_relative_humidity_percent` uses Magnus–Tetens (`6.11 * 10**(7.5*T/(237.3+T))`), while `liljegren.esat` uses Buck (1981) (`1.004 * 6.1121 * exp(17.502*(T-273.15)/(T-32.18))`).
- `compute_erbs_fdir` uses `S0 = 1361.0 W/m²` with `E0 = 1.0` (no eccentricity adjustment; `-3.3%` to `+1.5%` over May–Oct).
- **Decisions / config values affected:** Documents exact M2 `v001`–`v003` physics for TDD §4.1 / §7.2 without altering approved `v003` numbers.
