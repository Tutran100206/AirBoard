# Phase 5 MVP integration and acceptance

Phase 5 was accepted on 2026-11-30. The operator directed closure using the
available webcam, software latency, offline and SDK network evidence. The
physical hand-to-display measurement was carried into Phase 7 QA and remained
unmeasured at its closure. The operator deferred the optical trial to later
hardware validation. [Measurement protocol](PERFORMANCE.md#physical-hand-to-display-measurement)

The initial webcam probe passed capture and SDK inference. The operator confirmed
recognition after the tracking and geometry correction, then confirmed the
single- and double-pinch modes worked but reported lag and sensitivity to the
other fingers. The operator confirmed smoother motion after thumb-index
retuning and reported that quick reversals could still end the drawing mode.
The follow-up passed generated reversal, hand-turn and edge-return regression.
The operator subsequently reported successful webcam drawing and erasing,
fairly smooth motion, and operation with Wi-Fi switched off. The feedback
covers the basic live workflow. In the next trial the operator confirmed Undo
and reported that reaching the Clear target near the camera boundary was
difficult and often moved the hand out of frame. Clear now uses mouse or
keyboard input. In the subsequent pass, the operator reported that the revised
checks passed overall and confirmed automatic drawing after leaving and returning
to the camera frame within one second. A follow-up addressed occasional
in-frame dropout on quick turns and visible corners in board strokes. On the
revised build, the operator reported smoother circles and figure eights and
continuous strokes during the tested fast turns.

The available workstation exposed one physical webcam, used as the AirBoard
input, and one software camera. An external recording of the fingertip and
display was unavailable. A 15-second live recheck confirmed capture and inference
with index and pinch detections. A separate 20-second live Qt run produced zero
timed canvas samples. Neither run produced an optical latency measurement.

## Manual verification

Open the [whiteboard](WHITEBOARD.md) on `main`. Use a clear
background, normal lighting and one hand in view. Start the camera from the panel.
Wait for **Hand ready** while pointing the index finger with a relaxed thumb.
Keep the other fingers in a comfortable position and move the index inside the
amber ROI.

| Check | Expected outcome | Observed status |
| --- | --- | --- |
| Camera opens, inference runs, worker releases device | Preview path can use real capture and local model; stop reaps the process | Headless probe passed at device 0 with HP True Vision FHD Camera. 175 frames processed and worker reaped. |
| Single pinch and release, point and move, pinch to stop | One continuous stroke and one undo step. No ink while the first pinch remains closed or while the second pinch is being considered. | Operator confirmed webcam drawing. Landmark-to-Qt replay covered timing and Undo. |
| Double pinch and release, point to erase, double pinch again | The eraser stays selected while pointing. A second double pinch commits accepted erasing and exits the mode. No transient pen stroke. | Operator confirmed webcam erasing. Landmark-to-Qt replay covered the toggle sequence and timing. |
| Relax and move the unused fingers during a stroke | The open index follows motion and an aborted pinch cannot break the stroke or pull the cursor off course. | Operator reported smooth motion overall. Landmark-to-Qt replay covered the specific finger transitions. |
| Quickly reverse direction, rotate the hand and cross the paper edge | The tracked index can continue through a fast turn. A rejected wrist jump ends the stroke and can recover into a separate stroke. Rounded joins soften corners in sampled curves while preserving reversals. | The operator confirmed smoother circles and figure eights and no broken strokes during the tested fast turns. Qt tests cover a rejected jump, fresh neutral and the resulting separate stroke, plus rounded joins with the tip on the latest point. |
| Explicit pause | Pause ends the current edit and ignores gestures until Resume. The standalone diagnostics retain the fist pose. | Automated checks passed. The operator reported the pause, source-switch and camera checks collectively as OK. |
| Brief loss with the same hand and fresh open index | The current pen stroke commits once. Within the one-second recovery window the pen can open a separate stroke after rearm. | The operator confirmed automatic drawing after leaving and reentering the camera frame within one second. Landmark-to-Qt replay with a 25-frame gap at 30 Hz passed. |
| Long loss, wrong hand, held pinch, mouse takeover | No connecting segment. A held pinch waits for neutral and never draws by itself. Expired recovery and source changes clear the mode. | Automated identity, deadline, focus and mouse sequences passed. The operator reported the rest of the manual checklist passed without a per-case breakdown. |
| Lower toolbar band | Point to highlight an enabled gesture control and pinch for one command. Clear does not highlight or open by gesture. | Qt replay verified the Clear exclusion and Undo activation. The operator reported difficulty reaching Clear before it was removed from the gesture targets. |
| Clear and Undo | Open Clear by mouse or Ctrl+Shift+Delete. Escape preserves the strokes, Yes clears the board, and Ctrl+Z restores it. Preview can continue, with hand input blocked until fresh neutral after closing. | Qt replay passed with both the Windows and offscreen plugins. The operator included revised Clear in the overall manual pass. |
| Busy device, poor lighting, two hands, unplug, reopen | Safe stop or rearm as appropriate, responsive mouse fallback | Automated failure and continuity checks passed. The operator reported the remaining manual checklist passed without recording separate hardware outcomes. |
| Run with Wi-Fi switched off | Webcam operation works with Wi-Fi disabled | Operator reported that AirBoard worked with Wi-Fi off. |
| Start with all network links disconnected after model setup | App starts, webcam inference and drawing work from local resources | The operator included the disconnected startup check in the overall manual pass. Individual interface states were not reported. |

At the end of a trial stop the camera, close the app and note the outcome, device
index, lighting and any failure. Keep images and private camera data out of Git.
No photo or recording is needed to report results.

If ink or erasing fails, report the board's hand status and the camera panel's
`Gesture` and `State` values while holding the pose.

To repeat the motion test, draw several circles and figure eights with the hand
inside the frame. Then make several fast direction changes. Check whether the
curves have fewer visible corners and whether drawing resumes in a new stroke
when a brief loss recovers. Report a remaining break or corner separately and
include the board status if it is visible.

## Measured evidence

```powershell
.\.venv\Scripts\python.exe -m benchmarks.mvp_webcam --device 0 --seconds 6
.\.venv\Scripts\python.exe -m benchmarks.mvp_replay
```

The opt-in webcam probe reads actual pixels in the vision process, runs MediaPipe,
and returns scalar aggregates only. In the recorded six-second run it processed
175 frames at 29.15 FPS. All were classified unknown because no hand was observed.
Capture return to consumer polling p50/p95 was 16.40/21.22 ms. Inference p50/p95
was 10.79/12.29 ms. The worker reported zero frame replacements, CPU 38.28% of one
logical core and an end working set of 190.17 MiB. This workload did not exercise
real hand gestures or canvas painting. [Webcam evidence](../benchmarks/results/phase5-webcam.json)

The 2026-11-30 recheck processed 446 frames at 29.71 capture FPS, with 141 index,
68 pinch and 237 unknown observations. Inference p50/p95 was 16.84/25.24 ms.
Capture return to consumer poll p50/p95 was 21.17/33.47 ms. The worker reaped
within the probe deadline with zero frame replacements. A second worker
socket snapshot found zero TCP or UDP endpoints. The probe retained aggregates.

Three earlier generated-landmark runs used the spawned worker, the Qt board input
path, document edits, and completed Qt canvas paints. Each committed five
independent strokes. Capture return to paint p95 was 20.24–20.67 ms. This includes
cursor/drawing updates and excludes camera/sensor delay, actual inference and
physical display scanout. Do not combine the two benchmarks into a real end-to-end
measurement. [Replay evidence](../benchmarks/results/phase5-replay.json)

The revised single-pinch workflow committed three strokes in a generated
30 Hz replay. Capture return to Qt paint measured p50/p95 of 12.08/19.88 ms
during motion. Activation uses separate pinch and release gates plus the 450 ms
window for a possible second pinch.

For the thumb-index motion revision, generated worker-to-Qt replay measured
capture-return to paint p95 of 18.59–19.19 ms. A separate generated track
estimated filter lag p95 of 7–42 ms across three speeds. See the measurement
protocol and the stationary-jitter trade-off. [Performance](PERFORMANCE.md)

The sharp-turn follow-up reduced generated following error p95 from 3.31% to
0.32% of the ROI. The separate capture-return to paint p95 was 19.42 ms.

A 2026-11-30 replay delivered transformed public hand photos at 30 Hz through
the production MediaPipe 1.2.3 CPU VIDEO adapter, worker, gesture pipeline and Qt
canvas. Three offscreen runs each committed three strokes. For the 198 moving
ink paints per run, frame delivery to completed Qt paint was 24.57–25.29 ms at
p50 and 29.44–30.16 ms at p95. The steady-state software target was met on
this workload. Physical capture and display scanout are outside the timing.
[Protocol and workload](PERFORMANCE.md#real-sdk-to-qt-replay)

The replacement MediaPipe 0.10.33 wheel used the same model and photo workload.
It committed three strokes per run across three runs. The 198 moving paints per
run gave p50 of 34.89–36.55 ms and p95 of 43.16–45.10 ms. This meets the
steady-state software latency target. Optical fingertip-to-display delay is
unmeasured and deferred under [ADR-022](DECISIONS.md#adr-022--phase-7-closure-and-deferred-hardware-checks).

The integrated webcam probe with 0.10.33 processed 447 frames in 15 seconds
at 29.75 capture FPS, reported no replaced frames and reaped the worker. All
447 observations had unknown pose. Inference p50/p95 was 13.05/14.22 ms and
capture return to consumer poll p50/p95 was 18.98/23.48 ms.

Earlier local CPU VIDEO inference exercised eight repetitions of each public
still image. It classified all four palms in the MediaPipe left/right samples
and reached the pinch entry threshold in every frame of two of three OK-gesture
photos. The third yielded no hand detection. Still images do not exercise live
pose transitions, lighting, hand movement or webcam latency.
[MediaPipe hand samples](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/testdata/vision/BUILD),
[OK Hand Gesture](https://commons.wikimedia.org/wiki/File:OK_Hand_Gesture.jpg),
[Ok sign](https://commons.wikimedia.org/wiki/File:Ok_sign.jpg),
[OK Sign](https://commons.wikimedia.org/wiki/File:OK_Sign.jpg).

## Offline and privacy assessment

The camera path opens a device index and loads a preverified local model. AirBoard
keeps webcam frames in memory and processes them locally. The operator reported
working input with Wi-Fi off and subsequently included disconnected startup in
the overall manual pass. Per-interface state was outside that report.

The previous Windows MediaPipe 1.2.3 build made a network connection during the
2026-11-30 audit. The trace covered SDK import, model initialization, 1,800
public-image inferences spaced at 30 Hz over about 60 seconds, and model close.
A separate loopback TCP/UDP and localhost name-lookup control verified that the
Windows ETW providers observed network activity. The audit counted events
attributed to the probe process and reported zero trace event or buffer losses.
[ETW scope filters](https://learn.microsoft.com/en-us/windows/win32/api/evntprov/ns-evntprov-event_filter_descriptor)

The probe looked up `play.googleapis.com`, connected to an IPv6 address from
the lookup on port 443, and completed three socket writes totaling 830 bytes.
The installed SDK DLL contains `https://play.googleapis.com/log` and Clearcut
symbols. This is consistent with the vendor's documented performance and usage
metrics. The audit retained connection metadata and left the transmitted contents
unexamined. Earlier point-in-time socket checks missed the connection.
[MediaPipe 1.2.3 privacy notice](https://pypi.org/project/mediapipe/1.2.3/#privacy-notice)

The inspected Python option classes expose no telemetry toggle. The upstream
maintainer states that the metrics-enabled SDK has no official opt-out API and
describes building from source as a telemetry-free alternative.
[Maintainer response](https://github.com/google-ai-edge/mediapipe/issues/6291#issuecomment-4896121772)

The Phase 5 mitigation pins the official Windows MediaPipe 0.10.33 wheel.
Static inspection found no `play.googleapis.com` or Clearcut strings in its
native DLL. A repeat of the connected ETW audit across import, initialization,
1,800 successful public-frame hand detections over 60 seconds, and model close
found zero observed DNS or socket-provider events for the SDK process and zero
trace losses. The loopback TCP, UDP and name-lookup control recorded 163
target-process events. This verifies the mitigation for the pinned artifact and
tested workflow. Raw traces were kept outside Git.
[MediaPipe 0.10.33 wheel](https://pypi.org/project/mediapipe/0.10.33/#files)

The installed 0.10.33 runtime also passed a trace of the production webcam
worker. It emitted 463 packets with 102 index, 5 pinch and 356 unknown poses.
The worker closed normally and the audit recorded zero network events for its
process and zero trace losses. The probe kept camera frames in memory.
