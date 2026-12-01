"""Camera-independent Qt workflows for drawing, dialogs, focus and preview faults."""

import json
import os
from threading import Event
from time import perf_counter_ns

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QAccessible, QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QMessageBox, QPushButton

from airboard.application.drawing import DrawingSession
from airboard.application.settings import SettingsSession
from airboard.application.vision import Preview, SessionState, VisionSession
from airboard.domain.canvas import CanvasDocument, ObjectKind
from airboard.domain.canvas_gestures import CanvasMode, GestureBindings
from airboard.domain.commands import CommandManager, HistoryLimits
from airboard.domain.gesture_state import Action
from airboard.domain.settings import Theme
from airboard.domain.vision import VisionSettings
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.infrastructure.project_files import JsonProjectStore
from airboard.main import main
from airboard.presentation.whiteboard_window import SettingsDialog, WhiteboardWindow, surface_colors
from tests.unit.test_vision_pipeline import FakeWorker, packet

LEFT = Qt.MouseButton.LeftButton
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


@pytest.fixture
def make_board(qtbot, tmp_path):
    def factory(camera=None, limits=None, bad_settings=False, project_store=None):
        path = tmp_path / "settings.json"
        if bad_settings:
            path.write_text("preserve this", encoding="utf-8")
        settings = SettingsSession(JsonSettingsStore(path, load_defaults()))
        drawing = DrawingSession(CommandManager(CanvasDocument.blank(480, 270), limits))
        window = WhiteboardWindow(drawing, settings, camera, project_store=project_store)
        qtbot.addWidget(window, before_close_func=WhiteboardWindow.cleanup)
        window.show()
        window.activateWindow()
        qtbot.waitExposed(window)
        # Windows delivers activation and focus through the native message queue.
        qtbot.wait(40)
        qtbot.waitUntil(window.isActiveWindow)
        return window, drawing, settings, path

    return factory


def position(window: WhiteboardWindow, x: float, y: float) -> QPoint:
    rect = window.canvas.page_rect()
    return QPoint(round(rect.left() + rect.width() * x), round(rect.top() + rect.height() * y))


def move_held(window: WhiteboardWindow, point: QPoint) -> None:
    # A held-button sample delivered to the widget that owns the drag, also on offscreen CI.
    event = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(point),
        QPointF(window.canvas.mapToGlobal(point)),
        Qt.MouseButton.NoButton,
        LEFT,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(window.canvas, event)


def pixel(window: WhiteboardWindow, point: QPoint) -> QColor:
    capture = window.canvas.grab()
    dpr = capture.devicePixelRatio()
    return capture.toImage().pixelColor(round(point.x() * dpr), round(point.y() * dpr))


def click_modal(qtbot, choice: QMessageBox.StandardButton) -> None:
    def click() -> None:
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, QMessageBox)
        button = dialog.button(choice)
        assert button is not None
        qtbot.mouseClick(button, LEFT)

    QTimer.singleShot(30, click)


def restore_canvas_focus(qtbot, window: WhiteboardWindow) -> None:
    """Allow Windows to finish the native modal close before sending another shortcut."""
    window.activateWindow()
    window.canvas.setFocus()
    qtbot.wait(40)
    qtbot.waitUntil(
        lambda: (
            QApplication.activeWindow() is window
            and QApplication.activeModalWidget() is None
            and window.canvas.hasFocus()
        )
    )


def test_draw_dot_and_freehand_with_style_visible_pixels_and_keyboard_history(qtbot, make_board):
    window, drawing, _, _ = make_board()
    center = position(window, 0.45, 0.5)
    assert pixel(window, center) == QColor("#ffffff")
    qtbot.mouseClick(window.swatches[1], LEFT)
    window.size_choice.setCurrentIndex(window.size_choice.findData(12))
    qtbot.mouseClick(window.canvas, LEFT, pos=center)
    (dot,) = drawing.document.page.strokes
    assert (len(dot.points), dot.style.width, dot.style.rgba) == (1, 12, (36, 90, 192, 255))
    assert pixel(window, center) == QColor("#245ac0")
    assert "Unsaved" in window.windowTitle()
    start, elbow, end = (
        position(window, 0.1, 0.2),
        position(window, 0.2, 0.3),
        position(window, 0.4, 0.3),
    )
    qtbot.mousePress(window.canvas, LEFT, pos=start)
    move_held(window, elbow)
    assert drawing.preview.ink is not None and pixel(window, elbow) == QColor("#245ac0")
    qtbot.mouseRelease(window.canvas, LEFT, pos=end)
    assert len(drawing.document.page.strokes[-1].points) == 3
    before = drawing.document
    qtbot.keyClick(window.canvas, Qt.Key.Key_Z, CTRL)
    assert drawing.document.page.strokes == (dot,) and window.redo_button.isEnabled()
    qtbot.keyClick(window.canvas, Qt.Key.Key_Y, CTRL)
    assert drawing.document == before
    qtbot.mouseClick(window.undo_button, LEFT)
    qtbot.keyClick(window.undo_button, Qt.Key.Key_Z, CTRL | SHIFT)
    assert drawing.document == before


