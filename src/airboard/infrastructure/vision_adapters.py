"""OpenCV and MediaPipe adapters; instantiated only inside the vision process."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable
from dataclasses import fields
from importlib.resources import files
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from airboard.application.gesture_input import CONTROLS_START, PAPER_END
from airboard.application.vision import Frame, Preview
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import Hand, Landmark, VisionSettings


class CameraError(RuntimeError):
    """Missing, busy, disconnected or invalid camera output."""


class ModelError(RuntimeError):
    """Local model missing, modified or unavailable to the runtime."""


def verified_model(path: Path) -> bytes:
    """Read a bounded local model and verify pinned bytes before native parsing."""
    manifest = json.loads(files("airboard.config").joinpath("hand_landmarker.json").read_text())
    try:
        with path.open("rb") as stream:
            data = stream.read(int(manifest["size_bytes"]) + 1)
    except OSError as error:
        raise ModelError("Model unavailable. Run scripts/prepare_model.py during setup.") from error
    if (
        len(data) != manifest["size_bytes"]
        or hashlib.sha256(data).hexdigest() != manifest["sha256"]
    ):
        raise ModelError("Model digest mismatch. Restore the verified local model.")
    return data


def load_vision_settings(path: Path) -> VisionSettings:
    """Load optional strict tuning overrides; never repair or overwrite user files."""
    try:
        with path.open("rb") as stream:
            data = stream.read(16385)
    except FileNotFoundError:
        return VisionSettings()
    if len(data) > 16384:
        raise ValueError("Vision configuration exceeds 16 KiB.")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate vision setting.")
            result[key] = value
        return result

    try:
        raw = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except RecursionError as error:
        raise ValueError("Vision configuration has too many nested values.") from error
    if (
        not isinstance(raw, dict)
        or set(raw) != {"schema_version", "settings"}
        or type(raw["schema_version"]) is not int
        or raw["schema_version"] != 1
    ):
        raise ValueError("Unsupported vision configuration schema.")
    settings = raw["settings"]
    if not isinstance(settings, dict) or not set(settings) <= {
        f.name for f in fields(VisionSettings)
    }:
        raise ValueError("Unsupported vision settings.")
    if "roi" in settings:
        if not isinstance(settings["roi"], list):
            raise ValueError("ROI must be an array.")
        settings["roi"] = tuple(settings["roi"])
    return VisionSettings(**settings)


class OpenCVCamera:
    """Own capture on one thread, using DirectShow on Windows and V4L2 on Linux."""

    def __init__(
        self,
        settings: CameraSettings,
        clock: Callable[[], int] = perf_counter_ns,
        capture_factory: Callable[[int, int], Any] | None = None,
    ) -> None:
        import cv2

        self._clock, self._sequence = clock, 0
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_V4L2
        self._capture = (capture_factory or cv2.VideoCapture)(settings.device_id, backend)
        try:
            if not self._capture.isOpened():
                raise CameraError("Camera missing or busy. Check permissions/device selection.")
            for prop, value in (
                (cv2.CAP_PROP_FRAME_WIDTH, settings.width),
                (cv2.CAP_PROP_FRAME_HEIGHT, settings.height),
                (cv2.CAP_PROP_FPS, settings.fps),
                (cv2.CAP_PROP_BUFFERSIZE, 1),
            ):
                self._capture.set(prop, value)
        except Exception:
            self._capture.release()
            raise

    def read(self) -> Frame:
        """Timestamp immediately after successful capture, before any processing."""
        import cv2
        import numpy as np

        try:
            success, pixels = self._capture.read()
        except cv2.error as error:
            raise CameraError("Camera read failed. Check device connection.") from error
        captured = self._clock()
        if (
            not success
            or pixels is None
            or pixels.dtype != np.uint8
            or pixels.ndim != 3
            or pixels.shape[2] != 3
        ):
            raise CameraError("Camera disconnected or returned invalid BGR8 pixels.")
        self._sequence += 1
        return Frame(
            self._sequence, captured, int(pixels.shape[1]), int(pixels.shape[0]), pixels.tobytes()
        )

    def close(self) -> None:
        """Release on the same thread that opened the device."""
        self._capture.release()


class MediaPipeTracker:
    """Local CPU VIDEO inference; bytes verified before model construction."""

    def __init__(
        self,
        path: Path,
        settings: VisionSettings,
        engine_factory: Callable[[Any], Any] | None = None,
    ) -> None:
        data = verified_model(path)
        import mediapipe as mp  # type: ignore[import-untyped]

        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_buffer=data, delegate=mp.tasks.BaseOptions.Delegate.CPU
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=settings.detection_confidence,
            min_hand_presence_confidence=settings.presence_confidence,
            min_tracking_confidence=settings.tracking_confidence,
        )
        self._engine = (engine_factory or mp.tasks.vision.HandLandmarker.create_from_options)(
            options
        )
        self._last_ns = -1
        self._last_ms = -1

    def detect(self, frame: Frame) -> tuple[Hand, ...]:
        """Convert BGR once; convert native outputs into validated immutable observations."""
        import cv2
        import mediapipe as mp
        import numpy as np

        if frame.captured_ns <= self._last_ns:
            raise ValueError("Inference requires strictly increasing capture timestamps.")
        # SDK timestamps are milliseconds; preserve ordering for sub-ms test frames.
        milliseconds = max(frame.captured_ns // 1_000_000, self._last_ms + 1)
        pixels = np.frombuffer(frame.bgr, dtype=np.uint8).reshape(frame.height, frame.width, 3)
        image = mp.Image(
            image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB)
        )
        result = self._engine.detect_for_video(image, milliseconds)
        self._last_ns, self._last_ms = frame.captured_ns, milliseconds
        if len(result.hand_landmarks) != len(result.handedness) or len(result.hand_landmarks) > 2:
            raise ValueError("Malformed SDK hand result.")
        world = result.hand_world_landmarks
        if world and len(world) != len(result.hand_landmarks):
            raise ValueError("Malformed SDK world landmarks.")
        hands = []
        for index, (landmarks, categories) in enumerate(
            zip(result.hand_landmarks, result.handedness, strict=True)
        ):
            if len(categories) != 1:
                raise ValueError("Ambiguous SDK handedness.")
            hands.append(
                Hand(
                    tuple(Landmark(p.x, p.y, p.z) for p in landmarks),
                    categories[0].category_name,
                    categories[0].score,
                    tuple(Landmark(p.x, p.y, p.z) for p in world[index]) if world else None,
                )
            )
        return tuple(hands)

    def close(self) -> None:
        """Release the native graph deterministically."""
        self._engine.close()


def make_preview(
    frame: Frame,
    hands: tuple[Hand, ...],
    active: Hand | None,
    mirror: bool,
    settings: VisionSettings,
) -> Preview:
    """Render bounded diagnostic RGB preview; active hand green, others gray."""
    import cv2
    import numpy as np

    scale = min(320 / frame.width, 240 / frame.height)
    width, height = max(1, int(frame.width * scale)), max(1, int(frame.height * scale))
    pixels = np.frombuffer(frame.bgr, dtype=np.uint8).reshape(frame.height, frame.width, 3)
    rgb = cv2.cvtColor(cv2.resize(pixels, (width, height)), cv2.COLOR_BGR2RGB)
    for hand in hands:
        color = (60, 240, 100) if hand is active else (150, 150, 150)
        for landmark in hand.landmarks:
            cv2.circle(
                rgb,
                (round(landmark.x * (width - 1)), round(landmark.y * (height - 1))),
                2,
                color,
                -1,
            )
    left, top, right, bottom = settings.roi
    for split in (PAPER_END, CONTROLS_START):
        y = round((top + split * (bottom - top)) * (height - 1))
        cv2.line(
            rgb, (round(left * (width - 1)), y), (round(right * (width - 1)), y), (255, 180, 40), 1
        )
    cv2.rectangle(
        rgb,
        (round(left * (width - 1)), round(top * (height - 1))),
        (round(right * (width - 1)), round(bottom * (height - 1))),
        (255, 180, 40),
        1,
    )
    if mirror:
        rgb = cv2.flip(rgb, 1)
    return Preview(frame.captured_ns, width, height, rgb.tobytes())
