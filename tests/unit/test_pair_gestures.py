"""Two distinct hands must rearm after ambiguous or missing observations."""

from dataclasses import replace

import pytest

from airboard.application.vision import VisionPipeline
from airboard.domain.gesture_state import State
from airboard.domain.pair_gestures import PairGestures, PairState
from airboard.domain.vision import Pose, VisionSettings
from tests.fixtures.vision import hand
from tests.unit.test_vision_pipeline import frame


def controller(label, dx, pose):
    sample = hand(pose, ratio=0.0)
    return replace(
        sample,
        handedness=label,
        landmarks=tuple(replace(point, x=point.x + dx) for point in sample.landmarks),
    )


def pair(pose, left=-0.14, right=0.22):
    return (controller("Left", left, pose), controller("Right", right, pose))


@pytest.mark.parametrize("boundary", ["lost", "swapped", "duplicate", "released", "low-confidence"])
def test_pair_requires_neutral_and_rejects_reentry_after_boundary(boundary):
    fsm = PairGestures(VisionSettings(), mirror=True)

    def step(ms, hands):
        state = fsm.step(hands, 640, 480, ms * 1_000_000)
        return None if state is None else state.state

    assert step(0, pair(Pose.PINCH)) == PairState.WAITING
    for stamp in (30, 90):
        assert step(stamp, pair(Pose.INDEX)) == PairState.WAITING
    assert step(150, pair(Pose.INDEX)) == PairState.READY
    for stamp in (180, 210):
        assert step(stamp, pair(Pose.PINCH)) == PairState.PINCHING
    assert step(240, pair(Pose.PINCH)) == PairState.ACTIVE
    view = fsm.step(tuple(reversed(pair(Pose.PINCH, -0.19, 0.30))), 640, 480, 270_000_000)
    assert view is not None and view.state == PairState.ACTIVE and view.center is not None
    assert view.span == pytest.approx(0.49)
    assert view.center.x == pytest.approx(0.595)

    closed = pair(Pose.PINCH)
    bad = {
        "lost": closed[:1],
        "swapped": pair(Pose.PINCH, 0.22, -0.14),
        "duplicate": (closed[0], replace(closed[1], handedness="Left")),
        "released": (closed[0], pair(Pose.INDEX)[1]),
        "low-confidence": (closed[0], replace(closed[1], score=0.5)),
    }[boundary]
    assert step(300, bad) == (None if boundary == "lost" else PairState.WAITING)
    assert step(330, closed) == PairState.WAITING


def test_pair_pipeline_owns_ordered_packets_and_ends_on_stale_capture():
    pipeline = VisionPipeline(
        VisionSettings(), mirror=False, pointer_only=True, two_hand_navigation=True
    )
    for i, stamp in enumerate((0, 60, 120, 150, 180, 210), start=1):
        hands = pair(Pose.INDEX if stamp <= 120 else Pose.PINCH)
        _, interaction = pipeline.process(frame(i, stamp * 1_000_000), hands)
        assert interaction.state == State.LOST
    assert pipeline.pair_view is not None and pipeline.pair_view.state == PairState.ACTIVE
    _, interaction = pipeline.process(frame(7, 500_000_000), pair(Pose.PINCH))
    assert pipeline.pair_view is None and interaction.state == State.LOST
    pipeline.process(frame(8, 530_000_000), pair(Pose.PINCH))
    assert pipeline.pair_view is not None and pipeline.pair_view.state == PairState.WAITING
