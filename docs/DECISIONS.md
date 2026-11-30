# Architecture decision record

Baseline: 2026-11-29. The user authorized continuation after Phase 0. Original
decisions below retain their phase context; Phase 1 implementation updates follow.

## ADR-012 — Phase 1 executable foundation

Implement real settings/preferences and lifecycle behavior without pretending that
the drawing UI or camera pipeline exists. Use a dedicated FoundationWindow until
Phase 4. Settings are immutable typed values; application owns changes through a
SettingsStore protocol. Strict 64 KiB JSON parsing rejects duplicate/unknown keys,
unsupported versions, booleans-as-integers and nonfinite numbers. Malformed files
remain untouched and block automatic writes. Atomic same-directory replacement
and revision checks preserve old data on ordinary failures/external changes.
Revision checks are optimistic, not a cross-process transactional lock; simultaneous
writers in the tiny check/replace interval remain a known limitation to resolve
before a multi-instance settings workflow is supported.

Diagnostics use an explicit event allowlist and exception class names, avoiding
arbitrary message payloads/traceback values. Rotation is bounded by validated
configuration; a file-open failure is visible and falls back to stderr. Workspace
path checks reject links resolving storage outside the selected root.

## ADR-013 — Reproducible Windows checks

Use three complete SHA-256 locks (bootstrap/runtime/dev), CPython 3.12.6 x64,
setuptools 84.2.1 plus wheel 0.48.0, and `build --no-isolation`. External packages
are installed with hashes; `--no-deps` is used only for the locally built/editable
AirBoard artifact after its dependencies have been installed and checked.

A single Windows CI job runs distinct quality/test/native/build steps, rather than
three repeated cold installs. It still enforces every planned gate, including
separate core/total coverage and a fresh wheel installation. Official GitHub actions
are pinned to inspected immutable commit IDs with contents-read permission. No
camera/model/private data is needed. Hardware/model/performance markers are opt-in.

The first Windows run passed all gates but reported Node 20 action deprecation.
The workflow was updated to official checkout v7.0.1, setup-python v7.1.0 and
upload-artifact v7.0.2 releases, pinned to full commits. Their `action.yml` files
were inspected and declare Node 24. No insecure runtime override is used.

## ADR-001 — Modular layers with explicit ports

Choose domain/application/infrastructure/presentation layers, typed dataclasses and
small injected protocols. Domain has no GUI, CV, array or hardware dependencies.
This enables deterministic tests and isolated SDK upgrades. Avoid a DI framework,
generic event bus or plugin framework until a concrete requirement justifies one.
Consequence: composition and ownership must be explicit; enforce dependency imports.

## ADR-002 — CPython 3.12 x64 candidate baseline

The actual host has Python 3.12.6 x64. Official SDK metadata/documentation supports
this interpreter family, and a binary-only dry-run resolved the proposed dependency
set on this host. Use 3.12 for the Phase 1 first install and CI. Runtime imports,
Qt startup, model loading and package compatibility remain unverified. A supported
newer patch can be adopted after installation approval/setup and rerunning gates;
do not change the machine's interpreter silently or claim other versions tested.

## ADR-003 — One OpenCV package, minimal Qt distribution

MediaPipe 1.2.3 declares `opencv-contrib-python`; choose it exclusively instead of
co-installing `opencv-python` or headless variants sharing `cv2`. Choose
`PySide6-Essentials` (imports still use `PySide6`) for QtCore/QtGui/QtWidgets rather
than pulling unused WebEngine/PDF/Addons. Upstream required transitive packages
remain visible in resolver evidence; do not remove them via `--no-deps` tricks.
Direct version candidates are in DEPENDENCIES. No extra filter package is needed.

## ADR-004 — MediaPipe Tasks, local model, CPU baseline

Use Hand Landmarker Tasks API, not legacy `mp.solutions.hands`. Use ordered `VIDEO`
inference in a background worker after latest-frame sampling. This gives explicit
timestamps and deterministic sequencing without stacking another async callback
queue. `LIVE_STREAM` is a future alternative only if measured benefits justify it.
Record pinned model origin/version, SHA-256 and license in a manifest in Phase 2;
model setup is explicit, and runtime must work without downloads. Privacy review
must investigate the upstream metrics notice; local input processing alone does
not prove zero networking. Do not claim telemetry disabled before verifying it.

## ADR-005 — Isolated vision process and fail-closed channels