def test_project_file_menu_round_trip_and_failed_open(qtbot, make_board, monkeypatch, tmp_path):
    store = JsonProjectStore()
    window, drawing, _, _ = make_board(project_store=store)
    assert window._files is not None
    path = tmp_path / "notes.airboard"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(path), ""))
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.5))
    snapshot = drawing.document
    qtbot.keyClick(window.canvas, Qt.Key.Key_S, CTRL)
    qtbot.waitUntil(lambda: not window._files.busy and path.exists())
    assert store.load(path).document == snapshot
    assert "notes" in window.windowTitle() and not drawing.history.dirty

    qtbot.keyClick(window.canvas, Qt.Key.Key_N, CTRL)
    assert not drawing.document.page.strokes
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    qtbot.keyClick(window.canvas, Qt.Key.Key_O, CTRL)
    qtbot.waitUntil(lambda: not window._files.busy and drawing.document == snapshot)
    assert drawing.history.undo_count == 0 and not drawing.history.dirty

    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.7, 0.5))
    dirty = drawing.document
    path.write_bytes(b"{ damaged")
    window._files.open()
    qtbot.waitUntil(lambda: not window._files.busy)
    assert drawing.document == dirty and drawing.history.dirty
    assert "damaged" in window.statusBar().currentMessage()


def test_background_save_preserves_dirty_flag_for_new_edits(
    qtbot, make_board, monkeypatch, tmp_path
):
    entered, resume = Event(), Event()

    class PausingStore(JsonProjectStore):
        def save(self, path, document, expected):
            entered.set()
            assert resume.wait(5)
            return super().save(path, document, expected)

    store = PausingStore()
    window, drawing, _, _ = make_board(project_store=store)
    assert window._files is not None
    path = tmp_path / "snapshot.airboard"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(path), ""))
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.5))
    first = drawing.document
    window._files.save()
    try:
        qtbot.waitUntil(entered.is_set)
        qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.7, 0.5))
        assert drawing.document != first
        assert not window.close()
    finally:
        resume.set()
    qtbot.waitUntil(lambda: not window._files.busy)
    assert store.load(path).document == first
    assert drawing.history.dirty


def test_save_then_reopen_same_file_uses_new_revision(qtbot, make_board, monkeypatch, tmp_path):
    window, drawing, _, _ = make_board(project_store=JsonProjectStore())
    assert window._files is not None
    path = tmp_path / "reopen.airboard"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(path), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Save)
    window._files.save()
    qtbot.waitUntil(lambda: path.exists() and not window._files.busy)
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.5))
    edited = drawing.document
    window._files.open()
    qtbot.waitUntil(lambda: not window._files.busy and not drawing.history.dirty)
    assert drawing.document == edited
    assert JsonProjectStore().load(path).document == edited


