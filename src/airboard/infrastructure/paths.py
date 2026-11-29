"""Project-local storage paths with containment checks for linked directories."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class WorkspacePaths:
    """All development runtime writes stay below the selected workspace."""

    root: Path
    settings: Path
    logs: Path

    @classmethod
    def from_root(cls, root: Path) -> "WorkspacePaths":
        resolved = root.resolve(strict=True)
        if not resolved.is_dir():
            raise ValueError("Workspace must be an existing directory.")
        settings = (resolved / "local-data" / "settings.json").resolve()
        logs = (resolved / "logs").resolve()
        if not settings.is_relative_to(resolved) or not logs.is_relative_to(resolved):
            raise ValueError("Settings and logs must remain inside the workspace.")
        return cls(resolved, settings, logs)
