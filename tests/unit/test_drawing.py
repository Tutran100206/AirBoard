"""DR-01 through DR-03: geometry, gesture boundaries and exact command history."""

from collections.abc import Iterator
from random import Random
from uuid import UUID

import pytest

from airboard.application import drawing as drawing_module
from airboard.application.drawing import ClearRequest, DrawingBusyError, DrawingSession
from airboard.domain.canvas import (
    MAX_PAGE_POINTS,
    MAX_STROKE_POINTS,
    CanvasDocument,
    CanvasPage,
    DrawingLimitError,
    EraserSweep,
    InkStyle,
    Stroke,
)
from airboard.domain.commands import AddStroke, CommandManager, HistoryLimits, RemoveStrokes
from airboard.domain.geometry import Point, segment_distance_squared

DARK = InkStyle((18, 28, 43, 255), 4)
BLUE = InkStyle((49, 120, 230, 160), 8)


def document(*strokes: Stroke) -> CanvasDocument:
    return CanvasDocument(UUID(int=1), CanvasPage(UUID(int=2), 200, 160, strokes=strokes))


def stroke(identifier: int, *points: Point, style: InkStyle = DARK) -> Stroke:
    return Stroke(UUID(int=identifier), style, points)


def session(limits: HistoryLimits | None = None) -> DrawingSession:
    identifiers: Iterator[UUID] = (UUID(int=i) for i in range(10, 100))
    return DrawingSession(CommandManager(document(), limits), lambda: next(identifiers))


def draw(drawing: DrawingSession, point: Point, *more: Point, style: InkStyle = DARK) -> None:
    epoch = drawing.begin_pen(point, style)
    for sample in more:
        assert drawing.update(epoch, sample)
    assert drawing.finish(epoch)


def test_pen_dot_styles_and_one_command_per_stroke() -> None:
    drawing = session()
    empty = drawing.document
    epoch = drawing.begin_pen(Point(12, 16), DARK)
    preview = drawing.preview.ink
    assert preview is not None
    assert (preview.id, preview.style, preview.points) == (UUID(int=10), DARK, (Point(12, 16),))
    assert drawing.document == empty and not drawing.history.dirty
    assert drawing.update(epoch, Point(12, 16))  # repeated sample is coalesced
    assert drawing.finish(epoch) and not drawing.finish(epoch)
    dot = drawing.document
    assert dot.page.strokes == (stroke(10, Point(12, 16)),)
    draw(drawing, Point(10, 30), Point(20, 34), Point(40, 20), style=BLUE)
    complete = drawing.document
    assert complete.page.strokes == (
        dot.page.strokes[0],
        stroke(11, Point(10, 30), Point(20, 34), Point(40, 20), style=BLUE),
    )
    assert drawing.undo() and drawing.document == dot
    assert drawing.undo() and drawing.document == empty
    assert drawing.redo() and drawing.document == dot
    assert drawing.redo() and drawing.document == complete


def test_rounded_pen_uses_the_committed_path_for_eraser_and_respects_sample_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    drawing = DrawingSession(CommandManager(CanvasDocument.blank()))
    start, corner, end = Point(20, 60), Point(80, 60), Point(80, 120)
    epoch = drawing.begin_pen(start, DARK, round_joins=True)
    assert drawing.update(epoch, corner) and drawing.update(epoch, end)
    preview = drawing.preview.ink
    assert preview is not None and preview.points[-1] == end
    assert drawing.finish(epoch)
    eraser = drawing.begin_eraser(preview.points[2], 0.5)
    assert drawing.finish(eraser) and not drawing.document.page.strokes
    assert drawing.undo() and drawing.document.page.strokes[0].points == preview.points

    monkeypatch.setattr(drawing_module, "MAX_STROKE_POINTS", 3)
    epoch = drawing.begin_pen(start, DARK, round_joins=True)
    assert drawing.update(epoch, corner) and drawing.update(epoch, end)
    assert drawing.finish(epoch)
    assert drawing.document.page.strokes[-1].points == (start, corner, end)


