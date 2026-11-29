"""Verify bounded logs, privacy formatting, fallback and resource cleanup."""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from airboard.infrastructure.configuration import load_defaults
from airboard.infrastructure.logging import EventFormatter, LogSession


def test_logs_events_without_payloads_or_exception_secrets(tmp_path: Path) -> None:
    session = LogSession(tmp_path, load_defaults().logging)
    try:
        session.logger.info("application.started")
        session.logger.info("private_payload=%s", "never-store-this")
        try:
            raise ValueError("sensitive-exception-value")
        except ValueError:
            session.logger.exception("settings.save_failed")
    finally:
        session.close()
    contents = (tmp_path / "airboard.jsonl").read_text(encoding="utf-8")
    records = [json.loads(line) for line in contents.splitlines()]
    assert records[0]["event"] == "application.started"
    assert records[1]["event"] == "diagnostic.unstructured_event"
    assert records[2]["error_type"] == "ValueError"
    assert "never-store-this" not in contents
    assert "sensitive-exception-value" not in contents


def test_rotation_bounds_and_close_releases_handler(tmp_path: Path) -> None:
    logger = logging.getLogger("airboard")
    original_handlers = logger.handlers.copy()
    settings = replace(load_defaults().logging, max_bytes=1024, backup_count=2)
    for _ in range(2):
        session = LogSession(tmp_path, settings)
        for _ in range(100):
            session.logger.info("application.started")
        session.close()
        session.close()
    assert logger.handlers == original_handlers
    files = list(tmp_path.glob("airboard.jsonl*"))
    assert len(files) == 3
    assert all(path.stat().st_size <= 1024 for path in files)
    for path in files:
        path.unlink()  # Windows catches leaked file handles here.


def test_file_logging_failure_is_visible_and_uses_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("keep", encoding="utf-8")
    session = LogSession(blocked, load_defaults().logging)
    try:
        assert session.warning
        session.logger.warning("application.fallback")
    finally:
        session.close()
    assert "logging.file_unavailable" in capsys.readouterr().err
    assert blocked.read_text(encoding="utf-8") == "keep"


def test_formatter_rejects_non_string_payload() -> None:
    record = logging.LogRecord("airboard", logging.INFO, "", 0, {"frame": "data"}, (), None)
    assert json.loads(EventFormatter().format(record))["event"] == "diagnostic.unstructured_event"


def test_linked_log_outside_directory_falls_back_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    original = Path.resolve

    def redirected(path: Path, *args: object, **kwargs: Any) -> Path:
        if path.name == "airboard.jsonl":
            return tmp_path.parent / "outside-log"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", redirected)
    session = LogSession(tmp_path, load_defaults().logging)
    session.close()
    assert session.warning
    assert not (tmp_path / "airboard.jsonl").exists()
    assert "logging.file_unavailable" in capsys.readouterr().err
