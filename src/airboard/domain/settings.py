"""Strict immutable configuration values, independent of IO and UI libraries."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import cast


class SettingsValidationError(ValueError):
    """Configuration does not satisfy the supported schema or value constraints."""


class Theme(StrEnum):
    """Supported application surface themes; independent from document ink."""

    LIGHT = "light"
    DARK = "dark"


def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise SettingsValidationError(f"{name} must be an integer in [{minimum}, {maximum}].")
    return value


def _object(value: object, name: str, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != keys:
        raise SettingsValidationError(f"{name} must contain exactly the supported fields.")
    return cast(dict[str, object], value)


@dataclass(frozen=True, slots=True)
class CameraSettings:
    """Requested capture configuration; no device is opened by constructing it."""

    device_id: int
    width: int
    height: int
    fps: int
    mirror: bool

    def __post_init__(self) -> None:
        _integer(self.device_id, "camera.device_id", 0, 32)
        _integer(self.width, "camera.width", 160, 7680)
        _integer(self.height, "camera.height", 120, 4320)
        _integer(self.fps, "camera.fps", 1, 120)
        if type(self.mirror) is not bool:
            raise SettingsValidationError("camera.mirror must be a boolean.")


@dataclass(frozen=True, slots=True)
class LogSettings:
    """Bounded diagnostic logging policy."""

    level: str
    max_bytes: int
    backup_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.level, str) or self.level not in {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
        }:
            raise SettingsValidationError("logging.level is unsupported.")
        _integer(self.max_bytes, "logging.max_bytes", 1024, 10 * 1024 * 1024)
        _integer(self.backup_count, "logging.backup_count", 1, 5)


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Schema-versioned configuration snapshot passed across layer boundaries."""

    schema_version: int
    theme: Theme
    camera: CameraSettings
    logging: LogSettings

    def __post_init__(self) -> None:
        _integer(self.schema_version, "schema_version", 1, 1)
        if not isinstance(self.theme, Theme):
            raise SettingsValidationError("theme must be a supported Theme.")
        if not isinstance(self.camera, CameraSettings) or not isinstance(self.logging, LogSettings):
            raise SettingsValidationError("camera and logging must be validated settings.")


def settings_from_mapping(value: object) -> AppSettings:
    """Decode a complete schema, rejecting coercion, unknown and missing fields."""
    root = _object(value, "settings", {"schema_version", "theme", "camera", "logging"})
    camera = _object(root["camera"], "camera", {"device_id", "width", "height", "fps", "mirror"})
    logging = _object(root["logging"], "logging", {"level", "max_bytes", "backup_count"})
    theme = root["theme"]
    if not isinstance(theme, str) or theme not in {item.value for item in Theme}:
        raise SettingsValidationError("theme is unsupported.")
    mirror = camera["mirror"]
    if type(mirror) is not bool:
        raise SettingsValidationError("camera.mirror must be a boolean.")
    level = logging["level"]
    if not isinstance(level, str):
        raise SettingsValidationError("logging.level must be a string.")
    return AppSettings(
        schema_version=_integer(root["schema_version"], "schema_version", 1, 1),
        theme=Theme(theme),
        camera=CameraSettings(
            _integer(camera["device_id"], "camera.device_id", 0, 32),
            _integer(camera["width"], "camera.width", 160, 7680),
            _integer(camera["height"], "camera.height", 120, 4320),
            _integer(camera["fps"], "camera.fps", 1, 120),
            mirror,
        ),
        logging=LogSettings(
            level,
            _integer(logging["max_bytes"], "logging.max_bytes", 1024, 10 * 1024 * 1024),
            _integer(logging["backup_count"], "logging.backup_count", 1, 5),
        ),
    )
