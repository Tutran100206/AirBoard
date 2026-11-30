"""Phase 6 project boundaries and realistic filesystem failure cases."""

import json
from dataclasses import replace
from uuid import uuid4

import pytest

from airboard.application.projects import ProjectConflictError, ProjectError
from airboard.domain.canvas import CanvasDocument, CanvasPage, InkStyle, ObjectKind, Stroke
from airboard.domain.geometry import Point
from airboard.infrastructure import project_files
from airboard.infrastructure.project_files import JsonProjectStore, decode_project, encode_project


def sample_board() -> CanvasDocument:
    page = CanvasPage(
        uuid4(),
        480,
        270,
        (12, 20, 30, 0),
        (
            Stroke(
                uuid4(),
                InkStyle((100, 20, 30, 128), 4),
                (Point(12, 9), Point(80, 80)),
                ObjectKind.LINE,
            ),
        ),
        "Ink",
    )
    return CanvasDocument.from_pages(uuid4(), (CanvasPage(uuid4(), 320, 240), page), page.id)


def test_project_round_trips_named_pages_and_active_page(tmp_path):
    board = sample_board()
    store = JsonProjectStore()
    path = tmp_path / "exam.airboard"
    token = store.save(path, board, None)
    assert store.load(path).document == board
    assert store.load(path).revision == token
    raw = json.loads(path.read_bytes())
    assert raw["schema_version"] == 1
    assert raw["active_page_id"] == str(board.page.id)
    assert "history" not in raw and "camera" not in raw


@pytest.mark.parametrize(
    "fault", ["version", "duplicate", "coordinate", "page_id", "unknown", "depth"]
)
def test_untrusted_project_rejects_malformed_values(fault):
    raw = json.loads(encode_project(sample_board()))
    if fault == "version":
        raw["schema_version"] = 2
    elif fault == "duplicate":
        raw["pages"][0]["id"] = raw["pages"][1]["id"]
    elif fault == "coordinate":
        raw["pages"][1]["objects"][0]["points"][0][0] = float("nan")
    elif fault == "page_id":
        raw["active_page_id"] = str(uuid4())
    elif fault == "unknown":
        raw["pages"][0]["script"] = "ignored by no supported schema"
    else:
        with pytest.raises(ProjectError):
            decode_project(b"[" * 5000 + b"]" * 5000)
        return
    with pytest.raises(ProjectError):
        decode_project(json.dumps(raw).encode())


def test_save_conflicts_and_failed_replace_leave_original_intact(tmp_path, monkeypatch):
    store = JsonProjectStore()
    path = tmp_path / "board.airboard"
    board = sample_board()
    token = store.save(path, board, None)
    before = path.read_bytes()
    with pytest.raises(ProjectConflictError):
        store.save(path, CanvasDocument.blank(), None)
    path.write_bytes(before + b" ")
    with pytest.raises(ProjectConflictError):
        store.save(path, board, token)
    token = store.revision(path)

    def deny(source, destination):
        raise PermissionError("replace denied")

    monkeypatch.setattr(project_files.os, "replace", deny)
    with pytest.raises(ProjectError):
        store.save(path, replace(board, page=replace(board.page, name="After")), token)
    assert path.read_bytes() == before + b" "
    assert list(tmp_path.iterdir()) == [path]


def test_load_bounds_and_duplicate_keys(tmp_path, monkeypatch):
    path = tmp_path / "too-large.airboard"
    monkeypatch.setattr(project_files, "MAX_PROJECT_BYTES", 16)
    path.write_bytes(b"x" * 32)
    with pytest.raises(ProjectError, match="size"):
        JsonProjectStore().load(path)
    with pytest.raises(ProjectError):
        decode_project(b'{"x": 0,"x": 1}')
