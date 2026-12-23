"""
tracker.py
──────────────
The command-line entry point. This is the file the client runs.

main() does exactly four things:
    1. parse arguments
    2. build the config
    3. configure logging
    4. call run_pipeline() and translate the result into an exit code

Usage:
    python src/run_all.py                      full run
    python src/run_all.py --dry-run            run everything, write nothing
    python src/run_all.py --push-sheets        also update Google Sheets
    python src/run_all.py --currency gbp       report in GBP
    python src/run_all.py --skip-excel --output-format json
"""

import logging
import sys

from src.cli import build_arg_parser
from src.core.config import PipelineConfig
from src.core.logging_setup import setup_logging
from src.core.models import PipelineResult
from src.pipeline import run_pipeline

log = logging.getLogger("tracker")


def print_summary(result: PipelineResult) -> None:
    icon = {"success": "✅", "partial": "⚠️ ", "failed": "❌"}[result.status]
    log.info("═" * 60)
    log.info("RUN SUMMARY  %s  %s", icon, result.status.upper())
    log.info("═" * 60)
    for name, secs in result.timings.items():
        log.info("  %-16s %6.2fs", name, secs)
    log.info("  %-16s %6.2fs", "TOTAL", result.elapsed_seconds)
    for label, path in result.artifacts.items():
        log.info("  → %-15s %s", label, path)
    if result.soft_failures:
        log.warning("  Soft failures: %s", ", ".join(result.soft_failures))
    if result.error:
        log.error("  Failed at '%s': %s", result.failed_stage, result.error)
    log.info("═" * 60)


def main(argv: list[str] | None = None) -> int:
    """Returns an exit code instead of calling sys.exit(), so it stays testable."""
    args = build_arg_parser().parse_args(argv)
    config = PipelineConfig.from_args(args)
    config.ensure_dirs()
    setup_logging(config.log_dir, config.log_level)

    result = run_pipeline(config)
    print_summary(result)
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
