"""Adapters use fake native devices/results in CI; actual model smoke is opt-in."""

import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from airboard.domain.settings import CameraSettings
from airboard.domain.vision import Landmark, VisionSettings
from airboard.infrastructure import vision_adapters
from airboard.infrastructure.vision_adapters import (
    CameraError,
    MediaPipeTracker,
    ModelError,
    OpenCVCamera,
    load_vision_settings,
    make_preview,
    verified_model,
)
from tests.fixtures.vision import hand
from tests.unit.test_vision_pipeline import frame


def test_camera_read_release_requested_options_and_real_frame_dimensions():
    native = Mock()
    native.isOpened.return_value = True
    native.read.return_value = (True, np.zeros((3, 4, 3), dtype=np.uint8))
    capture = Mock(return_value=native)
    camera = OpenCVCamera(CameraSettings(2, 640, 480, 30, True), lambda: 123, capture)
    expected_backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_V4L2
    capture.assert_called_once_with(2, expected_backend)
    result = camera.read()
    assert (result.width, result.height, result.sequence, result.captured_ns) == (4, 3, 1, 123)
    assert len(result.bgr) == 36 and native.set.call_count == 4
    camera.close()
    native.release.assert_called_once()


@pytest.mark.parametrize(
    "pixels",
    [
        None,
        np.zeros((2, 2), dtype=np.uint8),
        np.zeros((2, 2, 4), dtype=np.uint8),
        np.zeros((2, 2, 3), dtype=np.float32),
    ],
)
def test_camera_disconnect_and_invalid_pixels(pixels):
    native = Mock()
    native.read.return_value = (pixels is not None, pixels)
    camera = OpenCVCamera(CameraSettings(0, 640, 480, 30, False), capture_factory=lambda *_: native)
    try:
        with pytest.raises(CameraError):
            camera.read()
        native.read.side_effect = cv2.error("read failure")
        with pytest.raises(CameraError):
            camera.read()
    finally:
        camera.close()
    native.release.assert_called_once()


def test_missing_busy_camera_releases_and_model_missing_modified(tmp_path):
    native = Mock()
    native.isOpened.return_value = False
    with pytest.raises(CameraError):
        OpenCVCamera(CameraSettings(0, 640, 480, 30, False), capture_factory=lambda *_: native)
    native.release.assert_called_once()
    path = tmp_path / "model.task"
    with pytest.raises(ModelError):
        verified_model(path)
    path.write_bytes(b"modified")
    with pytest.raises(ModelError):
        verified_model(path)


def test_tracker_native_contract_cpu_local_model_and_output_validation(monkeypatch):
    monkeypatch.setattr(vision_adapters, "verified_model", lambda _: b"verified-fixture")
    native = Mock()
    sample = hand()
    metric = tuple(Landmark(p.x / 10, p.y / 10, p.z / 10) for p in sample.landmarks)
    native.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[sample.landmarks],
        hand_world_landmarks=[metric],
        handedness=[[SimpleNamespace(category_name="Right", score=0.95)]],
    )
    options = []

    def factory(value):
        options.append(value)
        return native

    tracker = MediaPipeTracker(Path("unused"), VisionSettings(), factory)
    assert options[0].base_options.model_asset_buffer == b"verified-fixture"
    assert options[0].num_hands == 2 and options[0].min_hand_presence_confidence == 0.6
    assert tracker.detect(frame(timestamp=1)) == (replace(sample, world_landmarks=metric),)
    native.detect_for_video.return_value.hand_world_landmarks = []
    assert tracker.detect(frame(sequence=2, timestamp=2)) == (sample,)
    assert [call.args[1] for call in native.detect_for_video.call_args_list] == [0, 1]
    with pytest.raises(ValueError):
        tracker.detect(frame(timestamp=2))
    native.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[sample.landmarks], handedness=[]
    )
    with pytest.raises(ValueError):
        tracker.detect(frame(timestamp=3))
    native.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[sample.landmarks], hand_world_landmarks=[], handedness=[[]]
    )
    with pytest.raises(ValueError):
        tracker.detect(frame(timestamp=4))
    native.detect_for_video.return_value = SimpleNamespace(
        hand_landmarks=[sample.landmarks],
        hand_world_landmarks=[metric, metric],
        handedness=[[SimpleNamespace(category_name="Right", score=0.95)]],
    )
    with pytest.raises(ValueError, match="Malformed SDK world landmarks"):
        tracker.detect(frame(timestamp=5))
    tracker.close()
    native.close.assert_called_once()


def test_preview_rgb_mirror_aspect_and_no_source_mutation():
    raw = np.zeros((480, 640, 3), np.uint8)
    raw[:, :320, 0] = 255
    source = replace(frame(), width=640, height=480, bgr=raw.tobytes())
    plain = make_preview(source, (), None, False, VisionSettings())
    mirrored = make_preview(source, (), None, True, VisionSettings())
    a = np.frombuffer(plain.rgb, np.uint8).reshape(240, 320, 3)
    b = np.frombuffer(mirrored.rgb, np.uint8).reshape(240, 320, 3)
    assert np.array_equal(a[:, ::-1], b)
    assert tuple(a[120, 100]) == (0, 0, 255)
    assert source.bgr == raw.tobytes()
    sample = hand()
    overlay = make_preview(
        source, (sample, replace(sample, handedness="Left")), sample, True, VisionSettings()
    )
    assert overlay.rgb != mirrored.rgb


def test_optional_config_valid_overrides_and_missing(tmp_path):
    path = tmp_path / "vision.json"
    assert load_vision_settings(path) == VisionSettings()
    path.write_text('{"schema_version":1,"settings":{"roi":[0.1,0.1,0.9,0.9],"pinch_ms":90}}')
    assert load_vision_settings(path).pinch_ms == 90


@pytest.mark.parametrize(
    "data",
    [
        "x" * 16385,
        '{"schema_version":2,"settings":{}}',
        '{"schema_version":true,"settings":{}}',
        '{"schema_version":1,"settings":{"unknown":1}}',
        '{"schema_version":1,"settings":{"roi":1}}',
        '{"schema_version":1,"settings":{"beta":NaN}}',
        '{"schema_version":1,"settings":{"beta":' + "9" * 400 + "}}",
        "[" * 2000 + "]" * 2000,
        '{"schema_version":1,"settings":{},"settings":{}}',
    ],
)
def test_config_rejects_invalid_without_overwriting(tmp_path, data):
    path = tmp_path / "vision.json"
    path.write_text(data)
    with pytest.raises(ValueError):
        load_vision_settings(path)
    assert path.read_text() == data


@pytest.mark.model
def test_real_cpu_video_model_on_generated_blank_frames():
    path = Path(__file__).resolve().parents[2] / "assets/models/hand_landmarker.task"
    assert len(verified_model(path)) == 7819105
    tracker = MediaPipeTracker(path, VisionSettings())
    try:
        for index in range(3):
            assert tracker.detect(frame(index, index * 33_000_000, 640, 480)) == ()
    finally:
        tracker.close()
