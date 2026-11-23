"""Earth Engine asset folder creation and export smoke test for Hidden Heat.

Purpose:
    Creates the project asset folder (projects/<GEE_PROJECT_ID>/assets/hidden_heat)
    and submits a minimal table export to Google Drive to confirm batch export pipelines work.

Inputs:
    - .env: GEE_PROJECT_ID.

Outputs:
    - Earth Engine asset folder.
    - Submitted Earth Engine batch task ID and initial status.

How to run:
    python src/common/smoke_test.py

TDD Section:
    Implements §4.3 (Automation & Agentic Execution Flow: batch task pipeline verification).
"""

import sys
from pathlib import Path
from typing import Dict, Any

# Ensure project root is on sys.path
_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import get_secret
from src.common.ee_init import init_ee


# ===== SECTION 1: Asset Folder Setup =====
# Ensures the project's root asset folder exists in Earth Engine.

def ensure_asset_folder(project_id: str) -> str:
    """Create the project asset folder in Earth Engine if it does not already exist.

    Args:
        project_id (str): Google Cloud / Earth Engine project ID.

    Returns:
        str: Earth Engine asset folder path.
    """
    folder_path = f"projects/{project_id}/assets/hidden_heat"
    try:
        ee.data.getAsset(folder_path)
        print(f"Asset folder already exists: {folder_path}")
    except Exception:
        try:
            ee.data.createAsset({"type": "FOLDER"}, folder_path)
            print(f"Created asset folder: {folder_path}")
        except Exception as exc:
            print(f"Note on asset folder creation ({folder_path}): {exc}")
    return folder_path


# ===== SECTION 2: Batch Export Smoke Test =====
# Submits a 1-feature FeatureCollection export to Google Drive to verify batch exports.

def run_export_smoke_test() -> Dict[str, Any]:
    """Submit a tiny test table export to Google Drive and report task status.

    Returns:
        Dict[str, Any]: Task status dictionary including id and state.
    """
    init_ee()
    project_id = get_secret("GEE_PROJECT_ID", required=True)

    folder_path = ensure_asset_folder(project_id)

    # 1-row feature collection at study area center (Watsonville)
    test_feature = ee.Feature(
        ee.Geometry.Point([-121.75, 36.8]),
        {"test": "hidden_heat_setup_smoke_test", "status": "READY"}
    )
    test_fc = ee.FeatureCollection([test_feature])

    task = ee.batch.Export.table.toDrive(
        collection=test_fc,
        description="hidden_heat_setup_smoke_test",
        folder="hidden_heat_exports",
        fileNamePrefix="hidden_heat_setup_smoke_test",
        fileFormat="CSV"
    )

    task.start()
    status = task.status()
    print(f"Submitted export smoke test task: ID={status.get('id')}, State={status.get('state')}")
    return status


if __name__ == "__main__":
    run_export_smoke_test()
