"""Reversible page edits and history bounded by whole transactions and estimated bytes."""

from collections import deque
from dataclasses import dataclass, replace
from typing import Protocol
from uuid import UUID

from airboard.domain.canvas import CanvasDocument, CanvasPage, DrawingLimitError, Stroke


class PageEdit(Protocol):
    """An immutable edit that carries just enough data to reverse itself."""

    @property
    def estimated_bytes(self) -> int: ...

    def apply(self, page: CanvasPage) -> CanvasPage: ...

    def revert(self, page: CanvasPage) -> CanvasPage: ...


class DocumentEdit(Protocol):
    """Edit ordered pages and restore the relevant page context on undo."""

    @property
    def estimated_bytes(self) -> int: ...

    def apply(self, document: CanvasDocument) -> CanvasDocument: ...

    def revert(self, document: CanvasDocument) -> CanvasDocument: ...


@dataclass(frozen=True, slots=True)
class _OnPage:
    page_id: UUID
    edit: PageEdit

    @property
    def estimated_bytes(self) -> int:
        return self.edit.estimated_bytes

    def apply(self, document: CanvasDocument) -> CanvasDocument:
        selected = document.select(self.page_id)
        return replace(selected, page=self.edit.apply(selected.page))

    def revert(self, document: CanvasDocument) -> CanvasDocument:
        selected = document.select(self.page_id)
        return replace(selected, page=self.edit.revert(selected.page))


@dataclass(frozen=True, slots=True)
class PageLayout:
    """An order change plus at most one inserted or removed immutable page."""

    before: tuple[UUID, ...]
    after: tuple[UUID, ...]
    before_active: UUID
    after_active: UUID
    added: CanvasPage | None = None
    removed: CanvasPage | None = None

    @property
    def estimated_bytes(self) -> int:
        retained = self.added or self.removed
        strokes = sum(stroke.estimated_bytes for stroke in retained.strokes) if retained else 0
        return 256 + 32 * (len(self.before) + len(self.after)) + strokes

    @staticmethod
    def _arrange(
        document: CanvasDocument,
        expected: tuple[UUID, ...],
        layout: tuple[UUID, ...],
        active: UUID,
        added: CanvasPage | None,
        removed: CanvasPage | None,
    ) -> CanvasDocument:
        pages = {page.id: page for page in document.pages}
        if tuple(pages) != expected or (removed is not None and pages.get(removed.id) != removed):
            raise ValueError("The page layout changed before this edit.")
        if removed is not None:
            pages.pop(removed.id)
        if added is not None:
            if added.id in pages:
                raise ValueError("The new page already exists.")
            pages[added.id] = added
        if len(layout) != len(pages) or set(layout) != pages.keys():
            raise ValueError("The page layout does not describe the edited document.")
        return CanvasDocument.from_pages(document.id, tuple(pages[key] for key in layout), active)

    def apply(self, document: CanvasDocument) -> CanvasDocument:
        """Arrange the current pages in the new order."""
        return self._arrange(
            document, self.before, self.after, self.after_active, self.added, self.removed
        )

    def revert(self, document: CanvasDocument) -> CanvasDocument:
        """Restore the prior layout and active page."""
        return self._arrange(
            document, self.after, self.before, self.before_active, self.removed, self.added
        )


@dataclass(frozen=True, slots=True)
class RenamePage:
    """Change only a page name, preserving all vector objects."""

    before: str
    after: str
    estimated_bytes: int = 512

    def apply(self, page: CanvasPage) -> CanvasPage:
        """Apply a validated new name to the expected page."""
        if page.name != self.before:
            raise ValueError("The page name already changed.")
        return replace(page, name=self.after)

    def revert(self, page: CanvasPage) -> CanvasPage:
        """Restore the prior validated name."""
        if page.name != self.after:
            raise ValueError("The page name already changed.")
        return replace(page, name=self.before)


