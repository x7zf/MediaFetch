from PySide6.QtCore import QDir, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QPushButton

from src.clipboard import extract_url
from src.downloader import DownloadRequest, MediaInfo
from src.queue import DownloadQueue
from src.settings import Settings
from src.workers import InfoFetcher
from ui.combo import ComboBox
from ui.media_card import MediaCard
from ui.playlist_panel import PlaylistPanel
from ui.trim_panel import TrimPanel
from ui.widgets import Card, Page, label

# (text shown, value). A video value is the resolution; None means best.
DEFAULT_QUALITIES = [("Best available", None), ("2160p", 2160), ("1440p", 1440),
                     ("1080p", 1080), ("720p", 720)]
AUDIO_FORMATS = [("MP3", "mp3"), ("M4A (AAC)", "m4a"), ("WAV", "wav"), ("Best available", "best")]


NOT_PICKED = object()  # None is a real choice: "Best available"


def format_size(size: int | None) -> str:
    if not size:
        return ""
    if size >= 1024 ** 3:
        return f"  (~{size / 1024 ** 3:.1f} GB)"
    return f"  (~{max(1, round(size / 1024 ** 2))} MB)"


class DownloaderPage(Page):
    queued = Signal()

    def __init__(self, settings: Settings, queue: DownloadQueue) -> None:
        super().__init__("Downloader", "Paste a video or audio link to get started.")
        self.settings = settings
        self.queue = queue
        self.media: MediaInfo | None = None
        self._url: str | None = None

        url_card = Card()
        url_card.body.addWidget(label("Media URL", "heading"))
        row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://...")
        self.url_input.setClearButtonEnabled(True)
        row.addWidget(self.url_input)
        paste_button = QPushButton("Paste")
        paste_button.setObjectName("secondary")
        paste_button.clicked.connect(self._paste)
        row.addWidget(paste_button)
        url_card.body.addLayout(row)
        self.body.addWidget(url_card)

        self.media_card = MediaCard()
        self.body.addWidget(self.media_card)

        self.playlist = PlaylistPanel()
        self.body.addWidget(self.playlist)

        options = Card()
        options.body.addWidget(label("Format", "heading"))
        row = QHBoxLayout()
        self.type_box = ComboBox()
        self.type_box.addItems(["Video", "Audio"])
        self.type_box.setCurrentText(settings.get("default_type"))
        self.quality_box = ComboBox()
        self._picked = NOT_PICKED  # quality chosen by hand for the current link
        self.quality_box.activated.connect(
            lambda: setattr(self, "_picked", self.quality_box.currentData()))
        self.type_box.currentTextChanged.connect(self._update_choices)
        self._update_choices()
        settings.changed.connect(self._setting_changed)
        row.addWidget(self.type_box, 1)
        row.addWidget(self.quality_box, 2)
        self.download_button = QPushButton("Download")
        self.download_button.setObjectName("primary")
        self.download_button.setEnabled(False)  # until a link has been read
        self.download_button.clicked.connect(self._start_download)
        row.addWidget(self.download_button)
        options.body.addLayout(row)
        self.trim_panel = TrimPanel()
        options.body.addWidget(self.trim_panel)
        row = QHBoxLayout()
        self.folder_label = label("", "muted")
        row.addWidget(self.folder_label, 1)
        folder_button = QPushButton("Change folder")
        folder_button.setObjectName("secondary")
        folder_button.clicked.connect(self._choose_folder)
        row.addWidget(folder_button)
        options.body.addLayout(row)
        self._show_folder()
        self.body.addWidget(options)
        self.body.addStretch()

        self.fetcher = InfoFetcher(self)
        self.fetcher.finished.connect(self._show_info)
        self.fetcher.failed.connect(self.media_card.show_error)

        # Wait for typing to stop before looking the link up.
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(700)
        self._delay.timeout.connect(self._lookup)
        self.url_input.textChanged.connect(self._url_changed)
        self.url_input.returnPressed.connect(lambda: self._lookup(retry=True))

    def set_url(self, url: str) -> None:
        self.url_input.setText(url)
        self.url_input.setCursorPosition(0)

    def _paste(self) -> None:
        text = QGuiApplication.clipboard().text().strip()
        if text:
            self.set_url(text)

    def _url_changed(self) -> None:
        if extract_url(self.url_input.text()) == self._url:
            return
        self.fetcher.cancel()
        self._url = None
        self._picked = NOT_PICKED
        self.media = None
        self._refresh_button()
        self.media_card.hide()
        self._update_choices()
        self._delay.start()

    def _lookup(self, retry: bool = False) -> None:
        self._delay.stop()
        url = extract_url(self.url_input.text())
        if not url or (url == self._url and not retry):
            return
        self._url = url
        self.media = None
        self._refresh_button()
        self.media_card.show_loading()
        self.fetcher.fetch(url)

    def _show_info(self, info: MediaInfo) -> None:
        self.media = info
        self.media_card.show_info(info)
        self._update_choices()
        self.trim_panel.set_duration(info.duration, info.preview)
        self.playlist.show_entries(info.entries)
        self._refresh_button()

    def _refresh_button(self) -> None:
        self.download_button.setEnabled(self.media is not None)
        if self.media is None:
            self.trim_panel.set_duration(None)
            self.playlist.show_entries([])

    def _show_folder(self) -> None:
        text = f"Save to: {QDir.toNativeSeparators(self.settings.download_folder())}"
        if self.settings.get("sort_by_site"):
            text += f"{QDir.separator()}<website>"
        self.folder_label.setTextFormat(Qt.TextFormat.PlainText)
        self.folder_label.setText(text)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose download folder", self.settings.download_folder())
        if folder:
            self.settings.set("download_folder", folder)

    def _setting_changed(self, key: str) -> None:
        if key in ("download_folder", "sort_by_site"):
            self._show_folder()
        elif key == "default_type":
            self.type_box.setCurrentText(self.settings.get(key))
        elif key in ("default_quality", "default_audio"):
            self._picked = NOT_PICKED
            self._update_choices()

    def _start_download(self) -> None:
        if not self.media:
            return
        audio = self.type_box.currentText() == "Audio"
        value = self.quality_box.currentData()
        common = dict(folder=self.settings.download_folder(),
                      audio_format=value if audio else None,
                      height=None if audio else value,
                      fast_trim=bool(self.settings.get("fast_trim")),
                      sort_by_site=bool(self.settings.get("sort_by_site")))
        if self.media.entries:
            chosen = self.playlist.selected()
            if not chosen:
                return
            for entry in chosen:
                info = MediaInfo(entry.url, entry.title, self.media.site, entry.duration, None)
                self.queue.add(info, DownloadRequest(url=entry.url, playlist_index=entry.index, **common))
        else:
            start, end = self.trim_panel.selection()
            self.queue.add(self.media, DownloadRequest(
                url=self.media.url, start=start, end=end,
                info=self.media.raw, info_time=self.media.fetched, **common))
        self.queued.emit()

    def _update_choices(self, *_) -> None:
        audio = self.type_box.currentText() == "Audio"
        if audio:
            choices = AUDIO_FORMATS
        elif self.media and not self.media.entries:
            choices = [("Best available", None)] + [
                (f"{q.height}p{format_size(q.size)}", q.height) for q in self.media.qualities
            ]
        else:
            choices = DEFAULT_QUALITIES
        self.quality_box.clear()
        for text, value in choices:
            self.quality_box.addItem(text, value)
        values = [value for _, value in choices]
        if self._picked in values:
            wanted = self._picked
        elif audio:
            wanted = self.settings.get("default_audio")
        else:
            wanted = self.settings.get("default_quality")
            if wanted and wanted not in values:  # take the closest one below
                heights = [v for v in values if v]
                lower = [v for v in heights if v < wanted]
                wanted = max(lower) if lower else min(heights, default=None)
        self.quality_box.setCurrentIndex(values.index(wanted) if wanted in values else 0)