def test_rounded_pen_keeps_a_deliberate_reversal() -> None:
    drawing = session()
    start, turn, end = Point(20, 60), Point(80, 60), Point(20, 62)
    epoch = drawing.begin_pen(start, DARK, round_joins=True)
    assert drawing.update(epoch, turn) and drawing.update(epoch, end)
    assert drawing.finish(epoch)
    assert drawing.document.page.strokes[0].points == (start, turn, end)


def test_cancel_and_retired_epoch_never_bridge_two_strokes() -> None:
    drawing = session()
    old = drawing.begin_pen(Point(3, 4), DARK)
    assert drawing.update(old, Point(12, 14))
    assert drawing.finish(old)
    new = drawing.begin_pen(Point(50, 60), BLUE)
    assert not drawing.update(old, Point(30, 40)) and not drawing.finish(old)
    assert drawing.preview.ink.points == (Point(50, 60),)
    assert drawing.cancel(new) and not drawing.cancel(new)
    assert drawing.preview.ink is None
    assert drawing.document.page.strokes == (stroke(10, Point(3, 4), Point(12, 14)),)
    draw(drawing, Point(85, 90))
    assert len(drawing.document.page.strokes) == 2


def test_leaving_page_finishes_last_inside_ink_and_rejects_old_epoch() -> None:
    drawing = session()
    with pytest.raises(ValueError, match="page"):
        drawing.begin_pen(Point(-1, 20), DARK)
    epoch = drawing.begin_pen(Point(180, 20), DARK)
    assert drawing.update(epoch, Point(200, 20))
    assert not drawing.update(epoch, Point(201, 20))
    assert not drawing.update(epoch, Point(150, 20))
    assert drawing.document.page.strokes == (stroke(10, Point(180, 20), Point(200, 20)),)


def test_eraser_sweep_crosses_segments_hits_dots_and_restores_paint_order() -> None:
    drawing = session()
    draw(drawing, Point(25, 20), Point(25, 60))
    draw(drawing, Point(50, 75), Point(55, 90), style=BLUE)
    draw(drawing, Point(75, 42))
    draw(drawing, Point(95, 50), Point(95, 70))
    original = drawing.document
    first, second, third, fourth = original.page.strokes
    epoch = drawing.begin_eraser(Point(12, 40), radius=3)
    assert not drawing.preview.erased_ids
    assert drawing.update(epoch, Point(103, 40))
    assert drawing.preview.erased_ids == frozenset((first.id, third.id))
    assert drawing.document == original
    assert drawing.finish(epoch)
    assert drawing.document.page.strokes == (second, fourth)
    assert drawing.undo() and drawing.document == original
    assert drawing.redo() and drawing.document.page.strokes == (second, fourth)


@pytest.mark.parametrize("offset,hit", [(5, True), (5.001, False), (4.999, True)])
def test_eraser_includes_half_width_and_exact_tangent(offset: float, hit: bool) -> None:
    drawing = session()
    draw(drawing, Point(20, 20), Point(45, 20))
    epoch = drawing.begin_eraser(Point(30, 20 + offset), radius=3)
    assert drawing.finish(epoch) is hit
    assert bool(drawing.document.page.strokes) is not hit


def test_eraser_cancel_and_miss_preserve_redo() -> None:
    drawing = session()
    draw(drawing, Point(10, 10))
    draw(drawing, Point(20, 20))
    assert drawing.undo()
    before = drawing.document
    epoch = drawing.begin_eraser(Point(10, 10), radius=3)
    assert drawing.preview.erased_ids == frozenset((before.page.strokes[0].id,))
    assert drawing.cancel(epoch) and drawing.document == before
    assert not drawing.finish(drawing.begin_eraser(Point(90, 90), radius=3))
    assert drawing.redo() and len(drawing.document.page.strokes) == 2


