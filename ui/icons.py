"""Small built-in SVG line icons, so no image files are needed."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "download": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "queue": '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
    "history": '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/>'
                '<circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
}


def pixmap(name: str, color: str, size: int = 64) -> QPixmap:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="2" stroke-linecap="round" '
        f'stroke-linejoin="round">{_PATHS[name]}</svg>'
    )
    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return result


def icon(name: str, color: str) -> QIcon:
    return QIcon(pixmap(name, color))
