"""Consumer-side intent routing and safety gates with deterministic time."""

import pytest

from airboard.application.drawing import DrawingSession
from airboard.application.gesture_input import BoardTarget, Brush, GestureInput
from airboard.application.vision import Packet
from airboard.domain.canvas import CanvasDocument, InkStyle
from airboard.domain.canvas_gestures import CanvasMode, GestureBindings
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import Action, Interaction, State
from airboard.domain.vision import Pose, VisionSettings

BRUSH = Brush(InkStyle((20, 45, 80, 255), 6), 12)
POINTER = Point(0.5, 0.4)


def message(ms, state, pose, action=Action.NONE, identity=1, generation=1, point=POINTER):
    stamp = ms * 1_000_000
    return Packet(
        generation,
        ms,
        ms,
        stamp,
        stamp + 10,
        0,
        0,
        pose,
        Interaction(action, state, identity, point),
    )


def setup_router():
    drawing = DrawingSession(CommandManager(CanvasDocument.blank(100, 100)))
    return drawing, GestureInput(drawing, VisionSettings())


def move(router, packet, target=BoardTarget.CANVAS, brush=BRUSH):
    return router.consume(
        packet, target, Point(50, 50) if target == BoardTarget.CANVAS else None, brush
    )


def arm(router, start=10, generation=1, target=BoardTarget.CANVAS):
    for t in (start, start + 60, start + 120):
        move(router, message(t, State.HOVER, Pose.INDEX, generation=generation), target)


def pinch(router, start=160, identity=1, generation=1, target=BoardTarget.CANVAS, brush=BRUSH):
    move(router, message(start, State.PINCH_PENDING, Pose.PINCH, generation=generation), target)
    move(
        router, message(start + 30, State.PINCH_PENDING, Pose.PINCH, generation=generation), target
    )
    return move(
        router,
        message(start + 60, State.DRAWING, Pose.PINCH, Action.BEGIN, identity, generation),
        target,
        brush,
    )


def open_index(router, start, stop, identity=1, generation=1):
    for stamp in range(start, stop + 1, 30):
        move(
            router,
            message(stamp, State.HOVER, Pose.INDEX, identity=identity, generation=generation),
        )


def start_pen(router, start=160, identity=1, generation=1):
    pinch(router, start, identity, generation)
    move(router, message(start + 90, State.RELEASING, Pose.INDEX, Action.END, identity, generation))
    open_index(router, start + 120, start + 570, identity, generation)
    return start + 570


def test_single_pinch_release_toggles_pen_with_no_ink_during_the_pinch():
    drawing, router = setup_router()
    arm(router)
    pinch(router)
    assert drawing.preview.ink is None
    move(router, message(250, State.DRAWING, Pose.PINCH, Action.UPDATE))
    assert not router.active
    open_index(router, 280, 700)
    assert drawing.preview.ink is None
    open_index(router, 730, 760)
    assert drawing.preview.ink is not None
    pinch(router, 790, identity=2)
    assert not router.active and drawing.history.undo_count == 1
    open_index(router, 880, 1390, identity=2)
    assert drawing.preview.ink is None and drawing.history.undo_count == 1


def test_double_pinch_toggles_eraser_without_creating_ink():
    drawing, router = setup_router()
    drawing.finish(drawing.begin_pen(Point(50, 50), BRUSH.ink))
    arm(router)
    pinch(router)
    open_index(router, 250, 280)
    pinch(router, 310, identity=2)
    open_index(router, 400, 430, identity=2)
    assert drawing.preview.ink is None and drawing.preview.erased_ids
    pinch(router, 460, identity=3)
    open_index(router, 550, 580, identity=3)
    pinch(router, 610, identity=4)
    open_index(router, 700, 1240, identity=4)
    assert drawing.preview.ink is None and not drawing.preview.erased_ids
    assert not router.active and not drawing.document.page.strokes
    assert drawing.history.undo_count == 2 and drawing.undo()


