"""Pipeline integration and UI-side watchdog/recovery with injected clocks/workers."""

from dataclasses import replace

import pytest

from airboard.application.vision import (
    Frame,
    Packet,
    Preview,
    SessionState,
    TimingWindow,
    VisionPipeline,
    VisionSession,
)
from airboard.domain.gesture_state import Action, Interaction, State
from airboard.domain.vision import Landmark, Point, Pose, VisionSettings
from tests.fixtures.vision import hand


def frame(sequence=1, timestamp=1_000_000, width=2, height=2):
    return Frame(sequence, timestamp, width, height, bytes(width * height * 3))


def packet(sequence=1, timestamp=1_000_000, generation=1, action=Action.NONE):
    return Packet(
        generation,
        sequence,
        sequence,
        timestamp,
        timestamp + 100,
        50,
        0,
        Pose.INDEX,
        Interaction(
            action,
            State.DRAWING if action in (Action.BEGIN, Action.UPDATE) else State.HOVER,
            1,
            Point(0.5, 0.5),
        ),
    )


def test_pipeline_stroke_separation_mapping_resize_and_skipped_capture():
    pipeline = VisionPipeline(VisionSettings(), mirror=True)
    events = []
    for i, (t, pose) in enumerate(
        [
            (0, Pose.INDEX),
            (60, Pose.INDEX),
            (120, Pose.INDEX),
            (150, Pose.PINCH),
            (180, Pose.PINCH),
            (210, Pose.PINCH),
        ]
    ):
        _, event = pipeline.process(frame(i * 2, t * 1_000_000), (hand(pose, 0.2),))
        events.append(event)
    assert events[-1].action == Action.BEGIN
    assert events[-1].point == Point(0.65, 0.15)
    lost = pipeline.process(frame(20, 240_000_000), ())[1]
    assert lost.action == Action.END
    for i in range(10):
        assert (
            pipeline.process(frame(21 + i, (270 + i * 30) * 1_000_000), (hand(Pose.PINCH, 0.2),))[
                1
            ].action
            == Action.NONE
        )
    assert pipeline.process(frame(32, 600_000_000, 4, 2), (hand(),))[1].state == State.LOST
    assert pipeline.process(frame(31, 630_000_000), (hand(),))[1].state == State.LOST
    assert pipeline.process(frame(33, 1_000_000_000), (hand(),))[1].state == State.LOST


def test_whiteboard_pointer_ignores_unused_fingers_and_aborts_a_false_pinch():
    pipeline = VisionPipeline(VisionSettings(), mirror=False, pointer_only=True)

    def observe(stamp, pose=Pose.INDEX, gap=None):
        sample = hand(pose)
        joints = list(sample.landmarks)
        joints[9:] = [Landmark(0, 0, 0)] * 12
        if gap is not None:
            joints[4] = replace(joints[8], x=joints[8].x + gap)
        return pipeline.process(
            frame(stamp, stamp * 1_000_000), (replace(sample, landmarks=tuple(joints)),)
        )

    for stamp in (0, 60, 120):
        pose, event = observe(stamp)
    assert (pose, event.state) == (Pose.INDEX, State.HOVER)
    assert observe(150, gap=0.14)[1].state == State.HOVER  # Between pinch thresholds.
    assert observe(180, gap=0.04)[1].state == State.PINCH_PENDING
    pose, event = observe(210)
    assert (pose, event.state) == (Pose.INDEX, State.HOVER)
    assert observe(240, gap=0.04)[1].action == Action.NONE
    assert observe(270, gap=0.04)[1].action == Action.NONE
    assert observe(300, gap=0.04)[1].action == Action.BEGIN
    assert observe(330, gap=0.14)[1].action == Action.UPDATE
    assert observe(360)[1].state == State.RELEASING
    assert pipeline.process(frame(390, 390_000_000), ())[1].state == State.LOST


