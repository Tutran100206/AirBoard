"""Opt-in Windows webcam/MediaPipe probe. Retain aggregate counters only."""

import argparse
import json
import multiprocessing
import os
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns, sleep

from airboard.application.vision import Packet, SessionState, TimingWindow, VisionSession
from airboard.domain.settings import CameraSettings
from airboard.domain.vision import VisionSettings
from airboard.infrastructure.vision_worker import ProcessWorker
from benchmarks.vision_baseline import resource_delta, resources

ROOT = Path(__file__).resolve().parents[1]


def socket_snapshot(pid: int) -> dict[str, int | str]:
    """Count worker TCP/UDP endpoints without collecting addresses or packets."""
    command = (
        f"$ErrorActionPreference='Stop'; $p={pid}; "
        "$t=@(Get-NetTCPConnection | Where-Object OwningProcess -eq $p).Count; "
        "$u=@(Get-NetUDPEndpoint | Where-Object OwningProcess -eq $p).Count; "
        "@{tcp=$t;udp=$u} | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            check=True,
            timeout=8,
        )
        return dict(json.loads(result.stdout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"status": "unavailable"}


def measure(device: int, seconds: int) -> dict[str, object]:
    camera = CameraSettings(device, 640, 480, 30, True)
    tuning = VisionSettings()
    session = VisionSession(
        lambda gen: ProcessWorker(
            gen, camera, tuning, ROOT / "assets/models/hand_landmarker.task", pointer_only=True
        ),
        perf_counter_ns,
        tuning,
    )
    session.start()
    try:
        startup_deadline = perf_counter_ns() + 11_000_000_000
        while session.state == SessionState.STARTING and perf_counter_ns() < startup_deadline:
            session.poll()
            sleep(0.01)
        if session.state != SessionState.RUNNING:
            raise RuntimeError(session.message)
        workers = [
            item for item in multiprocessing.active_children() if item.name == "AirBoard vision"
        ]
        (worker,) = workers
        assert worker.pid is not None
        before = resources(worker.pid)
        start = perf_counter_ns()
        inference, latency = TimingWindow(), TimingWindow()
        poses: Counter[str] = Counter()
        first: Packet | None = None
        last: Packet | None = None
        with ThreadPoolExecutor(max_workers=1) as pool:
            network = pool.submit(socket_snapshot, worker.pid)
            while perf_counter_ns() - start < seconds * 1_000_000_000:
                for packet in session.poll():
                    first = first or packet
                    last = packet
                    poses[packet.pose.value] += 1
                    inference.add(packet.completed_ns, packet.inference_ns / 1e6)
                    latency.add(packet.completed_ns, (perf_counter_ns() - packet.captured_ns) / 1e6)
                if session.state != SessionState.RUNNING:
                    raise RuntimeError(session.message)
                sleep(0.01)
            elapsed = (perf_counter_ns() - start) / 1e9
            after = resources(worker.pid)
            network_result = network.result()
        if first is None or last is None or first.captured_ns == last.captured_ns:
            raise RuntimeError("Not enough live packets to measure the camera.")
        return {
            "sample_seconds": elapsed,
            "requested_capture": [camera.width, camera.height, camera.fps],
            "capture_fps": (last.frame_id - first.frame_id)
            * 1e9
            / (last.captured_ns - first.captured_ns),
            "inference": inference.snapshot(),
            "capture_to_poll": latency.snapshot(),
            "replaced_frames": last.dropped_frames - first.dropped_frames,
            "pose_counts": dict(poses),
            "worker_resources": resource_delta(before, after, elapsed),
            "worker_socket_snapshot": network_result,
        }
    finally:
        start = perf_counter_ns()
        session.stop()
        while session.state == SessionState.STOPPING and perf_counter_ns() - start < 3_000_000_000:
            session.poll()
            sleep(0.01)
        if session.state != SessionState.STOPPED:
            session.emergency_close()
            raise RuntimeError("The camera did not stop within the probe deadline.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--seconds", type=int, choices=range(3, 31), default=6)
    args = parser.parse_args()
    os.environ["MPLCONFIGDIR"] = str(ROOT / ".cache/matplotlib")
    result = {
        "captured_utc": datetime.now(UTC).isoformat(),
        "backend": "DirectShow",
        "device_index": args.device,
        **measure(args.device, args.seconds),
        "worker_reaped_within_probe_deadline": True,
        "limits": [
            "No images, landmarks, addresses or packet payloads retained",
            "Socket snapshot cannot rule out short-lived SDK connections",
            "No manual gesture or physical display latency acceptance",
        ],
    }
    path = ROOT / "benchmarks/results/phase5-webcam.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
