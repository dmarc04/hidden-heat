"""Unit tests for native ERA5-Land 0.1-deg pixel geometry and field-to-cell assignment.

Verifies:
  1. Native pixel center calculation from crsTransform=[0.1, 0, -180.05, 0, -0.1, 90.05],
     explicitly confirming CIMIS Station 214 (Salinas South II: 36.625619, -121.537889)
     maps to native center (36.6, -121.5) and all 4 active stations land on exact tenths.
  2. Native pixel polygon bounds span [center - 0.05, center + 0.05].
  3. Field assignment on real sample DWR fields (data/sample/sample_dwr_fields_20.csv):
     fields inside valid native pixels bind directly to their containing pixel
     (is_sea_masked_borrowed=False), while fields inside sea-masked coastal pixels
     ((36.9, -121.9) and (36.8, -121.8)) borrow from the nearest valid native pixel
     (is_sea_masked_borrowed=True) with logged distances and conserved hectares.
"""

import unittest
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from hiddenheat.config import get_project_root
from hiddenheat.fields.lookup import (
    assign_fields_to_native_cells,
    build_native_cell_polygon,
    format_native_cell_id,
    native_era5land_pixel_center,
)


class TestNativeGrid(unittest.TestCase):
    """Tests for native ERA5-Land crsTransform alignment and field assignment."""

    def test_station_214_native_pixel_center(self):
        """Station 214 (Salinas South II: 36.625619, -121.537889) lands on (36.6, -121.5)."""
        lat_c, lon_c = native_era5land_pixel_center(36.625619, -121.537889)
        self.assertAlmostEqual(lat_c, 36.6, places=6)
        self.assertAlmostEqual(lon_c, -121.5, places=6)
        self.assertEqual(format_native_cell_id(lat_c, lon_c), "N36.6_W121.5")
        self.assertEqual(format_native_cell_id(36.9, -121.8), "N36.9_W121.8")

        poly = build_native_cell_polygon(lat_c, lon_c)
        minx, miny, maxx, maxy = poly.bounds
        self.assertAlmostEqual(minx, -121.55, places=5)
        self.assertAlmostEqual(maxx, -121.45, places=5)
        self.assertAlmostEqual(miny, 36.55, places=5)
        self.assertAlmostEqual(maxy, 36.65, places=5)
        self.assertTrue(poly.contains(Point(-121.537889, 36.625619)))

    def test_all_four_active_cimis_stations_native_centers(self):
        """All 4 active 2022 CIMIS stations map to their exact native 0.1-deg pixel centers."""
        expected = {
            209: ((36.913083, -121.823650), (36.9, -121.8)),
            129: ((36.902778, -121.741930), (36.9, -121.7)),
            116: ((36.716806, -121.691890), (36.7, -121.7)),
            214: ((36.625619, -121.537889), (36.6, -121.5)),
        }
        for sid, ((lat, lon), (exp_lat, exp_lon)) in expected.items():
            got_lat, got_lon = native_era5land_pixel_center(lat, lon)
            self.assertAlmostEqual(got_lat, exp_lat, places=6, msg=f"Station {sid} lat mismatch")
            self.assertAlmostEqual(got_lon, exp_lon, places=6, msg=f"Station {sid} lon mismatch")

    def test_field_assignment_valid_vs_sea_masked_fallback(self):
        """Real sample DWR fields bind to containing valid pixel or nearest valid pixel if sea-masked."""
        root = get_project_root()
        sample_csv = root / "data" / "sample" / "sample_dwr_fields_20.csv"
        self.assertTrue(sample_csv.exists(), f"Missing sample file: {sample_csv}")

        df = pd.read_csv(sample_csv)
        df["field_id"] = [f"sample_{i + 1:02d}" for i in range(len(df))]
        # Represent each sample field by a small 50 m square around its real EPSG:3310 centroid
        geoms = [
            Point(float(r["centroid_x_3310"]), float(r["centroid_y_3310"])).buffer(25.0)
            for _, r in df.iterrows()
        ]
        sb_gdf = gpd.GeoDataFrame(df, geometry=geoms, crs="EPSG:3310")

        # Valid native land pixels (deliberately excluding sea-masked (36.9,-121.9) and (36.8,-121.8))
        valid_cells = pd.DataFrame(
            [
                {"cell_id": "cell_01", "latitude": 37.0, "longitude": -121.9, "nearest_place": "Aptos CDP", "distance_to_coast_km": 3.30, "zone": "coastal"},
                {"cell_id": "cell_02", "latitude": 37.0, "longitude": -121.8, "nearest_place": "Corralitos CDP", "distance_to_coast_km": 8.99, "zone": "coastal"},
                {"cell_id": "cell_03", "latitude": 37.0, "longitude": -121.7, "nearest_place": "Interlaken CDP", "distance_to_coast_km": 16.29, "zone": "mid_valley"},
                {"cell_id": "cell_04", "latitude": 36.9, "longitude": -121.8, "nearest_place": "Pajaro Dunes CDP", "distance_to_coast_km": 3.22, "zone": "coastal"},
                {"cell_id": "cell_05", "latitude": 36.9, "longitude": -121.7, "nearest_place": "Pajaro CDP", "distance_to_coast_km": 11.21, "zone": "mid_valley"},
                {"cell_id": "cell_06", "latitude": 36.9, "longitude": -121.6, "nearest_place": "Aromas CDP", "distance_to_coast_km": 19.35, "zone": "mid_valley"},
                {"cell_id": "cell_07", "latitude": 36.8, "longitude": -121.7, "nearest_place": "Elkhorn CDP", "distance_to_coast_km": 7.93, "zone": "coastal"},
                {"cell_id": "cell_08", "latitude": 36.8, "longitude": -121.6, "nearest_place": "Prunedale CDP", "distance_to_coast_km": 16.84, "zone": "mid_valley"},
                {"cell_id": "cell_10", "latitude": 36.7, "longitude": -121.8, "nearest_place": "Marina city", "distance_to_coast_km": 0.81, "zone": "coastal"},
                {"cell_id": "cell_11", "latitude": 36.7, "longitude": -121.7, "nearest_place": "Boronda CDP", "distance_to_coast_km": 9.61, "zone": "coastal"},
                {"cell_id": "cell_12", "latitude": 36.7, "longitude": -121.6, "nearest_place": "Salinas city", "distance_to_coast_km": 18.47, "zone": "mid_valley"},
                {"cell_id": "cell_13", "latitude": 36.7, "longitude": -121.5, "nearest_place": "Salinas city", "distance_to_coast_km": 27.37, "zone": "inland"},
                {"cell_id": "cell_16", "latitude": 36.6, "longitude": -121.7, "nearest_place": "Spreckels CDP", "distance_to_coast_km": 12.72, "zone": "mid_valley"},
                {"cell_id": "cell_17", "latitude": 36.6, "longitude": -121.6, "nearest_place": "Spreckels CDP", "distance_to_coast_km": 20.94, "zone": "inland"},
                {"cell_id": "cell_18", "latitude": 36.6, "longitude": -121.5, "nearest_place": "Chualar CDP", "distance_to_coast_km": 29.40, "zone": "inland"},
            ]
        )

        assigned, per_cell, sea_log = assign_fields_to_native_cells(sb_gdf, valid_cells, crs="EPSG:3310")

        # Total fields and hectares must be conserved exactly
        self.assertEqual(len(assigned), len(df))
        self.assertEqual(int(per_cell["field_count"].sum()), len(df))
        self.assertAlmostEqual(float(per_cell["strawberry_ha"].sum()), float(df["area_ha"].sum()), places=1)

        # Compute exact ground-truth sea-masked count directly from native pixel centers of the 20 real fields
        valid_lookup = {
            (round(float(r["latitude"]), 1), round(float(r["longitude"]), 1)): str(r["cell_id"])
            for _, r in valid_cells.iterrows()
        }
        expected_borrowed = sum(
            1
            for _, r in df.iterrows()
            if tuple(round(v, 1) for v in native_era5land_pixel_center(r["centroid_lat"], r["centroid_lon"])) not in valid_lookup
        )
        self.assertGreaterEqual(expected_borrowed, 7)

        n_borrowed = int(assigned["is_sea_masked_borrowed"].sum())
        n_direct = int((~assigned["is_sea_masked_borrowed"]).sum())
        self.assertEqual(n_borrowed, expected_borrowed)
        self.assertEqual(n_direct, len(df) - expected_borrowed)
        self.assertEqual(int(sea_log["field_count"].sum()), expected_borrowed)

        # Every direct field must have been assigned to the exact cell matching its native pixel center
        for _, r in assigned[~assigned["is_sea_masked_borrowed"]].iterrows():
            key = (round(float(r["native_pixel_lat"]), 1), round(float(r["native_pixel_lon"]), 1))
            self.assertEqual(r["cell_id"], valid_lookup[key])

        # Every sea-masked field must have a logged positive distance and belong to one of the two sea-masked pixels
        for _, r in assigned[assigned["is_sea_masked_borrowed"]].iterrows():
            key = (round(float(r["native_pixel_lat"]), 1), round(float(r["native_pixel_lon"]), 1))
            self.assertIn(key, {(36.9, -121.9), (36.8, -121.8)})
            self.assertGreater(float(r["dist_to_cell_km"]), 0.0)

    def test_native_lattice_and_stations_inside_paired_pixel_polygons(self):
        """Every native cell centre lies on the 0.1-deg lattice and every CIMIS station lies inside its paired pixel polygon."""
        from hiddenheat.fields.lookup import NATIVE_ERA5LAND_TRANSFORM

        root = get_project_root()
        meta_csv = root / "outputs" / "m2_wbgt" / "v004" / "native_cells_meta_2022.csv"
        st_csv = root / "outputs" / "m2_wbgt" / "v004" / "cimis_station_metadata_native_2022.csv"

        # 1. Verify exact affine crsTransform constants
        self.assertEqual(NATIVE_ERA5LAND_TRANSFORM, (0.1, 0.0, -180.05, 0.0, -0.1, 90.05))
        dx, _, x0, _, dy, y0 = NATIVE_ERA5LAND_TRANSFORM

        # Helper building exact native pixel polygon from crsTransform [0.1, 0, -180.05, 0, -0.1, 90.05]
        def pixel_poly_from_transform(lat_c: float, lon_c: float):
            import math
            from shapely.geometry import box

            col = math.floor((lon_c - x0) / dx)
            row = math.floor((lat_c - y0) / dy)
            x_min = x0 + col * dx
            x_max = x0 + (col + 1) * dx
            y_max = y0 + row * dy
            y_min = y0 + (row + 1) * dy
            return box(x_min, y_min, x_max, y_max)

        # 2. Check all 23 native v004 cell centres (or fallback to 4 station native centres if outputs/ absent)
        if meta_csv.exists():
            cells = pd.read_csv(meta_csv)
            self.assertEqual(len(cells), 23)
            for _, r in cells.iterrows():
                lat_c, lon_c = float(r["latitude"]), float(r["longitude"])
                self.assertLess(abs(lon_c * 10.0 - round(lon_c * 10.0)), 1e-6, f"Non-lattice lon {lon_c}")
                self.assertLess(abs(lat_c * 10.0 - round(lat_c * 10.0)), 1e-6, f"Non-lattice lat {lat_c}")
                self.assertEqual(str(r["cell_id"]), format_native_cell_id(lat_c, lon_c))

        # 3. Check each of the 4 active CIMIS station points lies strictly inside its paired native pixel polygon
        if st_csv.exists():
            st_df = pd.read_csv(st_csv)
            stations = [
                (int(r["station_id"]), float(r["latitude"]), float(r["longitude"]), float(r["paired_cell_lat"]), float(r["paired_cell_lon"]))
                for _, r in st_df.iterrows()
            ]
        else:
            stations = [
                (209, 36.913083, -121.823650, 36.9, -121.8),
                (129, 36.902778, -121.741930, 36.9, -121.7),
                (116, 36.716806, -121.691890, 36.7, -121.7),
                (214, 36.625619, -121.537889, 36.6, -121.5),
            ]

        self.assertEqual(len(stations), 4)
        for sid, slat, slon, clat, clon in stations:
            self.assertLess(abs(clon * 10.0 - round(clon * 10.0)), 1e-6)
            self.assertLess(abs(clat * 10.0 - round(clat * 10.0)), 1e-6)
            poly = pixel_poly_from_transform(clat, clon)
            self.assertTrue(
                poly.contains(Point(slon, slat)),
                f"Station {sid} ({slat}, {slon}) is NOT inside paired pixel polygon ({clat}, {clon}): {poly.bounds}",
            )


if __name__ == "__main__":
    unittest.main()
