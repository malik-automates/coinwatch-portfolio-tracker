"""
src/validation/quality_checks.py
───────────────
Two checkpoints:
    validate_raw()     runs BEFORE transform (is the input trustworthy?)
    validate_output()  runs AFTER transform  (is the output trustworthy?)

Both return True/False. They do NOT raise and do NOT stop the pipeline.

"""

import logging

from src.core.config import PipelineConfig
from src.core.models import QualityReport, RawSources, TransformResult
from src.validation.validator import validate_output, validate_raw

log = logging.getLogger(__name__)


def validate_holding(
    type: str = "",
    *,
    sources: RawSources,
    transform: TransformResult | None = None,
    config: PipelineConfig,
    report: QualityReport,
) -> bool:
    passed = True

    if type not in ("raw", "output"):
        log.error(
            "ValueError: Invalid Validation Type: %s, expecting ['raw', 'output']"
        )
        passed = False

        def print_msg(tmsg, fmsg):
            return tmsg if passed else fmsg

    if config.validate_raw == type:
        log.info("── VALIDATING RAW HOLDINGS ─────────────────────────────────────────")

        is_passed = validate_raw(sources, config=config, report=report)
        passed = is_passed

        report.validation_passed = passed
        log.info(
            "%s Raw Validation: %s",
            print_msg("✅", "❌"),
            print_msg("PASSED", "FAILED"),
        )
        return passed

    if config.validate_output == type:
        log.info("── VALIDATING OUTPUTS ─────────────────────────────────────────")

        if transform is None:
            log.error("Output validation requires transformed sources")
            return False
        is_passed = validate_output(transform, config=config, report=report)
        passed = is_passed

        report.validation_passed = passed
        log.info(
            "%s Output Validation: %s",
            print_msg("✅", "❌"),
            print_msg("PASSED", "FAILED"),
        )
        return passed

    return passed
