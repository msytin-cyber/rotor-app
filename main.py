"""Точка входа приложения Rotor Gene qPCR Analyzer."""

from __future__ import annotations

import logging
import sys

from PyQt6.QtWidgets import QApplication

from ui.main_window import MainWindow


def _setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def main():
    _setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Rotor Gene qPCR Analyzer")
    app.setOrganizationName("ГМИ-квант")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
