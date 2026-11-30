# AirBoard

**AI-Powered Touchless Interactive Whiteboard**

*Your hand is your pen.*

AirBoard is an offline-first Windows desktop whiteboard under development, controlled by hand
gestures, with full mouse and keyboard fallback. No paid AI API is required.

## Run from GitHub

Use Windows x64 with Git and Python 3.12 x64 installed. Sign in to GitHub with
an account that has access to this private repository. In PowerShell, run:

```powershell
git clone https://github.com/Tutran100206/AirBoard.git
Set-Location AirBoard
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe scripts/prepare_model.py
.\.venv\Scripts\python.exe -m airboard
```

The first setup downloads the pinned dependencies and verifies the webcam
model. Later launches only need the last command from the AirBoard folder and
can run offline. For webcam input, choose **Camera preview → Start camera**.
The board also works with mouse and keyboard, so you can skip model setup if
you only use those controls.

## Current status

The stable `main` branch includes the whiteboard through Phase 7. The operator
verified webcam drawing, erasing, offline use and two-hand navigation. The
software QA passed within the accepted scope. Physical hand-to-display latency
and desktop overlay are deferred.
[Progress](docs/PROGRESS.md) · [Whiteboard guide](docs/WHITEBOARD.md)

Repository: [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard)
(private). Stable development branch: `main`. No release/tag has been published.

## Product scope

The Qt whiteboard supports local hand tracking, single-pinch drawing,
double-pinch erasing, undo/redo, and mouse and keyboard input. It also supports
shapes, object editing, pages, board files, PNG/JPEG export, two-hand zoom and
pan, and full-screen presentation.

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

Read `AGENTS.md` first. The bootstrap script creates a project-local `.venv`,
installs hash-checked locks, and installs AirBoard in editable mode. The default
window opens with the camera off. Use `--vision` for standalone diagnostics or
`--foundation` for preferences.
Use `--smoke-test` to execute startup/event-loop/shutdown without manual interaction.
No standalone EXE or v1.0.0 release is claimed.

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
