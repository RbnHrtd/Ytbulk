from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QMainWindow, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import auth, config, youtube
from ..links import copy_text, playlist_url, video_url
from ..thumbnails import thumbnail
from ..timecode import clock
from ..models import (DONE, FAILED, PENDING, UPLOADING, VIDEO_EXTENSIONS, VISIBILITIES,
                      QueueItem, clean_title, load_queue, save_queue)
from ..workers import Task, Uploader
from .player_dialog import PlayerDialog
from .playlist_dialog import PlaylistDialog
from .theme import DARK, SYSTEM, apply_theme, saved_choice


class MainWindow(QMainWindow):
    thumbnail_ready = Signal(str, str)  # video path, image path

    def __init__(self):
        super().__init__()
        self.setWindowTitle("YT Bulk Upload")
        self.resize(1100, 600)
        self.setAcceptDrops(True)
        self.items = load_queue(config.QUEUE)
        self.playlists: list[tuple[str, str]] = []
        self.creds = self.worker = self.current = None
        self.running = False
        self.previews: dict[str, str] = {}  # video path -> image path ("" until ready)
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.thumbnail_ready.connect(self.show_thumbnail)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["File", "Title", "Visibility", "Playlist", "Status"])
        self.table.setIconSize(QSize(120, 68))
        self.table.verticalHeader().setDefaultSectionSize(76)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setStretchLastSection(False)
        for column, width in ((0, 300), (2, 110), (3, 180), (4, 130)):
            self.table.setColumnWidth(column, width)
        self.table.itemChanged.connect(self.title_edited)
        self.table.cellDoubleClicked.connect(self.open_player)

        self.visibility = QComboBox()
        self.visibility.addItems(VISIBILITIES)
        self.playlist = self.playlist_combo("")
        self.kids = QCheckBox("Made for kids")
        self.account = QPushButton("Sign in", clicked=self.sign_in)
        self.start = QPushButton("Start uploads", clicked=self.toggle)

        top = self.row(QPushButton("Add videos", clicked=self.pick_files),
                       QPushButton("Remove selected", clicked=self.remove_selected),
                       QPushButton("Clear finished", clicked=self.clear_done),
                       QPushButton("Copy video link", clicked=self.copy_video_links), None,
                       QPushButton("Manage playlists", clicked=self.manage_playlists), self.account)
        defaults = self.row(QLabel("Visibility"), self.visibility, QLabel("Playlist"), self.playlist,
                            QPushButton("Copy playlist link", clicked=self.copy_playlist_link),
                            QPushButton("Apply to selected", clicked=self.apply_selected), None)
        theme = QComboBox()
        theme.addItem("System theme", SYSTEM)
        theme.addItem("Always dark", DARK)
        theme.setCurrentIndex(theme.findData(saved_choice()))
        theme.currentIndexChanged.connect(lambda _: apply_theme(theme.currentData()))
        bottom = self.row(self.kids, None, QLabel("Theme"), theme, self.start)

        layout = QVBoxLayout()
        for part in (top, defaults):
            layout.addLayout(part)
        layout.addWidget(self.table)
        layout.addLayout(bottom)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.rebuild()
        self.statusBar().showMessage("Drop videos here or choose Add videos.")
        if config.TOKEN.exists():
            self.sign_in()

    @staticmethod
    def row(*widgets):
        layout = QHBoxLayout()
        for widget in widgets:
            layout.addStretch() if widget is None else layout.addWidget(widget)
        return layout

    def playlist_combo(self, selected: str) -> QComboBox:
        combo = QComboBox()
        combo.addItem("No playlist", "")
        for playlist_id, name in self.playlists:
            combo.addItem(name, playlist_id)
        if selected and combo.findData(selected) < 0:
            combo.addItem("Saved playlist", selected)
        combo.setCurrentIndex(combo.findData(selected))
        return combo

    # --- table ---
    def rebuild(self):
        self.table.setRowCount(len(self.items))
        for row in range(len(self.items)):
            self.refresh_row(row)

    def refresh_row(self, row: int):
        item = self.items[row]
        editable = item.status != UPLOADING and not item.video_id
        self.table.blockSignals(True)
        for column, text in ((0, self.file_label(item)), (1, item.title), (4, item.status)):
            cell = QTableWidgetItem(text)
            if column != 1 or not editable:
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            cell.setToolTip(item.error if column == 4 else "Double-click to play or trim" if column == 0 else text)
            self.table.setItem(row, column, cell)
        self.set_preview(row)
        visibility = QComboBox()
        visibility.addItems(VISIBILITIES)
        visibility.setCurrentText(item.visibility)
        visibility.setEnabled(editable)
        visibility.currentTextChanged.connect(lambda v: self.set_field(item, "visibility", v))
        playlist = self.playlist_combo(item.playlist_id)
        playlist.setEnabled(item.status not in (UPLOADING, DONE))
        playlist.currentIndexChanged.connect(
            lambda _: self.set_field(item, "playlist_id", playlist.currentData()))
        self.table.setCellWidget(row, 2, visibility)
        self.table.setCellWidget(row, 3, playlist)
        self.table.blockSignals(False)

    # --- playback and trimming ---
    @staticmethod
    def file_label(item) -> str:
        name = Path(item.path).name
        if not (item.trim_start or item.trim_end):
            return name
        end = clock(item.trim_end) if item.trim_end else "end"
        return f"{name}\nTrim {clock(item.trim_start)} to {end}"

    @staticmethod
    def can_trim(item) -> bool:
        return item.status not in (UPLOADING, DONE) and not item.video_id

    def open_player(self, row: int, column: int):
        if column != 0:
            return
        item = self.items[row]
        if not Path(item.path).is_file():
            self.statusBar().showMessage(f"File not found: {item.path}")
            return
        dialog = PlayerDialog(item, self.can_trim(item), self)
        # the queue keeps running behind the dialog, so check again before saving
        if dialog.exec() and self.can_trim(item):
            item.trim_start, item.trim_end, item.precise = dialog.trim_values()
            self.save()
            self.refresh_row(self.items.index(item))
        dialog.deleteLater()

    # --- thumbnails ---
    def set_preview(self, row: int):
        path = self.items[row].path
        if path not in self.previews:
            self.previews[path] = ""
            self.pool.submit(lambda: self.thumbnail_ready.emit(path, str(thumbnail(path) or "")))
        cell, image = self.table.item(row, 0), self.previews[path]
        if image:
            cell.setIcon(QIcon(image))
            cell.setToolTip(f'<img src="{escape(image)}"><br>{escape(path)}<br>Double-click to play or trim')
        else:
            cell.setIcon(QIcon.fromTheme("video-x-generic"))
            cell.setToolTip(f"{path}\nDouble-click to play or trim")

    def show_thumbnail(self, path: str, image: str):
        self.previews[path] = image
        self.table.blockSignals(True)
        for row, item in enumerate(self.items):
            if item.path == path:
                self.set_preview(row)
        self.table.blockSignals(False)

    def set_field(self, item, name, value):
        setattr(item, name, value)
        self.save()

    def title_edited(self, cell):
        if cell.column() == 1:
            item = self.items[cell.row()]
            self.set_field(item, "title", clean_title(cell.text()))
            self.refresh_row(cell.row())

    def save(self):
        save_queue(self.items, config.QUEUE)

    # --- queue editing ---
    def add_paths(self, paths):
        queued = {i.path for i in self.items}
        for path in map(Path, paths):
            if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS and str(path) not in queued:
                self.items.append(QueueItem(str(path), visibility=self.visibility.currentText(),
                                            playlist_id=self.playlist.currentData()))
        self.save()
        self.rebuild()

    def pick_files(self):
        pattern = " ".join(f"*{e} *{e.upper()}" for e in sorted(VIDEO_EXTENSIONS))
        paths, _ = QFileDialog.getOpenFileNames(self, "Add videos", str(Path.home()), f"Videos ({pattern})")
        self.add_paths(paths)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add_paths(u.toLocalFile() for u in event.mimeData().urls())

    def selected(self):
        return [self.items[i.row()] for i in self.table.selectionModel().selectedRows()]

    def remove_selected(self):
        doomed = [i for i in self.selected() if i is not self.current]
        self.items = [i for i in self.items if i not in doomed]
        self.save()
        self.rebuild()

    def clear_done(self):
        self.items = [i for i in self.items if i.status != DONE]
        self.save()
        self.rebuild()

    def copy_video_links(self):
        links = [video_url(i.video_id) for i in self.selected() if i.video_id]
        if links:
            copy_text("\n".join(links))
        self.statusBar().showMessage(f"Copied {len(links)} video link(s)." if links
                                     else "Select videos that have finished uploading.")

    def copy_playlist_link(self):
        playlist_id = self.playlist.currentData()
        if playlist_id:
            copy_text(playlist_url(playlist_id))
        self.statusBar().showMessage(f"Copied link to “{self.playlist.currentText()}”." if playlist_id
                                     else "Choose a playlist first.")

    def apply_selected(self):
        for item in self.selected():
            if item.status in (UPLOADING, DONE):
                continue
            item.playlist_id = self.playlist.currentData()
            if not item.video_id:
                item.visibility = self.visibility.currentText()
        self.save()
        self.rebuild()

    # --- account ---
    def sign_in(self):
        def connect():
            creds = auth.sign_in()
            return creds, youtube.list_playlists(youtube.client(creds))

        self.account.setEnabled(False)
        self.statusBar().showMessage("Signing in. Check your browser if it opens.")
        task = Task(connect, self)
        task.succeeded.connect(self.signed_in)
        task.failed.connect(self.sign_in_failed)
        task.start()

    def signed_in(self, result):
        self.creds, self.playlists = result
        self.account.setText("Refresh playlists")
        self.account.setEnabled(True)
        current = self.playlist.currentData()
        self.playlist.clear()
        fresh = self.playlist_combo(current)
        for i in range(fresh.count()):
            self.playlist.addItem(fresh.itemText(i), fresh.itemData(i))
        self.playlist.setCurrentIndex(self.playlist.findData(current))
        self.rebuild()
        self.statusBar().showMessage("Signed in.")

    def sign_in_failed(self, message):
        self.account.setEnabled(True)
        QMessageBox.warning(self, "Sign-in failed", message)

    def manage_playlists(self):
        if not self.creds:
            self.statusBar().showMessage("Sign in before managing playlists.")
            return
        dialog = PlaylistDialog(self.creds, self)
        dialog.exec()
        if not dialog.loaded:
            return
        for item in self.items:
            if item.playlist_id in dialog.deleted:
                item.playlist_id = ""
        if self.playlist.currentData() in dialog.deleted:
            self.playlist.setCurrentIndex(0)
        self.save()
        self.signed_in((self.creds, [(p["id"], p["snippet"]["title"]) for p in dialog.playlists]))

    # --- uploading ---
    def toggle(self):
        if self.running:
            self.running = False
            self.start.setText("Stopping…")
            self.start.setEnabled(False)
            self.worker.requestInterruption()
            return
        if not self.creds:
            self.statusBar().showMessage("Sign in before starting uploads.")
            return
        for item in self.items:
            if item.status == FAILED:
                item.status, item.error = PENDING, ""
        self.rebuild()
        self.running = True
        self.start.setText("Stop")
        self.upload_next()

    def upload_next(self):
        self.current = next((i for i in self.items if i.status == PENDING), None)
        if not self.running or not self.current:
            self.running = False
            self.start.setText("Start uploads")
            self.start.setEnabled(True)
            return
        item = self.current
        item.status = UPLOADING
        self.refresh_row(self.items.index(item))
        self.worker = Uploader(self.creds, item, self.kids.isChecked(), self)
        self.worker.progress.connect(self.show_progress)
        self.worker.trimming.connect(
            lambda: self.table.item(self.items.index(item), 4).setText("Trimming…"))
        self.worker.uploaded.connect(lambda v: self.set_field(item, "video_id", v))
        self.worker.failed.connect(self.upload_failed)
        self.worker.finished.connect(self.upload_finished)
        self.worker.start()

    def show_progress(self, percent):
        self.table.item(self.items.index(self.current), 4).setText(f"{percent}%")

    def upload_failed(self, message, stop):
        self.current.status, self.current.error = FAILED, message
        self.statusBar().showMessage(message)
        if stop:
            self.running = False
            QMessageBox.warning(self, "YouTube limit reached", message)

    def upload_finished(self):
        item = self.current
        if item.status == UPLOADING:  # not failed
            # a stop after the video arrived still leaves the playlist step done
            item.status = DONE if item.video_id else PENDING
        self.current = None
        self.save()
        self.refresh_row(self.items.index(item))
        self.upload_next()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(self, "Quit", "Stop the current upload and quit?")
            if answer != QMessageBox.StandardButton.Yes:
                return event.ignore()
            self.running = False
            self.worker.requestInterruption()
            self.worker.wait()
        self.save()
        self.pool.shutdown(wait=False, cancel_futures=True)
        event.accept()