A plain QThread cannot safely recover an indefinitely blocked native camera call.
Use one vision process, with internal capture/processing threads and bounded
transport. UI owns document/history and stays responsive. The process can be
terminated after cooperative cleanup times out. Cost: Windows spawn/IPC/packaging
complexity and copies. Validate early with fake blocked camera and packaged smoke.
Do not add shared memory until profiling justifies it. Lost events/overflow/stale
data invalidate interaction, rather than guessing continuity.

## ADR-006 — Gesture FSM, neutral rearm and contextual pinch

Scale-independent pose geometry plus temporal gates/hysteresis choose gestures.
Raw thumb-index proximity cannot distinguish a fist. Entry is debounced; loss and
release end interaction immediately. Fresh neutral is mandatory after recovery.
Pinch means ink on canvas or one activation on UI, never both. Use bounded ordered
action packets and generation IDs to preserve these rules across process delays.
Default MVP mappings are fixed; validated customization follows in Phase 6.

## ADR-007 — Vector document and transactional commands

Use strokes/shapes as objects, not a destructive raster bitmap. One user action
creates one undoable transaction. Whole-object eraser is the explicit MVP scope;
partial stroke erasing is deferred unless user testing calls for it. Selection,
transforms and persistence build on stable IDs/document coordinates. History is
bounded by count and estimated bytes. Tradeoff: segment hit-testing and rendering
need profiling for long documents.

## ADR-008 — Qt Widgets UI and safe fallback

Use Qt Widgets/QPainter for desktop-native controls, predictable testing and low
packaging overhead. Keep all Qt widget access on the GUI thread. Mouse/keyboard
must work with no camera/model; camera starts explicitly. Input arbitration and
focus/dialog boundaries prevent accidental drawing. Light/dark is UI preference,
separate from page background and stored ink colors.

## ADR-009 — Versioned JSON and atomic file operations

Use bounded, validated UTF-8 JSON rather than pickle or executable object graphs.
Load into a candidate model before replacement; save using same-directory temporary
file/atomic replace. Keep prior data on error; explicit overwrite/dirty prompts.
Export renders a model snapshot without preview or cursor. Phase 6 implements
these features; Phase 0 specifies their contracts only.

## ADR-010 — Phase 0 is documentation, not an application scaffold

Do not add fake implementations, empty tests, `.venv`, packaging metadata or CI
jobs that claim to test absent code. Create source/tooling/CI in Phase 1 after
architecture review. Phase 0 validates documents, environment, resolution and
repository delivery. No application coverage, lint/type pass, benchmark or release
claim is appropriate yet. GitHub is private; use the authenticated login as owner,
not the independently configured Git author name.

## ADR-011 — Deferred overlay and recognition

Retain advanced requirements in the roadmap. Overlay needs a verified emergency
shortcut across app focus and reliable exit before it can ship. It annotates above
other windows, not their source documents. Two-hand controls and shape correction
must preserve transactional undo and loss behavior. OCR requires feasibility and
license/size/accuracy evidence; no speculative AI dependencies are added now.

## ADR-012 — Phase 2 vision transport and configuration

Use fixed shared memory for the process boundary. Ordered interaction messages are
bounded JSON in 64 fixed slots. Preview uses a separate 230,400-byte RGB slot.
This allows the GUI to try-lock and copy bounded data without ever waiting for a
partial pipe read if the process exits mid-write. The capture thread's latest-frame
mailbox has capacity one. Its replaced frames are counted. An ordered ring timeout
or overflow latches a fault before further publication. The consumer retires the
generation and locally ends any previously accepted interaction. The design targets
Windows x64. Spawn serializes trusted bootstrap arguments through Python's process
machinery, while runtime packets use non-executable JSON and fixed pixel buffers.

Each generation gets immutable camera and vision settings. The diagnostics UI
applies camera changes between starts. It takes a new configuration snapshot on
application launch without adding a live settings queue or changing the existing
Foundation settings schema. Camera acquisition uses DirectShow. Backend comparison
and driver buffering need physical hardware trials. The first valid packet with the
expected generation/sequence is the readiness handshake. Capture age uses Windows
high-resolution monotonic `perf_counter_ns` across processes.

Use the upstream full FP16 model pinned at version 1 and verify its digest before
creating the MediaPipe CPU VIDEO graph. Setup is explicit. The binary is excluded
from Git and the current wheel. Offline egress auditing and final license packaging
remain later gates. See [VISION](VISION.md) and [PERFORMANCE](PERFORMANCE.md).

## ADR-014 — Phase 3 drawing transactions and limits

Keep a single active page as an immutable vector snapshot. `DrawingSession` owns
the mutable draft and issues a fresh epoch on each begin. Input loss commits the
last accepted samples through `finish`; cancellation discards the draft. Page
edges end input rather than clamping or adding unobserved geometry. A phase-specific
Qt controller or live gesture router can use this application contract later.

