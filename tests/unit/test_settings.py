"""Validate configuration at the domain boundary, without Qt or hardware."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from typing import Any

import pytest

from airboard.domain.canvas_gestures import CanvasMode, GestureBindings
from airboard.domain.settings import (
    AppSettings,
    CameraSettings,
    LogSettings,
    SettingsValidationError,
    Theme,
    settings_from_mapping,
)


def valid_mapping() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "theme": "light",
        "camera": {"device_id": 0, "width": 640, "height": 480, "fps": 30, "mirror": True},
        "logging": {"level": "INFO", "max_bytes": 1048576, "backup_count": 3},
    }


def test_settings_are_immutable_and_nested_values_validated() -> None:
    settings = settings_from_mapping(valid_mapping())
    assert settings.theme is Theme.LIGHT
    assert settings.camera.width == 640
    with pytest.raises(FrozenInstanceError):
        settings.theme = Theme.DARK
    with pytest.raises(SettingsValidationError):
        replace(settings.camera, fps=True)


@pytest.mark.parametrize("value", [None, [], 1, {}, {**valid_mapping(), "unknown": 1}])
def test_rejects_missing_unknown_and_nonobject_root(value: object) -> None:
    with pytest.raises(SettingsValidationError):
        settings_from_mapping(value)


@pytest.mark.parametrize("version", [0, 2, True, 1.0, "1"])
def test_rejects_unsupported_or_coerced_versions(version: object) -> None:
    with pytest.raises(SettingsValidationError):
        settings_from_mapping({**valid_mapping(), "schema_version": version})


@pytest.mark.parametrize("theme", ["system", "", 1, None, []])
def test_rejects_invalid_theme(theme: object) -> None:
    with pytest.raises(SettingsValidationError):
        settings_from_mapping({**valid_mapping(), "theme": theme})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("device_id", -1),
        ("width", 0),
        ("height", 9000),
        ("fps", 121),
        ("fps", float("nan")),
        ("mirror", 1),
        ("width", "640"),
    ],
)
def test_rejects_invalid_camera_fields(key: str, value: object) -> None:
    mapping = valid_mapping()
    mapping["camera"][key] = value
    with pytest.raises(SettingsValidationError):
        settings_from_mapping(mapping)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("level", "TRACE"),
        ("level", []),
        ("max_bytes", 0),
        ("max_bytes", 20_000_000),
        ("backup_count", 0),
        ("backup_count", 6),
    ],
)
def test_rejects_invalid_log_settings(key: str, value: object) -> None:
    mapping = valid_mapping()
    mapping["logging"][key] = value
    with pytest.raises(SettingsValidationError):
        settings_from_mapping(mapping)


def test_direct_construction_enforces_domain_types() -> None:
    with pytest.raises(SettingsValidationError):
        AppSettings(1, "dark", CameraSettings(0, 640, 480, 30, True), LogSettings("INFO", 1024, 1))
    with pytest.raises(SettingsValidationError):
        AppSettings(1, Theme.LIGHT, None, LogSettings("INFO", 1024, 1))


def test_legacy_defaults_and_reversed_pinch_bindings() -> None:
    assert settings_from_mapping(valid_mapping()).gestures == GestureBindings()
    values = {"single": "erase", "double": "draw", "two_hand_navigation": True}
    settings = settings_from_mapping({**valid_mapping(), "gestures": values})
    assert settings.gestures == GestureBindings(CanvasMode.ERASE, CanvasMode.DRAW, True)
    with pytest.raises(SettingsValidationError, match="distinct"):
        settings_from_mapping({**valid_mapping(), "gestures": {**values, "double": "erase"}})
    with pytest.raises(SettingsValidationError, match="types"):
        settings_from_mapping({**valid_mapping(), "gestures": {**values, "two_hand_navigation": 1}})
