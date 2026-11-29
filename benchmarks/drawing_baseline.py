"""Measure headless Phase 3 drawing work with deterministic vector input on CPython.

Run from the workspace: python -m benchmarks.drawing_baseline
"""

import hashlib
import json
import platform
import tracemalloc
from collections.abc import Callable
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from uuid import UUID

from airboard.application.drawing import DrawingSession
from airboard.domain.canvas import CanvasDocument, CanvasPage, InkStyle, Stroke
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = 100
ROWS = 50
POINTS_PER_STROKE = 24
STYLE = InkStyle((23, 47, 89, 255), 4)


def fixture() -> CanvasDocument:
    """Build a regular grid whose swept-row hit count is predictable."""
    strokes = tuple(
        Stroke(
            UUID(int=3 + row * COLUMNS + column),
            STYLE,
            tuple(
                Point(20 * column + lane * 0.7, 20 * row + 5 + lane % 2)
                for lane in range(POINTS_PER_STROKE)
            ),
        )
        for row in range(ROWS)
        for column in range(COLUMNS)
    )
    return CanvasDocument(UUID(int=1), CanvasPage(UUID(int=2), 2048, 1200, strokes=strokes))


def timed(operation: Callable[[], object], samples: list[float]) -> None:
    started = perf_counter_ns()
    operation()
    samples.append((perf_counter_ns() - started) / 1e6)


def statistics(samples: list[float]) -> dict[str, float | int]:
    ordered = sorted(samples)
    return {
        "count": len(samples),
        "p50_ms": ordered[ceil(0.50 * len(samples)) - 1],
        "p95_ms": ordered[ceil(0.95 * len(samples)) - 1],
        "max_ms": ordered[-1],
    }


def drawing_run(document: CanvasDocument) -> dict[str, object]:
    drawing = DrawingSession(CommandManager(document), lambda: UUID(int=100_000))
    results: dict[str, list[float]] = {
        name: []
        for name in (
            "pen_sample",
            "pen_commit",
            "eraser_sample",
            "erase_commit",
            "erase_undo",
            "erase_redo",
            "clear_commit",
            "clear_undo",
            "clear_redo",
        )
    }
    started, cpu_started = perf_counter_ns(), process_time_ns()
    pen = drawing.begin_pen(Point(1, 1100), STYLE)
    for index in range(2000):
        point = Point(index + 1, 1100 + index % 5)
        timed(lambda point=point: drawing.update(pen, point), results["pen_sample"])
    timed(lambda: drawing.finish(pen), results["pen_commit"])
    if not drawing.undo() or drawing.document != document:
        raise RuntimeError("Pen benchmark failed round-trip validation.")

    for row in range(5):
        y = 20 * row + 5
        eraser = drawing.begin_eraser(Point(0, y), 3)
        for x in range(10, 2001, 10):
            point = Point(x, y)
            timed(
                lambda eraser=eraser, point=point: drawing.update(eraser, point),
                results["eraser_sample"],
            )
        timed(lambda eraser=eraser: drawing.finish(eraser), results["erase_commit"])
        if len(drawing.document.page.strokes) != COLUMNS * (ROWS - 1):
            raise RuntimeError("Eraser workload did not remove exactly one row.")
        timed(drawing.undo, results["erase_undo"])
        timed(drawing.redo, results["erase_redo"])
        if not drawing.undo() or drawing.document != document:
            raise RuntimeError("Eraser benchmark failed round-trip validation.")

    for _ in range(5):
        request = drawing.request_clear()
        if request is None:
            raise RuntimeError("Clear could not prepare confirmation.")
        timed(lambda request=request: drawing.confirm_clear(request), results["clear_commit"])
        timed(drawing.undo, results["clear_undo"])
        timed(drawing.redo, results["clear_redo"])
        if drawing.document.page.strokes or not drawing.undo() or drawing.document != document:
            raise RuntimeError("Clear benchmark failed round-trip validation.")

    wall_ns = perf_counter_ns() - started
    return {
        "timing": {name: statistics(samples) for name, samples in results.items()},
        "wall_seconds": wall_ns / 1e9,
        "cpu_percent_one_core": (process_time_ns() - cpu_started) * 100 / wall_ns,
    }


def allocation_probe(document: CanvasDocument) -> dict[str, int]:
    """Measure incremental traced Python bytes; the fixture predates tracing."""
    tracemalloc.start()
    try:
        history = CommandManager(document)
        drawing = DrawingSession(history)
        for _ in range(20):
            request = drawing.request_clear()
            if request is None or not drawing.confirm_clear(request) or not drawing.undo():
                raise RuntimeError("Allocation workload failed to restore the original page.")
        current, peak = tracemalloc.get_traced_memory()
        return {
            "clear_undo_cycles": 20,
            "python_traced_current_bytes": current,
            "python_traced_peak_bytes": peak,
            "history_estimated_bytes": drawing.history.estimated_bytes,
        }
    finally:
        tracemalloc.stop()


def source_digest() -> str:
    digest = hashlib.sha256()
    for path in (
        Path(__file__).resolve(),
        ROOT / "src/airboard/application/drawing.py",
        ROOT / "src/airboard/domain/canvas.py",
        ROOT / "src/airboard/domain/commands.py",
        ROOT / "src/airboard/domain/geometry.py",
    ):
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def main() -> None:
    document = fixture()
    drawing_run(document)  # Warm Python code and validate the fixture before sampling.
    evidence = {
        "captured_utc": datetime.now(UTC).isoformat(),
        "system": platform.platform(),
        "cpu": platform.processor(),
        "python": platform.python_version(),
        "tested_source_sha256": source_digest(),
        "fixture_strokes": len(document.page.strokes),
        "fixture_samples": document.page.sample_count,
        "runs": [drawing_run(document) for _ in range(3)],
        "separate_allocation_probe": allocation_probe(document),
        "limitations": [
            "Headless vector operations only",
            "No renderer, vision, Qt, device or display timing",
            "Traced incremental allocations, not process RSS or a long-run growth test",
        ],
    }
    path = ROOT / "benchmarks/results/phase3-drawing.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
