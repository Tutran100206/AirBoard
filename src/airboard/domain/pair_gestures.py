"""Debounced, identity-checked two-hand viewport control."""

from dataclasses import dataclass
from enum import StrEnum
from math import hypot

from airboard.domain.geometry import Point, finite
from airboard.domain.gestures import ThumbIndexClassifier
from airboard.domain.mapping import CoordinateMapper
from airboard.domain.vision import Hand, Pose, VisionSettings


class PairState(StrEnum):
    """A pair must open, arm, then pinch before it can move the viewport."""

    WAITING = "waiting"
    READY = "ready"
    PINCHING = "pinching"
    ACTIVE = "active"


@dataclass(frozen=True, slots=True)
class PairView:
    """Only an active pair can supply a usable normalized center and span."""

    state: PairState
    center: Point | None = None
    span: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.state, PairState) or not finite(self.span):
            raise ValueError("Invalid pair state or span.")
        if self.state == PairState.ACTIVE:
            center = self.center
            if (
                center is None
                or not 0 <= center.x <= 1
                or not 0 <= center.y <= 1
                or not 0 < self.span <= 2
            ):
                raise ValueError("Active hand pair needs a normalized center and span.")
        elif self.center is not None or self.span != 0:
            raise ValueError("Inactive hand pair cannot move the viewport.")


class PairGestures:
    """Track distinct wrists and require debounced neutral and contact."""

    def __init__(self, settings: VisionSettings, mirror: bool) -> None:
        self._settings = settings
        self._classifier = ThumbIndexClassifier(settings)
        self._mapper = CoordinateMapper(settings, mirror)
        self.reset()

    def reset(self) -> None:
        """End the transform and discard both identities and all dwell history."""
        self._wrists: tuple[Point, Point] | None = None
        self._state = PairState.WAITING
        self._count = self._since = 0

    def _invalid(self) -> PairView:
        self.reset()
        return PairView(PairState.WAITING)

    def _dwell(self, stamp: int, threshold_ms: int) -> bool:
        if self._count == 0:
            self._since = stamp
        self._count += 1
        return (
            self._count >= self._settings.entry_samples
            and stamp - self._since >= threshold_ms * 1_000_000
        )

    def step(self, hands: tuple[Hand, ...], width: int, height: int, stamp: int) -> PairView | None:
        """Return no ownership on loss, and require a fresh neutral pair on return."""
        if len(hands) < 2:
            self.reset()
            return None
        if (
            len(hands) != 2
            or hands[0].handedness == hands[1].handedness
            or any(hand.score < self._settings.handedness_score for hand in hands)
        ):
            return self._invalid()
        left, right = sorted(hands, key=lambda hand: hand.handedness)
        fit = max(width, height)
        a, b = (
            Point(hand.landmarks[0].x * width / fit, hand.landmarks[0].y * height / fit)
            for hand in (left, right)
        )

        def distance(u: Point, v: Point) -> float:
            return hypot(u.x - v.x, u.y - v.y)

        if distance(a, b) <= 2 * self._settings.identity_margin:
            return self._invalid()
        if self._wrists is not None:
            old_a, old_b = self._wrists
            da, db = distance(a, old_a), distance(b, old_b)
            if max(
                da, db
            ) > self._settings.wrist_jump or da + db + self._settings.identity_margin >= distance(
                a, old_b
            ) + distance(b, old_a):
                return self._invalid()
        self._wrists = (a, b)
        first, second = (
            self._mapper.normalize(Point(hand.landmarks[8].x, hand.landmarks[8].y))
            for hand in (left, right)
        )
        if first is None or second is None:
            return self._invalid()
        span = distance(first, second)
        if span < 0.1:
            return self._invalid()
        candidates = tuple(self._classifier.classify(hand, width, height) for hand in (left, right))
        neutral = all(
            item.pose == Pose.INDEX and item.pinch_ratio >= self._settings.pinch_leave
            for item in candidates
        )
        if self._state == PairState.WAITING:
            if neutral and self._dwell(stamp, self._settings.neutral_ms):
                self._state, self._count = PairState.READY, 0
            elif not neutral:
                self._count = 0
            return PairView(self._state)
        if self._state == PairState.ACTIVE:
            if not all(
                item.pose == Pose.PINCH and item.pinch_ratio < self._settings.pinch_leave
                for item in candidates
            ):
                return self._invalid()
        elif all(
            item.pose == Pose.PINCH and item.pinch_ratio <= self._settings.pinch_enter
            for item in candidates
        ):
            self._state = PairState.PINCHING
            if self._dwell(stamp, self._settings.pinch_ms):
                self._state = PairState.ACTIVE
        elif self._state == PairState.PINCHING:
            return self._invalid()
        if self._state != PairState.ACTIVE:
            if self._state == PairState.READY and not neutral:
                return PairView(PairState.PINCHING)
            return PairView(self._state)
        return PairView(
            PairState.ACTIVE, Point((first.x + second.x) / 2, (first.y + second.y) / 2), span
        )