Eraser hit testing uses squared distance between the swept pointer segment and
the stroke path, including endpoint caps, dots and the ink radius. Precompute the
sweep bounds and cache stroke bounds to avoid unnecessary segment checks. Erasing
and confirmed clear share a removal command that records original indices and
stroke references. Undo reconstructs paint order in one pass. Phase 3 stores
point and style values in document units independently of preview/Qt transforms.

Count undo and redo together using the 200-edit and 64 MiB estimated payload
budgets. A command too large to retain is rejected before changing committed
state. The additional 350,000-point single-page cap keeps a worst-case full-page
clear within the default estimate even with 50,000 strokes. Both revision-based
dirty state and limited-history status are exposed for UI use. The drawing engine
does not need an external library. See [DRAWING](DRAWING.md) for the API and bounds.

## ADR-015 — Phase 4 docked controls and bounded raster painting

The Qt whiteboard is the default entry point. Keep Foundation and diagnostics as
explicit CLI modes. Use docked toolbar and camera panel layouts with independent
hit regions. `CanvasWidget` converts logical pixels to document points and calls
the single-owner drawing session. End mouse drafts on page exit, focus loss, grab
loss, resize, or opening a modal dialog. Modal Clear requires the one-use request
issued by the engine. Dirty close requires explicit discard while persistence is
pending. Settings theme changes go through the existing atomic settings store.

Use an aspect-fitted, DPR-aware raster of up to 16 million backing pixels for
committed ink. Draw a pen draft separately. Append a newly committed stroke into
the cached raster. For small changes, clear a padded dirty rectangle and repaint
intersecting strokes in paint order. Rebuild for broad edits, geometry changes or
unsupported comparisons. Very large surfaces use direct clipped drawing rather
than allocating an oversized backing image. Rendered-pixel tests compare the
local update against an equivalent full repaint.

