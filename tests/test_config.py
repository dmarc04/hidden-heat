"""Unit tests for configuration loader and guardrails.

Purpose:
    Validates that config.py correctly loads configuration, reads secrets,
    and fails loudly when accessing 'TODO' placeholders. Also confirms .env is gitignored.

How to run:
    python -m unittest tests/test_config.py
"""

import unittest
from pathlib import Path
from src.common.config import load_config, require, ConfigError, get_project_root


class TestConfig(unittest.TestCase):
    """Test suite for config.py loader and guardrails."""

    def setUp(self):
        self.cfg = load_config()

    def test_load_config_basic(self):
        """Verify config.yaml loads as a dictionary with expected top-level sections."""
        self.assertIsInstance(self.cfg, dict)
        self.assertIn("project", self.cfg)
        self.assertIn("study_area", self.cfg)
        self.assertIn("datasets", self.cfg)
        self.assertEqual(self.cfg["project"]["crs_analysis"], "EPSG:3310")

    def test_require_valid_param(self):
        """Verify require() returns non-TODO parameters correctly."""
        val = require("project.crs_analysis", self.cfg)
        self.assertEqual(val, "EPSG:3310")

    def test_require_todo_raises_error(self):
        """Verify require() raises ConfigError on parameters marked TODO."""
        with self.assertRaises(ConfigError) as ctx:
            require("datasets.dwr_crop_map.local_path", self.cfg, step="Module 1")
        self.assertIn("marked 'TODO'", str(ctx.exception))
        self.assertIn("Module 1", str(ctx.exception))

    def test_env_is_gitignored(self):
        """Verify that .env is explicitly excluded in .gitignore."""
        root = get_project_root()
        gitignore_path = root / ".gitignore"
        self.assertTrue(gitignore_path.exists(), ".gitignore file must exist")
        with open(gitignore_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f.readlines()]
        self.assertIn(".env", lines, ".env must be explicitly listed in .gitignore")


if __name__ == "__main__":
    unittest.main()