def test_clear_confirmation_is_single_use_and_bound_to_current_revision() -> None:
    drawing = session()
    assert drawing.request_clear() is None
    draw(drawing, Point(10, 10))
    draw(drawing, Point(20, 20), style=BLUE)
    original = drawing.document
    stale = drawing.request_clear()
    assert stale is not None and stale.stroke_count == 2
    assert drawing.cancel_clear(stale) and not drawing.confirm_clear(stale)
    stale = drawing.request_clear()
    assert stale is not None and drawing.undo() and drawing.redo()
    assert not drawing.confirm_clear(stale) and drawing.document == original
    request = drawing.request_clear()
    assert request is not None and drawing.confirm_clear(request)
    assert not drawing.confirm_clear(request) and not drawing.document.page.strokes
    assert drawing.undo() and drawing.document == original
    assert drawing.redo() and not drawing.document.page.strokes


def test_editing_during_draft_requires_an_explicit_end_or_cancel() -> None:
    drawing = session()
    draw(drawing, Point(10, 10))
    request = drawing.request_clear()
    assert request is not None
    epoch = drawing.begin_pen(Point(20, 20), BLUE)
    for operation in (
        drawing.undo,
        drawing.redo,
        drawing.request_clear,
        lambda: drawing.begin_pen(Point(1, 1), DARK),
    ):
        with pytest.raises(DrawingBusyError):
            operation()
    assert not drawing.confirm_clear(request)
    assert drawing.cancel(epoch) and len(drawing.document.page.strokes) == 1


def test_saved_revision_tracks_state_and_branches_never_reuse_a_token() -> None:
    drawing = session()
    assert not drawing.history.dirty and not drawing.undo() and not drawing.redo()
    draw(drawing, Point(10, 10))
    saved = drawing.history.revision
    assert drawing.mark_saved(saved) and not drawing.history.dirty
    draw(drawing, Point(20, 20))
    abandoned = drawing.history.revision
    assert not drawing.mark_saved(saved) and drawing.history.dirty
    assert drawing.undo() and not drawing.history.dirty
    draw(drawing, Point(30, 30))
    assert not drawing.redo() and drawing.history.revision > abandoned
    assert drawing.undo() and not drawing.history.dirty


def test_history_count_and_payload_evict_only_whole_oldest_transactions() -> None:
    sample = stroke(10, Point(10, 10))
    command_bytes = AddStroke(document().page.id, 0, sample).estimated_bytes
    for limits in (HistoryLimits(max_transactions=2), HistoryLimits(max_bytes=2 * command_bytes)):
        drawing = session(limits)
        for i in range(3):
            draw(drawing, Point(20 + i, 30))
        committed = drawing.document
        assert drawing.history.undo_count == 2 and drawing.history.limited
        assert drawing.history.estimated_bytes == 2 * command_bytes
        assert drawing.undo() and drawing.undo() and not drawing.undo()
        assert len(drawing.document.page.strokes) == 1
        assert drawing.history.redo_count == 2
        assert drawing.redo() and drawing.redo() and drawing.document == committed


def test_oversize_command_fails_atomically_and_preserves_redo() -> None:
    sample = stroke(10, Point(10, 10))
    maximum = AddStroke(document().page.id, 0, sample).estimated_bytes
    drawing = session(HistoryLimits(max_bytes=maximum))
    draw(drawing, Point(10, 10))
    assert drawing.undo()
    before, status = drawing.document, drawing.history
    too_large = drawing.begin_pen(Point(20, 35), DARK)
    assert drawing.update(too_large, Point(22, 37))
    with pytest.raises(DrawingLimitError, match="history"):
        drawing.finish(too_large)
    assert drawing.document == before and drawing.history == status
    assert drawing.preview.ink is None and drawing.redo()


def test_low_history_budget_does_not_turn_clear_into_irreversible_edit() -> None:
    sample = stroke(10, Point(10, 10))
    initial = document(sample, stroke(11, Point(20, 20)))
    history = CommandManager(initial, HistoryLimits(max_bytes=sample.estimated_bytes))
    drawing = DrawingSession(history)
    request = drawing.request_clear()
    assert request is not None
    with pytest.raises(DrawingLimitError):
        drawing.confirm_clear(request)
    assert drawing.document == initial and not drawing.history.dirty


