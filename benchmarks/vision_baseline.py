"""Phase 2 Windows baseline: synthetic worker/Qt and real CPU VIDEO on blank pixels.

Run from the workspace: python -m benchmarks.vision_baseline
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import multiprocessing
import os
import platform
import subprocess
from ctypes import wintypes
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns, sleep

from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QApplication, QLabel

from airboard.application.vision import Frame, SessionState, TimingWindow, VisionSession
from airboard.domain.gesture_state import Action
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import Pose, VisionSettings
from airboard.infrastructure.vision_adapters import MediaPipeTracker
from airboard.infrastructure.vision_worker import ProcessWorker, run_worker
from tests.fixtures.vision import hand

ROOT = Path(__file__).resolve().parents[1]
CAMERA = CameraSettings(0, 640, 480, 30, True)
SETTINGS = VisionSettings()
PIXELS = bytes(CAMERA.width * CAMERA.height * 3)
MODEL = ROOT / "assets/models/hand_landmarker.task"


class SyntheticCamera:
    """Emit immutable black frames on a 30 Hz schedule without device IO."""

    def __init__(self):
        self.origin = perf_counter_ns()
        self.sequence = 0

    def read(self):
        self.sequence += 1
        until = self.origin + self.sequence * 1_000_000_000 // CAMERA.fps
        sleep(max(0, until - perf_counter_ns()) / 1e9)
        return Frame(self.sequence, perf_counter_ns(), CAMERA.width, CAMERA.height, PIXELS)

    def close(self):
        """Synthetic source has no native handles."""


class SyntheticTracker:
    """Alternate neutral, pinch and observed loss on a repeatable sequence."""

    def __init__(self):
        self.index = hand()
        self.pinch = hand(Pose.PINCH, 0.2)

    def detect(self, frame):
        position = frame.sequence % 45
        if position < 15:
            return (self.index,)
        if position < 44:
            return (self.pinch,)
        return ()

    def close(self):
        """Synthetic tracker has no native graph."""


def synthetic_entry(channels, generation, camera, settings, model_path):
    # Real cameras load OpenCV before returning any frame. Match that startup boundary.
    import cv2

    cv2.getBuildInformation()
    run_worker(channels, generation, settings, camera.mirror, SyntheticCamera, SyntheticTracker)


class MemoryCounters(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
        (name, ctypes.c_size_t)
        for name in (
            "peak_rss",
            "rss",
            "peak_paged_pool",
            "paged_pool",
            "peak_nonpaged_pool",
            "nonpaged_pool",
            "pagefile",
            "peak_pagefile",
        )
    ]


def resources(pid):
    """Read process CPU time and working set with Windows native counters."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(MemoryCounters),
        wintypes.DWORD,
    ]
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            raise ctypes.WinError(ctypes.get_last_error())
        memory = MemoryCounters(size=ctypes.sizeof(MemoryCounters))
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size):
            raise ctypes.WinError(ctypes.get_last_error())
        ticks = sum((t.dwHighDateTime << 32) + t.dwLowDateTime for t in times[2:])
        return ticks / 1e7, memory.rss, memory.peak_rss
    finally:
        kernel.CloseHandle(handle)


def resource_delta(before, after, seconds):
    return {
        "cpu_percent_one_core": 100 * (after[0] - before[0]) / seconds,
        "rss_start_bytes": before[1],
        "rss_end_bytes": after[1],
        "lifetime_peak_rss_bytes": after[2],
    }