def test_mapping_change_commits_current_ink_and_requires_fresh_neutral():
    drawing, router = setup_router()
    arm(router)
    start_pen(router)
    assert router.active
    router.set_bindings(GestureBindings(CanvasMode.ERASE, CanvasMode.DRAW), 740_000_000)
    assert not router.active and not router.armed
    assert drawing.history.undo_count == 1
    arm(router, 760)
    pinch(router, 900, identity=2)
    open_index(router, 990, 1440, identity=2)
    assert router.active and router.erasing
    assert drawing.preview.erased_ids


def test_pinch_commit_end_and_neutral_reacquisition():
    drawing, router = setup_router()
    pinch(router)
    assert not router.active
    arm(router, 240)
    started = start_pen(router, 390)
    assert router.active and drawing.preview.ink is not None
    move(router, message(started + 30, State.LOST, Pose.UNKNOWN))
    assert not router.active and len(drawing.document.page.strokes) == 1
    pinch(router, started + 60, identity=2)
    assert not router.active and drawing.history.undo_count == 1
    arm(router, started + 150)
    second = start_pen(router, started + 300, identity=3)
    router.interrupt((second + 30) * 1_000_000)
    assert drawing.history.undo_count == 2 and len(drawing.document.page.strokes) == 2


def test_brief_loss_commits_pen_then_open_hover_starts_fresh_epoch_without_a_pinch():
    drawing, router = setup_router()
    arm(router)
    started = start_pen(router)
    move(router, message(started + 30, State.RECOVERING, Pose.UNKNOWN, point=None), None)
    assert not router.active and drawing.history.undo_count == 1
    move(router, message(started + 90, State.RECOVERING, Pose.PINCH, point=None), None)
    assert not router.active
    for offset in range(190, 991, 100):
        move(router, message(started + offset, State.RECOVERING, Pose.UNKNOWN, point=None), None)
        assert router.recovering and not router.active
    resumed = message(started + 1030, State.HOVER, Pose.INDEX)
    assert router.consume(resumed, BoardTarget.CANVAS, Point(75, 50), BRUSH) is None
    assert drawing.preview.ink is not None and drawing.preview.ink.points == (Point(75, 50),)
    assert drawing.document.page.strokes[0].points == (Point(50, 50),)
    router.interrupt((started + 1060) * 1_000_000)
    assert drawing.history.undo_count == 2


@pytest.mark.parametrize("boundary", ["mouse", "expired", "toolbar", "generation"])
def test_pen_recovery_cannot_cross_a_boundary(boundary):
    drawing, router = setup_router()
    arm(router)
    started = start_pen(router)
    move(router, message(started + 30, State.RECOVERING, Pose.UNKNOWN, point=None), None)
    generation, stamp = 1, started + 90
    if boundary == "mouse":
        router.interrupt((started + 60) * 1_000_000)
    elif boundary == "toolbar":
        move(router, message(started + 60, State.HOVER, Pose.INDEX), BoardTarget.REDO)
    elif boundary == "generation":
        generation = 2
    else:
        for offset in range(130, 1031, 100):
            move(
                router, message(started + offset, State.RECOVERING, Pose.UNKNOWN, point=None), None
            )
            assert router.recovering
        stamp = started + 1031
    open_index(router, stamp, stamp + 180, generation=generation)
    assert not router.active and not router.recovering and drawing.history.undo_count == 1


def test_brief_loss_does_not_reselect_eraser():
    drawing, router = setup_router()
    stroke = drawing.begin_pen(Point(20, 20), BRUSH.ink)
    drawing.finish(stroke)
    arm(router)
    pinch(router)
    open_index(router, 250, 280)
    pinch(router, 310, identity=2)
    open_index(router, 400, 430, identity=2)
    assert router.erasing
    move(router, message(460, State.RECOVERING, Pose.UNKNOWN, point=None), None)
    for stamp in (490, 550, 610, 670):
        router.consume(
            message(stamp, State.HOVER, Pose.INDEX), BoardTarget.CANVAS, Point(20, 20), BRUSH
        )
    assert not router.active and not router.erasing and not router.recovering
    assert len(drawing.document.page.strokes) == 1


