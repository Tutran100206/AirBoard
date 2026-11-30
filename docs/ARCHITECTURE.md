# Architecture

Phase 5 integrates live vision-to-drawing routing in the Qt whiteboard. The
[MVP acceptance](MVP_ACCEPTANCE.md) records the completed checks and the deferred
physical latency measurement.

Current implementation: immutable settings in `domain/settings.py`; the settings
port/session in `application/settings.py`; bounded JSON, workspace paths and event
logging in infrastructure; `WhiteboardWindow`, `FoundationWindow` and `VisionWindow`
in presentation;
`main.py` as the composition root. Vision has SDK-independent hand/interaction
contracts, a `VisionPipeline`, a GUI-side `VisionSession`, and native adapters
inside a spawned `ProcessWorker`. The drawing core has immutable `CanvasDocument`,
`CanvasPage` and `Stroke` values, `CommandManager` and an application `DrawingSession`.
Import-boundary tests enforce layer rules.

## Layers and dependency direction

```mermaid
flowchart TB
    Root[main: composition root] --> UI[Presentation: PySide6 views]
    Root --> Infra[Infrastructure: adapters]
    UI --> App[Application: use cases and ports]
    Infra --> App
    App --> Domain[Domain: geometry, gestures, canvas, commands]
    Infra --> SDK[OpenCV / MediaPipe / filesystem]
```

Domain uses only standard-library dataclasses, enums, math, and collections.
Application owns orchestration and `Protocol` ports. Infrastructure implements
those ports. Presentation translates Qt events and renders models; it cannot call
camera, inference, or storage SDKs directly. `main.py` assembles dependencies.

## Responsibilities and ownership

| Component | Layer | Responsibility |
| --- | --- | --- |
| CanvasDocument / CanvasPage / Stroke | Domain | Immutable single-page vector content, geometry and hit testing |
| DrawingSession | Application | Epochs, pen/eraser drafts, clear confirmation and drawing commands |
| CommandManager | Domain | Execute/undo/redo transactions and bounded history |
| GestureRecognitionEngine | Domain | Landmark geometry -> candidates, explicit rejection reasons |
| GestureStateMachine | Domain | Temporal confirmation, hysteresis, pause/rearm, action boundaries |
| CoordinateMapper | Domain | Calibration/mirror/normalized-to-document transforms |
| SmoothingEngine | Domain | Timestamp-aware One Euro filter with reset semantics |
| GestureInput | Application | Enforce packet consumer boundaries, arbitrate hand drafts, issue allowlisted control intents |
| VisionSession | Application | Lifecycle, generation IDs, health, stop/restart policy |
| CameraService | Infrastructure | Device open/read/release, capture timestamps and errors |
| HandTrackingEngine | Infrastructure | MediaPipe Tasks conversion to immutable domain observations |
| ProjectStorage | Infrastructure | Validated versioned JSON, atomic filesystem writes |
| ExportService | Infrastructure | Render snapshots to images through Qt adapter |
| ConfigurationManager | Infrastructure | Validate/store settings; inject immutable snapshots |
| PerformanceMonitor | Application + infrastructure probes | Bounded timing aggregates and resource samples |
| CanvasWidget / WhiteboardWindow / VisionPanel | Presentation | Qt painting, pointer epochs, toolbar, optional camera preview, dialogs and status |

Document mutation and command history have one owner: the GUI thread via application
use cases. Vision owns only its observation/filter/FSM state, never the document.
Renderer uses snapshots/read-only access. Long storage/export work receives a
snapshot; successful completion is returned to UI without shared mutation.

Phase 4 `CanvasWidget` performs logical-pixel aspect fit and calls `DrawingSession`
with accepted points. It clips ink to the page and reuses a bounded DPR-aware raster
for committed strokes, with draft ink drawn above. Pointer capture ends on input
boundaries. The shared `VisionPanel` polls `VisionSession` on the Qt event loop and
owns preview display and delivers validated intent batches to the whiteboard.
No camera or inference code runs on the UI thread.

