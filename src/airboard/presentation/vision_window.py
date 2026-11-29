"""Reusable camera preview and standalone diagnostics window."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter_ns

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from airboard.application.vision import Packet, SessionState, TimingWindow, VisionSession
from airboard.domain.settings import CameraSettings


class VisionPanel(QWidget):
    """Explicit start/stop and in-memory preview, shared by both application windows."""

    shutdown_ready = Signal()
    status_changed = Signal(str)

    def __init__(
        self,
        factory: Callable[[int, bool], VisionSession],
        camera: CameraSettings,
        warning: str | None = None,
        on_state: Callable[[SessionState], None] | None = None,
        *,
        compact: bool = False,
        on_packets: Callable[[tuple[Packet, ...]], None] | None = None,
        on_boundary: Callable[[], None] | None = None,
        render_metrics: Callable[[], str] | None = None,
    ) -> None:
        super().__init__()
        self._factory = factory
        self._session = factory(camera.device_id, camera.mirror)
        self._on_state = on_state
        self._on_packets = on_packets
        self._on_boundary = on_boundary
        self._render_metrics = render_metrics
        self._reported_state = self._session.state
        self._closing = False
        self._last_packet: Packet | None = None
        self._last_metrics_ns: int | None = None
        self._preview_checked_ns: int | None = None
        self._preview_stamp: int | None = None
        self._inference = TimingWindow()
        self._latency = TimingWindow()
        self._preview_timing = TimingWindow()
        layout = QVBoxLayout(self)
        title = QLabel("Camera preview" if compact else "Vision diagnostics")
        title.setObjectName("camera_heading")
        title.setStyleSheet("font-size: 18px; font-weight: 650")
        layout.addWidget(title)
        explanation = QLabel(
            "Pinch and release to draw or stop. Double pinch to toggle erasing."
            " Use the lower band for tools."
            if compact
            else "Start with one hand: point your index finger to arm, then pinch. Esc stops."
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Camera device"))
        self.device = QSpinBox()
        self.device.setRange(0, 32)
        self.device.setValue(camera.device_id)
        self.device.setAccessibleName("Camera device index")
        controls.addWidget(self.device)
        self.mirror = QCheckBox("Mirror")
        self.mirror.setChecked(camera.mirror)
        controls.addWidget(self.mirror)
        layout.addLayout(controls)
        self.show_preview = QCheckBox("Show preview")
        self.show_preview.setChecked(True)
        self.show_preview.toggled.connect(self._preview_visibility)
        layout.addWidget(self.show_preview)
        actions = QHBoxLayout()
        self.start_button = QPushButton("Start camera")
        self.start_button.clicked.connect(self._start)
        self.start_button.setMinimumHeight(48)
        actions.addWidget(self.start_button)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self._stop)
        self.stop_button.setMinimumHeight(48)
        actions.addWidget(self.stop_button)
        layout.addLayout(actions)
        self.preview_label = QLabel("Camera stopped. Preview stays in memory.")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(135 if compact else 250)
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("background: #172331; color: #e1eaf2; border-radius: 8px;")
        layout.addWidget(self.preview_label, 1)
        self.gesture_label = QLabel("Gesture: unavailable · Pointer: unavailable")
        self.gesture_label.setWordWrap(True)
        layout.addWidget(self.gesture_label)
        self.metrics_label = QLabel("No timing samples yet.")
        self.metrics_label.setWordWrap(True)
        layout.addWidget(self.metrics_label)
        self.status_label = QLabel(warning or self._session.message)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self._timer = QTimer(self)
        if on_packets is not None:
            self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(8 if on_packets is not None else 16)
        self._timer.timeout.connect(self._tick)
        self._update_controls()

    def _start(self) -> None:
        if self._session.state not in (SessionState.STOPPED, SessionState.ERROR):
            return
        self._retire_input()
        self._session = self._factory(self.device.value(), self.mirror.isChecked())
        self._last_packet = None
        self._last_metrics_ns = self._preview_checked_ns = self._preview_stamp = None
        self._inference, self._latency, self._preview_timing = (
            TimingWindow(),
            TimingWindow(),
            TimingWindow(),
        )
        self._session.start()
        if self._session.state == SessionState.STARTING:
            self._timer.start()
        self._update_controls()

    def _clear_input(self) -> None:
        self._preview_stamp = None
        self.gesture_label.setText("Gesture: unavailable · Pointer: unavailable")
        self.preview_label.clear()
        self.preview_label.setText("Camera paused. Release and rearm after Start.")

    def _stop(self) -> None:
        self._retire_input()
        self._session.stop("Camera stopped. Press Start to rearm.")
        self._clear_input()
        self._update_controls()

    def suspend(self) -> None:
        """Retire the worker on a focus or dialog boundary without reopening it."""
        if self._session.state not in (SessionState.STOPPED, SessionState.ERROR):
            self._retire_input()
            self._session.stop("Camera stopped. Press Start to rearm.")
            self._clear_input()
            self._update_controls()

    def _retire_input(self) -> None:
        if self._on_boundary is not None:
            self._on_boundary()

    def _preview_visibility(self, visible: bool) -> None:
        self._preview_checked_ns = self._preview_stamp = None
        self.preview_label.setVisible(visible)
        if not visible:
            self.preview_label.clear()

    def _update_controls(self) -> None:
        idle = self._session.state in (SessionState.STOPPED, SessionState.ERROR)
        self.device.setEnabled(idle)
        self.mirror.setEnabled(idle)
        self.start_button.setEnabled(idle and not self._closing)
        self.stop_button.setEnabled(not idle)
        if self.status_label.text() != self._session.message:
            self.status_label.setText(self._session.message)
            self.status_changed.emit(self._session.message)
        if self._session.state != self._reported_state:
            self._reported_state = self._session.state
            if self._on_state is not None:
                self._on_state(self._reported_state)

    def _tick(self) -> None:
        packets = self._session.poll()
        ended = self._session.take_end()
        if ended is not None or self._session.state != SessionState.RUNNING:
            self._retire_input()
            self._clear_input()
        elif packets and self._on_packets is not None:
            self._on_packets(packets)
        now = perf_counter_ns()
        for packet in packets:
            self._inference.add(packet.completed_ns, packet.inference_ns / 1e6)
            self._latency.add(packet.completed_ns, (now - packet.captured_ns) / 1e6)
        if self.isVisible():
            if packets:
                self._update_diagnostics(packets[-1], now)
            self._update_preview(now)
        self._update_controls()
        if self._session.state in (SessionState.STOPPED, SessionState.ERROR):
            self._timer.stop()
            if self._closing:
                self.shutdown_ready.emit()

    def _update_diagnostics(self, packet: Packet, now: int) -> None:
        previous, self._last_packet = self._last_packet, packet
        event = packet.interaction
        due = self._last_metrics_ns is None or now - self._last_metrics_ns >= 125_000_000
        if (
            due
            or previous is None
            or (packet.pose, event.state, event.action)
            != (previous.pose, previous.interaction.state, previous.interaction.action)
        ):
            point = (
                f"{event.point.x:.3f}, {event.point.y:.3f}"
                if event.point is not None
                else "unavailable"
            )
            self.gesture_label.setText(
                f"Gesture: {packet.pose.value} · State: {event.state.value}\n"
                f"Intent: {event.action.value} · Interaction: {event.interaction_id} · "
                f"Pointer: {point}"
            )
        if not due:
            return
        self._last_metrics_ns = now
        capture_fps = 0.0
        if previous and packet.generation == previous.generation:
            capture_fps = (
                (packet.frame_id - previous.frame_id)
                * 1e9
                / (packet.captured_ns - previous.captured_ns)
            )
        infer, latency = self._inference.snapshot(), self._latency.snapshot()
        render = f"\n{self._render_metrics()}" if self._render_metrics is not None else ""
        self.metrics_label.setText(
            f"Capture: {capture_fps:.1f} FPS · Processed: {infer['fps']:.1f} FPS · "
            f"Preview: {self._preview_timing.snapshot()['fps']:.1f} updates/s · "
            f"Drops: {packet.dropped_frames}\n"
            f"Inference p50/p95: {infer['p50_ms']:.1f}/{infer['p95_ms']:.1f} ms · "
            f"Capture→UI p50/p95: {latency['p50_ms']:.1f}/{latency['p95_ms']:.1f} ms\n"
            "Capture→UI begins after camera read and ends before display paint."
            f"{render}"
        )

    def _update_preview(self, now: int) -> None:
        if not self.show_preview.isChecked() or (
            self._preview_checked_ns is not None and now - self._preview_checked_ns < 32_000_000
        ):
            return
        self._preview_checked_ns = now
        preview = self._session.preview()
        if preview is None or preview.captured_ns == self._preview_stamp:
            return
        self._preview_stamp = preview.captured_ns
        image = QImage(
            preview.rgb,
            preview.width,
            preview.height,
            preview.width * 3,
            QImage.Format.Format_RGB888,
        ).copy()
        pixmap = QPixmap.fromImage(image)
        if pixmap.width() > self.preview_label.width():
            pixmap = pixmap.scaledToWidth(
                self.preview_label.width(), Qt.TransformationMode.SmoothTransformation
            )
        self.preview_label.setPixmap(pixmap)
        self._preview_timing.add(now, (perf_counter_ns() - now) / 1e6)

    def begin_shutdown(self) -> bool:
        """Stop asynchronously if native work is still running."""
        self._closing = True
        self._retire_input()
        self._session.stop()
        self._clear_input()
        if self._session.state == SessionState.STOPPING:
            self._timer.start()
            return False
        self._timer.stop()
        return True

    def cleanup(self) -> None:
        """Final fallback when the Qt event loop exits unexpectedly."""
        self._timer.stop()
        self._session.emergency_close()


class VisionWindow(QMainWindow):
    """Standalone view of the shared camera panel."""

    def __init__(
        self,
        factory: Callable[[int, bool], VisionSession],
        camera: CameraSettings,
        warning: str | None = None,
        on_state: Callable[[SessionState], None] | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("AirBoard — Vision diagnostics")
        self.resize(820, 620)
        self.setMinimumSize(640, 500)
        root = QWidget()
        layout = QVBoxLayout(root)
        self.panel = VisionPanel(factory, camera, warning, on_state)
        layout.addWidget(self.panel)
        close = QPushButton("Close diagnostics")
        close.clicked.connect(self.close)
        layout.addWidget(close)
        self.setCentralWidget(root)
        shortcut = QShortcut(QKeySequence("Esc"), self)
        shortcut.activated.connect(self.panel.suspend)
        self.panel.shutdown_ready.connect(self.close)

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and hasattr(self, "panel"):
            self.panel.suspend()
        return super().event(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Keep event processing alive while the worker reaches its shutdown deadline."""
        if self.panel.begin_shutdown():
            event.accept()
        else:
            event.ignore()

    def cleanup(self) -> None:
        """Final fallback when the Qt event loop exits unexpectedly."""
        self.panel.cleanup()
