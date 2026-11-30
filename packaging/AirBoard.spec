# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

root = Path(SPECPATH).resolve().parent
source = root / "src" / "airboard"

analysis = Analysis(
    [str(source / "__main__.py")],
    pathex=[str(root / "src")],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[
        (str(source / "config" / "*.json"), "airboard/config"),
        (str(root / "assets" / "models" / "hand_landmarker.task"), "assets/models"),
    ],
    excludes=["certifi", "tkinter", "sounddevice", "PySide6.QtNetwork"],
    hooksconfig={"matplotlib": {"backends": ["Agg"]}},
    module_collection_mode={"PySide6": "py", "shiboken6": "py"},
)

qt_plugins = {
    "pyside6/plugins/imageformats/qjpeg.dll",
    "pyside6/plugins/platforms/qoffscreen.dll",
    "pyside6/plugins/platforms/qwindows.dll",
    "pyside6/plugins/styles/qmodernwindowsstyle.dll",
}


def include_binary(destination: str) -> bool:
    name = Path(destination).as_posix().lower()
    leaf = Path(name).name
    if name.startswith("pyside6/plugins/"):
        return name in qt_plugins
    # DirectShow is built into cv2. Windows 11 provides its own UCRT.
    return not leaf.startswith(("opencv_videoio_ffmpeg", "api-ms-win-")) and leaf not in {
        "ucrtbase.dll",
        "opengl32sw.dll",
        "qt6network.dll",
        "qt6svg.dll",
        "libcrypto-3-x64.dll",
        "libssl-3-x64.dll",
    }


analysis.binaries = [entry for entry in analysis.binaries if include_binary(entry[0])]
archive = PYZ(analysis.pure)
exe = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="AirBoard",
    console=False,
    upx=False,
)
bundle = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    upx=False,
    name="AirBoard",
)
