"""Geometry and safety regression oracles (CV-02 through CV-06, G-01)."""

from dataclasses import replace
from math import cos, pi, sin

import pytest

from airboard.domain.gesture_state import Action, GestureMachine, State, Target
from airboard.domain.gestures import GeometryClassifier, HandSelector
from airboard.domain.mapping import CoordinateMapper, OneEuroFilter
from airboard.domain.vision import Hand, Landmark, Point, Pose, VisionSettings
from tests.fixtures.vision import hand


@pytest.mark.parametrize("pose", [Pose.INDEX, Pose.PINCH, Pose.TWO, Pose.PALM, Pose.FIST])
@pytest.mark.parametrize("angle", [0, pi / 3, pi, -pi / 2])
@pytest.mark.parametrize("mirrored", [False, True])
def test_classifier_is_rotation_and_handedness_independent(pose, angle, mirrored):
    sample = hand(pose, 0.2)
    points = []
    for p in sample.landmarks:
        x, y = (p.x - 0.5) * (-1 if mirrored else 1), p.y - 0.5
        points.append(
            Landmark(
                0.5 + x * cos(angle) - y * sin(angle), 0.5 + x * sin(angle) + y * cos(angle), 0
            )
        )
    result = GeometryClassifier(VisionSettings()).classify(
        replace(sample, landmarks=tuple(points)), 640, 640
    )
    assert result.pose == pose


def test_aspect_ratio_and_degenerate_geometry():
    classifier = GeometryClassifier(VisionSettings())
    sample = hand(Pose.PINCH, 0.2)
    stretched = replace(
        sample, landmarks=tuple(Landmark(p.x, p.y * 2, p.z) for p in sample.landmarks)
    )
    assert classifier.classify(stretched, 640, 320).pinch_ratio == pytest.approx(0.2)
    assert (
        classifier.classify(replace(sample, landmarks=(Landmark(0, 0, 0),) * 21), 640, 480).pose
        == Pose.UNKNOWN
    )


def test_mapping_mirror_roi_and_view_inverse():
    settings = VisionSettings(roi=(0.1, 0.2, 0.9, 0.8))
    mapper = CoordinateMapper(settings, mirror=True)
    assert mapper.normalize(Point(0.1, 0.2)) == Point(1, 0)
    middle = mapper.normalize(Point(0.5, 0.5))
    assert middle is not None and middle.x == pytest.approx(0.5) and middle.y == pytest.approx(0.5)
    assert mapper.normalize(Point(0, 0.5)) is None
    assert mapper.document(Point(0.5, 0.5), (1000, 600), (800, 600), 2, Point(100, 50)) == Point(
        150, 125
    )


def test_filter_jitter_and_resets():
    f = OneEuroFilter(VisionSettings())
    values = [f.update(Point(0.5 + (-1) ** i * 0.01, 0.5), i * 33_000_000).x for i in range(90)]
    assert max(values[20:]) - min(values[20:]) < 0.005
    assert f.update(Point(0.8, 0.5), 10_000_000_000) == Point(0.8, 0.5)
    assert f.update(Point(0.2, 0.5), 10_000_000_000) == Point(0.2, 0.5)
    f.reset()
    assert f.update(Point(0.9, 0.1), 11_000_000_000) == Point(0.9, 0.1)


def test_selector_never_hands_over_on_discontinuity_or_crossing():
    selector = HandSelector(VisionSettings())
    first = hand()
    assert selector.select((first,)) == first
    other = replace(first, landmarks=tuple(Landmark(p.x + 0.6, p.y, p.z) for p in first.landmarks))
    assert selector.select((other,)) is None
    assert selector.select((first,)) == first
    assert selector.select((first, replace(first, score=0.9))) is None
    assert selector.select((replace(first, score=0.2),)) is None


def test_low_confidence_label_change_does_not_rewrite_identity():
    selector = HandSelector(VisionSettings(preferred_hand="Right"))
    first = hand()
    uncertain = replace(first, handedness="Left", score=0.55)
    assert selector.select((first,)) == first
    assert selector.select((uncertain,)) == uncertain
    assert selector.select((replace(uncertain, score=0.98),)) is None
    assert selector.select((first,)) == first


