"""Shared rasterization and on-disk Qt export results."""

from dataclasses import replace
from uuid import uuid4

import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

from airboard.application.projects import ExportImage, ImageFormat, ProjectError
from airboard.domain.canvas import CanvasDocument, InkStyle, Stroke
from airboard.domain.geometry import Point
from airboard.presentation.raster import draw_page, encode_image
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


def test_culling_preserves_visible_pixels_and_cut_stroke_caps(qapp):
    style = InkStyle((15, 55, 110, 180), 4)
    strokes = (
        Stroke(uuid4(), style, (Point(10, 20), Point(85, 20))),
        Stroke(uuid4(), style, (Point(85, 50),)),
        Stroke(uuid4(), style, (Point(190, 80), Point(190, 90))),
    )
    page = replace(CanvasDocument.blank(200, 100).page, strokes=strokes)
    rect, clip = QRectF(-130, -7, 400, 200), QRectF(10, 10, 29, 41)

    def paint(visible):
        image = QImage(90, 80, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(clip)
        try:
            draw_page(painter, page, rect, visible=visible)
        finally:
            painter.end()
        return image

    actual = paint(clip)
    assert actual == paint(None)
    assert actual.pixelColor(2, 20).alpha() == 0
    assert actual.pixelColor(35, 33).getRgb() != (255, 255, 255, 255)
