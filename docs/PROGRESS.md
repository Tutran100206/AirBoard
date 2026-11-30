# Progress

Updated: 2026-11-30 (Asia/Saigon).

## Phase 8 Windows package in progress

The Windows x64 candidate contains `AirBoard.exe`, its native dependencies,
the verified local hand model, component notices, a file inventory and a ZIP
with SHA-256. The assembled executable passed native startup and shutdown,
per-user data storage, the multi-page file and image workflow, and real
MediaPipe CPU processing in a spawned worker on the build host. The source
regression passed 336 tests, with 93.46% core and 90.09% overall branch-inclusive
coverage. Ruff and strict Mypy passed.

The ZIP integrity check verified all 1,156 manifested files. GitHub Actions
also built and ran the frozen package. On 2026-11-30 the operator confirmed
that the `0.1.0.dev0` executable started with Wi-Fi disabled. They drew and
erased with a real webcam, resumed drawing in a separate stroke after hand
loss, saved and reopened a board, exported a PNG, and restarted the camera.

A new disconnected Windows 11 VM reached the installer hardware requirements
screen with Secure Boot enabled and no virtual TPM. The operator deferred the
VM trial. Clean-client execution remains **not run**. The redistribution audit
mapped the bundled libraries to upstream sources and removed unused native
components from the review build. The app-local Microsoft runtime distribution
terms and the matching OpenBLAS GCC runtime source remain open. `v1.0.0` has
not been published.

The operator requested a smaller build for personal testing. The private branch
workflow makes the verified ZIP available as an Actions artifact. Fresh wheel
verification removes its temporary environment when it finishes.

[Windows package and release checks](RELEASE.md) ·
[Windows redistribution review](WINDOWS-REDISTRIBUTION.md) ·
[Candidate evidence](evidence/phase8-windows-candidate.json)

## Phase 7 complete within accepted scope

