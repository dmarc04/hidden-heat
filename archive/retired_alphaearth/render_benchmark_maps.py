"""Render 3 NAIP Benchmark Inspection Maps.

Outputs:
    - outputs/m1_fields/v001/benchmark/sample_map_coastal.png
    - outputs/m1_fields/v001/benchmark/sample_map_midvalley.png
    - outputs/m1_fields/v001/benchmark/sample_map_inland.png
"""

import os
import sys
import io
from pathlib import Path
import requests
from PIL import Image
import matplotlib.pyplot as plt

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import ee
from src.common.config import load_config, get_secret
from src.common.ee_init import init_ee


def fetch_image(ee_img: ee.Image, region: ee.Geometry, dimensions: int = 500) -> Image.Image:
    url = ee_img.getThumbURL({
        "region": region,
        "dimensions": dimensions,
        "format": "png"
    })
    resp = requests.get(url, timeout=45)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content))


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    print("Loading datasets and assets...")
    naip = ee.ImageCollection("USDA/NAIP/DOQQ").filterDate("2022-01-01", "2022-12-31")
    rf_asset = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022")
    cdl_sb = ee.Image("USDA/NASS/CDL/2022").select("cropland").eq(221)

    samples = [
        {
            "id": "coastal",
            "name": "Coastal Pajaro (Watsonville West)",
            "center_lon": -121.785,
            "center_lat": 36.905,
            "box_size_m": 1200
        },
        {
            "id": "midvalley",
            "name": "Mid-Valley (Castroville Margin)",
            "center_lon": -121.745,
            "center_lat": 36.755,
            "box_size_m": 1200
        },
        {
            "id": "inland",
            "name": "Inland Salinas (Salinas North)",
            "center_lon": -121.645,
            "center_lat": 36.695,
            "box_size_m": 1200
        }
    ]

    proj = ee.Projection("EPSG:3310")

    for s in samples:
        print(f"Rendering {s['name']}...")
        pt = ee.Geometry.Point([s["center_lon"], s["center_lat"]])
        box = pt.buffer(s["box_size_m"] / 2.0).bounds(1, proj)

        # Base NAIP
        naip_box = naip.filterBounds(box).mosaic().select(["R", "G", "B"])
        naip_vis = naip_box.visualize(min=0, max=255)

        # RF overlay
        rf_mask = rf_asset.clip(box).eq(1).selfMask()
        rf_vis = naip_vis.blend(rf_mask.visualize(palette=["#2b83ba"], opacity=0.55))

        # CDL overlay
        cdl_mask = cdl_sb.clip(box).selfMask()
        cdl_vis = naip_vis.blend(cdl_mask.visualize(palette=["#fdae61"], opacity=0.65))

        # Fetch PNGs
        img_naip = fetch_image(naip_vis, box)
        img_rf = fetch_image(rf_vis, box)
        img_cdl = fetch_image(cdl_vis, box)

        fig, axes = plt.subplots(1, 4, figsize=(17, 4.5), dpi=200)

        axes[0].imshow(img_naip)
        axes[0].set_title("1. NAIP 2022 True Color (0.6 m)", fontsize=10, fontweight="bold")
        axes[0].axis("off")

        axes[1].imshow(img_rf)
        axes[1].set_title("2. Random Forest 10 m Mask (Blue)", fontsize=10, fontweight="bold")
        axes[1].axis("off")

        axes[2].imshow(img_cdl)
        axes[2].set_title("3. USDA CDL 221 30 m (Orange)", fontsize=10, fontweight="bold")
        axes[2].axis("off")

        # kNN Panel note
        axes[3].set_facecolor("#f8f9fa")
        axes[3].text(
            0.5, 0.5,
            "kNN (k=7) Mask Export\nRunning in Earth Engine Batch Queue\n\n"
            "Task ID: CDYE3FDQP6EGU3PS6EGEMLLT\n"
            "Status: RUNNING (~15-20 min)\n\n"
            "Asset Target:\nprojects/<YOUR_GEE_PROJECT_ID>/assets/\nhidden_heat/m1_mask_knn_2022\n\n"
            "(Will render once batch task finishes)",
            ha="center", va="center", fontsize=8.5, color="#495057",
            bbox=dict(boxstyle="round,pad=1", facecolor="#e9ecef", edgecolor="#ced4da", alpha=0.9)
        )
        axes[3].set_title("4. kNN (k=7) 10 m Mask", fontsize=10, fontweight="bold")
        axes[3].axis("off")

        fig.suptitle(
            f"Hidden Heat 2022 Prototype Benchmark: {s['name']}\n"
            "Provisional: accuracy pending NAIP hand labels (Agreement is not accuracy)",
            fontsize=11, fontweight="bold", y=0.98
        )

        out_png = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / f"sample_map_{s['id']}.png"
        plt.tight_layout()
        plt.savefig(out_png, dpi=200)
        plt.close()
        print(f"Saved: {out_png}")


if __name__ == "__main__":
    main()