def test_command_cannot_apply_to_another_page_or_wrong_paint_order() -> None:
    first, second = stroke(10, Point(10, 10)), stroke(11, Point(20, 20))
    page = document(first, second).page
    command = RemoveStrokes.capture(page, frozenset((first.id,)))
    wrong_order = CommandManager(document(second, first))
    with pytest.raises(ValueError):
        wrong_order.execute(command)
    with pytest.raises(ValueError):
        wrong_order.execute(AddStroke(UUID(int=999), 2, stroke(12, Point(20, 30))))
    assert wrong_order.document.page.strokes == (second, first)
    assert not wrong_order.status.dirty and not wrong_order.undo()


def test_invalid_command_cannot_destroy_valid_redo() -> None:
    first, second = stroke(10, Point(10, 10)), stroke(11, Point(20, 20))
    page = document(first).page
    edit = AddStroke(page.id, 1, second)
    history = CommandManager(document(first))
    history.execute(edit)
    assert history.undo()
    with pytest.raises(ValueError, match="unique"):
        history.execute(AddStroke(page.id, 1, first))
    assert history.redo() and history.document.page.strokes == (first, second)
    with pytest.raises(ValueError):
        edit.revert(document(second, first).page)
    with pytest.raises(ValueError):
        RemoveStrokes.capture(page, frozenset((second.id,)))


def test_geometry_and_commands_reject_mutable_boundaries() -> None:
    sample = stroke(10, Point(10, 10))
    page = document(sample).page
    with pytest.raises(ValueError, match="immutable"):
        RemoveStrokes(page.id, 1, ([0, sample],))
    with pytest.raises(ValueError, match="ordered"):
        RemoveStrokes(page.id, 2, ((1, sample), (0, sample)))
    with pytest.raises(ValueError, match="immutable"):
        CanvasPage(page.id, page.width, page.height, strokes=[sample])
    with pytest.raises(ValueError, match="endpoints"):
        EraserSweep(Point(0, 0), Point(32769, 1), 5)


@pytest.mark.parametrize(
    "rgba,width",
    [
        ((0, 0, 0), 4),
        ((0, 0, 256, 255), 4),
        ((True, 0, 0, 255), 4),
        ((0, 0, 0, 255), False),
        ((0, 0, 0, 255), 0),
        ((0, 0, 0, 255), float("inf")),
    ],
)
def test_invalid_ink_style_rejected(rgba, width) -> None:
    with pytest.raises(ValueError):
        InkStyle(rgba, width)


def test_document_rejects_duplicate_ids_and_outside_or_empty_geometry() -> None:
    with pytest.raises(ValueError):
        stroke(10)
    with pytest.raises(ValueError):
        document(stroke(10, Point(201, 30)))
    with pytest.raises(ValueError):
        document(stroke(10, Point(20, 20)), stroke(10, Point(21, 21)))


@pytest.mark.parametrize(
    "first,second,distance_squared",
    [
        (((0, 0), (10, 0)), ((5, -1), (5, 1)), 0),
        (((0, 0), (10, 0)), ((5, 0), (15, 0)), 0),
        (((0, 0), (10, 0)), ((10, 0), (10, 10)), 0),
        (((0, 0), (10, 0)), ((11, 0), (20, 0)), 1),
        (((0, 0), (10, 0)), ((8, 3), (15, 3)), 9),
        (((0, 0), (0, 0)), ((3, 4), (3, 4)), 25),
    ],
)
def test_closed_segment_distance_handles_crossing_parallel_and_degenerate(
    first, second, distance_squared
):
    a, b = (Point(*sample) for sample in first)
    c, d = (Point(*sample) for sample in second)
    assert segment_distance_squared(a, b, c, d) == pytest.approx(distance_squared)
    assert segment_distance_squared(d, c, b, a) == pytest.approx(distance_squared)


