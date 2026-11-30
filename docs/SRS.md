# Software requirements specification

The MVP, Phase 6 whiteboard expansion and scoped Phase 7 QA have been accepted.
See [PROGRESS](PROGRESS.md) for verification evidence. Requirement IDs are stable.
M = MVP/Phase 5, E = expansion/Phase 6, R = release/Phase 8.

## Functional requirements and acceptance

| ID | Delivery | Requirement and acceptance oracle | Verification |
| --- | --- | --- | --- |
| CV-01 | M | Explicit start/stop and camera selection; missing/busy device produces actionable error without disabling mouse drawing | Fake-camera integration; manual busy-device test |
| CV-02 | M | Local Hand Landmarker outputs exactly 21 finite landmarks per accepted hand and handedness metadata; malformed observations cannot mutate canvas | Synthetic unit tests; model/hardware smoke |
| CV-03 | M | Mirror applied once; camera preview and cursor agree. Calibration maps the selected rectangle to canvas bounds; points outside active region cannot start ink | Corner/center/aspect/DPI unit tests; manual mirror check |
| CV-04 | M | Lock one active hand by configured preference and continuity; never switch controllers during an active interaction | Two-hand/crossing/loss sequences |
| CV-05 | M | First observed absent/invalid active hand ends the stroke. An active pen can resume in a separate stroke after a brief matched-hand recovery and stable neutral. Other losses require fresh activation. | Integration sequences with separate stroke IDs, recovery expiry and identity changes |
| CV-06 | M | Stalled frames/inference older than 150 ms force end at the next UI watchdog tick, target <=25 ms scheduling overhead on responsive host | Injected clock; stalled-worker E2E |
| CV-07 | M | Device disconnect stops input and shows recovery; retries use bounded backoff (0.5/1/2 s), then explicit retry | Fake camera exception sequence; manual unplug |
| CV-08 | M | Show capture/inference/render FPS, processing time, and tracking/camera state separately | Timer/metric tests; UI inspection |
| GE-01 | M | Thumb and index control the hand mode independently of the remaining fingers and pointer orientation. A single pinch and release toggles drawing. A double pinch and release toggles erasing. | Geometry, timestamped FSM sequences and Qt replay |
| GE-02 | M | Entry requires >=3 consecutive valid observations plus its elapsed-time gate; noisy single-frame activation cannot change content | Variable-FPS and boundary tests |
| GE-03 | M | Held pinch produces one allowlisted toolbar activation. A new command needs neutral release and cooldown. Clear uses mouse or keyboard input, and its dialog blocks all hand input until fresh neutral after closing. | Hold/release and modal input regression |
| GE-04 | E | Settings allow validated mapping changes; conflicting mappings rejected; reset defaults; changes end active interaction | Config and UI tests |
| DR-01 | M | Freehand/handwriting ink follows the active pointer; release/loss creates one undoable completed stroke; single-point marks render | Model/renderer and end-to-end drawing tests |
| DR-02 | M | Palette and width affect new strokes; eraser removes hit objects only; drag erasing is one undoable transaction | Hit-test and command tests |
| DR-03 | M | Undo/redo restore exact model state; new edit clears redo; clear requires explicit confirmation and remains undoable | Command round-trip tests; dialog E2E |
| DR-04 | E | Draw line, rectangle, circle/ellipse, arrow; degenerate gestures do not create corrupt geometry | Geometry and renderer tests |
| DR-05 | E | Select topmost hit object; move/resize via handles; one edit transaction per drag; cancel restores original | Transform and hit-order tests |
| DR-06 | E | Cursor-anchored zoom and pan preserve document geometry; hit tests use inverse view transform | Round-trip transform and UI tests |
| DR-07 | E | Add/switch/reorder/delete pages; at least one page remains; destructive deletion confirms; history restores affected page context | Multi-page command tests |
| ST-01 | E | Versioned JSON project round-trips objects/pages; reject invalid schemas/nonfinite coordinates/oversized inputs; failed load leaves current document untouched | Serialization and hostile/corrupt fixture tests |
| ST-02 | E | Atomic save preserves prior file on failure; dirty prompt on new/open/close; user explicitly chooses overwrites | Fault-injected storage + E2E |
| ST-03 | E | PNG/JPEG export matches selected page bounds/scale; JPEG flattened to chosen background; export never includes preview | Pixel/dimension tests and manual inspection |
| UI-01 | M | Large canvas, floating toolbar, hideable camera preview, gesture/status feedback, palette, size, undo/redo, settings, light/dark | pytest-qt; keyboard/DPI/manual contrast audit |
| UI-02 | M | Mouse/keyboard can draw, erase, undo/redo, clear, select tools, pause and exit without camera/model; keys follow DESIGN | Camera-off E2E |
| UI-03 | M | Menus, dialogs, focus loss, calibration and device/settings changes end interactions; moving over controls never inks beneath them | Focus/pointer-route integration tests |
| AD-01 | E | Shape recognition proposes reversible correction with visible accept/cancel; ambiguous input preserves original ink | Synthetic shape and command tests |
| AD-02 | E | Two-hand interaction requires distinct stable controllers. Loss or release of either stops the transform. Both hands must open before a new pinch can restart it. | Crossing/occlusion gesture sequences and the operator webcam trial |
| AD-03 | E for presentation, deferred for overlay | Escape and a visible control exit presentation or overlay. The overlay emergency shortcut also restores control when another application has focus. | Native Windows Qt for presentation. Manual desktop, PowerPoint, PDF and browser checks for overlay. |
| AD-04 | Research | Evaluate offline handwriting recognition accuracy, model size, supported languages, and licensing before deciding inclusion | Feasibility report, no present commitment |

