# Hidden Heat (GIST 250): Presentation References, Citation Map & AI Disclosure

Compiled strictly from `docs/LIT_REVIEW.md`, `config.yaml`, `PROJECT_BRIEF.md` — condensed TDD Draft 2 used to start the agent (not public; the Technical Design Document is submitted separately for GIST 250), `logs/PROCESS_REPORT.md`, `requirements.txt`, and source code comments in `src/`. No authors, years, volumes, pages, DOIs, or URLs were added beyond what is recorded in the repository. Items not marked verified in `docs/LIT_REVIEW.md` or missing bibliographic fields are explicitly tagged `[UNVERIFIED: ...]`.

---

## 1. Reference List (APA 7)

### A) Regulations & Standards

- California Division of Occupational Safety and Health (Cal/OSHA). (n.d.). *Heat illness prevention in outdoor places of employment* (Title 8, California Code of Regulations, § 3395; incl. § 3395(e) high-heat procedures; AB 2243 revised draft, Aug 2026 noted as swappable). `[UNVERIFIED: not verified in LIT_REVIEW.md; missing adoption/revision year and official URL]`
- California Industrial Welfare Commission (IWC). (2001). *Wage Order No. 14-2001: Regulating wages, hours and working conditions in the agricultural occupations*, Section 12 (Title 8, California Code of Regulations, § 11140). `[UNVERIFIED: not verified in LIT_REVIEW.md; missing official URL]`
- National Institute for Occupational Safety and Health (NIOSH). (2016). *Criteria for a recommended standard: Occupational exposure to heat and hot environments* (DHHS [NIOSH] Publication No. 2016-106). `[UNVERIFIED: not verified in LIT_REVIEW.md; missing full title confirmation, authors, and official URL/DOI]`
- Occupational Safety and Health Administration (OSHA). (n.d.). *Heat — Heat hazard recognition / workload metabolic rate table*. https://www.osha.gov/heat-exposure/hazards `[UNVERIFIED: not verified in LIT_REVIEW.md; missing publication/revision year and exact page title]`
- U.S. Environmental Protection Agency (U.S. EPA). (1995). *User's guide for the Industrial Source Complex (ISC3) dispersion models, Volume II — Description of model algorithms* (EPA-454/B-95-003b). https://nepis.epa.gov/Exe/ZyPDF.cgi/0000324F.PDF?Dockey=0000324F.PDF *(VERIFIED in LIT_REVIEW.md `[EPA95]`; opened by Denise's reviewer)*

### B) Heat-Stress Science & WBGT

