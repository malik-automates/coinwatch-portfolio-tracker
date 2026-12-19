"""
src/load.py
───────────
LOAD (required) and PUBLISH (optional) functions.

Every function takes the paths it needs from config and returns what it
produced, so the orchestrator can record artifacts in the run manifest.
"""

import logging
from pathlib import Path

import pandas as pd

from src.core.config import PipelineConfig
from src.core.exceptions import PipelineError
from src.core.models import TransformResult
from src.reporting.excel import build_portfolio_excel, update_portfolio
from src.reporting.gsheets import publish

log = logging.getLogger(__name__)


def save_dataset(
    data: pd.DataFrame, filename, config: PipelineConfig, run_id: str
) -> dict[str, str]:
    """REQUIRED. The cleaned dataset is the core deliverable."""
    path = config.final_dir / f"{filename}_{run_id}.{config.output_format}"

    if config.dry_run:
        log.info("[DRY RUN] would write %s (%d rows)", path, len(data))
        return {}

    if config.output_format == "json":
        data.to_json(path, orient="records", indent=2, date_format="iso")
    else:
        data.to_csv(path, index=False, encoding="utf-8")

    log.info("Dataset saved → %s", path)
    return {"dataset": str(path)}


def build_excel(enriched_holdings: str, config: PipelineConfig, run_id: str) -> Path:
    # holding_dir = config.final_dir
    # holdings_path = max(
    #     holding_dir.glob("Coinwatch_*.xlsx"),
    #     key=lambda file: file.stat().st_mtime,
    #     default=None,
    # )
    # if holdings_path is not None:
    #     print("found: ", holdings_path)
    #     updated_xlsx = update_portfolio(holdings_path, enriched_holdings, config)
    #     log.info("%s updated successfully -> %s", updated_xlsx.name, updated_xlsx)
    #     return updated_xlsx

    path = config.final_dir / f"Coinwatch_Portfolio_Tracker_{run_id}.xlsx"
    holding_report_xlsx = build_portfolio_excel(enriched_holdings, path)
    log.info(
        "%s generated successfully -> %s", holding_report_xlsx.name, holding_report_xlsx
    )
    return holding_report_xlsx


def push_to_sheet(
    config: PipelineConfig,
    xlsx: Path,
    creds_path: Path,
    file_id=None,
    name: str = "Coinwatch_Portfolio_Tracker",
    folder_id=None,
    share_with=None,
) -> str | None:
    """OPTIONAL. Lazy import: gspread is only needed if the flag is used."""
    try:
        return publish(config, xlsx, creds_path, file_id, name, folder_id, share_with)
    except FileExistsError as fe:
        log.error({fe})
    except Exception as e:
        log.error("Unexpected error: %s", e)
