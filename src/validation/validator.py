"""
src/validation/quality_checks.py
───────────────
Two checkpoints:
    validate_raw()     runs BEFORE transform (is the input trustworthy?)
    validate_output()  runs AFTER transform  (is the output trustworthy?)

Both return True/False. They do NOT raise and do NOT stop the pipeline.

"""

import json
import logging

import pandas as pd

from src.core.config import PipelineConfig
from src.core.models import QualityReport, RawSources, TransformResult

log = logging.getLogger(__name__)


def validate_raw(
    raw: RawSources,
    config: PipelineConfig,
    report: QualityReport,
) -> bool:
    """
    Validate raw data against quality rules.

    Returns:
        True if validation passes, False if fails.
    """
    log.info("── VALIDATING RAW HOLDINGS ─────────────────────────────────────────")
    watchlist_df = raw.watchlist_df
    is_passed = _validate("raw", watchlist_df, config, report)
    passed = is_passed

    report.validation_passed = passed

    log.info(
        "%s Raw Validation: %s",
        _print_msg("✅", "❌", passed),
        _print_msg("PASSED", "FAILED", passed),
    )

    return passed


def validate_output(
    transform: TransformResult,
    config: PipelineConfig,
    report: QualityReport,
) -> bool:
    """
    Validate outputs data against quality rules.

    Returns:
        True if validation passes, False if fails.
    """
    log.info("── VALIDATING OUTPUTS ─────────────────────────────────────────")
    enriched_df = transform.enriched_df

    # ── Rule 1: General validation ───────────────────────────────
    is_passed = _validate("output", enriched_df, config, report)
    passed = is_passed

    #  ── Rule 2: Data freshness: warn only. Stale data is the client's call to make ──────────────
    coin_market_path = config.cache_dir / "coin_markets_data.json"
    if not coin_market_path.exists():
        log.error("Coin markets data not found on cache storage!")
        passed = False
    markets_data: dict = json.loads(coin_market_path.read_text(encoding="utf-8"))
    age = _oldest_update_age_hours(markets_data)
    if age is not None and age > config.max_data_age_hours:
        log.error(
            "FAILED - Oldest price is %.1f hours old (limit %.1f)",
            age,
            config.max_data_age_hours,
        )
        report.add_issue(f"Stale prices: oldest is {age:.1f}h old", 1)
        passed = False
    else:
        log.info("PASSED - market data is within 1 hour")

    # ── Rule 2: No negative position ───────────────────────────────
    if (enriched_df[config.columns.current_position_value_usd].dropna() < 0).any():
        log.error("Negative position value found")
        report.add_issue("Negative position value in output", 1)
        passed = False
    else:
        log.info("PASSED - No negative position found")

    # ── Rule 3: Allocation of priced holdings must sum to  ~100 ─────
    alloc = enriched_df[config.columns.allocation_pct].dropna()
    if not alloc.empty and abs(alloc.sum() - 100) > 0.5:
        log.error("Allocation sums to  %.2f%%, expected 100%%", alloc.sum())
        report.add_issue(f"Allocation sum to {alloc.sum():.2f}%", 1)
        passed = False
    else:
        log.info("PASSED - Allocation of price holdings is sum up to 100")

    # ── Rule 4: Cleaning should never Add rows ─────
    if len(enriched_df) > report.source_row_count:
        log.error(
            "Output has more rows (%d) than source (%d)",
            len(enriched_df),
            report.source_row_count,
        )
        passed = False
    else:
        log.info("PASSED - No new rows added after cleaning")

    report.validation_passed = passed
    log.info(
        "%s Output Validation: %s",
        _print_msg("✅", "❌", passed),
        _print_msg("PASSED", "FAILED", passed),
    )
    return passed


# ======================= HELPER FUNCTION ============================


def _print_msg(tmsg, fmsg, passed: bool = True):
    return tmsg if passed else fmsg


def _oldest_update_age_hours(markets_json: dict | list[dict] | None) -> float | None:
    """How stale is the OLDEST Price in the API Response?"""
    stamps: list = (
        [c.get("last_updated") for c in markets_json if c.get("last_updated")]
        if markets_json is not None
        else []
    )
    if not stamps:
        return None
    oldest = pd.to_datetime(
        stamps,
        utc=True,
    ).min()
    return (pd.Timestamp.now(tz="UTC") - oldest).total_seconds() / 3600


