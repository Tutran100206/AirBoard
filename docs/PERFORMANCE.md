# Performance targets and measurement protocol

Phase 2 records a short controlled baseline on Windows 11 x64, Ryzen 5 7640HS,
Python 3.12.6. Reproduce it from the workspace with
`python -m benchmarks.vision_baseline`. Raw sanitized per-run measurements and a
source digest are in [phase2-windows.json](../benchmarks/results/phase2-windows.json).

| Workload (640×480) | Observed results across 3 runs |
| --- | --- |
| Generated capture and landmarks through the spawned worker, IPC and offscreen Qt | 30.00 FPS capture/processing, zero latest-frame replacements, capture→UI p50 8.19–9.88 ms and p95 15.94–16.47 ms |
| Offscreen Qt preview repaint in the same runs | 8.12–8.48 updates/s, capture→repaint return p95 15.91–16.49 ms |
| Real MediaPipe CPU VIDEO, generated blank frames | 103.86–106.38 FPS, inference p50 9.36–9.64 ms and p95 10.22–10.28 ms |
| Synthetic worker and Qt resources | Combined end working sets 118.54–118.66 MiB, CPU 1.56–4.05% of one logical core |
| Blank-frame SDK resources | Process end working set 182.89–182.91 MiB, CPU 108.10–124.53% of one logical core |

Synthetic runs used 2 seconds of warmup and about 5 seconds of samples each. The
SDK runs used 10 warmup and 60 timed frames each. The real SDK benchmark measures
BGR conversion and inference without detected hands. Qt repaint ends before
physical display scanout. The 60/100/180 ms debounce gates are separate. The
short baseline gives no result for hardware camera FPS, physical latency, mapping
accuracy with real hands, or long-run growth. Native SDK stderr reported LiteRT
input alignment copying and a projection warning. Both workloads completed.

## Phase 3 drawing baseline

Run `python -m benchmarks.drawing_baseline` from the workspace. The source digest,
three measured runs after one warmup, and a separate allocation probe are in
[phase3-drawing.json](../benchmarks/results/phase3-drawing.json). The input is a
generated 5,000-stroke page with 120,000 samples. Each run adds a pen draft, erases
five sweeps, and exercises Clear/Undo/Redo, checking complete snapshot round trips.

| Operation | Observed p95 across three runs |
| --- | --- |
| Pen sample acceptance (2,000 samples/run) | 0.0006–0.0007 ms |
| Swept eraser sample (1,000 samples/run) | 1.83–1.99 ms |
| Commit pen stroke (one/run) | 2.67–3.25 ms |
| Commit eraser drag (five/run) | 2.81–3.80 ms |
| Clear (five/run) | 2.78–15.94 ms |
| Undo clear (five/run) | 1.76–2.38 ms |

The eraser sample p95 before caching the sample's sweep bounds was 2.35–2.57 ms
on the same fixture. Samples for operations with one or five observations use the
nearest-rank p95, which returns the maximum. The 15.94 ms clear sample is retained.
CPU was 97.99–100.25% of one logical core during the unpaced workload. An independent
20-cycle Clear/Undo probe measured a 1,265,140-byte incremental traced allocation
peak while reporting 17,120,128 estimated history payload bytes. The fixture was
already allocated. This is a short Python allocation measurement, with process RSS,
long-run growth, rendering, device timing and physical latency unmeasured.

## Phase 4 Qt rendering baseline

Run `python -m benchmarks.whiteboard_baseline` in the workspace. The Windows-native
test uses a 1000×600 logical-pixel widget at DPR 1.25, 5,000 generated strokes and
120,000 initial points. Each run measures synchronous `QWidget.grab()` (including
the pixmap copy). The fixture is already in memory before timing starts. Three runs
follow one warmup. [Raw measurements](../benchmarks/results/phase4-qt.json) include
the canvas implementation SHA-256.

| Operation | Observed time across runs |
| --- | --- |
| Full cold raster | 267.01–271.81 ms |
| Draft sample plus grab, p95 | 1.44–1.54 ms |
| Commit pen stroke plus grab, p95 | 3.89–4.12 ms |
| Undo/redo latest stroke plus grab, p95 | 7.89–9.75 ms |

