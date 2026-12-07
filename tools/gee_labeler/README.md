# Google Earth Engine Blind Hand-Labeling Tool

## Purpose
Standalone interactive Google Earth Engine (GEE) tool for hand-labeling stratified sample points over high-resolution (`~0.6 m`) NAIP aerial imagery — used either for independent field-map accuracy assessment (validation) or for building training/evaluation datasets in new regions where a California DWR Statewide Crop Mapping layer does not exist.

- **Independent protocol:** Labels are drawn independently of any model output. Neither USDA CDL nor DWR crop layers are loaded in the labeling interface, candidate points are presented in a seeded shuffle, and `point_id` is hidden in the sidebar.
- **Pipeline status:** Not used by the current pipeline (fields come from DWR). Retained as a reusable validation and regional-extension utility; archived 2022 label CSVs in `archive/prototype_outputs/m1_fields/v003/` are untouched.

## Files
- [labeling_helper.js](labeling_helper.js) — Interactive GEE Code Editor (JavaScript) sidebar UI with true-color (`R-G-B`) and color-infrared (`N-R-G`) NAIP toggles, automatic zoom (`~18`), cumulative batch export, and auto-resume.
- [blocks.py](blocks.py) — 4 km spatial block grid builder (`EPSG:3310`, train/test split).
- [generate_candidates.py](generate_candidates.py) — Stratified candidate point generator exporting strictly blind coordinates (`point_id`, `block_id`, `lon`, `lat`) to an Earth Engine asset.
- [07_merge_labels.py](07_merge_labels.py) — Consolidates cumulative batch assets (`_b01`, `_b02`, ...), deduplicates by `point_id` keeping the latest timestamp, validates against candidate coordinates, and writes a merged evaluation table.

## Top-of-File Parameters (`labeling_helper.js`)
Edit Section 1 at the top of `labeling_helper.js` before running (no personal project IDs or asset paths are hard-coded):
- `GEE_PROJECT_ID` — Placeholder `'<YOUR_GEE_PROJECT_ID>'` (replace with a user-owned Earth Engine Cloud project ID).
- `AOI` — `ee.Geometry.BBox(west, south, east, north)` bounding box for NAIP filtering and map centering.
- `YEAR` — Calendar year for `USDA/NAIP/DOQQ` filtering and default candidate/export asset suffixes.
- `CLASSES` — Ordered list of `{key, code, color, button}` definitions used to generate sidebar class buttons.
- `EXPORT_NAME` — Prefix for cumulative Earth Engine FeatureCollection batch assets (`<EXPORT_NAME>_b01`, `_b02`, ...).

## How to Run in the Earth Engine Code Editor
1. Generate and export a blind candidate `FeatureCollection` (`point_id`, `block_id`, `lon`, `lat`) to `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/m1_candidates_<YEAR>`.
2. Open [https://code.earthengine.google.com/](https://code.earthengine.google.com/), create a new script, and paste `labeling_helper.js`.
3. Update `GEE_PROJECT_ID`, `AOI`, `YEAR`, `CLASSES`, and `EXPORT_NAME` in Section 1, then click **Run**.
4. Inspect the ~10 m pixel at the crosshair in both RGB and CIR views, click the matching class button, and optionally enter notes.
5. Click **Save & Export Batch** and run the queued task in the Code Editor **Tasks** tab. Re-running the script automatically detects the latest batch asset and resumes at the first unlabeled point.

## Export Format
Each export writes a cumulative Earth Engine `FeatureCollection` asset at `projects/<YOUR_GEE_PROJECT_ID>/assets/hidden_heat/<EXPORT_NAME>_bNN` (Point geometry in WGS84) containing:

| Property | Type | Description |
| --- | --- | --- |
| `point_id` | integer | Unique candidate identifier |
| `block_id` | integer | 4 km spatial block identifier |
| `lon`, `lat` | float | Point coordinates (EPSG:4326) |
| `class` | string | Assigned class key from `CLASSES` (e.g., `strawberry`, `other_crop`, `non_crop`, `unsure`) |
| `class_code` | integer | Numeric code from `CLASSES` (`1`, `2`, `0`, `-1`) |
| `labeler_notes` | string | Optional free-text inspection note |
| `timestamp` | string | ISO-8601 UTC timestamp of label assignment |
