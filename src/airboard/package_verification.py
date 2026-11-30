"""Opt-in checks of the executable, spawned CPU model and local file workflow."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from airboard.application.vision import Frame, SessionState, VisionSession
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import VisionSettings
from airboard.infrastructure.vision_adapters import MediaPipeTracker
from airboard.infrastructure.vision_transport import SharedChannels
from airboard.infrastructure.vision_worker import ProcessWorker, run_worker

_CAMERA = CameraSettings(0, 640, 480, 30, True)
_PIXELS = bytes(_CAMERA.width * _CAMERA.height * 3)


class _GeneratedCamera:
    def __init__(self) -> None:
        self._sequence = 0

    def read(self) -> Frame:
        sleep(1 / _CAMERA.fps)
        self._sequence += 1
        return Frame(self._sequence, perf_counter_ns(), _CAMERA.width, _CAMERA.height, _PIXELS)

    def close(self) -> None:
        """The verification fixture owns no camera or native handles."""


def _verify_worker(
    channels: SharedChannels,
    generation: int,
    camera: CameraSettings,
    settings: VisionSettings,
    model: Path,
) -> None:
    run_worker(
        channels,
        generation,
        settings,
        camera.mirror,
        _GeneratedCamera,
        lambda: MediaPipeTracker(model, settings),
        pointer_only=True,
    )


def _check_worker(model: Path) -> None:
    tuning = VisionSettings()
    session = VisionSession(
        lambda generation: ProcessWorker(generation, _CAMERA, tuning, model, _verify_worker),
        perf_counter_ns,
        tuning,
    )
    session.start()
    try:
        deadline = perf_counter_ns() + 12_000_000_000
        samples = 0
        while perf_counter_ns() < deadline and samples < 3:
            samples += len(session.poll())
            if session.state not in (SessionState.STARTING, SessionState.RUNNING):
                raise RuntimeError(session.message)
            sleep(0.01)
        if samples < 3:
            raise RuntimeError("The spawned model worker did not produce three valid results.")
        session.stop()
        deadline = perf_counter_ns() + 3_000_000_000
        while perf_counter_ns() < deadline and session.state == SessionState.STOPPING:
            session.poll()
            sleep(0.01)
        if session.state != SessionState.STOPPED:
            raise RuntimeError("The spawned model worker did not finish shutdown.")
    finally:
        if session.state != SessionState.STOPPED:
            session.emergency_close()


def _check_files(workspace: Path) -> None:
    from PySide6.QtGui import QImage

    from airboard.application.drawing import DrawingSession
    from airboard.application.projects import ExportImage, ImageFormat
    from airboard.domain.canvas import CanvasDocument, InkStyle
    from airboard.domain.commands import CommandManager
    from airboard.domain.geometry import Point
    from airboard.infrastructure.project_files import JsonProjectStore
    from airboard.presentation.raster import encode_image

    drawing = DrawingSession(CommandManager(CanvasDocument.blank(320, 200)))
    drawing.add_page()
    epoch = drawing.begin_pen(Point(32, 32), InkStyle((15, 55, 110, 255), 8))
    drawing.update(epoch, Point(64, 64))
    if not drawing.finish(epoch) or not drawing.undo() or not drawing.redo():
        raise RuntimeError("Could not draw and round-trip history.")
    document = drawing.document
    store = JsonProjectStore()
    with TemporaryDirectory(dir=workspace, prefix="airboard-check-") as directory:
        root = Path(directory)
        project = root / "board.airboard"
        revision = store.save(project, document, None)
        opened = store.load(project)
        if opened.document != document or opened.revision != revision or len(document.pages) != 2:
            raise RuntimeError("Saved board round-trip did not preserve both pages.")
        for fmt in ImageFormat:
            image = root / f"board.{fmt.value.lower()}"
            store.save_image(image, encode_image(ExportImage(document.page, fmt, 1, True)), None)
            decoded = QImage(str(image))
            if (
                decoded.isNull()
                or (decoded.width(), decoded.height()) != (320, 200)
                or decoded.pixelColor(32, 32).red() > 80
            ):
                raise RuntimeError(f"{fmt.value} did not retain the expected dimensions and ink.")


def verify_bundle(workspace: Path, model: Path) -> dict[str, str]:
    """Check real local dependencies through the same model, paths and file adapters."""
    import cv2
    import numpy as np

    if cv2.cvtColor(np.zeros((8, 8, 3), dtype=np.uint8), cv2.COLOR_BGR2RGB).shape != (8, 8, 3):
        raise RuntimeError("OpenCV native conversion failed.")
    if not cv2.videoio_registry.isBackendBuiltIn(cv2.CAP_DSHOW):
        raise RuntimeError("The native DirectShow camera backend is missing.")
    _check_files(workspace)
    _check_worker(model)
    return {"native_cv": "passed", "projects_and_export": "passed", "spawned_cpu_model": "passed"}
