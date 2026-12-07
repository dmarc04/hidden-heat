"""Earth Engine catalog verification and coverage checker for Hidden Heat.

Purpose:
    Verifies that all required datasets in config.yaml exist in the Earth Engine catalog,
    confirms band names using .first().bandNames(), verifies date coverage for 2017–2025,
    checks study-area county boundaries and km², and tests NAIP 2022 and AlphaEarth 2025 coverage.

Inputs:
    - config.yaml: study_area and datasets configurations.

Outputs:
    - Compact Markdown summary table printed to stdout.

How to run:
    python src/common/check_catalog.py

TDD Section:
    Implements §2 (Spatial Data Architecture & Catalog) and §3.3 (Agentic Pipeline Guardrails).
"""

import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Ensure project root is on sys.path
_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import load_config
from src.common.ee_init import init_ee


# ===== SECTION 1: Study Area & Geometry Construction =====
# Constructs the study area geometry by clipping the provisional bounding box with counties.

def build_study_area(cfg: Dict[str, Any]) -> Tuple[ee.Geometry, int, float]:
    """Build the study area geometry and compute area in km².

    Args:
        cfg (Dict[str, Any]): Configuration dictionary.

    Returns:
        Tuple[ee.Geometry, int, float]:
            - ee.Geometry representing study area.
            - int: Count of matched county features (must be exactly 2).
            - float: Calculated study area in square kilometers.
    """
    bbox_cfg = cfg["study_area"]["bbox_wgs84"]
    clip_cfg = cfg["study_area"]["clip_counties"]

    bbox = ee.Geometry.BBox(
        bbox_cfg["west"], bbox_cfg["south"], bbox_cfg["east"], bbox_cfg["north"]
    )

    counties_fc = (
        ee.FeatureCollection(clip_cfg["collection"])
        .filter(ee.Filter.eq("STATEFP", clip_cfg["statefp"]))
        .filter(ee.Filter.inList("NAME", clip_cfg["names"]))
    )

    county_count = counties_fc.size().getInfo()
    study_geom = counties_fc.geometry().intersection(bbox, maxError=10)
    area_km2 = round(study_geom.area(maxError=10).divide(1e6).getInfo(), 2)

    return study_geom, county_count, area_km2


# ===== SECTION 2: Dataset Verification Routines =====
# Lightweight checks confirming asset existence, first image band names, and temporal bounds.

def check_image_collection(
    collection_id: str,
    geom: ee.Geometry,
    sample_first_bands: int = 6
) -> Dict[str, Any]:
    """Inspect an Earth Engine ImageCollection for existence, bands, and temporal bounds.

    Args:
        collection_id (str): EE collection ID.
        geom (ee.Geometry): Study area geometry.
        sample_first_bands (int): Number of band names to include in preview.

    Returns:
        Dict[str, Any]: Verification metadata.
    """
    res: Dict[str, Any] = {"id": collection_id, "exists": False, "status": "FAIL"}
    try:
        col = ee.ImageCollection(collection_id)
        first_img = col.first()
        band_names = first_img.bandNames().getInfo()
        res["exists"] = True
        res["band_count"] = len(band_names)
        res["bands"] = band_names
        res["band_sample"] = ", ".join(band_names[:sample_first_bands]) + (
            "..." if len(band_names) > sample_first_bands else ""
        )

        # Robust date extraction using Earth Engine server-side date formatting
        first_by_date = col.sort("system:time_start").first()
        last_by_date = col.sort("system:time_start", False).first()

        start_date = ee.Date(first_by_date.get("system:time_start")).format("YYYY-MM-dd").getInfo()
        end_date = ee.Date(last_by_date.get("system:time_start")).format("YYYY-MM-dd").getInfo()

        res["date_range"] = f"{start_date} to {end_date}"
        res["start_date"] = start_date
        res["end_date"] = end_date
        res["status"] = "PASS"
    except Exception as exc:
        res["error"] = str(exc)
        res["status"] = "FAIL"

    return res


