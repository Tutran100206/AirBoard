# Dependency candidates and compatibility evidence

As of 2026-11-29, for Windows x64 / CPython 3.12.6. These are **candidate pins**, not
an installed environment or final lock. Phase 1 must validate them before adoption.

## Proposed direct packages

| Role | Distribution/version | Evidence for this host |
| --- | --- | --- |
| Hand tracking | `mediapipe==1.2.3` | Windows amd64 wheel; official setup supports Python 3.12 |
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
It is sanitized from pip's dry-run report. No credentials or private index URL are
included. The upstream wheel digests identify candidates; Phase 0 did not install
or independently execute/validate the wheel contents.

## Executed compatibility check

`python -m pip --isolated install --dry-run --ignore-installed --only-binary=:all:
--no-cache-dir --disable-pip-version-check --index-url https://pypi.org/simple
--report E:\AirBoard\.cache\dependency-resolution.json` followed by the ten exact
pins above completed with **exit code 0** and a 42-package resolution.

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
- Phase 1 creates `.venv`, confirms install/import/Qt smoke and `pip check`, pins
  the build backend, writes full hashed runtime/development locks, and verifies
  clean reinstall. Re-resolve only deliberately, review changed transitive pins.
- Phase 2 records the model URL/version/license/SHA-256, provisions it explicitly,
  and loads it through the actual SDK. No model was downloaded in Phase 0.
- Verify metrics/telemetry configuration and network-disabled behavior; the
  upstream MediaPipe notice mentions usage/performance metrics, even though image
  processing is local. Offline/privacy readiness is currently unverified.
- PyInstaller native-library/model hooks and Qt/model license redistribution are
  release gates. A successful resolver does not validate a standalone executable.

## Primary sources checked

- [MediaPipe Python setup](https://developers.google.com/edge/mediapipe/solutions/setup_python)
- [MediaPipe 1.2.3 package](https://pypi.org/project/mediapipe/1.2.3/)
- [OpenCV packaging guidance](https://pypi.org/project/opencv-python/)
- [OpenCV contrib metadata](https://pypi.org/pypi/opencv-contrib-python/json)
- [NumPy metadata](https://pypi.org/pypi/numpy/json)
- [Qt for Python getting started](https://doc.qt.io/qtforpython-6/gettingstarted.html)
- [PySide6 Essentials 6.12.0](https://pypi.org/project/PySide6-Essentials/6.12.0/)
- [One Euro filter authors](https://gery.casiez.net/1euro/)

The PyPI JSON metadata for each tool above was inspected; its resolved
resolved dependency requirements and hashes are retained in the evidence file.
