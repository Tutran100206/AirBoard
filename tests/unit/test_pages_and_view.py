"""Phase 6 document layout commands and viewport invariants."""

import pytest

from airboard.application.drawing import DrawingSession
from airboard.domain.canvas import CanvasDocument, DrawingLimitError, InkStyle
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.domain.view import ViewTransform


def test_layout_commands_and_cross_page_undo():
    session = DrawingSession(CommandManager(CanvasDocument.blank()))
    first = session.document.page.id
    with pytest.raises(DrawingLimitError, match="at least one"):
        session.delete_page()
    session.add_page()
    second = session.document.page.id
    assert first != second
    session.rename_page("Second")
    epoch = session.begin_pen(Point(25, 50), InkStyle((1, 2, 3, 255), 2))
    assert session.finish(epoch)
    drawn = session.document
    session.select_page(first)
    assert session.undo()
    assert session.document.page.id == second and not session.document.page.strokes
    session.select_page(first)
    assert session.redo() and session.document == drawn
    assert session.move_page(-1)
    assert tuple(page.id for page in session.document.pages) == (second, first)
    session.delete_page()
    assert session.document.page.id == first
    assert session.undo() and session.document.pages[0] == drawn.page
    assert session.undo() and session.document == drawn


def test_view_anchor_survives_scale_and_clamp():
    view = ViewTransform().pan(Point(20, 10))
    anchor = Point(110, 60)
    zoomed = view.zoom_at(anchor, 200)
    assert zoomed.zoom == 8
    assert zoomed.offset == Point(-610, -340)
    assert zoomed.zoom_at(anchor, 0.00001).zoom == 0.1
    with pytest.raises(ValueError):
        view.zoom_at(anchor, float("inf"))
