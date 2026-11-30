# AirBoard third-party notices

`PACKAGE-MANIFEST.json` lists every collected file before the manifest was written,
its SHA-256 digest, and the pinned build and runtime package versions. A listed
runtime package may contribute code, binaries, data or only its upstream notices
after analysis. `LICENSES` preserves wheel notices and the CPython license file
from the build interpreter.

| Component | Distribution and upstream material |
| --- | --- |
| CPython | PSF and bundled component notices in `LICENSES/CPython.txt`. [Python source releases](https://www.python.org/downloads/source/) |
| PySide6 Essentials, Shiboken6 and Qt | LGPLv3 texts in `LICENSES/upstream`. Qt libraries, bindings and plugins are separate files in `_internal`. [Qt 6.12 licensing](https://doc.qt.io/qt-6/licensing.html) · [Qt third-party components](https://doc.qt.io/qt-6/licenses-used-in-qt.html) · [Binding source](https://code.qt.io/cgit/pyside/pyside-setup.git/) · [Qt source archives](https://download.qt.io/official_releases/qt/6.12/) |
| OpenCV and NumPy | Exact wheel notices and bundled third-party attributions under `LICENSES/opencv-contrib-python` and `LICENSES/numpy`. [OpenCV source](https://github.com/opencv/opencv) · [NumPy source](https://github.com/numpy/numpy) |
| MediaPipe CPU runtime and Hand Landmarker Full FP16 model | Apache 2.0. The SDK text is under `LICENSES/mediapipe`. `_internal/airboard/config/hand_landmarker.json` records the model origin, version, integrity digest and license. [SDK source](https://github.com/google-ai-edge/mediapipe) · [Model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| PyInstaller and FlatBuffers | PyInstaller bootloader notices and the distribution exception are under `LICENSES/pyinstaller`. The FlatBuffers upstream license is in `LICENSES/upstream/FlatBuffers.txt`. [FlatBuffers source](https://github.com/google/flatbuffers/tree/v25.12.19) |
| Microsoft runtime files | The manifest lists the Windows runtime DLLs collected by PyInstaller. Their source and redistribution basis are part of the release review. [Microsoft Visual C++ redistribution](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) |

The bundled Qt texts were copied from the QtBase v6.12.0
[LGPLv3](https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/LGPL-3.0-only.txt)
and [GPLv3](https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/GPL-3.0-only.txt) files.
FlatBuffers was copied from its
[v25.12.19 license](https://github.com/google/flatbuffers/blob/v25.12.19/LICENSE).

For a release under LGPL, verify that users can replace the Qt libraries and
bindings for modifications and debugging, and arrange access to the exact
corresponding sources under the distributor's control. Review separately
collected native runtimes and components with their own source obligations.
See the [Qt distribution obligations](https://www.qt.io/development/download-open-source).
