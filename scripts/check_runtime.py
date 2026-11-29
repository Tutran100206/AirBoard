"""Exercise native imports and basic array/CV/Qt operations without a webcam."""

import importlib.metadata
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["MPLCONFIGDIR"] = str(ROOT / ".cache" / "matplotlib")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    """Fail if native packages cannot import or their basic public API is missing."""
    import cv2
    import mediapipe as mp
    import numpy as np
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication

    image = np.zeros((8, 8, 3), dtype=np.uint8)
    assert cv2.cvtColor(image, cv2.COLOR_BGR2RGB).shape == (8, 8, 3)
    assert mp.tasks.vision.HandLandmarker is not None
    app = QApplication.instance() or QApplication([])
    raster = QImage(8, 8, QImage.Format.Format_RGB32)
    raster.fill(QColor("#123456"))
    assert raster.pixelColor(0, 0).name() == "#123456"
    app.processEvents()
    names = ("mediapipe", "opencv-contrib-python", "numpy", "PySide6-Essentials")
    versions = {name: importlib.metadata.version(name) for name in names}
    installed = {dist.metadata["Name"].lower() for dist in importlib.metadata.distributions()}
    cv_distributions = {name for name in installed if name.startswith("opencv-")}
    assert cv_distributions == {"opencv-contrib-python"}, cv_distributions
    print(json.dumps({"native_smoke": "passed", "versions": versions}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
