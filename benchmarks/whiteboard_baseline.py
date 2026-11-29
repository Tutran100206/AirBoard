"""Measure synchronous Qt canvas painting from generated strokes without camera input."""

import hashlib
import json
import os
import platform
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns

from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.presentation.canvas_widget import CanvasWidget
from benchmarks.drawing_baseline import STYLE, fixture, statistics

ROOT = Path(__file__).resolve().parents[1]


def run(app: QApplication) -> dict[str, object]:
    drawing = DrawingSession(CommandManager(fixture()))
    canvas = CanvasWidget(drawing)
    canvas.resize(1000, 600)
    canvas.ensurePolished()
    canvas.winId()
    dpr = canvas.devicePixelRatioF()
    cold = perf_counter_ns()
    first = canvas.grab()
    cold_ms = (perf_counter_ns() - cold) / 1e6
    if first.isNull():
        raise RuntimeError("Canvas could not paint fixture.")

    active_samples, commit_samples, history_samples = [], [], []
    for stroke_index in range(10):
        epoch = drawing.begin_pen(Point(2, 1100 + stroke_index), STYLE)
        for index in range(1, 11):
            started = perf_counter_ns()
            drawing.update(epoch, Point(30 * index + 2, 1100 + stroke_index))
            canvas.grab()
            active_samples.append((perf_counter_ns() - started) / 1e6)
        started = perf_counter_ns()
        drawing.finish(epoch)
        canvas.grab()
        commit_samples.append((perf_counter_ns() - started) / 1e6)

    for _ in range(3):
        for operation in (drawing.undo, drawing.redo):
            started = perf_counter_ns()
            if not operation():
                raise RuntimeError("History benchmark failed to change the page.")
            canvas.grab()
            history_samples.append((perf_counter_ns() - started) / 1e6)

    if len(drawing.document.page.strokes) != 5010:
        raise RuntimeError("The benchmark did not preserve the expected stroke count.")
    canvas.close()
    app.processEvents()
    return {
        "device_pixel_ratio": dpr,
        "grab_pixel_size": [first.width(), first.height()],
        "cold_page_ms": cold_ms,
        "draft_sample_to_grab": statistics(active_samples),
        "pen_commit_to_grab": statistics(commit_samples),
        "history_edit_to_grab": statistics(history_samples),
    }


def main() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")
    app = QApplication([])
    run(app)  # Warm the Qt paint path before the recorded runs.
    source = (ROOT / "src/airboard/presentation/canvas_widget.py").read_bytes()
    result = {
        "captured_utc": datetime.now(UTC).isoformat(),
        "system": platform.platform(),
        "python": platform.python_version(),
        "qt_platform": app.platformName(),
        "canvas_sha256": hashlib.sha256(source.replace(b"\r\n", b"\n")).hexdigest(),
        "fixture_strokes": 5000,
        "fixture_points": 120000,
        "canvas_logical_size": [1000, 600],
        "runs": [run(app) for _ in range(3)],
        "limitations": [
            "Synchronous QWidget.grab includes a pixmap copy",
            "Generated ink, camera off",
            "No sensor, OS latency or display scanout",
        ],
    }
    path = ROOT / "benchmarks/results/phase4-qt.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
