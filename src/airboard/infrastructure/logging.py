"""Bounded JSON event logs that exclude free-form payloads and exception values."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from airboard.domain.settings import LogSettings

_EVENTS = frozenset(
    {
        "application.started",
        "application.stopped",
        "application.unhandled_exception",
        "settings.theme_saved",
        "settings.save_failed",
        "settings.fallback_active",
        "settings.temporary_cleanup_failed",
        "logging.file_unavailable",
        "vision.starting",
        "vision.running",
        "vision.stopping",
        "vision.stopped",
        "vision.retry",
        "vision.error",
    }
)


class EventFormatter(logging.Formatter):
    """Only event identifiers and exception class names cross the log boundary."""

    def format(self, record: logging.LogRecord) -> str:
        event = record.msg
        if not isinstance(event, str) or event not in _EVENTS:
            event = "diagnostic.unstructured_event"
        payload = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": event,
        }
        if record.exc_info is not None and record.exc_info[0] is not None:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=True)


class LogSession:
    """Own exactly one AirBoard handler, restoring logger state during cleanup."""

    def __init__(self, directory: Path, settings: LogSettings) -> None:
        self.logger = logging.getLogger("airboard")
        self.warning: str | None = None
        self._previous_level = self.logger.level
        self._previous_propagate = self.logger.propagate
        self._closed = False
        self._handler: logging.Handler
        try:
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / "airboard.jsonl"
            if not target.resolve().is_relative_to(directory.resolve()):
                raise OSError("Log file resolves outside its storage directory.")
            self._handler = RotatingFileHandler(
                target,
                maxBytes=settings.max_bytes,
                backupCount=settings.backup_count,
                encoding="utf-8",
            )
        except OSError:
            self._handler = logging.StreamHandler(sys.stderr)
            self.warning = "File logging unavailable. Diagnostics are being written to stderr."
        self._handler.setFormatter(EventFormatter())
        self.logger.addHandler(self._handler)
        self.logger.setLevel(settings.level)
        self.logger.propagate = False
        if self.warning:
            self.logger.warning("logging.file_unavailable")

    def close(self) -> None:
        """Flush/release the owned handler; repeated cleanup is harmless."""
        if not self._closed:
            self.logger.removeHandler(self._handler)
            self._handler.close()
            self.logger.setLevel(self._previous_level)
            self.logger.propagate = self._previous_propagate
            self._closed = True
