# Google Earth Engine Visual Labeling Tools

Standalone tools used during Module 1 accuracy assessment (183 blind NAIP test labels across 28 spatial test blocks):

- `labeling_helper.js` — Google Earth Engine Code Editor script for inspecting NAIP chips and recording strawberry / other-crop / non-crop labels. Replace `<YOUR_GEE_PROJECT_ID>` with your own GEE project ID before running.
- `generate_candidates.py` — Stratified candidate point generator across spatial blocks.
- `blocks.py` — 4 km spatial block grid builder (`EPSG:3310`, train/test split).
- `07_merge_labels.py` — Merges exported GEE label FeatureCollections into a single evaluation table.
