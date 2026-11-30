# Development roadmap and exit gates

As of 2026-11-30, Phases 0–7 are complete within their accepted scopes.
The operator accepted the MVP based on the webcam trial, software latency,
offline use and SDK network evidence.
Phase 6 adds board files, export, object editing, gesture preferences,
two-hand viewport control and full-screen presentation. The operator verified
two-hand navigation with a real webcam and deferred desktop overlay to later
work. Overlay still requires verified emergency exit before activation.
The operator accepted Phase 7 using software regression, the 60-minute stress
run, privacy checks and webcam software timing. Physical latency and the unrun
webcam cases are deferred to later hardware validation under
[ADR-022](DECISIONS.md#adr-022--phase-7-closure-and-deferred-hardware-checks).
Phase 8 has a built Windows candidate, passing build-host smoke and an operator
webcam trial with Wi-Fi disabled. The clean Windows client run is deferred.
The redistribution audit narrowed the release blockers to the remaining
native runtime evidence and source delivery.
[Windows package checks](RELEASE.md) · [Redistribution review](WINDOWS-REDISTRIBUTION.md)
[Progress](PROGRESS.md) · [MVP acceptance](MVP_ACCEPTANCE.md)

| Phase | Deliverables | Exit criteria |
| --- | --- | --- |
| 0 — Requirements & architecture | Workspace/tool audit, private GitHub, AGENTS, PRD/SRS/design/FSM/data flow, dependency evidence, risk/test plans | Required documents internally consistent; local checks pass; commit/push and private/main verified; actual limitations reported; stop for user review |
| 1 — Foundation | Real source/test structure, workspace .venv, pyproject and hashed locks, bootstrap/config/logging, tooling, Actions | Fresh install/import and pip check pass; Qt smoke and config/log tests pass; lint/types/format/build pass; CI green; no model/camera required |
| 2 — Vision | Capture/tracker adapters, worker lifecycle, DTOs, mapping/filter/classifier/FSM, preview pipeline instrumentation | Synthetic pipeline/loss/overflow/cleanup tests pass; local model provenance/digest recorded; real SDK smoke exercised; controlled baseline timings recorded; hardware dependency clearly reported |
| 3 — Drawing | Model, ink, eraser, styles, bounded commands/history | Semantic geometry/hit tests and exact undo/redo round-trips pass; no domain GUI/CV imports; relevant coverage gates pass |
| 4 — UI | Qt window/canvas/toolbar/preview/settings/themes, status, mouse/keyboard fallback | Camera-off E2E, focus/target routing, dialog and DPI/accessibility checks pass; responsiveness verified; no vision work on UI thread |
| 5 — Integration/MVP | Real-time gesture drawing, health/recovery/arbitration, robust close, integrated offline flow | Synthetic E2E and core regression green; initial manual webcam acceptance passes; software latency measured; offline/privacy gate assessed; known severe issues resolved; commit/push/CI verified |
| 6 — Advanced features | Shapes, object editing, zoom/pan, pages, save/load/export, mapping customization, reversible recognition, two-hand controls and full-screen presentation | Verified increments, documentation, commits and operator webcam acceptance for zoom/pan and either-hand loss |
| 7 — QA | Regression, profiling, optimization, stress, security/privacy review and available webcam measurements | >=90% core and >=80% total measured coverage, critical regressions resolved, memory and software latency results recorded, and deferred hardware checks documented at operator acceptance |
| 8 — Release | PyInstaller Windows build, model/resources/licenses, guide, changelog, release tag | Standalone clean Windows validation without Python/network; complete resource/license inventory; no open release blockers; only then tag AirBoard v1.0.0 |
| Deferred — Hardware validation | Optical latency and the unrun real webcam cases listed in [Testing](TESTING.md#phase-7-webcam-checks) | Record actual measured results from hardware trials, including any failures and limitations. |
| Deferred — Desktop overlay | Transparent annotation above other applications | Escape, visible exit and global emergency shortcut restore control across application focus. Verify desktop apps, click-through, monitors and DPI before enabling overlay. |

## Increment order and dependencies

```mermaid
flowchart LR
    P0[0: design review] --> P1[1: foundation]
    P1 --> P2[2: vision]
    P2 --> P3[3: drawing]
    P3 --> P4[4: UI]
    P4 --> P5[5: integrated MVP]
    P5 --> P6[6: expansion]
    P6 --> P7[7: QA]
    P7 --> P8[8: release]
```

Phase 6 increments: (a) persistence/export, (b) page/view model, (c) shapes and
object editing and reversible shape suggestions, (d) gesture customization and
two-hand navigation, and (e) full-screen presentation.
Offline handwriting OCR is a separate feasibility report and is not assumed to
be ready for v1.0.0. A change to this order must preserve the important exit gates
and be recorded in DECISIONS/PROGRESS.

## Per-phase workflow

Read AGENTS and progress -> inspect repository -> select acceptance criteria ->
design critical tests -> implement small modules -> run relevant tests/lint/types/
regressions -> fix findings -> update docs -> review privacy/diff -> stage explicit
files -> commit/push -> verify remote/CI -> report in Vietnamese.

Do not advance with a failed important gate. A hardware-dependent gate may need
user participation; report exactly what is not verified. No time estimate or
percentage substitutes for acceptance evidence. No blank feature placeholders
are considered progress. The Phase 0 continuation condition was satisfied by the
user's instruction to continue. Do not ask again about ordinary authorized
commits/pushes. Current delivery status and the next phase are in PROGRESS.
