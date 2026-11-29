"""Generated landmarks through the spawned worker, Qt board and real canvas paint."""

import json
import multiprocessing
import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns, sleep

from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import SessionState, VisionSession
from airboard.domain.canvas import CanvasDocument
from airboard.domain.commands import CommandManager
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.infrastructure.vision_worker import ProcessWorker, run_worker
from airboard.presentation.whiteboard_window import WhiteboardWindow
from benchmarks.vision_baseline import SETTINGS, SyntheticCamera, SyntheticTracker

ROOT = Path(__file__).resolve().parents[1]


class MovingHand(SyntheticTracker):
    """Shift the generated wrist and landmarks gradually within each pinch."""

    def detect(self, frame):
        hands = super().detect(frame)
        if not hands:
            return hands
        (hand,) = hands
        offset = max(0, frame.sequence % 45 - 15) * 0.006
        return (
            replace(
                hand,
                landmarks=tuple(replace(point, x=point.x + offset) for point in hand.landmarks),
            ),
        )


def replay_entry(channels, generation, camera, settings, model_path):
    import cv2

    cv2.getBuildInformation()
    run_worker(channels, generation, settings, camera.mirror, SyntheticCamera, MovingHand)


def run(app: QApplication) -> dict[str, object]:
    settings = SettingsSession(
        JsonSettingsStore(ROOT / ".tmp/mvp-replay-settings.json", load_defaults())
    )
    drawing = DrawingSession(CommandManager(CanvasDocument.blank()))
    sessions = []

    def factory(_device, _mirror):
        session = VisionSession(
            lambda gen: ProcessWorker(gen, settings.settings.camera, SETTINGS, ROOT, replay_entry),
            perf_counter_ns,
            SETTINGS,
        )
        sessions.append(session)
        return session

    window = WhiteboardWindow(drawing, settings, factory, gesture_settings=SETTINGS)
    window.resize(900, 620)
    window.show()
    window.activateWindow()
    app.processEvents()
    panel = window.camera_panel
    assert panel is not None
    panel.start_button.click()
    session = sessions[-1]
    try:
        started = perf_counter_ns()
        deadline = started + 9_000_000_000
        while perf_counter_ns() < deadline:
            app.processEvents()
            if session.state in (SessionState.ERROR, SessionState.RETRY):
                raise RuntimeError(session.message)
            sleep(0.003)
        strokes = drawing.document.page.strokes
        if len(strokes) < 2 or not all(len(item.points) > 1 for item in strokes):
            raise RuntimeError("Generated hand motion did not produce independent strokes.")
        return {
            "committed_strokes": len(strokes),
            "draw_motion_capture_to_paint": window.canvas.gesture_measurements(),
        }
    finally:
        # The generated board is ephemeral. Use the event-loop-exit cleanup path.
        window.cleanup()
        window.close()
        app.processEvents()


def main() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    (ROOT / ".tmp").mkdir(exist_ok=True)
    app = QApplication([])
    evidence = {
        "captured_utc": datetime.now(UTC).isoformat(),
        "qt_platform": app.platformName(),
        "input": "Generated frames and landmarks at 30 Hz. No physical camera or SDK inference.",
        "runs": [run(app) for _ in range(3)],
        "limits": "Capture return to Qt canvas paint completion, including cursor and drawing. "
        "Excludes display scanout.",
    }
    path = ROOT / "benchmarks/results/phase5-replay.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
