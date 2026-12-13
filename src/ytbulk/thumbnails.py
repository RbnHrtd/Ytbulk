"""Cached video thumbnails made with ffmpegthumbnailer. No Qt imports here."""
import hashlib
import os
import subprocess
from pathlib import Path

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ytbulk"


def thumbnail(video: str) -> Path | None:
    """Return a JPEG preview of the video, or None if one can't be made."""
    try:
        info = os.stat(video)
        key = hashlib.sha1(f"{video}|{info.st_mtime_ns}|{info.st_size}".encode()).hexdigest()
        target = CACHE_DIR / f"{key}.jpg"
        if not target.exists():
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            partial = CACHE_DIR / f"{key}.part.jpg"
            subprocess.run(["ffmpegthumbnailer", "-i", video, "-o", str(partial), "-s", "320"],
                           check=True, capture_output=True, timeout=60)
            partial.replace(target)
        return target
    except (OSError, subprocess.SubprocessError):
        return None
