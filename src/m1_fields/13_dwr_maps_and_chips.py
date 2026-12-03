"""Module 1 v004 Item 6: 4-Class DWR vs CDL Study-Area Map (EPSG:3310) & 2 NAIP Audit Chips.

Purpose:
    1. Rasterizes projects/<GEE_PROJECT_ID>/assets/hidden_heat/m1_fields_dwr_2022 at 10 m
       (EPSG:3310, 94 land blocks, WorldCover water excluded) and computes the exact 4-class
       pixelArea() agreement table (Both / DWR-only / CDL-only / Neither).
    2. Renders the 4-class study-area comparison PNG map in EPSG:3310 with a calibrated 10 km
       scale bar, north arrow, unified distance-band boundaries, and 'Neither' in light grey.
    3. Renders 2 NAIP 2022 audit chips (~1.1 km x 1.1 km, 0.6 m True Color + overlays, actual
       NAIP flight date range 2022-05-14 to 2022-05-19, nearest US Census TIGERweb place):
       - outputs/m1_fields/v004/naip_chip_dwr_only.png
       - outputs/m1_fields/v004/naip_chip_cdl_only.png

Inputs:
    - config.yaml, Earth Engine asset m1_fields_dwr_2022, USDA/NASS/CDL/2022,
      USDA/NAIP/DOQQ (2022), ESA/WorldCover/v200.

Outputs (outputs/m1_fields/v004/):
    - outputs/m1_fields/v004/pixel_agreement_dwr_vs_cdl.csv
    - outputs/m1_fields/v004/study_area_dwr_vs_cdl_4class_map.png
    - outputs/m1_fields/v004/naip_chip_dwr_only.png
    - outputs/m1_fields/v004/naip_chip_cdl_only.png

How to run:
    .venv\\Scripts\\python src/m1_fields/13_dwr_maps_and_chips.py
"""

import importlib
import os
import sys
import time
from pathlib import Path

import ee
import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import pandas as pd
from shapely.geometry import shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import get_secret, load_config
from src.common.ee_init import init_ee
from src.common.zones import (
    TIGERWEB_PLACES_SOURCE,
    compute_distance_for_3310_coords,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    sample_distance_to_coast_km,
)

_m08 = importlib.import_module("src.m1_fields.08_train_samples_and_water_audit")
_m10 = importlib.import_module("src.m1_fields.10_export_winner_and_maps")
get_land_blocks_and_geoms = _m08.get_land_blocks_and_geoms
fetch_png = _m10.fetch_png
draw_10km_scale_bar = _m10.draw_10km_scale_bar


