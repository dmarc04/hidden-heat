"""Compute Module 1 Benchmark Tables (Hectares by Zone and Pixel Agreement).

Outputs:
    - outputs/m1_fields/v001/benchmark/strawberry_hectares_by_zone.csv
    - outputs/m1_fields/v001/benchmark/pixel_agreement.csv
"""

import sys
from pathlib import Path
import pandas as pd

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import load_config, get_secret
from src.common.ee_init import init_ee
from src.m1_fields.blocks import get_study_area_blocks


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    print("Building study area blocks...")
    study_geom, blocks_fc, block_df = get_study_area_blocks(cfg)

    rf_asset_id = f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022"
    rf_img = ee.Image(rf_asset_id)
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221)

    # 1. Zonal Hectares
    print("Computing zonal strawberry hectares...")
    zones = ["coastal_pajaro", "castroville_margin", "inland_salinas"]
    zone_labels = {
        "coastal_pajaro": "Coastal Pajaro",
        "castroville_margin": "Castroville Margin",
        "inland_salinas": "Inland Salinas"
    }

    zonal_rows = []
    for z in zones:
        z_geom = blocks_fc.filter(ee.Filter.eq("zone", z)).geometry()
        rf_sum = rf_img.reduceRegion(ee.Reducer.sum(), z_geom, 10, maxPixels=1e9).getInfo().get("strawberry_mask", 0) or 0
        cdl_sum = cdl_sb.reduceRegion(ee.Reducer.sum(), z_geom, 30, maxPixels=1e9).getInfo().get("cropland", 0) or 0

        # RF is 10m (1 pixel = 100 m² = 0.01 ha); CDL is 30m (1 pixel = 900 m² = 0.09 ha)
        rf_ha = round(rf_sum * 0.01, 1)
        cdl_ha = round(cdl_sum * 0.09, 1)

        zonal_rows.append({
            "zone": zone_labels[z],
            "rf_hectares": rf_ha,
            "cdl_221_hectares": cdl_ha,
            "knn_hectares": "PENDING (Task CDYE3FDQP6EGU3PS6EGEMLLT)",
            "status": "provisional: accuracy pending NAIP hand labels"
        })

    total_rf = round(sum(r["rf_hectares"] for r in zonal_rows), 1)
    total_cdl = round(sum(r["cdl_221_hectares"] for r in zonal_rows), 1)
    zonal_rows.append({
        "zone": "Total Study Area",
        "rf_hectares": total_rf,
        "cdl_221_hectares": total_cdl,
        "knn_hectares": "PENDING (Task CDYE3FDQP6EGU3PS6EGEMLLT)",
        "status": "provisional: accuracy pending NAIP hand labels"
    })

    hectares_df = pd.DataFrame(zonal_rows)
    out_hectares = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "strawberry_hectares_by_zone.csv"
    hectares_df.to_csv(out_hectares, index=False)
    print(f"Saved zonal hectares to: {out_hectares}")
    print(hectares_df.to_string())

    # 2. Pixel Agreement Matrix (RF vs CDL 221 over Study Area)
    print("\nComputing pixel agreement matrix across study area (30 m scale)...")
    # Bit 0: RF (1), Bit 1: CDL (2)
    rf_30m = rf_img.reproject(crs="EPSG:3310", scale=30)
    combo = rf_30m.multiply(1).add(cdl_sb.multiply(2)).rename("combo")

    hist = combo.reduceRegion(
        reducer=ee.Reducer.frequencyHistogram(),
        geometry=study_geom,
        scale=30,
        maxPixels=1e9
    ).getInfo().get("combo", {})

    combo_labels = {
        0: "Neither (both negative)",
        1: "Random Forest only (CDL 221 negative)",
        2: "CDL 221 only (Random Forest negative)",
        3: "Both Agree (Random Forest + CDL 221 positive)"
    }

    total_px = sum(hist.values()) if hist else 1
    agreement_rows = []
    for code, label in combo_labels.items():
        cnt = hist.get(str(code), 0) or 0
        ha = round(cnt * 0.09, 1)
        pct = round(100.0 * cnt / total_px, 3)
        agreement_rows.append({
            "code": code,
            "agreement_class": label,
            "pixel_count_30m": int(cnt),
            "area_hectares": ha,
            "percent_of_study_area": pct,
            "knn_agreement": "PENDING (Task CDYE3FDQP6EGU3PS6EGEMLLT)",
            "status": "provisional: accuracy pending NAIP hand labels"
        })

    agreement_df = pd.DataFrame(agreement_rows)
    out_agreement = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "pixel_agreement.csv"
    agreement_df.to_csv(out_agreement, index=False)
    print(f"\nSaved pixel agreement to: {out_agreement}")
    print(agreement_df.to_string())


if __name__ == "__main__":
    main()
