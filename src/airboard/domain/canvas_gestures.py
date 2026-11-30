"""Temporal interpretation of completed canvas pinches."""

from dataclasses import dataclass
from enum import StrEnum


class CanvasMode(StrEnum):
    """A hand's selected editing mode while it remains on the canvas."""

    HOVER = "hover"
    DRAW = "draw"
    ERASE = "erase"


@dataclass(frozen=True, slots=True)
class GestureBindings:
    """Distinct canvas modes for completed pinch sequences."""

    single: CanvasMode = CanvasMode.DRAW
    double: CanvasMode = CanvasMode.ERASE
    two_hand_navigation: bool = False

    def __post_init__(self) -> None:
        edit_modes = (CanvasMode.DRAW, CanvasMode.ERASE)
        if (
            not isinstance(self.single, CanvasMode)
            or not isinstance(self.double, CanvasMode)
            or self.single not in edit_modes
            or self.double not in edit_modes
            or self.single == self.double
            or type(self.two_hand_navigation) is not bool
        ):
            raise ValueError("Pinch modes must be distinct editing actions; navigation is boolean.")


DEFAULT_GESTURE_BINDINGS = GestureBindings()


class _Sequence(StrEnum):
    IDLE = "idle"
    FIRST = "first"
    WAITING = "waiting"
    SECOND = "second"


class CanvasGestures:
    """Resolve single and double pinches without starting an edit during either."""

    def __init__(
        self, double_ns: int, bindings: GestureBindings = DEFAULT_GESTURE_BINDINGS
    ) -> None:
        self._double_ns = double_ns
        self._bindings = bindings
        self.reset()

    def reset(self) -> None:
        """Retire any mode and incomplete pinch sequence."""
        self.mode = CanvasMode.HOVER
        self._sequence = _Sequence.IDLE
        self._deadline_ns = 0

    @property
    def pending(self) -> bool:
        """An unfinished pinch sequence suppresses edits."""
        return self._sequence != _Sequence.IDLE

    def press(self, started_ns: int) -> None:
        """Count a debounced pinch from its first definitive observation."""
        if self._sequence == _Sequence.WAITING and started_ns <= self._deadline_ns:
            self._sequence = _Sequence.SECOND
            return
        if self._sequence == _Sequence.WAITING:
            self._single()
        self._sequence = _Sequence.FIRST

    def open_hand(self, now_ns: int) -> None:
        """Resolve a sequence on a confirmed release or a fresh neutral observation."""
        if self._sequence == _Sequence.FIRST:
            self._sequence = _Sequence.WAITING
            self._deadline_ns = now_ns + self._double_ns
        elif self._sequence == _Sequence.SECOND:
            self._toggle(self._bindings.double)
            self._sequence = _Sequence.IDLE
        elif self._sequence == _Sequence.WAITING and now_ns >= self._deadline_ns:
            self._single()
            self._sequence = _Sequence.IDLE

    def _single(self) -> None:
        if self.mode != self._bindings.double:
            self._toggle(self._bindings.single)

    def _toggle(self, mode: CanvasMode) -> None:
        self.mode = CanvasMode.HOVER if self.mode == mode else mode
