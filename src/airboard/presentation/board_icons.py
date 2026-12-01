"""Small native glyphs for the whiteboard tool dock."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

_LINES = {
    "select": (((5, 3), (18, 12), (12, 13), (10, 19), (5, 3)),),
    "pen": (
        ((4, 18), (5, 13), (14, 4), (18, 8), (9, 17), (4, 18)),
        ((12, 6), (16, 10)),
    ),
    "eraser": (
        ((4, 14), (11, 5), (15, 5), (19, 9), (12, 18), (8, 18), (4, 14)),
        ((8, 10), (14, 16)),
        ((12, 18), (20, 18)),
    ),
    "undo": (((8, 5), (4, 9), (8, 13)), ((4, 9), (14, 9), (18, 11), (18, 15), (15, 18))),
    "redo": (((14, 5), (18, 9), (14, 13)), ((18, 9), (8, 9), (4, 11), (4, 15), (7, 18))),
    "clear": (
        ((4, 6), (18, 6)),
        ((8, 6), (8, 3), (14, 3), (14, 6)),
        ((6, 6), (7, 19), (15, 19), (16, 6)),
        ((10, 9), (10, 15)),
        ((12, 9), (12, 15)),
    ),
}


def tool_icon(name: str, color: str, disabled: str) -> QIcon:
    """Render a dock glyph with device-independent normal and disabled states."""
    icon = QIcon()
    for mode, tone in ((QIcon.Mode.Normal, color), (QIcon.Mode.Disabled, disabled)):
        glyph = _pixmap()
        painter = QPainter(glyph)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(
                QPen(
                    QColor(tone),
                    1.65,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            for line in _LINES[name]:
                painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in line]))
        finally:
            painter.end()
        icon.addPixmap(glyph, mode)
    return icon


def swatch_icon(color: str) -> QIcon:
    """Draw a circular paint chip inside the larger accessible button target."""
    icon = QIcon()
    for mode, opacity in ((QIcon.Mode.Normal, 1.0), (QIcon.Mode.Disabled, 0.38)):
        glyph = _pixmap()
        painter = QPainter(glyph)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setOpacity(opacity)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawEllipse(QPointF(11, 11), 8, 8)
        finally:
            painter.end()
        icon.addPixmap(glyph, mode)
    return icon


def _pixmap() -> QPixmap:
    pixmap = QPixmap(44, 44)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap
