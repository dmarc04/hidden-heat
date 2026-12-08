# Hidden Heat: references

Final reference list for the project, checked against the original sources on Dec 3, 2026 and used in the final Technical Design Document.

**Check key:** ✔ = checked against the publisher or index page; ● = standard bibliographic record, completed from the known publication. Where a detail could not be confirmed it is left out rather than guessed.

## A. Regulations and standards
- California Code of Regulations, Title 8, § 3395. *Heat illness prevention in outdoor places of employment.* https://www.dir.ca.gov/title8/3395.html ●
- Industrial Welfare Commission. (2001). *Order No. 14-2001 regulating wages, hours and working conditions in the agricultural occupations* (Section 12, Rest periods). https://www.dir.ca.gov/iwc/IWCArticle14.pdf ●
- Jacklitsch, B., Williams, W. J., Musolin, K., Coca, A., Kim, J.-H., & Turner, N. (2016). *NIOSH criteria for a recommended standard: Occupational exposure to heat and hot environments* (DHHS [NIOSH] Publication No. 2016-106). National Institute for Occupational Safety and Health. https://www.cdc.gov/niosh/docs/2016-106/ ●
- Occupational Safety and Health Administration. (n.d.). *Heat: Hazard recognition* [Workload/metabolic rate table]. Retrieved December 2026, from https://www.osha.gov/heat-exposure/hazards ●
- U.S. Environmental Protection Agency. (1995). *User's guide for the Industrial Source Complex (ISC3) dispersion models, Volume II: Description of model algorithms* (EPA-454/B-95-003b). ✔

## B. Heat-stress science and WBGT
- Bernard, T. E., Flach, J. W., & Ashley, C. D. (2023). Group outcomes for time-weighted averaging in WBGT-based heat stress exposure assessment. *Annals of Work Exposures and Health, 67*(3), 345–353. https://doi.org/10.1093/annweh/wxac083 ✔
- Kong, Q., & Huber, M. (2022). Explicit calculations of wet-bulb globe temperature compared with approximations and why it matters for labor productivity. *Earth's Future, 10*(3), e2021EF002334. https://doi.org/10.1029/2021EF002334 ✔
- Langer, C. E., Mitchell, D. C., Armitage, T. L., Moyce, S. C., Tancredi, D. J., Castro, J., Vega-Arroyo, A. J., Bennett, D. H., & Schenker, M. B. (2021). Are Cal/OSHA regulations protecting farmworkers in California from heat-related illness? *Journal of Occupational and Environmental Medicine, 63*(6), 532–539. https://pmc.ncbi.nlm.nih.gov/articles/PMC8893044 ✔
- Liljegren, J. C., Carhart, R. A., Lawday, P., Tschopp, S., & Sharp, R. (2008). Modeling the wet bulb globe temperature using standard meteorological measurements. *Journal of Occupational and Environmental Hygiene, 5*(10), 645–655. https://doi.org/10.1080/15459620802310770 ✔
- Parajuli, S. P., Biggs, T., de Sales, F., Zavala Perez, M. A., He, C., Jones, C., Thompson, C., Lopez Galvez, N., Ciborowski, H., Quintino, T., Di Napoli, C., Montazar, A., Hosseini Yazdi, T., & Soucier, M. (2024). Impact of irrigation on farmworkers' heat stress in California differs by season and during the day and night. *Communications Earth & Environment, 5*, 787. https://doi.org/10.1038/s43247-024-01959-7 ✔
- Parajuli, S. P., Biggs, T., Lopez Galvez, N., Quintana, P., Ciborowski, H., De Sales, F., Zavala Perez, M. A., Jones, C., Thompson, C., Hurtado-Gonzalez, S., Madonia, S., & Shen, S. S. P. (2025). Heat-related rest-break recommendations for farmworkers in California based on wet-bulb globe temperature. *Communications Earth & Environment, 6*. https://doi.org/10.1038/s43247-025-02327-9 ✔
- Parajuli, S. P., Biggs, T., Monteverde, C., Ciborowski, H., Lopez Galvez, N., Quintana, P. J. E., De Sales, F., Zavala Perez, M. A., Thompson, C., & Jones, C. (2026). High-resolution modeling of wet bulb globe temperature reveals substantial heat risks across crops and work shifts among agricultural workers in Southern California. *GeoHealth, 10*(7), e2025GH001604. https://doi.org/10.1029/2025GH001604 ✔
- Tustin, A. W., Lamson, G. E., Jacklitsch, B. L., Thomas, R. J., Arbury, S. B., Cannon, D. L., Gonzales, R. G., & Hodgson, M. J. (2018). Evaluation of occupational exposure limits for heat stress in outdoor workers — United States, 2011–2016. *MMWR Morbidity and Mortality Weekly Report, 67*(26), 733–737. https://doi.org/10.15585/mmwr.mm6726a1 ✔

