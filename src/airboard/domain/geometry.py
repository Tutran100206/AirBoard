"""Finite points and distance operations shared by vision and drawing."""

from dataclasses import dataclass
from math import isfinite


def finite(value: float) -> bool:
    """Reject booleans, nonnumeric and nonfinite boundary values."""
    if type(value) not in (int, float):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True, slots=True)
class Point:
    """A finite position, with coordinate space specified by its owner."""

    x: float
    y: float

    def __post_init__(self) -> None:
        if not finite(self.x) or not finite(self.y):
            raise ValueError("Point coordinates must be finite numbers.")


def point_segment_distance_squared(point: Point, start: Point, end: Point) -> float:
    """Squared distance to a closed segment, including a zero-length segment."""
    dx, dy = end.x - start.x, end.y - start.y
    px, py = point.x - start.x, point.y - start.y
    length_squared = dx * dx + dy * dy
    fraction = min(1.0, max(0.0, (px * dx + py * dy) / length_squared)) if length_squared else 0.0
    x, y = px - fraction * dx, py - fraction * dy
    return x * x + y * y


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def segment_distance_squared(a: Point, b: Point, c: Point, d: Point) -> float:
    """Squared distance between closed planar segments in bounded canvas coordinates."""
    ab_c, ab_d = _orientation(a, b, c), _orientation(a, b, d)
    cd_a, cd_b = _orientation(c, d, a), _orientation(c, d, b)
    if ab_c * ab_d < 0 and cd_a * cd_b < 0:
        return 0.0  # Proper crossing. Endpoint touches and overlaps are covered below.
    return min(
        point_segment_distance_squared(a, c, d),
        point_segment_distance_squared(b, c, d),
        point_segment_distance_squared(c, a, b),
        point_segment_distance_squared(d, a, b),
    )
