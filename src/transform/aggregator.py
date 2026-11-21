"""
src/transform/aggregator.py
────────────────
...
"""

import logging

import pandas as pd

from src.core.config import PipelineConfig

log = logging.getLogger(__name__)


def summarize_by_category(df: pd.DataFrame, config: PipelineConfig) -> pd.DataFrame:
    """
    Category-level summary across all time.
    Answers: "Which ticker categories drive the most value?"

    Adds a rank column — clients love seeing ranks, it helps them prioritise.
    """

    summary = (
        df[config.columns.category]
        .groupby("category", observed=True)
        .agg(
            Total_Value=(config.columns.current_position_value_usd, "sum"),
            Total_PL=(config.columns.unrealized_pl_usd, "sum"),
            Number_of_Holdings=(config.columns.current_position_value_usd, "count"),
        )
        .reset_index()
        .sort_values("Total_Value", ascending=False)
    )

    summary["Value_rank"] = (
        summary["Total_Value"].rank(method="dense", ascending=False).astype(int)
    )

    summary["Total_Value"] = summary["Total_Value"].round(2)
    summary["Total_Value"] = summary["Total_Value"].round(2)

    log.info("Category summary: %d categories", len(summary))
    return summary
