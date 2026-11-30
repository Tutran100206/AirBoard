"""Bounded buffers preserve ordered safety transitions and cannot block the GUI."""

from dataclasses import replace
from threading import Thread
from time import perf_counter

import pytest

from airboard.application.vision import Preview
from airboard.domain.geometry import Point
from airboard.domain.pair_gestures import PairState, PairView
from airboard.infrastructure.vision_transport import (
    Fault,
    LatestSlot,
    SharedChannels,
    decode_packet,
)
from tests.unit.test_vision_pipeline import packet


def test_latest_slot_replaces_only_unread_frames_and_waits():
    slot = LatestSlot[int]()
    slot.put(1)
    slot.put(2)
    assert slot.take() == 2 and slot.dropped == 1
    assert slot.take(0.001) is None
    thread = Thread(target=lambda: slot.put(3))
    thread.start()
    assert slot.take(0.5) == 3
    thread.join()


def test_ring_order_capacity_and_overflow_fault():
    channels = SharedChannels()
    for sequence in range(64):
        assert channels.publish(packet(sequence=sequence + 1))
    assert not channels.publish(packet(sequence=65))
    assert channels.fault_code.value == Fault.OVERFLOW
    result = channels.drain()
    assert [p.sequence for p in result] == list(range(1, 65))
    assert channels.drain() == ()
    assert channels.publish(packet(sequence=66))
    assert channels.drain() == (packet(sequence=66),)


def test_two_hand_view_and_loss_round_trip_in_order():
    channels = SharedChannels()
    view = PairView(PairState.ACTIVE, Point(0.6, 0.5), 0.4)
    active = replace(packet(), pair=view)
    missing = packet(sequence=2)
    assert channels.publish(active) and channels.publish(missing)
    assert channels.drain() == (active, missing)


def test_busy_locks_never_wait_and_preview_latest_replaces():
    channels = SharedChannels()
    channels._event_lock.acquire()
    channels._preview_lock.acquire()
    before = perf_counter()
    assert channels.drain() == ()
    assert not channels.publish(packet())
    channels.publish_preview(Preview(0, 1, 1, b"rgb"))
    assert channels.preview() is None
    assert perf_counter() - before < 0.1
    channels._event_lock.release()
    channels._preview_lock.release()
    assert channels.preview() is None
    channels.publish_preview(Preview(1, 1, 1, b"rgb"))
    channels.publish_preview(Preview(2, 1, 1, b"new"))
    assert channels.preview() == Preview(2, 1, 1, b"new")
    assert channels.preview() is None


def test_malformed_internal_channel_fails_closed():
    channels = SharedChannels()
    channels.publish(packet())
    channels._lengths[0] = 3000
    assert channels.drain() == () and channels.fault_code.value == Fault.INTERNAL
    channels = SharedChannels()
    channels.publish(packet())
    channels._events[0] = 0
    assert channels.drain() == () and channels.fault_code.value == Fault.INTERNAL
    channels._preview_header[:] = [0, 999, 240, 1]
    assert channels.preview() is None
    huge = replace(packet(), generation=10**3000)
    assert not channels.publish(huge)


@pytest.mark.parametrize(
    "data",
    [
        b"42",
        b'{"interaction":null}',
        b'{"interaction":{"action":"none","state":"hover","interaction_id":true,"point":null}}',
        b'{"interaction":{"action":"none","state":"hover","interaction_id":0,"point":null},'
        b'"pose":"index","sequence":"1"}',
    ],
)
def test_decoder_rejects_malformed_message_fields(data):
    with pytest.raises(ValueError):
        decode_packet(data)