## C. Solar, humidity, wind and bias-correction methods
- Buck, A. L. (1981). New equations for computing vapor pressure and enhancement factor. *Journal of Applied Meteorology, 20*(12), 1527–1532. ● (used inside thermofeel's Liljegren solver)
- Duffie, J. A., & Beckman, W. A. (2013). *Solar engineering of thermal processes* (4th ed.). Wiley. ●
- Erbs, D. G., Klein, S. A., & Duffie, J. A. (1982). Estimation of the diffuse radiation fraction for hourly, daily and monthly-average global radiation. *Solar Energy, 28*(4), 293–302. https://doi.org/10.1016/0038-092X(82)90302-4 ✔
- Liljegren, J. C. (2008). *WBGT reference C implementation* (wbgt.c, rural/urban wind exponents) [Source code mirror]. GitHub. https://github.com/mdljts/wbgt ✔
- pvlib python. (n.d.). *pvlib.irradiance.erbs* [Software documentation]. https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.erbs.html ✔
- Spencer, J. W. (1971). Fourier series representation of the position of the sun. *Search, 2*(5), 172. ●
- Teutschbein, C., & Seibert, J. (2012). Bias correction of regional climate model simulations for hydrological climate-change impact studies: Review and evaluation of different methods. *Journal of Hydrology, 456–457*, 12–29. https://doi.org/10.1016/j.jhydrol.2012.05.052 ✔
- Teutschbein, C., & Seibert, J. (2013). Is bias correction of regional climate model (RCM) simulations possible for non-stationary conditions? *Hydrology and Earth System Sciences, 17*, 5061–5077. https://doi.org/10.5194/hess-17-5061-2013 ✔

## D. Accuracy assessment and crop mapping
- Belgiu, M., & Drăguţ, L. (2016). Random forest in remote sensing: A review of applications and future directions. *ISPRS Journal of Photogrammetry and Remote Sensing, 114*, 24–31. https://doi.org/10.1016/j.isprsjprs.2016.01.011 ●
- Boryan, C., Yang, Z., Mueller, R., & Craig, M. (2011). Monitoring US agriculture: The US Department of Agriculture, National Agricultural Statistics Service, Cropland Data Layer Program. *Geocarto International, 26*(5), 341–358. https://doi.org/10.1080/10106049.2011.562309 ●
- Brown, C. F., Kazmierski, M. R., Pasquarella, V. J., Rucklidge, W. J., Samsikova, M., Zhang, C., Shelhamer, E., Lahera, E., Wiles, O., Ilyushchenko, S., Gorelick, N., Zhang, L. L., Alj, S., Schechter, E., Askay, S., Guinan, O., Moore, R., Boukouvalas, A., & Kohli, P. (2025). *AlphaEarth Foundations: An embedding field model for accurate and efficient global mapping from sparse label data* (arXiv:2507.22291). arXiv. https://arxiv.org/abs/2507.22291 ✔
- Olofsson, P., Foody, G. M., Herold, M., Stehman, S. V., Woodcock, C. E., & Wulder, M. A. (2014). Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment, 148*, 42–57. https://doi.org/10.1016/j.rse.2014.02.015 ✔
- Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., Hauenstein, S., Lahoz-Monfort, J. J., Schröder, B., Thuiller, W., Warton, D. I., Wintle, B. A., Hartig, F., & Dormann, C. F. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography, 40*(8), 913–929. https://doi.org/10.1111/ecog.02881 ●

## E. Data products
- California Department of Water Resources & Land IQ. (2024). *Statewide crop mapping 2022 (Final)* and *Modified standard land use legend (December 2022)* [Data set]. California Natural Resources Agency Open Data. https://data.cnra.ca.gov ✔
- California Department of Water Resources. (2026). *California Irrigation Management Information System (CIMIS): Hourly data, stations 116, 129, 209, 214* [Data set]. https://cimis.water.ca.gov ✔
- Muñoz-Sabater, J., Dutra, E., Agustí-Panareda, A., Albergel, C., Arduini, G., Balsamo, G., Boussetta, S., Choulga, M., Harrigan, S., Hersbach, H., Martens, B., Miralles, D. G., Piles, M., Rodríguez-Fernández, N. J., Zsoter, E., Buontempo, C., & Thépaut, J.-N. (2021). ERA5-Land: A state-of-the-art global reanalysis dataset for land applications. *Earth System Science Data, 13*, 4349–4383. https://doi.org/10.5194/essd-13-4349-2021 ● (accessed as ECMWF/ERA5_LAND/HOURLY in Google Earth Engine)
- Google. (2025). *Satellite Embedding V1 annual* (GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL) [Data set]. Google Earth Engine Data Catalog. ● (cite with Brown et al., 2025)
- USDA Farm Service Agency. (2022). *National Agriculture Imagery Program (NAIP)* (USDA/NAIP/DOQQ; imagery flown May 14–19, 2022) [Data set]. Google Earth Engine Data Catalog. ●
- USDA National Agricultural Statistics Service. (2022). *Cropland Data Layer* (USDA/NASS/CDL) [Data set]. https://www.nass.usda.gov/Research_and_Science/Cropland/ ● (cite with Boryan et al., 2011)
- USDA NASS California Field Office & California Department of Food and Agriculture. (2024). *2022 California county agricultural commissioners' report data* [Data set]. ✔
- Zanaga, D., et al. (2022). *ESA WorldCover 10 m 2021 v200* [Data set]. Zenodo. https://doi.org/10.5281/zenodo.7254221 ●
- U.S. Census Bureau. (2018). *TIGER/Line counties* (TIGER/2018/Counties) [Data set]. ●

## F. Software
- Brimicombe, C., Di Napoli, C., Quintino, T., Pappenberger, F., Cornforth, R., & Cloke, H. L. (2022). Thermofeel: A python thermal comfort indices library. *SoftwareX, 18*, 101005. https://doi.org/10.1016/j.softx.2022.101005 ✔ (v2.2.0 used)
- Gorelick, N., Hancher, M., Dixon, M., Ilyushchenko, S., Thau, D., & Moore, R. (2017). Google Earth Engine: Planetary-scale geospatial analysis for everyone. *Remote Sensing of Environment, 202*, 18–27. https://doi.org/10.1016/j.rse.2017.06.031 ●
- Python 3.12 with geemap, geopandas, pandas, xarray, scikit-learn, matplotlib and numpy (versions in requirements files).

## Considered but not cited
These appeared in the early seed list (docs/LIT_REVIEW.md) and were not checked or not used:
- "Harvesting AlphaEarth: benchmarking … agricultural tasks" (arXiv:2601.00857): not checked; not cited.
- Narimani, Pourreza & Farajpoor (2026), arXiv:2605.21804: not checked; not cited.
- Bolda et al. (2022), UC cost study: the only 2022 Central Coast study found is for organic strawberries; which study the minimum-patch-size choice came from is unconfirmed, so it is not cited.
- Google Earth Engine "Supervised classification with Satellite Embedding" community tutorial: web tutorial, cited by URL only where mentioned.
