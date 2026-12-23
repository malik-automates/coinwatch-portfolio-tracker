"""
EXTRACT: read the client's watchlist, then call CoinGecko.

Failure policy implemented here:
    • watchlist missing              → PipelineError (fatal)
    • markets endpoint returns None  → PipelineError (fatal)
    • some coin_ids not found        → recorded in report (soft)
    • some detail calls fail         → recorded in report (soft)
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from src.api_client.coingecko.fetcher import get_coin_details_batch, get_markets
from src.core.config import PipelineConfig
from src.core.exceptions import PipelineError
from src.core.models import QualityReport, RawSources

log = logging.getLogger(__name__)


# LOAD RAW WATCHLIST
def load_watchlist(filepath: Path) -> pd.DataFrame:
    """load watchlist holding from csv or excel file to dataframe"""
    df = ""

    def log_df_info(ext: str, df: pd.DataFrame, filepath: Path):
        log.info(
            "Loaded %d rows x %d cols from '%s'.'%s'", *df.shape, filepath.name, ext
        )

    if filepath.suffix == ".csv":
        df = pd.read_csv(
            filepath,
            dtype={"coin_id": "string", "ticker": "string", "category": "string"},
            na_values=["", "N/A", "NULL", "null", "nan", "none"],
            low_memory=False,
        )
        log_df_info("csv", df, filepath)
        return df
    elif filepath.suffix in [".xlsx", ".xls"]:
        df = pd.read_excel(filepath, index_col=False)
        log_df_info("excel", df, filepath)
        return df
    else:
        raise ValueError("Invalid watchlist file! File should be either CSV or Excel")


def extract(config: PipelineConfig, report: QualityReport) -> RawSources:
    watchlist_path = config.watchlist_file
    if not watchlist_path.exists():
        raise PipelineError("extract", f"Watchlist not found: {watchlist_path}")

    watchlist_df = load_watchlist(watchlist_path)
    report.source_row_count = len(watchlist_df)

    coin_ids = watchlist_df[config.columns.coin_id].dropna().unique().tolist()
    report.coin_requested = len(coin_ids)

    log.info("Found %d unique coin_ids", report.coin_requested)

    # ── Market data: ONE batched call ─────────────────────────────────────
    markets_json = get_markets(coin_ids, config=config)
    if not markets_json:
        raise PipelineError(
            "extract",
            "Coingecko /coins/market returned no data. "
            "Check API key valid? Network up? coin id correct?",
        )

    # ── Which coin_ids did CoinGecko not recognise? (soft failure) ─────────
    returned_ids = {coin["id"] for coin in markets_json}
    not_found = sorted(set(coin_ids) - returned_ids)
    if not_found:
        report.coins_failed.extend(not_found)
        report.add_issue(
            f"{report.coin_requested} {'coin_ids' if len(coin_ids) > 0 else 'coin_id'} not found: {not_found}",
            len(coin_ids),
        )
        log.warning("⚠️ coin_ids not found: %s", not_found)

    # ── get the required coins that exist on markets data and then cache (saves rate-limit budget) ───
    coin_markets_found = [coin for coin in markets_json if coin["id"] in returned_ids]
    coin_markets_path = config.cache_dir / "coin_markets_data.json"
    coin_markets_path.write_text(
        json.dumps(coin_markets_found, indent=2, default=str), encoding="utf-8"
    )

    # ── fetch coin details once: only for coins that exist (saves rate-limit budget) ───
    details_coin_path = config.cache_dir / "details_coin_id.json"

    def _get_coin_details_json(coin_path: Path, returned_ids: set) -> dict:
        if not coin_path.exists():
            log.info(
                "Coin details by Id not found - fetching new coin details from Coingecko..."
            )
            return {}

        coin_details_json: dict[str, dict | None] = json.loads(
            coin_path.read_text(encoding="utf-8")
        )
        file_age = datetime.now() - datetime.fromtimestamp(
            details_coin_path.stat().st_mtime
        )

        if len(coin_details_json) != len(returned_ids):
            log.info(
                "Cached coin details by Id do not match the current returned Id - fetching new coin details from Coingecko..."
            )
            coin_path.unlink()
            return {}

        if file_age > timedelta(days=7):
            log.info(
                "Cached coin details by Id is older than 7 days - fetching new coin details from Coingecko..."
            )
            coin_path.unlink()
            return {}

        log.info(
            "Coin details by Id is still fresh and valid on cached - skipping fetching from Coingecko"
        )
        return coin_details_json

    coin_details = _get_coin_details_json(details_coin_path, returned_ids)

    if coin_details:
        details_by_id = coin_details
    else:
        details_by_id = get_coin_details_batch(sorted(returned_ids), config)
        details_coin_path.write_text(
            json.dumps(details_by_id, indent=2, default=str), encoding="utf-8"
        )

    detail_failures = sorted(
        cid for cid, payloads in details_by_id.items() if payloads is None
    )

    if detail_failures:
        report.add_issue(
            f"Detail fetch failed for: {detail_failures}", len(detail_failures)
        )
        log.warning("Detail fetch failed for: %s", detail_failures)

    return RawSources(
        watchlist_df=watchlist_df,
        markets_json=coin_markets_found,
        details_by_id=details_by_id,
    )
