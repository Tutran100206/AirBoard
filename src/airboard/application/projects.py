"""Immutable project and image-export contracts for the desktop owner."""

from dataclasses import dataclass
from enum import StrEnum
from math import ceil
from pathlib import Path
from typing import Protocol

from airboard.domain.canvas import CanvasDocument, CanvasPage


class ProjectError(ValueError):
    """A project or image could not be read or written safely."""


class ProjectConflictError(ProjectError):
    """The chosen file changed before an authorized write."""


@dataclass(frozen=True, slots=True)
class FileRevision:
    """Identity and modification attributes belonging to one opened file."""

    device: int
    file_id: int
    size: int
    modified_ns: int


@dataclass(frozen=True, slots=True)
class LoadedProject:
    """Validated snapshot and its backing file revision."""

    document: CanvasDocument
    revision: FileRevision


class ImageFormat(StrEnum):
    """Supported raster export formats."""

    PNG = "PNG"
    JPEG = "JPEG"


@dataclass(frozen=True, slots=True)
class ExportImage:
    """Bounded rendering options for a committed page."""

    page: CanvasPage
    format: ImageFormat
    scale: int
    include_background: bool

    def __post_init__(self) -> None:
        if type(self.scale) is not int or not 1 <= self.scale <= 4:
            raise ProjectError("Export scale must be between 1x and 4x.")
        if not isinstance(self.format, ImageFormat) or type(self.include_background) is not bool:
            raise ProjectError("Invalid export options.")
        width, height = self.size
        if max(width, height) > 8192 or width * height > 16_000_000:
            raise ProjectError("Export is too large. Select a smaller scale.")

    @property
    def size(self) -> tuple[int, int]:
        """Raster size in pixels including fractional page extents."""
        return ceil(self.page.width * self.scale), ceil(self.page.height * self.scale)


class ProjectStore(Protocol):
    """Local storage port. Revision None authorizes creation only."""

    def revision(self, path: Path) -> FileRevision | None: ...

    def load(self, path: Path) -> LoadedProject: ...

    def save(
        self, path: Path, document: CanvasDocument, expected: FileRevision | None
    ) -> FileRevision: ...

    def save_image(self, path: Path, image: bytes, expected: FileRevision | None) -> None: ...


class Rasterizer(Protocol):
    """Encode a page snapshot independently of any live widget state."""

    def __call__(self, image: ExportImage, /) -> bytes: ...
