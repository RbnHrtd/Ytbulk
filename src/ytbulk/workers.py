from PySide6.QtCore import QThread, Signal

from . import youtube
from .models import QueueItem
from .trim import TrimCancelled, trim

LIMIT_REASONS = ("quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded")


class Task(QThread):
    """Run one blocking function off the UI thread."""
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.succeeded.emit(self.function())
        except Exception as error:
            self.failed.emit(str(error))


class Uploader(QThread):
    progress = Signal(int)
    trimming = Signal()
    uploaded = Signal(str)        # video id, before the playlist step
    failed = Signal(str, bool)    # message, stop the whole queue

    def __init__(self, creds, item: QueueItem, made_for_kids: bool, parent=None):
        super().__init__(parent)
        self.creds, self.item, self.made_for_kids = creds, item, made_for_kids

    def run(self):
        item = self.item
        clip = None
        try:
            yt = youtube.client(self.creds)
            video_id = item.video_id
            if not video_id:
                if item.trim_start or item.trim_end:
                    self.trimming.emit()
                    clip = trim(item.path, item.trim_start, item.trim_end, item.precise,
                                self.isInterruptionRequested)
                video_id = youtube.upload(yt, item, str(clip or item.path), self.made_for_kids,
                                          self.progress.emit, self.isInterruptionRequested)
                self.uploaded.emit(video_id)
            if item.playlist_id:
                youtube.add_to_playlist(yt, item.playlist_id, video_id)
        except (youtube.Cancelled, TrimCancelled):
            pass
        except Exception as error:
            text = str(error)
            self.failed.emit(text, any(r in text for r in LIMIT_REASONS))
        finally:
            if clip:
                clip.unlink(missing_ok=True)
