"""Settings use cases, independent from filesystem details and Qt."""

from dataclasses import dataclass, replace
from typing import Protocol

from airboard.domain.canvas_gestures import GestureBindings
from airboard.domain.settings import AppSettings, Theme


class SettingsError(Exception):
    """Recoverable settings operation failure suitable for user feedback."""


class SettingsConflictError(SettingsError):
    """Saving would replace unreadable or externally modified user data."""


class SettingsIOError(SettingsError):
    """Filesystem access or atomic replacement failed."""


@dataclass(frozen=True, slots=True)
class SettingsSnapshot:
    """Loaded values plus revision and explicit fallback/read-only status."""

    settings: AppSettings
    revision: str | None
    writable: bool = True
    warning: str | None = None


class SettingsStore(Protocol):
    """Persistence boundary with optimistic revision checks."""

    def load(self) -> SettingsSnapshot:
        """Load settings or return a clearly identified safe fallback."""
        ...

    def save(self, settings: AppSettings, expected_revision: str | None) -> str:
        """Persist validated values, preserving existing data on failure."""
        ...


class SettingsSession:
    """Apply user changes only after persistence succeeds."""

    def __init__(self, store: SettingsStore) -> None:
        self._store = store
        self._snapshot = store.load()

    @property
    def settings(self) -> AppSettings:
        return self._snapshot.settings

    @property
    def warning(self) -> str | None:
        return self._snapshot.warning

    @property
    def writable(self) -> bool:
        return self._snapshot.writable

    def change_theme(self, theme: Theme) -> None:
        """Save a theme change; preserve current state on conflict or IO failure."""
        self.change_preferences(theme, self.settings.gestures)

    def change_preferences(self, theme: Theme, gestures: GestureBindings) -> None:
        """Persist appearance and gesture mappings together before applying them."""
        if not self.writable:
            raise SettingsConflictError(
                "Original settings were preserved. Repair or rename settings.json and restart "
                "before saving changes."
            )
        candidate = replace(self.settings, theme=theme, gestures=gestures)
        revision = self._store.save(candidate, self._snapshot.revision)
        self._snapshot = SettingsSnapshot(candidate, revision)
