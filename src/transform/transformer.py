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
    # ── normalize and flatten raw sources ──────────────────────────────────
    raw_holdings = raw.watchlist_df
    market_df = flatten_market_data(raw.markets_json)
    detail_df = flatten_coin_details(raw.details_by_id)

    # ── clean raw holdings ──────────────────────────────────
    cleaned_holdings = clean_portfolio(raw_holdings, config)

    # ── Merge all ──────────────────────────────────────────────────────────
    merged_holdings = merge_all_sources(cleaned_holdings, market_df, detail_df, config)

    # ── Compute ──────────────────────────────────────────────────
    enriched_holdings = compute_portfolio_metrics(merged_holdings, config)

    # ── Summaries ──────────────────────────────────────────────────────────
    category_summary = summarize_by_category(enriched_holdings, config)
    kpis = compute_portfolio_kpis(enriched_holdings, config)

    # ── Issues: Holdings with no live price must be VISIBLE, never silently dropped ─
    unpriced = enriched_holdings[
        enriched_holdings[config.columns.current_price_usd].isna()
    ].copy()
    if not unpriced.empty:
        df = cleaned_holdings
        coin = [str(df.loc[idx, config.columns.coin_id]) for idx in unpriced.index]
        report.add_issue(
            f"Enriched holdings: {coin} with no live price (excluded from totals)",
            len(unpriced),
        )
        log.warning(
            "⚠️ %d enriched holding(s): '%s' with no live price found",
            len(unpriced),
            coin,
        )

    report.output_row_count = len(enriched_holdings)
    log.info(
        "Transform complete - holdings enriched: %d | Portfolio value: $%s",
        len(enriched_holdings),
        f"{kpis['total_value_usd']:,.2f}",
    )

    return TransformResult(
        cleaned_df=cleaned_holdings,
        merged_df=merged_holdings,
        enriched_df=enriched_holdings,
        category_summary_df=category_summary,
        data_issues_df=unpriced,
        kpis=kpis,
    )