def _validate(
    type: str,
    df: pd.DataFrame,
    config: PipelineConfig,
    report: QualityReport,
) -> bool:
    passed = True
    pass_output = True

    if type == "output":
        log.info("Running validation for output...")

    # ── Rule 1: Required columns must exist ───────────────────────────────
    required_cols = config.columns.required_columns
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        log.error("❌ FAILED - Missing required columns: %s", missing_cols)
        report.add_issue(f"Missing Columns: {missing_cols}", len(missing_cols))
        passed = pass_output = False
    else:
        log.info("PASSED - All required columns present.")

    # ── Rule 2: Missing values in critical columns ───────────────────────────────
    critical_cols = config.columns.required_columns
    for col in critical_cols:
        if col not in df.columns:
            continue
        if col == config.columns.coin_id:
            null_count = df[col].isnull().sum()
            if null_count > 0:
                log.error("❌ FAILED - '%s' must not have missing values!", col)
                passed = pass_output = False
        missing_count = df[col].isna().sum()
        missing_rate = missing_count / len(df)
        if missing_rate > config.max_missing_rate:
            log.error(
                "❌ FAILED - '%s' is %.1f%% missing (threshold: %.1f%%)",
                col,
                missing_rate * 100,
                config.max_missing_rate * 100,
            )
            report.add_issue(
                f"Columnn {col} exceed missing threshold: {missing_rate:.1%}",
                missing_count,
            )
            passed = pass_output = False
        elif missing_count > 0:
            if type == "output" and col == config.columns.avg_purchase:
                log.info("PASSED - '%s' missing value is handled", col)
                report.add_issue(f"{col} has missing value", missing_count)
            else:
                log.warning(
                    "⚠️  '%s' has %d missing values (%.1f%%)",
                    col,
                    missing_count,
                    missing_rate * 100,
                )
                report.add_issue(f"{col} has missing value", missing_count)

                col_na_df = df.loc[df[col].isna()]
                for idx in col_na_df.index:
                    coin_id = df.loc[idx, config.columns.coin_id]
                    report.add_flag(
                        str(coin_id),
                        "MISSING_VALUE",
                        "MEDIUM",
                        f"{col} has missing value",
                    )
        else:
            log.info("PASSED - '%s' has 'No Missing Values'", col)

    # ── Rule 3: Too many coins not found means the watchlist itself is suspect ─────────────────
    if report.coin_requested:
        failed_pct = len(report.coins_failed) / report.coin_requested
        if failed_pct > config.max_failed_coin_pct:
            log.error(
                "❌ FAILED - %.0f%% of coin_ids not found (limit %.0f%%)",
                failed_pct * 100,
                config.max_failed_coin_pct * 100,
            )
            report.add_issue(
                f"Failed-coin rate {failed_pct:.0%} exceeds limit",
                len(report.coins_failed),
            )
            passed = pass_output = False
    if report.coins_failed:
        log.warning(
            "⚠️  %d coins failed to fetch: %s",
            len(report.coins_failed),
            report.coins_failed,
        )
        for coin in report.coins_failed:
            report.add_flag(coin, "API_ERROR_404", "HIGH", "Coin ID not found")

    # ── Rule 5: Duplicate coin IDs ───────────────────────────────────────
    dup_coin_df = df.loc[df[config.columns.coin_id].duplicated()]
    dup_count = len(dup_coin_df)
    if dup_count > 0:
        log.warning("⚠️  Found %d duplicate entry", dup_count)
        report.add_issue(
            f"{coin_id} has Duplicate Entry",
            dup_count,
        )
        pass_output = False

        for idx in dup_coin_df.index:
            coin_id = dup_coin_df.loc[idx, config.columns.coin_id]
            report.add_flag(
                str(coin_id),
                "DUPLICATE_ENTRY",
                "MEDIUM",
                f"{coin_id} has Duplicate Entry",
            )
    else:
        log.info("PASSED - No duplicate found in coin_ids")

    # ── Rule 6: Valid category values ───────────────────────────────────────
    valid_categories = set(config.columns.valid_categories)
    actual_categories = (
        df[config.columns.category].str.strip().str.capitalize().dropna().unique()
    )
    invalid_categories = set(actual_categories) - valid_categories
    if invalid_categories:
        count = (
            df[config.columns.category]
            .str.capitalize()
            .str.strip()
            .isin(invalid_categories)
            .sum()
        )
        log.warning(
            "⚠️ %d Unrecognised category values found: %s", count, invalid_categories
        )
        report.add_issue(f"Unrecognised category values: {invalid_categories}", count)
        pass_output = False
    else:
        log.info("PASSED - All Categories are VALID!")

    # ── Rule 7: Negative quantity ───────────────────────────────────────
    negative_qty = df.loc[df[config.columns.quantity] < 0, config.columns.quantity]
    negative_qty_count = len(negative_qty)
    if negative_qty_count > 0:
        log.warning("⚠️  '%d' Negative quantity values found", negative_qty_count)
        report.add_issue(
            f"Negative quantity: '{negative_qty_count}' found", negative_qty_count
        )
        pass_output = False
        for idx in negative_qty.index:
            coin_id = df.loc[idx, config.columns.coin_id]
            report.add_flag(
                str(coin_id),
                "NEGATIVE_QUANTITY",
                "MEDIUM",
                f"{config.columns.quantity} has Negative value",
            )
    else:
        log.info("PASSED - No Negative quantity found")

    # ── Rule 8: Inconsistent ticker casing ───────────────────────────────────────
    ticker_df = df[config.columns.ticker]
    not_uppercases = [v for v in ticker_df.values if v.strip() != v.strip().lower()]
    if len(not_uppercases) > 0:
        log.warning(
            "⚠️  Found %d inconsistent ticker casing, expecting lowercase: %s",
            len(not_uppercases),
            not_uppercases,
        )
        report.add_issue(
            f"Inconsistent Ticker casing: {len(not_uppercases)} found",
            len(not_uppercases),
        )
        pass_output = False
    else:
        log.info("PASSED - No inconsistent ticker casing found")

    all_passed = pass_output if type == "output" else passed

    return all_passed
