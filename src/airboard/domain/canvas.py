"""Immutable Phase 3 vector document, stroke and ink style values."""

from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from uuid import UUID, uuid4

from airboard.domain.geometry import (
    Point,
    finite,
    point_segment_distance_squared,
    segment_distance_squared,
)

MAX_DIMENSION = 32_768
MAX_STROKES = 50_000
MAX_PAGE_POINTS = 350_000
MAX_STROKE_POINTS = 20_000
MAX_WIDTH = 512
MAX_PAGES = 64
MAX_DOCUMENT_POINTS = 700_000
MAX_DOCUMENT_OBJECTS = 50_000

type RGBA = tuple[int, int, int, int]


class DrawingLimitError(ValueError):
    """The proposed stroke, page or history transaction exceeds a drawing limit."""


class ObjectKind(StrEnum):
    """Persisted vector object kinds sharing an ordered outline."""

    STROKE = "stroke"
    LINE = "line"
    RECTANGLE = "rectangle"
    ELLIPSE = "ellipse"
    ARROW = "arrow"


def _validate_color(color: RGBA) -> None:
    if (
        not isinstance(color, tuple)
        or len(color) != 4
        or any(type(channel) is not int or not 0 <= channel <= 255 for channel in color)
    ):
        raise ValueError("Color must be an immutable RGBA tuple with channels in [0, 255].")


@dataclass(frozen=True, slots=True)
class InkStyle:
    """Color (including alpha) and positive width in document units."""

    rgba: RGBA
    width: float

    def __post_init__(self) -> None:
        _validate_color(self.rgba)
        if not finite(self.width) or not 0 < self.width <= MAX_WIDTH:
            raise ValueError("Ink width must be in (0, 512] document units.")


@dataclass(frozen=True, slots=True)
class EraserSweep:
    """One swept disc with its segment bounds calculated once per pointer sample."""

    start: Point
    end: Point
    radius: float
    extent: tuple[float, float, float, float] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not finite(self.radius) or not 0 < self.radius <= MAX_WIDTH:
            raise ValueError("Eraser radius must be in (0, 512] document units.")
        if not all(
            isinstance(point, Point)
            and 0 <= point.x <= MAX_DIMENSION
            and 0 <= point.y <= MAX_DIMENSION
            for point in (self.start, self.end)
        ):
            raise ValueError("Sweep endpoints must lie within supported canvas bounds.")
        object.__setattr__(
            self,
            "extent",
            (
                min(self.start.x, self.end.x),
                min(self.start.y, self.end.y),
                max(self.start.x, self.end.x),
                max(self.start.y, self.end.y),
            ),
        )


@dataclass(frozen=True, slots=True)
class Stroke:
    """Immutable, ordered samples with a dot for a single point and round caps."""

    id: UUID
    style: InkStyle
    points: tuple[Point, ...]
    kind: ObjectKind = ObjectKind.STROKE
    _extent: tuple[float, float, float, float] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.id, UUID)
            or not isinstance(self.style, InkStyle)
            or not isinstance(self.kind, ObjectKind)
        ):
            raise ValueError("A stroke requires a UUID and a validated ink style.")
        if not isinstance(self.points, tuple) or not self.points:
            raise ValueError("A stroke requires an immutable, nonempty set of samples.")
        if len(self.points) > MAX_STROKE_POINTS:
            raise DrawingLimitError("A stroke cannot exceed 20,000 samples.")
        if self.kind != ObjectKind.STROKE and len(self.points) < 2:
            raise ValueError("A shape needs at least two outline points.")
        if not all(
            isinstance(p, Point) and 0 <= p.x <= MAX_DIMENSION and 0 <= p.y <= MAX_DIMENSION
            for p in self.points
        ):
            raise ValueError("Stroke samples must be finite points within supported canvas bounds.")
        object.__setattr__(
            self,
            "_extent",
            (
                min(p.x for p in self.points),
                min(p.y for p in self.points),
                max(p.x for p in self.points),
                max(p.y for p in self.points),
            ),
        )

    @property
    def estimated_bytes(self) -> int:
        """History payload estimate, including referenced sample geometry."""
        return 256 + 128 * len(self.points)

    def fits(self, width: float, height: float) -> bool:
        """Check sample centers against page bounds in constant time."""
        return self._extent[2] <= width and self._extent[3] <= height

    @property
    def paint_bounds(self) -> tuple[float, float, float, float]:
        """Document-space bounding box including round caps and half the ink width."""
        left, top, right, bottom = self._extent
        radius = self.style.width / 2
        return left - radius, top - radius, right + radius, bottom + radius

    @property
    def geometry_bounds(self) -> tuple[float, float, float, float]:
        """Return the unstyled outline bounds for object transforms."""
        return self._extent

    def contains_ink(self, point: Point, tolerance: float) -> bool:
        """Hit-test the visible outline with a caller-provided view tolerance."""
        return self.hit_by(EraserSweep(point, point, tolerance))

    def hit_by(self, sweep: EraserSweep) -> bool:
        """Test the eraser's swept disc against this stroke's round, thick path."""
        reach = sweep.radius + self.style.width / 2
        left, top, right, bottom = self._extent
        near_left, near_top, near_right, near_bottom = sweep.extent
        if (
            near_right + reach < left
            or near_left - reach > right
            or near_bottom + reach < top
            or near_top - reach > bottom
        ):
            return False
        reach_squared = reach * reach
        start, end = sweep.start, sweep.end
        if len(self.points) == 1:
            return point_segment_distance_squared(self.points[0], start, end) <= reach_squared
        if start == end:
            return any(
                point_segment_distance_squared(start, a, b) <= reach_squared
                for a, b in pairwise(self.points)
            )
        return any(
            segment_distance_squared(start, end, a, b) <= reach_squared
            for a, b in pairwise(self.points)
        )