def synthetic_run(app):
    session = VisionSession(
        lambda generation: ProcessWorker(generation, CAMERA, SETTINGS, MODEL, synthetic_entry),
        perf_counter_ns,
        SETTINGS,
    )
    label = QLabel()
    label.resize(320, 240)
    label.show()
    stage, receive, render = TimingWindow(), TimingWindow(), TimingWindow()
    first = last = None
    begins = ends = 0
    session.start()
    try:
        (worker,) = [p for p in multiprocessing.active_children() if p.name == "AirBoard vision"]
        assert worker.pid is not None
        ready_deadline = perf_counter_ns() + 10_000_000_000
        while session.state == SessionState.STARTING and perf_counter_ns() < ready_deadline:
            session.poll()
            session.preview()
            sleep(0.016)
        if session.state != SessionState.RUNNING:
            raise RuntimeError(session.message)
        start = perf_counter_ns() + 2_000_000_000
        finish = start + 5_000_000_000
        before = None
        while (now := perf_counter_ns()) < finish:
            measuring = now >= start
            if measuring and before is None:
                before = (resources(os.getpid()), resources(worker.pid))
            packets = session.poll()
            if session.state != SessionState.RUNNING:
                raise RuntimeError(session.message)
            received = perf_counter_ns()
            if measuring:
                for packet in packets:
                    first = first or packet
                    last = packet
                    stage.add(packet.completed_ns, (packet.completed_ns - packet.captured_ns) / 1e6)
                    receive.add(packet.completed_ns, (received - packet.captured_ns) / 1e6)
                    begins += packet.interaction.action == Action.BEGIN
                    ends += packet.interaction.action == Action.END
            preview = session.preview()
            if preview is not None:
                image = QImage(
                    preview.rgb,
                    preview.width,
                    preview.height,
                    preview.width * 3,
                    QImage.Format.Format_RGB888,
                ).copy()
                label.setPixmap(QPixmap.fromImage(image))
                label.repaint()
                if measuring:
                    painted = perf_counter_ns()
                    render.add(painted, (painted - preview.captured_ns) / 1e6)
            app.processEvents()
            sleep(0.016)
        if first is None or last is None or before is None or min(begins, ends) < 2:
            raise RuntimeError("Synthetic workload did not exercise the expected interactions.")
        elapsed = (perf_counter_ns() - start) / 1e9
        return {
            "sample_seconds": elapsed,
            "capture_fps": (last.frame_id - first.frame_id)
            * 1e9
            / (last.captured_ns - first.captured_ns),
            "capture_to_worker": stage.snapshot(),
            "capture_to_ui": receive.snapshot(),
            "capture_to_qt_preview_repaint": render.snapshot(),
            "dropped_frames": last.dropped_frames - first.dropped_frames,
            "begin_events": begins,
            "end_events": ends,
            "gui_resources": resource_delta(before[0], resources(os.getpid()), elapsed),
            "worker_resources": resource_delta(before[1], resources(worker.pid), elapsed),
        }
    finally:
        session.stop()
        deadline = perf_counter_ns() + 3_000_000_000
        while session.state == SessionState.STOPPING and perf_counter_ns() < deadline:
            session.poll()
            sleep(0.01)
        session.emergency_close()
        label.close()


def model_runs():
    model = MediaPipeTracker(MODEL, SETTINGS)
    sequence = 0
    try:
        for _ in range(3):
            timing = TimingWindow()
            for index in range(70):
                started = perf_counter_ns()
                if index == 10:
                    before = resources(os.getpid())
                    start = started
                sequence += 1
                if model.detect(Frame(sequence, sequence * 33_333_333, 640, 480, PIXELS)):
                    raise RuntimeError("Blank frame unexpectedly produced a hand.")
                ended = perf_counter_ns()
                if index >= 10:
                    timing.add(ended, (ended - started) / 1e6)
            elapsed = (ended - start) / 1e9
            yield {
                "inference": timing.snapshot(),
                "sample_seconds": elapsed,
                "resources": resource_delta(before, resources(os.getpid()), elapsed),
            }
    finally:
        model.close()


def main():
    os.environ["MPLCONFIGDIR"] = str(ROOT / ".cache/matplotlib")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    synthetic = [synthetic_run(app) for _ in range(3)]
    measured_source = hashlib.sha256()
    for source in sorted(
        (
            *ROOT.glob("src/airboard/**/*.py"),
            Path(__file__),
            ROOT / "tests/fixtures/vision.py",
            ROOT / "requirements/runtime.lock",
        )
    ):
        measured_source.update(source.relative_to(ROOT).as_posix().encode() + b"\0")
        measured_source.update(source.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    evidence = {
        "captured_utc": datetime.now(UTC).isoformat(),
        "system": platform.platform(),
        "cpu": platform.processor(),
        "logical_processors": os.cpu_count(),
        "python": platform.python_version(),
        "dependencies": {
            name: version(name)
            for name in (
                "mediapipe",
                "opencv-contrib-python",
                "numpy",
                "PySide6-Essentials",
            )
        },
        "source_base": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "tested_source_sha256": measured_source.hexdigest(),
        "model_sha256": json.loads((ROOT / "src/airboard/config/hand_landmarker.json").read_text())[
            "sha256"
        ],
        "resolution": [640, 480],
        "qt_platform": app.platformName(),
        "synthetic_warmup_seconds": 2,
        "model_warmup_frames_per_run": 10,
        "synthetic_worker_qt_runs": synthetic,
        "real_cpu_video_blank_runs": list(model_runs()),
        "limitations": [
            "Generated input only",
            "No sensor or display latency",
            "No positive-hand SDK accuracy or physical tracking FPS measurement",
            "Short baseline, not a long-run growth test",
        ],
    }
    path = ROOT / "benchmarks/results/phase2-windows.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