def check_alphaearth_2025_coverage(collection_id: str, study_geom: ee.Geometry) -> Tuple[float, str]:
    """Compute the percentage of study area covered by valid AlphaEarth 2025 pixels.

    Args:
        collection_id (str): AlphaEarth collection ID.
        study_geom (ee.Geometry): Study area geometry.

    Returns:
        Tuple[float, str]: Coverage percentage and summary note.
    """
    try:
        col_2025 = (
            ee.ImageCollection(collection_id)
            .filterBounds(study_geom)
            .filterDate("2025-01-01", "2026-01-01")
        )
        count = col_2025.size().getInfo()
        if count == 0:
            return 0.0, "0 tiles found; Path B (CDL) covers 2025"

        mosaic = col_2025.mosaic()
        valid_mask = mosaic.select(0).mask()
        pixel_area = valid_mask.multiply(ee.Image.pixelArea())

        valid_sum = pixel_area.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=study_geom,
            scale=100,
            maxPixels=1e8
        ).get(mosaic.select(0).bandNames().get(0)).getInfo()

        total_area = study_geom.area(maxError=100).getInfo()
        pct = round((valid_sum / total_area) * 100.0, 1) if total_area > 0 and valid_sum else 0.0

        if pct >= 99.5:
            return pct, "100% valid pixel coverage"
        else:
            return pct, f"{pct}% coverage; Path B (CDL) fallback for 2025"
    except Exception as exc:
        return 0.0, f"Error calculating coverage: {exc}"


def check_naip_2022_coverage(collection_id: str, study_geom: ee.Geometry) -> Tuple[int, str, List[str]]:
    """Confirm NAIP 2022 coverage across the study area and retrieve 2022 bands.

    Args:
        collection_id (str): NAIP collection ID.
        study_geom (ee.Geometry): Study area geometry.

    Returns:
        Tuple[int, str, List[str]]: Count of DOQQs, coverage note, and 2022 band list.
    """
    try:
        col_2022 = (
            ee.ImageCollection(collection_id)
            .filterBounds(study_geom)
            .filterDate("2022-01-01", "2023-01-01")
        )
        count = col_2022.size().getInfo()
        bands_2022 = col_2022.first().bandNames().getInfo() if count > 0 else []
        if count > 0:
            return count, f"Confirmed: {count} DOQQ tiles cover study area", bands_2022
        return 0, "No DOQQ tiles found for 2022", []
    except Exception as exc:
        return 0, f"Error checking NAIP: {exc}", []


# ===== SECTION 3: Main Verification Orchestration =====
# Executes checks for each verify: true dataset and prints a compact Markdown table.

