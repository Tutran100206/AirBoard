"""Cursor-anchored viewport transforms with finite, bounded zoom."""

from dataclasses import dataclass

from airboard.domain.geometry import Point, finite

_ORIGIN = Point(0, 0)


@dataclass(frozen=True, slots=True)
class ViewTransform:
    """Scale about a viewport origin, then translate in viewport pixels."""

    zoom: float = 1.0
    offset: Point = _ORIGIN

    def __post_init__(self) -> None:
        if not finite(self.zoom) or not 0.1 <= self.zoom <= 8:
            raise ValueError("Viewport scale must be between 0.1x and 8x.")

    def zoom_at(self, anchor: Point, multiplier: float) -> "ViewTransform":
        """Change scale while preserving the point below the cursor."""
        if not finite(multiplier) or multiplier <= 0:
            raise ValueError("Zoom multiplier must be finite and positive.")
        zoom = min(8.0, max(0.1, self.zoom * multiplier))
        ratio = zoom / self.zoom
        return ViewTransform(
            zoom,
            Point(
                anchor.x - (anchor.x - self.offset.x) * ratio,
                anchor.y - (anchor.y - self.offset.y) * ratio,
            ),
        )

    def pan(self, delta: Point) -> "ViewTransform":
        """Translate the viewport by a pixel delta."""
        return ViewTransform(self.zoom, Point(self.offset.x + delta.x, self.offset.y + delta.y))
