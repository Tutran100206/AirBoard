"""Geometry and safety regression oracles (CV-02 through CV-06, G-01)."""

from dataclasses import replace
from math import cos, pi, sin

import pytest

from airboard.domain.gesture_state import Action, GestureMachine, State, Target
from airboard.domain.gestures import GeometryClassifier, HandSelector, ThumbIndexClassifier
from airboard.domain.mapping import CoordinateMapper, OneEuroFilter
from airboard.domain.vision import Hand, Landmark, Point, Pose, VisionSettings
from tests.fixtures.vision import curved_pinch, hand, relaxed_palm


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


def test_curved_pinch_and_relaxed_palm_do_not_require_straight_fingers():
    classifier = GeometryClassifier(VisionSettings())
    assert classifier.classify(curved_pinch(), 640, 480).pose == Pose.PINCH
    assert classifier.classify(relaxed_palm(), 640, 480).pose == Pose.PALM
    points = list(hand(Pose.FIST).landmarks)
    points[4] = points[8]
    assert classifier.classify(Hand(tuple(points), "Right", 0.95), 640, 480).pose == Pose.FIST


def test_pinch_geometry_rejects_thumb_separation_in_depth():
    classifier = GeometryClassifier(VisionSettings())
    sample = hand(Pose.PINCH, 0.2)
    points = list(sample.landmarks)
    points[4] = replace(points[4], z=0.25)
    separated = classifier.classify(replace(sample, landmarks=tuple(points)), 640, 480)
    assert separated.pose != Pose.PINCH
    assert separated.pinch_ratio > VisionSettings().pinch_leave


def test_thumb_index_classifier_requires_contact_in_depth_and_a_reachable_index():
    classifier = ThumbIndexClassifier(VisionSettings())
    fist = hand(Pose.FIST)
    points = list(fist.landmarks)
    points[4] = points[8]
    assert classifier.classify(replace(fist, landmarks=tuple(points)), 640, 480).pose == Pose.INDEX
    sample = curved_pinch()
    points = list(sample.landmarks)
    points[4] = replace(points[8], z=0.25)
    assert (
        classifier.classify(replace(sample, landmarks=tuple(points)), 640, 480).pose == Pose.INDEX
    )


def test_thumb_index_pointer_does_not_depend_on_the_finger_aiming_away_from_the_wrist():
    classifier = ThumbIndexClassifier(VisionSettings())
    sample = hand()
    joints = list(sample.landmarks)
    joints[6:9] = [Landmark(0.35, 0.60 + 0.03 * i, -0.04 * i) for i in range(1, 4)]
    assert (
        classifier.classify(replace(sample, landmarks=tuple(joints)), 640, 480).pose == Pose.INDEX
    )
    joints[6] = joints[5]
    candidate = classifier.classify(replace(sample, landmarks=tuple(joints)), 640, 480)
    assert candidate.pose == Pose.INDEX and candidate.pinch_ratio == 0.0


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


def test_metric_landmarks_preserve_foreshortened_finger_geometry():
    sample = relaxed_palm()
    world = tuple(Landmark((p.x - 0.5) / 5, (p.y - 0.5) / 5, 0) for p in sample.landmarks)
    image = list(sample.landmarks)
    image[20] = image[17]
    classifier = GeometryClassifier(VisionSettings())
    assert classifier.classify(replace(sample, landmarks=tuple(image)), 640, 480).pose != Pose.PALM
    assert (
        classifier.classify(
            replace(sample, landmarks=tuple(image), world_landmarks=world), 640, 480
        ).pose
        == Pose.PALM
    )


def test_oblique_pinch_uses_image_depth_when_metric_estimates_separate_tips():
    sample = curved_pinch()
    image = tuple(Landmark(0.5 + (p.x - 0.5) / 10, p.y, p.z) for p in sample.landmarks)
    world = tuple(Landmark(p.x / 5, p.y / 5, p.z) for p in hand(Pose.FIST).landmarks)
    points = list(image)
    points[4] = replace(image[8], z=0.03)
    result = GeometryClassifier(VisionSettings()).classify(
        replace(sample, landmarks=tuple(points), world_landmarks=world), 640, 480
    )
    assert result.pose == Pose.PINCH and result.pinch_ratio < VisionSettings().pinch_enter


def test_filter_jitter_and_resets():
    f = OneEuroFilter(VisionSettings())
    values = [f.update(Point(0.5 + (-1) ** i * 0.01, 0.5), i * 33_000_000).x for i in range(90)]
    assert max(values[20:]) - min(values[20:]) < 0.005
    assert f.update(Point(0.8, 0.5), 10_000_000_000) == Point(0.8, 0.5)
    assert f.update(Point(0.2, 0.5), 10_000_000_000) == Point(0.2, 0.5)
    f.reset()
    assert f.update(Point(0.9, 0.1), 11_000_000_000) == Point(0.9, 0.1)


