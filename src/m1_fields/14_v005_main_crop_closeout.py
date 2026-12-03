"""Module 1 v005 Close-Out: DWR 2022 Final (MAIN_CROP == T20) Lookup, Full-County Check & 4-Class Map.

Purpose:
    Finalizes Module 1 using the approved field map definition: DWR/Land IQ 2022 Final
    Statewide Crop Mapping restricted to MAIN_CROP == 'T20' (spring-summer 2022 strawberry
    harvest footprint; any-column T20 kept as a sensitivity note only).
    1. Rebuilds field_to_cell_lookup.csv and strawberry_ha_per_era5_cell.csv (13 M2 v001 cells)
       in outputs/m1_fields/v005/, plus band and Santa Cruz study-area subset totals.
    2. Queries DWR 2022 Final REST service for MAIN_CROP == 'T20' across FULL Santa Cruz and
       FULL Monterey counties and compares gross field area against each county's published
       2022 Crop Report harvested strawberry acreage (USDA NASS / CDFA County Ag Commissioners'
       2022 compilation CSV), reporting DWR / Crop Report ratios.
    3. Recomputes the 10 m 4-class DWR (MAIN_CROP == T20) vs CDL 221 agreement table and
       renders the updated EPSG:3310 study-area map with a calibrated 10 km scale bar.

Inputs:
    - config.yaml, outputs/m1_fields/v004/m1_fields_dwr_2022.geoparquet,
      outputs/m1_fields/v003/area_adjusted_estimate.json,
      outputs/m2_wbgt/v001/cell_wbgt_summary_2022.csv.
    - Earth Engine asset: projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022
      (filtered server-side to MAIN_CROP == 'T20').
    - DWR 2022 Final MapServer REST API (full-county query for Santa Cruz & Monterey).

Outputs (outputs/m1_fields/v005/):
    - outputs/m1_fields/v005/m1_fields_dwr_main_2022.geoparquet
    - outputs/m1_fields/v005/field_to_cell_lookup.csv
    - outputs/m1_fields/v005/strawberry_ha_per_era5_cell.csv
    - outputs/m1_fields/v005/dwr_main_2022_area_by_band_and_county.csv
    - outputs/m1_fields/v005/county_crop_report_comparison.csv
    - outputs/m1_fields/v005/pixel_agreement_dwr_main_vs_cdl.csv
    - outputs/m1_fields/v005/study_area_dwr_main_vs_cdl_4class_map.png

How to run:
    .venv\\Scripts\\python src/m1_fields/14_v005_main_crop_closeout.py
"""

import importlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict

import ee
import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from shapely.geometry import shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    ZONE_LABELS,
    ZONE_ORDER,
    compute_distance_for_3310_coords,
)

_m08 = importlib.import_module("src.m1_fields.08_train_samples_and_water_audit")
_m10 = importlib.import_module("src.m1_fields.10_export_winner_and_maps")
_m11 = importlib.import_module("src.m1_fields.11_fetch_dwr_2022")
get_land_blocks_and_geoms = _m08.get_land_blocks_and_geoms
fetch_png = _m10.fetch_png
draw_10km_scale_bar = _m10.draw_10km_scale_bar
DWR_2022_REST_URL = _m11.DWR_2022_REST_URL

# Verified official 2022 County Agricultural Commissioners' strawberry harvested acreage
# Source: USDA NASS / CDFA 2022 County Agricultural Commissioners' Report Data CSV (opened & verified 2026-12-03)
AGCOMM_2022_CSV_URL = (
    "https://www.nass.usda.gov/sites/default/files/Statistics_by_State/California/"
    "Publications/AgComm/2022/County_Ag_Commissioner_Report_2022_data_by_commodity.csv"
)
AGCOMM_2022_PDF_URL = (
    "https://www.nass.usda.gov/sites/default/files/Statistics_by_State/California/"
    "Publications/AgComm/2022/2022_county_agricultural_commissioner_report_revised.pdf"
)
COUNTY_REPORT_2022_ACRES: Dict[str, float] = {
    "Santa Cruz": 2570.0,   # Berries, Strawberries, All ($220,013,000)
    "Monterey": 11000.0,    # Berries, Strawberries, All ($958,774,000)
}
ACRES_TO_HA = 0.40468564224


