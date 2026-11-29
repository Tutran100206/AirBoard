"""Real Qt workflows, with no model and no physical webcam."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from airboard.application.settings import SettingsSession
from airboard.domain.settings import Theme
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.main import main
from airboard.presentation.foundation_window import FoundationWindow


def make_window(qtbot: QtBot, path: Path) -> tuple[FoundationWindow, SettingsSession]:
    session = SettingsSession(JsonSettingsStore(path, load_defaults()))
    window = FoundationWindow(session)
    qtbot.addWidget(window)
    window.show()
    return window, session


def test_theme_save_and_restart_restore_preference(qtbot: QtBot, tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    window, session = make_window(qtbot, path)
    window.theme_choice.setCurrentIndex(1)
    qtbot.mouseClick(window.save_button, Qt.MouseButton.LeftButton)
    assert "Preference saved" in window.feedback.text()
    assert session.settings.theme is Theme.DARK
    window.close()
    reopened, _ = make_window(qtbot, path)
    assert reopened.theme_choice.currentData() == "dark"
    assert "Camera off" in reopened.statusBar().currentMessage()
    assert json.loads(path.read_text(encoding="utf-8"))["theme"] == "dark"


def test_bad_settings_stay_visible_and_preserved(qtbot: QtBot, tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("do-not-replace", encoding="utf-8")
    window, session = make_window(qtbot, path)
    assert "Invalid settings" in window.feedback.text()
    window.theme_choice.setCurrentIndex(1)
    qtbot.mouseClick(window.save_button, Qt.MouseButton.LeftButton)
    assert "Repair or rename" in window.feedback.text()
    assert session.settings.theme is Theme.LIGHT
    assert path.read_text(encoding="utf-8") == "do-not-replace"


def test_real_bootstrap_event_loop_and_cleanup(qapp: QApplication, tmp_path: Path) -> None:
    previous_hook = sys.excepthook
    handlers = logging.getLogger("airboard").handlers.copy()
    assert main(["--workspace", str(tmp_path), "--smoke-test"]) == 0
    assert sys.excepthook is previous_hook
    assert logging.getLogger("airboard").handlers == handlers
    contents = (tmp_path / "logs" / "airboard.jsonl").read_text(encoding="utf-8")
    assert "application.started" in contents and "application.stopped" in contents
    assert not (tmp_path / "local-data" / "settings.json").exists()


@pytest.mark.parametrize("mode", [[], ["--vision"], ["--foundation"]])
def test_camera_off_starts_without_importing_vision_sdks(tmp_path: Path, mode: list[str]) -> None:
    code = (
        "import sys; from airboard.main import main; "
        f"assert main({['--workspace', str(tmp_path), '--smoke-test', *mode]!r}) == 0; "
        "assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=20)


def test_startup_missing_workspace_returns_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--workspace", str(tmp_path / "missing")]) == 2
    assert "startup failed" in capsys.readouterr().err
