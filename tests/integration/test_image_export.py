"""Shared rasterization and on-disk Qt export results."""

import pytest
from PySide6.QtGui import QImage

from airboard.application.projects import ExportImage, ImageFormat, ProjectError
from airboard.domain.canvas import CanvasDocument
from airboard.presentation.raster import encode_image
from tests.integration.test_projects import sample_board


def test_png_preserves_alpha_and_jpeg_flattens_background(qapp):
    page = sample_board().page
    png = QImage.fromData(encode_image(ExportImage(page, ImageFormat.PNG, 2, True)))
    jpeg = QImage.fromData(encode_image(ExportImage(page, ImageFormat.JPEG, 1, True)))
    assert (png.width(), png.height()) == (960, 540)
    assert (jpeg.width(), jpeg.height()) == (480, 270)
    assert png.pixelColor(0, 0).alpha() == 0
    assert png.pixelColor(24, 18).alpha() == 128
    assert jpeg.pixelColor(0, 0).getRgb() == (255, 255, 255, 255)


def test_export_rejects_excessive_raster_allocation():
    page = CanvasDocument.blank(10_000, 10_000).page
    with pytest.raises(ProjectError, match="too large"):
        ExportImage(page, ImageFormat.PNG, 1, False)
