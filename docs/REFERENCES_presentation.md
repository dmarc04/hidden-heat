# Hidden Heat (GIST 250): Presentation References, Citation Map & AI Disclosure

> Slide-deck version; final checked list: [docs/REFERENCES.md](REFERENCES.md).

Compiled from the project documentation and source comments for the presentation slide deck. Bibliographic entries below are copied verbatim from the checked list in [docs/REFERENCES.md](REFERENCES.md) (✔ = checked against the publisher or index page; ● = standard bibliographic record, completed from the known publication).

---

## 1. Reference List (APA 7)

### A) Regulations & Standards

- California Code of Regulations, Title 8, § 3395. *Heat illness prevention in outdoor places of employment.* https://www.dir.ca.gov/title8/3395.html ●
- Industrial Welfare Commission. (2001). *Order No. 14-2001 regulating wages, hours and working conditions in the agricultural occupations* (Section 12, Rest periods). https://www.dir.ca.gov/iwc/IWCArticle14.pdf ●
- Jacklitsch, B., Williams, W. J., Musolin, K., Coca, A., Kim, J.-H., & Turner, N. (2016). *NIOSH criteria for a recommended standard: Occupational exposure to heat and hot environments* (DHHS [NIOSH] Publication No. 2016-106). National Institute for Occupational Safety and Health. https://www.cdc.gov/niosh/docs/2016-106/ ●
- Occupational Safety and Health Administration. (n.d.). *Heat: Hazard recognition* [Workload/metabolic rate table]. Retrieved December 2026, from https://www.osha.gov/heat-exposure/hazards ●
- U.S. Environmental Protection Agency. (1995). *User's guide for the Industrial Source Complex (ISC3) dispersion models, Volume II: Description of model algorithms* (EPA-454/B-95-003b). ✔

### B) Heat-Stress Science & WBGT

- Bernard, T. E., Flach, J. W., & Ashley, C. D. (2023). Group outcomes for time-weighted averaging in WBGT-based heat stress exposure assessment. *Annals of Work Exposures and Health, 67*(3), 345–353. https://doi.org/10.1093/annweh/wxac083 ✔
- Kong, Q., & Huber, M. (2022). Explicit calculations of wet-bulb globe temperature compared with approximations and why it matters for labor productivity. *Earth's Future, 10*(3), e2021EF002334. https://doi.org/10.1029/2021EF002334 ✔
- Langer, C. E., Mitchell, D. C., Armitage, T. L., Moyce, S. C., Tancredi, D. J., Castro, J., Vega-Arroyo, A. J., Bennett, D. H., & Schenker, M. B. (2021). Are Cal/OSHA regulations protecting farmworkers in California from heat-related illness? *Journal of Occupational and Environmental Medicine, 63*(6), 532–539. https://pmc.ncbi.nlm.nih.gov/articles/PMC8893044 ✔
- Liljegren, J. C., Carhart, R. A., Lawday, P., Tschopp, S., & Sharp, R. (2008). Modeling the wet bulb globe temperature using standard meteorological measurements. *Journal of Occupational and Environmental Hygiene, 5*(10), 645–655. https://doi.org/10.1080/15459620802310770 ✔
- Parajuli, S. P., Biggs, T., de Sales, F., Zavala Perez, M. A., He, C., Jones, C., Thompson, C., Lopez Galvez, N., Ciborowski, H., Quintino, T., Di Napoli, C., Montazar, A., Hosseini Yazdi, T., & Soucier, M. (2024). Impact of irrigation on farmworkers' heat stress in California differs by season and during the day and night. *Communications Earth & Environment, 5*, 787. https://doi.org/10.1038/s43247-024-01959-7 ✔
- Parajuli, S. P., Biggs, T., Lopez Galvez, N., Quintana, P., Ciborowski, H., De Sales, F., Zavala Perez, M. A., Jones, C., Thompson, C., Hurtado-Gonzalez, S., Madonia, S., & Shen, S. S. P. (2025). Heat-related rest-break recommendations for farmworkers in California based on wet-bulb globe temperature. *Communications Earth & Environment, 6*. https://doi.org/10.1038/s43247-025-02327-9 ✔
- Parajuli, S. P., Biggs, T., Monteverde, C., Ciborowski, H., Lopez Galvez, N., Quintana, P. J. E., De Sales, F., Zavala Perez, M. A., Thompson, C., & Jones, C. (2026). High-resolution modeling of wet bulb globe temperature reveals substantial heat risks across crops and work shifts among agricultural workers in Southern California. *GeoHealth, 10*(7), e2025GH001604. https://doi.org/10.1029/2025GH001604 ✔
- Tustin, A. W., Lamson, G. E., Jacklitsch, B. L., Thomas, R. J., Arbury, S. B., Cannon, D. L., Gonzales, R. G., & Hodgson, M. J. (2018). Evaluation of occupational exposure limits for heat stress in outdoor workers — United States, 2011–2016. *MMWR Morbidity and Mortality Weekly Report, 67*(26), 733–737. https://doi.org/10.15585/mmwr.mm6726a1 ✔