# ===== SECTION 1: Rebuild v005 MAIN_CROP == T20 Lookup, Per-Cell & Band Totals =====

def build_v005_lookup_and_bands(
    cfg: Dict[str, Any],
    study_geom_94: ee.Geometry,
    out_dir: Path,
) -> gpd.GeoDataFrame:
    """Filter v004 DWR strawberries to MAIN_CROP == T20 and rebuild lookup, per-cell & band CSVs."""
    print("--- ITEM 1: REBUILDING v005 LOOKUP & BAND TOTALS (DWR 2022 FINAL, MAIN_CROP == T20) ---")
    crs = cfg["project"]["crs_analysis"]
    v004_gp = Path(_project_root) / "outputs" / "m1_fields" / "v004" / "m1_fields_dwr_2022.geoparquet"
    sb_all = gpd.read_parquet(v004_gp)

    sb_main = sb_all[sb_all["MAIN_CROP"].fillna("").astype(str).str.strip().str.upper() == "T20"].copy().reset_index(drop=True)
    sb_main["field_id"] = np.arange(1, len(sb_main) + 1, dtype=int)
    assert len(sb_main) == 1459, f"Expected 1,459 MAIN_CROP == T20 polygons, got {len(sb_main)}"

    # Save MAIN_CROP == T20 GeoParquet
    out_gp = out_dir / "m1_fields_dwr_main_2022.geoparquet"
    sb_main.to_parquet(out_gp, index=False)
    print(f"  Saved MAIN_CROP == T20 GeoParquet ({len(sb_main)} fields, {out_gp.stat().st_size / 1e6:.3f} MB) -> {out_gp}")

    # Rebuild field_to_cell_lookup.csv and strawberry_ha_per_era5_cell.csv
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
    sb_main[lookup_cols].to_csv(lookup_csv, index=False)

    m2_cells = pd.read_csv(Path(_project_root) / "outputs" / "m2_wbgt" / "v001" / "cell_wbgt_summary_2022.csv")
    agg = sb_main.groupby("cell_id").agg(field_count=("field_id", "count"), strawberry_ha=("area_ha", "sum")).reset_index()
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

    print("\nMAIN_CROP == T20 strawberry ha and fields per ERA5-Land cell (13 M2 v001 cells):")
    print(per_cell.to_string(index=False))
    print(f"  Total across 13 cells: {int(per_cell['field_count'].sum())} fields, {per_cell['strawberry_ha'].sum():,.2f} ha")

    # Band totals + Santa Cruz study-area subset (side-by-side with CDL 221 & Olofsson)
    v004_band = pd.read_csv(Path(_project_root) / "outputs" / "m1_fields" / "v004" / "dwr_2022_area_by_band_and_county.csv")
    cdl_by_region = dict(zip(v004_band["region"], v004_band["cdl_221_ha"]))

    with open(Path(_project_root) / "outputs" / "m1_fields" / "v003" / "area_adjusted_estimate.json", "r", encoding="utf-8") as f:
        area_est = json.load(f)

    rows = []
    for z in ZONE_ORDER:
        sub = sb_main[sb_main["zone"] == z]
        ha = float(sub["area_ha"].sum())
        reg = ZONE_LABELS[z]
        cdl_ha = float(cdl_by_region[reg])
        rows.append(
            {
                "region": reg,
                "dwr_main_fields": len(sub),
                "dwr_main_ha": round(ha, 2),
                "dwr_main_acres": round(ha * 2.47105, 1),
                "cdl_221_ha": round(cdl_ha, 2),
                "reference_note": "",
            }
        )

    tot_ha = sum(r["dwr_main_ha"] for r in rows)
    tot_cdl = sum(r["cdl_221_ha"] for r in rows)
    rows.append(
        {
            "region": "Total Land-Only Study Area (94 blocks)",
            "dwr_main_fields": len(sb_main),
            "dwr_main_ha": round(tot_ha, 2),
            "dwr_main_acres": round(tot_ha * 2.47105, 1),
            "cdl_221_ha": round(tot_cdl, 2),
            "reference_note": (
                f"Olofsson area-adjusted: {area_est['area_adjusted_ha']:,.1f} ha "
                f"(95% CI [{area_est['ci95_low_ha']:,.1f}, {area_est['ci95_high_ha']:,.1f}] ha); "
                f"Any-col T20 sensitivity: 9,967.8 ha (2,056 fields)"
            ),
        }
    )

    # Geometric clip to TIGER Santa Cruz County inside study_geom_94
    sc_county_ee = (
        ee.FeatureCollection(cfg["study_area"]["clip_counties"]["collection"])
        .filter(ee.Filter.eq("STATEFP", cfg["study_area"]["clip_counties"]["statefp"]))
        .filter(ee.Filter.eq("NAME", "Santa Cruz"))
        .geometry()
    )
    sc_geom_ee = sc_county_ee.intersection(study_geom_94, maxError=1)
    sc_poly_3310 = gpd.GeoSeries([shape(sc_geom_ee.getInfo())], crs="EPSG:4326").to_crs(crs).iloc[0].buffer(0)
    sc_sb = gpd.clip(sb_main, sc_poly_3310)
    sc_sb = sc_sb[~sc_sb.geometry.is_empty]
    sc_ha = float(sc_sb.geometry.area.sum() / 1e4)
    rows.append(
        {
            "region": "Santa Cruz County subset (in study area)",
            "dwr_main_fields": len(sc_sb),
            "dwr_main_ha": round(sc_ha, 2),
            "dwr_main_acres": round(sc_ha * 2.47105, 1),
            "cdl_221_ha": round(float(cdl_by_region["Santa Cruz County subset (in study area)"]), 2),
            "reference_note": "2022 Santa Cruz Crop Report (USDA NASS AgComm): 2,570 harvested ac (1,040.0 ha)",
        }
    )

    band_df = pd.DataFrame(rows)
    band_csv = out_dir / "dwr_main_2022_area_by_band_and_county.csv"
    band_df.to_csv(band_csv, index=False)
    print("\nMAIN_CROP == T20 area by unified distance band & Santa Cruz study-area subset:")
    print(band_df.to_string(index=False))
    return sb_main


