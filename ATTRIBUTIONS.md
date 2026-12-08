# Data, Software, and Content Attributions

Code in this repository is licensed under the **MIT License** (`LICENSE`). Documentation and figures created for this project are licensed under **CC BY 4.0** (Creative Commons Attribution 4.0 International). Third-party datasets, regulations, and software remain under their respective original terms and licenses listed below.

## Third-Party Data Sources

| Dataset | Provider / Publisher | Usage in Hidden Heat | License / Terms |
|---|---|---|---|
| **ERA5-Land Hourly** (`ECMWF/ERA5_LAND/HOURLY`) | Copernicus Climate Change Service (C3S) / ECMWF, via Google Earth Engine | Hourly 2 m air temperature, dewpoint, surface pressure, 10 m wind, downward shortwave radiation | Copernicus License (Muñoz Sabater, 2019). *Contains modified Copernicus Climate Change Service information [2026]. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.* |
| **Google Earth Engine Platform** | Google LLC | Cloud catalog access and native-grid extraction for ERA5-Land, WorldCover, TIGER, NAIP, CDL, and AlphaEarth | Google Earth Engine Terms of Service (requires personal Earth Engine account & registered Google Cloud project) |
| **CIMIS Hourly Weather Data** (`StationWeb` REST API) | California Department of Water Resources (CA DWR) | 2 m ground-station air temperature, relative humidity, solar radiation, wind speed for validation & linear-scaling bias correction | Public California state data; requires personal AppKey (`CIMIS_APPKEY` in `.env`) |
| **Statewide Crop Mapping 2022 & 2023 Final** (`i15_Crop_Mapping_2022`, `i15_Crop_Mapping_2023`) | CA DWR / Land IQ via CNRA Open Data Portal / ArcGIS REST | Strawberry field polygons (`MAIN_CROP == 'T20'`: 1,459 fields / 6,227.29 ha in 2022; 1,538 fields / 6,754.86 ha in 2023) | Public California state open data (CNRA Open Data) |
| **County Agricultural Commissioners' Crop Reports (2022)** | USDA NASS / CDFA | Full-county Santa Cruz & Monterey harvested strawberry acreage cross-check | US Federal / CA State public domain |
| **NAIP Digital Ortho Quarter Quads (2022)** (`USDA/NAIP/DOQQ`) | USDA Farm Production and Conservation (FPAC) | 0.6 m true-color aerial imagery used for blind hand labeling (252 valid points) | US Federal public domain |
| **Cropland Data Layer (2022)** (`USDA/NASS/CDL`) | USDA National Agricultural Statistics Service (NASS) | Stratified candidate sampling & retired AlphaEarth pseudo-labels (archived) | US Federal public domain |
| **AlphaEarth Satellite Embedding V1 Annual** (`GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL`) | Google DeepMind / Google Earth Engine | Evaluated in Module 1 (`v001–v003`), retired in `v004` (`archive/`) | CC BY 4.0 (Google Earth Engine catalog terms) |
| **ESA WorldCover 10 m v200** (`ESA/WorldCover/v200`) | European Space Agency (ESA) WorldCover Consortium | Permanent water mask (`Map == 80`) and open-ocean Monterey Bay shoreline | CC BY 4.0 (Zanaga et al., 2022) |
| **US Census TIGER/Line & TIGERweb** (`TIGER/2018/Counties`, `TIGER/2016/Roads`, `TIGERweb Places`) | U.S. Census Bureau | Study-area county boundaries, Hwy 1 / US-101 roads, and reference town centroids | US Federal public domain |

## Key Scientific & Regulatory Software / Standards
- **`thermofeel` v2.2.0** (Brimicombe et al., 2022, *SoftwareX* 18:101005, `doi:10.1016/j.softx.2022.101005`; Apache-2.0): wraps Liljegren et al. (2008) outdoor WBGT solver (`thermofeel.liljegren.wbgt`).
- **NIOSH Pub. 2016-106** & **Bernard, Flach & Ashley (2023)** (`doi:10.1093/annweh/wxac083`): REL/RAL WBGT limits and 1-hour TWA rest-minute formulation.
- **Cal/OSHA 8 CCR §3395** & **California IWC Wage Order 14-2001 §12 (8 CCR §11140)**: California agricultural heat illness prevention and baseline rest rules.
- Final checked reference list: [`docs/REFERENCES.md`](docs/REFERENCES.md) (slide-deck citation map and AI disclosure: [`docs/REFERENCES_presentation.md`](docs/REFERENCES_presentation.md)).
