"""
src/transform/enrich.py
────────────────
Enrich raw watchlist holding with data from congecko market.
"""

import logging

import pandas as pd

from src.core.config import PipelineConfig
from src.utils.coingecko_utils import load_flat_json, load_nested_json

log = logging.getLogger(__name__)


def flatten_market_data(markets_json: list[dict] | None) -> pd.DataFrame:
    """Flatten coingecko market data and covert it to Dataframe"""
    try:
        return load_flat_json(markets_json, name="markets_json")[
            ["id", "symbol", "current_price", "last_updated"]
        ]
    except TypeError as e:
        log.error({e})
        raise


def flatten_coin_details(details_by_id: dict[str, dict | None]) -> pd.DataFrame:
    """Flatten coin_details nested json and convert it to DataFrame"""
    try:
        return load_nested_json(details_by_id, name="coin_details")[
            [
                "id",
                "symbol",
                "market_data.current_price.usd",
                "links.homepage",
                "links.twitter_screen_name",
                "last_updated",
            ]
        ]
    except TypeError as e:
        log.error({e})
        raise


def merge_all_sources(
    watchlist_df: pd.DataFrame,
    market_df: pd.DataFrame,
    details_df: pd.DataFrame,
    config: PipelineConfig,
) -> pd.DataFrame:
    """doc loading..."""

    # Rename and normalize column name accross coingecko data sources
    mapper = {
        "symbol": "ticker",
        "current_price": "current_price_usd",
        "market.data.current_price.usd": "current_price_usd",
        "links.homepage": "homepage_links",
        "links.twitter_screen_name": "twitter_followers_links",
    }
    market_slim = market_df.rename(mapper)
    details_slim = details_df.rename(mapper)

    # 1 merge watchlist_df and markets_df o
    merged = watchlist_df.merge(
        market_slim, how="left", left_on="coin_id", right_on="id"
    )

    # check unmatch markets
    unmatch_markets = merged[config.columns.ticker].isnull().sum()
    if unmatch_markets > 0:
        log.warning(
            "%d watchlist holding have no matching coin market - check coin_id values",
            unmatch_markets,
        )

    # 2 join merged with details_df
    result = merged.merge(details_slim, how="left", left_on="coin_id", right_on="id")

    log.info(
        "Holdings enriched successfully by merging related data from CoinGecko markets -> %d rows x %d cols",
        *result.shape,
    )
    return result
