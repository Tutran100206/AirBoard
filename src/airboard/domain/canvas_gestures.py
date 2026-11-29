"""Temporal interpretation of completed canvas pinches."""

from enum import StrEnum


class CanvasMode(StrEnum):
    """A hand's selected editing mode while it remains on the canvas."""

    HOVER = "hover"
    DRAW = "draw"
    ERASE = "erase"


class _Sequence(StrEnum):
    IDLE = "idle"
    FIRST = "first"
    WAITING = "waiting"
    SECOND = "second"


class CanvasGestures:
    """Resolve single and double pinches without starting an edit during either."""

    def __init__(self, double_ns: int) -> None:
        self._double_ns = double_ns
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
            self.mode = CanvasMode.HOVER if self.mode == CanvasMode.ERASE else CanvasMode.ERASE
            self._sequence = _Sequence.IDLE
        elif self._sequence == _Sequence.WAITING and now_ns >= self._deadline_ns:
            self._single()
            self._sequence = _Sequence.IDLE

    def _single(self) -> None:
        if self.mode != CanvasMode.ERASE:
            self.mode = CanvasMode.HOVER if self.mode == CanvasMode.DRAW else CanvasMode.DRAW
