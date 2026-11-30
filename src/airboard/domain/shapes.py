"""Vector shape outlines, bounds-safe transforms and conservative recognition."""

from dataclasses import replace
from itertools import pairwise
from math import cos, hypot, pi, sin

from airboard.domain.canvas import CanvasPage, ObjectKind, Stroke
from airboard.domain.geometry import Point, point_segment_distance_squared


def shape_outline(
    kind: ObjectKind, start: Point, end: Point, page: CanvasPage
) -> tuple[Point, ...]:
    """Build a paintable outline, omitting gestures shorter than two document units."""
    dx, dy = end.x - start.x, end.y - start.y
    length = hypot(dx, dy)
    if length < 2 or not page.contains(start) or not page.contains(end):
        return ()
    if kind == ObjectKind.LINE:
        return (start, end)
    if kind == ObjectKind.ARROW:
        size = min(32.0, length * 0.28)
        vx, vy = dx / length, dy / length
        head = tuple(
            Point(
                min(page.width, max(0.0, end.x - vx * size - side * vy * size * 0.48)),
                min(page.height, max(0.0, end.y - vy * size + side * vx * size * 0.48)),
            )
            for side in (-1, 1)
        )
        return (start, end, head[0], end, head[1])
    if abs(dx) < 2 or abs(dy) < 2:
        return ()
    if kind == ObjectKind.RECTANGLE:
        return (start, Point(end.x, start.y), end, Point(start.x, end.y), start)
    if kind == ObjectKind.ELLIPSE:
        left, right = sorted((start.x, end.x))
        top, bottom = sorted((start.y, end.y))
        rx, ry = (right - left) / 2, (bottom - top) / 2
        points = tuple(
            Point(
                min(right, max(left, left + rx + rx * cos(index * pi / 32))),
                min(bottom, max(top, top + ry + ry * sin(index * pi / 32))),
            )
            for index in range(64)
        )
        return (*points, points[0])
    raise ValueError("Select a supported shape.")


def transform_outline(
    stroke: Stroke, anchor: Point, cursor: Point, page: CanvasPage, *, resize: bool
) -> Stroke:
    """Move or scale geometry from its original snapshot while keeping it on the page."""
    left, top, right, bottom = stroke.geometry_bounds
    shift_x, shift_y = cursor.x - anchor.x, cursor.y - anchor.y
    width, height = right - left, bottom - top
    if resize:
        scale_x = (
            min(page.width - left, max(min(2, width), width + shift_x)) / width if width else 1
        )
        scale_y = (
            min(page.height - top, max(min(2, height), height + shift_y)) / height if height else 1
        )
        if scale_x == scale_y == 1:
            return stroke
        points = (
            Point(
                min(page.width, left + (point.x - left) * scale_x),
                min(page.height, top + (point.y - top) * scale_y),
            )
            for point in stroke.points
        )
    else:
        dx = min(page.width - right, max(-left, shift_x))
        dy = min(page.height - bottom, max(-top, shift_y))
        if dx == dy == 0:
            return stroke
        points = (
            Point(min(page.width, max(0, point.x + dx)), min(page.height, max(0, point.y + dy)))
            for point in stroke.points
        )
    return replace(stroke, points=tuple(points))


def suggest_shape(stroke: Stroke, page: CanvasPage) -> Stroke | None:
    """Suggest a line or closed outline only when a freehand stroke fits it clearly."""
    if stroke.kind != ObjectKind.STROKE or len(stroke.points) < 5:
        return None
    start, end = stroke.points[0], stroke.points[-1]
    chord = hypot(start.x - end.x, start.y - end.y)
    travel = sum(hypot(a.x - b.x, a.y - b.y) for a, b in pairwise(stroke.points))
    if (
        chord >= 12
        and chord >= 0.94 * travel
        and all(
            point_segment_distance_squared(point, start, end) <= max(1.5, chord * 0.05) ** 2
            for point in stroke.points
        )
    ):
        return replace(stroke, kind=ObjectKind.LINE, points=(start, end))

    left, top, right, bottom = stroke.geometry_bounds
    width, height = right - left, bottom - top
    if min(width, height) < 12 or chord > min(width, height) * 0.18:
        return None
    # Normalize by each axis so eccentric ellipses and rectangles are comparable.
    normalized = tuple(
        (2 * (point.x - left) / width - 1, 2 * (point.y - top) / height - 1)
        for point in stroke.points
    )
    quadrants = {(x >= 0, y >= 0) for x, y in normalized if abs(x) > 0.25 and abs(y) > 0.25}
    if len(quadrants) < 4:
        return None
    ellipse_error = sum(abs(hypot(x, y) - 1) for x, y in normalized) / len(normalized)
    rectangle_error = sum(1 - max(abs(x), abs(y)) for x, y in normalized) / len(normalized)
    if min(ellipse_error, rectangle_error) > 0.14 or abs(ellipse_error - rectangle_error) < 0.055:
        return None
    kind = ObjectKind.ELLIPSE if ellipse_error < rectangle_error else ObjectKind.RECTANGLE
    outline = shape_outline(kind, Point(left, top), Point(right, bottom), page)
    perimeter = sum(hypot(a.x - b.x, a.y - b.y) for a, b in pairwise(outline))
    if not 0.75 * perimeter <= travel <= 1.35 * perimeter:
        return None
    return replace(stroke, kind=kind, points=outline)
