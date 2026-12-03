"""Module 2 Step 6a (v002): Fetch and QC-Filter 2022 Hourly CIMIS Station Data.

Purpose:
    Queries the official DWR CIMIS Web API for station metadata and hourly metric
    meteorological observations (air temperature, relative humidity, dewpoint, solar
    radiation, 2 m wind speed) across the 5 study-area stations (209, 129, 19, 116, 214)
    for May 1-Oct 31, 2022 (with April 30 buffer for PST->PDT conversion and +/-2 h lag
    alignment). Applies documented QC flag filtering and physical sanity bounds, prints
    full overall and Sep 4-9 heat-wave QC flag tables, and saves cleaned outputs to
    outputs/m2_wbgt/v002/.

Inputs:
    - config.yaml: project, time, datasets.cimis (api_base, appkey_env_var,
      max_records_per_query, stations).
    - .env: CIMIS AppKey (never printed, logged, or written to disk).
    - DWR CIMIS Web API: https://et.water.ca.gov/api/station and /api/data.

Outputs (outputs/m2_wbgt/v002/):
    - cimis_station_metadata_raw_2022.csv
    - cimis_qc_flags_overall_2022.csv
    - cimis_qc_flags_heatwave_2022.csv
    - cimis_completeness_2022.csv
    - cimis_hourly_2022.parquet

How to run:
    .venv\\Scripts\\python src/m2_wbgt/01_fetch_cimis_2022.py

TDD Section:
    Implements §4.2 Module 2 Step 6 and §7.2 (Weather validation against CIMIS).
"""

import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

_project_root = str(Path(__file__).resolve().parents[2])
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from src.common.config import load_config


# ===== SECTION 1: CIMIS API Configuration, QC Policy, and Physical Bounds =====
# Defines exact hourly metric data items, CIMIS QC flags treated as invalid, and
# physical sanity bounds used to safeguard retained Y/R outlier flags (e.g., Sep 4-9 heat wave).

DATA_ITEMS: List[str] = [
    "hly-air-tmp",
    "hly-rel-hum",
    "hly-dew-pnt",
    "hly-sol-rad",
    "hly-wind-spd",
]

# Mapping from CIMIS JSON record keys to clean column prefixes
JSON_ITEM_KEYS: Dict[str, Tuple[str, str]] = {
    "HlyAirTmp": ("air_temp_C", "hly-air-tmp"),
    "HlyRelHum": ("rel_hum_pct", "hly-rel-hum"),
    "HlyDewPnt": ("dew_point_C", "hly-dew-pnt"),
    "HlySolRad": ("sol_rad_W_m2", "hly-sol-rad"),
    "HlyWindSpd": ("wind_speed_2m_mps", "hly-wind-spd"),
}

# CIMIS QC flags unconditionally dropped as missing, severe sensor fault, synthetic fill, or unverified:
#   M = Missing; S = Sensor out of service / severe error; I = Ignore / no meaning;
#   N = Not collected; A = Historical average fill (synthetic); E = Estimated from historical average;
#   Q = Quality check compromised by severe companion flag; P = Pending QC;
#   T = Temporal consistency failure; H = Composite flagged; L = Limit check failure.
# Kept (subject to physical sanity bounds below): blank/"" (passed QC), Y (moderately out of
# historical limits), R (far out of historical limits, >3 SD) — preserves real Sep 4-9 extreme heat.
BAD_QC_FLAGS: Dict[str, str] = {
    "M": "Missing observation",
    "S": "Sensor out of service / severe sensor error",
    "I": "Ignore / no operational meaning",
    "N": "Not collected by station",
    "A": "Historical average substitution (synthetic fill)",
    "E": "Estimated from historical average of companion sensor (synthetic)",
    "Q": "QC check compromised by severe flag on related sensor",
    "P": "Pending QC verification",
    "T": "Temporal consistency failure",
    "H": "Composite summary flagged from bad sub-observations",
    "L": "Out of operational range / limit check",
}

