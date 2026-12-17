"""
src/models.py
─────────────
Plain data containers shared across the pipeline.
No logic lives here. Dataclasses make stage inputs and outputs explicit,
instead of passing around loose tuples and dicts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

import pandas as pd


@dataclass
class QualityReport:
    """Tracks data quality findings throughout the pipeline run."""

    run_id: str = ""
    run_timestamp: str = field(
        default_factory=lambda: datetime.now().isoformat(timespec="seconds")
    )
    source_row_count: int = 0
    output_row_count: int = 0
    rows_dropped: int = 0
    coin_requested: int = 0
    coins_failed: list[str] = field(default_factory=list)
    issues_found: list[dict[str, str | int]] = field(default_factory=list)
    issues_fixed: list[dict] = field(default_factory=list)
    flags: list[dict[str, str]] = field(default_factory=list)
    validation_passed: bool = True

    def add_issue(
        self,
        description: str,
        count: int,
        fixed: bool = False,
    ) -> None:
        entry = {
            "description": description,
            "count": count,
        }
        if fixed:
            self.issues_fixed.append(entry)
        else:
            self.issues_found.append(entry)

    def add_flag(
        self, coin_id: str, flag: str, severity: str, description: str
    ) -> None:
        entry = {
            "coin_id": coin_id,
            "flag_type": flag,
            "severity": severity,
            "description": description,
        }
        self.flags.append(entry)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RawSources:
    """Output of extract(): untouched source data"""

    watchlist_df: pd.DataFrame
    markets_json: list[dict] | None
    details_by_id: dict[str, dict | None]


@dataclass
class TransformResult:
    """Output of transform(): everything the load stage needs"""

    cleaned_df: pd.DataFrame
    merged_df: pd.DataFrame
    enriched_df: pd.DataFrame
    category_summary_df: pd.DataFrame
    data_issues_df: pd.DataFrame  # holding with no live price
    kpis: dict


@dataclass
class PipelineResult:
    """What run_pipeline() returns. The ONLY thing main() needs to inspect."""

    run_id: str
    status: str = "success"  # success | partial | failed
    failed_stage: str | None = None
    error: str | None = None
    artifacts: dict[str, str] = field(default_factory=dict)
    soft_failures: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    elapsed_seconds: float = 0.0

    @property
    def exit_code(self) -> int:
        return {"success": 0, "failed": 1, "partial": 2}[self.status]