## Nonfunctional requirements

| ID | Requirement | Gate |
| --- | --- | --- |
| NF-01 | Domain standard-library only; dependency direction enforced; no hardware/GUI import needed for domain tests | Import boundary checks from Phase 1 |
| NF-02 | Capture/CV off UI thread; bounded channels; stale results rejected; no busy waiting | Worker tests and performance profiling |
| NF-03 | >=30 inference FPS if hardware permits; steady-state p95 software motion pipeline <100 ms target; measure activation and physical latency separately | PERFORMANCE protocol, never substitute target for result |
| NF-04 | 60-minute fixed-workload stress run has no sustained unbounded memory/queue growth; investigate >10% post-warmup RSS growth under constant document/history size | Phase 7 benchmark |
| NF-05 | >=90% domain/core and >=80% overall testable source coverage; justified exclusions only | Separate CI coverage reports |
| NF-06 | Offline operation after resource setup; no image upload/recording by default; SDK network behavior assessed | Network-disabled hardware/package acceptance |
| NF-07 | Error logs are bounded/rotating, contain no frames or credentials; clear errors and bounded shutdown | Logging/resource tests; privacy inspection |
| NF-08 | Windows 11 x64 primary validation platform; Python 3.12 candidate; standalone EXE works without Python installed | Phase 8 clean Windows VM |
| NF-09 | Development files/resources remain within workspace; dependency versions/digests reproducible | Repository/config checks |
| NF-10 | Private GitHub; CI push/PR quality gates from Phase 1; no secrets/private data in Git | Diff/security review and Actions verification |

## Interfaces and constraints

- No stable external API in v1. Internal DTOs/contracts are specified in ARCHITECTURE.
- Camera frames are in-memory BGR buffers with monotonic capture timestamps.
  Raw unmirrored pixels feed inference; presentation/mapping share one mirror flag.
- Coordinate space: normalized camera -> calibrated workspace -> document units;
  UI display uses device-independent pixels with explicit view transform.
- Initial configurable file limits: 20 MiB JSON, 100 pages, 50,000 objects,
  1,000,000 points total; validate before replacing any open document. Reassess via
  benchmarks before release. These are design defaults, not measured capacities.
- Default interaction thresholds are starting parameters in GESTURES, not proven
  universal thresholds. Keep them in validated configuration, not magic constants.
- Camera and SDK errors do not block editing. Preserve existing canvas state and
  make restart explicit after repeated device failures.

Phase 1 evidence: NF-01 import boundaries are tested. NF-05 coverage gates apply
to implemented source. Configuration, bounded logging, workspace containment and
hash-checked installs cover the foundation portions of NF-07/NF-09. Windows CI
implements NF-10 quality automation. None of these establish camera cleanup,
gesture reliability, project persistence, the full UI or release acceptance.
See FOUNDATION and PROGRESS for executed results and actual CI status.

Phase 2 evidence covers CV camera controls, local Hand Landmarker loading, normalized
ROI/mirror mapping, conservative hand selection, neutral rearm, preview, bounded
transport and worker recovery. Coverage, generated-input timings and remaining
hardware/privacy gates are listed in [PROGRESS](PROGRESS.md) and [VISION](VISION.md).

Phase 3 provides model-level evidence for DR-01–03. Tests cover styles and dots,
swept erasing, confirmed clear, exact Undo/Redo, and edit bounds. A synthetic
vision replay exercises loss and separates strokes. Rendering and user input
acceptance remain in Phases 4–5. See [DRAWING](DRAWING.md).

Phase 4 provides camera-off Qt evidence for DR-01–03 and UI-01–03, covering
mouse strokes, eraser, shortcut history, confirmed clear, themes, preview,
focus and dialog handling. Live gesture routing, physical webcam and MVP
acceptance are tracked in Phase 5. See [WHITEBOARD](WHITEBOARD.md).

Phase 5 routes pinch and release observations to the Qt board, including neutral rearm,
continuous input boundaries, explicit pause, and hand-input suppression during the
mouse or keyboard Clear confirmation.
The physical camera/SDK probe and deterministic draw replay are recorded in
[MVP acceptance](MVP_ACCEPTANCE.md). The operator confirmed the hand-motion retest.
The SDK network assessment found outbound metrics in the former 1.2.3 wheel.
A repeat with the pinned 0.10.33 wheel recorded zero SDK network events.
The operator accepted Phase 5 with the separate physical latency measurement
deferred. Phase 7 verified the software latency and stress workloads for
NF-03 and NF-04. The physical timing and remaining live webcam checks were
deferred at Phase 7 closure. [Closure decision](DECISIONS.md#adr-022--phase-7-closure-and-deferred-hardware-checks)
