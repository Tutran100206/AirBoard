"""Fixed shared-memory channels: no pipe reads, pickle payloads or blocking UI locks."""

from __future__ import annotations

import ctypes
import json
import multiprocessing
from dataclasses import asdict
from enum import IntEnum
from threading import Condition

from airboard.application.vision import Packet, Preview
from airboard.domain.gesture_state import Action, Interaction, State
from airboard.domain.pair_gestures import PairState, PairView
from airboard.domain.vision import Point, Pose


class LatestSlot[T]:
    """Capacity-one thread mailbox with replacement accounting and bounded waits."""

    def __init__(self) -> None:
        self._condition = Condition()
        self._value: T | None = None
        self.dropped = 0

    def put(self, value: T) -> None:
        with self._condition:
            if self._value is not None:
                self.dropped += 1
            self._value = value
            self._condition.notify()

    def take(self, timeout: float = 0.05) -> T | None:
        with self._condition:
            if self._value is None:
                self._condition.wait(timeout)
            value, self._value = self._value, None
            return value


class Fault(IntEnum):
    NONE = 0
    CAMERA = 1
    MODEL = 2
    TRACKING = 3
    OVERFLOW = 4
    INTERNAL = 5


def decode_packet(data: bytes) -> Packet:
    """Decode only a bounded, internally generated JSON message, never executable objects."""
    raw = json.loads(data)
    if not isinstance(raw, dict):
        raise ValueError("Vision packet must be an object.")
    event = raw.pop("interaction")
    if not isinstance(event, dict) or set(event) != {"action", "state", "interaction_id", "point"}:
        raise ValueError("Invalid interaction envelope.")
    if type(event["interaction_id"]) is not int or event["interaction_id"] < 0:
        raise ValueError("Invalid interaction ID.")
    point = event["point"]
    interaction = Interaction(
        Action(event["action"]),
        State(event["state"]),
        event["interaction_id"],
        Point(**point) if point is not None else None,
    )
    pose = Pose(raw.pop("pose"))
    pair = raw.pop("pair", None)
    pair_view = None
    if pair is not None:
        if not isinstance(pair, dict) or set(pair) != {"state", "center", "span"}:
            raise ValueError("Invalid hand pair envelope.")
        center = pair["center"]
        pair_view = PairView(
            PairState(pair["state"]), Point(**center) if center is not None else None, pair["span"]
        )
    if any(type(value) is not int or not 0 <= value < 2**63 for value in raw.values()):
        raise ValueError("Invalid vision packet counters or timestamps.")
    return Packet(**raw, pose=pose, interaction=interaction, pair=pair_view)


class SharedChannels:
    """One producer/consumer, fixed 64x2048-byte ordered ring plus one 320x240 preview.

    UI locks are always try-locks. The worker can wait briefly for a ring drain.
    A producer timeout/full ring latches a fault;
    UI contention simply defers a tick. Single aligned integer flags are used on
    supported Windows x64. A terminated worker's channels are never reused.
    """

    CAPACITY = 64
    SLOT_BYTES = 2048
    PREVIEW_BYTES = 320 * 240 * 3

    def __init__(self) -> None:
        context = multiprocessing.get_context("spawn")
        self._events = context.RawArray(ctypes.c_ubyte, self.CAPACITY * self.SLOT_BYTES)
        self._lengths = context.RawArray(ctypes.c_int, self.CAPACITY)
        self._read = context.RawValue(ctypes.c_int64, 0)
        self._write = context.RawValue(ctypes.c_int64, 0)
        self._event_lock = context.Lock()
        self._pixels = context.RawArray(ctypes.c_ubyte, self.PREVIEW_BYTES)
        self._preview_header = context.RawArray(ctypes.c_int64, 4)
        self._preview_lock = context.Lock()
        self.stop = context.RawValue(ctypes.c_int, 0)
        self.fault_code = context.RawValue(ctypes.c_int, 0)

    def publish(self, packet: Packet) -> bool:
        """Never replace ordered transitions; any inability to publish fails closed."""
        data = json.dumps(asdict(packet), separators=(",", ":"), allow_nan=False).encode()
        if len(data) > self.SLOT_BYTES or not self._event_lock.acquire(timeout=0.005):
            self.fault_code.value = Fault.OVERFLOW
            return False
        try:
            if self._write.value - self._read.value >= self.CAPACITY:
                self.fault_code.value = Fault.OVERFLOW
                return False
            index = self._write.value % self.CAPACITY
            offset = index * self.SLOT_BYTES
            ctypes.memmove(ctypes.addressof(self._events) + offset, data, len(data))
            self._lengths[index] = len(data)
            self._write.value += 1
            return True
        finally:
            self._event_lock.release()

    def drain(self) -> tuple[Packet, ...]:
        """Copy at most 64 messages; decode outside the lock to minimize contention."""
        if not self._event_lock.acquire(False):
            return ()
        messages = []
        try:
            for _ in range(min(self.CAPACITY, self._write.value - self._read.value)):
                index = self._read.value % self.CAPACITY
                offset, size = index * self.SLOT_BYTES, self._lengths[index]
                if not 0 < size <= self.SLOT_BYTES:
                    self.fault_code.value = Fault.INTERNAL
                    return ()
                messages.append(ctypes.string_at(ctypes.addressof(self._events) + offset, size))
                self._read.value += 1
        finally:
            self._event_lock.release()
        try:
            return tuple(decode_packet(data) for data in messages)
        except (ValueError, TypeError, KeyError):
            self.fault_code.value = Fault.INTERNAL
            return ()

    def publish_preview(self, preview: Preview) -> None:
        if not self._preview_lock.acquire(False):
            return
        try:
            # ctypes.memmove is bounded, and much faster than per-byte assignment.
            ctypes.memmove(ctypes.addressof(self._pixels), preview.rgb, len(preview.rgb))
            self._preview_header[:] = [preview.captured_ns, preview.width, preview.height, 1]
        finally:
            self._preview_lock.release()

    def preview(self) -> Preview | None:
        if not self._preview_lock.acquire(False):
            return None
        try:
            timestamp, width, height, available = self._preview_header[:]
            if not available:
                return None
            if not 1 <= width <= 320 or not 1 <= height <= 240:
                self.fault_code.value = Fault.INTERNAL
                return None
            data = ctypes.string_at(ctypes.addressof(self._pixels), width * height * 3)
            self._preview_header[3] = 0
            return Preview(timestamp, width, height, data)
        finally:
            self._preview_lock.release()
