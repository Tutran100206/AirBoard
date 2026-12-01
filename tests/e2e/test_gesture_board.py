"""Exercise live packet routing through Qt with a deterministic camera worker."""

from dataclasses import replace
from time import perf_counter_ns

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import Frame, Packet, SessionState, VisionPipeline, VisionSession
from airboard.domain.canvas import CanvasDocument
from airboard.domain.canvas_gestures import GestureBindings
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import Action, Interaction, State
from airboard.domain.pair_gestures import PairState, PairView
from airboard.domain.vision import Hand, Landmark, Pose, VisionSettings
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.presentation.whiteboard_window import WhiteboardWindow
from tests.fixtures.vision import curved_pinch, relaxed_palm
from tests.unit.test_vision_pipeline import FakeWorker

LEFT = Qt.MouseButton.LeftButton
PAPER = Point(0.35, 0.37)


class Replay:
    def __init__(self, qtbot, tmp_path, *, enable_pair=False):
        self.now = perf_counter_ns() - 5_000_000_000
        self.sequence = 0
        self.vision = VisionPipeline(VisionSettings(), mirror=False, pointer_only=True)
        self.drawing = DrawingSession(CommandManager(CanvasDocument.blank()))
        self.worker = FakeWorker()
        self.session = VisionSession(lambda _: self.worker, lambda: self.now, VisionSettings())
        settings = SettingsSession(JsonSettingsStore(tmp_path / "settings.json", load_defaults()))
        if enable_pair:
            settings.change_preferences(
                settings.settings.theme, GestureBindings(two_hand_navigation=True)
            )
        self.window = WhiteboardWindow(
            self.drawing, settings, lambda *_: self.session, clock=lambda: self.now
        )
        qtbot.addWidget(self.window, before_close_func=WhiteboardWindow.cleanup)
        self.window.show()
        self.window.activateWindow()
        qtbot.waitExposed(self.window)
        qtbot.wait(40)
        qtbot.waitUntil(self.window.isActiveWindow)
        self.panel = self.window.camera_panel
        assert self.panel is not None
        self.panel._start()
        self.panel._timer.stop()  # The harness drives the same polling slot explicitly.

    def feed(self, state, pose, action=Action.NONE, point=PAPER, identity=1, pair=None):
        self.now += 33_333_333
        self.sequence += 1
        captured = self.now - 10_000
        event = Interaction(action, state, identity, point)
        self.worker.items = (
            Packet(
                1, self.sequence, self.sequence, captured, captured + 1, 0, 0, pose, event, pair
            ),
        )
        self.panel._tick()

    def neutral(self, point=PAPER):
        for _ in range(5):
            self.feed(State.HOVER, Pose.INDEX, point=point)

    def pinch(self, point=PAPER, identity=1):
        self.feed(State.PINCH_PENDING, Pose.PINCH, point=point)
        self.feed(State.PINCH_PENDING, Pose.PINCH, point=point)
        self.feed(State.DRAWING, Pose.PINCH, Action.BEGIN, point, identity)

    def start_pen(self, point=PAPER, identity=1):
        self.pinch(point, identity)
        self.feed(State.RELEASING, Pose.INDEX, Action.END, point, identity)
        for _ in range(15):
            self.feed(State.HOVER, Pose.INDEX, point=point, identity=identity)

    def lose(self, identity=1):
        self.feed(State.LOST, Pose.UNKNOWN, Action.END, None, identity)

    def observe(self, sample: Hand | None, x: float = PAPER.x) -> Pose:
        hands = ()
        if sample is not None:
            tip = sample.landmarks[8]
            points = tuple(
                Landmark(x + (p.x - tip.x) * 0.45, PAPER.y + (p.y - tip.y) * 0.45, p.z)
                for p in sample.landmarks
            )
            hands = (replace(sample, landmarks=points),)
        self.now += 33_333_333
        self.sequence += 1
        stamp = self.now - 10_000
        frame = Frame(self.sequence, stamp, 8, 8, bytes(192))
        pose, event = self.vision.process(frame, hands)
        self.worker.items = (
            Packet(1, frame.sequence, frame.sequence, stamp, stamp + 1, 0, 0, pose, event),
        )
        self.panel._tick()
        return pose


@pytest.fixture
def replay(qtbot, tmp_path):
    return Replay(qtbot, tmp_path)


