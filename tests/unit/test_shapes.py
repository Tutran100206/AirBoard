"""Editable vector geometry and bounded shape acceptance."""

from uuid import uuid4

import pytest

from airboard.domain.canvas import CanvasDocument, InkStyle, ObjectKind, Stroke
from airboard.domain.geometry import Point
from airboard.domain.shapes import shape_outline, suggest_shape, transform_outline


@pytest.mark.parametrize("kind", tuple(ObjectKind)[1:])
def test_outline_within_page_and_transform_clamps(kind):
    page = CanvasDocument.blank(100, 100).page
    start, end = Point(10, 20), Point(90, 80)
    points = shape_outline(kind, start, end, page)
    assert len(points) >= 2
    assert all(page.contains(point) for point in points)
    assert not shape_outline(kind, start, start, page)
    shape = Stroke(uuid4(), InkStyle((0, 0, 0, 255), 3), points, kind)
    assert shape.contains_ink(points[0], 1)
    moved = transform_outline(shape, start, Point(0, 100), page, resize=False)
    assert moved.geometry_bounds[0] == 0
    assert moved.geometry_bounds[3] == 100
    resized = transform_outline(shape, start, Point(100, 100), page, resize=True)
    assert resized.geometry_bounds[2] == 100
    assert resized.geometry_bounds[3] == 100
    assert shape.id == resized.id and shape.style == resized.style


def test_closed_suggestions_and_ambiguous_ink():
    page = CanvasDocument.blank(100, 100).page
    style = InkStyle((0, 0, 0, 255), 3)
    for kind in (ObjectKind.RECTANGLE, ObjectKind.ELLIPSE):
        outline = shape_outline(kind, Point(10, 10), Point(90, 80), page)
        freehand = Stroke(uuid4(), style, outline)
        suggestion = suggest_shape(freehand, page)
        assert suggestion is not None and suggestion.kind == kind
    figure_eight = (
        Point(50, 50),
        Point(70, 25),
        Point(90, 50),
        Point(70, 75),
        Point(50, 50),
        Point(30, 25),
        Point(10, 50),
        Point(30, 75),
        Point(50, 50),
    )
    assert suggest_shape(Stroke(uuid4(), style, figure_eight), page) is None