@dataclass(frozen=True, slots=True)
class CanvasPage:
    """A single bounded canvas and its strokes in paint order."""

    id: UUID
    width: float
    height: float
    background: RGBA = (255, 255, 255, 255)
    strokes: tuple[Stroke, ...] = ()
    name: str = "Page"
    _sample_count: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("A page requires a UUID.")
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or len(self.name) > 80
            or any(not character.isprintable() for character in self.name)
        ):
            raise ValueError("A page name requires 1 to 80 printable characters.")
        if not all(
            finite(side) and 1 <= side <= MAX_DIMENSION for side in (self.width, self.height)
        ):
            raise ValueError("Page dimensions must be in [1, 32768] document units.")
        _validate_color(self.background)
        if not isinstance(self.strokes, tuple):
            raise ValueError("Page strokes must be an immutable, ordered tuple.")
        if len(self.strokes) > MAX_STROKES:
            raise DrawingLimitError("A page cannot exceed 50,000 strokes.")
        identifiers: set[UUID] = set()
        samples = 0
        for stroke in self.strokes:
            if not isinstance(stroke, Stroke) or not stroke.fits(self.width, self.height):
                raise ValueError("Stroke geometry must lie inside its page.")
            if stroke.id in identifiers:
                raise ValueError("Stroke IDs must be unique within a page.")
            identifiers.add(stroke.id)
            samples += len(stroke.points)
            if samples > MAX_PAGE_POINTS:
                raise DrawingLimitError("A page cannot exceed 350,000 samples.")
        object.__setattr__(self, "_sample_count", samples)

    @property
    def sample_count(self) -> int:
        """Return the number of committed samples on this page."""
        return self._sample_count

    def contains(self, point: Point) -> bool:
        """Check whether a pointer position belongs to the closed canvas rectangle."""
        return (
            isinstance(point, Point) and 0 <= point.x <= self.width and 0 <= point.y <= self.height
        )


@dataclass(frozen=True, slots=True)
class CanvasDocument:
    """Immutable ordered pages with a separately addressable active page."""

    id: UUID
    page: CanvasPage
    other_pages: tuple[CanvasPage, ...] = ()
    page_index: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.page, CanvasPage):
            raise ValueError("A document requires a UUID and a validated page.")
        if (
            not isinstance(self.other_pages, tuple)
            or type(self.page_index) is not int
            or not 0 <= self.page_index <= len(self.other_pages)
            or not all(isinstance(page, CanvasPage) for page in self.other_pages)
        ):
            raise ValueError("A document requires immutable pages and a valid active index.")
        pages = self.pages
        if len(pages) > MAX_PAGES:
            raise DrawingLimitError("A document cannot exceed 64 pages.")
        if len({page.id for page in pages}) != len(pages):
            raise ValueError("Page IDs must be unique.")
        if (
            sum(page.sample_count for page in pages) > MAX_DOCUMENT_POINTS
            or sum(len(page.strokes) for page in pages) > MAX_DOCUMENT_OBJECTS
        ):
            raise DrawingLimitError("The document exceeds its object or sample budget.")

    @property
    def pages(self) -> tuple[CanvasPage, ...]:
        """Return pages in document order."""
        return (
            *self.other_pages[: self.page_index],
            self.page,
            *self.other_pages[self.page_index :],
        )

    @classmethod
    def from_pages(
        cls, identifier: UUID, pages: tuple[CanvasPage, ...], active: UUID
    ) -> "CanvasDocument":
        """Build a snapshot from ordered pages and a known active page ID."""
        for index, page in enumerate(pages):
            if page.id == active:
                return cls(identifier, page, pages[:index] + pages[index + 1 :], index)
        raise ValueError("The active page does not exist.")

    def select(self, page_id: UUID) -> "CanvasDocument":
        """Select a page while preserving order and geometry."""
        if page_id == self.page.id:
            return self
        return self.from_pages(self.id, self.pages, page_id)

    @classmethod
    def blank(cls, width: float = 1920, height: float = 1080) -> "CanvasDocument":
        """Create an empty document with a fresh document and page ID."""
        return cls(uuid4(), CanvasPage(uuid4(), width, height))