def test_two_hand_view_does_not_edit_and_rearms_after_loss(qtbot, tmp_path):
    harness = Replay(qtbot, tmp_path, enable_pair=True)
    board, drawing = harness.window, harness.drawing

    def update(pair):
        harness.feed(State.LOST, Pose.UNKNOWN, point=None, pair=pair)

    before = board.canvas.page_rect()
    update(PairView(PairState.READY))
    update(PairView(PairState.ACTIVE, Point(0.5, 0.5), 0.4))
    update(PairView(PairState.ACTIVE, Point(0.6, 0.5), 0.6))
    zoomed = board.canvas.page_rect()
    assert zoomed.width() == pytest.approx(before.width() * 1.5)
    assert zoomed.center().x() > before.center().x()
    assert board.zoom_fit_button.text() == "150%"
    assert board.hand_status.text() == "Two-hand zoom and pan"
    update(None)
    update(PairView(PairState.ACTIVE, Point(0.5, 0.5), 0.4))
    update(PairView(PairState.ACTIVE, Point(0.4, 0.5), 0.2))
    assert board.canvas.page_rect() == zoomed
    assert drawing.history.undo_count == 0


def test_pinch_marks_qt_canvas_lost_hand_and_mouse_preemption(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.start_pen()
    assert drawing.preview.ink is not None and board.canvas._gesture is not None
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.45, 0.50))
    board.canvas.grab()
    assert (
        board.canvas._gesture_timing.total > 0 and "Capture→paint" in board.canvas.gesture_metrics()
    )
    mouse = board.canvas.page_rect().center().toPoint()
    qtbot.mousePress(board.canvas, LEFT, pos=mouse)
    assert len(drawing.document.page.strokes) == 1 and board.canvas.active
    replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE, Point(0.80, 0.45))
    qtbot.mouseRelease(board.canvas, LEFT, pos=mouse)
    replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE)
    assert len(drawing.document.page.strokes) == 2 and drawing.preview.ink is None
    replay.lose()
    replay.neutral()
    replay.start_pen(Point(0.75, 0.37), identity=2)
    replay.lose(identity=2)
    assert len(drawing.document.page.strokes) == 3
    first, manual, last = drawing.document.page.strokes
    assert len(first.points) == 2 and len(manual.points) == len(last.points) == 1
    assert first.points[-1].x < last.points[0].x


def test_thumb_index_control_draws_and_erases_with_other_fingers_open(replay):
    board, drawing = replay.window, replay.drawing
    observe = replay.observe
    neutral = relaxed_palm()
    points = list(neutral.landmarks)
    points[6:9] = [points[5]] * 3
    ambiguous = replace(neutral, landmarks=tuple(points))
    curled = curved_pinch()
    pinch = replace(curled, landmarks=(*curled.landmarks[:9], *neutral.landmarks[9:]))

    for _ in range(5):
        observe(neutral)
    assert board.hand_status.text() == "Hand ready"
    assert observe(ambiguous) == Pose.UNKNOWN
    assert board.hand_status.text() == "Hand ready"
    for _ in range(3):
        observe(pinch)
    assert board.hand_status.text() == "Release pinch"
    assert drawing.preview.ink is None
    assert observe(ambiguous) == Pose.UNKNOWN
    for _ in range(18):
        observe(neutral)
    assert board.hand_status.text() == "Hand drawing"
    observe(neutral, PAPER.x + 0.012)
    last_cursor = board.canvas._gesture
    observe(pinch)
    assert board.canvas._gesture == last_cursor
    observe(neutral, PAPER.x + 0.024)
    assert board.hand_status.text() == "Hand drawing" and drawing.history.undo_count == 0
    observe(None)
    assert len(drawing.document.page.strokes) == 1 and drawing.history.undo_count == 1
    for _ in range(31):
        observe(None)
    for _ in range(5):
        observe(pinch)
    assert drawing.preview.ink is None and board.hand_status.text() == "Point to rearm"
    for _ in range(5):
        observe(neutral)
    assert observe(ambiguous) == Pose.UNKNOWN
    for _ in range(2):
        for _ in range(3):
            observe(pinch)
        for _ in range(3):
            observe(neutral)
    assert board.hand_status.text() == "Hand erasing"
    for _ in range(2):
        for _ in range(3):
            observe(pinch)
        for _ in range(3):
            observe(neutral)
    assert board.hand_status.text() == "Hand ready"
    assert drawing.preview.ink is None and not drawing.preview.erased_ids
    assert not drawing.document.page.strokes and drawing.history.undo_count == 2