- Bernard, Flach, & Ashley. (2023). Time-weighted averaging in WBGT-based exposure assessment. *Annals of Work Exposures and Health*, *67*(3). https://doi.org/10.1093/annweh/wxac083 `[UNVERIFIED: not verified in LIT_REVIEW.md; missing author initials and page numbers]`
- Kong, & Huber. (2022). Explicit calculations of WBGT compared with approximations. *Earth's Future*, *10*(3). https://doi.org/10.1029/2021EF002334 `[UNVERIFIED: not verified in LIT_REVIEW.md; missing author initials and article number]`
- Langer et al. (2021). Are Cal/OSHA regulations protecting farmworkers …? *Journal of Occupational and Environmental Medicine (JOEM)*. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, volume/issue/pages, and DOI/URL]`
- Liljegren et al. (2008). Modeling WBGT using standard meteorological measurements. *Journal of Occupational and Environmental Hygiene (JOEH)*, *5*(10), 645–655. https://doi.org/10.1080/15459620802310770 `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors and author initials]`
- Parajuli et al. (2024). Impact of irrigation on farmworker heat stress … *Communications Earth & Environment*, *5*, 787. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, and DOI/URL]`
- Parajuli et al. (2025). Heat-related rest-break recommendations for farmworkers in California based on WBGT. *Communications Earth & Environment*, *6*, 359. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors and DOI/URL]`
- Parajuli et al. (2026). High-resolution modeling of WBGT … southern California. *GeoHealth*. https://doi.org/10.1029/2025GH001604 `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, and volume/issue/article number]`
- Tustin et al. (2018). Evaluation of occupational exposure limits for heat stress in outdoor workers. *Morbidity and Mortality Weekly Report (MMWR)*, *67*(26). `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, page numbers, and DOI/URL]`

### C) Solar, Wind & Bias-Correction Methods

- Buck. (1981). *Saturation vapour pressure over liquid water* (cited inside `thermofeel/liljegren.py` line 75). `[UNVERIFIED: not in LIT_REVIEW.md; missing author initials, title, journal, volume/pages, and DOI/URL]`
- Duffie, & Beckman. (2013). *Solar engineering of thermal processes*. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing author initials, edition, publisher, and DOI/URL]`
- Erbs, Klein, & Duffie. (1982). *Global-to-direct/diffuse solar irradiance decomposition*. `[UNVERIFIED: original 1982 paper not opened; missing author initials, title, journal, volume/pages, and DOI — low-sun cutoff software precedent verified via pvlib below]`
- Liljegren et al. (2008). *WBGT reference C implementation (`mdljts/wbgt`, `src/wbgt.c`, lines 843–858)* [Source code mirror]. GitHub. https://github.com/mdljts/wbgt/blob/master/src/wbgt.c#L843-L858 *(VERIFIED in LIT_REVIEW.md `[LIL08_CODE]`; raw file opened directly)*
- pvlib python. (n.d.). *`pvlib.irradiance.erbs` — Erbs et al. (1982) decomposition documentation* [Software documentation]. Read the Docs. https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.erbs.html *(VERIFIED in LIT_REVIEW.md `[PVLIB_ERBS]`; opened by Denise's reviewer; note: missing documentation release version/year)*
- Spencer. (1971). Fourier series representation of the position of the sun. *Search*, *2*(5), 172. `[UNVERIFIED: original print PDF not opened in LIT_REVIEW.md; missing author initials and DOI/URL]`
- Teutschbein, & Seibert. (2012). Bias correction of regional climate model simulations for hydrological climate-change impact studies: Review and evaluation of different methods. *Journal of Hydrology*, *456–457*, 12–29. https://doi.org/10.1016/j.jhydrol.2012.05.052 *(VERIFIED in LIT_REVIEW.md `[TS12]`; opened by Denise's reviewer; `[UNVERIFIED: missing author initials in repo]`)*
- Teutschbein, & Seibert. (2013). Is bias correction of regional climate model (RCM) simulations possible for non-stationary conditions? *Hydrology and Earth System Sciences*, *17*, 5061–5077. https://doi.org/10.5194/hess-17-5061-2013 *(VERIFIED in LIT_REVIEW.md `[TS12]`; opened by Denise's reviewer; `[UNVERIFIED: missing author initials in repo]`)*

### D) Accuracy Assessment & Retired Crop-Mapping Methods (TDD §6)

- Belgiu, & Drăguţ. (2016). Random forest in remote sensing. *ISPRS Journal of Photogrammetry and Remote Sensing*, *114*, 24–31. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing author initials, full title, and DOI/URL]`
- Bolda et al. (2022). *Sample costs to produce and harvest strawberries, Central Coast*. University of California Cooperative Extension (UCCE). `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors and URL]`
- Boryan et al. (2011). Monitoring US agriculture: NASS CDL program. *Geocarto International*. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, volume/pages, and DOI/URL]`
- Brown et al. (2025). *AlphaEarth Foundations*. arXiv:2507.22291. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, and URL]`
- Google. (n.d.). *Supervised classification with Satellite Embedding dataset* [Community tutorial]. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing year and URL]`
- *Harvesting AlphaEarth: Benchmarking … agricultural tasks*. (2026). arXiv:2601.00857. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing authors, full title, and URL]`
- Narimani, Pourreza, & Farajpoor. (2026). *Mapping tomato cropping systems … AlphaEarth*. arXiv:2605.21804. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing author initials, full title, and URL]`
- Olofsson et al. (2014). Good practices for estimating area and assessing accuracy. *Remote Sensing of Environment*, *148*, 42–57. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, and DOI/URL]`
- Roberts et al. (2017). Cross-validation strategies for data with spatial structure. *Ecography*, *40*, 913–929. `[UNVERIFIED: not verified in LIT_REVIEW.md; missing co-authors, full title, and DOI/URL]`

### E) Data Products

- California Department of Water Resources (DWR), & Land IQ. (2024). *Statewide Crop Mapping 2022 (Final)* (`i15_Crop_Mapping_2022/MapServer/0`) & *Modified Standard Land Use Legend (December 2022)* [Geospatial dataset & legend PDF]. California Natural Resources Agency Open Data Portal. https://utility.arcgis.com/usrsvcs/servers/8b0555ad7cb14dcab66901925427228a/rest/services/Planning/i15_Crop_Mapping_2022/MapServer/0 and https://data.cnra.ca.gov/dataset/6c3d65e3-35bb-49e1-a51e-49d5a2cf09a9/resource/45f97e11-3192-4549-8385-5317f948e0e6/download/modified-standard-land-use-legend-december-2022.pdf *(VERIFIED in LIT_REVIEW.md `[DWR22]`; opened directly)*
- California Department of Water Resources (DWR). (2026). *California Irrigation Management Information System (CIMIS) Web API — StationWeb (Stations 209, 129, 19, 116, 214)* [Meteorological station dataset]. https://cimis.water.ca.gov/web-api/rest-api/latest and https://et.water.ca.gov/StationWeb/GetDataByStationNumber `[UNVERIFIED: not listed as a formal LIT_REVIEW.md entry; live May 19, 2026 API docs & endpoints opened directly in M2 v002]`
- European Centre for Medium-Range Weather Forecasts (ECMWF). (n.d.). *ERA5-Land Hourly* (`ECMWF/ERA5_LAND/HOURLY`) [Reanalysis dataset via Google Earth Engine]. `[UNVERIFIED: not listed in LIT_REVIEW.md; missing publication year, citation/DOI, and catalog URL]`
- European Space Agency (ESA). (n.d.). *ESA WorldCover v200* (`ESA/WorldCover/v200`) [Land cover dataset via Google Earth Engine]. `[UNVERIFIED: not listed in LIT_REVIEW.md; missing authors, year, and DOI/URL]`
- Google. (n.d.). *Satellite Embedding Dataset V1 Annual / AlphaEarth* (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`) [Dataset via Google Earth Engine; retired in M1 v004]. `[UNVERIFIED: not listed as verified LIT_REVIEW.md entry; missing year and catalog URL]`
- U.S. Census Bureau. (2018; n.d.). *TIGER/Line Counties 2018* (`TIGER/2018/Counties`) & *TIGERweb Places (`Places_CouSub_ConCity_SubMCD`, Layers 4 & 5)* [Geospatial reference layers]. https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer `[UNVERIFIED: not listed in LIT_REVIEW.md; missing TIGERweb release year and Counties catalog URL]`
- USDA Farm Service Agency (FSA). (2022). *National Agriculture Imagery Program (NAIP) Digital Ortho Quarter Quads* (`USDA/NAIP/DOQQ`, 2022 imagery acquired May 14–19, 2022) [Aerial imagery via Google Earth Engine]. `[UNVERIFIED: not listed in LIT_REVIEW.md; missing dataset DOI/URL]`
- USDA National Agricultural Statistics Service (NASS). (2022). *Cropland Data Layer (CDL)* (`USDA/NASS/CDL`) [Dataset via Google Earth Engine]. `[UNVERIFIED: not listed as verified LIT_REVIEW.md entry; missing dataset DOI/URL]`
- USDA NASS California Field Office, & California Department of Food and Agriculture (CDFA). (2024). *2022 California County Agricultural Commissioners' Report Data (by Commodity)* [CSV dataset]. https://www.nass.usda.gov/sites/default/files/Statistics_by_State/California/Publications/AgComm/2022/County_Ag_Commissioner_Report_2022_data_by_commodity.csv *(VERIFIED in LIT_REVIEW.md `[NASS22]`; opened directly)*

