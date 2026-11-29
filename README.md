# AirBoard

**AI-Powered Touchless Interactive Whiteboard**

*Your hand is your pen.*

AirBoard is an offline-first Windows desktop whiteboard under development, controlled by hand
gestures, with full mouse and keyboard fallback. No paid AI API is required.

## Current status

Phase 3 adds the drawing core: vector ink, whole-stroke erasing, confirmed clear,
and bounded undo/redo. Phase 2 provides camera controls, local tracking and a
diagnostics window. Phase 4 will connect the core to a drawing canvas and controls.
See [progress](docs/PROGRESS.md), [drawing](docs/DRAWING.md) and [vision](docs/VISION.md).

Repository: [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard)
(private). Stable development branch: `main`. No release/tag has been published.

## Product scope

The Phase 5 MVP will support camera selection, local hand tracking, stable pinch
drawing, palm erasing, pause/recovery, colors and stroke size, undo/redo, confirmed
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
| [Changelog](CHANGELOG.md) | Delivered changes |

## Development

Read `AGENTS.md` first. From a PowerShell terminal in `E:\AirBoard`, with CPython
3.12 x64 installed:

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard
```

The bootstrap script creates a project-local `.venv`, installs hash-checked locks,
and installs AirBoard in editable mode. The window can save/restore light or dark
appearance. It explicitly identifies its foundation status and opens no camera.
Use `--smoke-test` to execute startup/event-loop/shutdown without manual interaction.
No standalone EXE or v1.0.0 release is claimed.

The verified local host has CPython 3.12.6 x64. The design uses MediaPipe Tasks Hand
Landmarker, OpenCV, NumPy, PySide6 Essentials, and a pure-Python One Euro filter.
See the dependency document for installed versions, sources and remaining gates.

## Privacy and distribution

The application design keeps webcam frames in memory and processes them locally.
Recording, uploading, paid APIs, and automatic runtime downloads are outside the
default flow. Dependency telemetry behavior must be verified before claiming the
privacy gate passes. The model's provenance, digest, and license will be recorded
before bundling. Licensing and clean-machine packaging checks precede release.

This private development repository does not yet grant an open-source license.
