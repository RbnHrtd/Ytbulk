import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .ui.theme import apply_theme, saved_choice


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ytbulk")
    app.setDesktopFileName("ytbulk")  # Wayland app_id, used by Hyprland rules
    apply_theme(saved_choice())
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
