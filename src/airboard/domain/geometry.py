"""Finite points and distance operations shared by vision and drawing."""

from dataclasses import dataclass
from math import hypot, isfinite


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


def round_corner(
    before: Point, vertex: Point, after: Point, trim_limit: float
) -> tuple[Point, ...]:
    """Approximate a quadratic join inside its three points, preserving reversals."""
    in_x, in_y = vertex.x - before.x, vertex.y - before.y
    out_x, out_y = after.x - vertex.x, after.y - vertex.y
    incoming, outgoing = hypot(in_x, in_y), hypot(out_x, out_y)
    cross = abs(in_x * out_y - in_y * out_x)
    if in_x * out_x + in_y * out_y < 0 or cross <= 0.08 * incoming * outgoing:
        return ()
    trim = min(trim_limit, incoming / 3, outgoing / 3)
    start = Point(vertex.x - in_x * (trim / incoming), vertex.y - in_y * (trim / incoming))
    end = Point(vertex.x + out_x * (trim / outgoing), vertex.y + out_y * (trim / outgoing))
    middle = Point(
        (start.x + 2 * vertex.x + end.x) / 4,
        (start.y + 2 * vertex.y + end.y) / 4,
    )
    return start, middle, end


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
