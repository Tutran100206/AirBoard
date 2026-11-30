# Product requirements

The operator accepted the MVP, the Phase 6 whiteboard expansion and the
available Phase 7 QA evidence.
See [PROGRESS](PROGRESS.md) for dates and verification evidence.

## Product and users

**AirBoard — AI-Powered Touchless Interactive Whiteboard**

Slogan: **Your hand is your pen.**

Enable teachers, presenters, and individual learners to sketch or annotate ideas
using an ordinary webcam and hand gestures on Windows. The primary scenario is
standing near a display without a stylus. Mouse and keyboard offer equal access
when tracking is unavailable, tiring, or inconvenient.

Typical journey: launch in mouse mode -> explicitly start/select camera -> see
tracking and calibration feedback -> pinch and release to draw with the index
-> pinch to stop -> double pinch to enter or leave erasing -> undo a mistake
-> pause with fist or keyboard. Export
and reopening saved boards join this journey after the MVP is stable.

## Scope and milestones

| Delivery | Included |
| --- | --- |
| Phase 0 | Architecture, requirements, environment evidence, private repository |
| MVP, end of Phase 5 | Single page; freehand/handwriting as ink; whole-object eraser; undo/redo; confirmed clear; colors/width; one active hand; 21 landmarks; left/right labels; camera selection, mirror, rectangular calibration, smoothing, loss recovery; preview, status, settings, light/dark UI; mouse/keyboard fallback |
| Phase 6 product expansion | Line, rectangle, ellipse, arrow, selection/move/resize, zoom/pan, multiple pages, save/load, PNG/JPEG export, customizable mappings, shape correction, two-hand gestures and full-screen presentation |
| Deferred desktop overlay | Transparent desktop annotation with safe exit, verified before activation |
| Conditional research | Offline handwriting-to-text recognition after feasibility/size/accuracy assessment |
| Excluded | Paid AI APIs, cloud inference, collaboration accounts, recording by default, mobile/web clients, arbitrary desktop automation |

The MVP eraser removes complete hit objects as undoable operations. Pixel/partial
stroke erasing is not implied; revisit if real user testing requires it. Gesture
ink and mouse ink share the same command path. Gestures interact only with the
AirBoard canvas and its controls; they do not inject system mouse clicks.

## Acceptance and outcomes

- End-to-end offline drawing and undo work with a local model and no connection.
- Hand loss never joins separated strokes or leaves erasing/drawing active.
- A held confirmation gesture activates a control once; destructive actions need
  a separate confirmation interaction. Camera errors leave mouse input usable.
- Users can tell whether AirBoard is drawing, erasing, paused, acquiring, or lost.
- Target >=30 tracking FPS on capable hardware and steady-state motion-to-render
  latency <100 ms. [Performance](PERFORMANCE.md) records measured software
  results and the deferred optical trial.
- Phase 5 requires automated end-to-end evidence and an initial manual webcam
  acceptance pass. Phase 7 closed with the verified software and webcam
  evidence. The operator deferred the remaining live trials.
- Release additionally requires reliable persistence/export, bounded memory,
  packaged offline resources, clean-machine tests, and safe overlay exit.

See [SRS](SRS.md) for measurable checks and [roadmap](ROADMAP.md) for exit gates.

## Technical and usability risks

| Risk | Mitigation and acceptance owner |
| --- | --- |
| Pinch conflicts with fist or pointing | Finger geometry, explicit precedence, hysteresis, neutral rearm; CV/FSM tests |
| Low light/occlusion, hand identity swaps | Fail closed, immediate end on observed loss, new interaction epoch; CV + hardware QA |
| Camera driver blocks on read/release | Isolated vision process, bounded shutdown and restart; infrastructure + QA |
| Jitter versus filtering/debounce lag | Adjustable normalized-space filter; report steady-state and activation latency separately |
| Accidental erasing or confirmation | Two debounced pinch-release cycles for eraser mode, visible tool state, undo and fresh clear confirmation |
| API/ABI changes and duplicate cv2 wheels | Exact candidate versions, resolver evidence, Phase 1 import/pip checks |
| SDK telemetry or missing model resource | Verify/disable metrics as needed, no runtime fetch, network-disabled acceptance |
| Packaging/licensing and model redistribution | License inventory and model digest before packaging; clean-machine gate |
| Fatigue, reach limits, small targets | 48-DIP controls, adjustable active region, keyboard/mouse parity |

No usage analytics, videos, or personal data are needed to evaluate these outcomes.
