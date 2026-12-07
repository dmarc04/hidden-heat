"""Earth Engine initialization and study-area geometry builder.

Moved verbatim from src/common/ee_init.py and src/common/check_catalog.py.
Credentials (GEE_PROJECT_ID) are read strictly from .env — never hard-coded.
"""

import sys
from typing import Any, Dict, Optional, Tuple

import ee

from hiddenheat.config import get_secret


def init_ee(project_id: Optional[str] = None, verbose: bool = False) -> None:
    """Initialize the Earth Engine Python API using GEE_PROJECT_ID from .env."""
    if project_id is None:
        project_id = get_secret("GEE_PROJECT_ID", required=True)

    try:
        ee.Initialize(project=project_id)
    except Exception as exc:
        if verbose:
            print(f"Standard initialization failed ({exc}); attempting ee.Authenticate()...", file=sys.stderr)
        try:
            ee.Authenticate()
            ee.Initialize(project=project_id)
        except Exception as auth_exc:
            raise ee.EEException(
                f"Failed to authenticate and initialize Earth Engine with project '{project_id}': {auth_exc}"
            ) from auth_exc


def build_study_area(cfg: Dict[str, Any]) -> Tuple[ee.Geometry, int, float]:
    """Build the study area geometry (bbox clipped to TIGER counties) and area in km^2."""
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
