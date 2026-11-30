"""Project-local storage paths with containment checks for linked directories."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

_MODEL = Path("assets/models/hand_landmarker.task")


@dataclass(frozen=True, slots=True)
class WorkspacePaths:
    """Runtime writes stay below the selected data directory."""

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


def launch_paths(workspace: Path | None) -> WorkspacePaths:
    """Keep developer data local and use per-user storage for the Windows bundle."""
    if workspace is not None:
        return WorkspacePaths.from_root(workspace)
    if not getattr(sys, "frozen", False):
        return WorkspacePaths.from_root(Path.cwd())
    local_appdata = Path(os.environ.get("LOCALAPPDATA", ""))
    if not local_appdata.is_absolute():
        raise ValueError("Windows Local AppData is unavailable.")
    parent = local_appdata.resolve(strict=True)
    root = (parent / "AirBoard").resolve()
    if not root.is_relative_to(parent):
        raise ValueError("AirBoard data must remain inside Windows Local AppData.")
    root.mkdir(exist_ok=True)
    return WorkspacePaths.from_root(root)


def model_location(workspace: Path) -> Path:
    """Resolve the model from read-only bundle assets or the source workspace."""
    root = workspace
    if getattr(sys, "frozen", False):
        bundle = getattr(sys, "_MEIPASS", None)
        if not isinstance(bundle, str) or not Path(bundle).is_absolute():
            raise ValueError("The packaged resource directory is unavailable.")
        root = Path(bundle).resolve(strict=True)
    model = (root / _MODEL).resolve()
    if not model.is_relative_to(root):
        raise ValueError("The hand model must remain inside the selected resource directory.")
    return model
