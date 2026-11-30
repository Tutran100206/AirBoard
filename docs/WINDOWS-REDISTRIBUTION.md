# Windows bundle redistribution review

Reviewed on 2026-11-30. The scope is the Windows x64 PyInstaller folder and
its portable ZIP. Use `PACKAGE-MANIFEST.json` in the specific ZIP to identify
the exact files, hashes and pinned wheels. The review covers the operator-tested
`0.1.0.dev0` bundle and the subsequently trimmed review build.

## Source and notice inventory

The archives in the [source inventory](evidence/phase8-redistribution-sources.json)
are staged locally in `dist/windows/sources`. A publisher digest is recorded
where one was checked. GitHub-generated archives are keyed by the reviewed
commit or release tag. Their local SHA-256 identifies the staged copy.

| Component in the review build | Source and redistribution evidence |
| --- | --- |
| QtCore, QtGui, QtWidgets and selected plugins | QtBase 6.12.0 publisher archive and digest. Windows, offscreen, JPEG and Windows style plugins are QtBase components. LGPLv3 and GPLv3 texts travel with the bundle. [Qt licensing](https://doc.qt.io/qt-6/licensing.html) · [Third-party attributions](https://doc.qt.io/qt-6/licenses-used-in-qt.html) |
| PySide6 Essentials and Shiboken6 6.12.0 | Both bindings trace to the PySide/Shiboken 6.12.0 publisher source archive. The binding initializers, extensions and DLLs are separate package files. [Qt for Python source and build guide](https://doc.qt.io/qtforpython-6/building_from_source/index.html) |
| OpenCV Contrib 5.1.0.95 | Official source distribution plus wheel notices. The wheel build pins OpenCV `e4f78fbc` and opencv_contrib `b67a8551`. The frozen app opens local cameras through DirectShow compiled into `cv2.pyd`. [Wheel build recipe and submodules](https://github.com/opencv/opencv-python/tree/95) · [Package files](https://pypi.org/project/opencv-contrib-python/5.1.0.95/#files) |
| NumPy 2.5.5 and OpenBLAS | The NumPy source distribution is staged. The linked ILP64 `scipy-openblas64` release is `0.3.34.237.2`. The Windows wheel's PyPI publisher provenance identifies the staged build-recipe commit `596ed7c4`, which pins OpenBLAS `1ad90fb1`. NumPy's wheel notice includes a GCC runtime statically linked into the OpenBLAS DLL. [NumPy package files](https://pypi.org/project/numpy/2.5.5/#files) · [OpenBLAS wheel provenance](https://pypi.org/project/scipy-openblas64/0.3.34.237.2/#files) · [Windows build recipe](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/.github/workflows/windows.yml) |
| MediaPipe 0.10.33 and the Hand Landmarker | The SDK tag and stageable source archive match the wheel version. The pinned Full FP16 model has its own publisher origin, card and exact SHA-256 in the app configuration. The MediaPipe wheel includes Apache 2.0. [SDK release](https://github.com/google-ai-edge/mediapipe/releases/tag/v0.10.33) · [Model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| CPython 3.12.6 and OpenSSL 3.0.15 | The CPython source archive is staged and the Windows interpreter notice accompanies the package. The Python `_ssl` and `_hashlib` extensions use the interpreter's OpenSSL libraries. The review build includes the OpenSSL 3.0.15 Apache 2.0 license. [Python 3.12.6](https://www.python.org/downloads/release/python-3126/) · [OpenSSL 3.0.15](https://github.com/openssl/openssl/releases/tag/openssl-3.0.15) |
| Other Python packages and PyInstaller | Review the pinned versions in the manifest and the copied notices. Matplotlib and Pillow publisher source archives are staged. Their notices cover bundled components and fonts. PyInstaller's bootloader distribution exception and the FlatBuffers upstream text are included. [PyInstaller license](https://pyinstaller.org/en/stable/license.html) · [FlatBuffers 25.12.19](https://github.com/google/flatbuffers/tree/v25.12.19) |
| Microsoft Visual C++ runtime | PyInstaller collected `VCRUNTIME140*.dll` from the interpreter and wheel directories and `MSVCP140*.dll` from the Qt and NumPy wheels. PE imports confirm the required Microsoft runtime and the NumPy wheel's renamed `msvcp140-*.dll`. Microsoft publishes its REDIST terms for object code. The applicable distribution permission and required recipient terms for these copies are open. [Microsoft redistribution terms](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) · [Visual Studio 2022 REDIST list](https://learn.microsoft.com/visualstudio/releases/2022/redistribution) |

## Package changes from the audit

- OpenCV's original FFmpeg plugin matches the upstream Git blob at `11bef4e1`.
  The corresponding `7e0f58e4` source branch is staged for traceability. The
  review build omits the plugin. Camera capture uses DirectShow, and the frozen
  smoke check verifies that DirectShow is built in. [Original binary tree](https://github.com/opencv/opencv_3rdparty/tree/11bef4e1575a7f3c1577e726c1d7845ea02bce45/ffmpeg) · [Source tree](https://github.com/opencv/opencv_3rdparty/tree/7e0f58e459a06b8a9ae6247923d619d24582fe79/sources)
- Exclude the optional SoundDevice module and PortAudio/ASIO binaries. AirBoard
  uses MediaPipe vision and its audio adapter already handles an unavailable
  SoundDevice import. Exclude Matplotlib's optional `certifi` import for HTTPS
  downloads and include the pinned `typing-extensions` notice for its shipped
  module. Keep Qt's Windows/offscreen platforms, JPEG reader and
  Windows style. This removes the unused Qt network, SVG and software OpenGL
  binaries, including OpenSSL copies sourced from the build host's `PATH`.
- Rely on Windows 11's system Universal CRT and API set forwarders.
  [Microsoft Universal CRT deployment](https://learn.microsoft.com/cpp/windows/universal-crt-deployment?view=msvc-160)
- Keep replaceable Qt and binding files outside the executable and document
  compatible rebuild and replacement steps in the shipped third-party notices.
  The publisher QtBase and PySide/Shiboken source archives must accompany a
  distributed binary with equivalent download access. [Qt LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations)

## Publication status

The operator chose a personal test build in the private repository and deferred
the Windows VM trial. The earlier Wi-Fi-off webcam result refers to the original
ZIP. The trimmed package passed build-host validation with generated model input.

Before distributing a release, confirm the permission and terms for the app-local
Microsoft runtime files or use a verified build that obtains the runtime from
Microsoft separately. Finish identifying the exact Windows GCC runtime source
and any toolchain patches used by the OpenBLAS wheel, and attach the exact
corresponding sources alongside the released ZIP. The matching OpenBLAS recipe
and OpenBLAS code are staged. The inventory alone does not close those items.

`v1.0.0` has not been tagged or published.
