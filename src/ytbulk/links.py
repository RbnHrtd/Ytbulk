import shutil
import subprocess

from PySide6.QtWidgets import QApplication


def video_url(video_id: str) -> str:
    return f"https://youtu.be/{video_id}"


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def copy_text(text: str) -> None:
    QApplication.clipboard().setText(text)
    # On Wayland, Qt's clipboard dies with the app unless a clipboard manager runs; wl-copy outlives it
    if shutil.which("wl-copy"):
        try:
            subprocess.run(["wl-copy"], input=text.encode(), timeout=3, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