# ===== SECTION 2: Full-County DWR 2022 MAIN_CROP == T20 Query vs 2022 County Crop Reports =====

def run_full_county_check(cfg: Dict[str, Any], out_dir: Path) -> pd.DataFrame:
    """Query DWR 2022 Final REST for MAIN_CROP == T20 across FULL Santa Cruz & Monterey counties."""
    print("\n--- ITEM 2: FULL-COUNTY DWR 2022 (MAIN_CROP == T20) vs 2022 COUNTY CROP REPORTS ---")
    crs = cfg["project"]["crs_analysis"]
    where = "MAIN_CROP = 'T20' AND COUNTY IN ('Santa Cruz', 'Monterey')"

    id_resp = requests.get(
        f"{DWR_2022_REST_URL}/query",
        params={"where": where, "returnIdsOnly": "true", "f": "json"},
        timeout=30,
    )
    id_resp.raise_for_status()
    oids = sorted(id_resp.json().get("objectIds") or [])
    print(f"  Full-county query `{where}` returned {len(oids)} OBJECTIDs.")
    assert len(oids) > 0, "Zero full-county T20 polygons returned!"

    feats = []
    chunk_size = 500
    for start in range(0, len(oids), chunk_size):
        chunk = oids[start : start + chunk_size]
        r = requests.post(
            f"{DWR_2022_REST_URL}/query",
            data={
                "objectIds": ",".join(str(x) for x in chunk),
                "outFields": "OBJECTID,DataStatus,COUNTY,MAIN_CROP,ACRES",
                "returnGeometry": "true",
                "outSR": 4326,
                "f": "geojson",
            },
            timeout=60,
        )
        r.raise_for_status()
        feats.extend(r.json().get("features", []))

    assert len(feats) == len(oids), f"Fetched {len(feats)} != {len(oids)}"
    gdf = gpd.GeoDataFrame.from_features(feats, crs="EPSG:4326").to_crs(crs)
    gdf["geometry"] = gdf["geometry"].make_valid()
    gdf["area_ha_3310"] = gdf.geometry.area / 1e4
    gdf["area_acres_3310"] = gdf["area_ha_3310"] * 2.4710538147

    rows = []
    for county in ["Santa Cruz", "Monterey"]:
        sub = gdf[gdf["COUNTY"] == county]
        dwr_ha = float(sub["area_ha_3310"].sum())
        dwr_ac = float(sub["area_acres_3310"].sum())
        dwr_attr_ac = float(sub["ACRES"].sum())
        rep_ac = COUNTY_REPORT_2022_ACRES[county]
        rep_ha = rep_ac * ACRES_TO_HA
        ratio = dwr_ac / rep_ac
        rows.append(
            {
                "county": county,
                "dwr_fields_full_county": len(sub),
                "dwr_gross_ha_3310": round(dwr_ha, 2),
                "dwr_gross_acres_3310": round(dwr_ac, 1),
                "dwr_attr_acres_sum": round(dwr_attr_ac, 1),
                "crop_report_harvested_acres": round(rep_ac, 1),
                "crop_report_harvested_ha": round(rep_ha, 2),
                "dwr_to_report_ratio": round(ratio, 3),
                "note": "DWR polygons = gross field area (includes headlands, roads, turn rows); Crop Report = net harvested acres",
            }
        )

    # Combined 2-county row
    tot_dwr_ac = sum(r["dwr_gross_acres_3310"] for r in rows)
    tot_dwr_ha = sum(r["dwr_gross_ha_3310"] for r in rows)
    tot_rep_ac = sum(r["crop_report_harvested_acres"] for r in rows)
    tot_rep_ha = sum(r["crop_report_harvested_ha"] for r in rows)
    rows.append(
        {
            "county": "Combined (Santa Cruz + Monterey)",
            "dwr_fields_full_county": sum(r["dwr_fields_full_county"] for r in rows),
            "dwr_gross_ha_3310": round(tot_dwr_ha, 2),
            "dwr_gross_acres_3310": round(tot_dwr_ac, 1),
            "dwr_attr_acres_sum": round(sum(r["dwr_attr_acres_sum"] for r in rows), 1),
            "crop_report_harvested_acres": round(tot_rep_ac, 1),
            "crop_report_harvested_ha": round(tot_rep_ha, 2),
            "dwr_to_report_ratio": round(tot_dwr_ac / tot_rep_ac, 3),
            "note": "DWR polygons = gross field area (includes headlands, roads, turn rows); Crop Report = net harvested acres",
        }
    )

    comp_df = pd.DataFrame(rows)
    out_csv = out_dir / "county_crop_report_comparison.csv"
    comp_df.to_csv(out_csv, index=False)
    print(comp_df[["county", "dwr_fields_full_county", "dwr_gross_ha_3310", "dwr_gross_acres_3310", "crop_report_harvested_acres", "crop_report_harvested_ha", "dwr_to_report_ratio"]].to_string(index=False))
    print(f"  Crop Report Source (verified): {AGCOMM_2022_CSV_URL}")
    print(f"  Saved full-county comparison -> {out_csv}")
    return comp_df


