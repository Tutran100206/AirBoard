"""Single-owner drawing use cases for later Qt and gesture input adapters."""

from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from airboard.domain.canvas import (
    MAX_DOCUMENT_OBJECTS,
    MAX_DOCUMENT_POINTS,
    MAX_PAGE_POINTS,
    MAX_STROKE_POINTS,
    MAX_STROKES,
    CanvasDocument,
    CanvasPage,
    DrawingLimitError,
    EraserSweep,
    InkStyle,
    ObjectKind,
    Stroke,
)
from airboard.domain.commands import (
    AddStroke,
    CommandManager,
    HistoryStatus,
    PageLayout,
    RemoveStrokes,
    RenamePage,
    ReplaceStroke,
)
from airboard.domain.geometry import Point, round_corner
from airboard.domain.shapes import shape_outline, suggest_shape, transform_outline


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


@dataclass(slots=True)
class _ShapeDraft:
    epoch: int
    identifier: UUID
    kind: ObjectKind
    start: Point
    style: InkStyle
    points: tuple[Point, ...] = ()


@dataclass(slots=True)
class _TransformDraft:
    epoch: int
    anchor: Point
    before: Stroke
    current: Stroke
    resize: bool


class DrawingSession:
    """Create one undoable edit per interaction. Call from the document owner thread."""

    def __init__(self, history: CommandManager, new_stroke_id: Callable[[], UUID] = uuid4) -> None:
        self._history = history
        self._new_stroke_id = new_stroke_id
        self._epoch = 0
        self._draft: _PenDraft | _EraserDraft | _ShapeDraft | _TransformDraft | None = None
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
        if isinstance(draft, _ShapeDraft) and draft.points:
            return DrawingPreview(ink=InkPreview(draft.identifier, draft.style, draft.points))
        if isinstance(draft, _TransformDraft) and draft.current != draft.before:
            stroke = draft.current
            return DrawingPreview(
                InkPreview(stroke.id, stroke.style, stroke.points), frozenset((stroke.id,))
            )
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
        pages = self.document.pages
        available = min(
            MAX_PAGE_POINTS - page.sample_count,
            MAX_DOCUMENT_POINTS - sum(item.sample_count for item in pages),
        )
        if (
            not available
            or len(page.strokes) >= MAX_STROKES
            or sum(len(item.strokes) for item in pages) >= MAX_DOCUMENT_OBJECTS
        ):
            raise DrawingLimitError("The drawing budget is full. Erase strokes before drawing.")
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

    def begin_shape(self, point: Point, style: InkStyle, kind: ObjectKind) -> int:
        """Start a shape draft; a click without a valid outline leaves no object."""
        self._require_start(point)
        if not isinstance(kind, ObjectKind) or kind == ObjectKind.STROKE:
            raise ValueError("Select a supported shape.")
        epoch = self._begin()
        self._draft = _ShapeDraft(epoch, self._new_stroke_id(), kind, point, style)
        return epoch

    def object_at(self, point: Point, tolerance: float) -> Stroke | None:
        """Return the highest painted object intersecting the pointer tolerance."""
        return next(
            (
                stroke
                for stroke in reversed(self.document.page.strokes)
                if stroke.contains_ink(point, tolerance)
            ),
            None,
        )

    def object_by_id(self, identifier: UUID | None) -> Stroke | None:
        """Resolve a selection on the current page."""
        if identifier is None:
            return None
        return next(
            (stroke for stroke in self.document.page.strokes if stroke.id == identifier), None
        )

    def transform_preview(self) -> Stroke | None:
        """Return the transformed outline while it is still a draft."""
        draft = self._draft
        return draft.current if isinstance(draft, _TransformDraft) else None

    def begin_transform(self, stroke: Stroke, anchor: Point, *, resize: bool = False) -> int:
        """Snapshot source geometry for one reversible move or resize."""
        self._require_start(anchor)
        if self.object_by_id(stroke.id) != stroke:
            raise ValueError("The selected object is unavailable.")
        epoch = self._begin()
        self._draft = _TransformDraft(epoch, anchor, stroke, stroke, resize)
        return epoch

    def remove_object(self, identifier: UUID) -> None:
        """Delete one selected object as one undoable edit."""
        self._require_idle()
        self._history.execute(RemoveStrokes.capture(self.document.page, frozenset((identifier,))))
        self._clear = None

    def suggest_object(self, stroke: Stroke) -> Stroke | None:
        """Recognize an outline without changing the document or history."""
        return suggest_shape(stroke, self.document.page)

    def replace_object(self, before: Stroke, after: Stroke) -> bool:
        """Apply a changed outline in place after the caller accepts it."""
        self._require_idle()
        if before == after:
            return False
        for index, stroke in enumerate(self.document.page.strokes):
            if stroke.id == before.id:
                self._history.execute(ReplaceStroke(index, before, after))
                self._clear = None
                return True
        raise ValueError("The selected object is unavailable.")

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
        elif isinstance(draft, _EraserDraft):
            if point != draft.previous:
                self._sweep(draft, EraserSweep(draft.previous, point, draft.radius))
        elif isinstance(draft, _ShapeDraft):
            draft.points = shape_outline(draft.kind, draft.start, point, self.document.page)
        else:
            draft.current = transform_outline(
                draft.before, draft.anchor, point, self.document.page, resize=draft.resize
            )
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
        elif isinstance(draft, _EraserDraft) and draft.hits:
            self._history.execute(RemoveStrokes.capture(page, frozenset(draft.hits)))
        elif isinstance(draft, _ShapeDraft) and draft.points:
            shape = Stroke(draft.identifier, draft.style, draft.points, draft.kind)
            self._history.execute(AddStroke(page.id, len(page.strokes), shape))
        elif isinstance(draft, _TransformDraft):
            return self.replace_object(draft.before, draft.current)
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

    def replace_document(self, document: CanvasDocument) -> None:
        """Replace the board after a validated open or an explicit new document."""
        self._require_idle()
        self._clear = None
        self._history.replace_document(document)

    def select_page(self, identifier: UUID) -> None:
        """Navigate to an existing page after ending the current draft."""
        self._require_idle()
        self._clear = None
        self._history.select_page(identifier)

    def add_page(self) -> None:
        """Insert a blank page after the current one and make it active."""
        self._require_idle()
        board, current = self.document, self.document.page
        new = CanvasPage(
            uuid4(),
            current.width,
            current.height,
            current.background,
            name=f"Page {len(board.pages) + 1}",
        )
        before = tuple(page.id for page in board.pages)
        index = board.page_index + 1
        after = (*before[:index], new.id, *before[index:])
        self._history.execute_document(PageLayout(before, after, current.id, new.id, added=new))
        self._clear = None

    def delete_page(self) -> None:
        """Delete the active page once the caller has confirmed."""
        self._require_idle()
        board = self.document
        before = tuple(page.id for page in board.pages)
        if len(before) == 1:
            raise DrawingLimitError("Keep at least one page in the board.")
        index = board.page_index
        after = before[:index] + before[index + 1 :]
        active = after[min(index, len(after) - 1)]
        self._history.execute_document(
            PageLayout(before, after, board.page.id, active, removed=board.page)
        )
        self._clear = None

    def move_page(self, offset: int) -> bool:
        """Move the active page by an index delta, returning False at a bound."""
        self._require_idle()
        board = self.document
        before = tuple(page.id for page in board.pages)
        index, target = board.page_index, board.page_index + offset
        if index == target or not 0 <= target < len(before):
            return False
        after = list(before)
        after.insert(target, after.pop(index))
        self._history.execute_document(
            PageLayout(before, tuple(after), board.page.id, board.page.id)
        )
        self._clear = None
        return True

    def rename_page(self, name: str) -> bool:
        """Change the active page's name with undo support."""
        self._require_idle()
        old = self.document.page.name
        if old == name:
            return False
        self._history.execute(RenamePage(old, name))
        self._clear = None
        return True
