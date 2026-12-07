"""Field mapping (DWR/Land IQ), Monterey Bay shoreline/zones, and field-to-cell lookup."""

from hiddenheat.fields.dwr import filter_dwr_fields, load_dwr_fields
from hiddenheat.fields.lookup import (
    NATIVE_ERA5LAND_TRANSFORM,
    assign_fields_nearest_legacy,
    assign_fields_to_native_cells,
    build_native_cell_polygon,
    native_era5land_pixel_center,
)
from hiddenheat.fields.zones import (
    TIGERWEB_PLACES_SOURCE,
    ZONE_BANDS_KM,
    ZONE_LABELS,
    ZONE_ORDER,
    assign_distance_zone,
    compute_distance_for_3310_coords,
    fetch_tigerweb_places,
    find_nearest_tiger_place,
    get_open_ocean_polygon_3310,
    sample_distance_to_coast_km,
)

__all__ = [
    "ZONE_BANDS_KM",
    "ZONE_LABELS",
    "ZONE_ORDER",
    "TIGERWEB_PLACES_SOURCE",
    "assign_distance_zone",
    "get_open_ocean_polygon_3310",
    "sample_distance_to_coast_km",
    "compute_distance_for_3310_coords",
    "fetch_tigerweb_places",
    "find_nearest_tiger_place",
    "load_dwr_fields",
    "filter_dwr_fields",
    "NATIVE_ERA5LAND_TRANSFORM",
    "native_era5land_pixel_center",
    "build_native_cell_polygon",
    "assign_fields_nearest_legacy",
    "assign_fields_to_native_cells",
]