Commit p95 was 284.43–341.02 ms when each commit rebuilt the page. The current
raster appends ink and redraws bounded edited regions. Dense full rebuilds remain
expensive, such as resizing an already dense page or undoing a full clear.
This benchmark excludes the event scheduler, webcam, display scanout, long-run
memory, and physical hand-to-display latency.

### Phase 7 high-zoom redraw

The direct vector renderer now retains the canvas stage clip when the scaled
page is too large for the raster cache. It tests outline bounds against the
visible area before building paths. Pixel tests cover the canvas padding and
the appearance of a stroke crossing the viewport boundary.

On a 1,000 × 600 offscreen Qt canvas at 8× zoom with the generated 5,000-stroke,
120,000-sample page, 15 synchronous grabs measured p50/p95 of
234.32/370.27 ms before the change and 89.45/99.28 ms after it. The p95 is the
maximum of 15 samples under nearest rank. This is the cost of a grab at high
zoom and includes a pixmap copy. Reproduce with
`python -m benchmarks.phase7_dense_view`.

## Phase 5 worker and canvas evidence

The real webcam/SDK probe measured 29.15 FPS and p95 21.22 ms capture return to
packet polling. The generated worker/Qt replay measured p95 20.24–20.67 ms to
completed canvas paint. Input content and stage endpoints differ. These numbers
are separate measurements, not a sum or a claim about human gesture latency.
See [MVP acceptance](MVP_ACCEPTANCE.md) for raw evidence, resources and limits.

### Thumb-index pointer retuning

A 30 Hz generated track used a constant horizontal velocity and independent
Gaussian position noise with a standard deviation of 0.002 ROI units per axis.
After the first 14 samples, along-track position error divided by velocity
estimated the filter's time-equivalent lag. A stationary sample measured
two-axis RMS error in thousandths of the ROI.

| Filter metric | Previous defaults | Revised defaults |
| --- | --- | --- |
| Motion p95 at 0.10 ROI/s | 161 ms | 42 ms |
| Motion p95 at 0.40 ROI/s | 157 ms | 13 ms |
| Motion p95 at 0.80 ROI/s | 156 ms | 7 ms |
| Stationary radial RMS error | 0.84 milli-ROI | 1.32 milli-ROI |

The smaller movement lag trades some stationary smoothing for responsiveness.
The worker-to-Qt replay used generated landmarks and the same 30 Hz camera
fixture. It measured capture-return to completed paint p95 at 20.91 ms in one
previous run and 18.59–19.19 ms in two revised runs at the 8 ms polling interval.
The 4 ms comparison measured 18.94–19.72 ms in two runs, so the board uses 8 ms.
These trials exclude the physical camera, SDK inference and display scanout.
Filter motion lag, software delivery and pinch confirmation remain distinct.

### Sharp turns

A 30 Hz position fixture reversed by 0.08 ROI units between each of 150
observations. Absolute horizontal following error after warmup fell from
3.31% to 0.32% of the ROI at p95. This is spatial error on a generated track.
A separate generated worker-to-Qt run committed three strokes with
capture-return to paint p95 of 19.42 ms. Physical capture and display latency
remain open.

### Hand pen join and wrist recovery revision

Three generated 30 Hz worker-to-Qt runs each committed three strokes. They
measured 232 timed paints per run with no coalesced samples. Capture return to
completed paint was 7.91–8.51 ms at p50 and 13.02–13.39 ms at p95. This replay
primarily exercises straight motion. Separate deterministic Qt tests exercise
join rounding, tip placement on the current sample, and recovery after an
outlying wrist sample. Physical hand-to-display latency remains unmeasured.

### Real SDK to Qt replay

A local 2026-11-30 replay placed the public pointing and OK hand photos in
640×480 frames and delivered them at 30 Hz. The moving portion translated the
pointing image around a loop. Pinch and release passed through the real pinned
MediaPipe CPU VIDEO adapter, the spawned worker and the normal gesture routing.
Offscreen Qt timing covered frame delivery through completed paint.

