"""Dependency inventories agree across metadata and clean-install inputs."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_lock(name: str) -> dict[str, str]:
    entries = {}
    for line in (ROOT / "requirements" / f"{name}.lock").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        match = re.fullmatch(r"([a-z0-9-]+)==([^ ]+) --hash=sha256:([a-f0-9]{64})", line)
        assert match, line
        assert match[1] not in entries
        entries[match[1]] = line
    assert entries
    return entries


def test_runtime_is_exact_subset_of_dev_and_has_single_opencv() -> None:
    runtime, dev = read_lock("runtime"), read_lock("dev")
    assert all(dev[name] == entry for name, entry in runtime.items())
    assert {name for name in dev if name.startswith("opencv-")} == {"opencv-contrib-python"}
    assert set(read_lock("bootstrap")) == {"pip"}


def test_project_metadata_matches_runtime_and_build_pins() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    direct = (ROOT / "requirements" / "runtime.in").read_text().splitlines()
    assert set(project["project"]["dependencies"]) == set(direct)
    dev = read_lock("dev")
    for pin in project["build-system"]["requires"]:
        name = pin.split("==")[0]
        assert dev[name].startswith(pin + " ")
