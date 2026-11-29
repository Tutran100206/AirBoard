# Phase 1 foundation guide and acceptance

Scope: executable application foundation, not the gesture/drawing MVP. Development
version `0.1.0.dev0` is package metadata, not a release tag. Run commands from the
repository root in PowerShell on Windows x64 with CPython 3.12.

## Install and run

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard
```

Bootstrap creates `.venv` if missing, installs pip and the complete development
lock with SHA-256 verification, then installs only local AirBoard in editable mode
and runs `pip check`. It does not change global Python, PATH, Git identity, machine
execution policy or repository visibility. The validated baseline is Python 3.12.6
x64. Other Python minor versions are rejected by metadata/setup.

The window saves Light/Dark preferences, restores them on the next launch,
displays failures and closes cleanly. Drawing/camera controls do not exist yet.
Normal startup does not import OpenCV/MediaPipe, open a camera, load a model or
perform an application network request.

```powershell
.\.venv\Scripts\python.exe -m airboard --version
.\.venv\Scripts\python.exe -m airboard --workspace E:\AirBoard --smoke-test
```

Smoke mode runs the real event loop and closes on a Qt timer. Missing/invalid
workspace returns exit code 2. An unexpected Qt-slot exception is logged by
event/class and exits with code 1.

## Configuration and diagnostics

- Packaged defaults: `src/airboard/config/defaults.json`. The current schema holds
  version, theme, camera capture preferences and logging policy. Gesture/ROI fields
  will arrive with Phase 2. Camera preferences do not operate a device yet.
- User settings: `local-data/settings.json`, created only on explicit save.
- Invalid/unreadable/oversized/unknown-version settings produce a visible read-only
  fallback. Original bytes remain untouched; repair/rename the file and restart.
- Saves use a same-directory temporary file, flush/fsync and atomic replacement.
  Revision checks catch ordinary external edits, not concurrent cross-process
  transactions. Multiple simultaneous settings writers are unsupported.
- Logs: `logs/airboard.jsonl`, default max 1 MiB plus three backups. The event
  allowlist excludes arbitrary payloads/exception values; records contain UTC time,
  level, event ID and optional exception class. File failure falls back to stderr
  with visible feedback. Handlers are closed during shutdown.
- Storage paths resolving outside the selected workspace are rejected. Environments,
  settings, logs, caches and build output are Git-ignored and stay in the workspace.

## Quality gates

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

The build verifier builds sdist then wheel, creates a fresh `.tmp/build-validation-*`
environment, installs runtime locks and wheel, asserts imports come from that
environment, reads packaged defaults, checks dependencies and runs native/Qt smoke.
Artifacts remain in the ignored validation directory. This does not certify a
frozen EXE or a clean Windows VM.

`scripts/lock_dependencies.py` is for deliberate updates only. It resolves binary
wheels from PyPI, validates artifact origins/digests, and generates three complete
locks: bootstrap (1 package), runtime (21), dev (45, including runtime). Review the
diff and rerun gates after updating. Ordinary setup uses existing locks. Locks are
specific to Windows x64 / Python 3.12; no Linux/ARM compatibility is claimed.

## Acceptance evidence and limits

Local result: 66 tests passed; core 98.33% and total 97.13% branch-inclusive coverage;
Ruff lint/format and strict Mypy passed; native imports/basic array/color/Qt operations
passed; pip check passed; fresh wheel smoke passed. See PROGRESS for current Git/CI
evidence and exact handoff state.

Verified feature CI: [46249506654](https://github.com/Tutran100206/AirBoard/actions/runs/46249506654)
at `e086798`, including the final Node 24 action pins. All steps passed. The native
Windows console entry point was also started and closed successfully with
`airboard.exe --smoke-test`; this is the venv launcher, not a standalone distribution.

Native Windows rendering was inspected and text was readable. Offscreen Qt on the
host rendered missing font glyphs, so offscreen tests validate interactions and
lifecycle rather than typography. Full multi-DPI/theme/accessibility acceptance is
a later UI gate. No camera accuracy, physical latency, SDK telemetry, drawing,
overlay or clean-machine EXE result is claimed.

CI uses Windows 2022/Python 3.12.6 with separate quality/test/build steps, immutable
official action pins and contents-read token permission. Hardware/model/performance
tests are not enabled. No private images or model downloads are needed.

References: [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/),
[setuptools configuration](https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html),
[pytest-qt tutorial](https://pytest-qt.readthedocs.io/en/latest/tutorial.html),
[GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use).
