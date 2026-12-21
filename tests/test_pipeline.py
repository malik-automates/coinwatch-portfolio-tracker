# tests/test_pipeline.py

import pytest

from src import pipeline
from src.core.config import PipelineConfig
from src.core.exceptions import PipelineError


@pytest.fixture
def config(tmp_path):
    return PipelineConfig(
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
        final_dir=tmp_path / "final",
        log_dir=tmp_path / "logs",
    )


def test_extract_failure_returns_failed_result(monkeypatch, config):
    def boom(cfg, report):
        raise PipelineError("extract", "CoinGecko unreachable")

    monkeypatch.setattr(pipeline, "extract", boom)

    result = pipeline.run_pipeline(config)

    assert result.status == "failed"
    assert result.exit_code == 1
    assert result.failed_stage == "extract"
    assert "unreachable" in result.error


def test_validation_failure_stops_before_transform(monkeypatch, config):
    called = {"transform": False}

    monkeypatch.setattr(pipeline, "extract", lambda cfg, report: object())
    monkeypatch.setattr(pipeline, "validate_raw", lambda raw, cfg, report: False)

    def fake_transform(raw, report):
        called["transform"] = True

    monkeypatch.setattr(pipeline, "transform", fake_transform)

    result = pipeline.run_pipeline(config)

    assert result.status == "failed"
    assert result.failed_stage == "validate_raw"
    assert called["transform"] is False, (
        "transform must NOT run after failed validation"
    )


def test_audit_trail_written_even_on_failure(monkeypatch, config):
    monkeypatch.setattr(
        pipeline,
        "extract",
        lambda cfg, report: (_ for _ in ()).throw(PipelineError("extract", "down")),
    )

    result = pipeline.run_pipeline(config)

    assert (config.final_dir / f"quality_report_{result.run_id}.json").exists()
    assert (config.final_dir / f"run_manifest_{result.run_id}.json").exists()
