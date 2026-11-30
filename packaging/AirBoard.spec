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
    excludes=["tkinter"],
    hooksconfig={"matplotlib": {"backends": ["Agg"]}},
)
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
