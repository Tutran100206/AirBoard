"""Immutable SDK-independent vision contracts and validated tuning parameters."""

from __future__ import annotations

from dataclasses import dataclass, fields
from enum import StrEnum

from airboard.domain.geometry import Point as Point
from airboard.domain.geometry import finite as finite


@dataclass(frozen=True, slots=True)
class Landmark:
    """A bounded 3D point in image coordinates or metric hand coordinates."""

    x: float
    y: float
    z: float

    def __post_init__(self) -> None:
        if not all(finite(v) and abs(v) <= 10 for v in (self.x, self.y, self.z)):
            raise ValueError("Landmark coordinates must be finite and bounded.")


@dataclass(frozen=True, slots=True)
class Hand:
    """Image landmarks, optional metric landmarks, and handedness confidence."""

    landmarks: tuple[Landmark, ...]
    handedness: str
    score: float
    world_landmarks: tuple[Landmark, ...] | None = None

    def __post_init__(self) -> None:
        self._validate_landmarks(self.landmarks)
        if self.world_landmarks is not None:
            self._validate_landmarks(self.world_landmarks)
        if (
            self.handedness not in ("Left", "Right")
            or not finite(self.score)
            or not 0 <= self.score <= 1
        ):
            raise ValueError("Invalid handedness metadata.")

    @staticmethod
    def _validate_landmarks(points: tuple[Landmark, ...]) -> None:
        if not isinstance(points, tuple) or len(points) != 21:
            raise ValueError("A hand requires an immutable set of 21 landmarks.")
        if not all(isinstance(p, Landmark) for p in points):
            raise ValueError("Invalid landmark type.")


class Pose(StrEnum):
    """Geometry candidates; temporal acceptance belongs to the FSM."""

    UNKNOWN = "unknown"
    INDEX = "index"
    PINCH = "pinch"
    TWO = "two"
    PALM = "palm"
    FIST = "fist"


@dataclass(frozen=True, slots=True)
class Candidate:
    """Classified geometry with a palm-normalized pinch measurement."""

    pose: Pose
    pinch_ratio: float


@dataclass(frozen=True, slots=True)
class VisionSettings:
    """Initial configurable thresholds; physical webcam calibration remains required."""

    roi: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    preferred_hand: str = "auto"
    handedness_score: float = 0.7
    wrist_jump: float = 0.2
    identity_margin: float = 0.04
    detection_confidence: float = 0.6
    presence_confidence: float = 0.6
    tracking_confidence: float = 0.6
    pinch_enter: float = 0.25
    pinch_leave: float = 0.40
    extended_angle: float = 150.0
    folded_angle: float = 100.0
    entry_samples: int = 3
    pinch_ms: int = 60
    pinch_release_ms: int = 60
    double_pinch_ms: int = 450
    palm_ms: int = 180
    fist_ms: int = 100
    neutral_ms: int = 120
    hand_recovery_ms: int = 1_000
    transition_ms: int = 200
    cooldown_ms: int = 300
    stale_ms: int = 150
    min_cutoff: float = 2.0
    beta: float = 60.0
    derivative_cutoff: float = 5.0

    def __post_init__(self) -> None:
        if not isinstance(self.roi, tuple) or len(self.roi) != 4:
            raise ValueError("ROI must be an immutable four-coordinate rectangle.")
        if not all(finite(v) and 0 <= v <= 1 for v in self.roi):
            raise ValueError("ROI must lie within normalized camera space.")
        left, top, right, bottom = self.roi
        if right - left < 0.1 or bottom - top < 0.1:
            raise ValueError("ROI width and height must be at least 0.1.")
        if self.preferred_hand not in ("auto", "Left", "Right"):
            raise ValueError("Unsupported preferred hand.")
        for field in fields(self):
            if field.name in ("roi", "preferred_hand"):
                continue
            value = getattr(self, field.name)
            if not finite(value):
                raise ValueError(f"{field.name} must be finite.")
            if field.name.endswith("_ms") and (type(value) is not int or not 1 <= value <= 5000):
                raise ValueError(f"{field.name} must be an integer in [1, 5000].")
        if type(self.entry_samples) is not int or not 3 <= self.entry_samples <= 30:
            raise ValueError("entry_samples must be an integer in [3, 30].")
        if not 0 < self.pinch_enter < self.pinch_leave <= 1:
            raise ValueError("Pinch thresholds must provide positive hysteresis.")
        if not 0 < self.folded_angle < self.extended_angle < 180:
            raise ValueError("Finger angles must provide a rejection band.")
        for value in (
            self.handedness_score,
            self.detection_confidence,
            self.presence_confidence,
            self.tracking_confidence,
            self.wrist_jump,
            self.identity_margin,
        ):
            if not 0 < value <= 1:
                raise ValueError("Confidence and continuity thresholds must be in (0, 1].")
        if (
            not 0 < self.min_cutoff <= 100
            or not 0 < self.derivative_cutoff <= 100
            or not 0 <= self.beta <= 100
        ):
            raise ValueError("Invalid smoothing parameters.")
