"""Bounded strict JSON loading and atomic configuration persistence."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path
from typing import NoReturn

from airboard.application.settings import SettingsConflictError, SettingsIOError, SettingsSnapshot
from airboard.domain.settings import AppSettings, settings_from_mapping

MAX_SETTINGS_BYTES = 64 * 1024


def _reject_constant(value: str) -> NoReturn:
    raise ValueError("Nonfinite JSON numbers are not supported.")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON fields are not supported.")
        result[key] = value
    return result


def _decode(raw: bytes) -> AppSettings:
    if len(raw) > MAX_SETTINGS_BYTES:
        raise ValueError("Settings exceed the size limit.")
    data: object = json.loads(
        raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant
    )
    return settings_from_mapping(data)


def load_defaults() -> AppSettings:
    """Read packaged defaults; damaged installation is an explicit startup error."""
    return _decode(files("airboard.config").joinpath("defaults.json").read_bytes())


class JsonSettingsStore:
    """Preserve malformed files and reject changes since the last successful load."""

    def __init__(self, path: Path, defaults: AppSettings) -> None:
        self.path = path
        self._defaults = defaults

    def _read(self) -> bytes | None:
        try:
            with self.path.open("rb") as stream:
                return stream.read(MAX_SETTINGS_BYTES + 1)
        except FileNotFoundError:
            return None

    @staticmethod
    def _revision(raw: bytes | None) -> str | None:
        return hashlib.sha256(raw).hexdigest() if raw is not None else None

    def load(self) -> SettingsSnapshot:
        try:
            raw = self._read()
        except OSError:
            return SettingsSnapshot(
                self._defaults,
                None,
                False,
                "Cannot read settings. Defaults are active; saving is disabled to preserve data.",
            )
        if raw is None:
            return SettingsSnapshot(self._defaults, None)
        try:
            return SettingsSnapshot(_decode(raw), self._revision(raw))
        except (ValueError, UnicodeError, RecursionError):
            return SettingsSnapshot(
                self._defaults,
                self._revision(raw),
                False,
                "Invalid settings. Defaults are active; the original file is preserved. "
                "Repair or rename local-data/settings.json and restart before saving.",
            )

    def save(self, settings: AppSettings, expected_revision: str | None) -> str:
        """Write in the target directory, flush, then atomically replace the file."""
        temporary: Path | None = None
        raw = (json.dumps(asdict(settings), indent=2, sort_keys=True) + "\n").encode("utf-8")
        _decode(raw)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self._revision(self._read()) != expected_revision:
                raise SettingsConflictError(
                    "Settings changed outside AirBoard. Restart before saving."
                )
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.path.parent, prefix=".airboard-", suffix=".tmp", delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if self._revision(self._read()) != expected_revision:
                raise SettingsConflictError("Settings changed while saving. Restart before saving.")
            os.replace(temporary, self.path)
            return hashlib.sha256(raw).hexdigest()
        except OSError as error:
            raise SettingsIOError(
                "Cannot save settings. Check directory permissions and disk space."
            ) from error
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    logging.getLogger("airboard").warning("settings.temporary_cleanup_failed")