Phase 5 routes worker intents on the Qt owner thread using the same drawing
session as mouse input. The worker remains independent of UI layout. The owner
checks generation, capture-cutover time, local neutral and target stability. A
domain mode FSM interprets debounced pinch/release cycles captured within the
canvas. The board uses a thumb-index classifier independent of other fingers,
with adaptive position filtering applied to fresh open-index observations.
The worker distinguishes a tracked index outside the ROI from lost tracking.
Crossing the paper edge retires the draft. If the hand remains tracked, the owner
keeps the selected mode and waits for an open index to start an independent draft.
For a brief detection gap or a rejected wrist jump from a sole confidently
matched hand, the worker retains the last trusted observation for wrist and
handedness matching. It publishes `recovering` without a point until neutral
rearm succeeds. The owner finishes the old stroke immediately and retains only
the selected pen mode throughout the bounded wait. The drawing session can round
joins within a hand pen draft. The renderer, eraser and history consume the same
bounded stroke path.
Mouse and local commands retire any gesture epoch before editing. The Clear modal
accepts mouse and keyboard input and keeps the camera preview running. The board
discards hand packets during the modal and requires fresh neutral after it closes.
App deactivation and camera faults retire input. The canvas measures capture return
to Qt paint completion for accepted samples without keeping an image history.

## Execution and bounded transport

Use a **vision subprocess** to contain native camera/SDK hangs. Inside it, one
capture thread owns the camera and a processing thread owns the Hand Landmarker.
They exchange a capacity-one latest-frame mailbox; replacing an unread frame
increments a drop counter. Inference uses CPU `VIDEO` mode with strictly increasing
capture timestamps. Synchronous inference is acceptable inside this worker, never
in the GUI thread. Driver buffering must be measured; buffer-size requests are not
assumed to be honored.

```mermaid
flowchart LR
    Cam[Webcam] --> Capture[Capture thread in vision process]
    Capture --> Frame[Latest frame mailbox: capacity 1]
    Frame --> Infer[Inference -> validate -> classify -> map/filter -> FSM]
    Infer --> Events[Ordered interaction packets: capacity 64]
    Infer --> Preview[Latest preview: capacity 1, max 10 Hz]
    Events --> Control[GUI timer / UIController]
    Preview --> View[Camera preview]
    Mouse[Mouse / keyboard] --> Control
    Control --> Commands[DrawingEngine / CommandManager]
    Commands --> Render[CanvasRenderer]
    Control --> Config[Immutable settings for each worker generation]
    Config --> Infer
```

Each interaction packet contains monotonic sequence/timestamp, session generation,
interaction ID, action phase (begin/update/end/activate/none), normalized pointer,
gesture state, and diagnostic counters. Ordered begin/end events cannot be silently
replaced by later positions. A full event channel latches an overflow fault, ends
the worker interaction, and stops publication until the UI resets the session.
The GUI checks this health latch before applying packets; overflow fails closed.

The board drains bounded work on a precise 8 ms timer. Standalone diagnostics
poll every 16 ms. The GUI rejects packets older than 150 ms or from retired
generations. A gap, stale packet, disconnect, overflow,
or watchdog expiry ends the current interaction and resets/rearms the worker.
Holding a pinch through recovery cannot resume ink. UI dialogs, focus loss, source
changes and settings updates retire the session generation immediately. Protocol
acknowledgment is needed before accepting its replacement. No per-frame Qt signal
queue, unbounded list, polling spin loop, or OS input injection is allowed.

