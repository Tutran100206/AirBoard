# AirBoard

**AI-Powered Touchless Interactive Whiteboard**

*Your hand is your pen.*

AirBoard is an offline-first Windows desktop whiteboard under development, controlled by hand
gestures, with full mouse and keyboard fallback. No paid AI API is required.

## Current status

Phase 5 is complete. The Qt whiteboard supports hand drawing, erasing, tool
activation, mouse and keyboard input, and optional camera preview. The operator
confirmed the gesture retest and the SDK metrics mitigation passed the controlled
audit. Physical hand-to-display latency is unmeasured and deferred to Phase 7 QA.
[Progress](docs/PROGRESS.md) · [Whiteboard guide](docs/WHITEBOARD.md)

Repository: [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard)
(private). Stable development branch: `main`. No release/tag has been published.

## Product scope

The Phase 5 MVP supports camera selection, local hand tracking, single-pinch
drawing, double-pinch erasing, pause/recovery, colors and stroke size, undo/redo,
confirmed
clear, responsive canvas, preview/status/settings, and mouse/keyboard input.

Shapes, object transforms, zoom/pan, pages, project persistence, image export,
gesture customization, and safe desktop overlay are planned for Phase 6. Their
deferral defines delivery order; it does not remove them from product requirements.
Offline handwriting recognition is a feasibility item, not a release promise.

## Documentation

| Document | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Persistent development and delivery rules |
| [PRD](docs/PRD.md) | Users, scope, success criteria, and risks |
| [SRS](docs/SRS.md) | Traceable functional/nonfunctional acceptance criteria |
| [Architecture](docs/ARCHITECTURE.md) | Layers, ownership, data flow, and lifecycle |
| [Design](docs/DESIGN.md) | UI, interaction, canvas, and storage design |
| [Gestures](docs/GESTURES.md) | Conflict rules, FSM, thresholds, and recovery |
| [Testing](docs/TESTING.md) | Automated/manual validation and coverage gates |
| [Roadmap](docs/ROADMAP.md) | Phase deliverables and exit gates |
| [Progress](docs/PROGRESS.md) | Actual delivery state and next steps |
| [Performance](docs/PERFORMANCE.md) | Measurement plan; no fabricated benchmarks |
| [Decisions](docs/DECISIONS.md) | Architecture decisions and remaining risks |
| [Environment](docs/ENVIRONMENT.md) | Observed machine and tooling |
| [Dependencies](docs/DEPENDENCIES.md) | Candidate versions and compatibility evidence |
| [Phase 0 acceptance](docs/PHASE0_ACCEPTANCE.md) | Checks and limitations |
| [Foundation guide](docs/FOUNDATION.md) | Setup, running, testing and Phase 1 acceptance |
| [Vision guide](docs/VISION.md) | Model setup, diagnostics workflow, tuning and validation |
| [Drawing engine](docs/DRAWING.md) | Vector model, drawing use cases and undo/redo |
| [Qt whiteboard](docs/WHITEBOARD.md) | Desktop controls, keyboard shortcuts and preview |
| [MVP acceptance](docs/MVP_ACCEPTANCE.md) | Webcam and replay evidence, manual checks and open gates |
| [Changelog](CHANGELOG.md) | Delivered changes |

## Development

Read `AGENTS.md` first. From a PowerShell terminal in `E:\AirBoard`, with CPython
3.12 x64 installed:

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard
```

The bootstrap script creates a project-local `.venv`, installs hash-checked locks,
and installs AirBoard in editable mode. The default window opens with the camera
off. Use `--vision` for standalone diagnostics or `--foundation` for preferences.
Use `--smoke-test` to execute startup/event-loop/shutdown without manual interaction.
The portable Windows candidate includes `AirBoard.exe`, its supporting files,
and the verified local model. See [Windows packaging and verification](docs/RELEASE.md)
for the build, offline checks and release gate.

The verified local host has CPython 3.12.6 x64. The design uses MediaPipe Tasks Hand
Landmarker, OpenCV, NumPy, PySide6 Essentials, and a pure-Python One Euro filter.
See the dependency document for installed versions, sources and remaining gates.

## Privacy and distribution

AirBoard keeps webcam frames in memory and processes them using a verified local
model. The pinned Windows MediaPipe 0.10.33 wheel produced zero SDK network
events in the controlled audit. Licensing and clean-machine packaging checks
precede release.
[Offline and privacy assessment](docs/MVP_ACCEPTANCE.md#offline-and-privacy-assessment)

This private development repository does not yet grant an open-source license.
