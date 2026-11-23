"""Configuration loader and guardrail for Hidden Heat.

Purpose:
    Loads project configuration from config.yaml, integrates secrets from .env,
    and enforces strict guardrails preventing execution with placeholder 'TODO' values.

Inputs:
    - config.yaml: pipeline parameters and dataset specifications.
    - .env: credentials and secrets (GEE_PROJECT_ID, CIMIS_APPKEY).

Outputs:
    - Validated configuration dictionary and accessor functions.

How to run:
    from src.common.config import load_config, require, ConfigError
    cfg = load_config()

TDD Section:
    Implements §2.1 (Data Storage & Formats: single YAML configuration file)
    and §3.3 (Agentic Pipeline Guardrails).
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional
import yaml
from dotenv import load_dotenv


# ===== SECTION 1: Error Definitions =====
# Defines custom exceptions raised when mandatory parameters or secrets are missing.

class ConfigError(ValueError):
    """Raised when configuration parameters are missing, invalid, or marked TODO."""
    pass


# ===== SECTION 2: Environment and YAML Loading =====
# Safely loads environment secrets and parses config.yaml without leaking credentials.

def get_project_root() -> Path:
    """Return the absolute path to the project root directory.

    Returns:
        Path: Project root directory path.
    """
    # src/common/config.py -> parents[2] is root
    return Path(__file__).resolve().parents[2]


def load_environment() -> None:
    """Load environment variables from .env in the project root."""
    root = get_project_root()
    env_file = root / ".env"
    if env_file.exists():
        load_dotenv(dotenv_path=env_file)


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load and parse the project configuration YAML file.

    Args:
        config_path (Optional[str]): Optional custom path to config.yaml.
            Defaults to config.yaml in the project root.

    Returns:
        Dict[str, Any]: Dictionary representation of configuration.

    Raises:
        ConfigError: If config file is missing or invalid YAML.
    """
    load_environment()
    root = get_project_root()
    path = Path(config_path) if config_path else root / "config.yaml"

    if not path.exists():
        raise ConfigError(f"Configuration file not found: {path}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except Exception as exc:
        raise ConfigError(f"Failed to parse configuration file {path}: {exc}") from exc

    # Inject GEE project ID from .env if present
    env_project_id = os.getenv("GEE_PROJECT_ID")
    if env_project_id:
        cfg.setdefault("project", {})["gee_project_id"] = env_project_id.strip()

    return cfg


# ===== SECTION 3: Parameter Access & Guardrail Enforcement =====
# Provides nested key lookup and fails loudly on any 'TODO' value needed by a step.

def get_nested(d: Dict[str, Any], key_path: str) -> Any:
    """Retrieve a value from a nested dictionary using dot notation.

    Args:
        d (Dict[str, Any]): Dictionary to search.
        key_path (str): Dot-separated path (e.g. 'study_area.bbox_wgs84.south').

    Returns:
        Any: Value at key_path.

    Raises:
        KeyError: If key_path does not exist.
    """
    parts = key_path.split(".")
    curr = d
    for part in parts:
        if not isinstance(curr, dict) or part not in curr:
            raise KeyError(f"Key '{key_path}' (failed at segment '{part}') not found in configuration.")
        curr = curr[part]
    return curr


def require(key_path: str, cfg: Optional[Dict[str, Any]] = None, step: Optional[str] = None) -> Any:
    """Retrieve a configuration parameter, failing loudly if it is None or marked 'TODO'.

    Args:
        key_path (str): Dot-separated parameter path in config.yaml.
        cfg (Optional[Dict[str, Any]]): Configuration dictionary (loaded if None).
        step (Optional[str]): Operational step or module requiring this value (for error context).

    Returns:
        Any: Verified parameter value.

    Raises:
        ConfigError: If the parameter does not exist, is None, or is marked 'TODO'.
    """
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
            "Please settle this parameter in config.yaml before proceeding."
        )

    return val


def get_secret(env_var_name: str, required: bool = False) -> Optional[str]:
    """Retrieve a secret from the environment without echoing or logging it.

    Args:
        env_var_name (str): Name of environment variable.
        required (bool): Whether to raise ConfigError if missing or empty.

    Returns:
        Optional[str]: Secret string value, or None if optional and unset.

    Raises:
        ConfigError: If required is True and the variable is missing or empty.
    """
    load_environment()
    val = os.getenv(env_var_name)
    if not val or not val.strip():
        if required:
            raise ConfigError(f"Required environment secret '{env_var_name}' is unset or empty in .env.")
        return None
    return val.strip()
