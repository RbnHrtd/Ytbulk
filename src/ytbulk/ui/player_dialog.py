from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QPainter
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from ..models import QueueItem
from ..timecode import clock, parse_time
from ..trim import trim
from ..workers import Task

MARGIN = 8
MIN_LENGTH = 1000  # ms


class RangeBar(QWidget):
    """Timeline with draggable start and end handles. Click elsewhere to seek."""
    seek = Signal(int)
    changed = Signal()

    def __init__(self, editable: bool):
        super().__init__()
        self.editable = editable
        self.duration = self.start = self.end = self.position = 0
        self.dragging = ""
        self.setMinimumHeight(32)

    def x_of(self, ms):
        return MARGIN + (self.width() - 2 * MARGIN) * ms / max(self.duration, 1)

    def ms_at(self, x):
        ratio = (x - MARGIN) / max(self.width() - 2 * MARGIN, 1)
        return int(min(max(ratio, 0), 1) * self.duration)

    def paintEvent(self, _):
        painter, colors = QPainter(self), self.palette()
        middle = self.height() / 2
        start, end = self.x_of(self.start), self.x_of(self.end)
        painter.fillRect(QRectF(MARGIN, middle - 3, self.width() - 2 * MARGIN, 6), colors.mid())
        painter.fillRect(QRectF(start, middle - 3, end - start, 6), colors.highlight())
        painter.fillRect(QRectF(self.x_of(self.position) - 1, 6, 2, self.height() - 12), colors.text())
        if self.editable:
            for x in (start, end):
                painter.fillRect(QRectF(x - 4, 2, 8, self.height() - 4), colors.highlight())

    def mousePressEvent(self, event):
        x = event.position().x()
        to_start, to_end = abs(x - self.x_of(self.start)), abs(x - self.x_of(self.end))
        if self.editable and min(to_start, to_end) <= 10:
            self.dragging = "start" if to_start < to_end else "end"
        else:
            self.dragging = "position"
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        ms = self.ms_at(event.position().x())
        if self.dragging == "start":
            ms = self.start = max(min(ms, self.end - MIN_LENGTH), 0)
        elif self.dragging == "end":
            ms = self.end = min(max(ms, self.start + MIN_LENGTH), self.duration)
        elif not self.dragging:
            return
        self.position = ms
        if self.dragging != "position":
            self.changed.emit()
        self.seek.emit(ms)
        self.update()

    def mouseReleaseEvent(self, _):
        self.dragging = ""


