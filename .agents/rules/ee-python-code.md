---
trigger: glob
globs: "**/*.py,**/*.ipynb"
description: Earth Engine and Python code standards for Hidden Heat (performance, readability, validation)
---

# Code standards: Earth Engine + Python

## Performance: Earth Engine must stay fast and never hang
- Keep work server-side. No `getInfo()`, `print`, or `.evaluate()` inside loops. No client-side Python loops over ee objects. Use `.map()`, `ee.List.sequence`, and server-side reducers.
- Interactive calls are only for tiny previews: `.first()`, `.limit(5)`, `.size()`, `bandNames()`.
- Heavy jobs (yearly classification, hourly extraction, training-sample generation) run as batch `Export` tasks, one per year or season. About two batch tasks run at a time, so queue them and record the task IDs.
- Sample once: build the training/validation FeatureCollection, export it as an asset, and reuse it. Use `sampleRegions`/`stratifiedSample` with `scale=10`, `geometries=False`, and `tileScale` (2–4) when memory errors appear.
- Hourly ERA5-Land over about 10 grid cells: pick the lightest proven method and justify it in the plan. Options: Xee (xarray backend for Earth Engine), `getRegion` per season under its element limit, or a batched `Export.table` of `reduceRegions` on cell centroids. Never extract per field: store weather per cell plus a field-to-cell lookup.
- Always pass `scale` and `crs` (EPSG:3310 for area/distance work) to reducers and exports. Upload large vectors (DWR polygons) as assets; a single query is capped at 10 MB.
- Minimum patch size: `connectedPixelCount(maxSize, eightConnected)` and a mask, not vectorize-and-filter.
- geemap maps are for spot checks: at most 3 layers, clipped to a sub-area.
- Python: vectorize with NumPy/pandas/xarray. No row loops for WBGT or rest minutes. Use Parquet/GeoParquet for tables and COG for rasters.
- Use proven open-source methods and name them in comments: Google's Satellite Embedding supervised classification tutorial (kNN), Olofsson et al. 2014 accuracy practice, Liljegren et al. 2008 WBGT via thermofeel (primary) and PyWBGT (cross-check), NIOSH 2016 REL/RAL.

## Readability: a novice on GitHub must follow the structure
- Header block at the top of every file: purpose, inputs (with dataset IDs), outputs (paths), how to run, and which TDD section it implements.
- Numbered section banners with a 1–2 line plain-language summary, for example:
  `# ===== SECTION 3: Convert units and time zone =====`
  `# ERA5-Land is in Kelvin and UTC; NIOSH limits are in °C and work hours are local.`
- Every function gets a docstring with arguments, returns, and **units**, plus type hints.
- Comments explain why (e.g., "de-accumulated band, so no differencing"), not only what.
- All parameters come from config.yaml through one loader. No magic numbers or paths.
- One module per folder under src/ (m1_fields, m2_wbgt, m3_rules), each with a short README: what it does, inputs, outputs, and how to run it.
- Notebooks: a markdown cell before each code cell saying what the cell does. Clear outputs before committing.

## Validation built into the code
- Assertions with clear messages: band names present, no all-null columns, hour count per season = 4,416, time zone is America/Los_Angeles, radiation ≥ 0 with a night-time minimum near 0.
- Flag radiation hours with an abnormal day–night pattern; don't interpolate them. Known case: 22:00 UTC, 1 Aug 2019.
- WBGT: thermofeel and PyWBGT on identical inputs; report the maximum absolute difference. Both must reproduce a published reference case.
- Rest minutes: unit tests against hand-computed cases (tests/test_rest_minutes.py).
- Log the runtime of each major step (feeds TDD §8.1 benchmarks).
