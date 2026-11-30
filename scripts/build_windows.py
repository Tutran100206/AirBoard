"""Build a hash-pinned AirBoard Windows folder and portable candidate ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from airboard import __version__
from airboard.infrastructure.vision_adapters import verified_model

ROOT = Path(__file__).resolve().parents[1]
MODEL = Path("assets/models/hand_landmarker.task")
PACKAGING = ROOT / "packaging"
ARCHIVE = f"AirBoard-{__version__}-windows-x64.zip"


def digest(path: Path) -> str:
    """Hash an artifact without loading its entire content into RAM."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _pinned_packages() -> dict[str, str]:
    packages = {}
    for line in (ROOT / "requirements/runtime.lock").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, version = line.split()[0].split("==")
            packages[name] = version
    for line in (ROOT / "requirements/dev.lock").read_text(encoding="utf-8").splitlines():
        if line.startswith(("pyinstaller==", "pyinstaller-hooks-contrib==", "typing-extensions==")):
            name, version = line.split()[0].split("==")
            packages[name] = version
    for name, version in packages.items():
        if distribution(name).version != version:
            raise RuntimeError(f"Install the pinned {name}=={version} in the development venv.")
    return packages


def _licenses(bundle: Path, packages: dict[str, str]) -> None:
    notices = bundle / "LICENSES"
    shutil.copytree(PACKAGING / "licenses", notices / "upstream")
    shutil.copy2(Path(sys.base_prefix, "LICENSE.txt"), notices / "CPython.txt")
    shutil.copy2(PACKAGING / "THIRD-PARTY.md", bundle / "THIRD-PARTY.md")
    shutil.copy2(PACKAGING / "QUICK-START.md", bundle / "QUICK-START.md")
    for name in sorted(packages):
        copied = 0
        package = distribution(name)
        for entry in package.files or ():
            if not entry.name.lower().startswith(("license", "notice", "copying")):
                continue
            if entry.name == "LicenseRef-Qt-Commercial.txt" or ".." in entry.parts:
                continue
            src = package.locate_file(entry)
            if not src.is_file():
                continue
            target = notices / name / Path(str(entry))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
            copied += 1
        if not copied and name not in {"pyside6-essentials", "shiboken6", "flatbuffers"}:
            raise RuntimeError(f"No upstream notice found in the pinned {name} wheel.")


def _inventory(bundle: Path, packages: dict[str, str]) -> None:
    data = {
        "schema_version": 1,
        "airboard_version": __version__,
        "build_python": platform.python_version(),
        "resource_model_sha256": digest(bundle / "_internal" / MODEL),
        "pinned_build_and_runtime_packages": packages,
        "files_before_manifest": [
            {
                "path": path.relative_to(bundle).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for path in sorted(bundle.rglob("*"))
            if path.is_file()
        ],
    }
    (bundle / "PACKAGE-MANIFEST.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )


def build(output: Path) -> None:
    """Validate inputs and publish a complete candidate under a fresh output path."""
    if sys.platform != "win32" or platform.machine().upper() not in ("AMD64", "X86_64"):
        raise RuntimeError("Build this candidate using Windows x64 and the project venv.")
    if output == ROOT or not output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Choose a new output directory inside the AirBoard workspace.")
    packages = _pinned_packages()
    verified_model(ROOT / MODEL)
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    env = {
        **os.environ,
        "PYINSTALLER_CONFIG_DIR": str(ROOT / ".cache" / "pyinstaller"),
        "MPLCONFIGDIR": str(ROOT / ".cache" / "matplotlib"),
        "TEMP": str(scratch),
        "TMP": str(scratch),
    }
    with TemporaryDirectory(prefix="phase8-build-", dir=scratch) as temporary:
        staging = Path(temporary)
        result = staging / "distribution"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--distpath",
                str(result),
                "--workpath",
                str(staging / "analysis"),
                str(PACKAGING / "AirBoard.spec"),
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )
        bundle = result / "AirBoard"
        verified_model(bundle / "_internal" / MODEL)
        _licenses(bundle, packages)
        _inventory(bundle, packages)
        archive = result / ARCHIVE
        with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=5) as zipped:
            for path in sorted(bundle.rglob("*")):
                if path.is_file():
                    zipped.write(path, path.relative_to(result).as_posix())
        (result / f"{ARCHIVE}.sha256").write_text(
            f"{digest(archive)}  {ARCHIVE}\n", encoding="ascii"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        result.rename(output)


def main() -> None:
    """Run the workspace build with an explicit, non-clobbering destination."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "windows")
    options = parser.parse_args()
    output = options.output.resolve()
    build(output)
    print(f"Windows executable: {output / 'AirBoard' / 'AirBoard.exe'}")
    print(f"Portable ZIP: {output / ARCHIVE}")


if __name__ == "__main__":
    main()