PHYSICAL_BOUNDS: Dict[str, Tuple[float, float]] = {
    "air_temp_C": (-10.0, 55.0),
    "rel_hum_pct": (0.0, 105.0),
    "dew_point_C": (-30.0, 40.0),
    "sol_rad_W_m2": (-10.0, 1361.0),
    "wind_speed_2m_mps": (0.0, 40.0),
}


def get_cimis_appkey(cfg: Dict[str, Any]) -> str:
    """Load CIMIS AppKey from .env without ever printing or echoing the secret.

    Args:
        cfg (Dict[str, Any]): Loaded config.yaml dictionary.

    Returns:
        str: Non-empty CIMIS API application key.
    """
    load_dotenv(Path(_project_root) / ".env")
    env_var = cfg["datasets"]["cimis"]["appkey_env_var"]
    key = os.environ.get(env_var) or os.environ.get("CIMIS_APP_KEY")
    if not key or not key.strip():
        raise RuntimeError(
            f"Missing CIMIS AppKey in .env (checked '{env_var}' and 'CIMIS_APP_KEY')."
        )
    return key.strip()


def parse_cimis_coord(raw_val: Any) -> float:
    """Parse CIMIS coordinate field (e.g. '36°54'03\"N / 36.900833' or float) to decimal degrees [deg].

    Args:
        raw_val (Any): Raw latitude or longitude field from CIMIS station metadata.

    Returns:
        float: Decimal degrees [deg].
    """
    if raw_val is None:
        return float("nan")
    s = str(raw_val).strip()
    if "/" in s:
        s = s.split("/")[-1].strip()
    match = re.search(r"-?\d+(?:\.\d+)?", s)
    if not match:
        return float("nan")
    return float(match.group(0))


def request_json_safe(
    url: str,
    appkey: str,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 3,
    timeout_s: int = 45,
) -> Dict[str, Any]:
    """Execute a CIMIS StationWeb GET request using Ocp-Apim-Subscription-Key header.

    Args:
        url (str): Endpoint URL without query string.
        appkey (str): CIMIS API subscription key (passed in header, never logged).
        params (Optional[Dict[str, Any]]): Query parameters.
        max_retries (int): Maximum retry attempts on transient HTTP/network failures.
        timeout_s (int): Per-request timeout [seconds].

    Returns:
        Dict[str, Any]: Parsed JSON response payload.
    """
    headers = {
        "Accept": "application/json",
        "Ocp-Apim-Subscription-Key": appkey,
        "User-Agent": "HiddenHeat-UCSC-GIST250/1.0",
    }
    last_err: Optional[str] = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout_s)
            if resp.status_code == 200:
                return resp.json()
            last_err = f"HTTP {resp.status_code} on {url} (attempt {attempt}/{max_retries})"
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                time.sleep(2.0 * attempt)
                continue
            raise RuntimeError(last_err)
        except requests.RequestException as exc:
            err_name = type(exc).__name__
            last_err = f"{err_name} on {url} (attempt {attempt}/{max_retries})"
            if attempt < max_retries:
                time.sleep(2.0 * attempt)
                continue
            raise RuntimeError(last_err) from None
    raise RuntimeError(last_err or f"Unknown request error on {url}")


# ===== SECTION 2: Station Metadata Fetch =====
# Queries https://et.water.ca.gov/StationWeb/GetStationByStationNumber for coordinates, ground cover, and dates.

