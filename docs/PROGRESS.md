# Progress

Updated: 2026-11-29 (Asia/Saigon).

## Current phase — Phase 1 foundation

The user authorized continuation after Phase 0. Foundation implementation and
local quality gates and the first feature CI run passed. A CI action-runtime
maintenance update is being verified before integration. Stop at the end of
Phase 1. Phase 2 and later have not started.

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
| CI | Feature run 46249191152 passed all gates at 835f735; Node 24 action pin update pending revalidation |

Repository remains [Tutran100206/AirBoard](https://github.com/Tutran100206/AirBoard),
private. Working branch: `feature/phase-1-foundation`; baseline main: `8c0c279`.
Implementation commit `835f73561046e07326b40bbdf1eba07ad61646f4` was pushed and
[CI run 46249191152](https://github.com/Tutran100206/AirBoard/actions/runs/46249191152)
passed all checks. The run reported deprecated Node 20 action runtimes; official
Node 24 releases were inspected and pinned for revalidation. Final integration
evidence follows after those checks.

No local foundation blocker remains; updated CI must pass before integration to main.
Optimistic settings revision checks do not provide cross-process transaction
locking; concurrent writers remain unsupported. Full DPI/accessibility acceptance,
model inference and SDK telemetry validation remain future gates. No physical
performance result is claimed. See [foundation guide](FOUNDATION.md) for commands.

After Phase 1, wait for the next user instruction. Phase 2 introduces capture/worker
lifecycle, verified local model loading, coordinate mapping/filtering, gesture
classification/FSM, synthetic pipeline tests and measured baseline timings.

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