@dataclass(frozen=True, slots=True)
class AddStroke:
    """Append one completed stroke at its expected paint index."""

    page_id: UUID
    index: int
    stroke: Stroke

    def __post_init__(self) -> None:
        if not isinstance(self.page_id, UUID) or type(self.index) is not int or self.index < 0:
            raise ValueError("AddStroke requires a page UUID and nonnegative index.")
        if not isinstance(self.stroke, Stroke):
            raise ValueError("AddStroke requires validated stroke geometry.")

    @property
    def estimated_bytes(self) -> int:
        return 128 + self.stroke.estimated_bytes

    def apply(self, page: CanvasPage) -> CanvasPage:
        """Return a page with the new stroke appended."""
        if page.id != self.page_id or len(page.strokes) != self.index:
            raise ValueError("The stroke cannot be added to this page or paint index.")
        return replace(page, strokes=(*page.strokes, self.stroke))

    def revert(self, page: CanvasPage) -> CanvasPage:
        """Remove the exact stroke placed by this command."""
        if (
            page.id != self.page_id
            or len(page.strokes) != self.index + 1
            or page.strokes[-1] != self.stroke
        ):
            raise ValueError("The stroke to undo does not match the current page.")
        return replace(page, strokes=page.strokes[:-1])


@dataclass(frozen=True, slots=True)
class RemoveStrokes:
    """Remove complete strokes, retaining original indices for eraser and clear."""

    page_id: UUID
    original_count: int
    removed: tuple[tuple[int, Stroke], ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.page_id, UUID)
            or type(self.original_count) is not int
            or not isinstance(self.removed, tuple)
            or not self.removed
        ):
            raise ValueError("Removal requires a page and at least one captured stroke.")
        previous = -1
        for item in self.removed:
            if not isinstance(item, tuple) or len(item) != 2:
                raise ValueError("Each removal must be an immutable index and stroke pair.")
            index, stroke = item
            if (
                type(index) is not int
                or not previous < index < self.original_count
                or not isinstance(stroke, Stroke)
            ):
                raise ValueError("Removal indices must be ordered, unique and in range.")
            previous = index

    @classmethod
    def capture(
        cls, page: CanvasPage, identifiers: frozenset[UUID] | None = None
    ) -> "RemoveStrokes":
        """Snapshot selected strokes in order. None captures the entire page."""
        removed = tuple(
            (index, stroke)
            for index, stroke in enumerate(page.strokes)
            if identifiers is None or stroke.id in identifiers
        )
        if identifiers is not None and len(removed) != len(identifiers):
            raise ValueError("Some strokes to remove do not exist on this page.")
        return cls(page.id, len(page.strokes), removed)

    @property
    def estimated_bytes(self) -> int:
        return 128 + sum(96 + stroke.estimated_bytes for _, stroke in self.removed)

    def apply(self, page: CanvasPage) -> CanvasPage:
        """Remove the captured strokes, preserving survivor order."""
        if (
            page.id != self.page_id
            or len(page.strokes) != self.original_count
            or any(page.strokes[index] != stroke for index, stroke in self.removed)
        ):
            raise ValueError("Removal no longer matches the current page.")
        if len(self.removed) == self.original_count:
            return replace(page, strokes=())
        removed_indices = {index for index, _ in self.removed}
        return replace(
            page,
            strokes=tuple(
                stroke for index, stroke in enumerate(page.strokes) if index not in removed_indices
            ),
        )

    def revert(self, page: CanvasPage) -> CanvasPage:
        """Merge survivors with removed strokes at their exact original positions."""
        if page.id != self.page_id or len(page.strokes) != self.original_count - len(self.removed):
            raise ValueError("The page does not match the expected result of removal.")
        if not page.strokes:
            return replace(page, strokes=tuple(stroke for _, stroke in self.removed))
        removed = dict(self.removed)
        survivors = iter(page.strokes)
        restored = tuple(
            removed[index] if index in removed else next(survivors)
            for index in range(self.original_count)
        )
        return replace(page, strokes=restored)


@dataclass(frozen=True, slots=True)
class ReplaceStroke:
    """Keep object identity and paint order while replacing its geometry."""

    index: int
    before: Stroke
    after: Stroke

    @property
    def estimated_bytes(self) -> int:
        return 128 + self.before.estimated_bytes + self.after.estimated_bytes

    def _replace(self, page: CanvasPage, before: Stroke, after: Stroke) -> CanvasPage:
        if (
            before.id != after.id
            or not 0 <= self.index < len(page.strokes)
            or page.strokes[self.index] != before
        ):
            raise ValueError("The object changed before this edit.")
        return replace(
            page, strokes=(*page.strokes[: self.index], after, *page.strokes[self.index + 1 :])
        )

    def apply(self, page: CanvasPage) -> CanvasPage:
        """Install the new outline."""
        return self._replace(page, self.before, self.after)

    def revert(self, page: CanvasPage) -> CanvasPage:
        """Restore the prior outline."""
        return self._replace(page, self.after, self.before)


