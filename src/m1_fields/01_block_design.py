"""Generate block design map and spatial splits for Module 1 Benchmark.

Outputs:
    - outputs/m1_fields/v001/benchmark/block_design_map.png
    - outputs/m1_fields/v001/benchmark/blocks_summary.csv
"""

import os
import sys
from pathlib import Path
import geopandas as gpd
import matplotlib.pyplot as plt
from shapely.geometry import shape

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# Avoid Matplotlib cache permission warnings on Windows
os.environ["MPLCONFIGDIR"] = str(Path(_project_root) / ".tmp" / "matplotlib")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

from src.common.config import load_config
from src.common.ee_init import init_ee
from src.m1_fields.blocks import get_study_area_blocks


def main():
    cfg = load_config()
    init_ee()

    print("Building study area and 4 km blocks...")
    study_geom, blocks_fc, df = get_study_area_blocks(cfg)

    # Save summary table
    summary_path = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "blocks_summary.csv"
    summary_df = df.groupby(["zone", "split"])["block_id"].agg(["count", list]).reset_index()
    summary_df.to_csv(summary_path, index=False)
    print(f"Saved block summary to {summary_path}")

    # Build GeoDataFrame
    geoms = [shape(g) for g in df["geometry"]]
    gdf = gpd.GeoDataFrame(df.drop(columns=["geometry"]), geometry=geoms, crs="EPSG:3310")

    # Render Block Design Map
    fig, ax = plt.subplots(figsize=(10, 11), dpi=200)

    # Train blocks
    train_gdf = gdf[gdf["split"] == "train"]
    test_gdf = gdf[gdf["split"] == "test"]

    train_gdf.plot(
        ax=ax,
        facecolor="#a6c8e0",
        edgecolor="#3a5a78",
        linewidth=0.8,
        label=f"Train Blocks (n={len(train_gdf)})"
    )
    test_gdf.plot(
        ax=ax,
        facecolor="#f5a623",
        edgecolor="#8c4300",
        linewidth=1.2,
        label=f"Test Blocks (n={len(test_gdf)})"
    )

    # Annotate block IDs
    for _, row in gdf.iterrows():
        centroid = row.geometry.centroid
        font_weight = "bold" if row["split"] == "test" else "normal"
        color = "#4a2800" if row["split"] == "test" else "#1b354f"
        ax.text(
            centroid.x, centroid.y, str(row["block_id"]),
            ha="center", va="center", fontsize=6, fontweight=font_weight, color=color
        )

    # Zone demarcation lines in EPSG:3310
    min_x, max_x = gdf.total_bounds[0] - 2000, gdf.total_bounds[2] + 2000
    ax.axhline(-128000, color="#d9534f", linestyle="--", linewidth=1.5, alpha=0.8)
    ax.text(max_x - 1000, -127000, "Coastal Pajaro / Castroville boundary (y = -128 km)",
            color="#d9534f", fontsize=8, ha="right", va="bottom", fontstyle="italic", fontweight="bold")

    ax.axhline(-145000, color="#d9534f", linestyle="--", linewidth=1.5, alpha=0.8)
    ax.text(max_x - 1000, -144000, "Castroville / Inland Salinas boundary (y = -145 km)",
            color="#d9534f", fontsize=8, ha="right", va="bottom", fontstyle="italic", fontweight="bold")

    ax.set_title(
        "Hidden Heat: 2022 Spatial Block Design (4 km Blocks, 70/30 Split)\n"
        "Provisional: accuracy pending NAIP hand labels",
        fontsize=12, fontweight="bold", pad=12
    )
    ax.set_xlabel("California Albers Easting (m, EPSG:3310)", fontsize=9)
    ax.set_ylabel("California Albers Northing (m, EPSG:3310)", fontsize=9)
    ax.legend(loc="lower left", framealpha=0.9, fontsize=9)
    ax.grid(True, linestyle=":", alpha=0.5)

    out_map = Path(_project_root) / "outputs" / "m1_fields" / "v001" / "benchmark" / "block_design_map.png"
    plt.tight_layout()
    plt.savefig(out_map, dpi=200)
    plt.close()
    print(f"Block design map successfully saved to: {out_map}")


if __name__ == "__main__":
    main()
