"""GUI-owner arbitration for validated camera intent packets and drawing epochs."""

from dataclasses import dataclass
from enum import StrEnum

from airboard.application.drawing import DrawingSession
from airboard.application.vision import Packet
from airboard.domain.canvas import DrawingLimitError, InkStyle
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
    CLEAR = "clear"
    CONFIRM = "confirm"
    CANCEL = "cancel"


@dataclass(frozen=True, slots=True)
class Brush:
    """The selected ink and eraser dimensions captured at the start of an action."""

    ink: InkStyle
    eraser_radius: float
    erase: bool = False


@dataclass(frozen=True, slots=True)
class _Draft:
    interaction: int
    epoch: int
    erase: bool


@dataclass(slots=True)
class _Candidate:
    target: BoardTarget
    pose: Pose
    since: int
    count: int = 1


class GestureInput:
    """Map one worker transaction to one document epoch or discrete control action.

    The vision session validates freshness/order. This consumer additionally owns
    local target dwell and the cutover from mouse, dialogs, and layout changes.
    """

    def __init__(self, drawing: DrawingSession, settings: VisionSettings) -> None:
        self._drawing, self._settings = drawing, settings
        self._draft: _Draft | None = None
        self._candidate: _Candidate | None = None
        self._floor = self._last = -1
        self._generation: int | None = None
        self._last_activation = -(10**13)
        self._neutral_since = self._neutral_count = 0
        self.armed = False

    @property
    def active(self) -> bool:
        """An active pinch or palm owns a pending document transaction."""
        return self._draft is not None

    @property
    def erasing(self) -> bool:
        """Distinguish active erasing from pen drawing in the renderer."""
        return self._draft is not None and self._draft.erase

    def can_display(self, packet: Packet) -> bool:
        """Only the current, accepted generation may display a hand cursor."""
        return (
            packet.generation == self._generation
            and packet.captured_ns == self._last
            and packet.captured_ns > self._floor
        )

    def _invalidate(self, at_ns: int) -> _Draft | None:
        self._floor = max(self._floor, at_ns)
        self._candidate = None
        self.armed = False
        self._neutral_count = 0
        draft, self._draft = self._draft, None
        return draft

    def interrupt(self, at_ns: int) -> None:
        """Commit accepted samples once and require fresh neutral observations."""
        draft = self._invalidate(at_ns)
        if draft is not None:
            self._drawing.finish(draft.epoch)

    def restart(self, at_ns: int) -> None:
        """Retire identities across explicitly replaced camera sessions."""
        self._generation = None
        self.interrupt(at_ns)

    def cancel(self, at_ns: int) -> bool:
        """Escape discards only the gesture-owned draft, then clears the gate."""
        draft = self._invalidate(at_ns)
        return draft is not None and self._drawing.cancel(draft.epoch)

    def _observe_neutral(self, packet: Packet, target: BoardTarget | None) -> None:
        event = packet.interaction
        if (
            target is None
            or event.action != Action.NONE
            or packet.pose not in (Pose.INDEX, Pose.TWO)
            or event.state
            not in (State.HOVER, State.ACQUIRING, State.REARMING, State.PAUSED, State.LOST)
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
        """Apply a validated intent to ink or return one allowlisted UI activation."""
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
        if target == BoardTarget.CANVAS and point is None:
            target = None

        draft = self._draft
        if draft is not None:
            if (
                target != BoardTarget.CANVAS
                or event.interaction_id != draft.interaction
                or event.action != Action.UPDATE
                or event.state not in (State.DRAWING, State.ERASING)
                or point is None
            ):
                self.interrupt(stamp)
            else:
                try:
                    if not self._drawing.update(draft.epoch, point):
                        self.interrupt(stamp)
                except DrawingLimitError:
                    self._invalidate(stamp)
                    raise
            return None
        if not self.armed:
            self._observe_neutral(packet, target)
            return None
        if (
            target is None
            or event.state in (State.LOST, State.PAUSED, State.REARMING)
            or event.action in (Action.END, Action.UPDATE, Action.ACTIVATE)
        ):
            self.interrupt(stamp)
            return None
        if event.state == State.TRANSITION:
            if self._candidate is not None:
                if self._candidate.target != target:
                    self.interrupt(stamp)
                else:
                    self._candidate.count = 0
            return None
        if event.state in (State.PINCH_PENDING, State.PALM_PENDING):
            if self._candidate is None:
                self._candidate = _Candidate(target, packet.pose, stamp)
            elif self._candidate.target != target:
                self.interrupt(stamp)
            elif self._candidate.count == 0:
                self._candidate = _Candidate(target, packet.pose, stamp)
            elif self._candidate.pose != packet.pose:
                self.interrupt(stamp)
            else:
                self._candidate.count += 1
            return None
        candidate, self._candidate = self._candidate, None
        if event.action != Action.BEGIN:
            return None
        duration = self._settings.palm_ms if packet.pose == Pose.PALM else self._settings.pinch_ms
        if (
            candidate is None
            or candidate.target != target
            or candidate.pose != packet.pose
            or candidate.count + 1 < self._settings.entry_samples
            or stamp - candidate.since < duration * 1_000_000
        ):
            self.interrupt(stamp)
            return None
        if target != BoardTarget.CANVAS:
            self.interrupt(stamp)
            if (
                packet.pose != Pose.PINCH
                or event.state != State.DRAWING
                or stamp - self._last_activation < self._settings.cooldown_ms * 1_000_000
            ):
                return None
            self._last_activation = stamp
            return target
        if point is None or event.state not in (State.DRAWING, State.ERASING):
            self.interrupt(stamp)
            return None
        erase = brush.erase or event.state == State.ERASING
        try:
            epoch = (
                self._drawing.begin_eraser(point, brush.eraser_radius)
                if erase
                else self._drawing.begin_pen(point, brush.ink)
            )
        except DrawingLimitError:
            self._invalidate(stamp)
            raise
        self._draft = _Draft(event.interaction_id, epoch, erase)
        return None