@dataclass(frozen=True, slots=True)
class HistoryLimits:
    """Combined undo/redo limits; payload bytes are an estimate, not process RSS."""

    max_transactions: int = 200
    max_bytes: int = 64 * 1024**2

    def __post_init__(self) -> None:
        if type(self.max_transactions) is not int or not 1 <= self.max_transactions <= 10_000:
            raise ValueError("History must allow 1 to 10,000 transactions.")
        if type(self.max_bytes) is not int or not 1 <= self.max_bytes <= 1024**3:
            raise ValueError("History byte budget must be in [1, 1 GiB].")


@dataclass(frozen=True, slots=True)
class HistoryStatus:
    """Read-only history state for the next UI phase and save coordination."""

    revision: int
    dirty: bool
    undo_count: int
    redo_count: int
    estimated_bytes: int
    limited: bool


@dataclass(frozen=True, slots=True)
class _Entry:
    edit: DocumentEdit
    before: int
    after: int
    weight: int


class CommandManager:
    """Single-owner document and history. All failed edits leave both unchanged."""

    def __init__(self, document: CanvasDocument, limits: HistoryLimits | None = None) -> None:
        self._document = document
        self._limits = limits or HistoryLimits()
        self._undo: deque[_Entry] = deque()
        self._redo: list[_Entry] = []
        self._revision = self._saved_revision = 0
        self._next_revision = 1
        self._bytes = 0
        self._limited = False

    @property
    def document(self) -> CanvasDocument:
        """Return the current immutable document snapshot."""
        return self._document

    @property
    def status(self) -> HistoryStatus:
        """Return counts, byte estimate and dirty state for the committed document."""
        return HistoryStatus(
            self._revision,
            self._revision != self._saved_revision,
            len(self._undo),
            len(self._redo),
            self._bytes,
            self._limited,
        )

    def execute(self, edit: PageEdit) -> None:
        """Apply an edit to the active page and retain its identity in history."""
        self.execute_document(_OnPage(self._document.page.id, edit))

    def execute_document(self, edit: DocumentEdit) -> None:
        """Validate and apply a meaningful edit, then invalidate redo and trim history."""
        weight = edit.estimated_bytes
        if type(weight) is not int or weight <= 0:
            raise ValueError("A command must declare a positive estimated payload.")
        if weight > self._limits.max_bytes:
            raise DrawingLimitError("The edit cannot fit in the configured undo history.")
        document = edit.apply(self._document)
        if document == self._document:
            raise ValueError("An empty edit cannot be added to history.")
        entry = _Entry(edit, self._revision, self._next_revision, weight)
        self._bytes -= sum(item.weight for item in self._redo)
        self._redo.clear()
        self._undo.append(entry)
        self._bytes += weight
        self._document, self._revision = document, entry.after
        self._next_revision += 1
        while (
            len(self._undo) > self._limits.max_transactions or self._bytes > self._limits.max_bytes
        ):
            self._bytes -= self._undo.popleft().weight
            self._limited = True

    def undo(self) -> bool:
        """Reverse one complete transaction, returning False when history is exhausted."""
        if not self._undo:
            return False
        entry = self._undo[-1]
        document = entry.edit.revert(self._document)
        self._undo.pop()
        self._redo.append(entry)
        self._document, self._revision = document, entry.before
        return True

    def redo(self) -> bool:
        """Reapply one transaction with its original revision and object identities."""
        if not self._redo:
            return False
        entry = self._redo[-1]
        document = entry.edit.apply(self._document)
        self._redo.pop()
        self._undo.append(entry)
        self._document, self._revision = document, entry.after
        return True

    def mark_saved(self, revision: int) -> bool:
        """Mark a completed save only if its captured revision is still current."""
        if type(revision) is not int or revision != self._revision:
            return False
        self._saved_revision = revision
        return True

    def replace_document(self, document: CanvasDocument) -> None:
        """Install a validated snapshot with fresh history and a unique revision."""
        self._document = document
        self._undo.clear()
        self._redo.clear()
        self._bytes, self._limited = 0, False
        self._revision = self._saved_revision = self._next_revision
        self._next_revision += 1

    def select_page(self, identifier: UUID) -> None:
        """Navigate without creating an edit or changing saved-revision status."""
        self._document = self._document.select(identifier)
