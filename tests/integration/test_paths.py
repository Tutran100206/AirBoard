"""Storage path resolution rejects missing roots and escaping linked folders."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from airboard.infrastructure.paths import WorkspacePaths


def test_paths_stay_inside_workspace(tmp_path: Path) -> None:
    paths = WorkspacePaths.from_root(tmp_path)
    assert paths.settings == tmp_path / "local-data" / "settings.json"
    assert paths.logs == tmp_path / "logs"


def test_rejects_file_and_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        WorkspacePaths.from_root(tmp_path / "missing")
    file = tmp_path / "file"
    file.touch()
    with pytest.raises(ValueError):
        WorkspacePaths.from_root(file)


def test_rejects_directory_resolving_outside_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.resolve

    def redirected(path: Path, *args: object, **kwargs: Any) -> Path:
        if path.name == "logs":
            return tmp_path.parent / "outside"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", redirected)
    with pytest.raises(ValueError, match="inside"):
        WorkspacePaths.from_root(tmp_path)
