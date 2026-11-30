"""Vision ports, bounded immutable messages and SDK-independent orchestration."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Protocol

from airboard.domain.gesture_state import Action, GestureMachine, Interaction, State
from airboard.domain.gestures import GeometryClassifier, HandSelector, ThumbIndexClassifier
from airboard.domain.mapping import CoordinateMapper, OneEuroFilter
from airboard.domain.pair_gestures import PairGestures, PairView
from airboard.domain.vision import Candidate, Hand, Point, Pose, VisionSettings


@dataclass(frozen=True, slots=True)
class Frame:
    """Owned BGR8 bytes; no mutable array or SDK object crosses a boundary."""

    sequence: int
    captured_ns: int
    width: int
    height: int
    bgr: bytes

    def __post_init__(self) -> None:
        if any(
            type(v) is not int or v < 0
            for v in (self.sequence, self.captured_ns, self.width, self.height)
        ):
            raise ValueError("Frame metadata must contain nonnegative integers.")
        if not 1 <= self.width <= 7680 or not 1 <= self.height <= 4320:
            raise ValueError("Unsupported capture size.")
        if not isinstance(self.bgr, bytes) or len(self.bgr) != self.width * self.height * 3:
            raise ValueError("Frame requires owned, tightly packed BGR8 bytes.")


@dataclass(frozen=True, slots=True)
class Preview:
    """Owned RGB8 diagnostic image, at most 320x240, never stored on disk."""

    captured_ns: int
    width: int
    height: int
    rgb: bytes

    def __post_init__(self) -> None:
        if not 1 <= self.width <= 320 or not 1 <= self.height <= 240:
            raise ValueError("Preview exceeds its memory bound.")
        if not isinstance(self.rgb, bytes) or len(self.rgb) != self.width * self.height * 3:
            raise ValueError("Invalid RGB preview buffer.")


@dataclass(frozen=True, slots=True)
class Packet:
    """Ordered interaction result; capture sequence may skip, packet sequence may not."""

    generation: int
    sequence: int
    frame_id: int
    captured_ns: int
    completed_ns: int
    inference_ns: int
    dropped_frames: int
    pose: Pose
    interaction: Interaction
    pair: PairView | None = None


class CameraPort(Protocol):
    def read(self) -> Frame: ...
    def close(self) -> None: ...


class TrackerPort(Protocol):
    def detect(self, frame: Frame) -> tuple[Hand, ...]: ...
    def close(self) -> None: ...


class ClassifierPort(Protocol):
    def classify(self, hand: Hand, width: int, height: int) -> Candidate: ...


class FilterPort(Protocol):
    def update(self, point: Point, timestamp_ns: int) -> Point: ...
    def reset(self) -> None: ...


class VisionPipeline:
    """Single-owner mapping/classification/filter/FSM pipeline with replaceable strategies."""

    def __init__(
        self,
        settings: VisionSettings,
        mirror: bool,
        classifier: ClassifierPort | None = None,
        smoothing: FilterPort | None = None,
        *,
        pointer_only: bool = False,
        two_hand_navigation: bool = False,
    ) -> None:
        self.machine = GestureMachine(settings, pointer_only=pointer_only)
        self._pointer_only = pointer_only
        self._settings = settings
        self._selector = HandSelector(settings, fast_motion=pointer_only)
        self._mapper = CoordinateMapper(settings, mirror)
        self._classifier = classifier or (
            ThumbIndexClassifier(settings) if pointer_only else GeometryClassifier(settings)
        )
        self._filter = smoothing or OneEuroFilter(settings)
        self._pair = (
            PairGestures(settings, mirror) if pointer_only and two_hand_navigation else None
        )
        self._previous: tuple[int, int, int, int] | None = None
        self._recovery_started: int | None = None
        self.active_hand: Hand | None = None
        self.pair_view: PairView | None = None

    def _select_hand(self, frame: Frame, hands: tuple[Hand, ...]) -> tuple[Hand | None, bool]:
        stamp = frame.captured_ns
        started = self._recovery_started
        if started is not None:
            if stamp - started > self._settings.hand_recovery_ms * 1_000_000:
                return None, False
            if not hands:
                return None, True
            selected = self._selector.select(hands, frame.width, frame.height, recovering=True)
            return selected, selected is not None

        can_start_recovery = (
            self._pointer_only
            and self.machine.state
            in (State.HOVER, State.OUTSIDE, State.TRANSITION, State.PINCH_PENDING)
            and self._selector.can_recover
        )
        if can_start_recovery and not hands:
            self._recovery_started = stamp
            return None, True
        selected = self._selector.select(
            hands, frame.width, frame.height, retain_on_jump=can_start_recovery
        )
        if selected is None and can_start_recovery and self._selector.can_recover:
            self._recovery_started = stamp
            return None, True
        return selected, False

    def process(self, frame: Frame, hands: tuple[Hand, ...]) -> tuple[Pose, Interaction]:
        """Reject gaps/resize/identity changes before they can contribute ink points."""
        previous = self._previous
        had_pair = self.pair_view is not None
        self.pair_view = None
        self._previous = (frame.sequence, frame.captured_ns, frame.width, frame.height)
        if previous and (
            frame.sequence <= previous[0]
            or not 0 < frame.captured_ns - previous[1] <= self._settings.stale_ms * 1_000_000
            or (frame.width, frame.height) != previous[2:]
        ):
            if self._pair is not None:
                self._pair.reset()
            self._selector.reset()
            self._filter.reset()
            self._recovery_started = None
            self.active_hand = None
            return Pose.UNKNOWN, self.machine.invalidate()
        if self._pair is not None:
            self.pair_view = self._pair.step(hands, frame.width, frame.height, frame.captured_ns)
            if self.pair_view is not None or had_pair:
                self._selector.reset()
                self._filter.reset()
                self._recovery_started = None
                self.active_hand = None
                return Pose.UNKNOWN, self.machine.invalidate()
        selected, recovering = self._select_hand(frame, hands)
        self.active_hand = selected
        if selected is None:
            pose, ratio, point = Pose.UNKNOWN, 1.0, None
        else:
            candidate = self._classifier.classify(selected, frame.width, frame.height)
            pose, ratio = candidate.pose, candidate.pinch_ratio
            point = self._mapper.normalize(Point(selected.landmarks[8].x, selected.landmarks[8].y))
        stamp = frame.captured_ns
        if self._pointer_only:
            interaction = self.machine.step(
                pose, ratio, point, stamp, tracked=selected is not None, recovering=recovering
            )
            if interaction.state == State.HOVER and pose in (Pose.INDEX, Pose.PINCH):
                pose = Pose.INDEX
                if interaction.point is not None:
                    interaction = replace(
                        interaction, point=self._filter.update(interaction.point, stamp)
                    )
        else:
            if self.machine.state in (State.PINCH_PENDING, State.PALM_PENDING):
                # The confirmed first point must not inherit hover/pending filter history.
                self._filter.reset()
            if point is not None and pose != Pose.UNKNOWN:
                point = self._filter.update(point, stamp)
            interaction = self.machine.step(pose, ratio, point, stamp)
        if interaction.action == Action.END or interaction.state in (
            State.LOST,
            State.OUTSIDE,
            State.RECOVERING,
            State.REARMING,
            State.TRANSITION,
        ):
            self._filter.reset()
        if self._recovery_started is not None and interaction.state != State.RECOVERING:
            self._recovery_started = None
            if interaction.state != State.HOVER:
                self._selector.reset()
        return pose, interaction


class WorkerPort(Protocol):
    """Every UI-facing method is nonblocking; a worker owns native IO and inference."""

    def start(self) -> None: ...
    def request_stop(self) -> None: ...
    def is_alive(self) -> bool: ...
    def terminate(self) -> None: ...
    def close(self) -> None: ...
    def drain(self) -> tuple[Packet, ...]: ...
    def preview(self) -> Preview | None: ...
    def fault(self) -> str | None: ...


class SessionState(StrEnum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    RETRY = "retry"
    ERROR = "error"


class VisionSession:
    """GUI-side generation, watchdog and bounded recovery/termination controller."""

    def __init__(
        self,
        factory: Callable[[int], WorkerPort],
        clock: Callable[[], int],
        settings: VisionSettings,
    ) -> None:
        self._factory, self._clock, self._settings = factory, clock, settings
        self.state = SessionState.STOPPED
        self.message = "Camera stopped."
        self.generation = 0
        self._worker: WorkerPort | None = None
        self._last: Packet | None = None
        self._started = 0
        self._stopping = 0
        self._retry_at = 0
        self._retries = 0
        self._retry = False
        self._failed = False
        self._terminated = False
        self._pending_end: Interaction | None = None
        self._sequence = 0
        self._capture_time = -1
        self._frame_id = -1
        self._completion_time = -1

    def start(self) -> None:
        """Explicit start resets the bounded retry budget."""
        if self._worker is not None:
            return
        self._retries = 0
        self._launch()

    def _launch(self) -> None:
        self.generation += 1
        self._last, self._sequence, self._capture_time = None, 0, -1
        self._frame_id, self._completion_time = -1, -1
        self._failed, self._retry, self._terminated = False, False, False
        self._started = self._clock()
        try:
            worker = self._factory(self.generation)
            worker.start()
        except (OSError, RuntimeError, ValueError) as error:
            self.state = SessionState.ERROR
            self.message = f"Cannot start vision worker ({type(error).__name__}). Retry Start."
            return
        self._worker = worker
        self.state, self.message = (
            SessionState.STARTING,
            "Starting camera and verified local model...",
        )

    def stop(self, reason: str = "Camera stopped.") -> None:
        """Retire input immediately, then request asynchronous resource cleanup."""
        self._retry = False
        self._failed = False
        self.message = reason
        self._end()
        if self._worker is None:
            self.state = SessionState.STOPPED
        elif self.state != SessionState.STOPPING:
            self._worker.request_stop()
            self._stopping = self._clock()
            self.state = SessionState.STOPPING

    def _end(self) -> None:
        if self._last and self._last.interaction.action in (Action.BEGIN, Action.UPDATE):
            old = self._last.interaction
            self._pending_end = Interaction(Action.END, State.LOST, old.interaction_id, old.point)
        self._last = None

    def _fail(self, reason: str, retry: bool = True) -> None:
        self.stop(reason)
        self._failed = True
        self._retry = retry and self._retries < 3

    def take_end(self) -> Interaction | None:
        """Drain one local safety boundary before applying any replacement session."""
        result, self._pending_end = self._pending_end, None
        return result

    def poll(self) -> tuple[Packet, ...]:
        """Bounded work on each GUI tick; never wait for a process/IPC lock."""
        now, worker = self._clock(), self._worker
        if self.state == SessionState.RETRY and now >= self._retry_at:
            self._launch()
            return ()
        if worker is None:
            return ()
        if self.state == SessionState.STOPPING:
            if worker.is_alive():
                if now - self._stopping >= 2_000_000_000 and not self._terminated:
                    worker.terminate()
                    self._terminated = True
                return ()
            worker.close()
            self._worker = None
            if self._retry:
                self._retry_at = now + (500_000_000, 1_000_000_000, 2_000_000_000)[self._retries]
                self._retries += 1
                self.state = SessionState.RETRY
            else:
                self.state = SessionState.ERROR if self._failed else SessionState.STOPPED
            return ()
        fault = worker.fault()
        if fault:
            self._fail(fault, retry=not fault.startswith("Model"))
            return ()
        if not worker.is_alive():
            self._fail("Vision worker exited unexpectedly. Check camera and retry.")
            return ()
        packets = worker.drain()
        # A packet may have been published since the tick began.
        now = self._clock()
        for packet in packets:
            if (
                packet.generation != self.generation
                or packet.sequence != self._sequence + 1
                or packet.frame_id <= self._frame_id
                or packet.completed_ns <= self._completion_time
                or not self._capture_time < packet.captured_ns <= packet.completed_ns <= now
                or not 0 <= packet.inference_ns <= packet.completed_ns - packet.captured_ns
                or now - packet.captured_ns > self._settings.stale_ms * 1_000_000
            ):
                self._fail("Stale, out-of-order or retired vision data. Restarting safely.")
                return ()
            self._sequence, self._capture_time = packet.sequence, packet.captured_ns
            self._frame_id, self._completion_time = packet.frame_id, packet.completed_ns
        # Read the latch again: an overflow while draining invalidates the whole batch.
        if worker.fault():
            self._fail("Vision channel fault. Restarting safely.")
            return ()
        if packets:
            self._last = packets[-1]
            self.state, self.message = (
                SessionState.RUNNING,
                "Tracking; neutral hand required to arm.",
            )
        elif self._last and now - self._last.captured_ns > self._settings.stale_ms * 1_000_000:
            self._fail("Tracking stalled. Interaction ended; restarting safely.")
        elif self.state == SessionState.STARTING and now - self._started >= 10_000_000_000:
            self._fail("Camera/model startup timed out. Check device permissions.")
        return packets

    def preview(self) -> Preview | None:
        """Return only a current session's fresh preview."""
        if self._worker is None or self.state != SessionState.RUNNING:
            return None
        result = self._worker.preview()
        if (
            result
            and 0 <= self._clock() - result.captured_ns <= self._settings.stale_ms * 1_000_000
        ):
            return result
        return None

    def emergency_close(self) -> None:
        """After the event loop exits, terminate an owned worker and release its handles."""
        self.stop()
        if self._worker is not None:
            self._worker.terminate()
            self._worker.close()
            self._worker = None
        self.state = SessionState.STOPPED


