"""Use cases commit state only after successful persistence."""

from __future__ import annotations

from dataclasses import replace

import pytest

from airboard.application.settings import (
    SettingsConflictError,
    SettingsError,
    SettingsIOError,
    SettingsSession,
    SettingsSnapshot,
)
from airboard.domain.settings import AppSettings, Theme
from airboard.infrastructure.configuration import load_defaults


class MemoryStore:
    def __init__(self, *, writable: bool = True, error: SettingsError | None = None) -> None:
        self.snapshot = SettingsSnapshot(load_defaults(), "initial", writable, "warning")
        self.error = error
        self.saved = []

    def load(self) -> SettingsSnapshot:
        return self.snapshot

    def save(self, settings: AppSettings, expected_revision: str | None) -> str:
        if self.error:
            raise self.error
        self.saved.append((settings, expected_revision))
        self.snapshot = SettingsSnapshot(settings, "next")
        return "next"


def test_success_updates_snapshot_and_revision() -> None:
    store = MemoryStore()
    session = SettingsSession(store)
    session.change_theme(Theme.DARK)
    session.change_theme(Theme.LIGHT)
    assert [call[1] for call in store.saved] == ["initial", "next"]
    assert session.settings == replace(load_defaults(), theme=Theme.LIGHT)
    assert session.warning is None


def test_read_only_session_does_not_call_storage() -> None:
    store = MemoryStore(writable=False)
    session = SettingsSession(store)
    with pytest.raises(SettingsConflictError):
        session.change_theme(Theme.DARK)
    assert not store.saved
    assert session.warning == "warning"


def test_storage_failure_preserves_current_settings() -> None:
    store = MemoryStore(error=SettingsIOError("denied"))
    session = SettingsSession(store)
    with pytest.raises(SettingsIOError):
        session.change_theme(Theme.DARK)
    assert session.settings == load_defaults()
