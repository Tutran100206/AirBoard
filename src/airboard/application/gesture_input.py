"""GUI-owner arbitration for validated camera intent packets and drawing epochs."""

from dataclasses import dataclass
from enum import StrEnum

from airboard.application.drawing import DrawingSession
from airboard.application.vision import Packet
from airboard.domain.canvas import DrawingLimitError, InkStyle
from airboard.domain.canvas_gestures import (
    DEFAULT_GESTURE_BINDINGS,
    CanvasGestures,
    CanvasMode,
    GestureBindings,
)
from airboard.domain.geometry import Point
from airboard.domain.gesture_state import Action, State
from airboard.domain.vision import Pose, VisionSettings

PAPER_END = 0.82
CONTROLS_START = 0.86


class BoardTarget(StrEnum):
    """Only explicit, board-owned controls may receive a gesture activation."""

    CANVAS = "canvas"
    PEN = "pen"
    ERASER = "eraser"
    GRAPHITE = "graphite"
    BLUE = "blue"
    TEAL = "teal"
    BERRY = "berry"
    UNDO = "undo"
    REDO = "redo"


@dataclass(frozen=True, slots=True)
class Brush:
    """Ink and eraser properties captured at the start of a hand edit."""

    ink: InkStyle
    eraser_radius: float


@dataclass(slots=True)
class _Candidate:
    target: BoardTarget
    since: int
    count: int = 1


