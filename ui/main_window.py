"""Главное окно приложения Rotor Gene qPCR Analyzer."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QFileDialog, QMessageBox, QLabel, QStatusBar,
    QApplication
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction

from core.models import Project
from core.calculations import compute_results, CalculationError
from core.parser import parse_file, ParserError
from ui.plate_tab import PlateTab
from ui.calibration_tab import CalibrationTab
from ui.results_tab import ResultsTab


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rotor Gene qPCR Analyzer — ГМИ-квант")
        self.resize(1200, 800)

        self.project: Optional[Project] = None

        # Центральный виджет
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Панель инструментов сверху
        toolbar = QHBoxLayout()
        self.btn_open = QPushButton("Открыть файл Rotor Gene (.xls/.xlsx)")
        self.btn_open.clicked.connect(self.open_file)
        self.btn_calc = QPushButton("Пересчитать")
        self.btn_calc.clicked.connect(self.recalculate)
        self.btn_calc.setEnabled(False)
        self.btn_export = QPushButton("Экспорт результатов (.xlsx)")
        self.btn_export.clicked.connect(self.export_results)
        self.btn_export.setEnabled(False)

        toolbar.addWidget(self.btn_open)
        toolbar.addWidget(self.btn_calc)
        toolbar.addWidget(self.btn_export)
        toolbar.addStretch()

        self.lbl_file = QLabel("Файл не загружен")
        self.lbl_file.setStyleSheet("color: #666; font-style: italic;")
        toolbar.addWidget(self.lbl_file)

        layout.addLayout(toolbar)

        # Вкладки
        self.tabs = QTabWidget()
        self.plate_tab = PlateTab()
        self.cal_tab = CalibrationTab()
        self.res_tab = ResultsTab()

        self.tabs.addTab(self.plate_tab, "Планшет")
        self.tabs.addTab(self.cal_tab, "Калибровка")
        self.tabs.addTab(self.res_tab, "Результаты")

        layout.addWidget(self.tabs)

        # Статусная строка
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Готово")

        # Меню
        self._build_menu()

    # ---- меню ----
    def _build_menu(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("Файл")

        act_open = QAction("Открыть…", self)
        act_open.triggered.connect(self.open_file)
        file_menu.addAction(act_open)

        file_menu.addSeparator()

        act_exit = QAction("Выход", self)
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)

        help_menu = menubar.addMenu("Справка")
        act_about = QAction("О программе", self)
        act_about.triggered.connect(self.show_about)
        help_menu.addAction(act_about)

    # ---- действия ----
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть файл Rotor Gene",
            "",
            "Excel файлы (*.xls *.xlsx);;Все файлы (*)"
        )
        if not path:
            return

        # Курсор ожидания для больших файлов
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            try:
                self.project = parse_file(path)
            except ParserError as e:
                QMessageBox.critical(self, "Ошибка чтения", str(e))
                return
            except Exception as e:
                QMessageBox.critical(
                    self, "Неожиданная ошибка",
                    f"Не удалось прочитать файл:\n{e}"
                )
                return
        finally:
            QApp.restoreOverrideCursor()

        self.lbl_file.setText(f"Файл: {Path(path).name}")
        self.status.showMessage(
            f"Загружено: {len(self.project.plate_wells)} лунок, "
            f"{len(self.project.standards)} эталонов"
        )

        # Заполнить вкладки
        self.plate_tab.load_project(self.project)
        self.cal_tab.load_project(self.project)
        self.res_tab.load_project(self.project)

        self.btn_calc.setEnabled(True)
        self.btn_export.setEnabled(True)

    def recalculate(self):
        if not self.project:
            return
        try:
            compute_results(self.project)
        except CalculationError as e:
            QMessageBox.warning(self, "Ошибка расчёта", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
            return

        self.plate_tab.refresh()
        self.cal_tab.refresh()
        self.res_tab.refresh()
        self.status.showMessage("Пересчёт выполнен")

    def export_results(self):
        if not self.project:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить результаты",
            "rotor_gene_results.xlsx",
            "Excel (*.xlsx)"
        )
        if not path:
            return
        try:
            self.res_tab.export_to_excel(path)
            QMessageBox.information(self, "Готово", f"Результаты сохранены:\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка экспорта", str(e))

    def show_about(self):
        QMessageBox.about(
            self,
            "О программе",
            "Rotor Gene qPCR Analyzer\n"
            "Версия 1.0\n\n"
            "Приложение для обработки результатов ПЦР в реальном времени\n"
            "от приборов Rotor Gene.\n\n"
            "Шаблон: ГМИ-квант\n"
        )
