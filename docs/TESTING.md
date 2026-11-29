# Testing strategy

Status: Phase 0 checks are documentation/environment/repository checks only.
Application tests, coverage, Ruff, Mypy and hardware tests have **not run** because
application source, `.venv`, test suite and CI are introduced in Phase 1.

## Test pyramid and traceability

| Suite | Representative cases | Requirement coverage |
| --- | --- | --- |
| Unit: gesture/FSM | Fist/pinch ambiguity, rotation, ratio hysteresis, debounce at variable FPS, held controls, fresh neutral after loss | GE-01..04, CV-04..06 |
| Unit: mapping/filter | Corner/center, mirrored/aspect mapping, invalid ROI, dt<=0, jitter/step response, filter reset | CV-03, NF-03 |
| Unit: model/commands | Dots/strokes, eraser hit boundaries, z-order, clear, undo/redo, redo invalidation, transforms, history limit | DR-01..07 |
| Unit: serialization/config | Round-trip, unknown versions, invalid numeric values, oversized files, threshold constraints | ST-01..02, GE-04 |
| Integration | Fake capture -> tracker adapter -> classifier/FSM -> controller -> model; loss/reconnect splits strokes; queue overflow/fault latch; timestamps | CV-01..08, NF-01..02 |
| Integration: infrastructure | Atomic-save faults, denied path, missing/corrupt model, capture shutdown, config migration | ST-01..03, NF-06..07 |
| E2E: Qt | Camera-off drawing, keyboard/mouse parity, pinch on toolbar, clear dialog fresh confirmation, hide preview, settings and focus changes | UI-01..03, GE-03 |
| Performance | Throughput/latency, bounded buffers/history, shutdown deadline, 60-minute stress | NF-02..04 |
| Manual hardware/package | Lighting, both hands, occlusion/crossing, camera busy/unplug, real DPI, overlay escape, clean offline Windows | CV, AD-03, NF-06..08 |

Use selectively failing tests first for business invariants. Tests assert externally
observable geometry, commands, transitions and resource cleanup, not implementation
details or coverage for its own sake. Every regression bug gets a meaningful case.

## Fixtures and deterministic clocks

- Synthetic 21-landmark fixtures for right/left/rotated hands with independently
  generated pose expectations; table-driven timestamped sequences exercise gaps.
- Fake `Clock` controls monotonic time without `sleep` in FSM tests. Fake camera
  produces known frames or raises open/read/disconnect errors. Fake tracker is
  separate from fake camera so adapter and routing bugs can be isolated.
- Build a full synthetic replay containing hover, pinch, updates, loss, reacquisition
  while pinched, neutral, new pinch, release and confirmed clear. Assert exact
  number/identity of strokes, command counts and final document state.
- Include a negative assertion that no segment connects points across loss or
  retired generations. Held pinches must not repeatedly trigger undo/clear/UI.
- A tiny deterministic generated image sequence may enter CI. Real SDK/model
  inference needs a separately provisioned verified model and a controlled image
  fixture; fake tracking results are never reported as model accuracy validation.
- Use user-provided prerecorded data only with explicit permission, keep it local
  and ignored, and separate the hardware dataset from public/synthetic fixtures.

## Planned developer and CI gates (Phase 1 onward)

Use the workspace virtual environment's interpreter. The following is the intended
quality pipeline; it is not runnable until Phase 1 adds the files and configuration:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/e2e --cov=airboard --cov-branch --cov-report=term-missing --cov-report=xml
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src/airboard
.\.venv\Scripts\python.exe -m pip check
```

CI will run on push/PR with Windows x64 + the selected Python 3.12 baseline.
Configure `QT_API=pyside6` and offscreen Qt for hardware-independent tests. Use
explicit `hardware`, `model`, and `performance` markers so missing webcam/model
tests are documented as skipped, never silently converted to passing tests.
Imports of unsupported third-party stubs may have narrowly scoped typing config;
domain/application code remains checked strictly. Do not disable whole-project
checks to hide SDK issues.

CI jobs: (1) Ruff lint/format + Mypy; (2) unit/integration/Qt E2E with coverage;
(3) wheel build and install/import smoke. Add PyInstaller validation once native
resources exist, then the full release clean-machine job in Phase 8. Pin reviewed
action revisions, use read-only permissions unless a job needs more, set timeouts,
cache by lock hash, and retain sanitized failure logs/coverage artifacts. Ordinary
CI must not open physical cameras, use personal footage, or need paid services.

## Coverage and reporting

Target >=90% measured domain/core coverage (`domain` plus application business
logic) and >=80% total testable source. Generate both scopes from measured coverage
data and fail the appropriate gate; one global percentage is insufficient. Record
branch coverage and inspect uncovered safety paths. Exclude only entry-point glue
or proven untestable platform boundaries with written rationale; test adapters
through fakes wherever possible. As source is introduced, establish the gates
without counting absent modules or placeholders as covered.

For every run record commit, command, Python/dependency versions, count/pass/fail/
skip, coverage scope, OS, model digest (if relevant), and limitations. Unit coverage
does not establish hand-recognition accuracy or physical interaction latency.

## Manual acceptance before MVP and release

1. Start with no camera; draw and undo with mouse/keyboard. Start with missing
   model and busy/nonexistent device; verify actionable errors and unchanged ink.
2. Draw short/long strokes, dots, erase and undo with each hand. Test two visible
   hands, crossing, dark/bright light, occlusion, rapid poses and accidental palm.
3. Lose the hand mid-stroke; return still pinching; verify no ink until neutral and
   fresh pinch. Unplug camera, reconnect, switch camera/mirror/ROI during drawing.
4. Hold pinch on Clear: only dialog opens; fresh confirmation required. Cancel,
   focus another app, move over toolbar, and resume; no hidden/background ink.
5. Close during camera read/inference/error; verify bounded worker cleanup and
   camera availability to another application after exit.
6. Phase 6+: multi-page save/load, corrupt files, read-only destination, overwrite
   prompt, export dimensions/content, dirty close, overlay keyboard escape across
   other apps and monitor/DPI configurations.
7. Phase 8: install/run packaged build on clean supported Windows without Python
   or network; verify local model, capture, all fallback controls and resources.

Record actual hardware/configuration and observed outcomes. Phase 0 does not open
the webcam, collect frames, or certify any of these manual steps.
