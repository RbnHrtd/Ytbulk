"""Queue items and their persistence. No Qt or Google imports here."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

VISIBILITIES = ("private", "unlisted", "public")
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".mpg", ".mpeg", ".3gp", ".ts"}
PENDING, UPLOADING, DONE, FAILED = "Pending", "Uploading", "Done", "Failed"


def clean_title(text: str) -> str:
    """YouTube rejects < and >, and titles over 100 characters."""
    return text.replace("<", "").replace(">", "").strip()[:100] or "Untitled"


@dataclass
class QueueItem:
    path: str
    title: str = ""
    visibility: str = "private"
    playlist_id: str = ""
    status: str = PENDING
    video_id: str = ""  # set once uploaded, so a retry never uploads twice
    error: str = ""
    trim_start: int = 0  # ms
    trim_end: int = 0  # ms, 0 = end of file
    precise: bool = False

    def __post_init__(self):
        self.title = clean_title(self.title or Path(self.path).stem)


def save_queue(items: list[QueueItem], file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(i) for i in items], indent=2))
    tmp.replace(file)


def load_queue(file: Path) -> list[QueueItem]:
    if not file.exists():
        return []
    items = [QueueItem(**d) for d in json.loads(file.read_text())]
    for item in items:
        if item.status == UPLOADING:  # app closed mid-upload
            item.status = PENDING
    return items
