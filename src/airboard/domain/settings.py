"""Strict immutable configuration values, independent of IO and UI libraries."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import cast

from airboard.domain.canvas_gestures import DEFAULT_GESTURE_BINDINGS, CanvasMode, GestureBindings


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
    gestures: GestureBindings = DEFAULT_GESTURE_BINDINGS

    def __post_init__(self) -> None:
        _integer(self.schema_version, "schema_version", 1, 1)
        if not isinstance(self.theme, Theme):
            raise SettingsValidationError("theme must be a supported Theme.")
        if not isinstance(self.camera, CameraSettings) or not isinstance(self.logging, LogSettings):
            raise SettingsValidationError("camera and logging must be validated settings.")
        if not isinstance(self.gestures, GestureBindings):
            raise SettingsValidationError("gestures must be validated settings.")


def _gestures(value: object) -> GestureBindings:
    fields = _object(value, "gestures", {"single", "double", "two_hand_navigation"})
    single, double, navigation = fields["single"], fields["double"], fields["two_hand_navigation"]
    if not isinstance(single, str) or not isinstance(double, str) or type(navigation) is not bool:
        raise SettingsValidationError("Invalid gesture binding types.")
    try:
        return GestureBindings(CanvasMode(single), CanvasMode(double), navigation)
    except ValueError as error:
        raise SettingsValidationError(
            "Assign distinct draw and erase actions to pinches."
        ) from error


def settings_from_mapping(value: object) -> AppSettings:
    """Decode a complete schema, rejecting coercion, unknown and missing fields."""
    keys = {"schema_version", "theme", "camera", "logging"}
    if isinstance(value, dict) and "gestures" in value:
        keys.add("gestures")
    root = _object(value, "settings", keys)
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
        gestures=_gestures(root["gestures"]) if "gestures" in root else DEFAULT_GESTURE_BINDINGS,
    )
