"""Isolated native worker with capture-thread ownership and bounded shared transport."""

from __future__ import annotations

import multiprocessing
from collections.abc import Callable
from pathlib import Path
from threading import Thread
from time import perf_counter_ns

from airboard.application.vision import (
    CameraPort,
    Frame,
    Packet,
    Preview,
    TrackerPort,
    VisionPipeline,
)
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import VisionSettings
from airboard.infrastructure.vision_adapters import (
    CameraError,
    MediaPipeTracker,
    ModelError,
    OpenCVCamera,
    make_preview,
)
from airboard.infrastructure.vision_transport import Fault, LatestSlot, SharedChannels


def stopping(channels: SharedChannels) -> bool:
    """Read flags afresh; capture and processing threads may set them asynchronously."""
    return bool(channels.stop.value or channels.fault_code.value)


def run_worker(
    channels: SharedChannels,
    generation: int,
    settings: VisionSettings,
    mirror: bool,
    camera_factory: Callable[[], CameraPort],
    tracker_factory: Callable[[], TrackerPort],
    clock: Callable[[], int] = perf_counter_ns,
    *,
    pointer_only: bool = False,
    two_hand_navigation: bool = False,
) -> None:
    """Run inference on the process main thread; only capture thread touches the camera."""
    slot: LatestSlot[Frame] = LatestSlot()
    tracker: TrackerPort | None = None
    capture: Thread | None = None

    def capture_frames() -> None:
        camera: CameraPort | None = None
        try:
            camera = camera_factory()
            while not stopping(channels):
                frame = camera.read()
                if not channels.stop.value:
                    slot.put(frame)
        except Exception:
            # This is the native-thread exception boundary: report a latched visible
            # failure rather than letting an unnoticed thread exception keep input alive.
            channels.fault_code.value = Fault.CAMERA
        finally:
            if camera is not None:
                try:
                    camera.close()
                except Exception:
                    channels.fault_code.value = Fault.CAMERA

    try:
        tracker = tracker_factory()
        pipeline = VisionPipeline(
            settings, mirror, pointer_only=pointer_only, two_hand_navigation=two_hand_navigation
        )
        capture = Thread(target=capture_frames, name="airboard-capture", daemon=True)
        capture.start()
        sequence, last_preview = 0, -100_000_000
        while not stopping(channels):
            frame = slot.take()
            if frame is None:
                continue
            started = clock()
            hands = tracker.detect(frame)
            inferred = clock()
            if stopping(channels):
                break
            if not 0 <= inferred - frame.captured_ns <= settings.stale_ms * 1_000_000:
                channels.fault_code.value = Fault.TRACKING
                break
            pose, interaction = pipeline.process(frame, hands)
            sequence += 1
            packet = Packet(
                generation,
                sequence,
                frame.sequence,
                frame.captured_ns,
                clock(),
                inferred - started,
                slot.dropped,
                pose,
                interaction,
                pipeline.pair_view,
            )
            if not channels.publish(packet):
                break
            if inferred - last_preview >= 100_000_000:
                channels.publish_preview(
                    make_preview(frame, hands, pipeline.active_hand, mirror, settings)
                )
                last_preview = inferred
    except ModelError:
        channels.fault_code.value = Fault.MODEL
    except CameraError:
        channels.fault_code.value = Fault.CAMERA
    except Exception:
        channels.fault_code.value = Fault.TRACKING
    finally:
        channels.stop.value = 1
        if tracker is not None:
            try:
                tracker.close()
            except Exception:
                channels.fault_code.value = Fault.TRACKING
        if capture is not None:
            # A native read/release may hang here; the parent owns the 2-second
            # cooperative deadline and can terminate this entire isolated process.
            capture.join()


def worker_entry(
    channels: SharedChannels,
    generation: int,
    camera: CameraSettings,
    settings: VisionSettings,
    model_path: Path,
    *,
    pointer_only: bool = False,
    two_hand_navigation: bool = False,
) -> None:
    """Spawn-safe production entry; native factories never run in the GUI process."""
    run_worker(
        channels,
        generation,
        settings,
        camera.mirror,
        lambda: OpenCVCamera(camera),
        lambda: MediaPipeTracker(model_path, settings),
        pointer_only=pointer_only,
        two_hand_navigation=two_hand_navigation,
    )


class ProcessWorker:
    """Owned spawn process; fresh fixed buffers are allocated for every generation."""

    def __init__(
        self,
        generation: int,
        camera: CameraSettings,
        settings: VisionSettings,
        model_path: Path,
        entry: Callable[[SharedChannels, int, CameraSettings, VisionSettings, Path], None]
        | None = None,
        *,
        pointer_only: bool = False,
        two_hand_navigation: bool = False,
    ) -> None:
        self.channels = SharedChannels()
        context = multiprocessing.get_context("spawn")
        options: dict[str, bool] = {}
        if entry is None and pointer_only:
            options["pointer_only"] = True
            if two_hand_navigation:
                options["two_hand_navigation"] = True
        self._process = context.Process(
            target=entry or worker_entry,
            args=(self.channels, generation, camera, settings, model_path),
            kwargs=options,
            name="AirBoard vision",
            daemon=True,
        )

    def start(self) -> None:
        self._process.start()

    def request_stop(self) -> None:
        self.channels.stop.value = 1

    def is_alive(self) -> bool:
        return self._process.is_alive()

    def terminate(self) -> None:
        if self._process.is_alive():
            try:
                self._process.terminate()
            except PermissionError:
                # Windows can race a natural process exit with TerminateProcess.
                if self._process.is_alive():
                    raise

    def close(self) -> None:
        """Reap an exited process, with a bounded wait only on emergency teardown."""
        self._process.join(timeout=1 if self._process.is_alive() else 0)
        self._process.close()

    def drain(self) -> tuple[Packet, ...]:
        return self.channels.drain()

    def preview(self) -> Preview | None:
        return self.channels.preview()

    def fault(self) -> str | None:
        messages = {
            Fault.CAMERA: "Camera unavailable. Check device, other apps and Windows permissions.",
            Fault.MODEL: "Model unavailable/modified. Run scripts/prepare_model.py during setup.",
            Fault.TRACKING: "Inference failed or timed out. Tracking ended safely.",
            Fault.OVERFLOW: "Vision event channel overflow. Interaction ended safely.",
            Fault.INTERNAL: "Invalid vision channel data. Interaction ended safely.",
        }
        code = self.channels.fault_code.value
        return messages.get(Fault(code)) if code else None
