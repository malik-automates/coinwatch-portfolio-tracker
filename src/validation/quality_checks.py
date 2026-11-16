"""
src/validation/quality_checks.py
───────────────
Two checkpoints:
    validate_raw()     runs BEFORE transform (is the input trustworthy?)
    validate_output()  runs AFTER transform  (is the output trustworthy?)

Both return True/False. They do NOT raise and do NOT stop the pipeline.

"""

import logging

import pandas as pd

from src.core.config import PipelineConfig
from src.core.models import QualityReport, RawSources, TransformResult
from src.validation.validator import validate_output, validate_raw

log = logging.getLogger(__name__)


def validate_holding(
    type: str = "",
    *,
    raw: RawSources,
    output: TransformResult,
    config: PipelineConfig,
    report: QualityReport,
) -> bool:
    passed = True
    if type not in ("raw", "output"):
        log.error(
            "ValueError: Invalid validation type: %s, expecting ['raw', 'output']"
        )
        passed = False

    if config.validate_raw == type:
        log.info("── VALIDATING RAW HOLDING ─────────────────────────────────────────")

        is_passed = validate_raw(config=config, report=report)
        passed = is_passed

        report.validation_passed = passed
        log.info("✅ Raw validation: %s", "PASSED" if passed else "❌ FAILED")
        return passed

    return passed
