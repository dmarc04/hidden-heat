"""Backwards-compatible shim delegating to `hiddenheat run` (native-grid default path)."""

import sys
from typing import List, Optional

from hiddenheat.cli import main as cli_main


def run_v004_v002(from_cached: bool = False) -> int:
    """Delegate M2 v004 / M3 v002 native-grid run to `hiddenheat run`."""
    argv: List[str] = [
        "run",
        "--year", "2022",
        "--mode", "station",
        "--out-dir", "outputs/m2_wbgt/v004",
        "--m3-out-dir", "outputs/m3_rules/v002",
        "--mode-prefix", "v004",
        "--render-charts",
        "--reconcile",
    ]
    if not from_cached:
        argv.append("--live-gee")
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(run_v004_v002(from_cached="--from-cached" in sys.argv))
