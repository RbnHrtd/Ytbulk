from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from .. import youtube
from ..links import copy_text, playlist_url
from ..models import VISIBILITIES
from ..workers import Task


class PlaylistDialog(QDialog):
    def __init__(self, creds, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage playlists")
        self.resize(800, 520)
        self.creds = creds
        self.playlists: list[dict] = []
        self.videos: list[dict] = []
        self.deleted: set[str] = set()
        self.loaded = False
        self.task = None

        self.names = QListWidget()
        self.names.currentRowChanged.connect(self.show_playlist)
        self.title = QLineEdit(maxLength=150)
        self.description = QPlainTextEdit()
        self.description.setMaximumHeight(90)
        self.privacy = QComboBox()
        self.privacy.addItems(VISIBILITIES)
        self.entries = QListWidget()
        self.status = QLabel()
        self.status.setWordWrap(True)

        left = QVBoxLayout()
        left.addWidget(self.names)
        left.addWidget(QPushButton("New playlist", clicked=self.new, autoDefault=False))
        right = QVBoxLayout()
        for label, widget in (("Title", self.title), ("Description", self.description),
                              ("Visibility", self.privacy)):
            right.addWidget(QLabel(label))
            right.addWidget(widget)
        right.addLayout(self.buttons(("Save", self.save), ("Delete playlist", self.delete),
                                     ("Copy playlist link", self.copy_link)))
        right.addWidget(QLabel("Videos in this playlist"))
        right.addWidget(self.entries)
        right.addLayout(self.buttons(("Move up", lambda: self.move_entry(-1)),
                                     ("Move down", lambda: self.move_entry(1)),
                                     ("Remove from playlist", self.remove)))
        columns = QHBoxLayout()
        columns.addLayout(left, 1)
        columns.addLayout(right, 2)
        self.body = QWidget()
        self.body.setLayout(columns)
        layout = QVBoxLayout(self)
        layout.addWidget(self.body)
        layout.addWidget(self.status)

        self.run(youtube.playlist_details, self.playlists_loaded)

    @staticmethod
    def buttons(*pairs):
        layout = QHBoxLayout()
        for text, action in pairs:
            button = QPushButton(text, autoDefault=False)
            button.clicked.connect(lambda _=False, a=action: a())
            layout.addWidget(button)
        return layout

    # --- background calls, one at a time ---
    def run(self, call, then):
        creds = self.creds
        self.then = then
        self.body.setEnabled(False)
        self.status.setText("Talking to YouTube…")
        self.task = Task(lambda: call(youtube.client(creds)), self)
        self.task.succeeded.connect(self.succeeded)
        self.task.failed.connect(self.failed)
        self.task.start()

    def succeeded(self, result):
        self.task.wait()
        self.body.setEnabled(True)
        self.status.clear()
        self.then(result)

    def failed(self, message):
        self.task.wait()
        self.body.setEnabled(True)
        self.status.setText(message)

    def reject(self):
        if not (self.task and self.task.isRunning()):
            super().reject()

    # --- playlists ---
    def current(self) -> dict | None:
        row = self.names.currentRow()
        return self.playlists[row] if row >= 0 else None

    def fill_names(self, select: int = -1):
        self.names.blockSignals(True)
        self.names.clear()
        self.names.addItems([p["snippet"]["title"] for p in self.playlists])
        self.names.setCurrentRow(select)
        self.names.blockSignals(False)

    def playlists_loaded(self, playlists):
        self.playlists, self.loaded = playlists, True
        self.fill_names()
        self.new()

    def new(self):
        self.names.setCurrentRow(-1)
        self.title.clear()
        self.description.clear()
        self.privacy.setCurrentText("private")
        self.videos_loaded([])
        self.title.setFocus()

    def show_playlist(self, row):
        if row < 0:
            return
        playlist = self.playlists[row]
        self.title.setText(playlist["snippet"]["title"])
        self.description.setPlainText(playlist["snippet"].get("description", ""))
        self.privacy.setCurrentText(playlist["status"]["privacyStatus"])
        self.videos_loaded([])
        self.load_videos()

    def save(self):
        title = self.title.text().strip()
        if not title:
            self.status.setText("Enter a title.")
            return
        args = (self.current(), title, self.description.toPlainText(), self.privacy.currentText())
        self.run(lambda yt: youtube.save_playlist(yt, *args), self.saved)

    def saved(self, playlist):
        row = next((i for i, p in enumerate(self.playlists) if p["id"] == playlist["id"]), None)
        if row is None:
            row = len(self.playlists)
            self.playlists.append(playlist)
        else:
            self.playlists[row] = playlist
        self.fill_names(row)
        self.status.setText("Saved.")

    def copy_link(self):
        playlist = self.current()
        if playlist:
            copy_text(playlist_url(playlist["id"]))
        self.status.setText("Link copied." if playlist else "Select a playlist first.")

    def confirm(self, question: str) -> bool:
        return QMessageBox.question(self, "Confirm", question) == QMessageBox.StandardButton.Yes

    def delete(self):
        playlist = self.current()
        if not playlist or not self.confirm(
                f"Delete “{playlist['snippet']['title']}” from YouTube? This can’t be undone."):
            return

        def removed(_):
            self.deleted.add(playlist["id"])
            self.playlists.remove(playlist)
            self.fill_names()
            self.new()

        self.run(lambda yt: youtube.delete_playlist(yt, playlist["id"]), removed)

    # --- videos in a playlist ---
    def load_videos(self):
        playlist_id = self.current()["id"]
        self.run(lambda yt: youtube.playlist_videos(yt, playlist_id), self.videos_loaded)

    def videos_loaded(self, videos):
        self.videos = videos
        self.entries.clear()
        self.entries.addItems([v["snippet"]["title"] for v in videos])

    def move_entry(self, step: int):
        row = self.entries.currentRow()
        if row < 0 or not 0 <= row + step < len(self.videos):
            return
        entry = self.videos[row]
        self.run(lambda yt: youtube.move_video(yt, entry, row + step), lambda _: self.load_videos())

    def remove(self):
        row = self.entries.currentRow()
        if row < 0 or not self.confirm("Remove this video from the playlist?"):
            return
        entry_id = self.videos[row]["id"]

        def removed(_):
            del self.videos[row]
            self.videos_loaded(self.videos)

        self.run(lambda yt: youtube.remove_video(yt, entry_id), removed)
