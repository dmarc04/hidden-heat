"""Configuration loader and guardrail for Hidden Heat.

Reads config/pajaro_salinas.yaml (or HIDDENHEAT_CONFIG / explicit path),
loads credentials (GEE_PROJECT_ID, CIMIS_APPKEY) strictly from .env,
and fails loudly on placeholder 'TODO' values.
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from dotenv import load_dotenv


class ConfigError(ValueError):
    """Raised when configuration parameters are missing, invalid, or marked TODO."""


def get_project_root() -> Path:
    """Return the absolute path to the project root directory."""
    # src/hiddenheat/config.py -> parents[2] is project root
    return Path(__file__).resolve().parents[2]


def load_environment() -> None:
    """Load environment variables from .env in the project root."""
    root = get_project_root()
    env_file = root / ".env"
    if env_file.exists():
        load_dotenv(dotenv_path=env_file)


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load and parse the project configuration YAML file.

    Defaults to HIDDENHEAT_CONFIG env var if set, otherwise config/pajaro_salinas.yaml.
    """
    load_environment()
    root = get_project_root()
    if config_path:
        path = Path(config_path)
    else:
        env_cfg = os.getenv("HIDDENHEAT_CONFIG")
        path = Path(env_cfg) if env_cfg else root / "config" / "pajaro_salinas.yaml"
        if not path.is_absolute():
            path = root / path

    if not path.exists():
        raise ConfigError(f"Configuration file not found: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except Exception as exc:
        raise ConfigError(f"Failed to parse configuration file {path}: {exc}") from exc

    # Inject GEE project ID from .env if present (never hard-coded in tracked code)
    env_project_id = os.getenv("GEE_PROJECT_ID")
    if env_project_id:
        cfg.setdefault("project", {})["gee_project_id"] = env_project_id.strip()

    return cfg


def get_nested(d: Dict[str, Any], key_path: str) -> Any:
    """Retrieve a value from a nested dictionary using dot notation."""
    parts = key_path.split(".")
    curr = d
    for part in parts:
        if not isinstance(curr, dict) or part not in curr:
            raise KeyError(f"Key '{key_path}' (failed at segment '{part}') not found in configuration.")
        curr = curr[part]
    return curr


def require(key_path: str, cfg: Optional[Dict[str, Any]] = None, step: Optional[str] = None) -> Any:
    """Retrieve a configuration parameter, failing loudly if it is None or marked 'TODO'."""
    if cfg is None:
        cfg = load_config()

    try:
        val = get_nested(cfg, key_path)
    except KeyError as exc:
        context = f" for {step}" if step else ""
        raise ConfigError(f"Required configuration parameter '{key_path}' is missing{context}.") from exc

    if val is None or (isinstance(val, str) and val.strip().upper() == "TODO"):
        context = f" needed for step/module '{step}'" if step else ""
        raise ConfigError(
            f"Parameter '{key_path}' is marked 'TODO'{context} and cannot be used. "
            "Please settle this parameter in config before proceeding."
        )

    return val


def get_secret(env_var_name: str, required: bool = False) -> Optional[str]:
    """Retrieve a secret from the environment without echoing or logging it."""
    load_environment()
    val = os.getenv(env_var_name)
    if not val or not val.strip():
        if required:
            raise ConfigError(f"Required environment secret '{env_var_name}' is unset or empty in .env.")
        return None
    return val.strip()