### F) Software

- Brimicombe, C., Di Napoli, C., Quintino, T., Pappenberger, F., Cornforth, R., & Cloke, H. L. (2022). Thermofeel: A python thermal comfort indices library (`thermofeel` v2.2.0). *SoftwareX*, *18*, 101005. https://doi.org/10.1016/j.softx.2022.101005 `[UNVERIFIED: SoftwareX PDF not opened in LIT_REVIEW.md; DOI metadata confirmed and installed v2.2.0 package audited locally]`
- Google. (n.d.). *Google Earth Engine* (`earthengine-api` v1.5.4; Code Editor) [Geospatial cloud platform]. `[UNVERIFIED: not listed in LIT_REVIEW.md; missing Gorelick et al. citation and URL]`
- Kong, & Huber. (n.d.). *PyWBGT* [Python software; deferred to Colab for M2 cross-check]. GitHub. https://github.com/QINQINKONG/PyWBGT `[UNVERIFIED: deferred to Colab; missing year and version]`
- Python 3.12.10 scientific & geospatial ecosystem (`geemap` 0.35.3, `geopandas` 1.0.1, `pandas` 2.2.3, `pyarrow` 18.1.0, `scikit-learn` 1.6.1, `xarray` 2024.11.0, `xee` 0.0.19, `requests` 2.32.3, `pyyaml` 6.0.2, `python-dotenv` 1.0.1, `matplotlib`, `numpy`, `pyproj`, `shapely`). `[UNVERIFIED: not listed in LIT_REVIEW.md; missing individual package citations and URLs]`

