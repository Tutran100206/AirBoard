"""Single-owner drawing use cases for later Qt and gesture input adapters."""

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from airboard.domain.canvas import (
    MAX_PAGE_POINTS,
    MAX_STROKE_POINTS,
    MAX_STROKES,
    CanvasDocument,
    DrawingLimitError,
    EraserSweep,
    InkStyle,
    Stroke,
)
from airboard.domain.commands import AddStroke, CommandManager, HistoryStatus, RemoveStrokes
from airboard.domain.geometry import Point, round_corner


class DrawingBusyError(RuntimeError):
    """An active draft must be committed or canceled before another edit begins."""


@dataclass(frozen=True, slots=True)
class InkPreview:
    """Immutable renderer snapshot of uncommitted ink."""

    id: UUID
    style: InkStyle
    points: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class DrawingPreview:
    """Draft overlay. Eraser hits can be hidden without mutating the document."""

    ink: InkPreview | None = None
    erased_ids: frozenset[UUID] = frozenset()


@dataclass(frozen=True, slots=True)
class ClearRequest:
    """Single-use confirmation issued for one committed revision."""

    revision: int
    stroke_count: int


@dataclass(slots=True)
class _PenDraft:
    epoch: int
    id: UUID
    style: InkStyle
    points: list[Point]
    limit: int
    corner_trim: float

    def append(self, point: Point) -> None:
        # Soften only the previous join. The latest accepted point is always the tip.
        if self.corner_trim and 2 <= len(self.points) <= self.limit - 3:
            join = round_corner(self.points[-2], self.points[-1], point, self.corner_trim)
            if join:
                self.points[-1:] = join
        self.points.append(point)


@dataclass(slots=True)
class _EraserDraft:
    epoch: int
    radius: float
    previous: Point
    hits: set[UUID] = field(default_factory=set)


class DrawingSession:
    """Create one undoable edit per interaction. Call from the document owner thread."""

    def __init__(self, history: CommandManager, new_stroke_id: Callable[[], UUID] = uuid4) -> None:
        self._history = history
        self._new_stroke_id = new_stroke_id
        self._epoch = 0
        self._draft: _PenDraft | _EraserDraft | None = None
        self._clear: ClearRequest | None = None

    @property
    def document(self) -> CanvasDocument:
        """Snapshot of committed objects in paint order."""
        return self._history.document

    @property
    def history(self) -> HistoryStatus:
        """Snapshot of revision, undo/redo availability and remaining history."""
        return self._history.status

    @property
    def preview(self) -> DrawingPreview:
        """Copy only the draft's samples or hit IDs, without changing history."""
        draft = self._draft
        if isinstance(draft, _PenDraft):
            return DrawingPreview(ink=InkPreview(draft.id, draft.style, tuple(draft.points)))
        if isinstance(draft, _EraserDraft):
            return DrawingPreview(erased_ids=frozenset(draft.hits))
        return DrawingPreview()

    def _require_idle(self) -> None:
        if self._draft is not None:
            raise DrawingBusyError("Finish or cancel the current drawing interaction first.")

    def _require_start(self, point: Point) -> None:
        self._require_idle()
        if not self.document.page.contains(point):
            raise ValueError("The interaction must start inside the page.")

    def _begin(self) -> int:
        self._clear = None
        self._epoch += 1
        return self._epoch

    def begin_pen(self, point: Point, style: InkStyle, *, round_joins: bool = False) -> int:
        """Capture a style and first point, optionally rounding joins for sampled input."""
        if not isinstance(style, InkStyle):
            raise ValueError("A pen requires a validated ink style.")
        self._require_start(point)
        page = self.document.page
        available = MAX_PAGE_POINTS - page.sample_count
        if not available or len(page.strokes) >= MAX_STROKES:
            raise DrawingLimitError("The page is full; erase or clear strokes before drawing.")
        identifier = self._new_stroke_id()
        if not isinstance(identifier, UUID):
            raise ValueError("The stroke ID provider must return a UUID.")
        epoch = self._begin()
        corner_trim = 0.015 * min(page.width, page.height) if round_joins else 0.0
        self._draft = _PenDraft(
            epoch, identifier, style, [point], min(MAX_STROKE_POINTS, available), corner_trim
        )
        return epoch

    def begin_eraser(self, point: Point, radius: float) -> int:
        """Start whole-stroke erasing with a document-unit disc at the first point."""
        self._require_start(point)
        sweep = EraserSweep(point, point, radius)
        epoch = self._begin()
        draft = _EraserDraft(epoch, radius, point)
        self._sweep(draft, sweep)
        self._draft = draft
        return epoch

    def _sweep(self, draft: _EraserDraft, sweep: EraserSweep) -> None:
        for stroke in self.document.page.strokes:
            if stroke.id not in draft.hits and stroke.hit_by(sweep):
                draft.hits.add(stroke.id)
        draft.previous = sweep.end

    def update(self, epoch: int, point: Point) -> bool:
        """Append a valid sample or finish at the last accepted point on page exit."""
        draft = self._draft
        if draft is None or type(epoch) is not int or draft.epoch != epoch:
            return False
        if not self.document.page.contains(point):
            self.finish(epoch)
            return False
        if isinstance(draft, _PenDraft):
            if point == draft.points[-1]:
                return True
            if len(draft.points) >= draft.limit:
                self.finish(epoch)
                raise DrawingLimitError("The stroke or page sample limit was reached.")
            draft.append(point)
        elif point != draft.previous:
            self._sweep(draft, EraserSweep(draft.previous, point, draft.radius))
        return True

    def finish(self, epoch: int) -> bool:
        """Retire the epoch and commit its effect once. A miss creates no edit."""
        draft = self._draft
        if draft is None or type(epoch) is not int or draft.epoch != epoch:
            return False
        self._draft = None
        page = self.document.page
        if isinstance(draft, _PenDraft):
            stroke = Stroke(draft.id, draft.style, tuple(draft.points))
            self._history.execute(AddStroke(page.id, len(page.strokes), stroke))
        elif draft.hits:
            self._history.execute(RemoveStrokes.capture(page, frozenset(draft.hits)))
        else:
            return False
        return True

    def cancel(self, epoch: int) -> bool:
        """Discard exactly the matched draft without editing history."""
        if self._draft is None or type(epoch) is not int or self._draft.epoch != epoch:
            return False
        self._draft = None
        return True

    def request_clear(self) -> ClearRequest | None:
        """Prepare confirmation for the current page without removing anything."""
        self._require_idle()
        count = len(self.document.page.strokes)
        self._clear = ClearRequest(self.history.revision, count) if count else None
        return self._clear

    def confirm_clear(self, request: ClearRequest) -> bool:
        """Apply one clear command only for this session's current confirmation."""
        if self._clear is None or request is not self._clear:
            return False
        self._clear = None
        if request.revision != self.history.revision:
            return False
        self._require_idle()
        self._history.execute(RemoveStrokes.capture(self.document.page))
        return True

    def cancel_clear(self, request: ClearRequest) -> bool:
        """Dismiss the outstanding confirmation without editing any objects."""
        if self._clear is None or request is not self._clear:
            return False
        self._clear = None
        return True

    def undo(self) -> bool:
        """Undo a committed edit after active input has ended."""
        self._require_idle()
        self._clear = None
        return self._history.undo()

    def redo(self) -> bool:
        """Redo a committed edit after active input has ended."""
        self._require_idle()
        self._clear = None
        return self._history.redo()

    def mark_saved(self, revision: int) -> bool:
        """Record a completed save only for the current committed revision."""
        return self._history.mark_saved(revision)
