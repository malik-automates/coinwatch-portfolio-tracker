"""
src/pipeline.py
───────────────
THE ORCHESTRATOR.

This module owns the control flow of the entire system:
    • the ORDER stages run in
    • which failures STOP the run and which only WARN
    • timing of every stage
    • the audit trail (quality report + run manifest), written even on failure

It contains no business logic and no argparse. Anything that wants to run
the pipeline (CLI, scheduler, tests, a future API endpoint) calls
run_pipeline(config) and inspects the returned PipelineResult.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from src.core.config import PipelineConfig
from src.core.exceptions import PipelineError
from src.core.models import PipelineResult, QualityReport
from src.extract import extract
from src.load.loader import build_excel, push_to_sheet, save_dataset
from src.transform.transformer import transform
from src.validation.validator import validate_output, validate_raw

log = logging.getLogger(__name__)

# ═════════════════════════════════════════════════════════════════════════════
# STAGE WRAPPER
# Gives every stage uniform logging, timing, and error normalisation.
# ═════════════════════════════════════════════════════════════════════════════


@contextmanager
def stage(name: str, result: PipelineResult) -> Generator[None, None, None]:
    """
    Usage:
        with stage("extract", result):
            raw = extract(config, report)

    • Logs start and finish.
    • Records elapsed time in result.timings (even if the stage fails).
    • Converts ANY unexpected exception into a PipelineError that names the
    * stage, so the final error message always says WHERE it broke.
    """
    start = time.perf_counter()
    count = len(result.timings) + 1
    log.info("▶ stage: %d [%s] starting...", count, name)
    try:
        yield
    except PipelineError:
        raise
    except Exception as exc:
        log.exception("Unexpected error in stage '%s'", name)
        raise PipelineError(name, f"{type(exc).__name__}: {exc}") from exc
    else:
        log.info("✔  %s finished in %.2fs", name, time.perf_counter() - start)
    finally:
        result.timings[name] = round(time.perf_counter() - start, 2)


def run_optional(
    name: str, fn: Callable[[], str | None], result: PipelineResult
) -> None:
    """
    Run a SOFT stage. If it fails, log a warning, record it, and carry on.
    The required deliverable is already safely saved at this point.
    """
    try:
        with stage(name, result):
            fn()
    except PipelineError as err:
        log.warning(
            "Optional step '%s' failed. Delivery continues. %s", name, err.message
        )
        result.soft_failures.append(name)


# ═════════════════════════════════════════════════════════════════════════════
# AUDIT TRAIL
# ═════════════════════════════════════════════════════════════════════════════
def write_audit_trail(
    config: PipelineConfig, result: PipelineResult, report: QualityReport
) -> None:
    """
    Persist the quality report and run manifest. Called from `finally`,
    so a failed run still leaves evidence. Never raises: an audit failure
    must not mask the real error.
    """
    if config.dry_run:
        log.info(
            "[DRY RUN] would write quality report and run manifest for %s",
            result.run_id,
        )
        return
    try:
        report_path = config.final_dir / f"quality_report_{result.run_id}.json"
        manifest_path = config.final_dir / f"run_manifest_{result.run_id}.json"

        report_path.write_text(
            json.dumps(report.to_dict(), indent=2, default=str), encoding="utf-8"
        )
        manifest = {**asdict(result), "exist_code": result.exit_code}
        manifest_path.write_text(
            json.dumps(manifest, indent=2, default=str), encoding="utf-8"
        )

        result.artifacts["quality_report"] = str(report_path)
        result.artifacts["run_manifest"] = str(manifest_path)

        log.info("Audit trail written → %s", report_path.parent)

    except OSError as exc:
        log.error("Could not write audit trail: %s", exc)


# ═════════════════════════════════════════════════════════════════════════════
# THE ORCHESTRATOR
# ═════════════════════════════════════════════════════════════════════════════


def run_pipeline(config: PipelineConfig) -> PipelineResult:
    """
    Run the full CoinWatch pipeline.

    Never raises for expected failures. It returns a PipelineResult whose
    `status` is "success", "partial", or "failed". The caller decides what
    to do with that (exit code, alert, retry).
    """
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    result = PipelineResult(run_id)
    report = QualityReport(run_id)
    started = time.perf_counter()
    filename = "coinwatch_portfolio_tracker"

    log.info("═" * 60)
    log.info(
        "CoinWatch pipeline | run %s | env=%s | dry_run=%s",
        run_id,
        config.env,
        config.dry_run,
    )
    log.info("═" * 60)

    try:
        if not config.dry_run:
            config.ensure_dirs()

        # ── 1. EXTRACT (required) ─────────────────────────────────────────
        with stage("extract", result):
            raw = extract(config, report)

        # ── 2. VALIDATE RAW (required, unless explicitly skipped) ─────────
        if config.skip_validation:
            log.warning(
                "Raw validation SKIPPED by flag. Not recommended for production."
            )
        else:
            with stage("validate_raw", result):
                if not validate_raw(raw, config, report):
                    raise PipelineError(
                        "validate_raw",
                        "Raw data failed validation. See quality report.",
                    )

        # ── 3. TRANSFORM (required) ───────────────────────────────────────
        with stage("transform", result):
            transformed = transform(raw, report=report, config=config)

        # ── 4. VALIDATE OUTPUT (required) ─────────────────────────────────
        with stage("validate_output", result):
            if not validate_output(transformed, config, report):
                raise PipelineError(
                    "validate_output", "Output failed sanity checks. Refusing to ship."
                )

        # ── 5. LOAD (required) ────────────────────────────────────────────
        with stage("load", result):
            dataset = save_dataset(transformed.merged_df, filename, config, run_id)
            result.artifacts.update(dataset)

        # ── 6. PUBLISH (optional: failures downgrade status, never abort) ─
        if config.skip_excel:
            log.info("Excel report skipped (--skip-excel)")
        elif config.dry_run:
            log.info("[DRY RUN] would build Excel report")
        else:
            xlsx_path = build_excel(dataset["dataset"], config, run_id)

            def _excel(xlsx_path: Path) -> None:
                result.artifacts["excel"] = str(xlsx_path)

            run_optional("build_excel", lambda: _excel(xlsx_path), result)

        if config.push_sheets:
            if config.dry_run:
                log.info("[DRY RUN] would push to Google Sheet '%s'", config.sheet_name)
            else:
                sheet_url = push_to_sheet(
                    config,
                    xlsx_path,
                    config.gsheets.credential,
                    config.gsheets.sheet_id,
                )

                def _sheets(sheet_url: str) -> None:
                    result.artifacts["sheets"] = sheet_url

                if sheet_url is not None:
                    run_optional(
                        "push_sheets",
                        lambda: _sheets(sheet_url),
                        result,
                    )

        # ── Final status ──────────────────────────────────────────────────
        degraded = bool(result.soft_failures or report.coins_failed)
        result.status = "partial" if degraded else "success"

    except PipelineError as err:
        result.status = "failed"
        result.failed_stage = err.stage
        result.error = err.message
        log.error("Pipeline FAILED at '%s': %s", err.stage, err.message)

    except Exception as exc:  # safety net for bugs in the orchestrator itself
        result.status = "failed"
        result.failed_stage = "orchestrator"
        result.error = f"{type(exc).__name__}: {exc}"
        log.exception("Unexpected orchestrator error")

    finally:
        result.elapsed_seconds = round(time.perf_counter() - started, 2)
        write_audit_trail(config, result, report)

    return result