Share one `VisionPanel` implementation between whiteboard and standalone
diagnostics. Model and camera failures affect only preview. Qt polls the worker
asynchronously, and no vision packet mutates the document during Phase 4.
Renderer performance and remaining dense rebuild costs are recorded in
[PERFORMANCE](PERFORMANCE.md#phase-4-qt-rendering-baseline).

## ADR-016 — Phase 5 owner-side routing and confirmation

Keep the existing camera worker protocol and geometric FSM. Use `GestureInput`
on the Qt owner thread for local neutral rearm, ownership, and target dwell.
The normalized ROI maps to a canvas region, a gap, and a toolbar strip. Preview
draws the same region dividers before mirroring. Toolkit hit testing only selects
an allowlisted, enabled control. A left mouse press interrupts a hand draft before
the widget handles the event. Input and layout changes add a capture-time cutover,
and stale/retired packets cannot display a cursor or resume an edit.

Clear uses an asynchronous owned Qt modal and a single-use request. The initial
gesture-enabled version required neutral, cooldown and a fresh pinch for
confirmation. The camera preview continued in Clear and stopped for other
modals. Release, focus loss, watchdog and process faults commit accepted samples
once. Escape can cancel an active draft. Keep keyboard commands local to Qt.

Collect capture/inference/poll/paint measurements independently. The webcam
probe stores aggregate counters and one socket snapshot. The benchmark with
generated hands exercises real worker IPC, Qt and canvas commands. Neither is
evidence of correct human gestures or a disconnected-network trial.

Use metric landmarks for finger articulation and image-space depth for pinch
contact. In public model samples metric pinch estimates separated touching
fingertips, and projected palm span was too narrow on oblique hands. Permit up to
200 ms of uncertain pose during a tracked hand's idle transition, while restarting
the entry gate. Hand loss, invalid targets and incompatible active poses still
end input immediately. The initial gesture-enabled Clear modal checked Qt's
active modal widget since Windows can report the owner as the active window.
[QMessageBox options](https://doc.qt.io/qt-6/qmessagebox.html#Option-enum)

Operator feedback replaced hold-to-draw and palm erasing with release-based
canvas modes. The worker confirms a tracked release and keeps existing loss
boundaries. The GUI-owned input consumer applies the domain mode FSM to stable
canvas pinches. Starting the single-pinch action after the double-pinch window
prevents a temporary pen stroke when the user's command is to erase. Canvas
gestures select their own mode. Toolbar selections keep their mouse and one-shot
gesture behavior.

After the operator confirmed the pinch toggles and reported motion lag, the
board adopted a thumb-index classifier. The standalone diagnostics retain
full-hand pose recognition. A rejected pinch suspends samples briefly and keeps
the active draft. Normalized speed selects a shared adaptive cutoff for both
axes. The board uses a precise 8 ms Qt poll and refreshes diagnostics separately.
Generated motion replay showed no p95 benefit from polling at 4 ms.
[One Euro paper](https://direction.bordeaux.inria.fr/~roussel/publications/2012-CHI-one-euro-filter.pdf)
and [Qt timer behavior](https://doc.qt.io/qt-6/qtimer.html#accuracy-and-timer-resolution).

The next operator trial found that quick turns could drop the mode. Keep
pointing separate from pinch validity so foreshortening cannot look like a pause
command. Apply the larger wrist travel allowance only to consecutive exclusive
and confidently matched hands. A camera ROI exit and an actual tracking loss now
produce distinct states. Returning to the paper with the same tracked hand
opens a separate edit in the selected mode. For large measured steps, retain
filter responsiveness through signed velocity reversals.

Operator feedback also requested automatic pen recovery after a brief detection
gap. Commit the old edit on the first missing frame. An exclusive, confidently
matched hand can rearm on fresh neutral within one second. The Qt consumer keeps the
selected pen mode, clears pending input, and creates a new drawing epoch when
the pointer is back on the paper. The eraser and incomplete commands retire
immediately. Stale capture, identity changes, expired recovery and source
boundaries retain the normal rearm and activation requirement.

The operator found the Clear target hard to reach at the edge of the camera
region. Keep the double-pinch eraser for individual strokes and reserve
whole-board Clear for mouse and keyboard confirmation. Remove Clear and its
dialog buttons from the gesture allowlist. Opening the dialog commits accepted
samples and blocks hand input. The preview can continue in the foreground, and
closing the dialog invalidates queued packets before fresh neutral rearm.

The next webcam trial confirmed pen recovery after leaving the camera frame
briefly. The operator still reported rare dropouts during fast in-frame turns
and visible corners in some paths. Replay reproduced a possible dropout source:
a single same-label wrist jump beyond the accepted distance retired the pen
mode. Reject that position and reuse bounded pen recovery with the last trusted
wrist. Fresh neutral, ordinary recovery distance, handedness, ambiguity and
capture cutovers still apply.

Round shallow and right-angle joins in hand pen drafts with a short quadratic
approximation. The next valid sample only revises the preceding join, so the tip
advances on the current sample. The trim is limited by both adjacent segments
and 1.5% of the shorter page dimension. Straight joins, reversals and samples
near the point budget retain their sampled geometry. Storing the rounded points
in the draft keeps the visible and erasable paths consistent through commit,
Undo and Redo.

## Phase 5 acceptance decision

On 2026-11-30 the operator accepted Phase 5 based on the available manual webcam
trial, offline use, controlled SDK network checks and software latency. The
physical measurement from fingertip movement to the visible stroke remains
unmeasured. Carry it into the planned Phase 7 hardware and performance QA.
[Acceptance record](MVP_ACCEPTANCE.md)

## ADR-017 — Phase 6 projects and raster export

Keep ordered pages and object outlines in the immutable document. Version 1
stores page IDs, names and dimensions alongside ordered typed outlines. It
limits projects to 64 MiB, 64 pages, 50,000 objects and 700,000 points. Strict
schema validation completes before a candidate can reach the drawing session.

The file menu dispatches one immutable snapshot to a bounded worker. The owner
thread associates successful writes with their captured document revision.
Guard replacement using file identity and modification attributes and create
new targets with an atomic no-clobber operation. Keep the previous file in place
while writing and flushing a same-directory temporary file. Qt image export and
the live canvas share vector painting. Export applies the requested scale and
background to a committed page without accessing the canvas widget.

## ADR-018 — Editable outlines and shape suggestions

Use the same ordered, typed outline for project storage, hit testing, painting
and export. Preview movement and resizing from the original outline, then apply
one replacement command using the same object identity and paint position.
Recognize clear line, rectangle and ellipse candidates on explicit request.
Show a preview and keep the original until the operator confirms replacement.

## ADR-019 — Pinch preferences and two-hand viewport ownership

Read older settings with the default bindings. Validate and save the pair of
actions together, then end active input before using the changed mapping.
Two-hand navigation is opt-in. The vision worker requires distinct confident
wrist identities and debounced open/contact observations. It publishes ordered
pair state through the existing bounded ring and retires one-hand ownership.
The Qt consumer requires fresh pair readiness after an input cutover and
updates the viewport without changing document geometry or undo history.

## ADR-020 — Full-screen presentation and deferred desktop overlay

Use Qt full screen for presenting the active board with its drawing tools.
Always offer Escape and a visible exit, and restore the previous normal or
maximized window when leaving. On 2026-11-30 the operator accepted the Phase 6
scope after confirming two-hand tracking, stopping after release or loss of one
hand, and open-hand rearm on return. The operator deferred desktop overlay to
later work. ADR-011 still requires reliable emergency exit across application
focus, a visible exit, immediate control recovery and manual desktop validation
before activation.

## ADR-021 — Clip direct vector drawing to the visible stage

Keep full-resolution vector drawing when a zoomed raster exceeds the cache
limit. Intersect the page clip with the caller's clip and cull outlines using
their painted bounds and a margin for antialiasing. Exports and cache creation
continue to render the whole requested page. See
[Performance](PERFORMANCE.md#phase-7-high-zoom-redraw) for the measured case.

## ADR-022 — Phase 7 closure and deferred hardware checks

On 2026-11-30 the operator accepted Phase 7 using the regression, stress,
software latency, live capture, and privacy evidence already collected.
Carry the optical hand-to-display measurement and the remaining real webcam
cases into later hardware validation. Record their status as unmeasured or
not run. Earlier functional webcam trials and automated failure simulations
retain their original scope. Desktop overlay and its safety validation remain
deferred under ADR-020. Phase 8 remains a separate milestone.
[Progress](PROGRESS.md#phase-7-complete-within-accepted-scope) ·
[Webcam checks](TESTING.md#phase-7-webcam-checks)

## ADR-023 — Portable Windows package and isolated package validation

Build an onedir PyInstaller bundle with separate native libraries and a pinned
hand model. Keep per-user writes in Windows Local AppData and resolve the
frozen model independently of the launch directory or selected data folder.
Dispatch multiprocessing arguments before importing the application.

The build produces an exact file inventory, upstream notices, a ZIP and its
SHA-256 checksum. Automated frozen smoke covers the spawned CPU worker and
offline file workflow. Verify the candidate separately on a clean disconnected
Windows client. A release needs actual hardware and redistribution evidence
under the [release checklist](RELEASE.md).

Collect only the Qt plugins used by the whiteboard and rely on DirectShow
for camera capture. The supported Windows 11 platform supplies its Universal
CRT. Keep Qt and the PySide/Shiboken bindings as replaceable files for LGPL
distribution. The [redistribution audit](WINDOWS-REDISTRIBUTION.md) records
the exact source mapping and the outstanding app-local runtime obligations.

## Open risks and decision triggers

| Item | Next evidence | Owner/gate |
| --- | --- | --- |
| New SDK/native ABI behavior on current pins | Clean .venv install, pip check, imports, Qt smoke | Foundation / Phase 1 |
| SDK metrics behavior and disable mechanism | Windows ETW confirmed egress in MediaPipe 1.2.3. Pin 0.10.33 after compatible real-model replay and repeat ETW with zero observed SDK network events. Repeat the audit when changing the SDK pin. [MVP acceptance](MVP_ACCEPTANCE.md#offline-and-privacy-assessment) | CV/privacy / Phase 5 |
| Hand model provenance/license/digest | Verified upstream bytes/license and CPU VIDEO smoke in Phase 2 | CV / completed Phase 2 |
| Driver buffering and blocked release | Spawned hang test passed. Real backend trials remain pending | Infrastructure / Phase 5 |
| Gesture thresholds and hand-label interpretation | Synthetic rotation/aspect tests plus manual each-hand trials | CV/UX / Phase 5 |
| Process overhead vs latency budget | Phase 7 software timing met the replay target and the fixed-workload stress run passed. Physical hand-to-display latency remains unmeasured. | Deferred hardware validation |
| Real webcam behavior | Run the deferred physical unplug/replug, device contention, low-light and remaining live gesture cases. | Deferred hardware validation |
| Canvas rendering and eraser scaling | Phase 7 measured high-zoom redraw and fixed-workload stress. Dense full rebuilds and physical display timing need further evidence. | Deferred performance validation |
| Qt/model redistribution and frozen runtime | License inventory, collected resources, clean Windows VM | Release / Phase 8 |
| Overlay across apps and DPI | Shortcut registration failure and multi-monitor manual checklist | Deferred desktop overlay |

References: [MediaPipe Python setup](https://developers.google.com/edge/mediapipe/solutions/setup_python),
[Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python),
[OpenCV package guidance](https://pypi.org/project/opencv-python/),
[Qt Essentials](https://pypi.org/project/PySide6-Essentials/6.12.0/),
[MediaPipe package/privacy notice](https://pypi.org/project/mediapipe/1.2.3/).
