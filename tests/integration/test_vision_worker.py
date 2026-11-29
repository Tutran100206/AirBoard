"""Worker lifecycle, fault injection and real Windows spawn termination without cameras."""

from pathlib import Path
from threading import Thread, get_ident
from time import monotonic, perf_counter_ns, sleep

import pytest

from airboard.application.vision import SessionState, VisionSession
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import VisionSettings
from airboard.infrastructure import vision_worker
from airboard.infrastructure.vision_adapters import CameraError, ModelError
from airboard.infrastructure.vision_transport import Fault, SharedChannels
from airboard.infrastructure.vision_worker import ProcessWorker, run_worker
from tests.unit.test_vision_pipeline import frame


class TestCamera:
    __test__ = False

    def __init__(self, fail=False, close_fail=False):
        self.count = 0
        self.closed = False
        self.fail = fail
        self.close_fail = close_fail
        self.owner = get_ident()

    def read(self):
        assert self.owner == get_ident()
        sleep(0.005)
        if self.fail:
            raise CameraError("disconnected")
        self.count += 1
        return frame(self.count, perf_counter_ns())

    def close(self):
        assert self.owner == get_ident()
        self.closed = True
        if self.close_fail:
            raise OSError("release failed")


class TestTracker:
    __test__ = False

    def __init__(self, fail=False, close_fail=False):
        self.closed = False
        self.count = 0
        self.fail = fail
        self.close_fail = close_fail

    def detect(self, frame):
        self.count += 1
        if self.fail:
            raise ValueError("inference failed")
        return ()

    def close(self):
        self.closed = True
        if self.close_fail:
            raise RuntimeError("SDK close failed")


def wait_until(predicate, timeout=3.0):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if predicate():
            return
        sleep(0.01)
    raise AssertionError("Timed out waiting for deterministic worker condition.")


@pytest.mark.parametrize(
    "failure, expected",
    [
        (None, Fault.NONE),
        ("camera", Fault.CAMERA),
        ("tracker", Fault.TRACKING),
        ("camera_close", Fault.CAMERA),
        ("tracker_close", Fault.TRACKING),
        ("overflow", Fault.OVERFLOW),
        ("stale", Fault.TRACKING),
    ],
)
def test_worker_cleanup_and_latched_failures(failure, expected):
    channels = SharedChannels()
    cameras = []
    tracker = TestTracker(failure == "tracker", failure == "tracker_close")

    def camera_factory():
        camera = TestCamera(failure == "camera", failure == "camera_close")
        cameras.append(camera)
        return camera

    clock = (lambda: perf_counter_ns() + 500_000_000) if failure == "stale" else perf_counter_ns
    if failure == "overflow":
        channels._event_lock.acquire()
    thread = Thread(
        target=run_worker,
        args=(channels, 7, VisionSettings(), True, camera_factory, lambda: tracker, clock),
    )
    thread.start()
    try:
        if failure in ("camera", "tracker", "overflow", "stale"):
            wait_until(lambda: channels.fault_code.value != 0)
        else:
            wait_until(lambda: tracker.count >= 3)
            packets = channels.drain()
            assert packets and packets[0].generation == 7
            assert channels.preview() is not None
    finally:
        channels.stop.value = 1
        if failure == "overflow":
            channels._event_lock.release()
        thread.join(3)
    assert not thread.is_alive() and tracker.closed and cameras[0].closed
    assert channels.fault_code.value == expected


@pytest.mark.parametrize(
    "error, expected",
    [(ModelError("bad model"), Fault.MODEL), (CameraError("missing"), Fault.CAMERA)],
)
def test_initialization_failure_is_visible_and_does_not_open_camera(error, expected):
    channels = SharedChannels()

    def tracker_factory():
        raise error

    def camera_factory():
        raise AssertionError("Camera must not open before tracker initialization.")

    run_worker(channels, 1, VisionSettings(), True, camera_factory, tracker_factory)
    assert channels.fault_code.value == expected and channels.stop.value


def hung_entry(channels, generation, camera, settings, model_path):
    """Deliberately hold both IPC locks forever; only the owned process may be killed."""
    channels._event_lock.acquire()
    channels._preview_lock.acquire()
    channels._preview_header[0] = 123  # test handshake, not camera data
    sleep(60)


def test_spawned_hung_process_shutdown_does_not_block_ui_or_reuse_locks(monkeypatch):
    monkeypatch.setattr(vision_worker, "worker_entry", hung_entry)
    workers = []
    now = [perf_counter_ns()]

    def factory(generation):
        worker = ProcessWorker(
            generation, CameraSettings(0, 640, 480, 30, True), VisionSettings(), Path("unused")
        )
        workers.append(worker)
        return worker

    session = VisionSession(factory, lambda: now[0], VisionSettings())
    session.start()
    worker = workers[-1]
    try:
        wait_until(lambda: worker.channels._preview_header[0] == 123, 8.0)
        start = monotonic()
        assert worker.drain() == () and worker.preview() is None
        session.stop("Close during capture")
        session.poll()
        assert monotonic() - start < 0.1
        assert worker.channels.stop.value
        now[0] += 2_000_000_000
        session.poll()
        wait_until(lambda: not worker.is_alive())
        session.poll()
        assert session.state == SessionState.STOPPED
    finally:
        session.emergency_close()


def test_real_spawn_missing_model_fails_without_camera(tmp_path):
    worker = ProcessWorker(
        1,
        CameraSettings(0, 640, 480, 30, True),
        VisionSettings(),
        tmp_path / "missing.task",
        pointer_only=True,
    )
    worker.start()
    try:
        wait_until(lambda: not worker.is_alive(), 8.0)
        assert worker.fault().startswith("Model")
        assert worker.drain() == () and worker.preview() is None
        worker.terminate()
    finally:
        worker.terminate()
        worker.close()
