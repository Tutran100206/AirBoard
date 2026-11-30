"""Exercise a fixed-size Qt board and spawned vision worker for a sustained run."""

import argparse
import hashlib
import json
import multiprocessing
import os
import platform
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import SessionState, VisionSession
from airboard.domain.commands import CommandManager, HistoryLimits
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.infrastructure.vision_worker import ProcessWorker
from airboard.presentation.whiteboard_window import WhiteboardWindow
from benchmarks.drawing_baseline import fixture
from benchmarks.mvp_replay import replay_entry
from benchmarks.vision_baseline import CAMERA, SETTINGS, resources

ROOT = Path(__file__).resolve().parents[1]
NS = 1_000_000_000
FIXTURE_OBJECTS = 200
CYCLE_SECONDS = 5


def cycle_board(window, drawing, baseline):
    """Check Clear/Undo and remove added strokes before the next fixed-size cycle."""
    window._finish_input()
    previous = drawing.document
    added = len(previous.page.strokes) - len(baseline.page.strokes)
    if added < 0:
        raise RuntimeError("The fixed board lost objects.")
    request = drawing.request_clear()
    if request is None or not drawing.confirm_clear(request) or drawing.document.page.strokes:
        raise RuntimeError("Scheduled Clear failed.")
    window._refresh_document()
    window.canvas.repaint()
    if not drawing.undo() or drawing.document != previous:
        raise RuntimeError("Undo Clear did not restore the exact board.")
    for _ in range(added):
        if not drawing.undo():
            raise RuntimeError("Undo of generated ink failed.")
    if drawing.document != baseline:
        raise RuntimeError("The cycle did not restore the fixed document.")
    window._refresh_document()
    return added


def measure(app, seconds, warmup, interval, workspace):
    """Sample both working sets and CPU after a declared warmup."""
    dense = fixture()
    baseline = replace(
        dense, page=replace(dense.page, strokes=dense.page.strokes[:FIXTURE_OBJECTS])
    )
    limits = HistoryLimits()
    drawing = DrawingSession(CommandManager(baseline, limits))
    settings = SettingsSession(JsonSettingsStore(workspace / "settings.json", load_defaults()))
    session = VisionSession(
        lambda generation: ProcessWorker(generation, CAMERA, SETTINGS, ROOT, replay_entry),
        perf_counter_ns,
        SETTINGS,
    )
    window = WhiteboardWindow(drawing, settings, lambda *_: session, gesture_settings=SETTINGS)
    window.resize(900, 620)
    window.show()
    window.activateWindow()
    app.processEvents()
    panel = window.camera_panel
    assert panel is not None
    panel.start_button.click()
    samples = []
    cycles = strokes = 0
    first_cpu = None
    worker = None

    def pump():
        app.processEvents()
        if session.state not in (SessionState.STARTING, SessionState.RUNNING):
            raise RuntimeError(session.message)
        sleep(0.004)

    try:
        startup_deadline = perf_counter_ns() + 12 * NS
        while session.state == SessionState.STARTING and perf_counter_ns() < startup_deadline:
            pump()
        if not window.isActiveWindow() or session.state != SessionState.RUNNING:
            raise RuntimeError(f"Qt/vision startup failed: {session.message}")
        (worker,) = [p for p in multiprocessing.active_children() if p.name == "AirBoard vision"]
        if worker.pid is None:
            raise RuntimeError("Worker has no Windows process handle.")
        origin = perf_counter_ns()
        start = origin + warmup * NS
        deadline = start + seconds * NS
        next_cycle, next_sample = origin + CYCLE_SECONDS * NS, start
        paint_baseline = 0
        while True:
            pump()
            now = perf_counter_ns()
            if now >= next_cycle:
                newly_drawn = cycle_board(window, drawing, baseline)
                if now >= start:
                    cycles += 1
                    strokes += newly_drawn
                next_cycle += CYCLE_SECONDS * NS
            if now >= next_sample or now >= deadline:
                gui, vision = resources(os.getpid()), resources(worker.pid)
                if first_cpu is None:
                    first_cpu = gui[0] + vision[0]
                    paint_baseline = window.canvas._gesture_timing.total
                history = drawing.history
                if (
                    history.undo_count + history.redo_count > limits.max_transactions
                    or history.estimated_bytes > limits.max_bytes
                ):
                    raise RuntimeError("History exceeded its bounds.")
                sample = {
                    "second": round((now - start) / NS, 3),
                    "gui_working_set_bytes": gui[1],
                    "worker_working_set_bytes": vision[1],
                    "process_tree_cpu_seconds": round(gui[0] + vision[0] - first_cpu, 6),
                    "history_transactions": history.undo_count + history.redo_count,
                    "history_estimated_bytes": history.estimated_bytes,
                    "page_objects": len(drawing.document.page.strokes),
                    "gesture_paints": window.canvas._gesture_timing.total - paint_baseline,
                }
                samples.append(sample)
                print(json.dumps(sample), flush=True)
                next_sample += interval * NS
            if now >= deadline:
                break
        if strokes <= 0 or samples[-1]["gesture_paints"] <= 0:
            raise RuntimeError("Generated input never painted committed drawing.")
        return {
            "clear_undo_cycles": cycles,
            "committed_gesture_strokes_undone": strokes,
            "recent_gesture_paint": window.canvas.gesture_measurements(),
            "samples": samples,
        }
    finally:
        window.cleanup()
        drawing.mark_saved(drawing.history.revision)
        window.close()
        app.processEvents()
        if worker is not None and worker in multiprocessing.active_children():
            raise RuntimeError("Vision worker remained active after board cleanup.")


def main():
    """Write only aggregate measurements in the workspace's ignored scratch area."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=3600)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    if args.seconds < 10 or args.warmup < 5 or not 1 <= args.interval <= args.seconds:
        parser.error("Require at least 10 seconds, 5 seconds of warmup, and a valid interval.")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["MPLCONFIGDIR"] = str(ROOT / ".cache/matplotlib")
    started = datetime.now(UTC)
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    app = QApplication([])
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    with TemporaryDirectory(prefix="phase7-stress-", dir=scratch) as workspace:
        result = measure(app, args.seconds, args.warmup, args.interval, Path(workspace))
    evidence = {
        "started_utc": started.isoformat(),
        "base_revision": revision,
        "harness_sha256": digest,
        "system": platform.platform(),
        "python": platform.python_version(),
        "qt_platform": app.platformName(),
        "warmup_seconds": args.warmup,
        "target_seconds": args.seconds,
        "fixture_objects": FIXTURE_OBJECTS,
        "generated_frame_rate": CAMERA.fps,
        "worker_reaped": True,
        **result,
    }
    path = scratch / f"phase7-stress-{args.seconds}-{revision[:8]}.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(path, flush=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