def test_mouse_boundary_discards_already_captured_neutral_and_held_pinch():
    drawing, router = setup_router()
    arm(router)
    started = start_pen(router)
    router.interrupt((started + 30) * 1_000_000)
    arm(router, started - 90)  # Fully captured before mouse release.
    pinch(router, started + 60, identity=2)
    assert not router.active and drawing.history.undo_count == 1
    arm(router, started + 150)
    second = start_pen(router, started + 300, identity=3)
    assert router.active
    assert router.cancel((second + 30) * 1_000_000)
    assert drawing.history.undo_count == 1
    assert not router.cancel((second + 60) * 1_000_000)


def test_button_target_must_be_stable_and_activation_cannot_repeat():
    drawing, router = setup_router()
    arm(router)
    move(router, message(160, State.PINCH_PENDING, Pose.PINCH), BoardTarget.REDO)
    move(router, message(190, State.PINCH_PENDING, Pose.PINCH), BoardTarget.UNDO)
    assert (
        move(router, message(220, State.DRAWING, Pose.PINCH, Action.BEGIN), BoardTarget.UNDO)
        is None
    )
    arm(router, 300, target=BoardTarget.REDO)
    assert pinch(router, 450, target=BoardTarget.REDO) == BoardTarget.REDO
    assert pinch(router, 530, target=BoardTarget.UNDO) is None
    arm(router, 650, target=BoardTarget.UNDO)
    assert pinch(router, 800, target=BoardTarget.UNDO) == BoardTarget.UNDO
    assert not drawing.document.page.strokes


def test_ambiguous_transition_resets_candidate_and_preserves_target_guard():
    _, router = setup_router()
    arm(router, target=BoardTarget.REDO)
    move(router, message(160, State.PINCH_PENDING, Pose.PINCH), BoardTarget.REDO)
    move(router, message(190, State.TRANSITION, Pose.UNKNOWN), BoardTarget.REDO)
    assert router.armed
    move(router, message(220, State.TRANSITION, Pose.UNKNOWN), BoardTarget.UNDO)
    assert not router.armed
    assert pinch(router, 250, target=BoardTarget.UNDO) is None
    arm(router, 400, target=BoardTarget.REDO)
    move(router, message(550, State.PINCH_PENDING, Pose.PINCH), BoardTarget.REDO)
    move(router, message(580, State.TRANSITION, Pose.UNKNOWN), BoardTarget.REDO)
    assert pinch(router, 610, target=BoardTarget.REDO) == BoardTarget.REDO


def test_palm_cannot_activate_button_and_generation_cannot_bridge():
    drawing, router = setup_router()
    arm(router)
    move(router, message(160, State.PALM_PENDING, Pose.PALM), BoardTarget.REDO)
    move(router, message(250, State.PALM_PENDING, Pose.PALM), BoardTarget.REDO)
    assert (
        move(router, message(340, State.ERASING, Pose.PALM, Action.BEGIN), BoardTarget.REDO) is None
    )
    arm(router, 400)
    started = start_pen(router, 550)
    move(router, message(started + 30, State.DRAWING, Pose.PINCH, Action.UPDATE, generation=2))
    assert drawing.history.undo_count == 1 and not router.active
    arm(router, started + 60, generation=1)  # Retired camera worker.
    assert pinch(router, started + 210, generation=2) is None and not router.active


def test_open_palm_does_not_select_the_eraser():
    drawing, router = setup_router()
    drawing.finish(drawing.begin_pen(Point(50, 50), BRUSH.ink))
    arm(router)
    move(router, message(160, State.PALM_PENDING, Pose.PALM))
    move(router, message(250, State.PALM_PENDING, Pose.PALM))
    move(router, message(340, State.ERASING, Pose.PALM, Action.BEGIN))
    assert not router.active and not drawing.preview.erased_ids
    assert len(drawing.document.page.strokes) == 1 and drawing.history.undo_count == 1


