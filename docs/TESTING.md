# Testing strategy

Phase 7 covers the Phase 6 feature set and the high-zoom canvas correction.
[Progress](PROGRESS.md) records the regression and coverage results.
[Performance](PERFORMANCE.md) documents the software workloads and the distinct
physical latency check.

## Test pyramid and traceability

| Suite | Representative cases | Requirement coverage |
| --- | --- | --- |
| Unit: gesture/FSM | Fist/pinch ambiguity, rotation, ratio hysteresis, debounce at variable FPS, held controls, fresh neutral after loss | GE-01..04, CV-04..06 |
| Unit: mapping/filter | Corner/center, mirrored/aspect mapping, invalid ROI, dt<=0, jitter/step response, filter reset | CV-03, NF-03 |
| Unit: model/commands | Dots/strokes, swept hits, paint order, clear, undo/redo, redo invalidation, history and page limits | DR-01..03 in Phase 3 |
| Integration: vision/drawing | Generated observations, loss, separated stroke geometry, retired epoch, exact undo/redo | CV-05 and DR-01 model contracts |
| Unit: serialization/config | Round-trip, unknown versions, invalid numeric values, oversized files, threshold constraints | ST-01..02, GE-04 |
| Integration | Fake capture -> tracker adapter -> classifier/FSM -> controller -> model; loss/reconnect splits strokes; queue overflow/fault latch; timestamps | CV-01..08, NF-01..02 |
| Integration: infrastructure | Atomic-save faults, denied path, missing/corrupt model, capture shutdown, config migration | ST-01..03, NF-06..07 |
| E2E: Qt | Camera-off drawing, mouse/keyboard, clear and dirty-close dialogs, preview hide/fault, settings and focus | UI-01..03 in Phase 4 |
| E2E: gesture Qt | Single-pinch drawing, double-pinch erasing, independent thumb-index motion, brief loss resumes in a separate stroke, long loss clears the mode, mouse priority, pause, hand input blocked at Clear and its dialog, fault fallback | CV-05..07, GE-01..03, DR-01..03, UI-03 |
| Native Qt: Windows | Effective scale 100%, 150%, 200%, rendered pixels, docked layout, accessible names, target sizes, Tab and arrow navigation | UI-01..03 in Phase 4 |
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
- Build a full synthetic replay containing hover, single and double pinch,
  index motion, loss, reacquisition while pinched, and neutral. Exercise Clear
  with mouse and keyboard while hand packets continue. Assert exact number and
  identity of strokes, command counts and final document state.
- Include a negative assertion that no segment connects points across loss or
  retired generations. Held pinches must not repeat a toolbar command or invoke Clear.
- A tiny deterministic generated image sequence may enter CI. Real SDK/model
  inference needs a separately provisioned verified model and a controlled image
  fixture; fake tracking results are never reported as model accuracy validation.
- Use user-provided prerecorded data only with explicit permission, keep it local
  and ignored, and separate the hardware dataset from public/synthetic fixtures.

## Executable developer and CI gates

