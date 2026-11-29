"""Consumer-side intent routing and safety gates with deterministic time."""

from dataclasses import replace

from airboard.application.drawing import DrawingSession
from airboard.application.gesture_input import BoardTarget, Brush, GestureInput
from airboard.application.vision import Packet
from airboard.domain.canvas import CanvasDocument, InkStyle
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


def test_pinch_commit_end_and_neutral_reacquisition():
    drawing, router = setup_router()
    pinch(router)
    assert not router.active
    arm(router, 240)
    pinch(router, 390)
    assert router.active and drawing.preview.ink is not None
    move(router, message(480, State.DRAWING, Pose.PINCH, Action.UPDATE))
    move(router, message(510, State.LOST, Pose.UNKNOWN, Action.END))
    assert not router.active and len(drawing.document.page.strokes) == 1
    pinch(router, 530, identity=2)
    assert not router.active and drawing.history.undo_count == 1
    arm(router, 650)
    pinch(router, 800, identity=2)
    router.interrupt(890_000_000)
    assert drawing.history.undo_count == 2 and len(drawing.document.page.strokes) == 2


def test_mouse_boundary_discards_already_captured_neutral_and_held_pinch():
    drawing, router = setup_router()
    arm(router)
    pinch(router)
    router.interrupt(260_000_000)
    arm(router, 130)  # Fully captured before mouse release.
    pinch(router, 300, identity=2)
    assert not router.active and drawing.history.undo_count == 1
    arm(router, 420)
    pinch(router, 570, identity=3)
    assert router.active
    assert router.cancel(650_000_000)
    assert drawing.history.undo_count == 1
    assert not router.cancel(660_000_000)


def test_button_target_must_be_stable_and_activation_cannot_repeat():
    drawing, router = setup_router()
    arm(router)
    move(router, message(160, State.PINCH_PENDING, Pose.PINCH), BoardTarget.CLEAR)
    move(router, message(190, State.PINCH_PENDING, Pose.PINCH), BoardTarget.UNDO)
    assert (
        move(router, message(220, State.DRAWING, Pose.PINCH, Action.BEGIN), BoardTarget.UNDO)
        is None
    )
    arm(router, 300, target=BoardTarget.CLEAR)
    assert pinch(router, 450, target=BoardTarget.CLEAR) == BoardTarget.CLEAR
    assert pinch(router, 530, target=BoardTarget.CONFIRM) is None
    arm(router, 650, target=BoardTarget.CONFIRM)
    assert pinch(router, 800, target=BoardTarget.CONFIRM) == BoardTarget.CONFIRM
    assert not drawing.document.page.strokes


def test_ambiguous_transition_resets_candidate_and_preserves_target_guard():
    _, router = setup_router()
    arm(router, target=BoardTarget.CLEAR)
    move(router, message(160, State.PINCH_PENDING, Pose.PINCH), BoardTarget.CLEAR)
    move(router, message(190, State.TRANSITION, Pose.UNKNOWN), BoardTarget.CLEAR)
    assert router.armed
    move(router, message(220, State.TRANSITION, Pose.UNKNOWN), BoardTarget.UNDO)
    assert not router.armed
    assert pinch(router, 250, target=BoardTarget.UNDO) is None
    arm(router, 400, target=BoardTarget.CLEAR)
    move(router, message(550, State.PINCH_PENDING, Pose.PINCH), BoardTarget.CLEAR)
    move(router, message(580, State.TRANSITION, Pose.UNKNOWN), BoardTarget.CLEAR)
    assert pinch(router, 610, target=BoardTarget.CLEAR) == BoardTarget.CLEAR


def test_palm_cannot_activate_button_and_generation_cannot_bridge():
    drawing, router = setup_router()
    arm(router)
    move(router, message(160, State.PALM_PENDING, Pose.PALM), BoardTarget.CLEAR)
    move(router, message(250, State.PALM_PENDING, Pose.PALM), BoardTarget.CLEAR)
    assert (
        move(router, message(340, State.ERASING, Pose.PALM, Action.BEGIN), BoardTarget.CLEAR)
        is None
    )
    arm(router, 400)
    pinch(router, 550)
    move(router, message(650, State.DRAWING, Pose.PINCH, Action.UPDATE, generation=2))
    assert drawing.history.undo_count == 1 and not router.active
    arm(router, 690, generation=1)  # Retired camera worker.
    assert pinch(router, 850, generation=2) is None and not router.active


def test_palm_and_selected_eraser_remove_strokes_using_existing_commands():
    drawing, router = setup_router()
    drawing.finish(drawing.begin_pen(Point(50, 50), BRUSH.ink))
    arm(router)
    move(router, message(160, State.PALM_PENDING, Pose.PALM))
    move(router, message(250, State.PALM_PENDING, Pose.PALM))
    move(router, message(340, State.ERASING, Pose.PALM, Action.BEGIN))
    assert router.active and drawing.preview.erased_ids
    move(router, message(370, State.REARMING, Pose.INDEX, Action.END))
    assert not drawing.document.page.strokes and drawing.undo()
    arm(router, 410)
    pinch(router, 560, identity=2, brush=replace(BRUSH, erase=True))
    move(router, message(650, State.LOST, Pose.UNKNOWN, Action.END, identity=2))
    assert not drawing.document.page.strokes


def test_leaving_canvas_never_updates_at_previous_point_or_turns_into_command():
    drawing, router = setup_router()
    arm(router)
    pinch(router)
    assert (
        move(router, message(250, State.DRAWING, Pose.PINCH, Action.UPDATE), BoardTarget.CLEAR)
        is None
    )
    assert not router.active and len(drawing.document.page.strokes[0].points) == 1


def test_even_a_fresh_target_pinch_cannot_skip_cooldown():
    drawing, _ = setup_router()
    router = GestureInput(drawing, VisionSettings(cooldown_ms=800))
    arm(router, target=BoardTarget.CLEAR)
    assert pinch(router, target=BoardTarget.CLEAR) == BoardTarget.CLEAR
    arm(router, 260, target=BoardTarget.CONFIRM)
    assert pinch(router, 410, identity=2, target=BoardTarget.CONFIRM) is None
    arm(router, 880, target=BoardTarget.CONFIRM)
    assert pinch(router, 1030, identity=3, target=BoardTarget.CONFIRM) == BoardTarget.CONFIRM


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
