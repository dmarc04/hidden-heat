"""Module 1 v004 Step 1-3 & Field-to-Cell Lookup: Fetch DWR/Land IQ 2022 Crop Mapping.

Purpose:
    1. Queries the official California DWR / Land IQ 2022 Statewide Crop Mapping ArcGIS REST
       service (Final non-provisional i15_Crop_Mapping_2022 MapServer) strictly for the study-area
       bounding box (no statewide download) using chunked OBJECTID queries in EPSG:3310.
    2. Clips to the 94-land-block study area (excluding the 14 >90%-water blocks), inspects all
       crop columns (MAIN_CROP, CROPTYP1..4, SEN_CROP, EMRG_CROP, CLASS/SUBCLASS1..4) for verified
       strawberry subclass code T20 (confirmed from DWR December 2022 Modified Standard Land Use
       Legend PDF, p. 4), and reports polygon counts and land-only hectares by unified shoreline
       distance band and Santa Cruz County subset next to CDL 221 and the Olofsson estimate.
    3. Saves outputs/m1_fields/v004/m1_fields_dwr_2022.geoparquet (strawberry fields),
       outputs/m1_fields/v004/dwr_all_crops_2022.geoparquet (all crops for diagnostics),
       outputs/m1_fields/v004/field_to_cell_lookup.csv (nearest ERA5-Land cell by centroid for M3),
       and uploads projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022.

Inputs:
    - config.yaml, outputs/m1_fields/v002/benchmark/block_land_fraction.csv,
      outputs/m1_fields/v003/area_adjusted_estimate.json,
      outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv.
    - DWR ArcGIS REST: https://utility.arcgis.com/usrsvcs/servers/8b0555ad7cb14dcab66901925427228a/rest/services/Planning/i15_Crop_Mapping_2022/MapServer/0

Outputs (outputs/m1_fields/v004/):
    - outputs/m1_fields/v004/m1_fields_dwr_2022.geoparquet
    - outputs/m1_fields/v004/dwr_all_crops_2022.geoparquet
    - outputs/m1_fields/v004/dwr_2022_area_by_band_and_county.csv
    - outputs/m1_fields/v004/field_to_cell_lookup.csv
    - outputs/m1_fields/v004/strawberry_ha_per_era5_cell.csv
    - Earth Engine Asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022

How to run:
    .venv\\Scripts\\python src/m1_fields/11_fetch_dwr_2022.py

TDD Section:
    Implements §4.2 Module 1 DWR/Land IQ 2022 field map adoption (replaces CDL/AlphaEarth per §6).
"""

import importlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from shapely.geometry import mapping, shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    ZONE_LABELS,
    ZONE_ORDER,
    compute_distance_for_3310_coords,
)

_m08 = importlib.import_module("src.m1_fields.08_train_samples_and_water_audit")
get_land_blocks_and_geoms = _m08.get_land_blocks_and_geoms

# Official Final (non-provisional) DWR 2022 Statewide Crop Mapping MapServer (from AGOL item 8b0555ad7cb14dcab66901925427228a / CNRA portal)
DWR_2022_REST_URL = (
    "https://utility.arcgis.com/usrsvcs/servers/8b0555ad7cb14dcab66901925427228a/"
    "rest/services/Planning/i15_Crop_Mapping_2022/MapServer/0"
)
DWR_2022_LEGEND_PDF_URL = (
    "https://data.cnra.ca.gov/dataset/6c3d65e3-35bb-49e1-a51e-49d5a2cf09a9/"
    "resource/9a00d123-7d5f-46a0-8e89-b6b0591a01f0/download/"
    "2022-dwr-standard-land-use-legend-remote-sensing-version.pdf"
)


# ===== SECTION 1: Query DWR 2022 ArcGIS REST for Study-Area BBox Only =====