### C) Solar, Wind & Bias-Correction Methods

- Buck, A. L. (1981). New equations for computing vapor pressure and enhancement factor. *Journal of Applied Meteorology, 20*(12), 1527–1532. ● (used inside thermofeel's Liljegren solver)
- Duffie, J. A., & Beckman, W. A. (2013). *Solar engineering of thermal processes* (4th ed.). Wiley. ●
- Erbs, D. G., Klein, S. A., & Duffie, J. A. (1982). Estimation of the diffuse radiation fraction for hourly, daily and monthly-average global radiation. *Solar Energy, 28*(4), 293–302. https://doi.org/10.1016/0038-092X(82)90302-4 ✔
- Liljegren, J. C. (2008). *WBGT reference C implementation* (wbgt.c, rural/urban wind exponents) [Source code mirror]. GitHub. https://github.com/mdljts/wbgt ✔
- pvlib python. (n.d.). *pvlib.irradiance.erbs* [Software documentation]. https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.erbs.html ✔
- Spencer, J. W. (1971). Fourier series representation of the position of the sun. *Search, 2*(5), 172. ●
- Teutschbein, C., & Seibert, J. (2012). Bias correction of regional climate model simulations for hydrological climate-change impact studies: Review and evaluation of different methods. *Journal of Hydrology, 456–457*, 12–29. https://doi.org/10.1016/j.jhydrol.2012.05.052 ✔
- Teutschbein, C., & Seibert, J. (2013). Is bias correction of regional climate model (RCM) simulations possible for non-stationary conditions? *Hydrology and Earth System Sciences, 17*, 5061–5077. https://doi.org/10.5194/hess-17-5061-2013 ✔

### D) Accuracy Assessment & Retired Crop-Mapping Methods (TDD §6)

- Belgiu, M., & Drăguţ, L. (2016). Random forest in remote sensing: A review of applications and future directions. *ISPRS Journal of Photogrammetry and Remote Sensing, 114*, 24–31. https://doi.org/10.1016/j.isprsjprs.2016.01.011 ●
- Boryan, C., Yang, Z., Mueller, R., & Craig, M. (2011). Monitoring US agriculture: The US Department of Agriculture, National Agricultural Statistics Service, Cropland Data Layer Program. *Geocarto International, 26*(5), 341–358. https://doi.org/10.1080/10106049.2011.562309 ●
- Brown, C. F., Kazmierski, M. R., Pasquarella, V. J., Rucklidge, W. J., Samsikova, M., Zhang, C., Shelhamer, E., Lahera, E., Wiles, O., Ilyushchenko, S., Gorelick, N., Zhang, L. L., Alj, S., Schechter, E., Askay, S., Guinan, O., Moore, R., Boukouvalas, A., & Kohli, P. (2025). *AlphaEarth Foundations: An embedding field model for accurate and efficient global mapping from sparse label data* (arXiv:2507.22291). arXiv. https://arxiv.org/abs/2507.22291 ✔
- Olofsson, P., Foody, G. M., Herold, M., Stehman, S. V., Woodcock, C. E., & Wulder, M. A. (2014). Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment, 148*, 42–57. https://doi.org/10.1016/j.rse.2014.02.015 ✔
- Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., Hauenstein, S., Lahoz-Monfort, J. J., Schröder, B., Thuiller, W., Warton, D. I., Wintle, B. A., Hartig, F., & Dormann, C. F. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography, 40*(8), 913–929. https://doi.org/10.1111/ecog.02881 ●
- *Considered in early seed list (`docs/LIT_REVIEW.md`) but not cited (see [docs/REFERENCES.md](REFERENCES.md)):* "Harvesting AlphaEarth: benchmarking … agricultural tasks" (arXiv:2601.00857) — not checked; not cited; Narimani, Pourreza & Farajpoor (2026), arXiv:2605.21804 — not checked; not cited; Bolda et al. (2022), UC cost study — not cited; source study unconfirmed; Google Earth Engine "Supervised classification with Satellite Embedding" community tutorial — web tutorial; URL only.

### E) Data Products

- California Department of Water Resources & Land IQ. (2024). *Statewide crop mapping 2022 (Final)* and *Modified standard land use legend (December 2022)* [Data set]. California Natural Resources Agency Open Data. https://data.cnra.ca.gov ✔
- California Department of Water Resources. (2026). *California Irrigation Management Information System (CIMIS): Hourly data, stations 116, 129, 209, 214* [Data set]. https://cimis.water.ca.gov ✔
- Muñoz-Sabater, J., Dutra, E., Agustí-Panareda, A., Albergel, C., Arduini, G., Balsamo, G., Boussetta, S., Choulga, M., Harrigan, S., Hersbach, H., Martens, B., Miralles, D. G., Piles, M., Rodríguez-Fernández, N. J., Zsoter, E., Buontempo, C., & Thépaut, J.-N. (2021). ERA5-Land: A state-of-the-art global reanalysis dataset for land applications. *Earth System Science Data, 13*, 4349–4383. https://doi.org/10.5194/essd-13-4349-2021 ● (accessed as ECMWF/ERA5_LAND/HOURLY in Google Earth Engine)
- Google. (2025). *Satellite Embedding V1 annual* (GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL) [Data set]. Google Earth Engine Data Catalog. ● (cite with Brown et al., 2025)
- USDA Farm Service Agency. (2022). *National Agriculture Imagery Program (NAIP)* (USDA/NAIP/DOQQ; imagery flown May 14–19, 2022) [Data set]. Google Earth Engine Data Catalog. ●
- USDA National Agricultural Statistics Service. (2022). *Cropland Data Layer* (USDA/NASS/CDL) [Data set]. https://www.nass.usda.gov/Research_and_Science/Cropland/ ● (cite with Boryan et al., 2011)
- USDA NASS California Field Office & California Department of Food and Agriculture. (2024). *2022 California county agricultural commissioners' report data* [Data set]. ✔
- Zanaga, D., et al. (2022). *ESA WorldCover 10 m 2021 v200* [Data set]. Zenodo. https://doi.org/10.5281/zenodo.7254221 ●
- U.S. Census Bureau. (2018). *TIGER/Line counties* (TIGER/2018/Counties) [Data set]. ●
- U.S. Census Bureau *TIGERweb Places* (`Places_CouSub_ConCity_SubMCD`, Layers 4 & 5) — map labels; see [ATTRIBUTIONS.md](../ATTRIBUTIONS.md).

### F) Software

- Brimicombe, C., Di Napoli, C., Quintino, T., Pappenberger, F., Cornforth, R., & Cloke, H. L. (2022). Thermofeel: A python thermal comfort indices library. *SoftwareX, 18*, 101005. https://doi.org/10.1016/j.softx.2022.101005 ✔ (v2.2.0 used)
- Gorelick, N., Hancher, M., Dixon, M., Ilyushchenko, S., Thau, D., & Moore, R. (2017). Google Earth Engine: Planetary-scale geospatial analysis for everyone. *Remote Sensing of Environment, 202*, 18–27. https://doi.org/10.1016/j.rse.2017.06.031 ●
- Kong, & Huber. *PyWBGT* (https://github.com/QINQINKONG/PyWBGT) — not used; cross-check not run (limitation).
- Python 3.12 with geemap, geopandas, pandas, xarray, scikit-learn, matplotlib and numpy (versions in requirements files). *(see [ATTRIBUTIONS.md](../ATTRIBUTIONS.md))*

### G) AI Tools

- Google. (2026). *Antigravity / Gemini (Gemini 3.8 Flash; Gemini 4)* [Large language model]. *(model versions: see final TDD AI disclosure)*
- Anthropic. (2026). *Claude* [Large language model]. *(model versions: see final TDD AI disclosure)*

---

## 2. In-Text Citation Map (Claim Traceability)

| Short In-Text Citation | Module | Exact Claim Supported |
|---|---|---|
| DWR & Land IQ (2024) | M1 | Final 2022 strawberry field map (`MAIN_CROP == T20`, verified via Dec 2022 Legend p. 4; 1,459 fields, 6,227 ha in study area) |
| USDA NASS & CDFA (2024) | M1 | 2022 county crop report strawberry harvested acres (Santa Cruz 2,570 ac; Monterey 11,000 ac) for full-county DWR gross-area check |
| Olofsson et al. (2014) | M1 | Stratum-weighted accuracy assessment and area-adjusted strawberry estimate (3,434 ha, 95% CI [2,066, 4,802]) |
| Brown et al. (2025); Boryan et al. (2011); Roberts et al. (2017); Belgiu & Drăguţ (2016) | M1 | Spatial-block CV, CDL/AlphaEarth kNN & RF prototype design (retired in M1 v004 after test F1 <= 0.31, TDD §6) |
| Zanaga et al. (2022) / ESA WorldCover v200; U.S. Census TIGER/Line & TIGERweb | M1, M2 | Open-ocean Monterey Bay shoreline distance (excluding sloughs/harbors), 14 >90%-water block exclusion, and auditable place labels |
| Muñoz-Sabater et al. (2021) / ECMWF ERA5-Land Hourly | M2 | 2022–2023 hourly meteorological inputs (`t2m`, `d2m`, `u10/v10`, `sp`, de-accumulated hourly `ssrd`) across 23 valid native 0.1° pixels (13 shifted cells in frozen `v003` presentation) |
| DWR CIMIS (2026) | M2 | Ground-truth hourly metric weather at 4 active stations (209, 129, 116, 214; #19 disconnected 2019) over irrigated grass |
| Liljegren et al. (2008); Brimicombe et al. (2022) | M2 | Physical energy-balance outdoor WBGT (`0.1 Ta + 0.2 Tg + 0.7 Tnw`) solved via `thermofeel.liljegren.wbgt` (Buck 1981 `esat`) |
| U.S. EPA (1995); Liljegren (2008) `wbgt.c` (`LIL08_CODE`) | M2 | Pasquill–Gifford rural wind-profile power-law exponents (`0.07, 0.07, 0.10, 0.15, 0.35, 0.55`) for 10 m → 2 m farmland wind scaling |
| Spencer (1971); Duffie & Beckman (2013) | M2 | Mid-hour (`t − 30 min`) solar zenith geometry (checked against NOAA Salinas solstice: 13:08 PDT, 76.77°) |
| Erbs et al. (1982); pvlib `erbs` (`PVLIB_ERBS`) | M2 | Direct-beam fraction (`fdir`) decomposition and software precedent (`max_zenith = 87°`) for the 85° low-sun `fdir = 0` cutoff |
| Teutschbein & Seibert (2012, 2013) | M2 | `month × local_hour` additive linear-scaling bias correction and non-stationarity caveat (`+1.225 °C` Sep 4–9, 2022 `v004` heat-wave WBGT residual; `+0.622 °C` Oct 3–8, 2023; `+0.9 °C` in frozen `v003`) |
| Parajuli et al. (2024, 2025, 2026); Kong & Huber (2022); Tustin et al. (2018); Langer et al. (2021) | Background, M2, M3 | Regional California farmworker WBGT context (Imperial/Coachella baseline), irrigation microclimate effects, and Cal/OSHA protection gap |
| Jacklitsch et al. (2016) / NIOSH (2016) | M3 | Acclimatized REL (`56.7 − 11.5·log10(M)`) and unacclimatized RAL (`59.9 − 14.1·log10(M)`) WBGT exposure limit equations |
| OSHA workload table | M3 | Metabolic work rates: `300 W` (moderate: picking fruit/vegetables — headline), `415 W` (heavy — upper end), `115 W` (rest sitting) |
| Bernard, Flach, & Ashley (2023) | M3 | 1-hour time-weighted average (TWA) metabolic work/rest fraction formula (`rest = 60·(1 − f)`) |
| Cal/OSHA 8 CCR §3395 | M3 | High-heat trigger (`>= 35.0 °C` / `95 °F`), nominal cool-down (`5 min/triggered h`), and net additional rest (`10 min` at end of hour 8) |
| California IWC Order 14-2001 §12 | M3 | Agricultural baseline paid rest (`10 min` per `4 h` worked → `20 min/day` in 9-h shift window, meal period excluded) |

---

## 3. AI Disclosure Statement

This project was executed using a human-coordinated agentic workflow documented across dated stage entries in `logs/PROCESS_REPORT.md`. **Google Antigravity (Gemini 3.8 Flash and Gemini 4)** wrote, ran, and debugged the Python, Earth Engine, and Code Editor pipeline—including 24 logged technical self-corrections across API migrations, spatial projection and area checks, unit tests, independent reconciliation, and figure layout QA—under a strict plan-before-build approval loop. **Anthropic Claude** assisted the project coordinator as an independent design and methodological reviewer, including opening and verifying external methodological references (Teutschbein & Seibert 2012/2013, EPA ISC3 Vol. II, and `pvlib.irradiance.erbs`), checking references against original sources, making some figures, and stress-testing model framing and reconciliation guardrails. **Denise (project coordinator)** authored the Technical Design Document, approved or edited the module prompts (most prompts were drafted with Anthropic's Claude and then approved or edited by the author), hand-labeled all 260 blind NAIP validation points, made all major scientific decisions (retiring AlphaEarth/CDL for DWR 2022 Final `MAIN_CROP == T20`, setting the pre-locked `±1.0 °C` CIMIS STOP rule, switching to `RURAL_EXP` and `[min, max]` range framing, and defining the IWC Order 14 + Cal/OSHA §3395 baseline gap), and audited every checkpoint and output.
