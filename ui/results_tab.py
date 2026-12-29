"""Вкладка «Результаты»: итоговая таблица и экспорт в Excel."""

from __future__ import annotations

import os
from typing import Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QHeaderView, QMessageBox, QGroupBox, QFormLayout
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from core.models import Project, Well
from core.calculations import compute_results, CalculationError


class ResultsTab(QWidget):
    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        self.lbl_info = QLabel("Результаты не рассчитаны")
        self.lbl_info.setStyleSheet("font-weight: bold; color: #666;")
        layout.addWidget(self.lbl_info)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "Лунка", "Позиция", "Ct", "ΔCt", "Количество",
            "Среднее (репликат)", "СКО", "Процент", "Имя", "Флаг"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, stretch=1)

        # Сводка калибровки
        sum_box = QGroupBox("Сводка калибровочной кривой")
        sum_form = QFormLayout(sum_box)
        self.lbl_cal_eq = QLabel("—")
        self.lbl_cal_r2 = QLabel("—")
        self.lbl_cal_p = QLabel("—")
        sum_form.addRow("Уравнение:", self.lbl_cal_eq)
        sum_form.addRow("r²:", self.lbl_cal_r2)
        sum_form.addRow("p-value:", self.lbl_cal_p)
        layout.addWidget(sum_box)

        btns = QHBoxLayout()
        btn_calc = QPushButton("Выполнить расчёт")
        btn_calc.clicked.connect(self.run_calculation)
        btns.addWidget(btn_calc)
        btns.addStretch()
        layout.addLayout(btns)

    def load_project(self, project: Project):
        self.project = project
        self.lbl_info.setText(f"Готов к расчёту: {len(project.plate_wells)} лунок")
        self._clear_table()

    def refresh(self):
        if not self.project:
            return
        self._fill_table()
        self._fill_summary()

    def run_calculation(self):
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
        self.refresh()
        self.lbl_info.setText("Расчёт выполнен")

    def _clear_table(self):
        self.table.setRowCount(0)

    def _fill_table(self):
        if not self.project:
            return
        wells = self.project.plate_wells
        self.table.setRowCount(len(wells))
        for row, w in enumerate(wells):
            vals = [
                QTableWidgetItem(str(w.well_number)),
                QTableWidgetItem(w.position),
                QTableWidgetItem("—" if w.ct is None else f"{w.ct:.2f}"),
                QTableWidgetItem("—" if w.delta_ct is None else f"{w.delta_ct:.2f}"),
                QTableWidgetItem("—" if w.quantity is None else f"{w.quantity:.4f}"),
                QTableWidgetItem("—" if w.qty_mean is None else f"{w.qty_mean:.4f}"),
                QTableWidgetItem("—" if w.qty_std is None else f"{w.qty_std:.4f}"),
                QTableWidgetItem("—" if w.percent is None else f"{w.percent:.4f}"),
                QTableWidgetItem(w.name),
                QTableWidgetItem(w.flag),
            ]
            # Подсветка флагов
            if w.flag and w.flag != "OK":
                for it in vals:
                    it.setBackground(QColor("#ffe6e6"))
            for col, it in enumerate(vals):
                if col in (0, 1, 8, 9):
                    it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, col, it)

    def _fill_summary(self):
        cal = self.project.calibration
        if cal:
            self.lbl_cal_eq.setText(cal.equation)
            self.lbl_cal_r2.setText(f"{cal.r_squared:.6f}")
            self.lbl_cal_p.setText(f"{cal.p_value:.2e}")
        else:
            self.lbl_cal_eq.setText("Нет данных для калибровки")
            self.lbl_cal_r2.setText("—")
            self.lbl_cal_p.setText("—")

    def export_to_excel(self, path: str):
        if not self.project:
            raise RuntimeError("Нет проекта для экспорта")

        try:
            import openpyxl
        except ImportError:
            raise RuntimeError("Библиотека openpyxl не установлена")

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Результаты"

        # Заголовок документа (аналогично шаблону ГМИ-квант)
        ws["A1"] = "ГМИ-квант"
        ws["A2"] = "Источник: " + (self.project.source_file or "")
        ws["A3"] = "Прибор: " + self.project.instrument

        headers = ("Лунка", "Позиция", "Ct", "ΔCt", "Количество",
                   "Среднее репликата", "СКО", "Процент", "Имя образца", "Флаг")
        for col, h in enumerate(headers, start=1):
            ws.cell(row=5, column=col, value=h)

        r = 6
        for w in self.project.plate_wells:
            ws.cell(row=r, column=1, value=w.well_number)
            ws.cell(row=r, column=2, value=w.position)
            ws.cell(row=r, column=3, value=w.ct)
            ws.cell(row=r, column=4, value=w.delta_ct)
            ws.cell(row=r, column=5, value=w.quantity)
            ws.cell(row=r, column=6, value=w.qty_mean)
            ws.cell(row=r, column=7, value=w.qty_std)
            ws.cell(row=r, column=8, value=w.percent)
            ws.cell(row=r, column=9, value=w.name)
            ws.cell(row=r, column=10, value=w.flag)
            r += 1

        # Калибровка
        r += 2
        ws.cell(row=r, column=1, value="Калибровочная кривая").font = openpyxl.styles.Font(bold=True)
        r += 1
        cal = self.project.calibration
        if cal:
            ws.cell(row=r, column=1, value="Уравнение:"); ws.cell(row=r, column=2, value=cal.equation); r += 1
            ws.cell(row=r, column=1, value="r²:"); ws.cell(row=r, column=2, value=cal.r_squared); r += 1
            pval = cal.p_value if cal.p_value is not None else "n/a"
            ws.cell(row=r, column=1, value="p-value:"); ws.cell(row=r, column=2, value=pval); r += 1
        else:
            ws.cell(row=r, column=1, value="Нет данных")

        # Ширина столбцов
        for col in range(1, 11):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 18

        # Атомарное сохранение: сначала во временный файл, затем переименовать
        tmp_path = path + ".tmp"
        wb.save(tmp_path)
        os.replace(tmp_path, path)
