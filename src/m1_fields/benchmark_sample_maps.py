"""Generate 3 NAIP Sample Inspection Maps for Module 1 Benchmark.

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


def fetch_chip_image(ee_image: ee.Image, region: ee.Geometry, dimensions: int = 500) -> Image.Image:
    """Fetch an Earth Engine visualization image via getThumbURL."""
    url = ee_image.getThumbURL({
        "region": region,
        "dimensions": dimensions,
        "format": "png"
    })
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content))


def main():
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()
    init_ee()
    gee_project = get_secret("GEE_PROJECT_ID")

    print("Loading models and assets for sample map rendering...")
    # 1. RF mask from completed asset
    rf_asset = ee.Image(f"projects/{gee_project}/assets/hidden_heat/m1_mask_rf_2022")

    # 2. kNN classifier
    training_fc = ee.FeatureCollection(f"projects/{gee_project}/assets/hidden_heat/m1_train_samples_2022")
    feature_names = [f"A{i:02d}" for i in range(64)]
    knn_classifier = (
        ee.Classifier.smileKNN(k=7)
        .train(features=training_fc, classProperty="stratum", inputProperties=feature_names)
    )

    # 3. NAIP and CDL
    naip_col = ee.ImageCollection("USDA/NAIP/DOQQ").filterDate("2022-01-01", "2022-12-31")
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
        print(f"Rendering benchmark chip for {s['name']}...")
        pt = ee.Geometry.Point([s["center_lon"], s["center_lat"]])
        box = pt.buffer(s["box_size_m"] / 2.0).bounds(1, proj)

        # High-res NAIP base RGB
        naip_box = naip_col.filterBounds(box).mosaic().select(["R", "G", "B"])
        naip_vis = naip_box.visualize(min=0, max=255)

        # kNN prediction over box
        ae_box = (
            ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL")
            .filterDate("2022-01-01", "2022-12-31")
            .filterBounds(box)
            .mosaic()
            .select(feature_names)
            .clip(box)
        )
        raw_knn = ae_box.classify(knn_classifier).eq(1)
        knn_filtered = raw_knn.updateMask(raw_knn.connectedPixelCount(50, True).gte(50)).selfMask()
        knn_vis = naip_vis.blend(knn_filtered.visualize(palette=["#e41a1c"], opacity=0.6))

        # RF prediction from asset
        rf_mask = rf_asset.clip(box).eq(1).selfMask()
        rf_vis = naip_vis.blend(rf_mask.visualize(palette=["#377eb8"], opacity=0.6))

        # CDL 221 outline/mask
        cdl_mask = cdl_sb.clip(box).selfMask()
        cdl_vis = naip_vis.blend(cdl_mask.visualize(palette=["#ff7f00"], opacity=0.65))

        # Fetch PNG chips
        img_naip = fetch_chip_image(naip_vis, box)
        img_knn = fetch_chip_image(knn_vis, box)
        img_rf = fetch_chip_image(rf_vis, box)
        img_cdl = fetch_chip_image(cdl_vis, box)

        # Plot 4-panel figure
        fig, axes = plt.subplots(1, 4, figsize=(16, 4.5), dpi=200)

        axes[0].imshow(img_naip)
        axes[0].set_title("NAIP 2022 True Color (0.6 m)", fontsize=10, fontweight="bold")
        axes[0].axis("off")

        axes[1].imshow(img_knn)
        axes[1].set_title("kNN (k=7) Mask (Red, 10 m)", fontsize=10, fontweight="bold")
        axes[1].axis("off")

        axes[2].imshow(img_rf)
        axes[2].set_title("Random Forest (100) Mask (Blue, 10 m)", fontsize=10, fontweight="bold")
        axes[2].axis("off")

        axes[3].imshow(img_cdl)
        axes[3].set_title("CDL 2022 Strawberry 221 (Orange, 30 m)", fontsize=10, fontweight="bold")
        axes[3].axis("off")

        fig.suptitle(
            f"Hidden Heat 2022 Benchmark: {s['name']}\n"
            "Provisional: accuracy pending NAIP hand labels (Agreement is not accuracy)",
            fontsize=11, fontweight="bold", y=0.98
        )

        out_png = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / f"sample_map_{s['id']}.png"
        plt.tight_layout()
        plt.savefig(out_png, dpi=200)
        plt.close()
        print(f"Successfully saved sample map: {out_png}")


if __name__ == "__main__":
    main()
