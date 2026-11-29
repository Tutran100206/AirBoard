"""Explicit online setup only: fetch and verify the pinned model, never at app startup."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    manifest = json.loads((ROOT / "src/airboard/config/hand_landmarker.json").read_text())
    target = ROOT / "assets/models" / manifest["filename"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.resolve().is_relative_to(ROOT):
        raise ValueError("Model target must stay in the workspace.")
    if target.exists():
        with target.open("rb") as stream:
            data = stream.read(manifest["size_bytes"] + 1)
        if (
            len(data) == manifest["size_bytes"]
            and hashlib.sha256(data).hexdigest() == manifest["sha256"]
        ):
            print("Verified existing local model.")
            return
        raise ValueError("Existing model is invalid; move it aside explicitly before retrying.")
    with urlopen(manifest["source_url"], timeout=60) as response:
        if not response.url.startswith("https://storage.googleapis.com/mediapipe-models/"):
            raise ValueError("Unexpected model download origin.")
        data = response.read(manifest["size_bytes"] + 1)
    if (
        len(data) != manifest["size_bytes"]
        or hashlib.sha256(data).hexdigest() != manifest["sha256"]
    ):
        raise ValueError("Downloaded model failed digest verification.")
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Windows rename fails if a concurrently created destination exists.
        temporary.rename(target)
        print(f"Installed verified model: {manifest['sha256']}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
