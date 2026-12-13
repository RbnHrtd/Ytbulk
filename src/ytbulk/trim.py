"""Write a trimmed copy of a video with ffmpeg. The original is never modified."""
import subprocess
import tempfile
from pathlib import Path

from .thumbnails import CACHE_DIR


class TrimCancelled(Exception):
    pass


def trim(video: str, start_ms: int, end_ms: int, precise: bool, cancelled=lambda: False) -> Path:
    """end_ms == 0 means the end of the file. The caller deletes the result."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    suffix = ".mp4" if precise else Path(video).suffix
    with tempfile.NamedTemporaryFile(dir=CACHE_DIR, suffix=suffix, delete=False) as handle:
        target = Path(handle.name)
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{start_ms / 1000:.3f}"]
    if end_ms:
        command += ["-t", f"{(end_ms - start_ms) / 1000:.3f}"]
    command += ["-i", video, "-map", "0:V", "-map", "0:a?"]
    command += (["-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "320k"] if precise
                else ["-c", "copy", "-avoid_negative_ts", "make_zero"])
    try:
        with tempfile.TemporaryFile() as log, subprocess.Popen(command + [str(target)], stderr=log) as process:
            while process.poll() is None:
                if cancelled():
                    process.kill()
                    raise TrimCancelled
                try:
                    process.wait(0.2)
                except subprocess.TimeoutExpired:
                    pass
            if process.returncode:
                log.seek(0)
                raise RuntimeError("Trim failed: " + log.read().decode(errors="replace")[-500:])
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target