def fetch_station_metadata(
    station_map: Dict[int, str],
    appkey: str,
    station_api_base: str = "https://et.water.ca.gov/StationWeb/GetStationByStationNumber",
) -> pd.DataFrame:
    """Fetch official CIMIS metadata for all configured stations.

    Args:
        station_map (Dict[int, str]): Mapping of station_id -> expected station name from config.yaml.
        appkey (str): CIMIS subscription key (header auth, never logged).
        station_api_base (str): Station metadata endpoint URL.

    Returns:
        pd.DataFrame: Metadata table with coordinates [deg], elevation [ft & m], ground cover, and active dates.
    """
    rows: List[Dict[str, Any]] = []
    for sid, cfg_name in station_map.items():
        try:
            payload = request_json_safe(station_api_base, appkey=appkey, params={"stationNbr": str(sid)})
            stations_list = payload.get("Stations", [])
        except RuntimeError as exc:
            print(f"  [WARN] Station {sid} metadata lookup failed: {exc}")
            stations_list = []

        if not stations_list:
            rows.append(
                {
                    "station_id": int(sid),
                    "config_name": cfg_name,
                    "api_name": "NOT_FOUND",
                    "city": "",
                    "county": "",
                    "ground_cover": "",
                    "latitude": np.nan,
                    "longitude": np.nan,
                    "elevation_ft": np.nan,
                    "elevation_m": np.nan,
                    "connect_date": "",
                    "disconnect_date": "",
                    "is_active": "False",
                    "is_eto_station": "",
                }
            )
            continue

        st = stations_list[0]
        elev_ft = pd.to_numeric(st.get("Elevation"), errors="coerce")
        elev_m = float(elev_ft) * 0.3048 if pd.notna(elev_ft) else np.nan
        rows.append(
            {
                "station_id": int(st.get("StationNbr", sid)),
                "config_name": cfg_name,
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
        time.sleep(0.25)

    return pd.DataFrame(rows)


# ===== SECTION 3: Batched Hourly Data Fetch (< 1,750 records/query) =====
# Pulls 2022-04-30 to 2022-10-31 per station in 60-day chunks (<= 1,440 hourly records/request).

def build_date_chunks(start_d: date, end_d: date, max_days: int = 60) -> List[Tuple[date, date]]:
    """Split [start_d, end_d] into inclusive chunks of at most max_days days.

    Args:
        start_d (date): Inclusive start date.
        end_d (date): Inclusive end date.
        max_days (int): Maximum calendar days per chunk (60 days = 1,440 hourly rows < 1,750).

    Returns:
        List[Tuple[date, date]]: List of (chunk_start, chunk_end) inclusive date tuples.
    """
    chunks: List[Tuple[date, date]] = []
    cur = start_d
    while cur <= end_d:
        nxt = min(cur + timedelta(days=max_days - 1), end_d)
        chunks.append((cur, nxt))
        cur = nxt + timedelta(days=1)
    return chunks


def fetch_station_hourly(
    station_id: int,
    api_base: str,
    appkey: str,
    start_d: date,
    end_d: date,
    max_records_per_query: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """Fetch metric hourly CIMIS records for one station in safe chunks under max_records_per_query.

    Args:
        station_id (int): CIMIS station number.
        api_base (str): CIMIS data API base URL.
        appkey (str): CIMIS API key (never logged).
        start_d (date): Inclusive start date (PST).
        end_d (date): Inclusive end date (PST).
        max_records_per_query (int): Configured API record ceiling (1,750).

    Returns:
        Tuple[List[Dict[str, Any]], Dict[str, str]]:
            - Parsed raw hourly records list.
            - Observed API unit strings per JSON item key.
    """
    max_days = min(60, (max_records_per_query // 24) - 2)
    chunks = build_date_chunks(start_d, end_d, max_days=max_days)
    records_out: List[Dict[str, Any]] = []
    observed_units: Dict[str, str] = {}

    for c_start, c_end in chunks:
        n_days = (c_end - c_start).days + 1
        est_rows = n_days * 24
        assert est_rows < max_records_per_query, (
            f"Chunk {c_start}..{c_end} requests {est_rows} hourly rows >= {max_records_per_query}"
        )

        params = {
            "stationNbrs": str(station_id),
            "startDate": c_start.isoformat(),
            "endDate": c_end.isoformat(),
            "dataItems": ",".join(DATA_ITEMS),
            "unitOfMeasure": "M",
            "isHourly": "true",
        }
        try:
            payload = request_json_safe(api_base, appkey=appkey, params=params)
        except RuntimeError as exc:
            print(f"  [WARN] Station {station_id} chunk {c_start}..{c_end} failed: {exc}")
            time.sleep(0.5)
            continue

        providers = payload.get("Data", {}).get("Providers", [])
        for prov in providers:
            for rec in prov.get("Records", []):
                row: Dict[str, Any] = {
                    "station_id": int(station_id),
                    "cimis_date": str(rec.get("Date", "")).strip(),
                    "cimis_hour": str(rec.get("Hour", "")).strip(),
                }
                for json_key, (col_prefix, _) in JSON_ITEM_KEYS.items():
                    item_obj = rec.get(json_key) or {}
                    val_str = item_obj.get("Value")
                    qc_str = item_obj.get("Qc")
                    unit_str = item_obj.get("Unit")
                    if unit_str and json_key not in observed_units:
                        observed_units[json_key] = str(unit_str).strip()
                    row[f"{col_prefix}_raw"] = pd.to_numeric(val_str, errors="coerce")
                    qc_clean = "" if qc_str is None else str(qc_str).strip()
                    row[f"{col_prefix}_qc"] = qc_clean
                records_out.append(row)

        time.sleep(0.4)

    return records_out, observed_units


# ===== SECTION 4: Timestamp Conversion, QC Filtering, and Gap Diagnostics =====
# Converts CIMIS PST hour-ending (0100..2400) to UTC and PDT, drops bad QC flags & out-of-bounds
# values, and reports flag distributions (overall and Sep 4-9 heat wave) and gap lengths.

def convert_cimis_timestamps(df: pd.DataFrame, tz_local: str) -> pd.DataFrame:
    """Convert CIMIS PST hour-ending Date/Hour (0100..2400) to UTC and America/Los_Angeles.

    Args:
        df (pd.DataFrame): Raw CIMIS dataframe with cimis_date (YYYY-MM-DD) and cimis_hour (0100..2400).
        tz_local (str): Target IANA timezone string ('America/Los_Angeles').

    Returns:
        pd.DataFrame: Copy with time_utc (UTC, tz-aware) and time_local (tz_local, tz-aware).
    """
    out = df.copy()
    hour_int = pd.to_numeric(out["cimis_hour"], errors="raise").astype(int) // 100
    assert ((hour_int >= 1) & (hour_int <= 24)).all(), (
        f"Unexpected CIMIS hour values outside 0100..2400: {out['cimis_hour'].unique()[:10]}"
    )
    # PST is fixed UTC-8 year-round: hour-ending H on date D ends at (D 00:00 UTC) + (H + 8) hours.
    # For example, Date=2022-07-15 Hour=1300 PST -> 2022-07-15 21:00 UTC = 2022-07-15 14:00 PDT.
    # Hour=2400 on date D rolls cleanly to 00:00 PST (08:00 UTC / 01:00 PDT) on date D+1.
    base_utc = pd.to_datetime(out["cimis_date"], format="%Y-%m-%d", utc=True)
    out["time_utc"] = base_utc + pd.to_timedelta(hour_int + 8, unit="h")
    out["time_local"] = out["time_utc"].dt.tz_convert(tz_local)
    return out


def apply_qc_and_bounds(df: pd.DataFrame) -> pd.DataFrame:
    """Apply documented CIMIS QC flag filter and physical sanity bounds (vectorized).

    Args:
        df (pd.DataFrame): CIMIS dataframe containing *_raw and *_qc columns.

    Returns:
        pd.DataFrame: Dataframe augmented with clean columns and *_oob_dropped boolean markers.
    """
    out = df.copy()
    bad_set = set(BAD_QC_FLAGS.keys())

    for col_prefix, (lo, hi) in PHYSICAL_BOUNDS.items():
        raw_col = f"{col_prefix}_raw"
        qc_col = f"{col_prefix}_qc"
        vals = out[raw_col].to_numpy(dtype=float)
        qc = out[qc_col].fillna("").astype(str).str.strip()

        is_bad_flag = qc.isin(bad_set).to_numpy()
        is_missing = np.isnan(vals)
        is_oob = (~is_missing) & ((vals < lo) | (vals > hi))

        clean_vals = np.where(is_bad_flag | is_oob, np.nan, vals)
        out[col_prefix] = clean_vals
        out[f"{col_prefix}_dropped_flag"] = is_bad_flag
        out[f"{col_prefix}_dropped_oob"] = is_oob & (~is_bad_flag)

    return out


def longest_missing_run(valid_series: pd.Series) -> int:
    """Compute the longest consecutive run of False (missing/dropped) hours [hours]."""
    arr = (~valid_series.to_numpy(dtype=bool)).astype(int)
    if arr.size == 0 or arr.sum() == 0:
        return 0
    # Vectorized run-length computation via padded diff
    padded = np.concatenate(([0], arr, [0]))
    diffs = np.diff(padded)
    starts = np.where(diffs == 1)[0]
    ends = np.where(diffs == -1)[0]
    return int((ends - starts).max())


def summarize_qc_flags(df_sub: pd.DataFrame) -> pd.DataFrame:
    """Build a complete QC flag frequency table by station and variable.

    Args:
        df_sub (pd.DataFrame): Season or heat-wave subset dataframe.

    Returns:
        pd.DataFrame: Long-format table of station_id, variable, qc_flag, count, action.
    """
    rows: List[Dict[str, Any]] = []
    bad_set = set(BAD_QC_FLAGS.keys())
    for sid, sdf in df_sub.groupby("station_id"):
        for col_prefix in PHYSICAL_BOUNDS.keys():
            qc_s = sdf[f"{col_prefix}_qc"].fillna("").astype(str).str.strip()
            vc = qc_s.value_counts(dropna=False)
            for flag_code, cnt in vc.items():
                label = "<blank/clean>" if flag_code == "" else flag_code
                if flag_code in bad_set:
                    action = f"DROP ({BAD_QC_FLAGS[flag_code]})"
                elif flag_code in ("Y", "R"):
                    action = "KEEP_IF_IN_BOUNDS (climatological outlier)"
                elif flag_code == "":
                    action = "KEEP_IF_IN_BOUNDS (clean)"
                else:
                    action = "UNEXPECTED_FLAG_REVIEW"
                rows.append(
                    {
                        "station_id": int(sid),
                        "variable": col_prefix,
                        "qc_flag": label,
                        "count": int(cnt),
                        "action": action,
                    }
                )
    return pd.DataFrame(rows).sort_values(["station_id", "variable", "count"], ascending=[True, True, False])


# ===== SECTION 5: Main Execution =====

def main() -> None:
    t0 = time.time()
    sys.stdout.reconfigure(line_buffering=True)
    cfg = load_config()

    out_dir = Path(_project_root) / "outputs" / "m2_wbgt" / "v002"
    out_dir.mkdir(parents=True, exist_ok=True)

    cimis_cfg = cfg["datasets"]["cimis"]
    api_base = cimis_cfg["api_base"]
    max_rec = int(cimis_cfg["max_records_per_query"])
    station_map = {int(k): str(v) for k, v in cimis_cfg["stations"].items()}
    tz_local = cfg["project"]["timezone_local"]
    year = int(cfg["time"]["prototype_year"])
    expected_hours = int(cfg["time"]["hours_per_season"])

    appkey = get_cimis_appkey(cfg)
    print(f"Loaded CIMIS AppKey from .env (length={len(appkey)} chars; secret masked).")
    print(f"Configured stations ({len(station_map)}): {station_map}")
    print(f"CIMIS QC flags unconditionally dropped: {sorted(BAD_QC_FLAGS.keys())}")
    for k, desc in BAD_QC_FLAGS.items():
        print(f"  {k}: {desc}")
    print("CIMIS QC flags retained subject to physical bounds: <blank/clean>, Y, R")
    print(f"Physical sanity bounds: {PHYSICAL_BOUNDS}")

    # 1. Fetch station metadata
    print("\n--- STEP 1A: FETCHING CIMIS STATION METADATA ---")
    station_api_base = cimis_cfg.get(
        "station_api_base", "https://et.water.ca.gov/StationWeb/GetStationByStationNumber"
    )
    meta_df = fetch_station_metadata(station_map, appkey=appkey, station_api_base=station_api_base)
    print(meta_df.to_string(index=False))
    meta_out = out_dir / "cimis_station_metadata_raw_2022.csv"
    meta_df.to_csv(meta_out, index=False)

    # 2. Fetch hourly metric data (2022-04-30 .. 2022-10-31 PST -> covers May 1 00:00 .. Oct 31 23:00 PDT + edge lags)
    start_d = date(year, 4, 30)
    end_d = date(year, 10, 31)
    print(f"\n--- STEP 1B: FETCHING HOURLY METRIC DATA ({start_d} to {end_d}, <= 1,440 recs/call < {max_rec}) ---")
    all_records: List[Dict[str, Any]] = []
    all_units: Dict[str, str] = {}
    station_raw_counts: Dict[int, int] = {}

    for sid, sname in station_map.items():
        recs, units = fetch_station_hourly(
            station_id=sid,
            api_base=api_base,
            appkey=appkey,
            start_d=start_d,
            end_d=end_d,
            max_records_per_query=max_rec,
        )
        station_raw_counts[sid] = len(recs)
        all_records.extend(recs)
        for k, u in units.items():
            all_units.setdefault(k, u)
        print(f"  Station {sid} ({sname}): {len(recs)} raw hourly records retrieved.")

    print("\nConfirmed live CIMIS API data item units (unitOfMeasure=M):")
    for json_key, (col_prefix, item_code) in JSON_ITEM_KEYS.items():
        print(f"  {item_code} ({json_key} -> {col_prefix}): Unit = {all_units.get(json_key, 'MISSING')!r}")

    assert len(all_records) > 0, "Zero CIMIS records returned across all stations!"
    df = pd.DataFrame(all_records)
    df = convert_cimis_timestamps(df, tz_local)
    df = df.sort_values(["station_id", "time_utc"]).reset_index(drop=True)

    # Assert zero duplicate timestamps per station
    dup_cnt = int(df.duplicated(subset=["station_id", "time_utc"]).sum())
    assert dup_cnt == 0, f"Found {dup_cnt} duplicate (station_id, time_utc) rows!"

    # Mark exact May 1 00:00 PDT .. Oct 31 23:00 PDT study season (4,416 hours)
    season_start_pdt = pd.Timestamp(f"{year}-{cfg['time']['season_start']} 00:00:00", tz=tz_local)
    season_end_pdt = pd.Timestamp(f"{year}-{cfg['time']['season_end']} 23:00:00", tz=tz_local)
    df["in_season_may_oct"] = (df["time_local"] >= season_start_pdt) & (df["time_local"] <= season_end_pdt)

    # Apply QC flag filtering + physical sanity bounds
    df = apply_qc_and_bounds(df)

    # 3. QC Flag Tables (Overall May-Oct and Sep 4-9 Heat Wave)
    season_df = df[df["in_season_may_oct"]].copy()
    hw_start = pd.Timestamp(f"{year}-09-04 00:00:00", tz=tz_local)
    hw_end = pd.Timestamp(f"{year}-09-09 23:00:00", tz=tz_local)
    hw_df = season_df[(season_df["time_local"] >= hw_start) & (season_df["time_local"] <= hw_end)].copy()

    qc_overall = summarize_qc_flags(season_df)
    qc_hw = summarize_qc_flags(hw_df)

    print("\n--- FULL CIMIS QC FLAG TABLE: OVERALL SEASON (MAY 1-OCT 31, 2022) ---")
    print(qc_overall.to_string(index=False))

    print("\n--- FULL CIMIS QC FLAG TABLE: SEP 4-9, 2022 HEAT WAVE (144 hrs/station) ---")
    print(qc_hw.to_string(index=False))

    # Print OOB drop counts and night negative radiation / RH > 100 diagnostics
    print("\n--- PHYSICAL SANITY BOUND & EDGE DIAGNOSTICS (MAY 1-OCT 31, 2022) ---")
    for col_prefix in PHYSICAL_BOUNDS.keys():
        oob_n = int(season_df[f"{col_prefix}_dropped_oob"].sum())
        flag_n = int(season_df[f"{col_prefix}_dropped_flag"].sum())
        print(f"  {col_prefix}: dropped_by_qc_flag={flag_n}, dropped_by_physical_bounds={oob_n}")
    neg_rad = int((season_df["sol_rad_W_m2"] < 0).sum())
    rh_over_100 = int((season_df["rel_hum_pct"] > 100.0).sum())
    print(f"  Valid sol_rad_W_m2 in [-10, 0) (night thermal offset): {neg_rad}")
    print(f"  Valid rel_hum_pct in (100, 105]: {rh_over_100}")

    # 4. Completeness & Gap Report per Station
    full_grid_utc = pd.date_range(season_start_pdt, season_end_pdt, freq="h").tz_convert("UTC")
    assert len(full_grid_utc) == expected_hours, f"Expected {expected_hours} hours, got {len(full_grid_utc)}"

    comp_rows: List[Dict[str, Any]] = []
    for sid, sname in station_map.items():
        mrow = meta_df[meta_df["station_id"] == sid].iloc[0]
        sdf = season_df[season_df["station_id"] == sid].set_index("time_utc").reindex(full_grid_utc)
        raw_present = int(sdf["cimis_date"].notna().sum())

        valid_t = sdf["air_temp_C"].notna()
        valid_rh = sdf["rel_hum_pct"].notna()
        valid_dp = sdf["dew_point_C"].notna()
        valid_sr = sdf["sol_rad_W_m2"].notna()
        valid_ws = sdf["wind_speed_2m_mps"].notna()
        valid_wbgt = valid_t & valid_rh & valid_sr & valid_ws

        any_valid_idx = sdf.index[valid_t | valid_rh | valid_sr | valid_ws]
        first_valid = str(any_valid_idx.min().tz_convert(tz_local)) if len(any_valid_idx) else "NONE"
        last_valid = str(any_valid_idx.max().tz_convert(tz_local)) if len(any_valid_idx) else "NONE"

        comp_rows.append(
            {
                "station_id": sid,
                "station_name": sname,
                "connect_date": mrow["connect_date"],
                "disconnect_date": mrow["disconnect_date"],
                "is_active_api": mrow["is_active"],
                "expected_hrs": expected_hours,
                "raw_rows_in_season": raw_present,
                "valid_air_temp": int(valid_t.sum()),
                "valid_rel_hum": int(valid_rh.sum()),
                "valid_dew_point": int(valid_dp.sum()),
                "valid_sol_rad": int(valid_sr.sum()),
                "valid_wind_2m": int(valid_ws.sum()),
                "valid_all_wbgt_inputs": int(valid_wbgt.sum()),
                "missing_or_dropped_wbgt_hrs": int(expected_hours - valid_wbgt.sum()),
                "pct_wbgt_complete": round(100.0 * valid_wbgt.sum() / expected_hours, 2),
                "max_gap_wbgt_hrs": longest_missing_run(valid_wbgt),
                "first_valid_pdt": first_valid,
                "last_valid_pdt": last_valid,
            }
        )

    comp_df = pd.DataFrame(comp_rows)
    print("\n--- PER-STATION 2022 COMPLETENESS & GAPS (MAY 1-OCT 31, 4,416 HRS) ---")
    print(comp_df.to_string(index=False))

    # Save outputs
    qc_overall.to_csv(out_dir / "cimis_qc_flags_overall_2022.csv", index=False)
    qc_hw.to_csv(out_dir / "cimis_qc_flags_heatwave_2022.csv", index=False)
    comp_df.to_csv(out_dir / "cimis_completeness_2022.csv", index=False)
    parquet_out = out_dir / "cimis_hourly_2022.parquet"
    df.to_parquet(parquet_out, index=False)

    print(f"\nSaved cleaned CIMIS hourly Parquet ({len(df)} total rows incl. Apr 30 buffer) -> {parquet_out}")
    print(f"Step 6a CIMIS fetch & QC finished in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