def test_page_menu_and_zoom_preserve_geometry_and_page_history(qtbot, make_board):
    window, drawing, _, _ = make_board(project_store=JsonProjectStore())
    first = drawing.document.page.id
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.5))
    page_one = drawing.document.page
    qtbot.keyClick(window.canvas, Qt.Key.Key_N, CTRL | SHIFT)
    assert len(drawing.document.pages) == 2
    second = drawing.document.page.id
    before_zoom = window.canvas.page_rect()
    at = QPointF(position(window, 0.4, 0.5))
    anchor = window.canvas.document_point(at)
    window.canvas.zoom_by(2, at)
    assert window.canvas.page_rect().width() > before_zoom.width()
    assert window.zoom_fit_button.text() == "200%"
    actual = window.canvas.document_point(at)
    assert anchor is not None and actual is not None
    assert actual.x == pytest.approx(anchor.x) and actual.y == pytest.approx(anchor.y)
    qtbot.mouseClick(window.canvas, LEFT, pos=at.toPoint())
    assert drawing.document.page.strokes[0].points[0].x == pytest.approx(anchor.x)
    window._pages.selector.activated.emit(0)
    assert drawing.document.page == page_one and drawing.document.page.id == first
    assert window.canvas.page_rect().width() == before_zoom.width()
    window.undo()
    assert drawing.document.page.id == second and not drawing.document.page.strokes
    qtbot.mouseClick(window.zoom_in_button, LEFT)
    assert window.zoom_fit_button.text() == "125%"
    assert window.canvas.page_rect().width() > before_zoom.width()
    qtbot.mouseClick(window.zoom_out_button, LEFT)
    assert window.zoom_fit_button.text() == "100%"
    qtbot.mouseClick(window.zoom_in_button, LEFT)
    qtbot.mouseClick(window.zoom_fit_button, LEFT)
    assert window.zoom_fit_button.text() == "100%"
    assert window.canvas.page_rect() == before_zoom


def test_presentation_uses_full_screen_and_both_exit_paths(qtbot, make_board):
    window, drawing, _, _ = make_board()
    canvas = window.canvas
    qtbot.mouseClick(canvas, LEFT, pos=position(window, 0.5, 0.5))
    saved_ink = drawing.document.page.strokes
    window.showMaximized()
    qtbot.waitUntil(window.isMaximized)
    qtbot.keyClick(canvas, Qt.Key.Key_F11)
    qtbot.waitUntil(window.isFullScreen)
    assert window.exit_presentation.isVisible() and not window.camera_button.isVisible()
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    qtbot.waitUntil(window.isMaximized)
    assert not window.exit_presentation.isVisible() and window.camera_button.isVisible()
    qtbot.keyClick(canvas, Qt.Key.Key_F11)
    qtbot.waitUntil(window.isFullScreen)
    qtbot.mouseClick(window.exit_presentation, LEFT)
    qtbot.waitUntil(window.isMaximized)
    assert canvas.hasFocus()
    assert drawing.document.page.strokes == saved_ink


