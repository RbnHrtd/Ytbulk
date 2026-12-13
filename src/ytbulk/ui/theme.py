"""Use the system Qt theme when one is configured, otherwise a dark theme."""
import os

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

SYSTEM, DARK = "system", "dark"
_original = None  # (style name, palette) as Qt started up


def _dark_palette() -> QPalette:
    role = QPalette.ColorRole
    colors = {
        role.Window: "#1e1f22", role.WindowText: "#e6e6e6", role.Base: "#17181a",
        role.AlternateBase: "#222326", role.Text: "#e6e6e6", role.Button: "#2b2d31",
        role.ButtonText: "#e6e6e6", role.ToolTipBase: "#2b2d31", role.ToolTipText: "#e6e6e6",
        role.PlaceholderText: "#8b8d91", role.Highlight: "#3d6fb4",
        role.HighlightedText: "#ffffff", role.Link: "#7aa7ea",
    }
    palette = QPalette()
    for key, color in colors.items():
        palette.setColor(key, QColor(color))
    for key in (role.Text, role.ButtonText, role.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, key, QColor("#6f7175"))
    return palette


def saved_choice() -> str:
    return str(QSettings("ytbulk", "ytbulk").value("theme", SYSTEM))


def apply_theme(choice: str) -> None:
    global _original
    app = QApplication.instance()
    if _original is None:
        _original = (app.style().name(), QPalette(app.palette()))
    QSettings("ytbulk", "ytbulk").setValue("theme", choice)
    configured = os.environ.get("QT_QPA_PLATFORMTHEME") or os.environ.get("QT_STYLE_OVERRIDE")
    if choice == SYSTEM and configured:
        style, palette = _original
    else:
        style, palette = "Fusion", _dark_palette()
    app.setStyle(style)
    app.setPalette(palette)
