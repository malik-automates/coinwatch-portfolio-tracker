"""
src/transform/calculator.py
────────────────
...
"""

from collections.abc import Hashable

import numpy as np
import pandas as pd

from src.core.config import PipelineConfig


def compute_portfolio_kpis(df: pd.DataFrame, config: PipelineConfig) -> dict:
    """
    Headline numbers for the UI dashboard KPI tiles.

    Only holdings with BOTH a live price and a purchase price count toward
    P/L. Otherwise a missing purchase price (like SOL in our watchlist)
    would silently inflate or deflate the percentage.
    """
    position_valued = df.dropna(subset=[config.columns.current_position_value_usd])
    pl_rows = df.dropna(
        subset=[config.columns.unrealized_pl_usd, config.columns.cost_basis_usd]
    )

    total_position_value = float(
        position_valued[config.columns.current_position_value_usd].sum()
    )
    total_pl = float(pl_rows[config.columns.unrealized_pl_usd].sum())
    total_cost = float(pl_rows[config.columns.cost_basis_usd].sum())
    total_pl_pct = round(total_pl / total_cost * 100, 2) if total_cost else 0.0

    best = worst = None

    if not pl_rows.empty:
        best_row = np.argmax(pl_rows[config.columns.unrealized_pl_usd])
        worst_row = np.argmin(pl_rows[config.columns.unrealized_pl_usd])

        best = pl_rows.loc[best_row, [config.columns.coin_id]]
        worst = pl_rows.loc[worst_row, [config.columns.coin_id]]

    return {
        "total_value_usd": total_position_value,
        "total_pl_usd": total_pl,
        "total_pl_pct": total_pl_pct,
        "best_performer": best,
        "worst_performer": worst,
        "holdings_valued": len(position_valued),
        "holdings_total": len(df),
    }


def compute_portfolio_metrics(df: pd.DataFrame, config: PipelineConfig):
    df = df.copy()
    df = compute_position_metrics(df, config)
    df = compute_allocation(df, config)
    return df


def compute_position_metrics(df: pd.DataFrame, config: PipelineConfig) -> pd.DataFrame:
    df = calculate_curr_position_value(df, config)
    df = calculate_cost_basis(df, config)
    df = calculate_unrealized_pl(df, config)
    df = calculate_unrealized_pl_pct(df, config)
    return df


def compute_allocation(df: pd.DataFrame, config: PipelineConfig) -> pd.DataFrame:
    df = df.copy()
    total_value = df[config.columns.current_position_value_usd].sum()
    df[config.columns.allocation_pct] = (
        df[config.columns.current_position_value_usd] / total_value * 100
    )
    return df


# ========= HELPER FUNCTION =========


def calculate_curr_position_value(
    df: pd.DataFrame, config: PipelineConfig
) -> pd.DataFrame:
    df[config.columns.current_position_value_usd] = (
        df[config.columns.quantity] * df[config.columns.current_price_usd]
    )
    return df


def calculate_cost_basis(df: pd.DataFrame, config: PipelineConfig) -> pd.DataFrame:
    df[config.columns.cost_basis_usd] = (
        df[config.columns.avg_purchase] * df[config.columns.quantity]
    )
    return df


def calculate_unrealized_pl(df: pd.DataFrame, config: PipelineConfig) -> pd.DataFrame:
    df[config.columns.unrealized_pl_usd] = (
        df[config.columns.current_position_value_usd]
        - df[config.columns.cost_basis_usd]
    )
    return df


def calculate_unrealized_pl_pct(
    df: pd.DataFrame, config: PipelineConfig
) -> pd.DataFrame:
    df[config.columns.unrealized_pl_pct] = np.where(
        df[config.columns.cost_basis_usd] > 0,
        (
            df[config.columns.unrealized_pl_usd]
            / df[config.columns.cost_basis_usd]
            * 100
        ),
        np.nan,
    )
    return df