The operator closed Phase 7 on 2026-11-30 using the verified QA results and
deferred the outstanding hardware checks and desktop overlay. The closure
scope is recorded in [ADR-022](DECISIONS.md#adr-022--phase-7-closure-and-deferred-hardware-checks).

The high-zoom canvas clip and vector redraw were corrected after reproducing
page paint in the canvas padding. The Windows UI regression now waits for
native focus restoration before sending another shortcut after a modal closes.

| Phase 7 check | Result |
| --- | --- |
| Closure regression | 333 passed, one opt-in model case deselected |
| Core and total branch-inclusive coverage | 93.46% / 92.13%, both gates passed in the closure rerun |
| Native Windows Qt and model | 45 Qt tests passed at each of 100%, 150% and 200%. The opt-in local model test passed separately. |
| Static, dependency and build checks | Ruff lint/format, strict Mypy, pip check, native imports and fresh wheel installation passed |
| Fixed workload | 60 minutes, 721 Clear/Undo cycles, 96,478 timed paints. The combined working-set sample peak was 1.44% above the post-warmup baseline. Worker cleanup passed. |
| Software motion latency | Public-image replay through the real CPU model reached about 30 FPS with p95 of 43.11–44.83 ms to completed moving-ink paint |
| Live capture | 19.61–19.82 FPS with p95 of 31.53–38.46 ms from capture return to packet consumer. Direct reads without the model measured 19.82 FPS. |
| Persistence and SDK review | 30 multipage save/open/export cycles, read-only and oversized project checks, and a process-filtered SDK trace with zero observed network provider events |

### Deferred checks

- Physical latency from fingertip motion to the visible stroke is unmeasured.
- The Phase 7 webcam trial did not cover physical unplug/replug, exclusive device
  contention, controlled low-light accuracy, or controlled live moving ink and
  two-hand crossing/occlusion. The recorded webcam workload covered capture and
  inference. Phase 6 operator acceptance of zoom/pan and either-hand loss still
  documents those specific behaviors.
- Desktop overlay implementation and its emergency exit validation remain
  deferred under [ADR-020](DECISIONS.md#adr-020--full-screen-presentation-and-deferred-desktop-overlay).

See [Performance](PERFORMANCE.md#phase-7-live-capture-and-software-latency) and
[Testing](TESTING.md#phase-7-webcam-checks) for the measured and unrun cases.
Work stopped at Phase 7.

## Phase 6 complete

The operator accepted Phase 6 on 2026-11-30 after testing two-hand navigation
with a real webcam. The File menu supports New, Open, Save, Save As
and PNG/JPEG export. A background worker uses immutable snapshots, and a
validated open replaces the board only after the unsaved-changes decision.
Ordered pages support undoable layout changes and active-page restoration.
The viewport scales around the cursor and maps mouse and camera points through
the current view.
The Tools menu adds lines, rectangles, ellipses and arrows. Objects can be
selected, moved, resized or deleted with undo. Conservative shape suggestions
preview a replacement and require confirmation before changing the document.
Settings can swap single and double canvas pinch actions and restore defaults.
Optional two-hand zoom/pan requires distinct, stable wrists, open rearm and
debounced contact. It pauses ink routing and ends on either-hand loss.
The View menu offers full-screen presentation with Escape and an on-screen
exit. The operator deferred the transparent desktop overlay to later work.
Its emergency-exit and desktop validation requirements remain open under
[ADR-020](DECISIONS.md#adr-020--full-screen-presentation-and-deferred-desktop-overlay).

| Phase 6 check | Result |
| --- | --- |
| Default regression | 331 passed, one opt-in model case deselected |
| Core and total branch-inclusive coverage | 93.46% / 92.03%, both gates passed in the closure rerun |
| Native Windows Qt | 44 tests passed and desktop smoke startup passed |
| Opt-in model | 1 passed with the installed local model |
| Static, dependency and build checks | Ruff lint/format, strict Mypy, pip check, native runtime imports and fresh wheel installation passed |
| Synthetic local file workload | Four 1920 × 1080 pages, 400 objects, 20,000 samples. Five runs gave median save 7.92 ms, validated open 62.32 ms, and 1x PNG encoding 95.29 ms |
| Operator webcam trial | Two-hand zoom and pan worked. Releasing or losing either hand stopped viewport movement. Bringing the hand back while pinched required opening both hands and pinching again before movement resumed. |

## Phase 5 integration complete

The operator accepted Phase 5 on 2026-11-30 based on the webcam trial,
software latency, offline use and SDK network evidence. Physical hand-to-display
latency was carried into Phase 7 and remains unmeasured after its closure.

Phase 5 connects camera packets to the Qt whiteboard. It routes
open-index motion through `DrawingSession` after selecting a hand mode and
prioritizes mouse presses. It requires fresh neutral and a stable target after
cutovers. The toolbar accepts allowlisted, one-shot gesture actions. Clear uses
mouse or keyboard confirmation and blocks hand input while open. Pause, focus
loss and camera faults end active input.

The operator confirmed smoother thumb-index motion and reported dropout on quick
turns. The board now keeps pointing independent of pinch geometry and handles
large position reversals with less filter lag. A tracked exit from the paper
ends the current draft and preserves the mode for a separate stroke on return.
The operator requested similar recovery for momentary detection gaps. A selected
pen now waits up to one second for the same hand to rearm with an open index.
The operator confirmed Undo and reported difficulty reaching Clear near the webcam
boundary. Whole-board Clear now uses the button or shortcut with explicit
confirmation. Double pinch still selects the eraser for individual strokes.
The operator reported that the revised manual checks passed overall, including
pen recovery after briefly leaving the camera frame. Rare in-frame loss during
fast turns and visible corners prompted a follow-up. A rejected wrist jump from
the sole confidently matched hand can now enter bounded pen recovery. The pen
rounds the previous join without delaying the latest accepted sample.
On the follow-up webcam trial, the operator confirmed smoother circles and
figure eights and no broken strokes during the tested fast turns.

| Phase 5 check | Executed local result |
| --- | --- |
| Default regression | 294 passed, one opt-in model case deselected |
| Core and total branch-inclusive coverage | 95.31% / 94.77%, both gates passed |
| Native Qt regression | 34 passed, including brief loss, a rejected wrist jump, rounded ink joins, gesture suppression during Clear, camera faults and mouse priority |
| Opt-in model regression | 1 passed, generated blank 640×480 frames in CPU VIDEO |
| Build and tool checks | Ruff lint/format, strict Mypy, pip check, native smoke and fresh wheel passed |
| Real webcam with MediaPipe 0.10.33 | 447 frames through the production worker in 15 seconds. Capture 29.75 FPS, inference p50/p95 13.05/14.22 ms, capture return to consumer poll p50/p95 18.98/23.48 ms, zero frame replacements. The poses were all unknown in this timing run. Worker reaped and released the device. |
| Replay to Qt paint | Three MediaPipe 0.10.33 replays each committed 3 strokes and timed 198 moving-ink paints. Frame delivery to completed Qt paint p50 34.89–36.55 ms, p95 43.16–45.10 ms. |
| Live webcam to Qt cursor paint | 53 timed paints with MediaPipe 0.10.33 and zero coalesced samples. Capture return to completed paint p50/p95 36.74/51.87 ms. No strokes were committed. |
| Sharp turns | Generated horizontal following error p95 fell from 3.31% to 0.32% of the ROI |
| Operator webcam trial | Drawing, erasing, Wi-Fi-off operation and pen recovery after briefly leaving the frame worked. Other checks were reported collectively as OK. The revised build passed the operator's rapid-turn and curve retest. |
| SDK network assessment | Windows ETW observed MediaPipe 1.2.3 writing to `play.googleapis.com`. The replacement 0.10.33 wheel recorded zero SDK network events across 1,800 replay detections and a separate 463-packet live webcam run with index and pinch detections. The TCP, UDP and DNS control passed. |
| Deferred to Phase 7 QA | Physical hand-to-display latency was not measured. The procedure needs a common optical view of the fingertip and display. |

The Phase 5 closure covers the validated MVP. The [MVP acceptance](MVP_ACCEPTANCE.md)
records the workloads, telemetry assessment and physical test still to run.

## Historical Phase 4 Qt whiteboard record

The [whiteboard](WHITEBOARD.md) is now the default desktop window. Canvas drawing,
pen/eraser, palette, width/diameter, undo/redo, confirmed clear, dirty-close prompt
and local appearance are wired to the drawing and settings use cases. The optional
camera panel displays preview and worker state while mouse and keyboard remain
available. Dedicated `--vision` and `--foundation` modes are retained.

| Phase 4 check | Executed local result |
| --- | --- |
| Default regression | 239 passed, one opt-in model case deselected |
| Core and total branch-inclusive coverage | 95.21% / 95.12%, both gates passed |
| Windows Qt DPI and accessibility | 15 cases passed at each effective DPI scale 100%, 150% and 200%; verified accessible names, focus, 48 px targets and theme contrast |
| Opt-in model regression | 1 passed, CPU VIDEO on generated blank 640×480 frames |
| Quality and build | Ruff lint/format, strict Mypy, pip check, native imports and fresh wheel validation passed |
| Rendering | 5,000 strokes, pen commit p95 3.89–4.12 ms, cold full raster 267.01–271.81 ms. [Measurements](../benchmarks/results/phase4-qt.json) |
| Later gates | Live vision routing, physical webcam, screen reader/multi-monitor trial, display latency and standalone EXE remain unverified |

Phase 4 was published at `6f014f9656e9589db09204a347d4444ee9faa3ae`.
The [feature workflow](https://github.com/Tutran100206/AirBoard/actions/runs/46255955493)
and [main workflow](https://github.com/Tutran100206/AirBoard/actions/runs/46256188013)
both passed. The user subsequently authorized Phase 5.

## Historical Phase 3 drawing record

Phase 3 implements the [drawing engine](DRAWING.md) with a single-page vector
model, immutable strokes and RGBA styles, pen/eraser drafts, one-time clear
confirmation, Undo/Redo, and separately tracked saved-revision and history limits.
Page-exit handling and retired epochs prevent accidental bridges. All mutations
of the committed document use reversible commands. The synthetic vision replay
exercises two separate strokes after loss and neutral rearm.

| Phase 3 check | Executed local result |
| --- | --- |
| Default regression | 223 passed, one opt-in model case deselected |
| Core and total branch-inclusive coverage | 95.26% / 95.76%, thresholds 90% / 80% |
| New drawing modules | 93.66% branch-inclusive coverage |
| Opt-in model regression | 1 passed, CPU VIDEO on generated blank 640×480 frames |
| Quality and build | Ruff lint/format, strict Mypy, pip check, native smoke, fresh wheel validation and installed-wheel drawing round trip passed |
| Benchmark | 5,000 strokes / 120,000 samples, three runs. Swept eraser p95 1.83–1.99 ms. [Measurements](../benchmarks/results/phase3-drawing.json) |
| Later gates | Qt canvas rendering and user input, webcam, physical latency, long-run RSS and release EXE remain unmeasured |

Phase 3 was integrated into `main` at `2c0fe980af8b0d28ca26cdc675f2dec1b49a212e`.
Both the [feature run](https://github.com/Tutran100206/AirBoard/actions/runs/46254146745)
and [main run](https://github.com/Tutran100206/AirBoard/actions/runs/46254386413)
passed. The user subsequently authorized Phase 4.

## Historical Phase 2 vision record

Phase 2 implements OpenCV DirectShow capture and a verified local MediaPipe CPU
VIDEO tracker, with a spawned worker, bounded channels, stale-data watchdog,
camera retries, and deterministic stop. The pipeline provides immutable vision
messages, hand continuity, gesture candidates and a temporal FSM, ROI/mirror
mapping, and One Euro smoothing. `--vision` exposes camera start/stop, preview,
gesture intents and stage timings. Phase 2 stopped at that boundary and the user
subsequently authorized Phase 3.

| Phase 2 check | Executed local result |
| --- | --- |
| Default regression | 182 passed, one opt-in model case deselected |
| Core / total branch-inclusive coverage | 95.93% / 96.24%, thresholds 90% / 80% |
| Opt-in model | 1 passed on generated blank 640×480 frames, CPU VIDEO |
| Model provenance | Official Full FP16 v1, 7,819,105 bytes, pinned SHA-256 and Apache-2.0 declaration verified |
| Quality / build | Ruff lint/format, strict Mypy, pip check, native smoke, sdist/wheel and clean runtime install passed |
| Worker/Qt | Synthetic loss, rearm, out-of-order, overload, locked worker termination, focus loss and camera-off startup tested |
| Benchmark | 3 synthetic worker/Qt runs and 3 blank-frame real SDK runs in [Phase 2 evidence](../benchmarks/results/phase2-windows.json) |
| Physical / release tests | Webcam, live tracking FPS/latency, device-driver checks, offline network audit and standalone EXE not run |

The [vision guide](VISION.md) describes model setup and diagnostics operation.
[Performance](PERFORMANCE.md) separates simulated capture from CPU inference and
physical acceptance. The [private repository](https://github.com/Tutran100206/AirBoard)
received Phase 2 via `feature/phase-2-vision` and a fast-forward to `main` at
`86cdc3018cfca2f8c44c8e8fe68c7962bd7fa78f`. The
[feature run](https://github.com/Tutran100206/AirBoard/actions/runs/46252766604)
and [main run](https://github.com/Tutran100206/AirBoard/actions/runs/46253014848)
both passed.

## Historical Phase 1 foundation record

The user authorized continuation after Phase 0. **Phase 1 is complete:** local
quality gates and both feature CI runs passed, and the verified branch has been
fast-forward integrated into `main`. Stop here for review. Phase 2 and later have
not started. The final documentation commit/push is verified in the handoff.

Implemented: layered Python package, guarded CLI and Qt lifecycle; immutable
validated settings and packaged defaults; bounded strict JSON with malformed-file
preservation and atomic/revision-checked saves; workspace paths; bounded event-only
diagnostics; light/dark preference save/restore; hash-checked dependency locks and
setup; tests, lint/types, native smoke, wheel validation and Windows CI workflow.
There is no camera capture, hand tracking, drawing engine or standalone EXE yet.

| Phase 1 check | Actual local result |
| --- | --- |
| Tests | 66 passed, no failures/skips in the Phase 1 suite |
| Core coverage | 98.33% branch-inclusive; required >=90% |
| Total coverage | 97.13% branch-inclusive; required >=80% |
| Ruff lint/format | Passed |
| Strict Mypy | Passed, 14 source files |
| Hash-checked installation | 45 dev packages; 21 runtime packages; pip 25.3 bootstrap |
| pip check | No broken requirements |
| Native imports/basic operations | MediaPipe 1.2.3, OpenCV contrib 5.1.0.95, NumPy 2.5.5, PySide6/Qt 6.12.0 passed |
| Build | sdist/wheel built; fresh runtime installation, packaged defaults and Qt event-loop smoke passed |
| Visual check | Windows-native foundation text renders with Segoe UI; offscreen font limitation documented |
| Camera/model/benchmarks | Not run; outside Phase 1 |
| CI | Feature run 46249506654 passed every gate at e086798 using Node 24 actions; initial run 46249191152 also passed |

Repository remains [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard),
private. Current branch: `main`; feature branch: `feature/phase-1-foundation`.
Implementation commit `835f73561046e07326b40bbdf1eba07ad61646f4` was pushed and
[CI run 46249191152](https://github.com/Tutran100206/AirBoard/actions/runs/46249191152)
passed all checks. The run reported deprecated Node 20 action runtimes; official
Node 24 releases were inspected and pinned. Commit
`e086798c9a1eb6117e08cd8376277a7e6b2712b7` then passed
[CI run 46249506654](https://github.com/Tutran100206/AirBoard/actions/runs/46249506654).
Only after that success was the feature branch integrated into main, without a
history rewrite. This acceptance update adds documentation/evidence only; its
own commit and final main CI are verified in the user-facing handoff. A commit
cannot contain its own final hash. Machine-readable results are in
[Phase 1 evidence](evidence/phase1-validation.json).

No Phase 1 implementation blocker remains.

Final visibility verification found an unexpected public repository state through
both GitHub REST and GraphQL. No task command requested public visibility; its
origin is undetermined. The repository was restored to private under the standing
project requirement and both APIs confirmed private again. No camera recordings,
credentials or local runtime data were included in the reviewed commits. This
records the observed state change without claiming its cause or exposure duration.

Optimistic settings revision checks do not provide cross-process transaction
locking; concurrent writers remain unsupported. Full DPI/accessibility acceptance,
model inference and SDK telemetry validation remain future gates. No physical
performance result is claimed. See [foundation guide](FOUNDATION.md) for commands.

The user subsequently authorized Phase 2, whose results are recorded above.

## Historical Phase 0 record

The sections below retain the verified state at the end of the earlier assignment.

**Phase 0 — requirements and architecture.** Design documents, environment/
dependency checks, local documentation checks and Git delivery verification are
complete. **Stopped for user architecture review.** Phases 1-8 have not started.

The initial task explicitly stops after Phase 0 for user architecture review.
No application code, fake features, `.venv`, project dependency installation,
webcam operation, CI workflow, build artifact or release tag has been created.

## Completed work

- Inspected initially empty workspace and existing development tools/instructions.
- Verified Python 3.12.6 x64, Git identity, and authenticated GitHub account.
- Located installed GitHub CLI outside PATH; used its absolute path without
  modifying system settings.
- Created private repository [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard)
  and initialized local `main` with the correct `origin`.
- Added AGENTS, repository hygiene, README, CHANGELOG and all ten required design
  documents plus environment/dependency/acceptance records.
- Specified MVP, advanced scope, architecture/data flow/sequence/FSM, UI/data model,
  conflict/recovery rules, risk mitigations and phase-specific acceptance gates.
- Resolved all 10 pinned candidates (42 total packages) in binary-only dry-run;
  recorded versions, metadata, wheel URLs and hashes. No installation occurred.

## Verified delivery

- Repository: [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard).
- Visibility: private; default/current branch: `main`; upstream: `origin/main`.
- Design baseline commit: `34c5c45d923950a8cdbf93ed33108262e3a39b0a`
  (`docs: define AirBoard Phase 0 architecture and requirements`).
- Push succeeded; `git ls-remote --heads origin main` matched the baseline local
  HEAD exactly; working tree was clean immediately after that push.
- This acceptance-record update follows the verified baseline. Its final commit
  hash is reported in the handoff and available through `git rev-parse HEAD`;
  a commit cannot embed its own final hash in its contents.

## Verification status

| Check | Result |
| --- | --- |
| Workspace/tool audit | Completed; ENVIRONMENT has observed details |
| GitHub auth and private repository creation | Verified |
| Dependency metadata/resolver | Pass, exit 0; 42-package evidence retained |
| Documentation/links/sensitive-data review | Pass: 19 files, 24 local links, balanced fences; no selected credential patterns found |
| Git whitespace check | Pass after removing two Markdown trailing-space line breaks |
| Application unit/integration/E2E | Not run; no implementation in this phase |
| Coverage | Not measured; no testable source |
| Ruff lint/format and Mypy | Not run; tooling begins in Phase 1 |
| Benchmark / webcam acceptance | Not run |
| Commit/push and remote-main verification | Pass: baseline local/remote hashes identical; private/default main verified |
| GitHub Actions | API confirms 0 workflows and 0 runs; scheduled for Phase 1 |

## Remaining risks and next step

No Phase 0 blocker remains. Runtime dependency/SDK imports,
model provenance/telemetry, gesture thresholds, real webcam behavior, process
latency and Windows packaging remain unverified future gates, as recorded in
[decisions](DECISIONS.md). They are not silently marked complete.

After Phase 0 delivery, wait for user review. Once authorized, Phase 1 creates the
workspace virtual environment, real source/test structure, bootstrap/config/logging,
reproducible dependency locks, quality tooling and GitHub Actions. Do not start it
in this initial assignment.
