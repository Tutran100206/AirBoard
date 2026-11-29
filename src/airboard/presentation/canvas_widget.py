"""Aspect-fitted Qt canvas, pointer lifecycle and snapshot painting."""

from enum import StrEnum
from math import ceil, floor
from time import perf_counter_ns
from uuid import UUID

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QWidget

from airboard.application.drawing import DrawingSession, InkPreview
from airboard.application.vision import TimingWindow
from airboard.domain.canvas import RGBA, CanvasPage, DrawingLimitError, InkStyle, Stroke
from airboard.domain.geometry import Point

_MAX_CACHE_PIXELS = 16_000_000


class Tool(StrEnum):
    """Tools presented by the Phase 4 canvas."""

    PEN = "Pen"
    ERASER = "Eraser"


def _draw_ink(painter: QPainter, ink: InkPreview | Stroke) -> None:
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


class CanvasWidget(QWidget):
    """Translate local pointer input into drawing epochs and render immutable snapshots."""

    changed = Signal()
    notice = Signal(str)

    def __init__(self, drawing: DrawingSession) -> None:
        super().__init__()
        self._drawing = drawing
        self._epoch: int | None = None
        self._pointer: QPointF | None = None
        self._tool = Tool.PEN
        self._color: RGBA = (24, 39, 61, 255)
        self._ink_width = 6.0
        self._eraser_radius = 24.0
        self._surface = QColor("#e2e8f0")
        self._edge = QColor("#68768a")
        self._focus = QColor("#2156b9")
        self._layer = QImage()
        self._layer_page: CanvasPage | None = None
        self._layer_mask: frozenset[UUID] = frozenset()
        self._gesture: tuple[Point, bool, bool] | None = None
        self._paint_stamp: int | None = None
        self._gesture_timing = TimingWindow()
        self._paint_coalesced = 0
        self.setObjectName("drawing_canvas")
        self.setAccessibleName("Drawing canvas")
        self.setAccessibleDescription(
            "Draw or erase with the left mouse button. Escape cancels a stroke."
        )
        self.setMinimumSize(200, 150)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    @property
    def active(self) -> bool:
        """Whether mouse input currently owns a drawing draft."""
        return self._epoch is not None

    def page_rect(self) -> QRectF:
        """Return the letterboxed page in logical (device-independent) widget pixels."""
        page = self._drawing.document.page
        area = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        scale = min(area.width() / page.width, area.height() / page.height)
        width, height = page.width * scale, page.height * scale
        return QRectF(area.center().x() - width / 2, area.center().y() - height / 2, width, height)

    def document_point(self, position: QPointF) -> Point | None:
        """Inverse of the paint transform. Letterbox samples are rejected."""
        rect = self.page_rect()
        if not rect.contains(position) or rect.isEmpty():
            return None
        page = self._drawing.document.page
        x = (position.x() - rect.left()) / rect.width() * page.width
        y = (position.y() - rect.top()) / rect.height() * page.height
        # The contains check has already rejected exterior points. Clamp roundoff only.
        return Point(min(page.width, max(0.0, x)), min(page.height, max(0.0, y)))

    def show_gesture(
        self,
        point: Point | None,
        active: bool = False,
        erase: bool = False,
        captured_ns: int | None = None,
    ) -> None:
        """Show the board-owned hand cursor and mark an accepted sample for paint timing."""
        if point is None and self._gesture is None:
            return
        self._gesture = None if point is None else (point, active, erase)
        if captured_ns is not None and self._paint_stamp is not None:
            self._paint_coalesced += 1
        self._paint_stamp = captured_ns
        self.update()

    def gesture_metrics(self) -> str:
        """Expose only aggregate timings, with render throughput distinct from video."""
        timing = self._gesture_timing.snapshot()
        return (
            f"Canvas: {timing['fps']:.1f} FPS · Capture→paint p50/p95: "
            f"{timing['p50_ms']:.1f}/{timing['p95_ms']:.1f} ms · "
            f"Coalesced: {self._paint_coalesced}"
        )

    def gesture_measurements(self) -> dict[str, float | int]:
        """Return aggregate acceptance evidence without retaining frames or positions."""
        return {**self._gesture_timing.snapshot(), "coalesced": self._paint_coalesced}

    def set_appearance(self, surface: str, edge: str, focus: str) -> None:
        """Change the surround and focus indicator independently of paper and ink."""
        self._surface, self._edge, self._focus = QColor(surface), QColor(edge), QColor(focus)
        self.update()

    def set_brush(self, tool: Tool, color: RGBA, ink_width: float, eraser_radius: float) -> None:
        """End the current draft before switching a tool or its style."""
        self.finish_active()
        self._tool, self._color = tool, color
        self._ink_width, self._eraser_radius = ink_width, eraser_radius
        self.update()

    def finish_active(self) -> None:
        """Commit valid accepted samples on release, focus loss or page exit."""
        epoch, self._epoch = self._epoch, None
        if epoch is not None:
            try:
                self._drawing.finish(epoch)
            except DrawingLimitError as error:
                self.notice.emit(str(error))
            self.changed.emit()
            self.update()

    def cancel_active(self) -> bool:
        """Discard the current pointer draft, leaving committed strokes intact."""
        epoch, self._epoch = self._epoch, None
        if epoch is None:
            return False
        self._drawing.cancel(epoch)
        self.changed.emit()
        self.update()
        return True

    def _sample(self, position: QPointF) -> None:
        if self._epoch is None:
            return
        point = self.document_point(position)
        if point is None:
            self.finish_active()
            return
        try:
            accepted = self._drawing.update(self._epoch, point)
        except DrawingLimitError as error:
            self._epoch = None  # The drawing session retired the draft at the limit.
            self.changed.emit()
            self.notice.emit(str(error))
        else:
            if not accepted:
                self.finish_active()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        point = self.document_point(event.position())
        if point is None or self.active:
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._pointer = event.position()
        try:
            if self._tool == Tool.PEN:
                self._epoch = self._drawing.begin_pen(point, InkStyle(self._color, self._ink_width))
            else:
                self._epoch = self._drawing.begin_eraser(point, self._eraser_radius)
        except DrawingLimitError as error:
            self.notice.emit(str(error))
        else:
            self.changed.emit()
            event.accept()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._pointer = event.position()
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._sample(event.position())
        else:
            self.finish_active()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._sample(event.position())
            self.finish_active()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._pointer = None
        self.finish_active()
        self.update()
        super().leaveEvent(event)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        self.finish_active()
        self.update()
        super().focusOutEvent(event)

    def event(self, event: QEvent) -> bool:
        if event.type() in (
            QEvent.Type.UngrabMouse,
            QEvent.Type.Hide,
            QEvent.Type.Resize,
            QEvent.Type.DevicePixelRatioChange,
        ) and hasattr(self, "_epoch"):
            self.finish_active()
        return super().event(event)

    def _draw_page(
        self, painter: QPainter, page: CanvasPage, rect: QRectF, erased: frozenset[UUID]
    ) -> None:
        painter.save()
        painter.setClipRect(rect)
        painter.fillRect(rect, QColor(*page.background))
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / page.width, rect.height() / page.height)
        for stroke in page.strokes:
            if stroke.id not in erased:
                _draw_ink(painter, stroke)
        painter.restore()

    def _render_page(
        self, painter: QPainter, rect: QRectF, page: CanvasPage, erased: frozenset[UUID]
    ) -> None:
        dpr = self.devicePixelRatioF()
        width, height = ceil(rect.width() * dpr), ceil(rect.height() * dpr)
        if width * height > _MAX_CACHE_PIXELS:
            self._layer, self._layer_page = QImage(), None
            self._draw_page(painter, page, rect, erased)
            return
        if (
            self._layer_page is not page
            or self._layer_mask != erased
            or (self._layer.width(), self._layer.height()) != (width, height)
        ):
            same_size = (self._layer.width(), self._layer.height()) == (width, height)
            if same_size and self._update_layer(page, erased):
                self._layer_page, self._layer_mask = page, erased
                painter.drawImage(rect, self._layer)
                return
            image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
            if image.isNull():
                self._layer, self._layer_page = QImage(), None
                self._draw_page(painter, page, rect, erased)
                return
            image.fill(Qt.GlobalColor.transparent)
            layer_painter = QPainter(image)
            layer_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            try:
                self._draw_page(layer_painter, page, QRectF(0, 0, width, height), erased)
            finally:
                layer_painter.end()
            self._layer, self._layer_page, self._layer_mask = image, page, erased
        painter.drawImage(rect, self._layer)

    def _update_layer(self, page: CanvasPage, erased: frozenset[UUID]) -> bool:
        """Reuse the raster for append and bounded local edits, preserving paint order."""
        previous = self._layer_page
        if previous is None or (
            previous.id,
            previous.width,
            previous.height,
            previous.background,
        ) != (
            page.id,
            page.width,
            page.height,
            page.background,
        ):
            return False
        before = previous.strokes
        after = page.strokes
        if self._layer_mask:
            before = tuple(stroke for stroke in before if stroke.id not in self._layer_mask)
        if erased:
            after = tuple(stroke for stroke in after if stroke.id not in erased)
        if before == after:
            return True  # Committing an eraser preview can preserve the exact visible page.
        if len(after) == len(before) + 1 and before == after[:-1]:
            self._paint_layer_edit(page, after[-1:], None)
            return True
        before_ids = {stroke.id for stroke in before}
        after_ids = {stroke.id for stroke in after}
        if len(before_ids ^ after_ids) > 64:
            return False  # A broad change is cheaper to redraw in one pass.
        if tuple(stroke for stroke in before if stroke.id in after_ids) != tuple(
            stroke for stroke in after if stroke.id in before_ids
        ):
            return False  # Changed or reordered survivors require a fresh raster.
        boxes = [stroke.paint_bounds for stroke in before if stroke.id not in after_ids]
        boxes.extend(stroke.paint_bounds for stroke in after if stroke.id not in before_ids)
        sx, sy = self._layer.width() / page.width, self._layer.height() / page.height
        left = max(0, floor(min(box[0] for box in boxes) * sx) - 2)
        top = max(0, floor(min(box[1] for box in boxes) * sy) - 2)
        right = min(self._layer.width(), ceil(max(box[2] for box in boxes) * sx) + 2)
        bottom = min(self._layer.height(), ceil(max(box[3] for box in boxes) * sy) + 2)
        region = QRectF(left, top, right - left, bottom - top)
        nearby = []
        for stroke in after:
            x1, y1, x2, y2 = stroke.paint_bounds
            if x2 * sx >= left and x1 * sx <= right and y2 * sy >= top and y1 * sy <= bottom:
                nearby.append(stroke)
        self._paint_layer_edit(page, nearby, region)
        return True

    def _paint_layer_edit(
        self, page: CanvasPage, strokes: list[Stroke] | tuple[Stroke, ...], region: QRectF | None
    ) -> None:
        painter = QPainter(self._layer)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if region is not None:
                painter.setClipRect(region)
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.fillRect(region, QColor(*page.background))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.scale(self._layer.width() / page.width, self._layer.height() / page.height)
            for stroke in strokes:
                _draw_ink(painter, stroke)
        finally:
            painter.end()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        captured, self._paint_stamp = self._paint_stamp, None
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), self._surface)
            rect = self.page_rect()
            if rect.isEmpty():
                return
            page, preview = self._drawing.document.page, self._drawing.preview
            self._render_page(painter, rect, page, preview.erased_ids)
            if preview.ink is not None:
                painter.save()
                painter.setClipRect(rect)
                painter.translate(rect.topLeft())
                painter.scale(rect.width() / page.width, rect.height() / page.height)
                _draw_ink(painter, preview.ink)
                painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(
                QPen(self._focus if self.hasFocus() else self._edge, 2 if self.hasFocus() else 1)
            )
            painter.drawRect(rect)
            self._draw_gesture(painter, rect, page)
            if (
                self._tool == Tool.ERASER
                and self._pointer is not None
                and rect.contains(self._pointer)
            ):
                radius = self._eraser_radius * rect.width() / page.width
                painter.setClipRect(rect)
                painter.setPen(QPen(QColor("#162436"), 2))
                painter.drawEllipse(self._pointer, radius, radius)
                painter.setPen(QPen(QColor("#ffffff"), 1))
                painter.drawEllipse(self._pointer, radius, radius)
        finally:
            painter.end()
            if captured is not None:
                painted = perf_counter_ns()
                self._gesture_timing.add(painted, (painted - captured) / 1e6)

    def _draw_gesture(self, painter: QPainter, rect: QRectF, page: CanvasPage) -> None:
        if self._gesture is None:
            return
        point, active, erase = self._gesture
        center = QPointF(
            rect.left() + point.x / page.width * rect.width(),
            rect.top() + point.y / page.height * rect.height(),
        )
        radius = max(6.0, self._eraser_radius * rect.width() / page.width) if erase else 7.0
        painter.save()
        painter.setClipRect(rect)
        painter.setPen(QPen(QColor("#253a59"), 3))
        painter.setBrush(QColor("#dce8ff") if active and not erase else Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor("#f8fbff"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)
        painter.restore()
