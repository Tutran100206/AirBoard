# AirBoard project instructions

## Read before editing

Read this file, `docs/PROGRESS.md`, the relevant specifications, and `git status`
before each phase or change. Workspace: `E:\AirBoard`. Keep all source, project
documents, environments, caches, test data, and generated assets here. Do not
modify other repositories or files outside this workspace. Preserve user changes.

AirBoard is an offline-first Windows desktop touchless whiteboard, not a demo.
Use English for code, technical documents, and commit messages; report in Vietnamese.
The initial Phase 0 stop was honored. The user subsequently authorized Phase 1.
Complete the current authorized phase and stop at its boundary for review; do not
silently start the next phase. Consult PROGRESS for current implementation status.

## Architecture and implementation

- Follow modular layered architecture: presentation -> application -> domain.
  Infrastructure implements application ports. Construct dependencies in the
  composition root. Domain imports only the Python standard library.
- Keep OpenCV, MediaPipe, NumPy arrays, and PySide6 types out of domain contracts.
- Use typed, immutable boundary messages, injected clocks/cameras/storage, and
  small explicit interfaces. Avoid global mutable state and unnecessary frameworks.
- Use commands for document mutations and undo/redo; gesture classification and
  smoothing are replaceable strategies; gesture transitions are an explicit FSM.
- Add type hints, meaningful names, API docstrings, structured logging, validated
  configuration, explicit error handling, and deterministic resource cleanup.
- Never swallow exceptions, add fake functionality, or label plans as implemented.
- Keep capture and inference off the UI thread. Bound every cross-thread/process
  buffer. Latest-frame replacement is allowed; safety transitions must not be lost.
- Use monotonic timestamps and interaction epochs. End interactions immediately
  on observed hand loss, camera error, stale data, focus loss, or input-source change.
  Reacquisition requires neutral/rearm; never bridge old and new strokes.
- Debounce entry, use hysteresis, confidence/geometry checks, and release-to-rearm
  for discrete commands. No destructive action based on one camera frame.
- Mouse and keyboard remain usable when camera/model initialization fails.
- Implement only the current accepted scope; explain architecture changes in
  `docs/DECISIONS.md`. See `docs/ARCHITECTURE.md` and `docs/GESTURES.md`.

## Environment and dependencies

- Use a workspace `.venv` from Phase 1. Never install project packages globally.
- Pin direct and transitive dependencies, with hashes for reproducible installs.
  Phase 1 uses requirements/bootstrap.lock, runtime.lock and dev.lock for Windows
  x64 / CPython 3.12. Historical Phase 0 evidence is not the install source.
- Use only one OpenCV distribution. Current MediaPipe metadata depends on
  `opencv-contrib-python`; do not co-install another `cv2` distribution.
- Prefer the PySide6 Essentials distribution for QtCore/QtGui/QtWidgets.
- Use a local Hand Landmarker model with verified origin, digest, and license.
  No runtime model download or paid AI service. No unnecessary models/libraries.
- Phase 1 must validate imports, resolver output, Qt smoke startup, `pip check`,
  reproducible lock files, and supported Windows/Python versions.

## Testing and performance

- Apply TDD to critical gesture, mapping, command, and persistence logic. Inject
  fake cameras, clocks, synthetic landmarks, and sanitized prerecorded sequences.
- Run relevant unit/integration tests, Ruff lint/format, Mypy, and regression
  checks before code commits. Fix failures instead of weakening tests.
- Aim for >=90% domain/core coverage and >=80% overall testable source coverage;
  measure separately, justify exclusions, and do not inflate numbers with trivial tests.
- Hardware-independent CI must not require a camera or private recordings.
- Test missing/busy/disconnected cameras, low light, multiple hands, identity
  changes, stale/out-of-order frames, loss/recovery, close during capture, corrupt
  files, denied access, and atomic-save failure.
- Track capture/inference/render FPS separately, latency p50/p95, frame drops,
  CPU/RAM, and long-run growth. Targets: >=30 tracking FPS where hardware supports
  it and <100 ms steady-state end-to-end interaction latency. Debounce delay is
  reported separately. Never invent performance results.
- Manual webcam and clean-machine EXE validation are distinct release gates.
  Unrun tests are "not run", not passed. Hardware/model/performance markers are
  excluded by default and require explicit opt-in. Keep pytest data under .tmp.

## Git and GitHub

- Check Git identity/authentication and remote ownership before use. Do not invent
  identity or expose credentials. Git author name need not equal GitHub login.
- The user authorizes ordinary commits and pushes for AirBoard. Keep the source
  repository public and preserve the privacy of local user data.
- Use `main` for stable development, `feature/*`, `fix/*`, and `release/*` for work.
  Integrate only after phase-appropriate quality gates pass. Initial reviewed
  architecture documentation may be committed directly to the new `main` branch.
- Use Conventional Commits. Never force-push, rewrite history, delete branches
  unexpectedly, discard user work, or make empty commits.
- For each completed module/fix/milestone: inspect status/diff; run applicable
  checks; review sensitive data; update docs; stage explicit paths; commit; push;
  verify remote commit and Actions status. Report blockers precisely.
- Maintain Actions for push/PR tests, Ruff lint and format, Mypy,
  coverage, and build validation on Windows without physical camera access.
  Pin actions to reviewed immutable revisions; least-privilege token permissions.
- GitHub CLI is installed at `C:\Program Files\GitHub CLI\gh.exe` on the initial
  machine but was absent from the current PATH; use its absolute path if needed.

## Security and privacy

- Keep `.gitignore` in place before the first commit. Never commit `.venv`, secrets,
  credentials, tokens, private camera data, logs, caches, or generated builds.
- Do not record or upload webcam data unless the user specifically requests it.
  Preview remains in memory; diagnostics contain timings/status, not images.
- Verify SDK telemetry behavior and offline operation before privacy acceptance.
- Validate project/config inputs, schema versions, file size/count limits, and
  finite coordinates. Never deserialize with pickle or execute project contents.
- Save through a same-directory temporary file and atomic replacement; preserve
  the previous document on failure. Never overwrite a user's file silently.
- Overlay mode is deferred; require a reliable keyboard exit, visible exit control,
  and immediate control recovery before enabling it.
- Respect permission/network restrictions; report actual blockers without bypasses.

## Phase workflow and definition of done

1. Read instructions/progress, inspect repository, and select measurable acceptance
   criteria from `docs/ROADMAP.md` and `docs/SRS.md`.
2. Plan the small increment and critical test cases; implement and verify it.
3. Resolve failures, check regressions/security, and update all affected documents.
4. Commit/push within authorization and verify results and CI where available.
5. Report current phase, work/files, decisions, tests/coverage/lint/types/benchmarks,
   repository URL, branch/hash, push/CI state, blockers, manual checks, and next step.

Do not advance a phase with important unmet acceptance criteria. A feature is done
only when real code meets its requirements, integrates cleanly, passes relevant
executed checks, has current documentation, and is committed/pushed (or the exact
blocker is reported). The Phase 1 foundation shell is not the drawing MVP. Never
claim v1.0.0 or a release until all release gates actually pass.
