"""Earth Engine authentication and initialization utility.

Purpose:
    Authenticates and initializes the Google Earth Engine Python API using the project ID
    defined in .env.

Inputs:
    - .env: GEE_PROJECT_ID environment variable.

Outputs:
    - Initialized ee module.
    - Standard output: Strictly prints 'EE OK' on successful initialization when executed directly.

How to run:
    python src/common/ee_init.py
    # or from Python:
    from src.common.ee_init import init_ee
    init_ee()

TDD Section:
    Implements §3.3 (Tool interfaces: Earth Engine API) and §4.1 (Cloud geoprocessing).
"""

import sys
from pathlib import Path
from typing import Optional

# Ensure project root is on sys.path
_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import ee
from src.common.config import get_secret, ConfigError


# ===== SECTION 1: Initialization Routine =====
# Connects to Earth Engine using the project ID from .env, handling authentication if needed.

def init_ee(project_id: Optional[str] = None, verbose: bool = False) -> None:
    """Initialize the Earth Engine Python API.

    Args:
        project_id (Optional[str]): GEE project ID. If None, loaded from .env.
        verbose (bool): If True, prints status messages. If False, remains silent.

    Raises:
        ConfigError: If GEE_PROJECT_ID is not configured in .env.
        ee.EEException: If initialization or authentication fails.
    """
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


# ===== SECTION 2: Direct Execution Handler =====
# When executed as a script, initialize and print strictly 'EE OK'.

if __name__ == "__main__":
    init_ee(verbose=False)
    print("EE OK")
