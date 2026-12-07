"""CA DWR CIMIS StationWeb API client and cached hourly loader.

Core QC flags, physical bounds, and PST hour-ending -> UTC -> PDT conversion
moved verbatim from src/m2_wbgt/01_fetch_cimis_2022.py.
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import requests

from hiddenheat.config import get_secret

DATA_ITEMS = ["hly-air-tmp", "hly-rel-hum", "hly-dew-pnt", "hly-sol-rad", "hly-wind-spd"]
ITEM_FIELD_MAP = {
    "HlyAirTmp": "air_temp_C",
    "HlyRelHum": "rel_hum_pct",
    "HlyDewPnt": "dew_point_C",
    "HlySolRad": "sol_rad_W_m2",
    "HlyWindSpd": "wind_speed_2m_mps",
}
BAD_QC_FLAGS = {"M", "S", "I", "N", "A", "E", "Q", "P", "T", "H", "L"}
PHYSICAL_BOUNDS = {
    "air_temp_C": (-5.0, 50.0),
    "rel_hum_pct": (1.0, 100.0),
    "dew_point_C": (-15.0, 35.0),
    "sol_rad_W_m2": (-10.0, 1300.0),
    "wind_speed_2m_mps": (0.0, 30.0),
}


def cimis_pst_to_utc_and_local(
    cimis_date: pd.Series,
    cimis_hour: pd.Series,
    tz_local: str = "America/Los_Angeles",
) -> Tuple[pd.Series, pd.Series]:
    """Convert year-round CIMIS PST (UTC-8) hour-ending timestamps to UTC and local tz (PDT in summer)."""
    hour_int = pd.to_numeric(cimis_hour, errors="raise").astype(int) // 100
    base_utc = pd.to_datetime(cimis_date, format="%Y-%m-%d", utc=True)
    time_utc = base_utc + pd.to_timedelta(hour_int + 8, unit="h")
    time_local = time_utc.dt.tz_convert(tz_local)
    return time_utc, time_local


def load_cached_cimis(
    hourly_parquet: Path,
    metadata_csv: Path,
    tz_local: str = "America/Los_Angeles",
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Load cached CIMIS hourly Parquet and station metadata CSV."""
    cimis = pd.read_parquet(hourly_parquet)
    cimis["time_utc"] = pd.to_datetime(cimis["time_utc"], utc=True)
    cimis["time_local"] = cimis["time_utc"].dt.tz_convert(tz_local)
    meta = pd.read_csv(metadata_csv)
    return cimis, meta


def fetch_cimis_season(year: int, cfg: Dict[str, Any]) -> pd.DataFrame:
    """Fetch hourly CIMIS data for configured active stations across May 1-Oct 31."""
    cimis_cfg = cfg["datasets"]["cimis"]
    api_base = cimis_cfg["api_base"]
    tz_local = cfg["project"]["timezone_local"]
    appkey = get_secret(cimis_cfg["appkey_env_var"], required=True)
    headers = {"Ocp-Apim-Subscription-Key": appkey, "Accept": "application/json"}

    start_d = date(year, 4, 30)
    end_d = date(year, 11, 2)
    chunks = []
    cur = start_d
    while cur <= end_d:
        nxt = min(cur + timedelta(days=59), end_d)
        chunks.append((cur, nxt))
        cur = nxt + timedelta(days=1)

    rows: List[Dict[str, Any]] = []
    for sid_raw, sname in cimis_cfg["stations"].items():
        sid = int(sid_raw)
        for c_start, c_end in chunks:
            resp = requests.get(
                api_base,
                headers=headers,
                params={
                    "stationNbrs": str(sid),
                    "startDate": c_start.isoformat(),
                    "endDate": c_end.isoformat(),
                    "dataItems": ",".join(DATA_ITEMS),
                    "unitOfMeasure": "M",
                    "isHourly": "true",
                },
                timeout=45,
            )
            if resp.status_code != 200:
                continue
            payload = resp.json()
            providers = payload.get("Data", {}).get("Providers", [])
            for prov in providers:
                for rec in prov.get("Records", []):
                    row: Dict[str, Any] = {
                        "station_id": sid,
                        "config_name": str(sname),
                        "cimis_date": rec.get("Date"),
                        "cimis_hour": rec.get("Hour"),
                    }
                    for raw_key, col_name in ITEM_FIELD_MAP.items():
                        item = rec.get(raw_key) or {}
                        val_str = item.get("Value")
                        qc = str(item.get("Qc") or "").strip().upper()
                        try:
                            val = float(val_str) if val_str not in (None, "") else np.nan
                        except ValueError:
                            val = np.nan
                        lo, hi = PHYSICAL_BOUNDS[col_name]
                        if qc in BAD_QC_FLAGS or not (lo <= val <= hi):
                            val = np.nan
                        row[col_name] = val
                        row[f"{col_name}_qc"] = qc
                    rows.append(row)

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["time_utc"], out["time_local"] = cimis_pst_to_utc_and_local(
        out["cimis_date"], out["cimis_hour"], tz_local=tz_local
    )
    t0 = pd.Timestamp(f"{year}-05-01 00:00:00", tz=tz_local)
    t1 = pd.Timestamp(f"{year}-10-31 23:00:00", tz=tz_local)
    out["in_season_may_oct"] = (out["time_local"] >= t0) & (out["time_local"] <= t1)
    return out.sort_values(["station_id", "time_utc"]).reset_index(drop=True)
