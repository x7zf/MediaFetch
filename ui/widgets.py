"""Shared building blocks used by all pages."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from ui.icons import pixmap
from ui.theme import MUTED


def label(text: str, style: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(style)
    widget.setWordWrap(True)
    return widget


class Card(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 18, 20, 18)
        self.body.setSpacing(12)


class Page(QScrollArea):
    """Scrollable page with a title and subtitle."""

    def __init__(self, title: str, subtitle: str) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        content = QWidget()
        content.setObjectName("page")
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(32, 28, 32, 28)
        self.body.setSpacing(16)
        self.body.addWidget(label(title, "title"))
        self.body.addWidget(label(subtitle, "muted"))
        self.setWidget(content)


def empty_state(icon_name: str, heading: str, hint: str) -> Card:
    card = Card()
    card.body.setContentsMargins(20, 48, 20, 48)
    image = QLabel()
    image.setPixmap(pixmap(icon_name, MUTED, 40))
    card.body.addWidget(image, alignment=Qt.AlignmentFlag.AlignHCenter)
    for text, style in ((heading, "heading"), (hint, "muted")):
        item = label(text, style)
        item.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(item)
    return card
