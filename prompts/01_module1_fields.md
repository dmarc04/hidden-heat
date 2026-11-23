MODULE 1: MAP STRAWBERRY FIELDS (Specify step) · prototype year 2022

Inputs (IDs and parameters from config.yaml):
- Embeddings: GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL, 2022, 64 bands, 10 m
- Labels: CDL USDA/NASS/CDL class 221 above confidence_min; my NAIP hand labels (asset in config: module1_fields.hand_labels_asset); DWR 2022 polygons, subclass T20 across all crop columns
- Study area from config.study_area

Expected outputs (outputs/m1_fields/v001/):
- strawberry_mask_2022 (COG, EPSG:3310, 10 m) with the minimum patch size applied
- fields_2022 (GeoParquet): DWR polygons with majority class, strawberry acreage, and centroid
- accuracy table: error matrix, precision, recall, F1 for the strawberry class, Path A (kNN and RF) vs Path B (CDL as is); Path C only if A confuses strawberries with another crop
- area check: mapped strawberry acres vs county crop-report acreage (% difference)
- 3 sample maps over NAIP (one coastal, one mid-valley, one inland)

Steps the plan must cover (TDD §4.2):
0. If my hand labels don't exist yet, first build a labeling helper: a geemap notebook (or an Earth Engine Code Editor script) showing NAIP 2022 and stratified candidate points for me to classify into strawberry / other_crop / non_crop. Propose minimum label counts per class and per spatial block. Stop until I finish labeling.
1. Study-area geometry. 2. Embedding mosaic for the year. 3. Label assembly (CDL high-confidence pixels as training only). 4. Spatial-block split; held-out blocks never used in training. 5. Export the sampled training set as an asset once. 6. Train kNN and RF; classify; apply the patch filter. 7. Majority class per DWR polygon. 8. Accuracy and area checks; export.

Constraints: AGENTS.md + ee-python-code rules. Batch exports for classification and sampling. No interactive getInfo on images. CDL is never the accuracy reference for a CDL-trained classifier.

Propose with justification (I approve before use): CDL confidence_min, spatial_block_size_m, min_patch_pixels, kNN k, RF number of trees.

Checks before the checkpoint: catalog IDs/bands confirmed; no train/test block overlap (assert); class counts reported; F1 computed on held-out NAIP labels and separately on DWR polygons; area difference reported with the crop-report year noted.

Show me the Implementation Plan and wait for approval.
