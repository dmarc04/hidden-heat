"""Vector basemap layers in EPSG:3310 (WorldCover shoreline, TIGER counties/roads/places)."""

from pathlib import Path
from typing import Any, Dict, Optional

import geopandas as gpd
import pandas as pd
from shapely.geometry import box, shape
from shapely.ops import unary_union


def load_or_fetch_basemap_layers(
    cache_dir: Path,
    cfg: Dict[str, Any],
    xmin: float = -181500.0,
    xmax: float = -130500.0,
    ymin: float = -170500.0,
    ymax: float = -108500.0,
) -> Dict[str, Any]:
    """Load cached EPSG:3310 vector basemap layers (or fetch via GEE/TIGERweb if absent)."""
    crs = cfg["project"]["crs_analysis"]
    cache_dir.mkdir(parents=True, exist_ok=True)
    ocean_pq = cache_dir / "basemap_ocean_3310.geoparquet"
    counties_pq = cache_dir / "basemap_counties_3310.geoparquet"
    places_csv = cache_dir / "basemap_places_3310.csv"
    roads_pq = cache_dir / "basemap_roads_3310.geoparquet"

    if not (ocean_pq.exists() and counties_pq.exists() and places_csv.exists()):
        import ee
        from hiddenheat.fields.zones import fetch_tigerweb_places
        from hiddenheat.weather.ee_client import init_ee

        init_ee()
        padded_region = ee.Geometry.BBox(-122.15, 36.42, -121.38, 37.12)
        wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
        water_binary = wc.eq(80).unmask(1).clip(padded_region)
        open_ocean = (
            water_binary.focalMin(radius=750, kernelType="circle", units="meters")
            .focalMax(radius=750, kernelType="circle", units="meters")
            .gt(0)
            .selfMask()
            .byte()
        )
        ocean_fc = open_ocean.reduceToVectors(
            geometry=padded_region, crs=crs, scale=100, geometryType="polygon",
            eightConnected=True, maxPixels=1e8, bestEffort=False,
        )
        polys_3310 = list(gpd.GeoSeries([shape(f["geometry"]) for f in ocean_fc.getInfo()["features"]], crs="EPSG:4326").to_crs(crs))
        ocean_poly = max(polys_3310, key=lambda g: g.area)
        gpd.GeoDataFrame({"name": ["Monterey_Bay_Pacific"]}, geometry=[ocean_poly], crs=crs).to_parquet(ocean_pq)

        c_feats = (
            ee.FeatureCollection("TIGER/2018/Counties")
            .filter(ee.Filter.eq("STATEFP", "06"))
            .filter(ee.Filter.inList("NAME", ["Santa Cruz", "Monterey", "San Benito", "Santa Clara"]))
            .getInfo()["features"]
        )
        gpd.GeoDataFrame(
            [{"NAME": f["properties"]["NAME"], "geometry": shape(f["geometry"])} for f in c_feats],
            crs="EPSG:4326",
        ).to_crs(crs).to_parquet(counties_pq)

        places_df = fetch_tigerweb_places(cfg)
        targets = ["Watsonville", "Aptos", "Moss Landing", "Castroville", "Marina", "Salinas"]
        places_df[places_df["basename"].isin(targets)].to_csv(places_csv, index=False)

        r_feats = (
            ee.FeatureCollection("TIGER/2016/Roads")
            .filterBounds(padded_region)
            .filter(ee.Filter.inList("rttyp", ["U", "S"]))
            .getInfo()["features"]
        )
        r_rows = [
            {"fullname": str(f["properties"].get("fullname") or ""), "geometry": shape(f["geometry"])}
            for f in r_feats
            if str(f["properties"].get("fullname") or "") in ("State Hwy 1", "State Rte 1", "US Hwy 101")
        ]
        if r_rows:
            gpd.GeoDataFrame(r_rows, crs="EPSG:4326").to_crs(crs).to_parquet(roads_pq)

    ocean_poly = gpd.read_parquet(ocean_pq).geometry.iloc[0].simplify(150.0, preserve_topology=True)
    counties_gdf = gpd.read_parquet(counties_pq)
    places_df = pd.read_csv(places_csv)
    roads_gdf: Optional[gpd.GeoDataFrame] = gpd.read_parquet(roads_pq) if roads_pq.exists() else None
    if roads_gdf is not None:
        roads_gdf = roads_gdf[roads_gdf["fullname"].isin(["State Hwy 1", "State Rte 1", "US Hwy 101"])].copy()

    frame_box = box(xmin, ymin, xmax, ymax)
    inner_frame = box(xmin + 300, ymin + 300, xmax - 300, ymax - 300)
    land_mask = frame_box.difference(ocean_poly.buffer(0))

    sc_poly = counties_gdf[counties_gdf["NAME"] == "Santa Cruz"].geometry.iloc[0].buffer(0)
    mo_poly = counties_gdf[counties_gdf["NAME"] == "Monterey"].geometry.iloc[0].buffer(0)
    sb_poly = counties_gdf[counties_gdf["NAME"] == "San Benito"].geometry.iloc[0].buffer(0)
    scl_poly = counties_gdf[counties_gdf["NAME"] == "Santa Clara"].geometry.iloc[0].buffer(0)

    sc_mo_border = sc_poly.boundary.intersection(mo_poly.boundary).intersection(land_mask)
    other_county_borders = unary_union([
        mo_poly.boundary.intersection(sb_poly.boundary),
        sc_poly.boundary.intersection(scl_poly.boundary),
        sb_poly.boundary.intersection(scl_poly.boundary),
    ]).intersection(land_mask)

    roads_clip = None
    if roads_gdf is not None:
        roads_clip = roads_gdf.copy()
        roads_clip["geometry"] = roads_clip.geometry.intersection(land_mask)
        roads_clip = roads_clip[~roads_clip.geometry.is_empty]

    return {
        "crs": crs,
        "bounds": (xmin, xmax, ymin, ymax),
        "ocean_clip": ocean_poly.intersection(frame_box),
        "coastline_geom": ocean_poly.boundary.intersection(inner_frame),
        "sc_mo_border": sc_mo_border,
        "other_county_borders": other_county_borders,
        "places_df": places_df,
        "roads_clip": roads_clip,
    }