def test_high_zoom_keeps_canvas_padding_free_of_page_paint(qtbot, make_board):
    window, _, _, _ = make_board()
    canvas = window.canvas
    outside = QPoint(3, canvas.height() // 2)
    stage_color = pixel(window, outside)
    canvas.zoom_by(8)
    assert canvas.page_rect().contains(QPointF(outside))
    assert pixel(window, outside) == stage_color
    assert pixel(window, canvas.rect().center()) == QColor("white")


def test_create_select_move_resize_and_remove_shape(qtbot, make_board):
    window, drawing, _, _ = make_board()
    canvas = window.canvas
    qtbot.keyClick(canvas, Qt.Key.Key_R)
    origin, corner = position(window, 0.2, 0.2), position(window, 0.4, 0.4)
    qtbot.mousePress(canvas, LEFT, pos=origin)
    move_held(window, corner)
    qtbot.mouseRelease(canvas, LEFT, pos=corner)
    (original,) = drawing.document.page.strokes
    assert original.kind == ObjectKind.RECTANGLE

    qtbot.keyClick(canvas, Qt.Key.Key_V)
    edge, moved = position(window, 0.3, 0.2), position(window, 0.4, 0.3)
    qtbot.mousePress(canvas, LEFT, pos=edge)
    move_held(window, moved)
    qtbot.mouseRelease(canvas, LEFT, pos=moved)
    (translated,) = drawing.document.page.strokes
    assert translated.id == original.id
    assert translated.geometry_bounds[0] > original.geometry_bounds[0]

    handle, enlarged = position(window, 0.5, 0.5), position(window, 0.7, 0.7)
    qtbot.mousePress(canvas, LEFT, pos=handle)
    move_held(window, enlarged)
    qtbot.mouseRelease(canvas, LEFT, pos=enlarged)
    (resized,) = drawing.document.page.strokes
    assert resized.geometry_bounds[2] > translated.geometry_bounds[2]
    qtbot.keyClick(canvas, Qt.Key.Key_Delete)
    assert not drawing.document.page.strokes
    qtbot.keyClick(canvas, Qt.Key.Key_Z, CTRL)
    assert drawing.document.page.strokes == (resized,)
    qtbot.keyClick(canvas, Qt.Key.Key_Z, CTRL)
    assert drawing.document.page.strokes == (translated,)


def test_shape_suggestion_is_previewed_and_requires_acceptance(qtbot, make_board):
    window, drawing, _, _ = make_board()
    canvas = window.canvas
    qtbot.mousePress(canvas, LEFT, pos=position(window, 0.2, 0.4))
    for x in (0.25, 0.30, 0.35, 0.40):
        move_held(window, position(window, x, 0.4))
    qtbot.mouseRelease(canvas, LEFT, pos=position(window, 0.5, 0.4))
    (original,) = drawing.document.page.strokes
    qtbot.keyClick(canvas, Qt.Key.Key_V)
    qtbot.mouseClick(canvas, LEFT, pos=position(window, 0.3, 0.4))
    click_modal(qtbot, QMessageBox.StandardButton.Cancel)
    qtbot.keyClick(canvas, Qt.Key.Key_R, CTRL | SHIFT)
    assert drawing.document.page.strokes == (original,)
    restore_canvas_focus(qtbot, window)
    click_modal(qtbot, QMessageBox.StandardButton.Yes)
    qtbot.keyClick(canvas, Qt.Key.Key_R, CTRL | SHIFT)
    (replacement,) = drawing.document.page.strokes
    assert replacement.kind == ObjectKind.LINE
    assert replacement.id == original.id
    restore_canvas_focus(qtbot, window)
    qtbot.keyClick(canvas, Qt.Key.Key_Z, CTRL)
    assert drawing.document.page.strokes == (original,)


def test_export_menu_saves_only_the_page_without_marking_project_saved(
    qtbot,
    make_board,
    monkeypatch,
    tmp_path,
):
    window, drawing, _, _ = make_board(project_store=JsonProjectStore())
    assert window._files is not None
    path = tmp_path / "export.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(path), "PNG image"))
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.5, 0.5))
    window.canvas.zoom_by(2)

    def accept_export():
        dialog = QApplication.activeModalWidget()
        buttons = dialog.findChild(QDialogButtonBox)
        qtbot.mouseClick(buttons.button(QDialogButtonBox.StandardButton.Ok), LEFT)

    QTimer.singleShot(12, accept_export)
    window._files.export()
    qtbot.waitUntil(lambda: path.exists() and not window._files.busy)
    image = QImage(str(path))
    assert (image.width(), image.height()) == (480, 270)
    assert image.pixelColor(0, 0) == QColor("#ffffff")
    assert drawing.history.dirty


def test_tool_keys_eraser_preview_cancel_and_transaction(qtbot, make_board):
    window, drawing, _, _ = make_board()
    at = position(window, 0.5, 0.45)
    qtbot.mouseClick(window.canvas, LEFT, pos=at)
    original = drawing.document
    qtbot.keyClick(window.canvas, Qt.Key.Key_E)
    assert window.eraser_button.isChecked() and not window.swatches[0].isEnabled()
    assert window.size_choice.accessibleName() == "Eraser diameter"
    window.size_choice.setCurrentIndex(window.size_choice.findData(96))
    qtbot.mousePress(window.canvas, LEFT, pos=at)
    assert drawing.preview.erased_ids and pixel(window, at) == QColor("#ffffff")
    qtbot.keyClick(window.canvas, Qt.Key.Key_Escape)
    qtbot.mouseRelease(window.canvas, LEFT, pos=at)
    assert drawing.document == original and not drawing.preview.erased_ids
    qtbot.mouseClick(window.canvas, LEFT, pos=at)
    assert not drawing.document.page.strokes and drawing.history.undo_count == 2
    qtbot.keyClick(window.canvas, Qt.Key.Key_Z, CTRL)
    assert drawing.document == original
    qtbot.keyClick(window.canvas, Qt.Key.Key_P)
    assert window.pen_button.isChecked() and window.swatches[0].isEnabled()
    assert window.size_choice.currentData() == 6


