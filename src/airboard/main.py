"""Application composition root and deterministic desktop lifecycle."""

from __future__ import annotations

import argparse
import multiprocessing
import sys
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType

from airboard import __version__
from airboard.application.settings import SettingsSession
from airboard.infrastructure.configuration import JsonSettingsStore, load_defaults
from airboard.infrastructure.logging import LogSession
from airboard.infrastructure.paths import WorkspacePaths


def main(argv: Sequence[str] | None = None) -> int:
    """Run the desktop shell; smoke mode executes the real event loop then closes."""
    parser = argparse.ArgumentParser(description="AirBoard — Your hand is your pen.")
    parser.add_argument("--version", action="version", version=f"AirBoard {__version__}")
    parser.add_argument(
        "--workspace", type=Path, default=Path.cwd(), help="Existing data workspace"
    )
    parser.add_argument(
        "--smoke-test", action="store_true", help="Start and close without hardware"
    )
    options = parser.parse_args(argv)
    multiprocessing.freeze_support()
    try:
        paths = WorkspacePaths.from_root(options.workspace)
        session = SettingsSession(JsonSettingsStore(paths.settings, load_defaults()))
    except (OSError, ValueError) as error:
        print(
            f"AirBoard startup failed ({type(error).__name__}). Check workspace and installation.",
            file=sys.stderr,
        )
        return 2

    # Import Qt only for desktop startup. Version/help never load Qt or CV libraries.
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from airboard.presentation.foundation_window import FoundationWindow

    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication([sys.argv[0]])
    app.setApplicationName("AirBoard")
    app.setApplicationVersion(__version__)
    logs = LogSession(paths.logs, session.settings.logging)
    previous_hook = sys.excepthook
    window: FoundationWindow | None = None

    def handle_exception(
        kind: type[BaseException], error: BaseException, traceback: TracebackType | None
    ) -> None:
        logs.logger.critical("application.unhandled_exception", exc_info=(kind, error, traceback))
        print(
            f"AirBoard stopped after an unexpected {kind.__name__}. See local diagnostics.",
            file=sys.stderr,
        )
        app.exit(1)

    try:
        sys.excepthook = handle_exception
        window = FoundationWindow(session, logs.warning)
        window.show()
        logs.logger.info("application.started")
        if session.warning:
            logs.logger.warning("settings.fallback_active")
        if options.smoke_test:
            QTimer.singleShot(100, window.close)
        return app.exec()
    finally:
        sys.excepthook = previous_hook
        if window is not None:
            window.close()
        logs.logger.info("application.stopped")
        logs.close()