class GestureInput:
    """Route validated hand samples to canvas modes or one-shot controls.

    The vision session validates freshness/order. This consumer additionally owns
    local target dwell and the cutover from mouse, dialogs, and layout changes.
    """

    def __init__(
        self,
        drawing: DrawingSession,
        settings: VisionSettings,
        bindings: GestureBindings = DEFAULT_GESTURE_BINDINGS,
    ) -> None:
        self._drawing, self._settings = drawing, settings
        self._canvas = CanvasGestures(settings.double_pinch_ms * 1_000_000, bindings)
        self._epoch: int | None = None
        self._pinch_id: int | None = None
        self._candidate: _Candidate | None = None
        self._off_canvas = False
        self._recovery_started: int | None = None
        self._floor = self._last = -1
        self._generation: int | None = None
        self._last_activation = -(10**13)
        self._neutral_since = self._neutral_count = 0
        self.armed = False

    @property
    def active(self) -> bool:
        """A pointing hand owns a pending document transaction."""
        return self._epoch is not None

    @property
    def erasing(self) -> bool:
        """The hand-selected mode is the eraser."""
        return self._canvas.mode == CanvasMode.ERASE

    @property
    def choosing_mode(self) -> bool:
        """A pinch sequence is awaiting release or another pinch."""
        return self._canvas.pending

    @property
    def waiting_for_release(self) -> bool:
        """A validated pinch needs a fresh open hand in the same canvas region."""
        return self._pinch_id is not None

    @property
    def outside_canvas(self) -> bool:
        """The selected mode is waiting for the open pointer to return to the page."""
        return self._off_canvas

    @property
    def recovering(self) -> bool:
        """A selected pen mode is waiting for the worker's neutral rearm."""
        return self._recovery_started is not None

    def can_display(self, packet: Packet) -> bool:
        """Only the current, accepted generation may display a hand cursor."""
        return (
            packet.generation == self._generation
            and packet.captured_ns == self._last
            and packet.captured_ns > self._floor
        )

    def _invalidate(self, at_ns: int) -> int | None:
        self._floor = max(self._floor, at_ns)
        self._candidate = None
        self._pinch_id = None
        self._canvas.reset()
        self._off_canvas = False
        self._recovery_started = None
        self.armed = False
        self._neutral_count = 0
        epoch, self._epoch = self._epoch, None
        return epoch

    def _finish_epoch(self) -> None:
        epoch, self._epoch = self._epoch, None
        if epoch is not None:
            self._drawing.finish(epoch)

    def interrupt(self, at_ns: int) -> None:
        """Commit accepted samples once and require fresh neutral observations."""
        epoch = self._invalidate(at_ns)
        if epoch is not None:
            self._drawing.finish(epoch)

    def restart(self, at_ns: int) -> None:
        """Retire identities across explicitly replaced camera sessions."""
        self._generation = None
        self.interrupt(at_ns)

    def set_bindings(self, bindings: GestureBindings, at_ns: int) -> None:
        """Commit accepted ink and retire pending pinches across a mapping change."""
        self.interrupt(at_ns)
        self._canvas = CanvasGestures(self._settings.double_pinch_ms * 1_000_000, bindings)

    def cancel(self, at_ns: int) -> bool:
        """Escape discards only the gesture-owned draft, then clears the gate."""
        epoch = self._invalidate(at_ns)
        return epoch is not None and self._drawing.cancel(epoch)

    def _observe_neutral(self, packet: Packet, target: BoardTarget | None) -> None:
        event = packet.interaction
        if (
            target is None
            or event.action != Action.NONE
            or packet.pose not in (Pose.INDEX, Pose.TWO)
            or event.state not in (State.HOVER, State.ACQUIRING, State.REARMING, State.RELEASING)
        ):
            self._neutral_count = 0
            return
        if not self._neutral_count:
            self._neutral_since = packet.captured_ns
        self._neutral_count += 1
        self.armed = (
            event.state == State.HOVER
            and self._neutral_count >= self._settings.entry_samples
            and packet.captured_ns - self._neutral_since >= self._settings.neutral_ms * 1_000_000
        )

    def consume(
        self, packet: Packet, target: BoardTarget | None, point: Point | None, brush: Brush
    ) -> BoardTarget | None:
        """Apply a tracked board observation or return one allowlisted UI activation."""
        stamp, event = packet.captured_ns, packet.interaction
        if stamp <= max(self._floor, self._last):
            return None
        if self._generation is not None and packet.generation < self._generation:
            return None
        if self._generation != packet.generation:
            self.interrupt(stamp - 1)
            self._generation = packet.generation
        if self._last >= 0 and stamp - self._last > self._settings.stale_ms * 1_000_000:
            self.interrupt(stamp - 1)
        self._last = stamp
        started = self._recovery_started
        if (
            event.state in (State.LOST, State.PAUSED, State.DISABLED)
            or packet.pose == Pose.FIST
            or (
                started is not None
                and stamp - started > self._settings.hand_recovery_ms * 1_000_000
            )
        ):
            self.interrupt(stamp)
            return None
        try:
            if event.state == State.RECOVERING:
                if self._canvas.mode != CanvasMode.DRAW or self._canvas.pending:
                    self.interrupt(stamp)
                elif started is None:
                    self._finish_epoch()
                    self._recovery_started = stamp
                    self._candidate = None
                    self._off_canvas = False
                    self.armed = False
                    self._neutral_count = 0
                return None
            if started is not None:
                if (
                    target != BoardTarget.CANVAS
                    or point is None
                    or packet.pose != Pose.INDEX
                    or event.state != State.HOVER
                    or event.action != Action.NONE
                ):
                    self.interrupt(stamp)
                    return None
                self._recovery_started = None
                self.armed = True
            if self._canvas.mode != CanvasMode.HOVER and not self._canvas.pending:
                if event.state == State.OUTSIDE or (
                    target != BoardTarget.CANVAS and event.point is not None
                ):
                    self._candidate = None
                    self._finish_epoch()
                    self._off_canvas = True
                    return None
                if self._off_canvas:
                    if (
                        target != BoardTarget.CANVAS
                        or point is None
                        or packet.pose != Pose.INDEX
                        or event.state != State.HOVER
                        or event.action != Action.NONE
                    ):
                        return None
                    self._off_canvas = False
            if (
                target is None
                or (target == BoardTarget.CANVAS and point is None)
                or event.state == State.OUTSIDE
                or (target != BoardTarget.CANVAS and self._canvas.pending)
            ):
                self.interrupt(stamp)
                return None
            if not self.armed:
                self._observe_neutral(packet, target)
                return None
            return self._consume_armed(packet, target, point, brush)
        except DrawingLimitError:
            self._invalidate(stamp)
            raise

    def _consume_armed(
        self, packet: Packet, target: BoardTarget, point: Point | None, brush: Brush
    ) -> BoardTarget | None:
        stamp, event = packet.captured_ns, packet.interaction
        pointing = (
            event.state == State.HOVER
            and event.action == Action.NONE
            and packet.pose in (Pose.INDEX, Pose.TWO)
        )
        if self._pinch_id is not None:
            if self._pinch_id != event.interaction_id:
                self.interrupt(stamp)
                return None
            if event.state == State.RELEASING or (
                event.state == State.DRAWING
                and event.action == Action.UPDATE
                and packet.pose == Pose.PINCH
            ):
                return None
            if not pointing:
                self.interrupt(stamp)
                return None
            self._pinch_id = None
        if event.state == State.TRANSITION:
            if self._candidate is not None:
                if self._candidate.target != target:
                    self.interrupt(stamp)
                else:
                    self._candidate.count = 0
            return None
        if event.state == State.PINCH_PENDING and packet.pose == Pose.PINCH:
            self._observe_pinch(target, stamp)
            return None
        candidate, self._candidate = self._candidate, None
        if pointing:
            if target == BoardTarget.CANVAS:
                self._canvas.open_hand(stamp)
                if packet.pose == Pose.INDEX and point is not None:
                    self._follow_index(point, brush, stamp)
                else:
                    self._finish_epoch()
            return None
        if (
            event.action != Action.BEGIN
            or event.state != State.DRAWING
            or packet.pose != Pose.PINCH
            or candidate is None
            or candidate.target != target
            or candidate.count + 1 < self._settings.entry_samples
            or stamp - candidate.since < self._settings.pinch_ms * 1_000_000
        ):
            self.interrupt(stamp)
            return None
        if target == BoardTarget.CANVAS:
            self._finish_epoch()
            self._canvas.press(candidate.since)
            self._pinch_id = event.interaction_id
            return None
        self.interrupt(stamp)
        if stamp - self._last_activation < self._settings.cooldown_ms * 1_000_000:
            return None
        self._last_activation = stamp
        return target

    def _observe_pinch(self, target: BoardTarget, stamp: int) -> None:
        candidate = self._candidate
        if candidate is not None and candidate.target != target:
            self.interrupt(stamp)
        elif candidate is None or candidate.count == 0:
            self._candidate = _Candidate(target, stamp)
        else:
            candidate.count += 1

    def _follow_index(self, point: Point, brush: Brush, stamp: int) -> None:
        mode = self._canvas.mode
        if self._canvas.pending or mode == CanvasMode.HOVER:
            return
        if self._epoch is None:
            self._epoch = (
                self._drawing.begin_eraser(point, brush.eraser_radius)
                if mode == CanvasMode.ERASE
                else self._drawing.begin_pen(point, brush.ink, round_joins=True)
            )
        elif not self._drawing.update(self._epoch, point):
            self.interrupt(stamp)
