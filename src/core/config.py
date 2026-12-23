"""
src/core/config.py
─────────────
All settings the application needs to run successfully
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=True)

# =====================================
# DIRECTORIES AND FILE PATH
# =====================================
BASE_DIR = Path.cwd()
DATA_DIR = BASE_DIR / "data"
FINAL_DIR = DATA_DIR / "final"
PROCESSED_DIR = DATA_DIR / "processed"
CACHE_DIR = DATA_DIR / "cache"
RAW_DIR = DATA_DIR / "raw"
LOG_DIR = BASE_DIR / "logs"
REPORT_DIR = BASE_DIR / "reports"

# PRIORITY FILE PATH
RAW_WATCHLIST_HOLDING_FILEPATH = RAW_DIR / "watchlist.csv"
TRACKER_LOG_FILEPATH = LOG_DIR / "tracker.log"
GOOGLE_CREDENTIAL_FILEPATH = DATA_DIR / "credentials" / "google_service_account.json"
GSHEET_ID = os.getenv("GSHEET_FILE_ID", "")


# ====================================
# WATCHLIST HOLDING
# ====================================
@dataclass
class Columns:
    # base columns
    coin_id: str = "coin_id"
    ticker: str = "ticker"
    category: str = "category"
    quantity: str = "quantity_held"
    avg_purchase: str = "avg_purchase_price_usd"

    # enriched columns
    current_price_usd: str = "current_price_usd"
    current_position_value_usd: str = "current_position_value_usd"
    cost_basis_usd: str = "cost_basis_usd"
    unrealized_pl_usd: str = "unrealized_pl_usd"
    unrealized_pl_pct: str = "unrealized_pl_pct"
    allocation_pct: str = "allocation_pct"
    last_updated: str = "last_updated"

    valid_categories: list[str] = field(
        default_factory=lambda: ["Layer 1", "Meme", "Payments", "Oracle"]
    )

    # required columns
    @property
    def required_columns(self) -> list[str]:
        return [
            self.coin_id,
            self.ticker,
            self.category,
            self.quantity,
            self.avg_purchase,
        ]


# =========================================
# COINGECKO CLIENT
# =========================================
@dataclass
class Coingecko:
    base_url: str = "http://api.coingecko.com/api/v3"
    api_key: str = os.getenv("COINGECKO_API_KEY", "")

    # rate limit config
    min_second_api_key: float = 0.7
    min_second_public: float = 2.1
    max_retries: int = 3
    backoff_base_seconds: int = 2  # 2s, 4s, 8s on successive retries


@dataclass
class Gsheets:
    sheet_id: str = GSHEET_ID
    credential: Path = GOOGLE_CREDENTIAL_FILEPATH


# ========================================
#  PIPELINE CONFIG
# ========================================
@dataclass(frozen=True)
class PipelineConfig:
    """
    Central configuration for the ETL tracker pipeline.
    """

    # ── environment & paths ───────────────────────────────────────────────
    env: str = "development"  # "development", production" or "staging"
    data_dir: Path = DATA_DIR
    final_dir: Path = FINAL_DIR
    processed_dir: Path = PROCESSED_DIR
    cache_dir: Path = CACHE_DIR
    raw_dir: Path = RAW_DIR
    log_dir: Path = LOG_DIR
    report_dir: Path = REPORT_DIR
    watchlist_file: Path = RAW_WATCHLIST_HOLDING_FILEPATH
    watchlist_filename: Path | None = None

    # ── portfolio ───────────────────────────────────────────────
    columns: Columns = field(default_factory=Columns)
    coingecko: Coingecko = field(default_factory=Coingecko)

    # ── Gsheets ───────────────────────────────────────────────
    gsheets: Gsheets = field(default_factory=Gsheets)

    # ── behaviour ─────────────────────────────────────────────────────────
    vs_currency: str = "usd"
    output_format: str = "json"  # csv | json
    skip_validation: bool = False
    skip_excel: bool = False
    push_sheets: bool = False
    sheet_name: str = "CoinWatch Portfolio"
    dry_run: bool = False
    log_level: str = "INFO"

    # ── validation thresholds ───────────────────────────────────────────────
    validate_raw: str = "raw"
    validate_output: str = "output"
    max_missing_rate: float = 0.10  # Fail if >10% for critical column missing
    min_rows_expected: int = 12  # Fail if if the output is lesser than this
    max_failed_coin_pct: float = 0.30  # fatal if more than 30% of coins not found
    max_data_age_hours: float = 1.0  # warn if API data is older than this

    def __post_init__(self):
        if self.watchlist_filename is not None:
            object.__setattr__(self, "watchlist_file", self.watchlist_filename)

    def ensure_dirs(self):
        """Create output directories on init. Called by the orchestrator, never at import time."""
        for d in [
            self.processed_dir,
            self.final_dir,
            self.report_dir,
            self.log_dir,
            self.cache_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> PipelineConfig:
        """Translate CLI arguments into a config. Keeps argparse out of the pipeline."""
        return cls(
            env=args.env,
            vs_currency=args.currency,
            output_format=args.output_format,
            skip_validation=args.skip_validation,
            skip_excel=args.skip_excel,
            push_sheets=args.push_sheets,
            sheet_name=args.sheet_name,
            dry_run=args.dry_run,
            log_level=args.log_level,
        )