### G) AI Tools

- Google. (2026). *Antigravity / Gemini (Gemini 3.8 Flash; Gemini 4)* [Large language model]. `[UNVERIFIED: official product URL not recorded in repo]`
- Anthropic. (2026). *Claude* [Large language model]. `[UNVERIFIED: official URL and specific model version not recorded in repo]`

---

## 2. In-Text Citation Map (Claim Traceability)

| Short In-Text Citation | Module | Exact Claim Supported |
|---|---|---|
| DWR & Land IQ (2024) | M1 | Final 2022 strawberry field map (`MAIN_CROP == T20`, verified via Dec 2022 Legend p. 4; 1,459 fields, 6,227 ha in study area) |
| USDA NASS & CDFA (2024) | M1 | 2022 county crop report strawberry harvested acres (Santa Cruz 2,570 ac; Monterey 11,000 ac) for full-county DWR gross-area check |
| Olofsson et al. (2014) `[UNVERIFIED]` | M1 | Stratum-weighted accuracy assessment and area-adjusted strawberry estimate (3,434 ha, 95% CI [2,066, 4,802]) |
| Brown et al. (2025); Boryan et al. (2011); Roberts et al. (2017); Belgiu & Drăguţ (2016); Bolda et al. (2022) `[UNVERIFIED]` | M1 | Spatial-block CV, CDL/AlphaEarth kNN & RF prototype design (retired in M1 v004 after test F1 <= 0.31, TDD §6) |
| ESA WorldCover v200; U.S. Census TIGERweb `[UNVERIFIED]` | M1, M2 | Open-ocean Monterey Bay shoreline distance (excluding sloughs/harbors), 14 >90%-water block exclusion, and auditable place labels |
| ECMWF ERA5-Land Hourly `[UNVERIFIED]` | M2 | 2022–2023 hourly meteorological inputs (`t2m`, `d2m`, `u10/v10`, `sp`, de-accumulated hourly `ssrd`) across 23 valid native 0.1° pixels (13 shifted cells in frozen `v003` presentation) |
| DWR CIMIS (2026) | M2 | Ground-truth hourly metric weather at 4 active stations (209, 129, 116, 214; #19 disconnected 2019) over irrigated grass |
| Liljegren et al. (2008); Brimicombe et al. (2022) `[UNVERIFIED]` | M2 | Physical energy-balance outdoor WBGT (`0.1 Ta + 0.2 Tg + 0.7 Tnw`) solved via `thermofeel.liljegren.wbgt` (Buck 1981 `esat`) |
| U.S. EPA (1995); Liljegren et al. (2008) `wbgt.c` (`LIL08_CODE`) | M2 | Pasquill–Gifford rural wind-profile power-law exponents (`0.07, 0.07, 0.10, 0.15, 0.35, 0.55`) for 10 m → 2 m farmland wind scaling |
| Spencer (1971) `[UNVERIFIED]`; Duffie & Beckman (2013) `[UNVERIFIED]` | M2 | Mid-hour (`t − 30 min`) solar zenith geometry (checked against NOAA Salinas solstice: 13:08 PDT, 76.77°) |
| Erbs et al. (1982) `[UNVERIFIED]`; pvlib `erbs` (`PVLIB_ERBS`) | M2 | Direct-beam fraction (`fdir`) decomposition and software precedent (`max_zenith = 87°`) for the 85° low-sun `fdir = 0` cutoff |
| Teutschbein & Seibert (2012, 2013) | M2 | `month × local_hour` additive linear-scaling bias correction and non-stationarity caveat (`+1.225 °C` Sep 4–9, 2022 `v004` heat-wave WBGT residual; `+0.622 °C` Oct 3–8, 2023; `+0.9 °C` in frozen `v003`) |
| Parajuli et al. (2024, 2025, 2026); Kong & Huber (2022); Tustin et al. (2018); Langer et al. (2021) `[UNVERIFIED]` | Background, M2, M3 | Regional California farmworker WBGT context (Imperial/Coachella baseline), irrigation microclimate effects, and Cal/OSHA protection gap |
| NIOSH (2016) `[UNVERIFIED]` | M3 | Acclimatized REL (`56.7 − 11.5·log10(M)`) and unacclimatized RAL (`59.9 − 14.1·log10(M)`) WBGT exposure limit equations |
| OSHA workload table `[UNVERIFIED]` | M3 | Metabolic work rates: `300 W` (moderate: picking fruit/vegetables — headline), `415 W` (heavy — upper end), `115 W` (rest sitting) |
| Bernard, Flach, & Ashley (2023) `[UNVERIFIED]` | M3 | 1-hour time-weighted average (TWA) metabolic work/rest fraction formula (`rest = 60·(1 − f)`) |
| Cal/OSHA 8 CCR §3395 `[UNVERIFIED]` | M3 | High-heat trigger (`>= 35.0 °C` / `95 °F`), nominal cool-down (`5 min/triggered h`), and net additional rest (`10 min` at end of hour 8) |
| California IWC Order 14-2001 §12 `[UNVERIFIED]` | M3 | Agricultural baseline paid rest (`10 min` per `4 h` worked → `20 min/day` in 9-h shift window, meal period excluded) |

---

## 3. AI Disclosure Statement

This project was executed using a human-coordinated agentic workflow documented across 14 stage entries in `logs/PROCESS_REPORT.md`. **Google Antigravity (Gemini 3.8 Flash and Gemini 4)** wrote, ran, and debugged the Python, Earth Engine, and Code Editor pipeline—including 24 logged technical self-corrections across API migrations, spatial projection and area checks, unit tests, independent reconciliation, and figure layout QA—under a strict plan-before-build approval loop. **Anthropic Claude** assisted the project coordinator as an independent design and methodological reviewer, including opening and verifying external methodological references (Teutschbein & Seibert 2012/2013, EPA ISC3 Vol. II, and `pvlib.irradiance.erbs`) and stress-testing model framing and reconciliation guardrails. **Denise (project coordinator)** authored the Technical Design Document and module prompts, hand-labeled all 260 blind NAIP validation points, made all major scientific decisions (retiring AlphaEarth/CDL for DWR 2022 Final `MAIN_CROP == T20`, setting the pre-locked `±1.0 °C` CIMIS STOP rule, switching to `RURAL_EXP` and `[min, max]` range framing, and defining the IWC Order 14 + Cal/OSHA §3395 baseline gap), and audited every checkpoint and output.
