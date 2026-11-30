"""Measure Qt redraw when zoomed into the generated Phase 3 dense page."""

import json
import os
from time import perf_counter_ns

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.domain.commands import CommandManager
from airboard.presentation.canvas_widget import CanvasWidget
from benchmarks.drawing_baseline import fixture, statistics


def main():
    """Report synchronous grab time at high zoom and verify the visible page."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    drawing = DrawingSession(CommandManager(fixture()))
    canvas = CanvasWidget(drawing)
    canvas.resize(1000, 600)
    canvas.ensurePolished()
    canvas.winId()
    canvas.zoom_by(8, QPointF(400, 240))
    image = canvas.grab().toImage()
    if image.isNull() or image.pixelColor(400, 240) == canvas._surface:
        raise RuntimeError("The zoomed benchmark page did not render.")
    results = []
    for _ in range(15):
        start = perf_counter_ns()
        canvas.grab()
        results.append((perf_counter_ns() - start) / 1e6)
    print(json.dumps(statistics(results), indent=2))
    canvas.close()
    app.processEvents()


if __name__ == "__main__":
    main()
