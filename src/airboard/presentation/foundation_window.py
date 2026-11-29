"""Working startup/preferences surface for the foundation milestone."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from airboard.application.settings import SettingsError, SettingsSession
from airboard.domain.settings import Theme


class FoundationWindow(QMainWindow):
    """Display genuine startup state and persist theme changes via a use case."""

    def __init__(self, session: SettingsSession, startup_warning: str | None = None) -> None:
        super().__init__()
        self._session = session
        self.setWindowTitle("AirBoard")
        self.setMinimumSize(640, 420)
        self.resize(960, 640)
        surface = QWidget()
        surface.setObjectName("surface")
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(48, 40, 48, 32)
        label = QLabel("AIRBOARD")
        label.setObjectName("brand")
        layout.addWidget(label)
        title = QLabel("Your hand is your pen.")
        title.setObjectName("title")
        layout.addWidget(title)
        description = QLabel(
            "Foundation ready\n\n"
            "Preferences and local diagnostics are available.\n"
            "Drawing and hand tracking will arrive in later development phases."
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addStretch()
        preferences = QHBoxLayout()
        theme_label = QLabel("Appearance")
        self.theme_choice = QComboBox()
        self.theme_choice.setObjectName("theme_choice")
        self.theme_choice.setAccessibleName("Appearance theme")
        self.theme_choice.addItem("Light", Theme.LIGHT.value)
        self.theme_choice.addItem("Dark", Theme.DARK.value)
        self.theme_choice.setCurrentIndex(0 if session.settings.theme is Theme.LIGHT else 1)
        theme_label.setBuddy(self.theme_choice)
        self.theme_choice.setMinimumHeight(48)
        preferences.addWidget(theme_label)
        preferences.addWidget(self.theme_choice, 1)
        self.save_button = QPushButton("Save preference")
        self.save_button.setMinimumHeight(48)
        self.save_button.clicked.connect(self.save_theme)
        preferences.addWidget(self.save_button)
        layout.addLayout(preferences)
        self.feedback = QLabel(session.warning or startup_warning or "Settings are stored locally.")
        self.feedback.setObjectName("feedback")
        self.feedback.setWordWrap(True)
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.feedback)
        close_button = QPushButton("Close AirBoard")
        close_button.setMinimumHeight(48)
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.setCentralWidget(surface)
        self.statusBar().showMessage("Camera off  |  No model loaded  |  Development foundation")
        self._apply_theme()

    def _apply_theme(self) -> None:
        dark = self._session.settings.theme is Theme.DARK
        background, foreground, control = (
            ("#17212b", "#eef3f8", "#263747") if dark else ("#f4f7fa", "#16212c", "#ffffff")
        )
        self.setStyleSheet(
            f"QWidget {{ background: {background}; color: {foreground}; font-size: 15px; }}"
            "QLabel#brand { color: #438fe3; font-size: 15px; font-weight: 700; }"
            "QLabel#title { font-size: 32px; font-weight: 600; margin: 20px 0; }"
            f"QComboBox, QPushButton {{ background: {control}; border: 1px solid #71869b;"
            "border-radius: 8px; padding: 8px 16px; }"
            "QPushButton:focus, QComboBox:focus { border: 2px solid #438fe3; }"
            "QLabel#feedback { margin: 16px 0; }"
        )

    def save_theme(self) -> None:
        """Report failures visibly; never apply a falsely persisted preference."""
        try:
            self._session.change_theme(Theme(self.theme_choice.currentData()))
        except SettingsError as error:
            self.feedback.setText(str(error))
            logging.getLogger("airboard").warning("settings.save_failed", exc_info=True)
        else:
            self._apply_theme()
            self.feedback.setText(
                "Preference saved. It will be restored next time you open AirBoard."
            )
            logging.getLogger("airboard").info("settings.theme_saved")