def test_full_page_retains_last_complete_stroke_and_rejects_new_pen(monkeypatch) -> None:
    monkeypatch.setattr(drawing_module, "MAX_PAGE_POINTS", 3)
    drawing = session()
    draw(drawing, Point(10, 10))
    epoch = drawing.begin_pen(Point(20, 20), DARK)
    assert drawing.update(epoch, Point(21, 21))
    with pytest.raises(DrawingLimitError, match="sample limit"):
        drawing.update(epoch, Point(22, 22))
    assert not drawing.finish(epoch)
    assert drawing.document.page.sample_count == 3
    assert drawing.document.page.strokes[-1].points == (Point(20, 20), Point(21, 21))
    with pytest.raises(DrawingLimitError, match="full"):
        drawing.begin_pen(Point(40, 40), DARK)
    assert drawing.undo() and drawing.document.page.sample_count == 1


def test_clear_request_cannot_be_shared_or_recreated() -> None:
    first, second = session(), session()
    for drawing in (first, second):
        draw(drawing, Point(15, 15))
    request = first.request_clear()
    assert request is not None and second.request_clear() == request
    constructed = ClearRequest(request.revision, request.stroke_count)
    assert not first.confirm_clear(constructed) and not second.confirm_clear(request)
    assert first.confirm_clear(request)


def test_invalid_eraser_sample_and_radius_do_not_edit_committed_page() -> None:
    drawing = session()
    draw(drawing, Point(30, 30))
    before = drawing.document
    for radius in (0, -1, float("nan"), 513, True):
        with pytest.raises(ValueError, match="radius"):
            drawing.begin_eraser(Point(30, 30), radius)
    epoch = drawing.begin_eraser(Point(10, 10), 4)
    assert not drawing.update(epoch, Point(201, 201))
    assert not drawing.finish(epoch) and drawing.document == before


def test_blank_document_ids_and_snapshot_stability() -> None:
    first = CanvasDocument.blank(320, 240)
    second = CanvasDocument.blank(320, 240)
    assert first.id != second.id and first.page.id != second.page.id
    drawing = DrawingSession(CommandManager(first))
    draw(drawing, Point(100, 40), style=BLUE)
    assert not first.page.strokes and drawing.document.page.id == first.page.id
    assert drawing.document.page.background == first.page.background


def test_remove_round_trip_preserves_style_identity_and_order_for_irregular_subsets() -> None:
    random = Random(9827)
    objects = tuple(stroke(i, Point(i, i * 2), style=BLUE if i % 2 else DARK) for i in range(3, 41))
    original = document(*objects)
    for count in range(1, len(objects) + 1):
        identifiers = frozenset(sample.id for sample in random.sample(objects, count))
        history = CommandManager(original)
        history.execute(RemoveStrokes.capture(original.page, identifiers))
        reduced = history.document
        assert reduced.page.strokes == tuple(s for s in objects if s.id not in identifiers)
        assert history.undo() and history.document == original
        assert all(a is b for a, b in zip(history.document.page.strokes, objects, strict=True))
        assert history.redo() and history.document == reduced


def test_default_sample_bound_keeps_a_full_page_clear_undoable() -> None:
    template = (Point(13, 17),) * MAX_STROKE_POINTS
    whole, remainder = divmod(MAX_PAGE_POINTS, MAX_STROKE_POINTS)
    objects = tuple(Stroke(UUID(int=i + 10), DARK, template) for i in range(whole))
    objects += (Stroke(UUID(int=whole + 10), BLUE, template[:remainder]),)
    original = document(*objects)
    assert original.page.sample_count == MAX_PAGE_POINTS
    with pytest.raises(DrawingLimitError, match="350,000"):
        document(*objects, stroke(999, Point(15, 15)))
    with pytest.raises(DrawingLimitError, match="20,000"):
        Stroke(UUID(int=999), DARK, (*template, Point(15, 15)))
    drawing = DrawingSession(CommandManager(original))
    request = drawing.request_clear()
    assert request is not None and drawing.confirm_clear(request)
    assert drawing.undo() and drawing.document == original


@pytest.mark.parametrize("width,height", [(0, 40), (1, float("nan")), (32769, 1), (True, 1)])
def test_invalid_page_dimensions_rejected(width, height) -> None:
    with pytest.raises(ValueError, match="dimensions"):
        CanvasDocument.blank(width, height)