def test_canvas_letterbox_and_focus_boundaries_cannot_bridge(qtbot, make_board):
    window, drawing, _, _ = make_board()
    qtbot.mouseClick(window.canvas, Qt.MouseButton.RightButton, pos=position(window, 0.4, 0.5))
    qtbot.mouseClick(window.canvas, LEFT, pos=QPoint(3, 3))
    qtbot.mouseMove(window.canvas, position(window, 0.16, 0.18))
    assert not drawing.document.page.strokes
    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.16, 0.18))
    move_held(window, position(window, 0.25, 0.31))
    move_held(window, QPoint(2, 2))
    move_held(window, position(window, 0.85, 0.7))
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.85, 0.7))
    (first,) = drawing.document.page.strokes
    assert len(first.points) == 2 and first.points[-1].x < 140

    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.7, 0.6))
    window.settings_button.setFocus()
    qtbot.waitUntil(lambda: not window.canvas.active)
    move_held(window, position(window, 0.2, 0.3))
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.2, 0.3))
    second = drawing.document.page.strokes[-1]
    assert len(second.points) == 1 and second.id != first.id
    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.8, 0.8))
    QApplication.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.6, 0.6))
    assert len(drawing.document.page.strokes) == 3
    assert len(drawing.document.page.strokes[-1].points) == 1


def test_clear_and_dirty_close_dialogs_require_explicit_confirmation(qtbot, make_board):
    window, drawing, _, _ = make_board()
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.4))
    before = drawing.document
    click_modal(qtbot, QMessageBox.StandardButton.Cancel)
    qtbot.keyClick(window.canvas, Qt.Key.Key_Delete, CTRL | SHIFT)
    qtbot.waitUntil(lambda: not window._dialog_open)
    assert drawing.document == before
    click_modal(qtbot, QMessageBox.StandardButton.Yes)
    qtbot.mouseClick(window.clear_button, LEFT)
    qtbot.waitUntil(lambda: not window._dialog_open)
    assert not drawing.document.page.strokes and drawing.history.undo_count == 2
    qtbot.mouseClick(window.undo_button, LEFT)
    assert drawing.document == before
    click_modal(qtbot, QMessageBox.StandardButton.Cancel)
    assert not window.close() and window.isVisible()
    click_modal(qtbot, QMessageBox.StandardButton.Discard)
    assert window.close() and not window.isVisible()


def test_theme_dialog_persists_and_keeps_paper_and_ink(qtbot, make_board):
    window, drawing, settings, path = make_board()
    at = position(window, 0.4, 0.4)
    qtbot.mouseClick(window.canvas, LEFT, pos=at)
    before = drawing.document

    def save_dark() -> None:
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, SettingsDialog)
        dialog.theme_choice.setCurrentIndex(1)
        buttons = dialog.findChild(QDialogButtonBox)
        assert buttons is not None
        qtbot.mouseClick(buttons.button(QDialogButtonBox.StandardButton.Save), LEFT)

    QTimer.singleShot(30, save_dark)
    qtbot.mouseClick(window.settings_button, LEFT)
    assert settings.settings.theme == Theme.DARK
    assert json.loads(path.read_text(encoding="utf-8"))["theme"] == "dark"
    assert SettingsSession(JsonSettingsStore(path, load_defaults())).settings.theme == Theme.DARK
    assert drawing.document == before and pixel(window, at) == QColor("#18273d")
    assert pixel(window, QPoint(2, 2)) == QColor(surface_colors(Theme.DARK).stage)


def test_theme_failure_preserves_file_and_keeps_drawing_available(qtbot, make_board):
    window, drawing, settings, path = make_board(bad_settings=True)
    feedback = []

    def attempt() -> None:
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, SettingsDialog)
        dialog.theme_choice.setCurrentIndex(1)
        dialog._save()
        feedback.append(dialog.feedback.text())
        dialog.reject()

    QTimer.singleShot(30, attempt)
    qtbot.mouseClick(window.settings_button, LEFT)
    assert "preserved" in feedback[0] and settings.settings.theme == Theme.LIGHT
    assert path.read_text(encoding="utf-8") == "preserve this"
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.4))
    assert len(drawing.document.page.strokes) == 1


