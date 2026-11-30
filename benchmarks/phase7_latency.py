"""Measure Windows webcam or local image replay through the CPU SDK and Qt."""

import argparse
import hashlib
import json
import multiprocessing
import os
import platform
import subprocess
from collections import Counter
from datetime import UTC, datetime
from functools import partial
from importlib.metadata import version
from math import ceil, cos, pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import Frame, SessionState, VisionSession
from airboard.domain.canvas import CanvasDocument
from airboard.domain.commands import CommandManager
from airboard.domain.vision import VisionSettings
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.infrastructure.vision_adapters import MediaPipeTracker
from airboard.infrastructure.vision_worker import ProcessWorker, run_worker
from airboard.presentation.whiteboard_window import WhiteboardWindow
from benchmarks.vision_baseline import CAMERA, ROOT, SyntheticCamera, resource_delta, resources

MODEL = ROOT / "assets/models/hand_landmarker.task"
WIDTH, HEIGHT = CAMERA.width, CAMERA.height
NS = 1_000_000_000


class ReplayCamera(SyntheticCamera):
    """Play two local approved fixture images and blank loss intervals at 30 Hz."""

    def __init__(self, fixtures):
        import cv2
        import numpy as np

        def center(name):
            source = cv2.imread(str(fixtures / name))
            if source is None:
                raise ValueError(f"Missing local replay fixture {name}.")
            height, width = source.shape[:2]
            scale = 340 / max(height, width)
            image = cv2.resize(source, (round(width * scale), round(height * scale)))
            ih, iw = image.shape[:2]
            x, y = (WIDTH - iw) // 2, (HEIGHT - ih) // 2
            canvas = np.full((HEIGHT, WIDTH, 3), 128, dtype=np.uint8)
            canvas[y : y + ih, x : x + iw] = image
            return canvas

        def shift(image, x, y):
            transform = np.float32([[1, 0, x], [0, 1, y]])
            return cv2.warpAffine(
                image, transform, (WIDTH, HEIGHT), borderValue=(128, 128, 128)
            ).tobytes()

        index = center("pointing_up.jpg")
        pinch = shift(center("okay-a.jpg"), 40, 88)
        loop = [
            shift(index, round(65 * sin(k * pi / 30)), round(40 - 40 * cos(k * pi / 30)))
            for k in range(60)
        ]
        blank = bytes([128]) * (WIDTH * HEIGHT * 3)
        self.frames = (index.tobytes(),) * 10 + (pinch,) * 10 + (index.tobytes(),) * 22
        self.frames += (*loop, *((pinch,) * 10), *((index.tobytes(),) * 20), *((blank,) * 6))
        super().__init__()

    def read(self):
        frame = super().read()
        return Frame(
            frame.sequence,
            frame.captured_ns,
            WIDTH,
            HEIGHT,
            self.frames[(frame.sequence - 1) % len(self.frames)],
        )


def replay_entry(channels, generation, camera, settings, model_path, *, fixtures):
    """Use the same real SDK adapter and ordered channels as the webcam."""
    run_worker(
        channels,
        generation,
        settings,
        camera.mirror,
        partial(ReplayCamera, fixtures),
        lambda: MediaPipeTracker(model_path, settings),
        pointer_only=True,
    )


class Samples:
    """Measure a single timed run with an explicit bound and nearest-rank tails."""

    def __init__(self, maximum):
        self.values = []
        self.maximum = maximum

    def add(self, stamp, milliseconds):
        if len(self.values) >= self.maximum:
            raise RuntimeError("Benchmark sample budget exceeded.")
        self.values.append((stamp, milliseconds))

    def snapshot(self):
        if not self.values:
            return {"count": 0, "fps": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0}
        count = len(self.values)
        elapsed = (self.values[-1][0] - self.values[0][0]) / NS
        ranked = sorted(value for _, value in self.values)
        return {
            "count": count,
            "fps": (count - 1) / elapsed if elapsed else 0.0,
            **{f"p{p}_ms": ranked[ceil(p / 100 * count) - 1] for p in (50, 95, 99)},
        }


class CanvasSamples(Samples):
    """Keep separate latency distributions for cursor paint and moving accepted ink."""

    def __init__(self, maximum, drawing, accepting):
        super().__init__(maximum)
        self.moving = Samples(maximum)
        self.drawing, self.accepting = drawing, accepting
        self.last_ink = None

    def add(self, stamp, milliseconds):
        ink = self.drawing.preview.ink
        tip = None if ink is None else (ink.id, ink.points[-1])
        if self.accepting():
            super().add(stamp, milliseconds)
            if (
                tip is not None
                and self.last_ink is not None
                and tip[0] == self.last_ink[0]
                and tip[1] != self.last_ink[1]
            ):
                self.moving.add(stamp, milliseconds)
        self.last_ink = tip