def fetch_dwr_2022_bbox(cfg: Dict[str, Any], chunk_size: int = 500) -> gpd.GeoDataFrame:
    """Download all DWR 2022 polygons intersecting study_area.bbox_wgs84 in EPSG:3310."""
    print("--- ITEM 1: QUERYING DWR 2022 CROP MAPPING (FINAL) FOR STUDY-AREA BBOX ONLY ---")
    print(f"  REST URL:   {DWR_2022_REST_URL}")
    print(f"  Legend PDF: {DWR_2022_LEGEND_PDF_URL}")
    print("  Confirmed from DWR Dec 2022 Modified Standard Land Use Legend (p. 4): T20 = Strawberries (under T - Truck, Nursery and Berry Crops).")

    bbox = cfg["study_area"]["bbox_wgs84"]
    env_str = f"{bbox['west']},{bbox['south']},{bbox['east']},{bbox['north']}"

    # 1. Fetch exact OBJECTIDs intersecting study-area bbox
    id_resp = requests.get(
        f"{DWR_2022_REST_URL}/query",
        params={
            "geometry": env_str,
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "returnIdsOnly": "true",
            "f": "json",
        },
        timeout=30,
    )
    id_resp.raise_for_status()
    id_json = id_resp.json()
    oids = sorted(id_json.get("objectIds") or [])
    print(f"  Intersecting OBJECTIDs in study-area bbox: {len(oids)}")
    assert len(oids) > 0, "Zero DWR polygons returned for study-area bbox!"

    # 2. Download in chunked POST queries returning GeoJSON in WGS84 (then project cleanly to EPSG:3310)
    out_fields = (
        "OBJECTID,DataStatus,UniqueID,SYMB_CLASS,MULTIUSE,"
        "CLASS1,SUBCLASS1,CLASS2,SUBCLASS2,CLASS3,SUBCLASS3,CLASS4,SUBCLASS4,"
        "MAIN_CROP,MAIN_CROP_DATE,CROPTYP1,ADOY1,CROPTYP2,ADOY2,CROPTYP3,ADOY3,CROPTYP4,ADOY4,"
        "SEN_CROP,ADOY_SEN,EMRG_CROP,ADOY_EMRG,COUNTY,ACRES,LIQ_REPORT"
    )

    all_features = []
    for start in range(0, len(oids), chunk_size):
        chunk = oids[start : start + chunk_size]
        resp = requests.post(
            f"{DWR_2022_REST_URL}/query",
            data={
                "objectIds": ",".join(str(x) for x in chunk),
                "outFields": out_fields,
                "returnGeometry": "true",
                "outSR": 4326,
                "f": "geojson",
            },
            timeout=60,
        )
        resp.raise_for_status()
        gj = resp.json()
        feats = gj.get("features", [])
        all_features.extend(feats)
        if (start // chunk_size) % 5 == 0 or start + chunk_size >= len(oids):
            print(f"    Fetched {len(all_features)} / {len(oids)} polygons...")

    assert len(all_features) == len(oids), f"Fetched {len(all_features)} != {len(oids)} OBJECTIDs!"
    gdf = gpd.GeoDataFrame.from_features(all_features, crs="EPSG:4326")
    # Fix any minor invalid polygons and project to California Albers EPSG:3310
    gdf = gdf.to_crs(cfg["project"]["crs_analysis"])
    gdf["geometry"] = gdf["geometry"].make_valid()
    print(f"  DataStatus value counts (version verification): {gdf['DataStatus'].value_counts(dropna=False).to_dict()}")
    return gdf


# ===== SECTION 2: Clip to 94 Land Blocks & Select Any-Column Strawberry (T20) =====

def clip_and_filter_strawberries(
    dwr_gdf: gpd.GeoDataFrame,
    study_geom_94: ee.Geometry,
    cfg: Dict[str, Any],
    out_dir: Path,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Clip DWR polygons to 94-land-block study_geom, inspect all crop columns, and select T20."""
    print("\n--- ITEM 2: VERIFYING T20 ACROSS ALL CROP COLUMNS & COMPUTING LAND-ONLY AREAS ---")
    crs = cfg["project"]["crs_analysis"]

    # Convert EE study_geom_94 to Shapely in EPSG:3310 for exact local clipping
    sg94_geojson = study_geom_94.getInfo()
    sg94_poly = gpd.GeoSeries([shape(sg94_geojson)], crs="EPSG:4326").to_crs(crs).iloc[0].buffer(0)

    clipped = gpd.clip(dwr_gdf, sg94_poly)
    clipped = clipped[~clipped.geometry.is_empty].copy().reset_index(drop=True)
    clipped["area_ha"] = clipped.geometry.area / 1e4
    print(f"  DWR polygons clipped to 94-land-block study_geom: {len(clipped)} polygons ({clipped['area_ha'].sum():,.2f} ha total mapped)")

    # Helper to normalize string crop codes
    def _norm(series: pd.Series) -> pd.Series:
        return series.fillna("").astype(str).str.strip().str.upper()

    # Check EVERY crop column (main + multi-crop + senescing + emerging + CLASS/SUBCLASS pairs)
    crop_cols = ["MAIN_CROP", "CROPTYP1", "CROPTYP2", "CROPTYP3", "CROPTYP4", "SEN_CROP", "EMRG_CROP"]
    t20_flags = pd.DataFrame(index=clipped.index)

    print("  Per-column T20 (Strawberries) polygon matches inside 94-land-block study area:")
    for col in crop_cols:
        is_t20 = _norm(clipped[col]) == "T20"
        t20_flags[col] = is_t20
        print(f"    {col:12s}: {int(is_t20.sum()):4d} polygons ({clipped.loc[is_t20, 'area_ha'].sum():8.2f} ha)")

    for k in range(1, 5):
        ck = _norm(clipped[f"CLASS{k}"])
        sk = _norm(clipped[f"SUBCLASS{k}"])
        is_t20_cs = (ck == "T") & (sk == "20")
        t20_flags[f"CLASS{k}_SUB{k}"] = is_t20_cs
        print(f"    CLASS{k}+SUB{k}  : {int(is_t20_cs.sum()):4d} polygons ({clipped.loc[is_t20_cs, 'area_ha'].sum():8.2f} ha)")

    any_t20 = t20_flags.any(axis=1)
    clipped["is_dwr_strawberry"] = any_t20.astype(int)

    # Record which columns matched T20 for each polygon
    def _matched_cols(idx: int) -> str:
        row_flags = t20_flags.loc[idx]
        return ",".join([c for c in crop_cols if row_flags[c]]) or "CLASS_SUB_T20"

    sb_gdf = clipped[any_t20].copy().reset_index(drop=True)
    sb_gdf["field_id"] = np.arange(1, len(sb_gdf) + 1, dtype=int)
    sb_gdf["t20_sources"] = [
        ",".join([c for c in crop_cols if str(r[c] or "").strip().upper() == "T20"]) or "CLASS_SUB_T20"
        for _, r in sb_gdf.iterrows()
    ]

    # Assign unified Monterey Bay open-ocean shoreline distance & zone by centroid (config: field_to_zone='centroid')
    centroids = sb_gdf.geometry.centroid
    coords_3310 = [(int(fid), float(pt.x), float(pt.y)) for fid, pt in zip(sb_gdf["field_id"], centroids)]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "field_id"})
    sb_gdf = sb_gdf.merge(dist_df, on="field_id", how="left")

    print(
        f"\n  Selected DWR 2022 strawberry fields (ANY crop col == T20): "
        f"{len(sb_gdf)} polygons | total = {sb_gdf['area_ha'].sum():,.2f} ha ({sb_gdf['area_ha'].sum() * 2.47105:,.1f} acres)"
    )
    print(
        f"  Polygon size distribution (ha): min={sb_gdf['area_ha'].min():.3f}, "
        f"p10={sb_gdf['area_ha'].quantile(0.10):.3f}, median={sb_gdf['area_ha'].median():.2f}, "
        f"mean={sb_gdf['area_ha'].mean():.2f}, max={sb_gdf['area_ha'].max():.2f} "
        f"(polygons < 0.5 ha: {int((sb_gdf['area_ha'] < 0.5).sum())})"
    )

    # Save all-crops clipped GeoParquet (untracked in git; used by Step 5 diagnostic)
    all_gp = out_dir / "dwr_all_crops_2022.geoparquet"
    clipped.to_parquet(all_gp, index=False)
    print(f"  Saved all-crops clipped GeoParquet ({all_gp.stat().st_size / 1e6:.2f} MB) -> {all_gp}")

    return clipped, sb_gdf


# ===== SECTION 3: Field-to-Cell Lookup for Module 3 =====

def build_field_to_cell_lookup(
    sb_gdf: gpd.GeoDataFrame,
    cfg: Dict[str, Any],
    out_dir: Path,
) -> gpd.GeoDataFrame:
    """Assign each DWR strawberry polygon to its nearest M2 v001 ERA5-Land cell by centroid (EPSG:3310)."""
    print("\n--- ADJUSTMENT 4: FIELD-TO-CELL LOOKUP FOR MODULE 3 (13 ERA5-LAND CELLS) ---")
    crs = cfg["project"]["crs_analysis"]
    m2_cells = pd.read_csv(Path(_project_root) / "outputs" / "m2_wbgt" / "v001" / "cell_wbgt_summary_2022.csv")

    transformer = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    cx, cy = transformer.transform(m2_cells["longitude"].to_numpy(), m2_cells["latitude"].to_numpy())
    m2_cells["x_3310"] = cx
    m2_cells["y_3310"] = cy

    centroids = sb_gdf.geometry.centroid
    fx = centroids.x.to_numpy()
    fy = centroids.y.to_numpy()

    nearest_cids = []
    nearest_dists_km = []
    nearest_places = []
    for x, y in zip(fx, fy):
        d_km = np.sqrt((cx - x) ** 2 + (cy - y) ** 2) / 1000.0
        idx = int(np.argmin(d_km))
        nearest_cids.append(str(m2_cells.iloc[idx]["cell_id"]))
        nearest_dists_km.append(round(float(d_km[idx]), 2))
        nearest_places.append(str(m2_cells.iloc[idx]["nearest_place"]))

    sb_gdf["cell_id"] = nearest_cids
    sb_gdf["dist_to_cell_km"] = nearest_dists_km
    sb_gdf["cell_nearest_place"] = nearest_places

    lookup_cols = [
        "field_id",
        "UniqueID",
        "cell_id",
        "cell_nearest_place",
        "dist_to_cell_km",
        "distance_to_coast_km",
        "zone",
        "zone_label",
        "COUNTY",
        "area_ha",
        "MAIN_CROP",
        "t20_sources",
    ]
    lookup_csv = out_dir / "field_to_cell_lookup.csv"
    sb_gdf[lookup_cols].to_csv(lookup_csv, index=False)

    # Per-cell summary across all 13 ERA5-Land cells
    agg = sb_gdf.groupby("cell_id").agg(field_count=("field_id", "count"), strawberry_ha=("area_ha", "sum")).reset_index()
    per_cell = (
        m2_cells[["cell_id", "nearest_place", "distance_to_coast_km", "zone"]]
        .merge(agg, on="cell_id", how="left")
        .fillna({"field_count": 0, "strawberry_ha": 0.0})
    )
    per_cell["field_count"] = per_cell["field_count"].astype(int)
    per_cell["strawberry_ha"] = per_cell["strawberry_ha"].round(2)
    per_cell = per_cell.sort_values("distance_to_coast_km").reset_index(drop=True)
    per_cell_csv = out_dir / "strawberry_ha_per_era5_cell.csv"
    per_cell.to_csv(per_cell_csv, index=False)

    print(per_cell.to_string(index=False))
    print(f"  Total across 13 cells: {int(per_cell['field_count'].sum())} fields, {per_cell['strawberry_ha'].sum():,.2f} ha")
    print(f"  Saved field-to-cell lookup -> {lookup_csv}")
    return sb_gdf


# ===== SECTION 4: Save Strawberry GeoParquet, Upload EE Asset & Compute Band/County Area Table =====

def upload_dwr_ee_asset(sb_gdf: gpd.GeoDataFrame, gee_project: str) -> str:
    """Upload DWR 2022 strawberry polygons to projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022."""
    print("\n--- ITEM 3: UPLOADING m1_fields_dwr_2022 TO EARTH ENGINE ASSET ---")
    asset_id = f"projects/{gee_project}/assets/hidden_heat/m1_fields_dwr_2022"
    try:
        info = ee.data.getAsset(asset_id)
        cnt = int(ee.FeatureCollection(asset_id).size().getInfo())
        print(f"  Asset {asset_id} already exists ({cnt} features); reusing.")
        return "ALREADY_EXISTS"
    except Exception:
        pass

    # Reproject to WGS84 and simplify by 0.5 m (negligible for agricultural fields, ensures lean JSON payload)
    sb_clean = sb_gdf.copy()
    sb_clean["geometry"] = sb_clean.geometry.simplify(0.5, preserve_topology=True)
    sb_wgs84 = sb_clean.to_crs("EPSG:4326")

    keep_props = [
        "field_id",
        "UniqueID",
        "DataStatus",
        "COUNTY",
        "MAIN_CROP",
        "CROPTYP1",
        "CROPTYP2",
        "CROPTYP3",
        "CROPTYP4",
        "SEN_CROP",
        "EMRG_CROP",
        "t20_sources",
        "area_ha",
        "distance_to_coast_km",
        "zone",
        "cell_id",
    ]

    ee_feats = []
    for _, r in sb_wgs84.iterrows():
        geom_json = mapping(r.geometry)
        props: Dict[str, Any] = {}
        for k in keep_props:
            val = r[k]
            if pd.isna(val):
                props[k] = ""
            elif isinstance(val, (np.integer, int)):
                props[k] = int(val)
            elif isinstance(val, (np.floating, float)):
                props[k] = round(float(val), 4)
            else:
                props[k] = str(val)
        ee_feats.append(ee.Feature(ee.Geometry(geom_json), props))

    fc = ee.FeatureCollection(ee_feats)
    task = ee.batch.Export.table.toAsset(
        collection=fc,
        description="m1_fields_dwr_2022_export",
        assetId=asset_id,
    )
    task.start()
    tid = task.id
    print(f"  Submitted EE Asset export ({len(ee_feats)} polygons) -> {asset_id} (TASK_ID: {tid})")

    t0 = time.time()
    while True:
        status = ee.data.getOperation(f"projects/{gee_project}/operations/{tid}")
        state = status.get("metadata", {}).get("state", "RUNNING")
        elapsed = time.time() - t0
        if status.get("done"):
            if "error" in status:
                raise RuntimeError(f"DWR asset export {tid} failed: {status['error']}")
            cnt = int(ee.FeatureCollection(asset_id).size().getInfo())
            print(f"  Asset export SUCCEEDED in {elapsed:.1f}s (verified feature count = {cnt}, TASK_ID: {tid}).")
            assert cnt == len(sb_gdf), f"Asset count {cnt} != local GeoParquet count {len(sb_gdf)}"
            return tid
        if elapsed > 600:
            raise TimeoutError(f"DWR asset export {tid} exceeded 10 min wait (state={state}).")
        print(f"  [{elapsed:.0f}s] {tid}: {state}")
        time.sleep(10)


def report_band_and_county_areas(
    sb_gdf: gpd.GeoDataFrame,
    cfg: Dict[str, Any],
    gee_project: str,
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> pd.DataFrame:
    """Report DWR strawberry polygon count & land-only ha by band + Santa Cruz County vs CDL & Olofsson."""
    print("\n--- ITEM 2b: DWR 2022 STRAWBERRY AREA BY BAND & SANTA CRUZ COUNTY (LAND-ONLY) ---")
    crs = cfg["project"]["crs_analysis"]
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    is_water = wc.eq(80).unmask(1)
    pixel_ha = ee.Image.pixelArea().divide(1e4)

    dwr_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_fields_dwr_2022")
    dwr_mask = ee.Image(0).byte().paint(dwr_fc, 1).rename("dwr_sb")
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land)

    # Check WorldCover water overlap of DWR strawberry polygons at 10 m
    dwr_water_ha = float(
        dwr_mask.And(is_water).multiply(pixel_ha)
        .reduceRegion(ee.Reducer.sum(), study_geom_94, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo().get("dwr_sb", 0.0)
    )
    dwr_land_10m_ha = float(
        dwr_mask.And(is_land).multiply(pixel_ha)
        .reduceRegion(ee.Reducer.sum(), study_geom_94, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo().get("dwr_sb", 0.0)
    )
    print(f"  DWR strawberry area on WorldCover water (10 m): {dwr_water_ha:.2f} ha")
    print(f"  DWR strawberry area on WorldCover land (10 m):  {dwr_land_10m_ha:,.2f} ha (vector polygon sum: {sb_gdf['area_ha'].sum():,.2f} ha)")

    # CDL 221 land-only ha per unified band (94 land blocks)
    _, _, _, block_df, _ = get_land_blocks_and_geoms(cfg)
    land_df = block_df[~block_df["is_water_block"]].copy()
    coords_3310 = [(int(r["block_id"]), float(r["x_center"]), float(r["y_center"])) for _, r in land_df.iterrows()]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "block_id"})
    land_df = land_df.drop(columns=["zone"]).merge(dist_df, on="block_id", how="left")

    rows = []
    for z in ZONE_ORDER:
        sub_sb = sb_gdf[sb_gdf["zone"] == z]
        z_blocks = land_df[land_df["zone"] == z]
        z_fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r["geometry"])) for _, r in z_blocks.iterrows()])
        z_geom = z_fc.geometry().intersection(study_geom_94, maxError=1)
        cdl_ha = float(
            cdl_sb.multiply(pixel_ha).reduceRegion(ee.Reducer.sum(), z_geom, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
            .getInfo().get("cropland", 0.0)
        )
        dwr_ha = float(sub_sb["area_ha"].sum())
        rows.append(
            {
                "region": ZONE_LABELS[z],
                "dwr_polygons": len(sub_sb),
                "dwr_ha": round(dwr_ha, 2),
                "dwr_acres": round(dwr_ha * 2.47105, 1),
                "cdl_221_ha": round(cdl_ha, 2),
                "cdl_221_acres": round(cdl_ha * 2.47105, 1),
                "reference_note": "",
            }
        )

    with open(Path(_project_root) / "outputs" / "m1_fields" / "v003" / "area_adjusted_estimate.json", "r", encoding="utf-8") as f:
        area_est = json.load(f)

    tot_dwr = sum(r["dwr_ha"] for r in rows)
    tot_cdl = sum(r["cdl_221_ha"] for r in rows)
    rows.append(
        {
            "region": "Total Land-Only Study Area (94 blocks)",
            "dwr_polygons": len(sb_gdf),
            "dwr_ha": round(tot_dwr, 2),
            "dwr_acres": round(tot_dwr * 2.47105, 1),
            "cdl_221_ha": round(tot_cdl, 2),
            "cdl_221_acres": round(tot_cdl * 2.47105, 1),
            "reference_note": (
                f"Olofsson area-adjusted: {area_est['area_adjusted_ha']:,.1f} ha "
                f"(95% CI [{area_est['ci95_low_ha']:,.1f}, {area_est['ci95_high_ha']:,.1f}] ha); "
                f"DWR 10m WC-land = {dwr_land_10m_ha:,.2f} ha (water overlap = {dwr_water_ha:.2f} ha)"
            ),
        }
    )

    # Santa Cruz County subset (intersected geometrically with TIGER Santa Cruz County polygon)
    sc_county_ee = (
        ee.FeatureCollection(cfg["study_area"]["clip_counties"]["collection"])
        .filter(ee.Filter.eq("STATEFP", cfg["study_area"]["clip_counties"]["statefp"]))
        .filter(ee.Filter.eq("NAME", "Santa Cruz"))
        .geometry()
    )
    sc_geom_ee = sc_county_ee.intersection(study_geom_94, maxError=1)
    sc_poly_3310 = gpd.GeoSeries([shape(sc_geom_ee.getInfo())], crs="EPSG:4326").to_crs(crs).iloc[0].buffer(0)
    sc_sb = gpd.clip(sb_gdf, sc_poly_3310)
    sc_sb = sc_sb[~sc_sb.geometry.is_empty]
    sc_dwr_ha = float(sc_sb.geometry.area.sum() / 1e4)
    sc_cdl_ha = float(
        cdl_sb.multiply(pixel_ha).reduceRegion(ee.Reducer.sum(), sc_geom_ee, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo().get("cropland", 0.0)
    )
    rows.append(
        {
            "region": "Santa Cruz County subset (in study area)",
            "dwr_polygons": len(sc_sb),
            "dwr_ha": round(sc_dwr_ha, 2),
            "dwr_acres": round(sc_dwr_ha * 2.47105, 1),
            "cdl_221_ha": round(sc_cdl_ha, 2),
            "cdl_221_acres": round(sc_cdl_ha * 2.47105, 1),
            "reference_note": "2022 Santa Cruz County Crop Report: ~2,500 acres (~1,012 ha)",
        }
    )

    out_df = pd.DataFrame(rows)
    out_csv = out_dir / "dwr_2022_area_by_band_and_county.csv"
    out_df.to_csv(out_csv, index=False)
    print(out_df.to_string(index=False))
    print(f"  Saved area table -> {out_csv}")
    return out_df


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v004"
    out_dir.mkdir(parents=True, exist_ok=True)

    _, study_geom_94, _, _, _ = get_land_blocks_and_geoms(cfg)
    dwr_gdf = fetch_dwr_2022_bbox(cfg)
    _, sb_gdf = clip_and_filter_strawberries(dwr_gdf, study_geom_94, cfg, out_dir)
    sb_gdf = build_field_to_cell_lookup(sb_gdf, cfg, out_dir)

    # Save final strawberry GeoParquet (EPSG:3310) and report size
    sb_gp = out_dir / "m1_fields_dwr_2022.geoparquet"
    sb_gdf.to_parquet(sb_gp, index=False)
    size_mb = sb_gp.stat().st_size / 1e6
    print(f"\nSaved strawberry GeoParquet ({len(sb_gdf)} polygons, {size_mb:.3f} MB) -> {sb_gp}")

    tid = upload_dwr_ee_asset(sb_gdf, gee_project)
    report_band_and_county_areas(sb_gdf, cfg, gee_project, study_geom_94, out_dir)
    print(f"\n11_fetch_dwr_2022.py completed cleanly in {time.time() - t0:.1f}s (EE Task: {tid}).")


if __name__ == "__main__":
    main()