def test_leaving_and_returning_to_paper_preserves_mode_without_bridging(replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.start_pen(Point(0.25, 0.73))
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.27, 0.81))
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.30, 0.84))
    assert board.hand_status.text() == "Return to canvas" and board._hot_button is None
    replay.feed(State.OUTSIDE, Pose.INDEX, point=None)
    assert len(drawing.document.page.strokes) == 1 and drawing.preview.ink is None
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.76, 0.77))
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.77, 0.73))
    assert board.hand_status.text() == "Hand drawing"
    replay.lose()
    first, second = drawing.document.page.strokes
    assert len(first.points) == len(second.points) == 2
    assert max(p.x for p in first.points) < min(p.x for p in second.points)
    replay.neutral()
    assert drawing.preview.ink is None and board.hand_status.text() == "Hand ready"


def test_brief_detection_gap_resumes_pen_with_a_separate_stroke(replay):
    board, drawing = replay.window, replay.drawing
    neutral = relaxed_palm()
    pinch = curved_pinch()
    for _ in range(5):
        replay.observe(neutral)
    for _ in range(3):
        replay.observe(pinch)
    for _ in range(18):
        replay.observe(neutral)
    replay.observe(neutral, PAPER.x + 0.02)
    for _ in range(25):
        replay.observe(None)
    assert board.hand_status.text() == "Waiting for hand"
    assert drawing.preview.ink is None and board.canvas._gesture is None
    (first,) = drawing.document.page.strokes
    assert len(first.points) == 2 and drawing.history.undo_count == 1
    for _ in range(4):
        replay.observe(neutral, PAPER.x + 0.12)
        assert drawing.preview.ink is None
    replay.observe(neutral, PAPER.x + 0.12)
    assert board.hand_status.text() == "Hand drawing"
    replay.observe(neutral, PAPER.x + 0.14)
    replay.observe(None)
    _, second = drawing.document.page.strokes
    assert len(second.points) == 2 and max(p.x for p in first.points) < min(
        p.x for p in second.points
    )
    assert drawing.history.undo_count == 2


def test_single_rejected_wrist_jump_rearms_pen_without_a_stray_segment(replay):
    board, drawing = replay.window, replay.drawing
    neutral, pinch = relaxed_palm(), curved_pinch()
    for _ in range(5):
        replay.observe(neutral)
    for _ in range(3):
        replay.observe(pinch)
    for _ in range(18):
        replay.observe(neutral)
    replay.observe(neutral, 0.37)
    replay.observe(neutral, 0.75)  # A detected wrist jumps beyond the accepted motion limit.
    assert board.hand_status.text() == "Waiting for hand"
    (first,) = drawing.document.page.strokes
    assert len(first.points) == 2
    for _ in range(4):
        replay.observe(neutral, 0.44)
        assert drawing.preview.ink is None
    replay.observe(neutral, 0.44)
    assert board.hand_status.text() == "Hand drawing"
    assert len(drawing.preview.ink.points) == 1
    assert drawing.preview.ink.points[0].x == pytest.approx(0.44 * drawing.document.page.width)
    replay.observe(neutral, 0.46)
    replay.observe(None)
    _, second = drawing.document.page.strokes
    assert first.points[-1].x < second.points[0].x and len(second.points) == 2
    assert drawing.history.undo_count == 2


def test_hand_ink_rounds_a_sampled_turn_without_delaying_the_tip(replay):
    drawing = replay.drawing
    page = drawing.document.page
    replay.neutral()
    replay.start_pen()
    corner = Point(0.45, PAPER.y)
    last = Point(corner.x, 0.47)
    doc_corner = Point(corner.x * page.width, corner.y / 0.82 * page.height)
    doc_last = Point(last.x * page.width, last.y / 0.82 * page.height)
    replay.feed(State.HOVER, Pose.INDEX, point=corner)
    assert drawing.preview.ink.points[-1] == doc_corner
    replay.feed(State.HOVER, Pose.INDEX, point=last)
    rounded = drawing.preview.ink.points
    assert len(rounded) == 5 and rounded[-1] == doc_last
    assert rounded[1].x < doc_corner.x and rounded[1].y == doc_corner.y
    assert rounded[2].x < doc_corner.x and rounded[2].y > doc_corner.y
    assert rounded[3].x == doc_corner.x and rounded[3].y > doc_corner.y
    replay.lose()
    assert drawing.document.page.strokes[0].points == rounded
    assert drawing.undo() and not drawing.document.page.strokes