class TimingWindow:
    """Bounded stage measurements; lifetime counts do not retain raw image data."""

    def __init__(self, capacity: int = 600) -> None:
        if not 1 <= capacity <= 10000:
            raise ValueError("Invalid timing window capacity.")
        self._samples: deque[tuple[int, float]] = deque(maxlen=capacity)
        self.total = 0

    def add(self, timestamp_ns: int, milliseconds: float) -> None:
        """Record one stage sample in monotonic order."""
        from math import isfinite

        if (
            not isfinite(milliseconds)
            or milliseconds < 0
            or (self._samples and timestamp_ns <= self._samples[-1][0])
        ):
            raise ValueError("Invalid timing sample.")
        self._samples.append((timestamp_ns, milliseconds))
        self.total += 1

    def snapshot(self) -> dict[str, float]:
        """Nearest-rank percentiles and event throughput over the retained window."""
        from math import ceil

        if not self._samples:
            return {"count": 0.0, "fps": 0.0, "p50_ms": 0.0, "p95_ms": 0.0}
        values = sorted(value for _, value in self._samples)
        elapsed = (self._samples[-1][0] - self._samples[0][0]) / 1e9
        return {
            "count": float(len(values)),
            "fps": (len(values) - 1) / elapsed if elapsed else 0.0,
            "p50_ms": values[ceil(len(values) * 0.5) - 1],
            "p95_ms": values[ceil(len(values) * 0.95) - 1],
        }
