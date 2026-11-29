"""Actual Qt event handling with an injected worker, including focus loss and close."""

from time import perf_counter_ns

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication

from airboard.application.vision import Preview, SessionState, VisionSession
from airboard.domain.gesture_state import Action
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import VisionSettings
from airboard.main import main
from airboard.presentation.vision_window import VisionWindow
from tests.unit.test_vision_pipeline import FakeWorker, packet


def test_camera_off_start_preview_focus_and_close_remain_responsive(qtbot):
    workers, sessions = [], []

    def factory(device, mirror):
        worker = FakeWorker()
        session = VisionSession(lambda _: worker, perf_counter_ns, VisionSettings())
        workers.append(worker)
        sessions.append(session)
        return session

    window = VisionWindow(factory, CameraSettings(0, 640, 480, 30, True))
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(20)
    panel = window.panel
    assert panel.start_button.isEnabled() and not panel.stop_button.isEnabled()
    qtbot.mouseClick(panel.start_button, Qt.MouseButton.LeftButton)
    worker, session = workers[-1], sessions[-1]
    panel._start()
    assert len(workers) == 2
    assert not panel.device.isEnabled()
    timestamp = perf_counter_ns() - 1_000_000
    worker.items = (packet(timestamp=timestamp, action=Action.BEGIN),)
    worker.image = Preview(timestamp, 1, 1, b"rgb")
    panel._tick()
    assert "begin" in panel.gesture_label.text()
    assert panel.preview_label.pixmap() is not None
    panel._update_preview(perf_counter_ns() + 40_000_000)
    assert panel._preview_timing.total == 1
    worker.items = (
        packet(sequence=2, timestamp=perf_counter_ns() - 100_000, action=Action.UPDATE),
    )
    panel._tick()
    assert "FPS" in panel.metrics_label.text()
    panel.show_preview.setChecked(False)
    assert not panel.preview_label.isVisible()
    QApplication.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
    assert session.state == SessionState.STOPPING and worker.stopped
    assert "unavailable" in panel.gesture_label.text()
    window.close()
    assert window.isVisible()
    worker.alive = False
    panel._tick()
    assert not window.isVisible() and worker.closed
    window.cleanup()


def test_explicit_stop_and_smoke_diagnostics(qtbot, qapp, tmp_path):
    worker = FakeWorker()
    session = VisionSession(lambda _: worker, perf_counter_ns, VisionSettings())
    window = VisionWindow(lambda *_: session, CameraSettings(0, 640, 480, 30, True))
    qtbot.addWidget(window)
    window.show()
    window.panel._start()
    window.panel._stop()
    assert worker.stopped
    window.cleanup()
    window.close()
    assert main(["--workspace", str(tmp_path), "--vision", "--smoke-test"]) == 0


def test_bad_vision_config_returns_clear_error_without_overwrite(qapp, tmp_path, capsys):
    path = tmp_path / "local-data/vision.json"
    path.parent.mkdir()
    path.write_text("invalid")
    assert main(["--workspace", str(tmp_path), "--vision", "--smoke-test"]) == 2
    assert "Invalid vision configuration" in capsys.readouterr().err
    assert path.read_text() == "invalid"