def test_filter_follows_a_moving_index_without_rounding_its_direction():
    f = OneEuroFilter(VisionSettings())
    for i in range(37):
        position = Point(0.20 + i * 0.4 / 30, 0.25 + i * 0.2 / 30)
        filtered = f.update(position, round(i * 1e9 / 30))
        if i >= 15:
            assert 0 <= position.x - filtered.x < 0.4 * 0.030
            assert position.y - filtered.y == pytest.approx((position.x - filtered.x) / 2)


def test_filter_tracks_fast_reversals_between_camera_frames():
    f = OneEuroFilter(VisionSettings())
    for i in range(35):
        position = Point(0.5 + (-1) ** i * 0.04, 0.4)
        filtered = f.update(position, round(i * 1e9 / 30))
        if i >= 5:
            assert abs(position.x - filtered.x) < 0.012


def test_selector_never_hands_over_on_discontinuity_or_crossing():
    selector = HandSelector(VisionSettings())
    first = hand()
    assert selector.select((first,)) == first
    other = replace(first, landmarks=tuple(Landmark(p.x + 0.6, p.y, p.z) for p in first.landmarks))
    assert selector.select((other,)) is None
    assert selector.select((first,)) == first
    assert selector.select((first, replace(first, score=0.9))) is None
    assert selector.select((replace(first, score=0.2),)) is None


def test_fast_motion_tolerance_requires_an_exclusive_confident_hand():
    settings = VisionSettings()
    first = hand()
    fast = replace(
        first, landmarks=tuple(replace(joint, x=joint.x + 0.27) for joint in first.landmarks)
    )
    distant = replace(
        first,
        landmarks=tuple(replace(joint, x=joint.x + 0.55) for joint in first.landmarks),
        handedness="Left",
    )
    selector = HandSelector(settings, fast_motion=True)
    for candidates in ((fast, distant), (replace(fast, score=0.6),), (distant,)):
        selector.reset()
        assert selector.select((first,)) == first
        assert selector.select(candidates) is None
    selector.reset()
    assert selector.select((first,)) == first
    assert selector.select((fast,)) == fast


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


def test_armed_hand_can_pass_through_ambiguous_poses_before_pinching():
    machine = GestureMachine(VisionSettings())
    feed(machine, Pose.INDEX, [0, 60, 120])
    ambiguous = feed(machine, Pose.UNKNOWN, [155])[0]
    assert ambiguous.action == Action.NONE
    assert ambiguous.point == Point(0.5, 0.5)
    assert feed(machine, Pose.PINCH, [185], 0.31)[0].action == Action.NONE
    events = feed(machine, Pose.PINCH, [220, 250, 280], 0.2)
    assert [event.action for event in events] == [Action.NONE, Action.NONE, Action.BEGIN]
    assert feed(machine, Pose.UNKNOWN, [310])[0].action == Action.END
    assert all(e.action == Action.NONE for e in feed(machine, Pose.PINCH, [340, 370, 400], 0.2))


def test_long_ambiguity_and_actual_hand_loss_require_fresh_neutral():
    for ambiguous in (Point(0.5, 0.5), None):
        machine = GestureMachine(VisionSettings())
        feed(machine, Pose.INDEX, [0, 60, 120])
        machine.step(Pose.UNKNOWN, 1.0, ambiguous, 150_000_000)
        if ambiguous is not None:
            feed(machine, Pose.UNKNOWN, [260, 340])
        start = 360 if ambiguous is not None else 180
        assert all(
            event.action == Action.NONE
            for event in feed(machine, Pose.PINCH, range(start, start + 120, 30), 0.2)
        )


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


def test_release_requires_visible_open_fingers_and_real_loss_aborts_it():
    machine = GestureMachine(VisionSettings())
    feed(machine, Pose.INDEX, [0, 60, 120])
    feed(machine, Pose.PINCH, [150, 180, 210], 0.2)
    released = feed(machine, Pose.UNKNOWN, [240])[0]
    assert released.action == Action.END and released.state == State.RELEASING
    assert feed(machine, Pose.PINCH, [270], 0.2)[0].state == State.RELEASING
    assert feed(machine, Pose.INDEX, [300, 330], 1.0)[-1].state == State.RELEASING
    assert feed(machine, Pose.INDEX, [360], 1.0)[0].state == State.HOVER
    assert feed(machine, Pose.PINCH, [390, 420, 450], 0.2)[-1].action == Action.BEGIN
    assert feed(machine, Pose.UNKNOWN, [480])[0].state == State.RELEASING
    assert machine.step(Pose.UNKNOWN, 1.0, None, 510_000_000).state == State.LOST
    assert feed(machine, Pose.PINCH, [540, 570, 600], 0.2)[-1].action == Action.NONE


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