def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    out_dir = Path(_project_root) / "outputs" / "m1_fields" / "v004"
    crs = cfg["project"]["crs_analysis"]
    proj = ee.Projection(crs)

    _, study_geom_94, _, block_df, _ = get_land_blocks_and_geoms(cfg)
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    is_land = wc.neq(80).unmask(0)
    land_mask_94 = is_land.clip(study_geom_94).selfMask()
    pixel_ha = ee.Image.pixelArea().divide(1e4)

    dwr_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_fields_dwr_2022")
    dwr_sb = ee.Image(0).byte().paint(dwr_fc, 1).And(is_land).rename("dwr_sb")
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221).unmask(0).And(is_land).rename("cdl_sb")

    # 1. Exact 10 m 4-class agreement table (EPSG:3310, 94 land blocks, WorldCover water excluded)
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

    print("--- ITEM 6a: 10 m 4-CLASS AGREEMENT TABLE (DWR 2022 vs CDL 221, 94 LAND BLOCKS) ---")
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
        3: "Both (DWR T20 + CDL 221)",
        2: "DWR-only (DWR T20, CDL != 221)",
        1: "CDL-only (CDL 221, DWR != T20)",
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
    ag_csv = out_dir / "pixel_agreement_dwr_vs_cdl.csv"
    ag_df.to_csv(ag_csv, index=False)
    print(ag_df.to_string(index=False))

    # 2. 4-Class Study-Area Map (EPSG:3310, 10 km scale bar, Neither in light grey)
    print("\n--- ITEM 6b: RENDERING 4-CLASS STUDY-AREA MAP (DWR vs CDL, EPSG:3310, 10 km SCALE BAR) ---")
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
        mpatches.Patch(color="#1b9e77", label=f"Both: DWR T20 + CDL 221 ({area_by_code.get(3, 0):,.0f} ha)"),
        mpatches.Patch(color="#2166ac", label=f"DWR-only: DWR T20, CDL != 221 ({area_by_code.get(2, 0):,.0f} ha)"),
        mpatches.Patch(color="#e66101", label=f"CDL-only: CDL 221, DWR != T20 ({area_by_code.get(1, 0):,.0f} ha)"),
        mpatches.Patch(color="#e0e0e0", label=f"Neither: land ({area_by_code.get(0, 0):,.0f} ha)"),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower left",
        bbox_to_anchor=(0.01, 0.08),
        framealpha=0.95,
        fontsize=8.5,
        title="DWR 2022 Final vs CDL 221 (10 m)",
        title_fontsize=9,
    )
    ax.set_xlim(min_x, max_x)
    ax.set_ylim(min_y, max_y)
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.set_title(
        "Hidden Heat 2022: DWR/Land IQ Final Strawberries (T20) vs USDA CDL 221\n"
        "94 Land Blocks (14 >90%-water blocks & WorldCover water excluded) | EPSG:3310",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )
    ax.grid(True, linestyle=":", alpha=0.4)
    out_map = out_dir / "study_area_dwr_vs_cdl_4class_map.png"
    plt.tight_layout()
    plt.savefig(out_map, dpi=220)
    plt.close()
    print(f"  Saved 4-class DWR vs CDL study-area map -> {out_map}")

    # 3. Two NAIP 2022 Audit Chips (DWR-only & CDL-only)
    print("\n--- ITEM 6c: RENDERING 2 NAIP 2022 AUDIT CHIPS (DWR-ONLY & CDL-ONLY) ---")
    naip_col = ee.ImageCollection("USDA/NAIP/DOQQ").filterDate("2022-01-01", "2022-12-31")
    places_df = fetch_tigerweb_places(cfg)

    dwr_only_core = dwr_sb.And(cdl_sb.Not()).focalMin(30, "square", "meters").rename("core")
    cdl_only_core = dwr_sb.Not().And(cdl_sb).focalMin(30, "square", "meters").rename("core")

    for key, title, core_img, chip_seed in [
        ("dwr_only", "DWR-Only Field (DWR T20 = 1, CDL 221 = 0)", dwr_only_core, 42),
        ("cdl_only", "CDL-Only Patch (CDL 221 = 1, DWR T20 = 0)", cdl_only_core, 107),
    ]:
        feats = (
            core_img.selfMask()
            .stratifiedSample(numPoints=1, classBand="core", region=study_geom_94, scale=30, seed=chip_seed, geometries=True)
            .getInfo()["features"]
        )
        lon, lat = feats[0]["geometry"]["coordinates"]
        dist_km = float(sample_distance_to_coast_km([{"id": key, "longitude": lon, "latitude": lat}], cfg)["distance_to_coast_km"].iloc[0])
        pname, pdist = find_nearest_tiger_place(lon, lat, places_df, crs=crs)

        pt = ee.Geometry.Point([lon, lat])
        box = pt.buffer(550).bounds(1, proj)  # ~1.1 km x 1.1 km

        # Report actual NAIP acquisition date(s) at this chip
        chip_naip = naip_col.filterBounds(box)
        chip_dates = sorted(set(chip_naip.aggregate_array("system:time_start").map(lambda t: ee.Date(t).format("YYYY-MM-dd")).getInfo()))
        date_str = ", ".join(chip_dates)

        naip_vis = chip_naip.mosaic().select(["R", "G", "B"]).visualize(min=0, max=255)
        dwr_vis = naip_vis.blend(dwr_sb.clip(box).selfMask().visualize(palette=["#2196f3"], opacity=0.50))
        cdl_vis = naip_vis.blend(cdl_sb.clip(box).selfMask().visualize(palette=["#ff6f00"], opacity=0.55))

        ov_cls = (
            ee.Image(0)
            .where(dwr_sb.And(cdl_sb.Not()), 1)
            .where(dwr_sb.Not().And(cdl_sb), 2)
            .where(dwr_sb.And(cdl_sb), 3)
            .clip(box)
            .selfMask()
        )
        ov_vis = naip_vis.blend(ov_cls.visualize(min=1, max=3, palette=["#2196f3", "#ff6f00", "#00e676"], opacity=0.55))

        img_naip = fetch_png(naip_vis, box, dimensions=550)
        img_dwr = fetch_png(dwr_vis, box, dimensions=550)
        img_cdl = fetch_png(cdl_vis, box, dimensions=550)
        img_ov = fetch_png(ov_vis, box, dimensions=550)

        fig, axes = plt.subplots(1, 4, figsize=(17.5, 4.8), dpi=200)
        axes[0].imshow(img_naip); axes[0].set_title(f"NAIP True Color ({date_str})", fontsize=9.5, fontweight="bold")
        axes[1].imshow(img_dwr); axes[1].set_title("DWR 2022 T20 Polygons (Blue)", fontsize=9.5, fontweight="bold")
        axes[2].imshow(img_cdl); axes[2].set_title("CDL 221 30 m (Orange)", fontsize=9.5, fontweight="bold")
        axes[3].imshow(img_ov); axes[3].set_title("Overlay (Green=Both, Blue=DWR, Orange=CDL)", fontsize=9.0, fontweight="bold")
        for ax in axes:
            ax.plot(img_naip.size[0] / 2.0, img_naip.size[1] / 2.0, "+", color="#ffff00", markersize=11, markeredgewidth=1.8)
            ax.axis("off")

        fig.suptitle(
            f"NAIP 2022 Audit Chip — {title}\n"
            f"Near {pname} ({pdist:.1f} km) | {lat:.4f}°N, {abs(lon):.4f}°W | Shoreline dist: {dist_km:.2f} km (~1.1 km box)",
            fontsize=10.5,
            fontweight="bold",
            y=0.98,
        )
        fig.text(
            0.01,
            0.01,
            f"Place label: nearest place from {TIGERWEB_PLACES_SOURCE}. NAIP flight date: {date_str}. Yellow crosshair = chip center.",
            fontsize=7.5,
            color="#444444",
        )
        out_chip = out_dir / f"naip_chip_{key}.png"
        plt.tight_layout(rect=[0, 0.03, 1, 0.91])
        plt.savefig(out_chip, dpi=200)
        plt.close()
        print(f"  Saved chip ({key}) at ({lat:.4f}, {lon:.4f}) near {pname} (NAIP {date_str}) -> {out_chip}")

    print(f"\n13_dwr_maps_and_chips.py completed cleanly in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