def test_whiteboard_pointer_tracks_fast_same_hand_turn_and_reports_roi_exit():
    pipeline = VisionPipeline(VisionSettings(), mirror=False, pointer_only=True)
    original = hand()
    shifted = replace(
        original, landmarks=tuple(replace(joint, x=joint.x + 0.27) for joint in original.landmarks)
    )
    outside = replace(
        shifted,
        landmarks=(
            *shifted.landmarks[:8],
            replace(shifted.landmarks[8], y=-0.02),
            *shifted.landmarks[9:],
        ),
    )
    for i, stamp in enumerate((0, 60, 120)):
        pipeline.process(frame(i, stamp * 1_000_000), (original,))
    assert pipeline.process(frame(3, 153_000_000), (shifted,))[1].state == State.HOVER
    assert pipeline.process(frame(4, 186_000_000), (outside,))[1].state == State.OUTSIDE
    assert pipeline.process(frame(5, 219_000_000), (shifted,))[1].state == State.HOVER
    opposite = replace(shifted, handedness="Left")
    assert pipeline.process(frame(6, 252_000_000), (opposite,))[1].state == State.LOST


def test_whiteboard_reacquires_fresh_open_index_after_brief_loss():
    pipeline = VisionPipeline(VisionSettings(), mirror=False, pointer_only=True)
    sample = hand()
    moved = replace(
        sample, landmarks=tuple(replace(joint, x=joint.x + 0.12) for joint in sample.landmarks)
    )
    for stamp in (0, 60, 120):
        pipeline.process(frame(stamp, stamp * 1_000_000), (sample,))
    _, missing = pipeline.process(frame(150, 150_000_000), ())
    assert missing.state == State.RECOVERING and missing.point is None
    for stamp in (180, 210):
        _, held = pipeline.process(frame(stamp, stamp * 1_000_000), (hand(Pose.PINCH, 0.2),))
        assert held.state == State.RECOVERING and held.point is None
    for stamp in range(250, 951, 100):
        _, waiting = pipeline.process(frame(stamp, stamp * 1_000_000), ())
        assert waiting.state == State.RECOVERING and waiting.point is None
    for stamp in (1030, 1060, 1090, 1120):
        _, waiting = pipeline.process(frame(stamp, stamp * 1_000_000), (moved,))
        assert waiting.state == State.RECOVERING and waiting.point is None
    _, returned = pipeline.process(frame(1150, 1_150_000_000), (moved,))
    assert returned.state == State.HOVER
    assert returned.point == Point(moved.landmarks[8].x, moved.landmarks[8].y)


@pytest.mark.parametrize("interruption", ["other", "multiple", "uncertain", "distant", "expired"])
def test_whiteboard_recovery_rejects_untrusted_hand_or_expired_window(interruption):
    pipeline = VisionPipeline(VisionSettings(), mirror=False, pointer_only=True)
    sample = hand()
    for stamp in (0, 60, 120):
        pipeline.process(frame(stamp, stamp * 1_000_000), (sample,))
    assert pipeline.process(frame(150, 150_000_000), ())[1].state == State.RECOVERING
    candidates = {
        "other": (replace(sample, handedness="Left"),),
        "multiple": (sample, replace(sample, handedness="Left")),
        "uncertain": (replace(sample, score=0.55),),
        "distant": (
            replace(
                sample,
                landmarks=tuple(replace(joint, x=joint.x + 0.26) for joint in sample.landmarks),
            ),
        ),
        "expired": (sample,),
    }
    stamp = 180
    if interruption == "expired":
        for empty in range(250, 1151, 100):
            assert (
                pipeline.process(frame(empty, empty * 1_000_000), ())[1].state == State.RECOVERING
            )
        stamp = 1151
    _, failed = pipeline.process(frame(stamp, stamp * 1_000_000), candidates[interruption])
    assert failed.state == State.LOST and failed.point is None


class FakeWorker:
    def __init__(self):
        self.alive = True
        self.stopped = False
        self.terminated = False
        self.closed = False
        self.items = ()
        self.error = None
        self.image = None

    def start(self):
        pass

    def request_stop(self):
        self.stopped = True

    def is_alive(self):
        return self.alive

    def terminate(self):
        self.alive = False
        self.terminated = True

    def close(self):
        self.closed = True

    def drain(self):
        result, self.items = self.items, ()
        return result

    def preview(self):
        return self.image

    def fault(self):
        return self.error


def setup_session():
    now = [10_000_000]
    workers = []

    def factory(generation):
        worker = FakeWorker()
        workers.append(worker)
        return worker

    session = VisionSession(factory, lambda: now[0], VisionSettings())
    session.start()
    return session, now, workers