Use the workspace virtual environment's interpreter. The following is the intended
quality pipeline from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest --cov=airboard --cov-branch --cov-report=term-missing --cov-report=xml --cov-report=json:.cache/coverage.json
.\.venv\Scripts\python.exe scripts/check_coverage.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src/airboard
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/check_runtime.py
.\.venv\Scripts\python.exe scripts/verify_build.py
```

Phase 2 adds `pytest -m model -q` after [explicit model setup](VISION.md), plus
`python -m benchmarks.vision_baseline` for local controlled measurements. Neither
requires webcam access. A spawned hang fixture holds both channel locks and verifies
the GUI poll remains responsive while only the worker process is terminated.

CI runs on push/PR with Windows x64 + CPython 3.12.6. `QT_API=pyside6` and offscreen
Qt support hardware-independent tests. Hardware/model/performance markers are
deselected by default; opt in with `-m hardware` (or the appropriate marker) only
when resources and authorization exist. Report deselection/skip counts accurately.
Imports of unsupported third-party stubs may have narrowly scoped typing config;
domain/application code remains checked strictly. Do not disable whole-project
checks to hide SDK issues.

CI uses one job with separate steps for (1) Ruff lint/format + Mypy;
(2) unit/integration/Qt E2E with coverage; (3) wheel build and install/import smoke.
This avoids repeated cold dependency installs while preserving every gate.
Phase 8 adds a PyInstaller build and frozen application check on the Windows
runner. The clean, disconnected Windows 11 client check uses separate evidence.
See [Windows package checks](RELEASE.md). Pin reviewed
action revisions, use read-only permissions unless a job needs more, set timeouts,
use workspace-local dependency caches and retain coverage artifacts. Ordinary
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

## Phase 7 webcam checks

The Phase 7 local checks covered native Qt at effective 100%, 150% and 200%
scales and a real missing-device recovery path. An actual read-only Windows
project retained its original bytes after a rejected save. Test inputs covered
simulated disconnects, camera-open failures, hand crossing and stale or
overflowing data. The suite also shut down a spawned process holding both IPC locks.
The operator deferred the following cases when closing Phase 7.

| Hardware case | Phase 7 status |
| --- | --- |
| Physical hand-to-display latency from fingertip movement to visible ink | Unmeasured. See the [optical measurement protocol](PERFORMANCE.md#physical-hand-to-display-measurement). |
| Physical camera unplug and reconnect during use | Not run on hardware. Simulated disconnect and recovery passed. |
| Camera held exclusively by another application | Not run on hardware. Camera-open failure was tested, and a nonexistent device returned recovery feedback on the workstation. |
| Controlled low-light gesture accuracy | Not run on hardware. |
| Controlled live moving-ink workload | Not run on hardware. The live webcam workload measured capture and inference, while public-image replay timed moving ink. |
| Real two-hand crossing and occlusion | No controlled hardware trial in Phase 7. Synthetic checks passed. Phase 6 operator acceptance covered two-hand navigation and loss of either hand. |

Earlier operator results for offline drawing and two-hand navigation are in
[MVP acceptance](MVP_ACCEPTANCE.md) and [Progress](PROGRESS.md#phase-6-complete).

## Manual acceptance before MVP and release

1. Start with no camera; draw and undo with mouse/keyboard. Start with missing
   model and busy/nonexistent device; verify actionable errors and unchanged ink.
2. Draw short/long strokes, dots, erase and undo with each hand. Test two visible
   hands, crossing, dark/bright light, occlusion, rapid poses and the separation between single and double pinches.
3. Lose the hand briefly mid-stroke and return with an open index. Verify two
   separate strokes. Repeat with a long loss, a different hand, a held pinch and
   mouse takeover. Verify normal activation after expiration or a source change.
   Unplug camera, reconnect, switch camera/mirror/ROI during drawing.
4. On a test board, use Ctrl+Shift+Delete or click Clear. Move and pinch while the
   dialog is open. Cancel with Escape, then reopen and confirm with Yes. Use Undo
   to restore the strokes. Verify fresh neutral before returning to hand drawing.
5. Close during camera read/inference/error; verify bounded worker cleanup and
   camera availability to another application after exit.
6. Phase 6+: multi-page save/load, corrupt files, read-only destination, overwrite
   prompt, export dimensions/content and dirty close. For two-hand zoom/pan,
   release one pinch or move one hand out of frame during a transform. Verify
   movement stops and returning while pinched requires opening both hands to
   restart. See [Progress](PROGRESS.md#phase-6-complete) for the operator result.
7. Phase 8: install/run packaged build on clean supported Windows without Python
   or network; verify local model, capture, all fallback controls and resources.
8. Deferred desktop overlay: verify keyboard escape and immediate control recovery
   across other applications, click-through, and monitor/DPI configurations.

Record actual hardware/configuration and observed outcomes. Phases 0-1 did not open
the webcam, collect frames, or certify these hardware steps. The Phase 1 native
Windows foundation screenshot was inspected. Offscreen Qt on this host lacks usable
font glyphs, so offscreen tests validate behavior rather than typography.

## Phase 1 coverage scope

Measured source includes bootstrap, settings domain/use cases, persistence, paths,
logging and foundation presentation. Empty package initializers contain no counted
statements and do not inflate percentages. The sole exclusion is the conventional
`if __name__ == '__main__'` guard; CLI/wheel execution is separately smoke-tested.
No camera/gesture/drawing coverage is claimed. First TDD run failed collection
before package implementation; the 42 initial settings tests then passed. The
regression suite grew to 66 tests before delivery.