class PlayerDialog(QDialog):
    def __init__(self, item, editable: bool, parent=None):
        super().__init__(parent)
        self.item = item
        self.task = self.clip = None
        self.setWindowTitle(item.title)
        self.resize(800, 560)

        video = QVideoWidget()
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(QAudioOutput(self))
        self.player.setVideoOutput(video)

        self.bar = RangeBar(editable)
        self.bar.seek.connect(self.scrub)
        self.bar.changed.connect(self.show_times)
        self.times, self.error = QLabel(), QLabel()
        self.start_field, self.end_field = QLineEdit(), QLineEdit()
        for field, name in ((self.start_field, "start"), (self.end_field, "end")):
            field.setFixedWidth(80)
            field.setReadOnly(not editable)
            field.setToolTip("Type a time (seconds, m:ss or h:mm:ss) and press Enter")
            field.editingFinished.connect(lambda f=field, n=name: self.typed(f, n))
            field.returnPressed.connect(field.clearFocus)
        self.error.setWordWrap(True)
        self.precise = QCheckBox("Precise cut (slow, re-encodes)")
        self.precise.setChecked(item.precise)
        play = QPushButton("Play / Pause", clicked=self.toggle, autoDefault=False)
        play.setShortcut("Space")

        controls = QHBoxLayout()
        controls.addWidget(play)
        controls.addWidget(self.times)
        for label, field in (("Start", self.start_field), ("End", self.end_field)):
            controls.addWidget(QLabel(label))
            controls.addWidget(field)
        controls.addStretch()
        if editable:
            controls.addWidget(self.precise)
            self.preview_button = QPushButton("Preview result", clicked=self.preview, autoDefault=False)
            controls.addWidget(self.preview_button)
            controls.addWidget(QPushButton("Reset", clicked=self.reset, autoDefault=False))
            controls.addWidget(QPushButton("Save trim", clicked=self.save, autoDefault=False))

        layout = QVBoxLayout(self)
        layout.addWidget(video, 1)
        layout.addWidget(self.bar)
        layout.addLayout(controls)
        layout.addWidget(self.error)

        self.player.durationChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.moved)
        self.player.errorOccurred.connect(lambda _, text: self.error.setText(text))
        self.player.setSource(QUrl.fromLocalFile(str(Path(item.path).resolve())))
        self.player.pause()  # shows the first frame

    def loaded(self, duration):
        if duration <= 0:
            return
        bar = self.bar
        bar.duration = duration
        bar.end = min(self.item.trim_end or duration, duration)
        bar.start = min(self.item.trim_start, bar.end)
        self.scrub(bar.start)
        self.show_times()

    def show_times(self):
        bar = self.bar
        self.times.setText(clock(bar.position))
        for field, ms in ((self.start_field, bar.start), (self.end_field, bar.end)):
            if not field.isModified():  # don't overwrite what's being typed
                field.setText(clock(ms))
        bar.update()

    def typed(self, field, name):
        bar = self.bar
        if not field.isModified() or not bar.duration:
            return
        field.setModified(False)
        ms = parse_time(field.text())
        if ms is None:
            self.error.setText(f"Not a time: {field.text()}")
        else:
            if name == "start":
                value = bar.start = max(min(ms, bar.end - MIN_LENGTH), 0)
            else:
                value = bar.end = min(max(ms, bar.start + MIN_LENGTH), bar.duration)
            self.error.setText("" if value == ms else f"Adjusted to {clock(value)} to fit the video.")
            bar.position = value
            self.scrub(value)
        self.show_times()

    def scrub(self, ms):
        self.player.pause()
        self.player.setPosition(ms)

    def moved(self, ms):
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if playing and self.bar.end and ms >= self.bar.end:
            self.player.pause()
        if not self.bar.dragging:
            self.bar.position = ms
        self.show_times()

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
            return
        if not self.bar.start <= self.player.position() < self.bar.end - 100:
            self.player.setPosition(self.bar.start)
        self.player.play()

    def reset(self):
        self.bar.start, self.bar.end = 0, self.bar.duration
        self.start_field.setModified(False)
        self.end_field.setModified(False)
        self.scrub(0)
        self.show_times()

    def save(self):
        if self.bar.duration:
            self.accept()

    def trim_values(self) -> tuple[int, int, bool]:
        end = 0 if self.bar.end >= self.bar.duration else self.bar.end
        return self.bar.start, end, self.precise.isChecked()

    # --- preview: the same ffmpeg cut the upload will use ---
    def preview(self):
        if self.task and self.task.isRunning():
            self.task.requestInterruption()
            return
        if not self.bar.duration:
            return
        start, end, precise = self.trim_values()
        if not (start or end):
            self.error.setText("Nothing is trimmed yet.")
            return
        self.player.pause()
        self.error.setText("Cutting preview…")
        self.preview_button.setText("Cancel preview")

        def cut():
            self.clip = trim(self.item.path, start, end, precise, task.isInterruptionRequested)

        task = self.task = Task(cut, self)
        task.succeeded.connect(self.show_preview)
        task.failed.connect(self.preview_failed)
        task.start()

    def preview_failed(self, message):
        cancelled = self.task.isInterruptionRequested()
        self.preview_button.setText("Preview result")
        self.error.setText("" if cancelled else message)

    def show_preview(self, _):
        self.preview_button.setText("Preview result")
        self.error.clear()
        if not self.clip:  # dialog already closed
            return
        result = PlayerDialog(QueueItem(str(self.clip), title=f"Preview: {self.item.title}"), False, self)
        result.exec()
        result.deleteLater()
        self.discard_preview()

    def discard_preview(self):
        if self.clip:
            self.clip.unlink(missing_ok=True)
            self.clip = None

    def done(self, result):
        if self.task:
            self.task.requestInterruption()
            self.task.wait()
        self.discard_preview()
        self.player.stop()
        super().done(result)
