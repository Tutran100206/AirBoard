"""Bounded UTF-8 JSON projects and guarded atomic file replacement."""

import json
import logging
import os
import stat
import tempfile
from pathlib import Path
from typing import cast
from uuid import UUID

from airboard.application.projects import (
    FileRevision,
    LoadedProject,
    ProjectConflictError,
    ProjectError,
)
from airboard.domain.canvas import (
    MAX_DOCUMENT_OBJECTS,
    MAX_DOCUMENT_POINTS,
    MAX_PAGE_POINTS,
    MAX_PAGES,
    MAX_STROKE_POINTS,
    MAX_STROKES,
    CanvasDocument,
    CanvasPage,
    InkStyle,
    ObjectKind,
    Stroke,
)
from airboard.domain.geometry import Point, finite
from airboard.infrastructure.configuration import _reject_constant, _unique_object

MAX_PROJECT_BYTES = 64 * 1024**2
SCHEMA_VERSION = 1


def _fields(value: object, names: str) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise ValueError("Project fields do not match the schema.")
    return cast(dict[str, object], value)


def _array(value: object, minimum: int, maximum: int) -> list[object]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError("Invalid project array length.")
    return cast(list[object], value)


def _identifier(value: object) -> UUID:
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError("Invalid project ID.")
    identifier = UUID(value)
    if str(identifier) != value.lower():
        raise ValueError("Invalid project ID.")
    return identifier


def _number(value: object) -> float:
    if type(value) not in (int, float) or not finite(cast(float, value)):
        raise ValueError("Invalid project number.")
    return cast(float, value)


def _color(value: object) -> tuple[int, int, int, int]:
    channels = _array(value, 4, 4)
    if any(type(channel) is not int or not 0 <= channel <= 255 for channel in channels):
        raise ValueError("Invalid project color.")
    return cast(tuple[int, int, int, int], tuple(channels))


def _point(value: object) -> Point:
    x, y = _array(value, 2, 2)
    return Point(_number(x), _number(y))


def encode_project(document: CanvasDocument) -> bytes:
    """Write a versioned snapshot containing ordered pages and vector outlines."""
    data = {
        "schema_version": SCHEMA_VERSION,
        "document_id": str(document.id),
        "active_page_id": str(document.page.id),
        "pages": [
            {
                "id": str(page.id),
                "name": page.name,
                "width": page.width,
                "height": page.height,
                "background": page.background,
                "objects": [
                    {
                        "id": str(stroke.id),
                        "kind": stroke.kind.value,
                        "rgba": stroke.style.rgba,
                        "width": stroke.style.width,
                        "points": [(point.x, point.y) for point in stroke.points],
                    }
                    for stroke in page.strokes
                ],
            }
            for page in document.pages
        ],
    }
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )
    if len(raw) > MAX_PROJECT_BYTES:
        raise ProjectError("Project exceeds the 64 MiB size limit.")
    return raw


def decode_project(raw: bytes) -> CanvasDocument:
    """Validate a complete candidate before the caller may replace its document."""
    if len(raw) > MAX_PROJECT_BYTES:
        raise ProjectError("Project exceeds the 64 MiB size limit.")
    try:
        value: object = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
        fields = _fields(value, "schema_version document_id active_page_id pages")
        version = fields["schema_version"]
        if type(version) is not int or version != SCHEMA_VERSION:
            raise ProjectError("Unsupported AirBoard project version.")
        pages = []
        objects, samples = 0, 0
        for page_value in _array(fields["pages"], 1, MAX_PAGES):
            page = _fields(page_value, "id name width height background objects")
            strokes = []
            page_samples = 0
            values = _array(page["objects"], 0, min(MAX_STROKES, MAX_DOCUMENT_OBJECTS - objects))
            objects += len(values)
            for stroke_value in values:
                stroke = _fields(stroke_value, "id kind rgba width points")
                kind = stroke["kind"]
                if not isinstance(kind, str):
                    raise ValueError("Invalid project object kind.")
                points = _array(
                    stroke["points"],
                    1,
                    min(
                        MAX_STROKE_POINTS,
                        MAX_PAGE_POINTS - page_samples,
                        MAX_DOCUMENT_POINTS - samples,
                    ),
                )
                page_samples += len(points)
                samples += len(points)
                strokes.append(
                    Stroke(
                        _identifier(stroke["id"]),
                        InkStyle(_color(stroke["rgba"]), _number(stroke["width"])),
                        tuple(map(_point, points)),
                        ObjectKind(kind),
                    )
                )
            name = page["name"]
            if not isinstance(name, str):
                raise ValueError("Invalid page name.")
            pages.append(
                CanvasPage(
                    _identifier(page["id"]),
                    _number(page["width"]),
                    _number(page["height"]),
                    _color(page["background"]),
                    tuple(strokes),
                    name,
                )
            )
        return CanvasDocument.from_pages(
            _identifier(fields["document_id"]), tuple(pages), _identifier(fields["active_page_id"])
        )
    except ProjectError:
        raise
    except (ValueError, TypeError, RecursionError) as error:
        raise ProjectError("Invalid or damaged AirBoard project.") from error


def _revision(info: os.stat_result) -> FileRevision:
    if not stat.S_ISREG(info.st_mode):
        raise ProjectError("Select a regular file.")
    return FileRevision(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


class JsonProjectStore:
    """Keep an existing file intact on failures and detect stale write consent."""

    def revision(self, path: Path) -> FileRevision | None:
        try:
            return _revision(path.stat(follow_symlinks=False))
        except FileNotFoundError:
            return None
        except OSError as error:
            raise ProjectError("Cannot inspect the selected file.") from error

    def load(self, path: Path) -> LoadedProject:
        try:
            expected = self.revision(path)
            with path.open("rb") as stream:
                current = _revision(os.fstat(stream.fileno()))
                if current != expected:
                    raise ProjectConflictError("The project changed while opening.")
                if current.size > MAX_PROJECT_BYTES:
                    raise ProjectError("Project exceeds the 64 MiB size limit.")
                raw = stream.read(MAX_PROJECT_BYTES + 1)
                if _revision(os.fstat(stream.fileno())) != current:
                    raise ProjectConflictError("The project changed while opening.")
            return LoadedProject(decode_project(raw), current)
        except OSError as error:
            raise ProjectError("Cannot open this project. Check path and permissions.") from error

    def save(
        self, path: Path, document: CanvasDocument, expected: FileRevision | None
    ) -> FileRevision:
        return self._write(path, encode_project(document), expected)

    def save_image(self, path: Path, image: bytes, expected: FileRevision | None) -> None:
        self._write(path, image, expected)

    def _write(self, path: Path, raw: bytes, expected: FileRevision | None) -> FileRevision:
        temporary: Path | None = None
        try:
            if self.revision(path) != expected:
                raise ProjectConflictError("The destination changed. Select it again to overwrite.")
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=path.parent, prefix=".airboard-", suffix=".tmp", delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
                saved = _revision(os.fstat(stream.fileno()))
            if self.revision(path) != expected:
                raise ProjectConflictError("The destination changed while saving.")
            if expected is not None:
                os.replace(temporary, path)
            elif os.name == "nt":
                os.rename(temporary, path)
            else:
                os.link(temporary, path)
            return saved
        except FileExistsError as error:
            raise ProjectConflictError("The destination already exists.") from error
        except OSError as error:
            raise ProjectError(
                "Cannot write the file. Check permissions and free space."
            ) from error
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    logging.getLogger("airboard").warning("project.temporary_cleanup_failed")
