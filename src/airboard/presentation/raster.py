"""Shared Qt vector paint operations and offscreen raster encoding."""

from uuid import UUID

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QImageWriter, QPainter, QPainterPath, QPen

from airboard.application.drawing import InkPreview
from airboard.application.projects import ExportImage, ImageFormat, ProjectError
from airboard.domain.canvas import CanvasPage, Stroke


def draw_ink(painter: QPainter, ink: InkPreview | Stroke) -> None:
    """Paint one vector object with its page-space style."""
    color = QColor(*ink.style.rgba)
    if len(ink.points) == 1:
        point = ink.points[0]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        radius = ink.style.width / 2
        painter.drawEllipse(QPointF(point.x, point.y), radius, radius)
        return
    rest = iter(ink.points)
    first = next(rest)
    path = QPainterPath(QPointF(first.x, first.y))
    for point in rest:
        path.lineTo(point.x, point.y)
    painter.setPen(
        QPen(
            color,
            ink.style.width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def draw_page(
    painter: QPainter,
    page: CanvasPage,
    rect: QRectF,
    erased: frozenset[UUID] = frozenset(),
    *,
    include_background: bool = True,
    visible: QRectF | None = None,
) -> None:
    """Paint within the active clip, optionally culling off-viewport outlines."""
    sx, sy = rect.width() / page.width, rect.height() / page.height
    bounds = None
    if visible is not None:
        area = visible.intersected(rect)
        if area.isEmpty():
            return
        # Allow antialiasing at the viewport edge before converting to page units.
        bounds = (
            (area.left() - rect.left() - 1) / sx,
            (area.top() - rect.top() - 1) / sy,
            (area.right() - rect.left() + 1) / sx,
            (area.bottom() - rect.top() + 1) / sy,
        )
    painter.save()
    try:
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        if include_background:
            painter.fillRect(rect, QColor(*page.background))
        painter.translate(rect.topLeft())
        painter.scale(sx, sy)
        for stroke in page.strokes:
            if stroke.id in erased:
                continue
            if bounds is not None:
                left, top, right, bottom = stroke.paint_bounds
                if right < bounds[0] or bottom < bounds[1] or left > bounds[2] or top > bounds[3]:
                    continue
            draw_ink(painter, stroke)
    finally:
        painter.restore()


def encode_image(request: ExportImage) -> bytes:
    """Rasterize a committed snapshot without reading widget or camera state."""
    width, height = request.size
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    if image.isNull():
        raise ProjectError("Could not allocate the export image. Select a smaller scale.")
    image.fill(
        Qt.GlobalColor.white if request.format == ImageFormat.JPEG else Qt.GlobalColor.transparent
    )
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        page = request.page
        draw_page(
            painter,
            page,
            QRectF(0, 0, page.width * request.scale, page.height * request.scale),
            include_background=request.include_background,
        )
    finally:
        painter.end()
    target = QBuffer()
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise ProjectError("Could not allocate the image encoder buffer.")
    try:
        writer = QImageWriter(target, QByteArray(request.format.value.encode("ascii")))
        writer.setQuality(95)
        if not writer.write(image):
            raise ProjectError("Unable to encode the image in the selected format.")
        return bytes(target.data().data())
    finally:
        target.close()
