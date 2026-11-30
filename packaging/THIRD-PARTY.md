# AirBoard third-party notices

`PACKAGE-MANIFEST.json` lists every collected file before the manifest was written,
its SHA-256 digest, and the pinned build and runtime package versions. A listed
runtime package may contribute code, binaries, data or only its upstream notices
after analysis. `LICENSES` preserves wheel notices and the CPython license file
from the build interpreter.

| Component | Distribution and upstream material |
| --- | --- |
| CPython 3.12.6 and OpenSSL 3.0.15 | PSF and bundled component notices in `LICENSES/CPython.txt`. The separate OpenSSL license is in `LICENSES/upstream/OpenSSL-3.0.15.txt`. [CPython source](https://www.python.org/downloads/release/python-3126/) · [OpenSSL source](https://github.com/openssl/openssl/releases/tag/openssl-3.0.15) |
| QtBase, PySide6 Essentials and Shiboken6 6.12.0 | LGPLv3. The LGPLv3 and GPLv3 texts are in `LICENSES/upstream`. [Qt licensing and component notices](https://doc.qt.io/qt-6/licensing.html) · [QtBase source archive](https://download.qt.io/archive/qt/6.12/6.12.0/submodules/) · [PySide6 and Shiboken6 source archive](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/) |
| OpenCV Contrib 5.1.0.95 | Apache 2.0 and bundled component notices in `LICENSES/opencv-contrib-python`. The frozen app uses the in-process DirectShow camera backend. [Exact wheel release and source distribution](https://pypi.org/project/opencv-contrib-python/5.1.0.95/#files) |
| NumPy 2.5.5 and OpenBLAS | BSD and bundled component notices, including the GCC runtime and its exception, in `LICENSES/numpy`. [NumPy source distribution](https://pypi.org/project/numpy/2.5.5/#files) · [OpenBLAS build recipe](https://github.com/MacPython/openblas-libs/tree/596ed7c42625e6a85b03cd1112b019d2e4c4b350) |
| MediaPipe CPU runtime and Hand Landmarker Full FP16 model | Apache 2.0. The SDK text is under `LICENSES/mediapipe`. `_internal/airboard/config/hand_landmarker.json` records the model origin, version, integrity digest and license. [MediaPipe 0.10.33 source](https://github.com/google-ai-edge/mediapipe/releases/tag/v0.10.33) · [Model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| Python dependencies, PyInstaller and FlatBuffers | The manifest records exact package versions. The corresponding wheel notices, including PyInstaller's distribution exception, are under `LICENSES`. [PyInstaller 6.22.3 source](https://pypi.org/project/pyinstaller/6.22.3/#files) · [FlatBuffers 25.12.19 source](https://github.com/google/flatbuffers/tree/v25.12.19) |
| Microsoft Visual C++ runtime | The file inventory identifies the app-local CRT binaries collected from the build interpreter and wheels. The distributor's basis for including these files must be verified against Microsoft's terms before publication. [Microsoft Visual C++ redistribution](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) |

The bundled Qt texts were copied from the QtBase v6.12.0
[LGPLv3](https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/LGPL-3.0-only.txt)
and [GPLv3](https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/GPL-3.0-only.txt) files.
FlatBuffers was copied from its
[v25.12.19 license](https://github.com/google/flatbuffers/blob/v25.12.19/LICENSE).

## Modifying or replacing the LGPL libraries

The LGPL libraries are loaded from files in `_internal/PySide6` and
`_internal/shiboken6`. Close AirBoard and work on a copy of the extracted bundle.
Build the corresponding QtBase and PySide/Shiboken sources for Windows x64
with a compatible MSVC runtime and CPython ABI. Replace the matching DLLs,
plugins, binding modules and Python files in those two directories, keeping the
directory structure. Start `AirBoard.exe` from the modified bundle. You may
modify these libraries and reverse engineer the application to debug your
changes to them under LGPLv3. [Qt Windows build guide](https://doc.qt.io/qt-6/windows-building.html)
· [PySide build guide](https://doc.qt.io/qtforpython-6/building_from_source/index.html)

When a release is distributed, the distributor must supply the exact QtBase
and PySide/Shiboken source archives with the same download access as the binary.
[Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations)