def test_change_and_reset_gesture_preferences(qtbot, make_board):
    window, _, settings, path = make_board()

    def choose(reset=False):
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, SettingsDialog)
        if reset:
            button = next(
                item
                for item in dialog.findChildren(QPushButton)
                if item.text() == "Reset gesture defaults"
            )
            qtbot.mouseClick(button, LEFT)
        else:
            dialog.mapping_choice.setCurrentIndex(1)
            qtbot.mouseClick(dialog.two_hand, LEFT)
        box = dialog.findChild(QDialogButtonBox)
        qtbot.mouseClick(box.button(QDialogButtonBox.StandardButton.Save), LEFT)

    QTimer.singleShot(40, choose)
    window.open_settings()
    expected = GestureBindings(CanvasMode.ERASE, CanvasMode.DRAW, True)
    assert settings.settings.gestures == expected
    assert JsonSettingsStore(path, load_defaults()).load().settings.gestures == expected
    QTimer.singleShot(40, lambda: choose(reset=True))
    window.open_settings()
    assert settings.settings.gestures == GestureBindings()


def test_preview_is_explicit_and_camera_fault_leaves_mouse_and_keyboard_available(
    qtbot, make_board
):
    workers, sessions = [], []

    def factory(_device, _mirror):
        worker = FakeWorker()
        workers.append(worker)
        session = VisionSession(lambda _: worker, perf_counter_ns, VisionSettings())
        sessions.append(session)
        return session

    window, drawing, _, _ = make_board(factory)
    panel = window.camera_panel
    assert panel is not None and not window.camera_area.isVisible()
    qtbot.mouseClick(window.camera_button, LEFT)
    assert window.camera_area.isVisible() and len(workers) == 1
    qtbot.mouseClick(panel.start_button, LEFT)
    worker, session = workers[-1], sessions[-1]
    assert session.state == SessionState.STARTING
    stamp = perf_counter_ns() - 500_000
    worker.items = (packet(timestamp=stamp, action=Action.BEGIN),)
    worker.image = Preview(stamp, 1, 1, b"rgb")
    panel._tick()
    assert panel.preview_label.pixmap() is not None and not drawing.document.page.strokes
    qtbot.mouseClick(window.camera_button, LEFT)
    assert not window.camera_area.isVisible() and session.state == SessionState.RUNNING
    worker.error = "Model unavailable."
    panel._tick()
    worker.alive = False
    panel._tick()
    assert session.state == SessionState.ERROR and "Model unavailable" in window.camera_label.text()
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.4))
    assert len(drawing.document.page.strokes) == 1
    qtbot.keyClick(window.canvas, Qt.Key.Key_Z, CTRL)
    assert not drawing.document.page.strokes


def test_history_limit_failure_is_visible_and_does_not_leave_active_epoch(qtbot, make_board):
    window, drawing, _, _ = make_board(limits=HistoryLimits(max_bytes=1))
    qtbot.mouseClick(window.canvas, LEFT, pos=position(window, 0.4, 0.4))
    assert not window.canvas.active and not drawing.document.page.strokes
    assert "undo history" in window.statusBar().currentMessage()


def test_eraser_preview_restores_overlapping_pixels_and_matches_full_repaint(qtbot, make_board):
    window, drawing, _, _ = make_board()
    qtbot.mouseClick(window.swatches[1], LEFT)
    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.16, 0.4))
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.50, 0.4))
    qtbot.mouseClick(window.swatches[2], LEFT)
    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.30, 0.4))
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.85, 0.4))
    overlap = position(window, 0.4, 0.4)
    assert pixel(window, overlap) == QColor("#14765f")

    qtbot.mouseClick(window.eraser_button, LEFT)
    qtbot.mousePress(window.canvas, LEFT, pos=position(window, 0.8, 0.4))
    assert pixel(window, overlap) == QColor("#245ac0")
    updated = window.canvas._layer.copy()
    window.canvas._layer_page = None
    assert pixel(window, overlap) == QColor("#245ac0")
    assert window.canvas._layer == updated
    qtbot.mouseRelease(window.canvas, LEFT, pos=position(window, 0.8, 0.4))
    assert len(drawing.document.page.strokes) == 1
    window.undo()
    assert pixel(window, overlap) == QColor("#14765f")


def test_close_waits_for_camera_shutdown_without_blocking_qt(qtbot, make_board):
    workers = []

    def factory(_device, _mirror):
        worker = FakeWorker()
        workers.append(worker)
        return VisionSession(lambda _: worker, perf_counter_ns, VisionSettings())

    window, _, _, _ = make_board(factory)
    panel = window.camera_panel
    assert panel is not None
    qtbot.mouseClick(window.camera_button, LEFT)
    qtbot.mouseClick(panel.start_button, LEFT)
    worker = workers[-1]
    assert not window.close() and window.isVisible() and worker.stopped
    assert not window.canvas.isEnabled()
    QTimer.singleShot(0, lambda: setattr(worker, "alive", False))
    qtbot.waitUntil(lambda: not window.isVisible())
    assert worker.closed