def feed(machine, pose, times, ratio=1.0, target=Target.CANVAS):
    return [machine.step(pose, ratio, Point(0.5, 0.5), t * 1_000_000, target) for t in times]


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_neutral_gate_then_pinch_loss_and_no_bridge(fps):
    m = GestureMachine(VisionSettings())
    tick = round(1000 / fps)
    assert all(e.action == Action.NONE for e in feed(m, Pose.PINCH, range(0, 500, tick), 0.1))
    feed(m, Pose.INDEX, range(500, 1000, tick))
    events = feed(m, Pose.PINCH, range(1000, 1300, tick), 0.2)
    assert sum(e.action == Action.BEGIN for e in events) == 1
    identity = events[-1].interaction_id
    lost = m.step(Pose.UNKNOWN, 1, None, 1300_000_000)
    assert lost.action == Action.END and lost.interaction_id == identity
    assert all(e.action == Action.NONE for e in feed(m, Pose.PINCH, range(1400, 1900, tick), 0.1))
    feed(m, Pose.INDEX, range(1900, 2400, tick))
    second = feed(m, Pose.PINCH, range(2400, 2700, tick), 0.2)
    assert second[-1].interaction_id > identity


def test_hysteresis_immediate_exit_and_target_change():
    m = GestureMachine(VisionSettings())
    feed(m, Pose.INDEX, [0, 60, 120])
    feed(m, Pose.PINCH, [150, 180, 210], 0.2)
    assert feed(m, Pose.PINCH, [240], 0.35)[0].action == Action.UPDATE
    assert feed(m, Pose.PINCH, [270], 0.4)[0].action == Action.END
    feed(m, Pose.INDEX, [300, 360, 420])
    feed(m, Pose.PINCH, [450, 480, 510], 0.2)
    assert feed(m, Pose.PINCH, [540], 0.2, Target.CONTROL)[0].action == Action.END


def test_held_control_once_explicit_pause_and_palm():
    m = GestureMachine(VisionSettings())
    feed(m, Pose.INDEX, [0, 60, 120], target=Target.CONTROL)
    events = feed(m, Pose.PINCH, range(150, 1000, 30), 0.2, Target.CONTROL)
    assert sum(e.action == Action.ACTIVATE for e in events) == 1
    m.pause()
    assert all(e.state == State.PAUSED for e in feed(m, Pose.INDEX, [1000, 1060, 1120]))
    m.resume()
    feed(m, Pose.INDEX, [1150, 1210, 1270])
    events = feed(m, Pose.PALM, [1300, 1390, 1480])
    assert events[-1].action == Action.BEGIN and events[-1].state == State.ERASING
    assert feed(m, Pose.FIST, [1510])[0].action == Action.END
    assert feed(m, Pose.FIST, [1570, 1620])[-1].state == State.PAUSED


def test_stale_out_of_order_and_disabled_reset():
    m = GestureMachine(VisionSettings())
    feed(m, Pose.INDEX, [0, 60, 120])
    feed(m, Pose.PINCH, [150, 180, 210], 0.2)
    assert feed(m, Pose.PINCH, [400], 0.2)[0].action == Action.END
    assert feed(m, Pose.INDEX, [390])[0].state == State.LOST
    assert m.disable().state == State.DISABLED
    assert all(e.state == State.DISABLED for e in feed(m, Pose.INDEX, [800, 900, 1000]))


def test_pending_pinch_cannot_activate_a_new_target():
    m = GestureMachine(VisionSettings())
    feed(m, Pose.INDEX, [0, 60, 120])
    feed(m, Pose.PINCH, [150, 180], 0.2)
    actions = feed(m, Pose.PINCH, [210, 240, 270, 300], 0.2, Target.CONTROL)
    assert all(e.action == Action.NONE for e in actions)
    assert actions[-1].state == State.REARMING


@pytest.mark.parametrize(
    "changes",
    [
        {"pinch_enter": 0.5},
        {"roi": (0.0, 0.0, 0.05, 1.0)},
        {"beta": -1},
        {"min_cutoff": float("nan")},
        {"entry_samples": 1},
        {"preferred_hand": "unknown"},
    ],
)
def test_settings_reject_unsafe_values(changes):
    with pytest.raises(ValueError):
        VisionSettings(**changes)


def test_landmark_contract_rejects_invalid_output():
    with pytest.raises(ValueError):
        Landmark(float("inf"), 0, 0)
    with pytest.raises(ValueError):
        Hand((Landmark(0, 0, 0),), "Left", 0.9)
