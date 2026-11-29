"""Exercise real file IO, malformed data preservation and failed atomic saves."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from airboard.application.settings import (
    SettingsConflictError,
    SettingsIOError,
    SettingsSession,
)
from airboard.domain.settings import Theme
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults


def test_missing_settings_use_packaged_defaults_without_creating_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    snapshot = JsonSettingsStore(path, load_defaults()).load()
    assert snapshot.settings.theme is Theme.LIGHT
    assert snapshot.writable and snapshot.warning is None
    assert not path.exists()


def test_valid_save_round_trips_and_returns_revision(tmp_path: Path) -> None:
    store = JsonSettingsStore(tmp_path / "settings.json", load_defaults())
    session = SettingsSession(store)
    session.change_theme(Theme.DARK)
    loaded = store.load()
    assert loaded.settings.theme is Theme.DARK
    assert loaded.revision is not None
    assert len(loaded.revision) == 64
    assert loaded.warning is None


@pytest.mark.parametrize(
    "contents",
    [
        b"{bad",
        b"[]",
        b"\xff",
        b"{" + b"x" * 65536,
        b'{"schema_version":1,"schema_version":1}',
        b'{"value":NaN}',
        b"[" * 1500,
    ],
)
def test_invalid_file_is_preserved_and_blocks_automatic_overwrite(
    tmp_path: Path, contents: bytes
) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(contents)
    store = JsonSettingsStore(path, load_defaults())
    session = SettingsSession(store)
    assert session.warning
    assert not session.writable
    with pytest.raises(SettingsConflictError):
        session.change_theme(Theme.DARK)
    assert path.read_bytes() == contents


def test_external_file_change_is_detected_before_save(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    session = SettingsSession(JsonSettingsStore(path, load_defaults()))
    path.write_text('"external data"', encoding="utf-8")
    with pytest.raises(SettingsConflictError):
        session.change_theme(Theme.DARK)
    assert path.read_text(encoding="utf-8") == '"external data"'
    assert session.settings.theme is Theme.LIGHT


def test_replace_failure_preserves_original_and_cleans_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    store = JsonSettingsStore(path, load_defaults())
    revision = store.save(load_defaults(), None)
    original = path.read_bytes()

    def denied(*args: object) -> NoReturn:
        raise PermissionError("simulated replace denial")

    monkeypatch.setattr("airboard.infrastructure.configuration.os.replace", denied)
    with pytest.raises(SettingsIOError):
        store.save(replace(load_defaults(), theme=Theme.DARK), revision)
    assert path.read_bytes() == original
    assert list(tmp_path.glob("*.tmp")) == []


def test_unknown_fields_and_schema_do_not_replace_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 99}), encoding="utf-8")
    snapshot = JsonSettingsStore(path, load_defaults()).load()
    assert snapshot.settings == load_defaults()
    assert not snapshot.writable


def test_read_permission_failure_returns_explicit_read_only_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = JsonSettingsStore(tmp_path / "settings.json", load_defaults())

    def denied() -> NoReturn:
        raise PermissionError("simulated read denial")

    monkeypatch.setattr(store, "_read", denied)
    snapshot = store.load()
    assert not snapshot.writable
    assert "Cannot read settings" in snapshot.warning


def test_fsync_failure_does_not_publish_partial_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.json"
    store = JsonSettingsStore(path, load_defaults())

    def denied(*args: object) -> NoReturn:
        raise OSError("simulated disk error")

    monkeypatch.setattr("airboard.infrastructure.configuration.os.fsync", denied)
    with pytest.raises(SettingsIOError):
        store.save(load_defaults(), None)
    assert not path.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_change_during_save_is_preserved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "settings.json"
    store = JsonSettingsStore(path, load_defaults())

    def external_write(*args: object) -> None:
        path.write_text("external-edit", encoding="utf-8")

    monkeypatch.setattr("airboard.infrastructure.configuration.os.fsync", external_write)
    with pytest.raises(SettingsConflictError):
        store.save(load_defaults(), None)
    assert path.read_text(encoding="utf-8") == "external-edit"
    assert list(tmp_path.glob("*.tmp")) == []