# ===== SECTION 3: Updated 4-Class DWR (MAIN_CROP == T20) vs CDL 221 Map & Area Table =====

def render_v005_4class_map_and_table(
    cfg: Dict[str, Any],
    gee_project: str,
    study_geom_94: ee.Geometry,
    block_df: pd.DataFrame,
    out_dir: Path,
) -> pd.DataFrame:
    """Compute 10 m 4-class agreement table and render EPSG:3310 map for MAIN_CROP == T20 vs CDL 221."""
    print("\n--- ITEM 3: 4-CLASS AGREEMENT TABLE & MAP (DWR MAIN_CROP == T20 vs CDL 221, EPSG:3310) ---")
    crs = cfg["project"]["crs_analysis"]
    proj = ee.Projection(crs)
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    is_water = wc.eq(80).unmask(1)
    land_mask_94 = is_land.clip(study_geom_94).selfMask()
    pixel_ha = ee.Image.pixelArea().divide(1e4)

    # Filter already-uploaded DWR 2022 asset server-side to MAIN_CROP == 'T20'
    dwr_main_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_fields_dwr_2022").filter(
        ee.Filter.eq("MAIN_CROP", "T20")
    )
    ee_cnt = int(dwr_main_fc.size().getInfo())
    print(f"  Verified EE asset filter MAIN_CROP == 'T20': {ee_cnt} polygons")
    assert ee_cnt == 1459, f"Expected 1459 MAIN_CROP == T20 polygons in EE asset, got {ee_cnt}"

    dwr_raw = ee.Image(0).byte().paint(dwr_main_fc, 1).rename("dwr_main")
    dwr_water_ha = float(
        dwr_raw.And(is_water).multiply(pixel_ha)
        .reduceRegion(ee.Reducer.sum(), study_geom_94, scale=10, crs=crs, maxPixels=1e9, tileScale=4)
        .getInfo().get("dwr_main", 0.0)
    )
    print(f"  DWR MAIN_CROP == T20 overlap on WorldCover water (10 m): {dwr_water_ha:.2f} ha")

    dwr_sb = dwr_raw.And(is_land)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land)

    # 0=Neither (light grey), 1=CDL-only (orange), 2=DWR-only (blue), 3=Both (emerald)
    cls4 = (
        ee.Image(0)
        .where(cdl_sb.And(dwr_sb.Not()), 1)
        .where(dwr_sb.And(cdl_sb.Not()), 2)
        .where(dwr_sb.And(cdl_sb), 3)
        .updateMask(land_mask_94)
        .byte()
        .rename("code")
    )

    grouped = (
        pixel_ha.updateMask(land_mask_94).rename("area_ha")
        .addBands(cls4)
        .reduceRegion(
            reducer=ee.Reducer.sum().group(groupField=1, groupName="code"),
            geometry=study_geom_94,
            scale=10,
            crs=crs,
            maxPixels=1e9,
            tileScale=4,
        )
        .getInfo()
        .get("groups", [])
    )
    area_by_code = {int(g["code"]): float(g["sum"]) for g in grouped}
    tot_ha = sum(area_by_code.values())

    labels4 = {
        3: "Both (DWR MAIN_CROP=T20 + CDL 221)",
        2: "DWR-only (DWR MAIN_CROP=T20, CDL != 221)",
        1: "CDL-only (CDL 221, DWR MAIN_CROP != T20)",
        0: "Neither (land)",
    }
    rows = []
    for c in [3, 2, 1, 0]:
        ha = area_by_code.get(c, 0.0)
        rows.append(
            {
                "code": c,
                "agreement_class": labels4[c],
                "area_hectares": round(ha, 2),
                "percent_of_land_area": round(100.0 * ha / tot_ha, 3) if tot_ha > 0 else 0.0,
            }
        )
    ag_df = pd.DataFrame(rows)
    ag_csv = out_dir / "pixel_agreement_dwr_main_vs_cdl.csv"
    ag_df.to_csv(ag_csv, index=False)
    print(ag_df.to_string(index=False))

    # Render EPSG:3310 map with 10 km scale bar
    bounds_3310 = study_geom_94.bounds(1, proj).coordinates().get(0).getInfo()
    xs = [p[0] for p in bounds_3310]
    ys = [p[1] for p in bounds_3310]
    min_x, max_x = min(xs) - 1000.0, max(xs) + 1000.0
    min_y, max_y = min(ys) - 1000.0, max(ys) + 1000.0
    rect_3310 = ee.Geometry.Rectangle([min_x, min_y, max_x, max_y], proj, False)

    palette4 = ["#e0e0e0", "#e66101", "#2166ac", "#1b9e77"]
    vis4 = cls4.visualize(min=0, max=3, palette=palette4)
    img4 = fetch_png(vis4, rect_3310, dimensions=1200, crs=crs)

    land_df = block_df[~block_df["is_water_block"]].copy()
    coords_3310 = [(int(r["block_id"]), float(r["x_center"]), float(r["y_center"])) for _, r in land_df.iterrows()]
    dist_df = compute_distance_for_3310_coords(coords_3310, cfg).rename(columns={"id": "block_id"})
    land_df = land_df.drop(columns=["zone"]).merge(dist_df, on="block_id", how="left")
    land_gdf = gpd.GeoDataFrame(land_df.drop(columns=["geometry"]), geometry=[shape(g) for g in land_df["geometry"]], crs=crs)

    fig, ax = plt.subplots(figsize=(10, 11.5), dpi=220)
    ax.set_facecolor("#d9edf7")
    ax.imshow(img4, extent=[min_x, max_x, min_y, max_y], origin="upper", interpolation="nearest")

    for z, ls in [("coastal", ":"), ("mid_valley", "--"), ("inland", "-.")]:
        z_gdf = land_gdf[land_gdf["zone"] == z]
        if not z_gdf.empty:
            z_gdf.dissolve().boundary.plot(ax=ax, color="#333333", linewidth=0.9, linestyle=ls, alpha=0.65)

    draw_10km_scale_bar(ax, min_x + 2500.0, min_y + 2600.0)
    ax.annotate(
        "N",
        xy=(max_x - 3500.0, max_y - 2500.0),
        xytext=(max_x - 3500.0, max_y - 6800.0),
        ha="center",
        va="center",
        fontsize=11,
        fontweight="bold",
        arrowprops=dict(arrowstyle="-|>", color="#111111", lw=1.8),
    )

    legend_handles = [
        mpatches.Patch(color="#1b9e77", label=f"Both: DWR MAIN_CROP=T20 + CDL 221 ({area_by_code.get(3, 0):,.0f} ha)"),
        mpatches.Patch(color="#2166ac", label=f"DWR-only: MAIN_CROP=T20, CDL != 221 ({area_by_code.get(2, 0):,.0f} ha)"),
        mpatches.Patch(color="#e66101", label=f"CDL-only: CDL 221, DWR != T20 ({area_by_code.get(1, 0):,.0f} ha)"),
        mpatches.Patch(color="#e0e0e0", label=f"Neither: land ({area_by_code.get(0, 0):,.0f} ha)"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower left",
        bbox_to_anchor=(0.01, 0.08),
        framealpha=0.95,
        fontsize=8.5,
        title="DWR 2022 (MAIN_CROP=T20) vs CDL 221",
        title_fontsize=9,
    )
    ax.set_xlim(min_x, max_x)
    ax.set_ylim(min_y, max_y)
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.set_title(
        "Hidden Heat 2022: DWR/Land IQ Final (MAIN_CROP == T20) vs USDA CDL 221\n"
        "94 Land Blocks (14 >90%-water blocks & WorldCover water excluded) | EPSG:3310",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax.grid(True, linestyle=":", alpha=0.4)
    out_map = out_dir / "study_area_dwr_main_vs_cdl_4class_map.png"
    plt.tight_layout()
    plt.savefig(out_map, dpi=220)
    plt.close()
    print(f"  Saved v005 4-class DWR MAIN_CROP vs CDL map -> {out_map}")
    return ag_df


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v005"
    out_dir.mkdir(parents=True, exist_ok=True)

    _, study_geom_94, _, block_df, _ = get_land_blocks_and_geoms(cfg)
    build_v005_lookup_and_bands(cfg, study_geom_94, out_dir)
    run_full_county_check(cfg, out_dir)
    render_v005_4class_map_and_table(cfg, gee_project, study_geom_94, block_df, out_dir)
    print(f"\nM1 v005 close-out completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
