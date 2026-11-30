"""Storage path resolution rejects missing roots and escaping linked folders."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

from airboard.infrastructure.paths import WorkspacePaths, launch_paths, model_location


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


def test_frozen_launch_uses_per_user_data_and_a_separate_bundled_model(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    user_data = tmp_path / "user-data"
    bundle.mkdir()
    user_data.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(user_data))
    paths = launch_paths(None)
    assert paths.root == user_data / "AirBoard" and paths.root.is_dir()
    assert model_location(paths.root) == bundle / "assets" / "models" / "hand_landmarker.task"
    assert launch_paths(tmp_path).root == tmp_path


def test_source_launch_uses_current_workspace_and_local_model(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert launch_paths(None).root == tmp_path
    assert model_location(tmp_path) == tmp_path / "assets" / "models" / "hand_landmarker.task"


def test_frozen_launch_rejects_relative_user_storage(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", "relative")
    with pytest.raises(ValueError, match="Local AppData"):
        launch_paths(None)
    assert not list(tmp_path.iterdir())
