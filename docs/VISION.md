# Phase 2 vision diagnostics

The diagnostics window exposes the local tracking pipeline and its gesture intents.
It opens with the camera off and can run without an installed model until Start is used.
The [Qt whiteboard](WHITEBOARD.md) is the default entry point and shares this camera
panel. `--vision` opens standalone diagnostics. The Phase 5 branch connects
validated packets to drawing. See the [acceptance record](MVP_ACCEPTANCE.md).

## Setup and use

From the workspace after [bootstrap](FOUNDATION.md):

```powershell
.\.venv\Scripts\python.exe scripts/prepare_model.py
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard --vision
```

The setup script downloads only the pinned model if absent and verifies size and
SHA-256. It preserves an invalid existing file for explicit replacement. The app
loads verified bytes from `assets/models/hand_landmarker.task` and does not fetch
resources at runtime. See the [model manifest](../src/airboard/config/hand_landmarker.json)
for the official artifact, size, SHA-256, and Apache-2.0 model card. The binary is
local-only and excluded from version control and the current wheel.

1. Select a DirectShow device index, choose Mirror, and press **Start camera**.
2. Point the index finger with a relaxed thumb to rearm. After **Hover**, pinch to
   see the pending state and then drawing intent. Release or move the hand away
   to end it. A stable open palm shows eraser intent and a fist pauses interaction.
3. Use **Show preview** to hide the image while keeping tracking active. The green
   landmarks identify the active hand. Gray landmarks show other detections. The
   amber rectangle marks the calibrated region. The reported pointer is expressed
   in normalized ROI coordinates. The preview covers the whole camera image.
4. **Stop**, **Esc**, or loss of window focus stops the current generation. Use Start
   and a fresh neutral pose to return. Camera failures use up to three retries at
   0.5, 1, and 2 seconds. A missing or altered model requires setup and explicit Start.

If the camera is unavailable, check Windows camera permissions and other applications
using the device, then check the device index. The requested width, height and FPS
come from the camera settings. The driver can negotiate different values, so tracking
and metrics use actual received frame dimensions and timestamps.

## Optional tuning

Create `local-data/vision.json` inside the workspace to override selected values in
the [vision settings](../src/airboard/domain/vision.py). Restart the diagnostics window
after editing this file. The ROI uses raw camera coordinates in `[left, top, right,
bottom]` order. Visual and pointer mirroring are applied after calibration.

```json
{
  "schema_version": 1,
  "settings": {
    "roi": [0.1, 0.12, 0.9, 0.88],
    "preferred_hand": "Right"
  }
}
```

Supported hand preferences are `auto`, `Left`, and `Right`. With `auto`, start with
one eligible hand. If two eligible hands are present at acquisition, the session
waits for an unambiguous selection. Calibration uses the index tip and rejects
points outside the ROI. Thresholds are validated, and malformed settings are reported
without rewriting the file. Foundation settings keep their existing schema.

## Verification and data handling

```powershell
.\.venv\Scripts\python.exe -m pytest -m model -q
.\.venv\Scripts\python.exe -m benchmarks.vision_baseline
```

The model check uses generated blank 640×480 frames with the installed CPU VIDEO SDK.
Synthetic tests supply geometric hands for positive pose and recovery cases. The
[benchmark protocol](PERFORMANCE.md) records separate workloads and their limitations.

AirBoard keeps frames and landmarks in bounded memory channels and records state
events without images, coordinates, or user configuration values. The installed Python
SDK was inspected for a telemetry control. No supported switch was identified. The
[upstream package notice](https://pypi.org/project/mediapipe/1.2.3/) describes usage and
performance metrics. Native SDK egress and network-disabled hardware acceptance remain
open for Phase 5. Physical camera validation, including low light, occlusion, busy
devices, unplug, and real hand accuracy, remains open. No webcam recording was made.
