"""CA DWR CIMIS StationWeb API client and cached hourly loader.

Core QC flags, physical bounds, and PST hour-ending -> UTC -> PDT conversion
moved verbatim from src/m2_wbgt/01_fetch_cimis_2022.py.
"""

from datetime import date, timedelta
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from hiddenheat.config import ConfigError, get_secret
from hiddenheat.fields.zones import sample_distance_to_coast_km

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


def redact_cimis_secret(text: str, secret: Optional[str] = None) -> str:
    """Redact any CIMIS appKey query parameter, header token, or literal key value from text."""
    redacted = str(text)
    if secret:
        redacted = redacted.replace(secret, "***")
    redacted = re.sub(r"(?i)(appkey=)([^&\s'\"<>]+)", r"\1***", redacted)
    redacted = re.sub(
        r"(?i)(ocp-apim-subscription-key['\"]?\s*[:=]\s*['\"]?)([^'\"\s,}]+)",
        r"\1***",
        redacted,
    )
    return redacted


def _require_cimis_appkey(cfg: Dict[str, Any]) -> str:
    """Return CIMIS_APPKEY from environment/.env or raise a clear actionable ConfigError."""
    env_var = cfg["datasets"]["cimis"]["appkey_env_var"]
    key = get_secret(env_var, required=False)
    if not key:
        raise ConfigError(
            f"Missing {env_var}: station mode requires a CIMIS API key when no cached CIMIS file exists. "
            f"Set {env_var} in .env, export it in your environment, or store it in Colab Secrets "
            "(google.colab.userdata) — or run with --mode grid (no CIMIS key needed)."
        )
    return key


def parse_cimis_coord(raw_val: Any) -> float:
    """Parse CIMIS coordinate string (e.g. '36°54'03\"N / 36.900833' or float) to decimal degrees."""
    if raw_val is None:
        return float("nan")
    s = str(raw_val).strip()
    if "/" in s:
        s = s.split("/")[-1].strip()
    match = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(match.group(0)) if match else float("nan")


def fetch_cimis_station_metadata(cfg: Dict[str, Any]) -> pd.DataFrame:
    """Fetch official CIMIS station metadata (coordinates, ground cover, active status) and coast distance."""
    cimis_cfg = cfg["datasets"]["cimis"]
    station_api_base = cimis_cfg["station_api_base"]
    appkey = _require_cimis_appkey(cfg)
    headers = {"Ocp-Apim-Subscription-Key": appkey, "Accept": "application/json"}

    rows: List[Dict[str, Any]] = []
    for sid_raw, sname in cimis_cfg["stations"].items():
        sid = int(sid_raw)
        try:
            resp = requests.get(
                station_api_base,
                headers=headers,
                params={"stationNbr": str(sid)},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise RuntimeError(
                f"CIMIS station metadata request failed for station {sid}: "
                f"{redact_cimis_secret(str(exc), appkey)}"
            ) from None
        if resp.status_code in (401, 403):
            raise RuntimeError(
                f"CIMIS station API rejected {cimis_cfg['appkey_env_var']} (HTTP {resp.status_code}). "
                "Verify your CIMIS Web API key."
            )
        if resp.status_code != 200:
            continue
        try:
            stations_list = resp.json().get("Stations", [])
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid JSON from CIMIS station API for station {sid}: "
                f"{redact_cimis_secret(str(exc), appkey)}"
            ) from None
        if not stations_list:
            continue
        st = stations_list[0]
        elev_ft = pd.to_numeric(st.get("Elevation"), errors="coerce")
        elev_m = float(elev_ft) * 0.3048 if pd.notna(elev_ft) else np.nan
        rows.append(
            {
                "station_id": int(st.get("StationNbr", sid)),
                "config_name": str(sname),
                "api_name": str(st.get("Name", "")).strip(),
                "city": str(st.get("City", "")).strip(),
                "county": str(st.get("County", "")).strip(),
                "ground_cover": str(st.get("GroundCover", "")).strip(),
                "latitude": parse_cimis_coord(st.get("HmsLatitude")),
                "longitude": parse_cimis_coord(st.get("HmsLongitude")),
                "elevation_ft": float(elev_ft) if pd.notna(elev_ft) else np.nan,
                "elevation_m": round(elev_m, 2) if pd.notna(elev_m) else np.nan,
                "connect_date": str(st.get("ConnectDate", "")).strip(),
                "disconnect_date": str(st.get("DisconnectDate", "")).strip(),
                "is_active": str(st.get("IsActive", "")).strip(),
                "is_eto_station": str(st.get("IsEtoStation", "")).strip(),
            }
        )

    meta_df = pd.DataFrame(rows)
    if meta_df.empty:
        raise RuntimeError("CIMIS station metadata API returned zero stations.")
    valid_geo = meta_df[meta_df["latitude"].notna() & meta_df["longitude"].notna()].copy()
    pts = [
        {"id": int(r["station_id"]), "longitude": float(r["longitude"]), "latitude": float(r["latitude"])}
        for _, r in valid_geo.iterrows()
    ]
    import ee
    from hiddenheat.weather.ee_client import init_ee

    if getattr(ee.data, "_credentials", None) is None:
        init_ee()
    dist_df = sample_distance_to_coast_km(pts, cfg)
    dist_df["station_id"] = dist_df["id"].astype(int)
    meta_df = meta_df.merge(
        dist_df[["station_id", "distance_to_coast_km", "zone", "zone_label"]],
        on="station_id",
        how="left",
    )
    return meta_df.sort_values("distance_to_coast_km").reset_index(drop=True)


def fetch_cimis_season(year: int, cfg: Dict[str, Any]) -> pd.DataFrame:
    """Fetch hourly CIMIS data for configured active stations across May 1-Oct 31."""
    cimis_cfg = cfg["datasets"]["cimis"]
    api_base = cimis_cfg["api_base"]
    tz_local = cfg["project"]["timezone_local"]
    appkey = _require_cimis_appkey(cfg)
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
            try:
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
            except requests.RequestException as exc:
                raise RuntimeError(
                    f"CIMIS data API request failed for station {sid} ({c_start}..{c_end}): "
                    f"{redact_cimis_secret(str(exc), appkey)}"
                ) from None
            if resp.status_code in (401, 403):
                raise RuntimeError(
                    f"CIMIS data API rejected {cimis_cfg['appkey_env_var']} (HTTP {resp.status_code}). "
                    "Verify your CIMIS Web API key."
                )
            if resp.status_code != 200:
                continue
            try:
                payload = resp.json()
            except ValueError as exc:
                raise RuntimeError(
                    f"Invalid JSON from CIMIS data API for station {sid} ({c_start}..{c_end}): "
                    f"{redact_cimis_secret(str(exc), appkey)}"
                ) from None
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