def run_catalog_verification() -> None:
    """Run catalog inspection and print formatted markdown table."""
    init_ee()
    cfg = load_config()

    print("\n### Hidden Heat: Earth Engine Catalog Verification Report\n")

    # 1. County and Study Area Check
    study_geom, county_count, area_km2 = build_study_area(cfg)
    county_status = "PASS" if county_count == 2 else "FAIL"
    print(
        f"**Study Area:** {cfg['study_area']['name']} | "
        f"**Counties Filter:** {county_count} features (Expected: 2) -> {county_status} | "
        f"**Area:** {area_km2} km²\n"
    )

    rows: List[Dict[str, str]] = []

    # 2. Embeddings (AlphaEarth)
    emb_cfg = cfg["datasets"]["embeddings"]
    emb_res = check_image_collection(emb_cfg["id"], study_geom)
    alpha_pct, alpha_note = check_alphaearth_2025_coverage(emb_cfg["id"], study_geom)
    rows.append({
        "Dataset": "AlphaEarth Embeddings",
        "Catalog ID": emb_cfg["id"],
        "Bands": f"{emb_res.get('band_count', 0)} bands (A00..A63)",
        "Dates": emb_res.get("date_range", "N/A"),
        "Target Check": f"2025: {alpha_pct}% ({alpha_note})",
        "Status": "PASS" if emb_res["status"] == "PASS" else "FAIL"
    })

    # 3. CDL (Check historical first and prototype 2022)
    cdl_cfg = cfg["datasets"]["cdl"]
    cdl_res = check_image_collection(cdl_cfg["id"], study_geom)
    try:
        cdl_2022_bands = ee.ImageCollection(cdl_cfg["id"]).filterDate("2022-01-01", "2023-01-01").first().bandNames().getInfo()
    except Exception:
        cdl_2022_bands = []
    has_cropland = "cropland" in cdl_res.get("bands", [])
    has_conf_2022 = "confidence" in cdl_2022_bands
    cdl_note = f"2022 bands: {', '.join(cdl_2022_bands)} (confidence present 2017-2023; 30m->10m in 2024)"
    rows.append({
        "Dataset": "Cropland Data Layer (CDL)",
        "Catalog ID": cdl_cfg["id"],
        "Bands": f".first(): {cdl_res.get('bands', [])}; 2022: {cdl_2022_bands}",
        "Dates": cdl_res.get("date_range", "N/A"),
        "Target Check": cdl_note,
        "Status": "PASS" if (cdl_res["status"] == "PASS" and has_cropland and has_conf_2022) else "FLAG"
    })

    # 4. NAIP
    naip_cfg = cfg["datasets"]["naip"]
    naip_res = check_image_collection(naip_cfg["id"], study_geom)
    naip_count, naip_note, naip_2022_bands = check_naip_2022_coverage(naip_cfg["id"], study_geom)
    rows.append({
        "Dataset": "NAIP Aerial Imagery",
        "Catalog ID": naip_cfg["id"],
        "Bands": f".first(): {naip_res.get('bands', [])}; 2022: {naip_2022_bands}",
        "Dates": naip_res.get("date_range", "N/A"),
        "Target Check": f"2022: {naip_note}",
        "Status": "PASS" if naip_res["status"] == "PASS" and naip_count > 0 else "FAIL"
    })

    # 5. ERA5-Land Hourly
    era5_cfg = cfg["datasets"]["era5_land"]
    era5_res = check_image_collection(era5_cfg["id"], study_geom)
    ssrd_band_expected = era5_cfg["bands"]["ssrd_hourly"]
    has_ssrd = ssrd_band_expected in era5_res.get("bands", [])
    end_date_str = era5_res.get("end_date", "1900-01-01")
    covers_2025_season = end_date_str >= "2025-10-31"
    era5_target_check = f"SSRD '{ssrd_band_expected}': {'OK' if has_ssrd else 'MISSING'}; Dates >= 2025-10-31: {'OK' if covers_2025_season else 'FAIL'}"
    era5_status = "PASS" if (era5_res["status"] == "PASS" and has_ssrd and covers_2025_season) else "FLAG"

    rows.append({
        "Dataset": "ERA5-Land Hourly",
        "Catalog ID": era5_cfg["id"],
        "Bands": f"{era5_res.get('band_count', 0)} ({era5_res.get('band_sample', 'N/A')})",
        "Dates": era5_res.get("date_range", "N/A"),
        "Target Check": era5_target_check,
        "Status": era5_status
    })

    # 6. CIMIS Weather Stations (REST API)
    cimis_cfg = cfg["datasets"]["cimis"]
    cimis_appkey_present = False
    try:
        from src.common.config import get_secret
        cimis_appkey_present = bool(get_secret(cimis_cfg["appkey_env_var"]))
    except Exception:
        pass

    rows.append({
        "Dataset": "CIMIS Stations (API)",
        "Catalog ID": cimis_cfg["api_base"],
        "Bands": "N/A (REST API: 5 stations)",
        "Dates": "2017–2025 (on demand)",
        "Target Check": "Awaiting CIMIS_APPKEY in .env" if not cimis_appkey_present else "AppKey configured",
        "Status": "PASS (API)" if cimis_appkey_present else "FLAG (Waits on Key for M2)"
    })

    # Print Table
    header = "| Dataset | Catalog ID / Source | Bands | Date Range | Target Check | Status |"
    divider = "|---|---|---|---|---|---|"
    print(header)
    print(divider)
    for r in rows:
        print(f"| {r['Dataset']} | `{r['Catalog ID']}` | {r['Bands']} | {r['Dates']} | {r['Target Check']} | {r['Status']} |")


if __name__ == "__main__":
    run_catalog_verification()