def measure(app, args, workspace):
    """Run one calibration/warmup and a complete timed series without image retention."""
    tuning = VisionSettings()
    entry = partial(replay_entry, fixtures=args.fixtures) if args.source == "replay" else None
    session = VisionSession(
        lambda generation: ProcessWorker(
            generation, CAMERA, tuning, MODEL, entry, pointer_only=True
        ),
        perf_counter_ns,
        tuning,
    )
    settings = SettingsSession(JsonSettingsStore(workspace / "settings.json", load_defaults()))
    drawing = DrawingSession(CommandManager(CanvasDocument.blank()))
    board = WhiteboardWindow(drawing, settings, lambda *_: session, gesture_settings=tuning)
    board.resize(1000, 680)
    board.show()
    board.activateWindow()
    app.processEvents()
    panel = board.camera_panel
    assert panel is not None
    board.camera_button.setChecked(args.preview == "on")
    maximum = args.seconds * 120 + 20
    inference, delivery = Samples(maximum), Samples(maximum)
    start = deadline = 0
    first = last = None
    poses = Counter()

    def accepting():
        return start > 0 and start <= perf_counter_ns() <= deadline

    canvas = CanvasSamples(maximum, drawing, accepting)
    board.canvas._gesture_timing = canvas

    def packets(items):
        nonlocal first, last
        now = perf_counter_ns()
        if start > 0 and start <= now <= deadline:
            for packet in items:
                first = first or packet
                last = packet
                poses[packet.pose.value] += 1
                inference.add(packet.completed_ns, packet.inference_ns / 1e6)
                delivery.add(packet.captured_ns, (now - packet.captured_ns) / 1e6)
        board._consume_gestures(items)

    panel._on_packets = packets
    panel.start_button.click()
    worker = None
    try:
        startup_limit = perf_counter_ns() + 12 * NS
        while session.state == SessionState.STARTING and perf_counter_ns() < startup_limit:
            app.processEvents()
            sleep(0.003)
        if session.state != SessionState.RUNNING or not board.isActiveWindow():
            raise RuntimeError(f"Qt/vision startup failed: {session.message}")
        (worker,) = [p for p in multiprocessing.active_children() if p.name == "AirBoard vision"]
        if worker.pid is None:
            raise RuntimeError("Vision worker PID is missing.")
        warmup_end = perf_counter_ns() + args.warmup * NS
        while perf_counter_ns() < warmup_end:
            app.processEvents()
            if session.state != SessionState.RUNNING:
                raise RuntimeError(session.message)
            sleep(0.003)
        before = (resources(os.getpid()), resources(worker.pid))
        preview_before = panel._preview_timing.total
        coalesced_before = board.canvas._paint_coalesced
        start = perf_counter_ns()
        deadline = start + args.seconds * NS
        while perf_counter_ns() < deadline:
            app.processEvents()
            if session.state != SessionState.RUNNING:
                raise RuntimeError(session.message)
            sleep(0.003)
        elapsed = (perf_counter_ns() - start) / NS
        after = (resources(os.getpid()), resources(worker.pid))
        if first is None or last is None or last.captured_ns <= first.captured_ns:
            raise RuntimeError("Insufficient timed camera packets.")
        strokes = sum(len(stroke.points) > 2 for stroke in drawing.document.page.strokes)
        if args.source == "replay" and (strokes < 2 or not canvas.moving.values):
            raise RuntimeError("Replay did not create moving pen strokes with the real SDK.")
        return {
            "sample_seconds": elapsed,
            "capture_fps": (last.frame_id - first.frame_id)
            * NS
            / (last.captured_ns - first.captured_ns),
            "inference": inference.snapshot(),
            "capture_return_to_consumer": delivery.snapshot(),
            "capture_return_to_cursor_paint": canvas.snapshot(),
            "capture_return_to_moving_ink_paint": canvas.moving.snapshot(),
            "preview_updates_per_second": (panel._preview_timing.total - preview_before) / elapsed,
            "dropped_capture_frames": last.dropped_frames - first.dropped_frames,
            "ordered_packet_gaps": last.sequence - first.sequence + 1 - len(delivery.values),
            "coalesced_gesture_paints": board.canvas._paint_coalesced - coalesced_before,
            "pose_counts": dict(poses),
            "committed_moving_strokes_including_warmup": strokes,
            "gui_resources": resource_delta(before[0], after[0], elapsed),
            "worker_resources": resource_delta(before[1], after[1], elapsed),
        }
    finally:
        board.cleanup()
        drawing.mark_saved(drawing.history.revision)
        board.close()
        app.processEvents()
        if worker is not None and worker in multiprocessing.active_children():
            raise RuntimeError("Vision worker remained alive after cleanup.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("webcam", "replay"), required=True)
    parser.add_argument("--preview", choices=("on", "off"), required=True)
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--seconds", type=int, default=120)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=10)
    args = parser.parse_args()
    if not (8 <= args.seconds <= 180 and 1 <= args.runs <= 6 and 1 <= args.warmup <= 30):
        parser.error("Use 8-180 sample seconds, 1-6 runs, and 1-30 warmup seconds.")
    if args.source == "replay":
        if args.fixtures is None or not args.fixtures.resolve().is_relative_to(ROOT / ".tmp"):
            parser.error("Replay needs the two approved sample images in a workspace .tmp folder.")
        args.fixtures = args.fixtures.resolve()
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["MPLCONFIGDIR"] = str(ROOT / ".cache/matplotlib")
    app = QApplication([])
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    started = datetime.now(UTC)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    runs = []
    with TemporaryDirectory(prefix="phase7-latency-", dir=scratch) as opened:
        for _ in range(args.runs):
            runs.append(measure(app, args, Path(opened)))
            print(json.dumps(runs[-1]), flush=True)
    evidence = {
        "started_utc": started.isoformat(),
        "base_revision": revision,
        "harness_sha256": digest,
        "system": platform.platform(),
        "python": platform.python_version(),
        "sdk": version("mediapipe"),
        "model_sha256": hashlib.sha256(MODEL.read_bytes()).hexdigest(),
        "source": args.source,
        "requested_width_height_fps": [WIDTH, HEIGHT, CAMERA.fps],
        "qt_platform": app.platformName(),
        "preview": args.preview,
        "warmup_seconds": args.warmup,
        "worker_reaped_after_each_run": True,
        "runs": runs,
    }
    path = scratch / f"phase7-latency-{args.source}-{args.preview}-{args.seconds}.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(path, flush=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
