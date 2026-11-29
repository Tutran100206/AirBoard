"""Camera calibration and timestamp-aware One Euro filtering, using only stdlib."""

from __future__ import annotations

from math import pi

from airboard.domain.vision import Point, VisionSettings, finite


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
        self._raw = Point(0, 0)
        self._filtered = Point(0, 0)
        self._derivative = Point(0, 0)

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        return 1 / (1 + 1 / (2 * pi * cutoff * dt))

    def update(self, point: Point, timestamp_ns: int) -> Point:
        """Filter a real observation, never synthesize missing observations."""
        dt = (timestamp_ns - self._time) / 1e9 if self._time is not None else 0
        if not 0 < dt <= self._settings.stale_ms / 1000:
            self._filtered = point
            self._derivative = Point(0, 0)
        else:
            da = self._alpha(self._settings.derivative_cutoff, dt)
            derivatives, values = [], []
            for raw, prior, filtered, derivative in zip(
                (point.x, point.y),
                (self._raw.x, self._raw.y),
                (self._filtered.x, self._filtered.y),
                (self._derivative.x, self._derivative.y),
                strict=True,
            ):
                speed = da * (raw - prior) / dt + (1 - da) * derivative
                alpha = self._alpha(
                    self._settings.min_cutoff + self._settings.beta * abs(speed), dt
                )
                derivatives.append(speed)
                values.append(alpha * raw + (1 - alpha) * filtered)
            self._derivative = Point(*derivatives)
            self._filtered = Point(*values)
        self._time, self._raw = timestamp_ns, point
        return self._filtered
