# Hidden Heat: literature review

Entries follow .agents/rules/literature-review.md. Seed list = sources already cited in TDD Draft 2. The agent verifies each one (opens the link, fills in the format) before adding new sources.

## Seed list (to verify and expand into full entries)
| ID | Source | Supports | Verified? |
|---|---|---|---|
| PAR25 | Parajuli et al. (2025). Heat-related rest-break recommendations for farmworkers in California based on WBGT. Communications Earth & Environment 6:359 | M3, Background | no |
| PAR26 | Parajuli et al. (2026). High-resolution modeling of WBGT … southern California. GeoHealth, doi:10.1029/2025GH001604 | M2, M3 | no |
| PAR24 | Parajuli et al. (2024). Impact of irrigation on farmworker heat stress … Communications Earth & Environment 5:787 | M2 | no |
| KH22 | Kong & Huber (2022). Explicit calculations of WBGT compared with approximations. Earth's Future 10(3) | M2 | no |
| LIL08 | Liljegren et al. (2008). Modeling WBGT using standard meteorological measurements. JOEH 5(10):645–655 | M2 | no |
| NIOSH16 | NIOSH (2016). Criteria for a recommended standard: heat and hot environments. Pub. 2016-106 | M3 | no |
| BER23 | Bernard, Flach & Ashley (2023). Time-weighted averaging in WBGT-based exposure assessment. Ann. Work Expo. Health 67(3) | M3 (rest minutes) | no |
| TUS18 | Tustin et al. (2018). Evaluation of occupational exposure limits for heat stress in outdoor workers. MMWR 67(26) | Background | no |
| LAN21 | Langer et al. (2021). Are Cal/OSHA regulations protecting farmworkers …? JOEM | Background, M3 | no |
| BRO25 | Brown et al. (2025). AlphaEarth Foundations. arXiv:2507.22291 | M1 | no |
| NAR26 | Narimani, Pourreza & Farajpoor (2026). Mapping tomato cropping systems … AlphaEarth. arXiv:2605.21804 | M1 | no |
| HAR26 | Harvesting AlphaEarth: benchmarking … agricultural tasks (2026). arXiv:2601.00857 | M1 | no (UNVERIFIED) |
| OLO14 | Olofsson et al. (2014). Good practices for estimating area and assessing accuracy. RSE 148:42–57 | M1 | no (UNVERIFIED) |
| BOR11 | Boryan et al. (2011). Monitoring US agriculture: NASS CDL program. Geocarto Int. | M1 (CDL confidence) | no (UNVERIFIED) |
| ROB17 | Roberts et al. (2017). Cross-validation strategies for data with spatial structure. Ecography 40:913–929 | M1 (Block CV) | no (UNVERIFIED) |
| BOL22 | Bolda et al. (2022). Sample Costs to Produce and Harvest Strawberries, Central Coast. UCCE | M1 (Min patch size) | no (UNVERIFIED) |
| GEE_EMB | Google. Supervised classification with Satellite Embedding dataset (Community tutorial) | M1 (kNN parameter) | no (UNVERIFIED) |
| BEL16 | Belgiu & Drăguţ (2016). Random forest in remote sensing. ISPRS J. Photogramm. 114:24–31 | M1 (RF trees) | no (UNVERIFIED) |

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