@pytest.mark.parametrize("loss", [State.LOST, State.PAUSED, State.REARMING, State.RECOVERING])
def test_interruption_discards_first_tap_without_later_ink(loss):
    drawing, router = setup_router()
    arm(router)
    pinch(router)
    open_index(router, 250, 310)
    move(router, message(340, loss, Pose.UNKNOWN))
    open_index(router, 370, 910)
    assert not router.active and drawing.history.undo_count == 0


def test_second_pinch_can_confirm_after_the_window_when_it_started_in_time():
    drawing, router = setup_router()
    drawing.finish(drawing.begin_pen(Point(50, 50), BRUSH.ink))
    arm(router)
    pinch(router)
    open_index(router, 250, 670)  # Second pinch starts before 700 ms.
    pinch(router, 690, identity=2)
    open_index(router, 780, 810, identity=2)
    assert drawing.preview.erased_ids and drawing.preview.ink is None


def test_late_second_pinch_remains_two_singles_during_ambiguous_hover():
    drawing, router = setup_router()
    arm(router)
    pinch(router)
    open_index(router, 250, 670)
    move(router, message(700, State.TRANSITION, Pose.UNKNOWN))
    move(router, message(730, State.TRANSITION, Pose.UNKNOWN))
    pinch(router, 760, identity=2)
    open_index(router, 850, 1330, identity=2)
    assert not router.active and not router.erasing and drawing.history.undo_count == 0


def test_single_pinch_in_eraser_mode_does_not_switch_to_pen():
    drawing, router = setup_router()
    drawing.finish(drawing.begin_pen(Point(50, 50), BRUSH.ink))
    arm(router)
    pinch(router)
    open_index(router, 250, 280)
    pinch(router, 310, identity=2)
    open_index(router, 400, 430, identity=2)
    pinch(router, 460, identity=3)
    open_index(router, 550, 1030, identity=3)
    assert router.active and router.erasing
    assert not drawing.document.page.strokes and drawing.preview.ink is None


def test_leaving_canvas_never_updates_at_previous_point_or_turns_into_command():
    drawing, router = setup_router()
    arm(router)
    started = start_pen(router)
    assert move(router, message(started + 30, State.HOVER, Pose.INDEX), BoardTarget.REDO) is None
    assert not router.active and len(drawing.document.page.strokes[0].points) == 1
    assert pinch(router, started + 60, identity=2, target=BoardTarget.REDO) is None
    move(router, message(started + 150, State.DRAWING, Pose.PINCH, Action.UPDATE, identity=2))
    assert not router.active
    open_index(router, started + 180, started + 210, identity=2)
    assert router.active and drawing.history.undo_count == 1
    move(router, message(started + 240, State.LOST, Pose.UNKNOWN))
    open_index(router, started + 270, started + 810)
    assert not router.active and drawing.history.undo_count == 2


def test_even_a_fresh_target_pinch_cannot_skip_cooldown():
    drawing, _ = setup_router()
    router = GestureInput(drawing, VisionSettings(cooldown_ms=800))
    arm(router, target=BoardTarget.REDO)
    assert pinch(router, target=BoardTarget.REDO) == BoardTarget.REDO
    arm(router, 260, target=BoardTarget.UNDO)
    assert pinch(router, 410, identity=2, target=BoardTarget.UNDO) is None
    arm(router, 880, target=BoardTarget.UNDO)
    assert pinch(router, 1030, identity=3, target=BoardTarget.UNDO) == BoardTarget.UNDO


def test_only_current_generation_and_timestamp_can_display_cursor():
    _, router = setup_router()
    prior = message(10, State.HOVER, Pose.INDEX)
    move(router, prior)
    assert router.can_display(prior)
    router.interrupt(20_000_000)
    assert not router.can_display(prior)
    move(router, message(30, State.HOVER, Pose.INDEX, generation=2))
    retired = message(35, State.HOVER, Pose.INDEX, generation=1)
    move(router, retired)
    assert not router.can_display(retired)