def test_clear_toolbar_button_does_not_accept_hand_activation(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    qtbot.mouseClick(board.canvas, LEFT, pos=board.canvas.page_rect().center().toPoint())
    original = drawing.document
    clear = Point(board.clear_button.geometry().center().x() / board.toolbar.width(), 0.92)
    replay.neutral(clear)
    assert board._hot_button is None
    replay.pinch(clear)
    for _ in range(10):
        replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE, clear)
    assert QApplication.activeModalWidget() is None and drawing.document == original
    undo = Point(board.undo_button.geometry().center().x() / board.toolbar.width(), 0.92)
    replay.neutral(undo)
    assert board._hot_button is board.undo_button
    replay.pinch(undo)
    assert not drawing.document.page.strokes


def test_clear_modal_ignores_hand_packets_and_supports_undo_with_camera_on(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.start_pen()
    replay.feed(State.HOVER, Pose.INDEX, point=Point(0.45, 0.50))
    assert drawing.preview.ink is not None
    board.canvas.setFocus()
    qtbot.keyClick(
        board.canvas,
        Qt.Key.Key_Delete,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    dialog = board._clear_dialog
    assert dialog is not None and replay.session.state == SessionState.RUNNING
    qtbot.waitUntil(lambda: QApplication.activeModalWidget() is dialog and dialog.isActiveWindow())
    original = drawing.document
    assert len(original.page.strokes) == 1 and drawing.preview.ink is None

    cancel = Point(0.25, 0.92)
    replay.neutral(cancel)
    replay.pinch(cancel)
    assert dialog.isVisible() and drawing.document == original
    confirm = Point(0.75, 0.92)
    replay.neutral(confirm)
    replay.pinch(confirm)
    replay.neutral()
    replay.start_pen()
    assert dialog.isVisible() and drawing.document == original
    assert board._hot_button is None and drawing.preview.ink is None

    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: not board._dialog_open)
    assert drawing.document == original and replay.session.state == SessionState.RUNNING
    if QApplication.platformName() == "offscreen":
        board.activateWindow()
    qtbot.waitUntil(board.isActiveWindow)
    replay.pinch()
    assert not board._gestures.armed and drawing.preview.ink is None
    replay.neutral()
    assert board._gestures.armed

    qtbot.mouseClick(board.clear_button, LEFT)
    dialog = board._clear_dialog
    assert dialog is not None
    qtbot.waitUntil(lambda: QApplication.activeModalWidget() is dialog and dialog.isActiveWindow())
    qtbot.mouseClick(dialog.button(QMessageBox.StandardButton.Yes), LEFT)
    qtbot.waitUntil(lambda: not board._dialog_open)
    assert not drawing.document.page.strokes
    if QApplication.platformName() == "offscreen":
        board.activateWindow()
    qtbot.waitUntil(board.isActiveWindow)
    qtbot.keyClick(board.canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert drawing.document == original


def test_camera_latch_and_explicit_pause_force_release_to_rearm(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.start_pen()
    qtbot.mouseClick(board.pause_button, LEFT)
    assert len(drawing.document.page.strokes) == 1 and board.pause_button.isChecked()
    replay.lose()
    replay.neutral()
    replay.pinch(identity=2)
    assert not board._gestures.active
    board.canvas.setFocus()
    qtbot.keyClick(board.canvas, Qt.Key.Key_Space)
    assert not board.pause_button.isChecked()
    replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE, identity=2)
    assert not board._gestures.active
    replay.lose(identity=2)
    replay.neutral()
    replay.start_pen(identity=3)
    replay.worker.error = "Camera disconnected."
    replay.panel._tick()
    assert replay.session.state == SessionState.STOPPING
    assert len(drawing.document.page.strokes) == 2 and not board._gestures.active
    QApplication.sendEvent(board, QEvent(QEvent.Type.WindowDeactivate))
    assert drawing.history.undo_count == 2