Phase 2 publishes into a fixed 64-slot shared-memory ring with 2 KiB per event,
and a separate latest-preview slot with a 320×240 RGB bound. Diagnostic text and
preview repaints have their own refresh intervals. GUI locks are
nonblocking. The producer can wait at most 5 ms to publish an ordered result.
Timeout or capacity overflow latches a fault. A terminated worker's buffers and
locks are retired. Preview may drop frames and is converted to a detached QImage
before display. Its visibility does not change tracking. See [ADR-012](DECISIONS.md#adr-012--phase-2-vision-transport-and-configuration).

## Boundary contracts

| Contract | Content/invariants |
| --- | --- |
| FramePacket | Owned pixel buffer, width/height, sequence, captured monotonic ns; hardware adapter only |
| HandObservation | 21 finite normalized XYZ tuples, handedness label/score, frame time/ID; no NumPy/SDK object |
| GestureCandidate | Pose, normalized pinch ratio, geometry-valid flag; heuristic score explicitly distinct from SDK confidence |
| InteractionPacket | Ordered action phases, pointer, interaction/session IDs, capture/inference completion timestamps and drop counters |
| CanvasDocument | Document/page/stroke UUIDs, paint order, document-space samples and styles; file schema is planned |
| StoragePort / Clock / CameraPort | Injected implementations supporting fake clock/device and fault-injected storage |

SDK hand-presence/detection thresholds are configured in the adapter. A handedness
score is not a landmark confidence score; do not invent per-landmark confidence
values. Reject malformed output and use temporal/geometry validation separately.

## Interaction sequence

```mermaid
sequenceDiagram
    participant W as Vision worker
    participant U as UIController
    participant D as DrawingEngine
    participant H as CommandManager
    W->>U: Begin(id=17, neutral-rearmed pinch)
    W->>U: Confirmed release, followed by open index
    U->>U: Resolve single pinch after 450 ms
    U->>D: Start draft stroke at the index
    W->>U: Hover(id=17, index point)
    U->>D: Append valid point
    W->>U: Recovering without a pointer
    U->>H: Commit nonempty stroke once
    U->>D: Clear draft and pointer
    W->>W: Reset filter; acquire neutral
    alt Same hand returns with stable neutral within the window
        W->>U: Hover with the fresh index position
        U->>D: Start an independent draft on the paper
    else Expiry, identity change, or camera fault
        W->>U: Lost or session fault
        U->>U: Clear the pen mode
    end
```

If no new packet arrives, the GUI watchdog performs the same end/reset operation.
Repeated `End` is idempotent. Escape explicitly cancels a draft; tracking loss
commits only already validated ink so work is not silently discarded.

## Startup, shutdown and recovery

1. Start UI/config/logging; editing works without a camera or model.
2. User starts camera. Validate local model path/digest; spawn using Windows-safe
   `spawn`, a guarded entry point, and `freeze_support` for packaged builds.
3. Worker opens camera/model. UI shows starting/ready/error and never waits for
   native initialization. Establish a generation handshake before input.
4. Stop/focus loss first ends interaction. On close, process dirty-document prompt
   while the camera stays paused; cancellation does not silently resume gestures.
5. Signal worker stop, release camera and model in `finally`, join cooperatively
   with a 2 s design deadline. If native code remains blocked, terminate only the
   owned vision subprocess, join, and release IPC resources. Never terminate a
   thread in the GUI process. GUI must remain responsive throughout cleanup.
6. Disconnect retries use 0.5/1/2 s bounded waits and a fresh generation; after
   exhaustion require explicit retry. Reset all tracking/filter/FSM state.

## Repository layout and future modules

```text
src/airboard/
  domain/           # canvas, geometry, commands, gestures, mapping, smoothing
  application/      # ports, controllers, vision session, use cases
  infrastructure/   # camera, MediaPipe, transport, storage, export, config
  presentation/     # windows, widgets, renderer, theme, dialogs
  config/           # packaged defaults and schemas
  main.py           # composition root and lifecycle
tests/{unit,integration,e2e,performance,fixtures}/
assets/models/      # setup-provided local model (ignored by Git)
scripts/
benchmarks/
docs/
.github/workflows/
pyproject.toml
```

The model manifest ships in `src/airboard/config/`. Vision fixtures and short baseline
metrics are present. Canvas and document features are introduced in later phases.
See [decisions](DECISIONS.md) for tradeoffs and gates.
