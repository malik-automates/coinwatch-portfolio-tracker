"""
src/cli.py
──────────────
The command-line entry point. This is the file the client runs.
"""

import argparse


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tracker",
        description="CoinWatch Capital: crypto portfolio reporting pipeline",
        epilog="Exit codes: 0 = success, 1 = failed, 2 = partial (delivered with warnings)",
    )
    p.add_argument(
        "--env", default="production", choices=["production", "staging", "dev"]
    )
    p.add_argument("--currency", default="usd", help="Quote currency (default: usd)")
    p.add_argument(
        "--output-format", default="json", choices=["csv", "json"], dest="output_format"
    )
    p.add_argument("--skip-validation", action="store_true", dest="skip_validation")
    p.add_argument("--skip-excel", action="store_true", dest="skip_excel")
    p.add_argument("--push-sheets", action="store_true", dest="push_sheets")
    p.add_argument("--sheet-name", default="CoinWatch Portfolio", dest="sheet_name")
    p.add_argument(
        "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Run all stages but write no files and push nothing",
    )
    p.add_argument(
        "--log-level",
        default="INFO",
        dest="log_level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return p
