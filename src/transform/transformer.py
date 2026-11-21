"""
src/transform/transformer.py
────────────────
TRANSFORM raw sources in, analysis-ready tables and KPIs out.
"""

import logging

from src.core.config import PipelineConfig
from src.core.models import QualityReport, RawSources, TransformResult
from src.transform.aggregator import summarize_by_category
from src.transform.calculator import compute_portfolio_kpis, compute_portfolio_metrics
from src.transform.cleaner import clean_portfolio
from src.transform.enrich import (
    flatten_coin_details,
    flatten_market_data,
    merge_all_sources,
)

log = logging.getLogger(__name__)


def transform(
    raw: RawSources, report: QualityReport, config: PipelineConfig
) -> TransformResult:
    # ── Normalize and flatten raw sources ──────────────────────────────────
    watchlist_df = raw.watchlist_df
    market_df = flatten_market_data(raw.markets_json)
    detail_df = flatten_coin_details(raw.details_by_id)

    # ── Merge all ──────────────────────────────────────────────────────────
    merged_holding = merge_all_sources(watchlist_df, market_df, detail_df, config)

    # ── Clean and Compute ──────────────────────────────────────────────────
    cleaned_holdings = clean_portfolio(merged_holding, config)
    enriched_holdings = compute_portfolio_metrics(cleaned_holdings, config)

    # ── Summaries ──────────────────────────────────────────────────────────
    category_summary = summarize_by_category(enriched_holdings, config)
    kpis = compute_portfolio_kpis(enriched_holdings, config)

    # ── Issues: Holdings with no live price must be VISIBLE, never silently dropped ─
    unpriced = enriched_holdings[
        enriched_holdings[config.columns.current_price_usd].isna()
    ].copy()
    if not unpriced.empty:
        report.add_issue(
            "Enriched holdings with no live price (excluded from totals)", len(unpriced)
        )
        log.warning("%d enriched holdings have no live price", len(unpriced))

    report.output_row_count = len(enriched_holdings)
    log.info(
        "Transform complete - holdings enriched: %d | Portfolio value: $%s",
        len(enriched_holdings),
        f"{kpis['total_value_usd']:,.2f}",
    )

    return TransformResult(
        holding_df=enriched_holdings,
        category_summary_df=category_summary,
        data_issues_df=unpriced,
        kpis=kpis,
    )