def test_watchdog_immediate_end_then_nonblocking_hung_stop():
    session, now, workers = setup_session()
    worker = workers[-1]
    worker.items = (packet(action=Action.BEGIN),)
    assert session.poll()[0].interaction.action == Action.BEGIN
    now[0] = 200_000_000
    assert session.poll() == ()
    assert session.state == SessionState.STOPPING and worker.stopped
    assert session.take_end().action == Action.END
    assert session.take_end() is None
    now[0] += 2_000_000_000
    session.poll()
    assert worker.terminated
    session.poll()
    assert worker.closed and session.state == SessionState.RETRY
    now[0] += 500_000_000
    session.poll()
    assert session.generation == 2 and len(workers) == 2
    assert session.state == SessionState.STARTING


@pytest.mark.parametrize(
    "bad",
    [
        packet(sequence=2),
        packet(generation=9),
        packet(timestamp=300_000_000),
        replace(packet(), completed_ns=0),
    ],
)
def test_invalid_packets_fail_closed(bad):
    session, _, workers = setup_session()
    workers[-1].items = (bad,)
    assert session.poll() == () and session.state == SessionState.STOPPING


def test_fault_latch_before_and_after_drain_and_model_no_retry():
    session, _, workers = setup_session()
    worker = workers[-1]
    worker.error = "Model is missing."
    worker.items = (packet(),)
    assert session.poll() == ()
    worker.alive = False
    session.poll()
    assert session.state == SessionState.ERROR
    session.start()
    worker = workers[-1]

    def overflow_during_drain():
        worker.error = "Overflow"
        return (packet(generation=2),)

    worker.drain = overflow_during_drain
    assert session.poll() == () and session.state == SessionState.STOPPING


def test_retry_budget_and_explicit_stop_cancel_retry():
    session, now, workers = setup_session()
    for attempt in range(4):
        worker = workers[-1]
        worker.error = "Camera unavailable"
        session.poll()
        worker.alive = False
        session.poll()
        if attempt < 3:
            assert session.state == SessionState.RETRY
            now[0] += 3_000_000_000
            session.poll()
    assert session.state == SessionState.ERROR and session.generation == 4
    session.stop()
    assert session.state == SessionState.STOPPED
    session.start()
    session.stop("Focus lost")
    session.stop("Focus lost")
    workers[-1].alive = False
    session.poll()
    assert session.state == SessionState.STOPPED


def test_start_failure_startup_timeout_crash_preview_and_emergency_cleanup():
    def failed(_):
        raise OSError("spawn denied")

    session = VisionSession(failed, lambda: 0, VisionSettings())
    session.start()
    assert session.state == SessionState.ERROR
    session, now, workers = setup_session()
    session.start()
    assert len(workers) == 1
    assert session.preview() is None
    now[0] += 10_000_000_000
    session.poll()
    assert "timed out" in session.message
    session.emergency_close()
    assert workers[0].terminated and workers[0].closed
    session.emergency_close()
    session, now, workers = setup_session()
    workers[0].items = (packet(),)
    session.poll()
    workers[0].image = Preview(1_000_000, 1, 1, bytes(3))
    assert session.preview() is not None
    now[0] += 200_000_000
    assert session.preview() is None
    workers[0].alive = False
    session.poll()
    assert "exited" in session.message


def test_timing_window_bounds_and_nearest_rank_percentiles():
    timing = TimingWindow(4)
    assert timing.snapshot()["fps"] == 0
    for i in range(10):
        timing.add(i * 10_000_000, float(i))
    assert timing.total == 10
    assert timing.snapshot() == {"count": 4.0, "fps": 100.0, "p50_ms": 7.0, "p95_ms": 9.0}
    for t, value in [(0, 3.0), (100_000_000, -1.0), (100_000_000, float("nan"))]:
        with pytest.raises(ValueError):
            timing.add(t, value)
    with pytest.raises(ValueError):
        TimingWindow(0)


@pytest.mark.parametrize(
    "args",
    [(-1, 0, 2, 2, bytes(12)), (1, 0, 0, 2, b""), (1, 0, 2, 2, b""), (1, 0, 2, 2, bytearray(12))],
)
def test_frame_rejects_invalid_boundaries(args):
    with pytest.raises(ValueError):
        Frame(*args)


def test_preview_rejects_oversize_or_mutable_buffers():
    with pytest.raises(ValueError):
        Preview(0, 321, 240, b"")
    with pytest.raises(ValueError):
        Preview(0, 1, 1, bytearray(3))
