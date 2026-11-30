"""Application composition root and deterministic desktop lifecycle."""

from __future__ import annotations

import argparse
import multiprocessing
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--vision", action="store_true", help="Open standalone vision diagnostics")
    mode.add_argument("--foundation", action="store_true", help="Open the preferences shell")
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
    from airboard.presentation.vision_window import VisionWindow
    from airboard.presentation.whiteboard_window import WhiteboardWindow

    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication([sys.argv[0]])
    app.setApplicationName("AirBoard")
    app.setApplicationVersion(__version__)
    logs = LogSession(paths.logs, session.settings.logging)
    previous_hook = sys.excepthook
    window: FoundationWindow | VisionWindow | WhiteboardWindow | None = None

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
        if options.foundation:
            window = FoundationWindow(session, logs.warning)
        else:
            from airboard.application.drawing import DrawingSession
            from airboard.application.vision import SessionState, VisionSession
            from airboard.domain.canvas import CanvasDocument
            from airboard.domain.commands import CommandManager
            from airboard.domain.vision import VisionSettings
            from airboard.infrastructure.project_files import JsonProjectStore
            from airboard.infrastructure.vision_adapters import load_vision_settings
            from airboard.infrastructure.vision_worker import ProcessWorker

            root = paths.root
            vision_factory: Callable[[int, bool], VisionSession] | None = None
            camera_warning = None
            tuning = VisionSettings()
            try:
                model_path = (root / "assets/models/hand_landmarker.task").resolve()
                tuning_path = (root / "local-data/vision.json").resolve()
                if not model_path.is_relative_to(root) or not tuning_path.is_relative_to(root):
                    raise ValueError("Vision paths must stay within the workspace.")
                tuning = load_vision_settings(tuning_path)
            except (OSError, RuntimeError, ValueError) as error:
                camera_warning = f"Invalid vision configuration ({type(error).__name__})."
            else:

                def create_vision(device: int, mirror: bool) -> VisionSession:
                    camera = replace(session.settings.camera, device_id=device, mirror=mirror)
                    return VisionSession(
                        lambda generation: ProcessWorker(
                            generation,
                            camera,
                            tuning,
                            model_path,
                            pointer_only=not options.vision,
                            two_hand_navigation=session.settings.gestures.two_hand_navigation,
                        ),
                        perf_counter_ns,
                        tuning,
                    )

                vision_factory = create_vision

            def log_vision_state(state: SessionState) -> None:
                event = f"vision.{state.value}"
                if state in (SessionState.RETRY, SessionState.ERROR):
                    logs.logger.warning(event)
                else:
                    logs.logger.info(event)

            if options.vision:
                if vision_factory is None:
                    print(camera_warning, file=sys.stderr)
                    return 2
                window = VisionWindow(
                    vision_factory, session.settings.camera, logs.warning, log_vision_state
                )
            else:
                window = WhiteboardWindow(
                    DrawingSession(CommandManager(CanvasDocument.blank())),
                    session,
                    vision_factory,
                    logs.warning,
                    camera_warning,
                    log_vision_state,
                    gesture_settings=tuning,
                    project_store=JsonProjectStore(),
                )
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
            if isinstance(window, (VisionWindow, WhiteboardWindow)):
                window.cleanup()
            window.close()
        logs.logger.info("application.stopped")
        logs.close()