Every run committed three strokes and timed 198 paints where the ink tip
moved. The former MediaPipe 1.2.3 wheel measured moving ink p50 of 24.57–25.29 ms
and p95 of 29.44–30.16 ms in three runs. The pinned 0.10.33 wheel measured p50
of 34.89–36.55 ms and p95 of 43.16–45.10 ms in three runs. Each run reported
zero coalesced canvas timings. Both wheels meet the software p95 target in
this workload. Optical exposure, camera transfer and physical display scanout
are outside this measurement.
[Pointing sample](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/testdata/vision/BUILD)
· [OK photo](https://commons.wikimedia.org/wiki/File:OK_Hand_Gesture.jpg)

### Physical hand-to-display measurement

The operator first carried this measurement from the MVP into Phase 7 QA.
It remained unmeasured at Phase 7 closure on 2026-11-30 and was deferred to
later hardware validation. The software timing and physical timing have
distinct endpoints. [Closure decision](DECISIONS.md#adr-022--phase-7-closure-and-deferred-hardware-checks)

The 2026-11-30 workstation probe measured live webcam capture return to consumer
poll at p50/p95 of 21.17/33.47 ms. The live offscreen Qt follow-up produced zero
timed canvas samples. Windows exposed the built-in physical webcam and a
software camera. An external view of both the fingertip and display was
unavailable on this setup, so optical latency remains unmeasured.
[MVP acceptance](MVP_ACCEPTANCE.md#measured-evidence)

A single-camera alternative uses a mirror to show the display in the webcam
frame alongside the real finger. The same video then supplies both frame
numbers. The mirror needs physical setup and the measurement resolution is
one camera frame, about 33 ms at 30 FPS.

The 0.10.33 live webcam follow-up rendered 53 cursor samples in offscreen Qt.
Capture return to cursor paint p50/p95 was 36.74/51.87 ms, with zero coalesced
samples. The camera and real SDK supplied these observations. The workload
committed zero strokes and provided no optical reference for hand movement
or display scanout.

1. Keep the webcam active and start the pen. Use the usual preview setting,
   display refresh rate and lighting. For an operator-run trial, position a phone
   so the real fingertip and the end of the onscreen stroke are visible together.
   Use a verified capture rate of 120 or 240 FPS if available.
2. While drawing, make distinct horizontal-to-vertical turns in clear parts of
   the board. Keep the hand in view and use normal drawing speed. For 20 turns,
   note the first captured frame where the real fingertip turns and the first
   frame where the new ink turns. Mark any dropout separately.
3. Calculate each delay as the difference in frame numbers times 1000 divided by
   capture FPS. Use the acquisition rate for slow-motion clips. At 120 FPS, nine
   frames correspond to 75 ms and the frame interval is 8.33 ms.
4. Report the capture FPS, the frame differences, any dropouts, webcam model,
   display refresh rate if known, and preview state. For 20 valid samples, the
   nearest-rank p95 is the 19th sorted value and p50 is the average of the 10th
   and 11th. Compare the result with the physical latency target below. The
   operator can keep the clip local and share the counts alone.

## Phase 7 live capture and software latency

The workstation used Windows build 26200, a Ryzen 5 7640HS with 12 logical
processors, Balanced power, and an HP True Vision FHD Camera with DirectShow.
The runtime used CPython 3.12.6, MediaPipe 0.10.33 and a verified local model.
The viewport and preview used offscreen Qt for the timed series. Each preview
setting had three 120-second sample windows following 10 seconds of warmup.
The final series ran one timed source at a time alongside generated stress work.

Direct camera reads without inference measured 19.82 FPS over 30 seconds at
640 × 480. In the live pipeline, the six runs measured 19.61–19.82 capture FPS
and p95 of 31.53–38.46 ms from capture return to Qt's packet consumer. This
workstation delivered below the requested 30 FPS under the observed conditions.
The live sample does not provide a controlled moving-ink latency workload.

The local public-image replay used the real CPU model, spawned worker, normal
gesture routing and Qt canvas. The 30 Hz image source and inference were both
approximately 30 FPS. Effective gesture canvas paint throughput was 27.40
updates/s. The preview delivered 8.37–8.49 updates/s when visible.

| Preview during replay | Moving ink p50 | Moving ink p95 | Moving ink p99 |
| --- | --- | --- | --- |
| On | 35.23–35.45 ms | 43.43–44.83 ms | 46.52–48.37 ms |
| Off | 34.53–35.07 ms | 43.11–43.74 ms | 45.72–46.46 ms |

The ranges cover three runs per setting. Timing starts at replay capture return
and ends at completed Qt canvas paint. Display scanout, sensor exposure and
gesture-mode activation have separate endpoints.

All 12 timed runs reported zero latest-frame replacements, zero ordered packet
gaps and zero coalesced gesture-paint timings. Each worker was reaped. The live
camera runs exercised capture and inference without a user-directed ink motion
trial. The replay committed 28 moving strokes per run including warmup.

| Source, both preview settings | GUI CPU | Vision CPU | GUI ending working set | Vision ending working set |
| --- | --- | --- | --- | --- |
| Real webcam | 2.62–6.22% | 33.11–40.99% | 67.16–89.63 MiB | 211.12–212.79 MiB |
| Public-image replay | 5.95–10.81% | 68.98–75.62% | 68.68–94.84 MiB | 252.40–253.62 MiB |

CPU percentages are relative to one logical processor. Working sets were
sampled from the GUI and spawned vision process separately.

### Gesture activation

Twenty complete single-pinch cycles in the 30 Hz replay with preview off gave
p50/p95 of 128.60/138.85 ms from the first pinch input to consumer receipt of
the worker's confirmed begin. From the first open-thumb input to creation of
the drawing draft, p50/p95 was 559.56/569.94 ms. This second interval includes
release confirmation and the 450 ms window for a possible second pinch.
The full pinch-to-draft interval, including the fixture's held pinch, measured
893.18/903.00 ms.

### Project files and privacy review

Thirty save, open and export cycles used a generated document with three pages,
1,500 objects and 36,000 samples. Every reload preserved the exact document
and active page. Every PNG or JPEG decoded at the requested dimensions.
Atomic save p50/p95 was 33.45/66.20 ms. Validated open was 194.66/210.92 ms.
Encoding and writing the active page was 132.57/181.55 ms. The export series
alternated PNG and JPEG.

The Windows process-filtered ETW probe ran 1,800 hand detections with the pinned
SDK and local model. TCP, UDP and DNS controls produced 163 observed network
provider events for the same process. The replay produced zero provider events,
with zero reported event and buffer loss. Evidence contains aggregate counters.

Phase 7 closed using the measured software results. Physical hand-to-display
latency and the unrun live webcam cases are deferred.
[Webcam checks](TESTING.md#phase-7-webcam-checks)

### Sixty-minute fixed-workload stress

After 10 seconds of warmup, the offscreen Qt board and spawned vision worker
ran for 3,600.002 seconds with generated 30 Hz frames and landmarks. An edit
cycle every five seconds drew, cleared, undid the clear and restored the exact
200-object fixture. This exercises Qt, commands and process transport without
real SDK inference. The timed SDK workloads are recorded separately above.

The run finished 721 Clear/Undo cycles, undid 1,442 generated strokes and
completed 96,478 timed gesture paints. All 61 resource samples recorded 200
objects and three history transactions. The worker exited after cleanup.

| Windows working set | After warmup | End | Largest observed sample |
| --- | ---: | ---: | ---: |
| GUI | 80.75 MiB | 44.28 MiB | 82.47 MiB |
| Worker | 68.90 MiB | 32.36 MiB | 69.36 MiB |
| Combined | 149.64 MiB | 76.64 MiB | 151.80 MiB |

The combined sample peak was 1.44% above the post-warmup baseline, below the
10% investigation threshold. There was no sustained working-set growth in
this workload. Mean process-tree CPU was 6.36% of one logical processor.

[Software, file and SDK results](../benchmarks/results/phase7-software.json)
· [Stress samples and source revision](../benchmarks/results/phase7-stress.json)

## Targets, not measured claims

| Metric | Initial target or policy | State |
| --- | --- | --- |
| Hand inference throughput | >=30 FPS when hardware supports the workload | Phase 7 replay about 30 FPS. Real capture and inference ran at approximately 20 FPS in the workstation trial. |
| Steady-state software interaction latency | p95 <100 ms, frame delivery to completed paint | Phase 7 moving-ink replay p95 43.11–44.83 ms |
| Physical hand-to-display latency | Aim <100 ms, including exposure, capture and display effects | Unmeasured at Phase 7 closure. Optical trial deferred. |
| Gesture activation | Explicit 60/100/180 ms entry gates plus processing, measured separately | Single-pinch replay p95 138.85 ms to confirmed begin and 569.94 ms from release input to drawing draft |
| Stale observation cutoff | 150 ms plus next UI watchdog tick (target <=25 ms overhead) | Watchdog validated with injected time |
| Transport bounds | One pending frame, 64 ordered packets, one preview, immutable configuration per generation | Capacity, order and overload tested |
| Shutdown | Cooperative 2 s deadline then owned worker termination if needed | Real spawned hang fixture passed |
| Constant-workload memory | No sustained growth, with investigation above 10% RSS growth after warmup over 60 min | Phase 7 fixed workload passed. Combined observed peak was 1.44% above the post-warmup sample. |

The canvas mode uses separate entry and release gates of 60 ms each and at least
three samples. A single pinch also waits through the 450 ms window for a possible
second pinch. Report those activation delays separately from steady-state latency.
Capture timestamps taken after `read()` underestimate sensor-to-application delay;
physical latency needs a separate hardware measurement.

## Instrumentation

Phase 2 uses `perf_counter_ns` for capture return, inference, end of worker
processing, UI receipt and benchmark preview repaint return. Later phases add
command application and canvas paint completion. Carry
frame/interaction IDs through the pipeline. Measure capture FPS, inference FPS,
render FPS, dropped frames/packets, stale rejections, queue high-water marks,
p50/p95/p99 intervals, and stage times separately. Keep metrics in bounded rolling
buffers (initially 600 samples), not one log row per frame forever.

Sample process-tree CPU and RSS (GUI + vision process) with Windows performance
counters or a reviewed benchmark-only helper. State whether CPU percent is
normalized to one core or all logical processors. Include camera backend, actual
resolution/FPS, preview state, model digest, process count, machine power mode,
Python/dependency locks and tested commit. No extra runtime telemetry dependency
is justified until the measurement need is demonstrated.

## Repeatable workload plan

1. Warm up for 10 s; collect 120 s per run, repeat three times. Begin with 640x480
   at requested 30 FPS, CPU inference, one active hand, and preview on/off variants.
2. Run a synthetic pipeline fixture to isolate algorithm/IPC/render overhead.
   It does not establish model FPS. Run a controlled local input sequence through
   the real SDK separately; identify its source and keep personal data out of Git.
3. Run camera hardware trials for real capture and observed physical latency.
   A high-speed external recording method requires separate user permission to
   record; do not collect camera footage merely to fill a benchmark table.
4. Stress 60 min with fixed document size/history and repeated draw/undo/clear
   cycles so expected document growth does not masquerade as a memory leak.
5. Stress camera loss, worker stall, queue overflow and close/reopen while measuring
   responsiveness and leaked handles/processes. Repeat camera-open checks.

Report medians across runs and per-run p95/p99; disclose outliers and exclusions.
Persist only sanitized metrics/metadata under `benchmarks/results/` when actually
generated. CI timing on shared runners is diagnostic; deterministic resource-bound
assertions are the portable gate. Hardware comparisons require like-for-like setup.

### Phase 7 benchmark commands

From the workspace, start the camera-free, fixed-document stress workload.
It repeats generated hand drawing and exact Clear/Undo round trips and samples
the GUI and vision worker working sets every minute after warmup.

```powershell
.\.venv\Scripts\python.exe -m benchmarks.phase7_stress --seconds 3600 --warmup 10 --interval 60
```

Run a 120-second sampling interval three times with each preview setting.
The webcam command holds the real capture device while it runs. The replay
command uses the Phase 5 public pointing and OK-photo inputs in a local
workspace scratch directory. Each benchmark writes counters and timings under
`.tmp`. Run one timed source at a time for an isolated comparison.

```powershell
foreach ($preview in 'on', 'off') {
    .\.venv\Scripts\python.exe -m benchmarks.phase7_latency --source webcam --preview $preview
}
foreach ($preview in 'on', 'off') {
    .\.venv\Scripts\python.exe -m benchmarks.phase7_latency --source replay --preview $preview --fixtures .tmp/phase5-static
}
```

## Optimization order

Measure before tuning: stale frames and driver buffering -> unnecessary copies/
preview work -> inference resolution/model settings -> painting invalid regions/
stroke simplification -> process transport overhead. Shared memory, GPU delegates
or additional libraries need evidence and a recorded decision. Preserve gesture
safety, coordinate correctness and offline operation while optimizing.
