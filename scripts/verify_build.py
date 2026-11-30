"""Build sdist/wheel, then install and exercise it in a fresh workspace-local venv."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    """Reconstruct runtime from hashes; prevent source checkout masking wheel errors."""
    root = Path(__file__).resolve().parents[1]
    temporary = root / ".tmp"
    temporary.mkdir(exist_ok=True)
    environment = {
        **os.environ,
        "TEMP": str(temporary),
        "TMP": str(temporary),
        "MPLCONFIGDIR": str(root / ".cache" / "matplotlib"),
        "QT_QPA_PLATFORM": "offscreen",
    }
    environment.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory(prefix="build-validation-", dir=temporary) as directory:
        _verify(root, Path(directory), environment)
    return 0


def _verify(root: Path, destination: Path, environment: dict[str, str]) -> None:
    """Install the new wheel in the temporary environment and exercise it."""

    def execute(arguments: list[str], *, cwd: Path = root) -> None:
        subprocess.run(arguments, check=True, cwd=cwd, env=environment)

    output = destination / "distributions"
    execute([sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output)])
    (wheel,) = output.glob("*.whl")
    virtual = destination / "runtime"
    execute([sys.executable, "-m", "venv", str(virtual)])
    python = str(virtual / "Scripts" / "python.exe")
    for name in ("bootstrap", "runtime"):
        execute(
            [
                python,
                "-m",
                "pip",
                "--isolated",
                "install",
                "--require-hashes",
                "--only-binary=:all:",
                "--disable-pip-version-check",
                "--index-url=https://pypi.org/simple",
                "--cache-dir",
                str(root / ".cache" / "pip"),
                "-r",
                str(root / "requirements" / f"{name}.lock"),
            ]
        )
    execute([python, "-m", "pip", "--isolated", "install", "--no-deps", str(wheel)])
    execute([python, "-m", "pip", "check"], cwd=destination)
    execute(
        [
            python,
            "-c",
            "from pathlib import Path; import airboard,sys; "
            "assert Path(airboard.__file__).is_relative_to(Path(sys.prefix)); "
            "from airboard.infrastructure.configuration import load_defaults; "
            "assert load_defaults().schema_version == 1; "
            "from importlib.resources import files; "
            "assert files('airboard.config').joinpath('hand_landmarker.json').is_file(); "
            "print('Installed wheel resources: passed')",
        ],
        cwd=destination,
    )
    execute([python, str(root / "scripts" / "check_runtime.py")], cwd=destination)
    for mode in ([], ["--vision"], ["--foundation"]):
        execute(
            [python, "-m", "airboard", "--workspace", str(destination), "--smoke-test", *mode],
            cwd=destination,
        )
    print(f"Fresh runtime wheel validation passed: {wheel.name}")


if __name__ == "__main__":
    raise SystemExit(main())
