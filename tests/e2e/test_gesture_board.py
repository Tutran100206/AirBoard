"""Exercise live packet routing through Qt with a deterministic camera worker."""

from time import perf_counter_ns

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import Packet, SessionState, VisionSession
from airboard.domain.canvas import CanvasDocument
from airboard.domain.commands import CommandManager
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import Action, Interaction, State
from airboard.domain.vision import Pose, VisionSettings
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.presentation.whiteboard_window import WhiteboardWindow
from tests.unit.test_vision_pipeline import FakeWorker

LEFT = Qt.MouseButton.LeftButton
PAPER = Point(0.35, 0.37)


class Replay:
    def __init__(self, qtbot, tmp_path):
        self.now = perf_counter_ns() - 5_000_000_000
        self.sequence = 0
        self.drawing = DrawingSession(CommandManager(CanvasDocument.blank()))
        self.worker = FakeWorker()
        self.session = VisionSession(lambda _: self.worker, lambda: self.now, VisionSettings())
        settings = SettingsSession(JsonSettingsStore(tmp_path / "settings.json", load_defaults()))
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

    def feed(self, state, pose, action=Action.NONE, point=PAPER, identity=1):
        self.now += 33_333_333
        self.sequence += 1
        captured = self.now - 10_000
        event = Interaction(action, state, identity, point)
        self.worker.items = (
            Packet(1, self.sequence, self.sequence, captured, captured + 1, 0, 0, pose, event),
        )
        self.panel._tick()

    def neutral(self, point=PAPER):
        for _ in range(5):
            self.feed(State.HOVER, Pose.INDEX, point=point)

    def pinch(self, point=PAPER, identity=1):
        self.feed(State.PINCH_PENDING, Pose.PINCH, point=point)
        self.feed(State.PINCH_PENDING, Pose.PINCH, point=point)
        self.feed(State.DRAWING, Pose.PINCH, Action.BEGIN, point, identity)

    def lose(self, identity=1):
        self.feed(State.LOST, Pose.UNKNOWN, Action.END, None, identity)


@pytest.fixture
def replay(qtbot, tmp_path):
    return Replay(qtbot, tmp_path)


def test_pinch_marks_qt_canvas_lost_hand_and_mouse_preemption(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.pinch()
    assert drawing.preview.ink is not None and board.canvas._gesture is not None
    replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE, Point(0.45, 0.50))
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
    replay.pinch(Point(0.75, 0.37), identity=2)
    replay.lose(identity=2)
    assert len(drawing.document.page.strokes) == 3
    first, manual, last = drawing.document.page.strokes
    assert len(first.points) == 2 and len(manual.points) == len(last.points) == 1
    assert first.points[-1].x < last.points[0].x


def test_actual_toolbar_modal_requires_a_fresh_pinch_clear_then_undo(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    qtbot.mouseClick(board.canvas, LEFT, pos=board.canvas.page_rect().center().toPoint())
    original = drawing.document
    clear = Point(board.clear_button.geometry().center().x() / board.toolbar.width(), 0.92)
    replay.neutral(clear)
    replay.pinch(clear)
    qtbot.waitUntil(
        lambda: (
            QApplication.activeModalWidget() is board._clear_dialog
            and board._clear_dialog is not None
        )
    )
    dialog = board._clear_dialog
    assert dialog is not None and replay.session.state == SessionState.RUNNING
    qtbot.waitUntil(dialog.isActiveWindow)
    confirm = Point(0.75, 0.92)
    for _ in range(10):
        replay.feed(State.DRAWING, Pose.PINCH, Action.UPDATE, confirm)
    assert dialog.isVisible() and drawing.document == original
    replay.lose()
    replay.neutral(confirm)
    replay.pinch(confirm, identity=2)
    qtbot.waitUntil(lambda: not board._dialog_open)
    assert not drawing.document.page.strokes
    board.undo()
    assert drawing.document == original


def test_camera_latch_and_explicit_pause_force_release_to_rearm(qtbot, replay):
    board, drawing = replay.window, replay.drawing
    replay.neutral()
    replay.pinch()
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
    replay.pinch(identity=3)
    replay.worker.error = "Camera disconnected."
    replay.panel._tick()
    assert replay.session.state == SessionState.STOPPING
    assert len(drawing.document.page.strokes) == 2 and not board._gestures.active
    QApplication.sendEvent(board, QEvent(QEvent.Type.WindowDeactivate))
    assert drawing.history.undo_count == 2