def test_malformed_camera_config_keeps_default_app_available(tmp_path, qapp):
    path = tmp_path / "local-data/vision.json"
    path.parent.mkdir()
    path.write_bytes(b"invalid")
    assert main(["--workspace", str(tmp_path), "--smoke-test"]) == 0
    assert path.read_bytes() == b"invalid"


def test_visible_accessibility_names_targets_and_keyboard_focus(qtbot, make_board):
    window, _, _, _ = make_board()
    controls = (
        window.pen_button,
        window.eraser_button,
        window.select_button,
        *window.swatches,
        window.size_choice,
        window.settings_button,
    )
    for widget in controls:
        accessible = QAccessible.queryAccessibleInterface(widget)
        assert accessible is not None and accessible.text(QAccessible.Text.Name)
        assert widget.height() >= 48 and widget.width() >= 48
    window.canvas.setFocus()
    reached = []
    for _ in range(16):
        focus = window.focusWidget()
        assert focus is not None
        reached.append(focus)
        qtbot.keyClick(focus, Qt.Key.Key_Tab)
    # Exclusive Qt button groups use one Tab stop and arrow keys within the group.
    assert all(
        widget in reached
        for widget in (
            window.pen_button,
            window.swatches[0],
            window.size_choice,
            window.settings_button,
        )
    ), [widget.accessibleName() for widget in reached]
    window.pen_button.setFocus()
    qtbot.keyClick(window.pen_button, Qt.Key.Key_Right)
    assert window.eraser_button.isChecked()
    qtbot.keyClick(window.eraser_button, Qt.Key.Key_Left)
    assert window.pen_button.isChecked()
    qtbot.mouseClick(window.select_button, LEFT)
    assert window.select_button.isChecked() and not window.size_choice.isEnabled()
    qtbot.mouseClick(window.pen_button, LEFT)
    assert window.pen_button.isChecked() and window.size_choice.isEnabled()
    window.swatches[0].setFocus()
    qtbot.keyClick(window.swatches[0], Qt.Key.Key_Right)
    assert window.swatches[1].isChecked()
    swatch = window.swatches[-1]
    assert isinstance(swatch, QPushButton)
    swatch.setFocus()
    qtbot.keyClick(swatch, Qt.Key.Key_Space)
    assert swatch.isChecked()


def test_minimum_layout_keeps_the_canvas_and_controls_visible(qtbot, make_board):
    window, _, _, _ = make_board()
    window.resize(660, 430)
    qtbot.wait(20)
    if expected := os.environ.get("AIRBOARD_TEST_DPR"):
        assert window.devicePixelRatioF() == pytest.approx(float(expected))
    assert not window.canvas.page_rect().isEmpty()
    assert abs(window.toolbar.geometry().center().x() - window.canvas.geometry().center().x()) <= 1
    assert window.toolbar.width() < window.canvas.width()
    assert window.toolbar.geometry().top() > window.canvas.geometry().bottom()
    controls = (
        window.canvas,
        window.camera_button,
        window.settings_button,
        window.pen_button,
        *window.swatches,
        window.size_choice,
        window.clear_button,
    )
    for control in controls:
        assert window.rect().contains(control.mapTo(window, QPoint()))
        assert window.rect().contains(control.mapTo(window, control.rect().bottomRight()))


@pytest.mark.parametrize("theme", list(Theme))
def test_theme_text_and_canvas_focus_contrast(theme):
    def luminance(hex_color):
        color = QColor(hex_color)
        linear = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in color.getRgbF()[:3]
        ]
        return sum(v * w for v, w in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

    def contrast(a, b):
        light, dark = sorted((luminance(a), luminance(b)), reverse=True)
        return (light + 0.05) / (dark + 0.05)

    colors = surface_colors(theme)
    assert all(
        contrast(colors.text, bg) >= 4.5 for bg in (colors.window, colors.panel, colors.selected)
    )
    assert contrast(colors.muted, colors.window) >= 4.5
    assert contrast(colors.focus, colors.stage) >= 3
