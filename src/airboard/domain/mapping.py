"""Camera calibration and timestamp-aware One Euro filtering, using only stdlib."""

from __future__ import annotations

from math import hypot, pi

from airboard.domain.vision import Point, VisionSettings, finite

_MOTION_NOISE_SPEED = 0.025
_FAST_STEP = 0.035


class CoordinateMapper:
    """Crop raw camera ROI, mirror once, then map through an aspect-fitted viewport."""

    def __init__(self, settings: VisionSettings, mirror: bool) -> None:
        self._roi = settings.roi
        self._mirror = mirror

    def normalize(self, point: Point) -> Point | None:
        """Return None outside the active region; never clamp an active stroke."""
        left, top, right, bottom = self._roi
        if not left <= point.x <= right or not top <= point.y <= bottom:
            return None
        x = (point.x - left) / (right - left)
        return Point(1 - x if self._mirror else x, (point.y - top) / (bottom - top))

    @staticmethod
    def document(
        point: Point,
        viewport: tuple[float, float],
        canvas: tuple[float, float],
        zoom: float = 1.0,
        pan: Point | None = None,
    ) -> Point:
        """Map normalized content coordinates through aspect fit and inverse pan/zoom."""
        pan = pan or Point(0, 0)
        if not all(finite(v) and v > 0 for v in (*viewport, *canvas, zoom)):
            raise ValueError("Viewport, canvas and zoom must be positive and finite.")
        fit = min(viewport[0] / canvas[0], viewport[1] / canvas[1])
        return Point(
            (point.x * canvas[0] - pan.x / fit) / zoom, (point.y * canvas[1] - pan.y / fit) / zoom
        )


class OneEuroFilter:
    """Adaptive low-pass filter; resets on loss, nonpositive dt or long gaps."""

    def __init__(self, settings: VisionSettings) -> None:
        self._settings = settings
        self.reset()

    def reset(self) -> None:
        """Discard all history so unrelated interactions cannot interpolate."""
        self._time: int | None = None
        self._older: tuple[int, Point] | None = None
        self._raw = Point(0, 0)
        self._filtered = Point(0, 0)
        self._derivative = Point(0, 0)

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        return 1 / (1 + 1 / (2 * pi * cutoff * dt))

    def update(self, point: Point, timestamp_ns: int) -> Point:
        """Filter a real observation, never synthesize missing observations."""
        previous = self._time
        dt = (timestamp_ns - previous) / 1e9 if previous is not None else 0
        if previous is None or not 0 < dt <= self._settings.stale_ms / 1000:
            self._filtered = point
            self._derivative = Point(0, 0)
            self._older = None
        else:
            # Two intervals suppress frame-to-frame reversals from stationary landmark noise.
            origin_ns, origin = self._older or (previous, self._raw)
            span = (timestamp_ns - origin_ns) / 1e9
            da = self._alpha(self._settings.derivative_cutoff, dt)
            vx = da * (point.x - origin.x) / span + (1 - da) * self._derivative.x
            vy = da * (point.y - origin.y) / span + (1 - da) * self._derivative.y
            speed = hypot(vx, vy)
            travel = hypot(point.x - self._raw.x, point.y - self._raw.y)
            if travel >= _FAST_STEP:
                # A large real step can reverse the two-interval velocity at a sharp turn.
                speed = max(speed, 0.75 * travel / dt)
            speed = max(0.0, speed - _MOTION_NOISE_SPEED)
            alpha = self._alpha(self._settings.min_cutoff + self._settings.beta * speed, dt)
            self._derivative = Point(vx, vy)
            self._filtered = Point(
                alpha * point.x + (1 - alpha) * self._filtered.x,
                alpha * point.y + (1 - alpha) * self._filtered.y,
            )
            self._older = (previous, self._raw)
        self._time, self._raw = timestamp_ns, point
        return self._filtered
