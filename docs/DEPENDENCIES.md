# Dependency candidates and compatibility evidence

As of 2026-11-30, for Windows x64 / CPython 3.12.6. The Phase 1 dependency
baseline passed hash-checked installation, `pip check`, native imports and CV,
array and Qt smoke checks. Phase 5 revised the MediaPipe pin after measuring
SDK network traffic.

Install sources are now `requirements/runtime.lock` (20 packages), `dev.lock`
(44 packages including runtime), and `bootstrap.lock` (pip 25.3). Every wheel has
an exact version and SHA-256. Runtime is verified to be an exact subset of dev.
Build tools added in Phase 1: build 1.6.1, setuptools 84.2.1 and wheel 0.48.0,
including their resolved transitive dependencies. No global packages were changed.

## Adopted direct packages

| Role | Distribution/version | Evidence for this host |
| --- | --- | --- |
| Hand tracking | `mediapipe==0.10.33` | Hash-verified Windows amd64 wheel. CPU VIDEO inference, gesture replay and Windows network audit passed. |
| Camera/vision | `opencv-contrib-python==5.1.0.95` | cp37 abi3 amd64 wheel; Python >=3.9 uses NumPy >=2 |
| Arrays | `numpy==2.5.5` | Python >=3.12; cp312 amd64 wheel |
| Qt UI | `PySide6-Essentials==6.12.0` | Python >=3.10,<3.16; cp310 abi3 amd64 wheel |
| Tests | `pytest==9.2.0` | Python >=3.10; universal wheel |
| Coverage | `pytest-cov==7.1.0` | Python >=3.9; universal wheel |
| Qt testing | `pytest-qt==4.5.0` | Python >=3.9; universal wheel |
| Lint/format | `ruff==0.17.6` | Python >=3.7; Windows amd64 wheel |
| Types | `mypy==2.4.1` | Python >=3.10; cp312 amd64 wheel |
| Windows packaging | `pyinstaller==6.22.3` | Python >=3.8,<3.16; Windows amd64 wheel |

The [machine-readable evidence](evidence/dependency-resolution.json) records all
42 resolved packages, including the 10 direct candidates, exact versions, wheel
URLs, SHA-256 digests, requirement metadata and interpreter/platform environment.
It is historical Phase 0 evidence, sanitized from pip's dry-run report. No credentials or private index URL are
included. The upstream wheel digests identify candidates; Phase 0 did not install
or independently execute/validate the wheel contents.

## Historical Phase 0 compatibility check

`python -m pip --isolated install --dry-run --ignore-installed --only-binary=:all:
--no-cache-dir --disable-pip-version-check --index-url https://pypi.org/simple
--report E:\AirBoard\.cache\dependency-resolution.json` with the original ten
candidate pins completed with **exit code 0** and a 42-package resolution.

`TEMP`, `TMP` and the task cache location were scoped to the workspace for this
process. The dry-run printed pip's user-install fallback notice because global
site-packages is not writable; **no install happened**. Nothing was installed into
user or system Python. This validates available binary distributions and declared
dependency constraints for the observed interpreter, not native ABI/behavior.

## Dependency decisions and remaining gates

- MediaPipe's metadata requires `opencv-contrib-python`. Installing any additional
  OpenCV distribution would duplicate `cv2`; use only the chosen one.
- Qt Essentials includes the needed QtCore/QtGui/QtWidgets modules and avoids
  unused WebEngine/PDF/Addons. Import namespace remains `PySide6`.
- One Euro filtering will be a small typed domain implementation based on the
  published algorithm; attribute any reused source and preserve its license.
- `matplotlib`, `sounddevice`, etc. appear because upstream MediaPipe requires
  them. They do not authorize audio capture or new application features. Do not
  bypass upstream dependency checks to trim them without a supported strategy.
- Phase 1 created `.venv`, confirmed import/Qt smoke and `pip check`, pinned the
  build backend, and verified a built wheel with runtime locks in a fresh local
  environment. `scripts/lock_dependencies.py` is the deliberate regeneration tool;
  normal bootstrap installs existing locks and never re-resolves versions.
- Phase 2 verified version 1 of the Full FP16 Hand Landmarker, 7,819,105 bytes,
  against the published SHA-256 and Apache-2.0 model card. The pinned manifest,
  setup command and CPU VIDEO validation are described in [VISION](VISION.md).
  Dependency locks are unchanged.
- Phase 5 moved from MediaPipe 1.2.3 to 0.10.33 after observing metrics egress.
  The regenerated locks removed the now-unused certifi dependency. A controlled
  ETW run with 0.10.33 recorded zero SDK network events, with a passing TCP, UDP
  and name-lookup control. Repeat the audit for future SDK pin changes.
  [Phase 5 evidence](MVP_ACCEPTANCE.md#offline-and-privacy-assessment)
- PyInstaller native-library/model hooks and Qt/model license redistribution are
  release gates. A successful resolver does not validate a standalone executable.

## Primary sources checked

- [MediaPipe Python setup](https://developers.google.com/edge/mediapipe/solutions/setup_python)
- [MediaPipe 0.10.33 package](https://pypi.org/project/mediapipe/0.10.33/)
- [MediaPipe 1.2.3 package/privacy notice](https://pypi.org/project/mediapipe/1.2.3/#privacy-notice)
- [OpenCV packaging guidance](https://pypi.org/project/opencv-python/)
- [OpenCV contrib metadata](https://pypi.org/pypi/opencv-contrib-python/json)
- [NumPy metadata](https://pypi.org/pypi/numpy/json)
- [Qt for Python getting started](https://doc.qt.io/qtforpython-6/gettingstarted.html)
- [PySide6 Essentials 6.12.0](https://pypi.org/project/PySide6-Essentials/6.12.0/)
- [One Euro filter authors](https://gery.casiez.net/1euro/)

The PyPI JSON metadata for each tool above was inspected; historical resolution
evidence and current executable lock files serve distinct purposes.
