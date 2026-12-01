"""AirBoard desktop whiteboard, controls and modal input boundaries."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from html import escape
from time import perf_counter_ns

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QMouseEvent, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from airboard.application.drawing import ClearRequest, DrawingSession
from airboard.application.gesture_input import (
    CONTROLS_START as _CONTROLS_START,
)
from airboard.application.gesture_input import (
    PAPER_END as _PAPER_END,
)
from airboard.application.gesture_input import BoardTarget, Brush, GestureInput
from airboard.application.projects import ProjectStore
from airboard.application.settings import SettingsError, SettingsSession
from airboard.application.vision import Packet, SessionState, VisionSession
from airboard.domain.canvas import RGBA, DrawingLimitError, InkStyle
from airboard.domain.canvas_gestures import CanvasMode, GestureBindings
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import State
from airboard.domain.pair_gestures import PairState, PairView
from airboard.domain.settings import Theme
from airboard.domain.vision import Pose, VisionSettings
from airboard.presentation.board_icons import swatch_icon, tool_icon
from airboard.presentation.canvas_widget import CanvasWidget, Tool
from airboard.presentation.page_actions import PageActions
from airboard.presentation.project_actions import ProjectActions
from airboard.presentation.raster import encode_image
from airboard.presentation.vision_window import VisionPanel

_COLORS: tuple[tuple[str, str, RGBA], ...] = (
    ("Graphite", "#18273d", (24, 39, 61, 255)),
    ("Blue", "#245ac0", (36, 90, 192, 255)),
    ("Teal", "#14765f", (20, 118, 95, 255)),
    ("Berry", "#a52b48", (165, 43, 72, 255)),
)


@dataclass(frozen=True, slots=True)
class SurfaceColors:
    """Theme colors change the application chrome and leave document paint alone."""

    window: str
    panel: str
    text: str
    muted: str
    stage: str
    stage_dot: str
    border: str
    line: str
    focus: str
    selected: str
    disabled: str


def surface_colors(theme: Theme) -> SurfaceColors:
    """Return the palette used by widgets and the canvas focus indicator."""
    if theme == Theme.DARK:
        return SurfaceColors(
            "#192620",
            "#23332c",
            "#edf5ef",
            "#b5c6bc",
            "#15231d",
            "#3b5146",
            "#758e80",
            "#455b50",
            "#95d9b7",
            "#38594a",
            "#879b8f",
        )
    return SurfaceColors(
        "#f3f5ef",
        "#fdfefa",
        "#1c3028",
        "#52675e",
        "#e3ebe5",
        "#b7c9bd",
        "#809a8b",
        "#cfddd3",
        "#176a4b",
        "#d8eee1",
        "#6c8176",
    )


class BoardTitleLabel(QLabel):
    """Elide the title at narrow widths while exposing its full value."""

    def __init__(self) -> None:
        super().__init__()
        self._title = ""
        self.setObjectName("board_name")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_title(self, title: str) -> None:
        """Keep the complete title available to the user and assistive tools."""
        self._title = title
        self.setAccessibleName(title)
        self.setToolTip(f"<qt>{escape(title)}</qt>")
        self._update_text()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_text()

    def _update_text(self) -> None:
        self.setText(
            self.fontMetrics().elidedText(self._title, Qt.TextElideMode.ElideRight, self.width())
        )


class SettingsDialog(QDialog):
    """Save appearance and gesture preferences through the atomic settings port."""

    def __init__(self, settings: SettingsSession, parent: QWidget) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("AirBoard settings")
        self.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        label = QLabel("Appearance")
        self.theme_choice = QComboBox()
        self.theme_choice.setAccessibleName("Appearance theme")
        self.theme_choice.addItem("Light", Theme.LIGHT.value)
        self.theme_choice.addItem("Dark", Theme.DARK.value)
        self.theme_choice.setCurrentIndex(0 if settings.settings.theme == Theme.LIGHT else 1)
        self.theme_choice.setMinimumHeight(48)
        label.setBuddy(self.theme_choice)
        layout.addWidget(label)
        layout.addWidget(self.theme_choice)
        mapping_label = QLabel("Canvas pinch actions")
        self.mapping_choice = QComboBox()
        self.mapping_choice.setAccessibleName("Canvas pinch actions")
        self.mapping_choice.addItem("One pinch draws · Two pinches erase", CanvasMode.DRAW.value)
        self.mapping_choice.addItem("One pinch erases · Two pinches draw", CanvasMode.ERASE.value)
        self.mapping_choice.setCurrentIndex(
            self.mapping_choice.findData(settings.settings.gestures.single.value)
        )
        self.mapping_choice.setMinimumHeight(48)
        mapping_label.setBuddy(self.mapping_choice)
        layout.addWidget(mapping_label)
        layout.addWidget(self.mapping_choice)
        self.two_hand = QCheckBox("Two-hand zoom and pan")
        self.two_hand.setChecked(settings.settings.gestures.two_hand_navigation)
        layout.addWidget(self.two_hand)
        reset = QPushButton("Reset gesture defaults")
        reset.setMinimumHeight(48)
        reset.clicked.connect(self._reset_gestures)
        layout.addWidget(reset)
        self.feedback = QLabel(settings.warning or "")
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        for button in buttons.buttons():
            button.setMinimumHeight(48)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _reset_gestures(self) -> None:
        default = GestureBindings()
        self.mapping_choice.setCurrentIndex(self.mapping_choice.findData(default.single.value))
        self.two_hand.setChecked(default.two_hand_navigation)

    def _save(self) -> None:
        try:
            single = CanvasMode(self.mapping_choice.currentData())
            double = CanvasMode.ERASE if single == CanvasMode.DRAW else CanvasMode.DRAW
            self._settings.change_preferences(
                Theme(self.theme_choice.currentData()),
                GestureBindings(single, double, self.two_hand.isChecked()),
            )
        except SettingsError as error:
            self.feedback.setText(str(error))
            logging.getLogger("airboard").warning("settings.save_failed", exc_info=True)
        else:
            logging.getLogger("airboard").info("settings.preferences_saved")
            self.accept()


class WhiteboardWindow(QMainWindow):
    """Single-owner Qt whiteboard for mouse drawing, commands and preview."""

    def __init__(
        self,
        drawing: DrawingSession,
        settings: SettingsSession,
        camera_factory: Callable[[int, bool], VisionSession] | None = None,
        startup_warning: str | None = None,
        camera_warning: str | None = None,
        on_camera_state: Callable[[SessionState], None] | None = None,
        gesture_settings: VisionSettings | None = None,
        clock: Callable[[], int] = perf_counter_ns,
        *,
        project_store: ProjectStore | None = None,
    ) -> None:
        super().__init__()
        self._drawing, self._settings = drawing, settings
        self._clock = clock
        self._gestures = GestureInput(
            drawing, gesture_settings or VisionSettings(), settings.settings.gestures
        )
        self._mouse_held = False
        self._pair_floor = -1
        self._pair_armed = False
        self._pair_previous: PairView | None = None
        self._gestures_paused = False
        self._hot_button: QPushButton | None = None
        self._clear_dialog: QMessageBox | None = None
        self._tool, self._color_index = Tool.PEN, 0
        self._ink_width, self._eraser_radius = 6.0, 24.0
        self._dialog_open = False
        self._closing = False
        self._presenting = False
        self._restore_maximized = False
        self.setMinimumSize(660, 430)
        desktop = self.screen().availableGeometry()
        self.resize(min(1180, desktop.width() - 32), min(760, desktop.height() - 64))
        root = QWidget()
        root.setObjectName("workbench")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 8, 14, 6)
        layout.setSpacing(8)
        header_panel = QWidget()
        header_panel.setObjectName("board_header")
        header = QHBoxLayout(header_panel)
        header.setContentsMargins(10, 4, 4, 4)
        header.setSpacing(10)
        mark = QLabel("A")
        mark.setObjectName("brand_mark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(32, 32)
        header.addWidget(mark)
        brand = QLabel("AirBoard")
        brand.setObjectName("brand")
        header.addWidget(brand)
        header.addWidget(self._divider())
        self.board_name = BoardTitleLabel()
        header.addWidget(self.board_name, 1)
        self.camera_button = self._button("Camera preview", "Show camera controls and preview")
        self.camera_button.setObjectName("camera_toggle")
        self.camera_button.setCheckable(True)
        self.camera_button.setEnabled(camera_factory is not None)
        self.camera_button.toggled.connect(self._toggle_camera_panel)
        if camera_warning:
            self.camera_button.setToolTip(camera_warning)
        self.settings_button = self._button("Settings", "Change appearance and hand controls")
        self.settings_button.clicked.connect(self.open_settings)
        self.pause_button = self._button("Pause gestures", "Pause hand input (Space on canvas)")
        self.pause_button.setCheckable(True)
        self.pause_button.setEnabled(camera_factory is not None)
        self.pause_button.toggled.connect(self._set_gestures_paused)
        header.addWidget(self.camera_button)
        header.addWidget(self.pause_button)
        header.addWidget(self.settings_button)
        self.exit_presentation = self._button("Exit presentation", "Return to the whiteboard (Esc)")
        self.exit_presentation.hide()
        self.exit_presentation.clicked.connect(self._leave_presentation)
        header.addWidget(self.exit_presentation)
        layout.addWidget(header_panel)

        self.canvas = CanvasWidget(drawing)
        self.canvas.changed.connect(self._refresh_document)
        self.canvas.notice.connect(self._notice)
        self.canvas.view_changed.connect(self._interrupt_gestures)
        stage = QHBoxLayout()
        stage.addWidget(self.canvas, 1)
        self.camera_panel: VisionPanel | None = None
        self.camera_area = QScrollArea()
        self.camera_area.setObjectName("camera_area")
        self.camera_area.setWidgetResizable(True)
        self.camera_area.setMinimumWidth(252)
        self.camera_area.setMaximumWidth(290)
        self.camera_area.setVisible(False)
        if camera_factory is not None:
            self.camera_panel = VisionPanel(
                camera_factory,
                settings.settings.camera,
                on_state=on_camera_state,
                compact=True,
                on_packets=self._consume_gestures,
                on_boundary=self._camera_boundary,
                render_metrics=self.canvas.gesture_metrics,
            )
            self.camera_panel.shutdown_ready.connect(self.close)
            self.camera_panel.status_changed.connect(self._camera_status)
            self.camera_area.setWidget(self.camera_panel)
        stage.addWidget(self.camera_area)
        layout.addLayout(stage, 1)

        self.toolbar = QWidget()
        self.toolbar.setObjectName("tool_shelf")
        self.toolbar.setAccessibleName("Drawing tools")
        row = QHBoxLayout(self.toolbar)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(3)
        self.pen_button = self._dock_button("Pen", "Pen (P)")
        self.eraser_button = self._dock_button("Eraser", "Eraser (E)")
        self.select_button = self._dock_button(
            "Select objects", "Select, move or resize objects (V)"
        )
        self._tool_group = QButtonGroup(self)
        self._tool_buttons = (
            (self.pen_button, Tool.PEN),
            (self.eraser_button, Tool.ERASER),
            (self.select_button, Tool.SELECT),
        )
        for button, tool in self._tool_buttons:
            button.setCheckable(True)
            self._tool_group.addButton(button)
            button.clicked.connect(lambda _checked=False, tool=tool: self._select_tool(tool))
            row.addWidget(button)
        self.pen_button.setChecked(True)
        row.addWidget(self._divider())

        palette = QButtonGroup(self)
        self.swatches: list[QPushButton] = []
        for index, (name, color, _) in enumerate(_COLORS):
            swatch = self._dock_button(f"Ink color: {name}", f"Use {name.lower()} ink")
            swatch.setObjectName("swatch")
            swatch.setIcon(swatch_icon(color))
            swatch.setCheckable(True)
            palette.addButton(swatch, index)
            row.addWidget(swatch)
            self.swatches.append(swatch)
        self.swatches[0].setChecked(True)
        palette.idClicked.connect(self._select_color)
        self.size_choice = QComboBox()
        self.size_choice.setMinimumHeight(48)
        self.size_choice.setFixedWidth(82)
        self.size_choice.currentIndexChanged.connect(self._select_size)
        row.addWidget(self.size_choice)
        row.addWidget(self._divider())
        self.undo_button = self._dock_button("Undo", "Undo (Ctrl+Z)")
        self.redo_button = self._dock_button("Redo", "Redo (Ctrl+Y or Ctrl+Shift+Z)")
        self.clear_button = self._dock_button("Clear", "Clear board (Ctrl+Shift+Delete)")
        for button, callback in (
            (self.undo_button, self.undo),
            (self.redo_button, self.redo),
            (self.clear_button, self.clear),
        ):
            button.clicked.connect(callback)
            row.addWidget(button)
        self._gesture_controls = {
            BoardTarget.PEN: self.pen_button,
            BoardTarget.ERASER: self.eraser_button,
            BoardTarget.UNDO: self.undo_button,
            BoardTarget.REDO: self.redo_button,
            **dict(
                zip(
                    (BoardTarget.GRAPHITE, BoardTarget.BLUE, BoardTarget.TEAL, BoardTarget.BERRY),
                    self.swatches,
                    strict=True,
                )
            ),
        }
        layout.addWidget(self.toolbar, 0, Qt.AlignmentFlag.AlignHCenter)

        self.camera_label = QLabel("Camera unavailable" if camera_warning else "Camera off")
        self.camera_label.setObjectName("camera_state")
        self.camera_label.setMaximumWidth(220)
        self.hand_status = QLabel()
        self.hand_status.hide()
        self.statusBar().addPermanentWidget(self.hand_status)
        self.statusBar().addPermanentWidget(self.camera_label)
        self.statusBar().showMessage(
            settings.warning or startup_warning or camera_warning or "Drag to draw · Esc cancels"
        )
        self.setCentralWidget(root)
        self._files = (
            ProjectActions(
                self,
                drawing,
                project_store,
                encode_image,
                self._file_modal,
                self._can_use_files,
                self._notice,
                self._refresh_document,
            )
            if project_store is not None
            else None
        )
        self._pages = PageActions(
            self,
            drawing,
            self._finish_input,
            self._file_modal,
            self._refresh_document,
            self._notice,
        )
        self._setup_zoom_controls()
        self._view_page = drawing.document.page.id
        self._setup_tools()
        view_menu = self.menuBar().addMenu("&View")
        for label, shortcut, callback in (
            ("Zoom in", "Ctrl+=", lambda: self.canvas.zoom_by(1.25)),
            ("Zoom out", "Ctrl+-", lambda: self.canvas.zoom_by(0.8)),
            ("Fit page", "Ctrl+0", self.canvas.reset_view),
        ):
            action = view_menu.addAction(label)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
        view_menu.addSeparator()
        self._presentation_action = view_menu.addAction("Full screen presentation")
        self._presentation_action.setCheckable(True)
        self._presentation_action.setShortcut(QKeySequence("F11"))
        self._presentation_action.setAutoRepeat(False)
        self._presentation_action.triggered.connect(self._toggle_presentation)
        self._setup_shortcuts()
        self._populate_sizes()
        self._apply_theme()
        self._refresh_document()
        self._app = QApplication.instance()
        if isinstance(self._app, QApplication):
            self._app.installEventFilter(self)
            self._app.applicationStateChanged.connect(self._app_state_changed)

    @staticmethod
    def _button(text: str, description: str) -> QPushButton:
        button = QPushButton(text)
        button.setMinimumSize(48, 48)
        button.setAccessibleName(text or description)
        button.setAccessibleDescription(description)
        button.setToolTip(description)
        return button

    @staticmethod
    def _dock_button(name: str, description: str) -> QPushButton:
        button = WhiteboardWindow._button("", description)
        button.setObjectName("dock_action")
        button.setAccessibleName(name)
        button.setFixedSize(48, 48)
        button.setIconSize(QSize(22, 22))
        return button

    @staticmethod
    def _divider() -> QFrame:
        divider = QFrame()
        divider.setObjectName("workspace_divider")
        divider.setFixedSize(1, 24)
        return divider

    def _setup_zoom_controls(self) -> None:
        zoom_bar = QWidget()
        zoom_bar.setObjectName("zoom_bar")
        row = QHBoxLayout(zoom_bar)
        row.setContentsMargins(3, 1, 3, 1)
        row.setSpacing(0)
        self.zoom_out_button = self._button("-", "Zoom out (Ctrl+-)")
        self.zoom_fit_button = self._button("100%", "Fit page (Ctrl+0)")
        self.zoom_in_button = self._button("+", "Zoom in (Ctrl+=)")
        for button, name, width, callback in (
            (self.zoom_out_button, "Zoom out", 34, lambda: self.canvas.zoom_by(0.8)),
            (self.zoom_fit_button, "Zoom 100%, fit page", 58, self.canvas.reset_view),
            (self.zoom_in_button, "Zoom in", 34, lambda: self.canvas.zoom_by(1.25)),
        ):
            button.setObjectName("zoom_action")
            button.setAccessibleName(name)
            button.setFixedSize(width, 34)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.canvas.zoom_changed.connect(self._show_zoom)
        self.statusBar().addPermanentWidget(zoom_bar)

    def _show_zoom(self, value: float) -> None:
        percentage = f"{value:.0%}"
        if self.zoom_fit_button.text() != percentage:
            self.zoom_fit_button.setText(percentage)
            self.zoom_fit_button.setAccessibleName(f"Zoom {percentage}, fit page")

    def _setup_shortcuts(self) -> None:
        for sequence, action in (
            ("P", lambda: self._select_tool(Tool.PEN)),
            ("E", lambda: self._select_tool(Tool.ERASER)),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+Shift+Delete", self.clear),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(lambda action=action: self._run_shortcut(action))
        escape = QShortcut(QKeySequence("Esc"), self)
        escape.setAutoRepeat(False)
        escape.activated.connect(self._escape)
        pause = QShortcut(QKeySequence("Space"), self.canvas)
        pause.setContext(Qt.ShortcutContext.WidgetShortcut)
        pause.setAutoRepeat(False)
        pause.activated.connect(self._toggle_gestures_paused)

    def _setup_tools(self) -> None:
        menu = self.menuBar().addMenu("&Tools")
        for tool, key in (
            (Tool.SELECT, "V"),
            (Tool.LINE, "L"),
            (Tool.RECTANGLE, "R"),
            (Tool.ELLIPSE, "O"),
            (Tool.ARROW, "A"),
        ):
            action = menu.addAction(tool.value)
            action.setShortcut(QKeySequence(key))
            action.setAutoRepeat(False)
            action.triggered.connect(
                lambda _checked=False, tool=tool: self._run_shortcut(
                    lambda: self._select_tool(tool)
                )
            )
        menu.addSeparator()
        for label, key, callback in (
            ("Suggest shape", "Ctrl+Shift+R", self._suggest_shape),
            ("Delete selected object", "Delete", self._remove_selection),
        ):
            action = menu.addAction(label)
            action.setShortcut(QKeySequence(key))
            action.setAutoRepeat(False)
            action.triggered.connect(
                lambda _checked=False, callback=callback: self._run_shortcut(callback)
            )

    def _suggest_shape(self) -> None:
        self._finish_input()
        original = self.canvas.selected_object()
        if original is None:
            self._notice("Select a freehand stroke to suggest a shape.")
            return
        suggestion = self._drawing.suggest_object(original)
        if suggestion is None:
            self._notice("No clear shape matches the selected stroke.")
            return
        with self._file_modal():
            self.canvas.show_suggestion(suggestion)
            try:
                result = QMessageBox.question(
                    self,
                    "Use suggested shape?",
                    f"Replace the selected stroke with a "
                    f"{suggestion.kind.value}? You can undo this.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
            finally:
                self.canvas.show_suggestion(None)
        if result == QMessageBox.StandardButton.Yes:
            try:
                self._drawing.replace_object(original, suggestion)
            except DrawingLimitError as error:
                self._notice(str(error))
            self._refresh_document()

    def _remove_selection(self) -> None:
        self._finish_input()
        selected = self.canvas.selected_object()
        if selected is None:
            return
        try:
            self._drawing.remove_object(selected.id)
            self.canvas.clear_selection()
            self._refresh_document()
        except DrawingLimitError as error:
            self._notice(str(error))

    def _run_shortcut(self, action: Callable[[], None]) -> None:
        if (
            not self._dialog_open
            and not self._closing
            and not isinstance(self.focusWidget(), (QLineEdit, QAbstractSpinBox))
        ):
            action()

    def _escape(self) -> None:
        if self._dialog_open or self._closing:
            return
        if self._presenting:
            self._leave_presentation()
        elif self.canvas.cancel_active():
            self._notice("Stroke canceled.")
        elif self._gestures.cancel(self._clock()):
            self.canvas.show_gesture(None)
            self._show_hand_target(None)
            self._refresh_document()
            self._notice("Gesture canceled. Point to rearm.")
        elif self.canvas.selected_object() is not None:
            self.canvas.clear_selection()
        elif self.camera_panel is not None:
            self.camera_panel.suspend()

    def _toggle_presentation(self) -> None:
        if not self._can_use_files():
            self._presentation_action.setChecked(self._presenting)
            return
        if self._presenting:
            self._leave_presentation()
            return
        self._finish_input()
        self._restore_maximized = self.isMaximized()
        self._presentation_controls(True)
        self.showFullScreen()
        self.canvas.setFocus()

    def _leave_presentation(self) -> None:
        if not self._presenting:
            return
        self._finish_input()
        self._presentation_controls(False)
        if self._restore_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.canvas.setFocus()

    def _presentation_controls(self, active: bool) -> None:
        self._presenting = active
        self._presentation_action.setChecked(active)
        self.camera_button.setVisible(not active)
        self.settings_button.setVisible(not active)
        self.exit_presentation.setVisible(active)
        self.camera_area.setVisible(not active and self.camera_button.isChecked())

    def _apply_theme(self) -> None:
        colors = surface_colors(self._settings.settings.theme)
        self.canvas.set_appearance(colors.stage, colors.stage_dot, colors.border, colors.focus)
        for button, icon in (
            (self.select_button, "select"),
            (self.pen_button, "pen"),
            (self.eraser_button, "eraser"),
            (self.undo_button, "undo"),
            (self.redo_button, "redo"),
            (self.clear_button, "clear"),
        ):
            button.setIcon(tool_icon(icon, colors.text, colors.disabled))
        self.setStyleSheet(
            f"QMainWindow, QWidget#workbench, QDialog {{ background: {colors.window}; }}"
            f"QWidget {{ color: {colors.text}; font-size: 14px; }}"
            "QLabel#brand { font-size: 18px; font-weight: 700; }"
            "QLabel#brand_mark { color: #ffffff; background: #235c45; "
            "border-radius: 9px; font-size: 18px; font-weight: 700; }"
            f"QLabel#board_name, QLabel#camera_state {{ color: {colors.muted}; }}"
            "QLabel#camera_state { padding-left: 6px; }"
            f"QWidget#board_header, QWidget#zoom_bar {{ background: {colors.panel}; "
            f"border: 1px solid {colors.line}; border-radius: 10px; }}"
            f"QWidget#tool_shelf {{ background: {colors.panel}; "
            f"border: 1px solid {colors.line}; border-radius: 18px; }}"
            f"QFrame#workspace_divider {{ background: {colors.line}; }}"
            f"QMenuBar, QStatusBar {{ background: {colors.window}; }}"
            "QMenuBar::item { padding: 5px 10px; }"
            f"QMenuBar::item:selected, QMenu::item:selected {{ background: {colors.selected}; }}"
            f"QMenu {{ background: {colors.panel}; border: 1px solid {colors.border}; }}"
            "QStatusBar::item { border: 0; }"
            f"QScrollArea#camera_area, QScrollArea#camera_area QWidget {{ "
            f"background: {colors.panel}; }}"
            f"QPushButton, QComboBox, QSpinBox {{ background: {colors.panel}; "
            f"border: 1px solid {colors.line}; border-radius: 9px; padding: 3px 9px; }}"
            f"QPushButton#camera_toggle {{ background: {colors.selected}; "
            "font-weight: 600; }"
            f"QPushButton#camera_toggle:checked {{ border-color: {colors.focus}; }}"
            "QPushButton#dock_action, QPushButton#swatch, QPushButton#zoom_action { "
            "background: transparent; border: 2px solid transparent; padding: 0; }"
            f"QPushButton:hover:enabled, QPushButton:checked {{ background: {colors.selected}; }}"
            f"QPushButton#dock_action:checked, QPushButton#swatch:checked {{ "
            f"background: {colors.selected}; border-color: {colors.focus}; }}"
            f"QPushButton#dock_action:hover:enabled, QPushButton#swatch:hover:enabled, "
            f"QPushButton#zoom_action:hover:enabled {{ background: {colors.selected}; }}"
            f"QPushButton:disabled, QComboBox:disabled {{ color: {colors.disabled}; }}"
            "QPushButton:focus, QComboBox:focus, QSpinBox:focus "
            f"{{ border: 2px solid {colors.focus}; }}"
            "QPushButton#dock_action:focus, QPushButton#swatch:focus, "
            "QPushButton#zoom_action:focus { "
            f"border-color: {colors.focus}; }}"
            f'QPushButton#dock_action[handTarget="true"], QPushButton#swatch[handTarget="true"] {{ '
            f"border: 2px dashed {colors.focus}; }}"
            f"QAbstractItemView {{ background: {colors.panel}; color: {colors.text}; "
            f"selection-background-color: {colors.selected}; selection-color: {colors.text}; }}"
        )

    def _toggle_camera_panel(self, visible: bool) -> None:
        self._interrupt_gestures()
        self.canvas.finish_active()
        self.camera_area.setVisible(visible)

    def _camera_status(self, message: str) -> None:
        self.camera_label.setToolTip(message)
        self.camera_label.setAccessibleName(message)
        self.camera_label.setText(message)

    def _populate_sizes(self) -> None:
        self.size_choice.blockSignals(True)
        self.size_choice.clear()
        pen = self._tool != Tool.ERASER
        noun = "Pen width" if pen else "Eraser diameter"
        value = self._ink_width if pen else self._eraser_radius * 2
        for width in (3, 6, 12, 24) if pen else (24, 48, 96, 144):
            self.size_choice.addItem(f"{width} pt", width)
        self.size_choice.setCurrentIndex(self.size_choice.findData(value))
        self.size_choice.setAccessibleName(noun)
        self.size_choice.setToolTip(f"{noun} in document units")
        self.size_choice.blockSignals(False)

    def _apply_brush(self) -> None:
        self._interrupt_gestures()
        self.canvas.set_brush(
            self._tool, _COLORS[self._color_index][2], self._ink_width, self._eraser_radius
        )

    def _select_tool(self, tool: Tool) -> None:
        self._tool = tool
        self._tool_group.setExclusive(False)
        for button, button_tool in self._tool_buttons:
            button.setChecked(tool == button_tool)
        self._tool_group.setExclusive(True)
        for swatch in self.swatches:
            swatch.setEnabled(tool not in (Tool.ERASER, Tool.SELECT))
        self.size_choice.setEnabled(tool != Tool.SELECT)
        self._populate_sizes()
        self._apply_brush()
        self._notice(f"{tool.value} selected.")

    def _select_color(self, index: int) -> None:
        self._color_index = index
        self.swatches[index].setChecked(True)
        self._apply_brush()
        self._notice(f"Ink color: {_COLORS[index][0]}.")

    def _select_size(self, index: int) -> None:
        if index < 0:
            return
        size = float(self.size_choice.itemData(index))
        if self._tool == Tool.ERASER:
            self._eraser_radius = size / 2
        else:
            self._ink_width = size
        self._apply_brush()

    def _refresh_document(self) -> None:
        history = self._drawing.history
        self.undo_button.setEnabled(history.undo_count > 0)
        self.redo_button.setEnabled(history.redo_count > 0)
        self.clear_button.setEnabled(bool(self._drawing.document.page.strokes))
        self._pages.update()
        page = self._drawing.document.page.id
        if self._view_page != page:
            self._view_page = page
            self.canvas.clear_selection()
            self.canvas.reset_view()
        suffix = " · Unsaved changes" if history.dirty else ""
        name = self._files.name if self._files is not None else "Untitled board"
        self.board_name.set_title(f"{name}{suffix}")
        self.setWindowTitle(f"AirBoard — {name}{suffix}")
        if history.limited:
            self.statusBar().showMessage("Older edits were removed from undo history.", 4000)
        self.canvas.update()

    def _notice(self, message: str) -> None:
        self.statusBar().showMessage(message, 5000)

    def undo(self) -> None:
        """Finish input and reverse one committed action."""
        self._interrupt_gestures()
        self.canvas.finish_active()
        if self._drawing.undo():
            self._refresh_document()
            self._notice("Undid the last edit.")

    def redo(self) -> None:
        """Finish input and reapply one committed action."""
        self._interrupt_gestures()
        self.canvas.finish_active()
        if self._drawing.redo():
            self._refresh_document()
            self._notice("Redid the last edit.")

    def _finish_input(self) -> None:
        self._interrupt_gestures()
        self.canvas.finish_active()

    def _before_dialog(self) -> None:
        self._finish_input()
        if self.camera_panel is not None:
            self.camera_panel.suspend()
        self._dialog_open = True

    def _can_use_files(self) -> bool:
        return not self._dialog_open and not self._closing

    @contextmanager
    def _file_modal(self) -> Iterator[None]:
        self._before_dialog()
        try:
            yield
        finally:
            self._dialog_open = False

    def _close_after_save(self) -> None:
        self.close()

    def clear(self) -> None:
        """Prompt explicitly and apply only the current one-use clear request."""
        if self._dialog_open:
            return
        self._interrupt_gestures()
        self.canvas.finish_active()
        request = self._drawing.request_clear()
        if request is None:
            return
        self._dialog_open = True
        box = QMessageBox(self)
        box.setOption(QMessageBox.Option.DontUseNativeDialog)
        box.setWindowTitle("Clear board?")
        box.setText(f"Remove all {request.stroke_count} strokes? You can undo this.")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.setEscapeButton(QMessageBox.StandardButton.Cancel)
        self._clear_dialog = box
        box.finished.connect(lambda result: self._finish_clear(box, request, result))
        box.open()

    def _finish_clear(self, box: QMessageBox, request: ClearRequest, result: int) -> None:
        self._interrupt_gestures()
        try:
            if result == QMessageBox.StandardButton.Yes.value:
                try:
                    self._drawing.confirm_clear(request)
                except DrawingLimitError as error:
                    self._notice(str(error))
            else:
                self._drawing.cancel_clear(request)
        finally:
            self._clear_dialog = None
            self._dialog_open = False
            box.deleteLater()
            self._refresh_document()

    def open_settings(self) -> None:
        """Pause input while the settings dialog owns focus."""
        if self._dialog_open:
            return
        self._before_dialog()
        dialog = SettingsDialog(self._settings, self)
        previous = self._settings.settings.gestures
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                if previous != self._settings.settings.gestures:
                    self._gestures.set_bindings(self._settings.settings.gestures, self._clock())
                self._apply_theme()
                self._notice("Settings saved.")
        finally:
            self._dialog_open = False
            dialog.deleteLater()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate and hasattr(self, "canvas"):
            self._mouse_held = False
            self._interrupt_gestures()
            self.canvas.finish_active()
            # Keep preview running while the owned Clear dialog takes focus.
            if self.camera_panel is not None and self._clear_dialog is None:
                self.camera_panel.suspend()
        return super().event(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Protect in-memory ink and keep Qt responsive during camera shutdown."""
        if self._dialog_open:
            event.ignore()
            return
        self._interrupt_gestures()
        self.canvas.finish_active()
        if self._files is not None and not self._closing:
            if not self._files.prepare_close(self._close_after_save):
                event.ignore()
                return
        elif self._drawing.history.dirty and not self._closing:
            self._before_dialog()
            try:
                answer = QMessageBox.question(
                    self,
                    "Close the whiteboard?",
                    "Closing discards this in-memory board.",
                    QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
            finally:
                self._dialog_open = False
            if answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        self._closing = True
        if self.camera_panel is not None and not self.camera_panel.begin_shutdown():
            root = self.centralWidget()
            if root is not None:
                root.setEnabled(False)
            event.ignore()
        else:
            event.accept()

    def cleanup(self) -> None:
        """Release owned workers when the event loop has already exited."""
        self._closing = True
        self._gestures.cancel(self._clock())
        self.canvas.cancel_active()
        if self._clear_dialog is not None:
            self._clear_dialog.reject()
        if self._files is not None:
            self._files.cleanup()
        if isinstance(self._app, QApplication):
            self._app.removeEventFilter(self)
        if self.camera_panel is not None:
            self.camera_panel.cleanup()

    def _interrupt_gestures(self, *, restart: bool = False) -> None:
        revision = self._drawing.history.revision
        stamp = self._clock()
        self._pair_floor = stamp
        self._pair_armed = False
        self._pair_previous = None
        try:
            if restart:
                self._gestures.restart(stamp)
            else:
                self._gestures.interrupt(stamp)
        except DrawingLimitError as error:
            self._notice(str(error))
        self.canvas.show_gesture(None)
        self._show_hand_target(None)
        if self._drawing.history.revision != revision:
            self._refresh_document()

    def _camera_boundary(self) -> None:
        self._interrupt_gestures(restart=True)
        self.hand_status.hide()

    def _toggle_gestures_paused(self) -> None:
        if self.pause_button.isEnabled():
            self.pause_button.toggle()

    def _set_gestures_paused(self, paused: bool) -> None:
        self._gestures_paused = paused
        self._interrupt_gestures()
        self.pause_button.setText("Resume gestures" if paused else "Pause gestures")
        self._notice("Gesture control paused." if paused else "Point your index finger to rearm.")

    def _app_state_changed(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self._mouse_held = False
            self._interrupt_gestures()
            if self.camera_panel is not None:
                self.camera_panel.suspend()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Left mouse presses win before canvas or toolbar handlers run."""
        kind = event.type()
        if watched is self.canvas and kind in (
            QEvent.Type.Resize,
            QEvent.Type.Hide,
            QEvent.Type.DevicePixelRatioChange,
            QEvent.Type.UngrabMouse,
        ):
            self._interrupt_gestures()
            self._mouse_held = False
        elif (
            kind
            in (
                QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseButtonRelease,
                QEvent.Type.MouseButtonDblClick,
            )
            and isinstance(watched, QWidget)
            and (watched is self or self.isAncestorOf(watched))
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            held = kind != QEvent.Type.MouseButtonRelease
            if self._mouse_held != held:
                self._mouse_held = held
                self._interrupt_gestures()
        return super().eventFilter(watched, event)

    def _route(self, point: Point | None) -> tuple[BoardTarget | None, Point | None]:
        if point is None or not (0 <= point.x <= 1 and 0 <= point.y <= 1):
            return None, None
        if point.y <= _PAPER_END:
            return BoardTarget.CANVAS, self.canvas.gesture_document_point(
                point.x, point.y / _PAPER_END
            )
        if point.y < _CONTROLS_START:
            return None, None
        x = point.x * self.toolbar.width()
        for target, button in self._gesture_controls.items():
            area = QRectF(button.geometry())
            if (
                button.isVisible()
                and button.isEnabled()
                and area.contains(QPointF(x, area.center().y()))
            ):
                return target, None
        return None, None

    def _show_hand_target(self, target: BoardTarget | None) -> None:
        button = self._gesture_controls.get(target) if target is not None else None
        if button is self._hot_button:
            return
        for element, highlighted in ((self._hot_button, False), (button, True)):
            if element is not None:
                element.setProperty("handTarget", highlighted)
                element.style().unpolish(element)
                element.style().polish(element)
                element.update()
        self._hot_button = button

    def _handle_pair(self, packet: Packet, pair: PairView) -> str:
        self._gestures.interrupt(packet.captured_ns)
        self.canvas.show_gesture(None)
        self._show_hand_target(None)
        if packet.captured_ns <= self._pair_floor or pair.state == PairState.WAITING:
            self._pair_armed = False
        elif pair.state == PairState.READY:
            self._pair_armed = True
        if pair.state == PairState.ACTIVE and self._pair_armed:
            previous = self._pair_previous
            if previous is not None:
                self.canvas.follow_hand_pair(previous, pair)
            self._pair_previous = pair
            return "Two-hand zoom and pan"
        self._pair_previous = None
        return "Pinch both hands" if self._pair_armed else "Open both hands to rearm"

    def _consume_gestures(self, packets: tuple[Packet, ...]) -> None:
        self.hand_status.show()
        if (
            QApplication.activeWindow() is not self
            or self._dialog_open
            or self._mouse_held
            or self.canvas.active
            or self.canvas.navigating
            or self._gestures_paused
            or self._closing
        ):
            self._interrupt_gestures()
            self.hand_status.setText("Hand paused" if self._gestures_paused else "Hand waiting")
            return
        before = self._drawing.history.revision
        brush = Brush(
            InkStyle(_COLORS[self._color_index][2], self._ink_width),
            self._eraser_radius,
        )
        pair_status = None
        for packet in packets:
            try:
                if packet.pair is not None and self._settings.settings.gestures.two_hand_navigation:
                    pair_status = self._handle_pair(packet, packet.pair)
                    continue
                self._pair_armed, self._pair_previous = False, None
                pair_status = None
                event = packet.interaction
                point = (
                    event.point
                    if packet.pose != Pose.UNKNOWN
                    or event.state in (State.TRANSITION, State.RELEASING)
                    else None
                )
                target, document_point = self._route(point)
                activation = self._gestures.consume(packet, target, document_point, brush)
            except DrawingLimitError as error:
                self._notice(str(error))
                self._interrupt_gestures()
                break
            if (
                not self._gestures.can_display(packet)
                or self._gestures.outside_canvas
                or self._gestures.recovering
            ):
                target, document_point = None, None
            if (
                document_point is None
                or not self._gestures.active
                or event.state not in (State.PINCH_PENDING, State.TRANSITION)
            ):
                self.canvas.show_gesture(
                    document_point,
                    self._gestures.active,
                    self._gestures.erasing,
                    packet.captured_ns if document_point is not None else None,
                )
            self._show_hand_target(target)
            if activation is not None:
                button = self._gesture_controls.get(activation)
                self._interrupt_gestures()
                if button is not None and button.isVisible() and button.isEnabled():
                    button.click()
                break
        if self._drawing.history.revision != before:
            self._refresh_document()
        if pair_status is not None:
            status = pair_status
        elif self._gestures.recovering:
            status = "Waiting for hand"
        elif self._gestures.outside_canvas:
            status = "Return to canvas"
        elif self._gestures.waiting_for_release:
            status = "Release pinch"
        elif self._gestures.choosing_mode:
            mode = self._settings.settings.gestures.double.value
            status = f"Pinch again to toggle {mode}"
        elif self._gestures.active:
            status = "Hand erasing" if self._gestures.erasing else "Hand drawing"
        else:
            status = "Hand ready" if self._gestures.armed else "Point to rearm"
        self.hand_status.setText(status)
