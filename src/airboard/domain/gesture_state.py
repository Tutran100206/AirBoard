"""Explicit temporal gesture FSM with immediate safety exits and neutral rearm."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from airboard.domain.vision import Point, Pose, VisionSettings


class State(StrEnum):
    DISABLED = "disabled"
    ACQUIRING = "acquiring"
    HOVER = "hover"
    TRANSITION = "transition"
    PINCH_PENDING = "pinch_pending"
    PALM_PENDING = "palm_pending"
    DRAWING = "drawing"
    ERASING = "erasing"
    UI_LATCHED = "ui_latched"
    RELEASING = "releasing"
    REARMING = "rearming"
    PAUSED = "paused"
    LOST = "lost"
    RECOVERING = "recovering"
    OUTSIDE = "outside"


class Action(StrEnum):
    NONE = "none"
    BEGIN = "begin"
    UPDATE = "update"
    END = "end"
    ACTIVATE = "activate"


class Target(StrEnum):
    CANVAS = "canvas"
    ERASER = "eraser"
    CONTROL = "control"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class Interaction:
    """One ordered state/action observation; END refers to the previous valid point."""

    action: Action
    state: State
    interaction_id: int
    point: Point | None


class GestureMachine:
    """No mutation intent before both temporal and observation-count gates pass."""

    def __init__(self, settings: VisionSettings, *, pointer_only: bool = False) -> None:
        self._settings = settings
        self._pointer_only = pointer_only
        self.state = State.ACQUIRING
        self._id = 0
        self._active = False
        self._point: Point | None = None
        self._target = Target.CANVAS
        self._activation_pose = Pose.UNKNOWN
        self._candidate = Pose.UNKNOWN
        self._since = 0
        self._count = 0
        self._transition_since: int | None = None
        self._last_time: int | None = None
        self._last_activation = -(10**12)
        self._explicit_pause = False

    def _emit(self, action: Action = Action.NONE) -> Interaction:
        return Interaction(action, self.state, self._id, self._point)

    def invalidate(self, state: State = State.LOST) -> Interaction:
        """End an active interaction exactly once and invalidate all candidate history."""
        action = Action.END if self._active else Action.NONE
        self._active = False
        self.state = state
        self._candidate, self._count = Pose.UNKNOWN, 0
        self._transition_since = None
        result = self._emit(action)
        self._point = None
        return result

    def pause(self) -> Interaction:
        """External pause cannot be overridden by a hand pose."""
        self._explicit_pause = True
        return self.invalidate(State.PAUSED)

    def resume(self) -> None:
        """Explicit resume still requires a fresh stable neutral hand."""
        self._explicit_pause = False
        self._last_time = None
        self.invalidate(State.ACQUIRING)

    def disable(self) -> Interaction:
        """Stop the source and end any active interaction."""
        return self.invalidate(State.DISABLED)

    def _stable(self, pose: Pose, now: int, duration_ms: int) -> bool:
        if pose != self._candidate:
            self._candidate, self._since, self._count = pose, now, 0
        self._count += 1
        return (
            self._count >= self._settings.entry_samples
            and now - self._since >= duration_ms * 1_000_000
        )

    def _observe_release(self, pose: Pose, ratio: float, point: Point, now: int) -> Interaction:
        since = self._transition_since
        release_limit = self._settings.transition_ms + max(
            self._settings.neutral_ms, self._settings.pinch_release_ms
        )
        if since is None or now - since > release_limit * 1_000_000:
            return self.invalidate(State.REARMING)
        if pose not in (Pose.UNKNOWN, Pose.PINCH, Pose.INDEX, Pose.TWO):
            return self.invalidate(State.REARMING)
        self._point = point
        if pose in (Pose.INDEX, Pose.TWO) and ratio >= self._settings.pinch_leave:
            if self._stable(Pose.INDEX, now, self._settings.pinch_release_ms):
                self.state = State.HOVER
                self._transition_since = None
                self._candidate, self._count = Pose.UNKNOWN, 0
        else:
            self._candidate, self._count = Pose.UNKNOWN, 0
        return self._emit()

    def step(
        self,
        pose: Pose,
        ratio: float,
        point: Point | None,
        timestamp_ns: int,
        target: Target = Target.CANVAS,
        *,
        tracked: bool = False,
        recovering: bool = False,
    ) -> Interaction:
        """Consume one fresh observation; incompatible geometry exits immediately."""
        if self.state == State.DISABLED:
            return self._emit()
        if self._explicit_pause:
            return self.invalidate(State.PAUSED)
        previous_time, self._last_time = self._last_time, timestamp_ns
        if (
            previous_time is not None
            and not 0 < timestamp_ns - previous_time <= self._settings.stale_ms * 1_000_000
        ):
            return self.invalidate()
        if point is None:
            if recovering:
                ended = self.invalidate(State.RECOVERING)
                return self._emit(ended.action)
            if self._pointer_only and tracked:
                ended = self.invalidate(State.OUTSIDE)
                return self._emit(ended.action)
            return self.invalidate()
        if target == Target.DISABLED or (self._active and target != self._target):
            return self.invalidate(State.REARMING)
        if self.state == State.RECOVERING:
            if not recovering:
                return self.invalidate()
            if pose == Pose.INDEX and ratio >= self._settings.pinch_leave:
                if self._stable(Pose.INDEX, timestamp_ns, self._settings.neutral_ms):
                    self.state = State.HOVER
                    self._point = point
                    self._candidate, self._count = Pose.UNKNOWN, 0
            else:
                self._candidate, self._count = Pose.UNKNOWN, 0
            return self._emit()
        if self.state == State.OUTSIDE:
            if pose == Pose.INDEX and ratio >= self._settings.pinch_leave:
                self.state = State.HOVER
            else:
                return self._emit()
        if (
            self.state
            in (State.PINCH_PENDING, State.PALM_PENDING, State.TRANSITION, State.RELEASING)
            and target != self._target
        ):
            return self.invalidate(State.REARMING)
        if self.state == State.RELEASING:
            return self._observe_release(pose, ratio, point, timestamp_ns)
        pinch = pose == Pose.PINCH and ratio < self._settings.pinch_leave
        if (
            self._pointer_only
            and pinch
            and ratio > self._settings.pinch_enter
            and self.state in (State.HOVER, State.TRANSITION, State.PINCH_PENDING)
        ):
            # An already open pointer stays open throughout the hysteresis band.
            pose, pinch = Pose.INDEX, False
        ambiguous = pose == Pose.UNKNOWN or (pinch and ratio > self._settings.pinch_enter)
        if self.state in (State.HOVER, State.PINCH_PENDING, State.PALM_PENDING, State.TRANSITION):
            since = self._transition_since
            if (
                since is not None
                and timestamp_ns - since > self._settings.transition_ms * 1_000_000
            ):
                return self.invalidate(State.REARMING)
            if ambiguous:
                self._transition_since = timestamp_ns if since is None else since
                self.state, self._point, self._target = State.TRANSITION, point, target
                self._candidate, self._count = Pose.UNKNOWN, 0
                return self._emit()
            self._transition_since = None
        if self._active:
            compatible = pinch if self._activation_pose == Pose.PINCH else pose == Pose.PALM
            if compatible:
                self._point = point
                return self._emit(Action.UPDATE)
            releasing = self._activation_pose == Pose.PINCH and pose in (
                Pose.UNKNOWN,
                Pose.PINCH,
                Pose.INDEX,
                Pose.TWO,
            )
            ended = self.invalidate(State.RELEASING if releasing else State.REARMING)
            if releasing:
                self._transition_since = timestamp_ns
                if pose in (Pose.INDEX, Pose.TWO) and ratio >= self._settings.pinch_leave:
                    self._stable(Pose.INDEX, timestamp_ns, self._settings.pinch_release_ms)
            if pose == Pose.FIST:
                self._stable(pose, timestamp_ns, self._settings.fist_ms)
            return ended
        if pose == Pose.UNKNOWN:
            return self.invalidate()
        self._point = point
        if self.state == State.UI_LATCHED:
            if pinch:
                return self._emit()
            self.invalidate(State.REARMING)
        if pose == Pose.FIST:
            self.state = State.REARMING
            if self._stable(pose, timestamp_ns, self._settings.fist_ms):
                self.state = State.PAUSED
            return self._emit()
        if self.state in (State.ACQUIRING, State.LOST, State.REARMING, State.PAUSED):
            if pose in (Pose.INDEX, Pose.TWO) and ratio >= self._settings.pinch_leave:
                if self.state == State.LOST:
                    self.state = State.ACQUIRING
                elif self.state == State.PAUSED:
                    self.state = State.REARMING
                if (
                    self._stable(Pose.INDEX, timestamp_ns, self._settings.neutral_ms)
                    and timestamp_ns - self._last_activation
                    >= self._settings.cooldown_ms * 1_000_000
                ):
                    self.state = State.HOVER
                    self._candidate, self._count = Pose.UNKNOWN, 0
            else:
                self._candidate, self._count = Pose.UNKNOWN, 0
            return self._emit()
        if pose in (Pose.INDEX, Pose.TWO):
            if self.state == State.PALM_PENDING or (
                self.state == State.PINCH_PENDING and not self._pointer_only
            ):
                return self.invalidate(State.REARMING)
            self.state = State.HOVER
            self._candidate, self._count = Pose.UNKNOWN, 0
            return self._emit()
        if pinch and ratio <= self._settings.pinch_enter:
            pending, duration = State.PINCH_PENDING, self._settings.pinch_ms
        elif pose == Pose.PALM and target in (Target.CANVAS, Target.ERASER):
            pending, duration = State.PALM_PENDING, self._settings.palm_ms
        else:
            return self.invalidate(State.REARMING)
        if self.state in (State.PINCH_PENDING, State.PALM_PENDING) and self.state != pending:
            return self.invalidate(State.REARMING)
        self.state = pending
        self._target = target
        if not self._stable(pose, timestamp_ns, duration):
            return self._emit()
        self._id += 1
        self._activation_pose, self._target = pose, target
        if target == Target.CONTROL:
            self._last_activation = timestamp_ns
            self.state = State.UI_LATCHED
            return self._emit(Action.ACTIVATE)
        self._active = True
        self.state = (
            State.ERASING if pose == Pose.PALM or target == Target.ERASER else State.DRAWING
        )
        return self._emit(Action.BEGIN)
