"""Вкладка «Калибровка»: эталоны, линейная регрессия, график."""

from __future__ import annotations

import math
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QDoubleSpinBox, QLineEdit, QGroupBox,
    QFormLayout, QHeaderView, QMessageBox, QSplitter
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from core.models import Project, Standard, CalibrationResult
from core.calculations import build_calibration, CalculationError

import numpy as np

# Matplotlib в Qt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


class CalibrationTab(QWidget):
    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Левая панель — таблица эталонов + ввод
        left = QWidget()
        left_layout = QVBoxLayout(left)

        self.lbl_info = QLabel("Эталонов: 0")
        self.lbl_info.setStyleSheet("font-weight: bold;")
        left_layout.addWidget(self.lbl_info)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            "Название", "Концентрация %", "log₁₀(%)", "DCt"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        left_layout.addWidget(self.table, stretch=1)

        edit_box = QGroupBox("Добавить / отредактировать эталон")
        form = QFormLayout(edit_box)

        self.edit_name = QLineEdit()
        self.edit_conc = QDoubleSpinBox(); self.edit_conc.setRange(0.0001, 1e6); self.edit_conc.setDecimals(4)
        self.edit_dct = QDoubleSpinBox(); self.edit_dct.setRange(0, 100); self.edit_dct.setDecimals(4)

        form.addRow("Название:", self.edit_name)
        form.addRow("Концентрация %:", self.edit_conc)
        form.addRow("DCt:", self.edit_dct)

        btns = QHBoxLayout()
        btn_add = QPushButton("Добавить эталон")
        btn_add.clicked.connect(self.add_standard)
        btn_del = QPushButton("Удалить выбранное")
        btn_del.clicked.connect(self.delete_standard)
        btns.addWidget(btn_add)
        btns.addWidget(btn_del)
        btns.addStretch()
        form.addRow(btns)

        left_layout.addWidget(edit_box)

        # Результат калибровки
        res_box = QGroupBox("Уравнение калибровочной кривой")
        res_form = QFormLayout(res_box)
        self.lbl_eq = QLabel("—")
        self.lbl_eq.setStyleSheet("font-family: monospace; font-size: 13px;")
        self.lbl_r2 = QLabel("—")
        res_form.addRow("Уравнение:", self.lbl_eq)
        res_form.addRow("r²:", self.lbl_r2)
        left_layout.addWidget(res_box)

        splitter.addWidget(left)

        # Правая панель — график
        self.figure = Figure(figsize=(5, 4), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        splitter.addWidget(self.canvas)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        layout.addWidget(splitter)

    # ---- загрузка ----
    def load_project(self, project: Project):
        self.project = project
        self.lbl_info.setText(f"Эталонов: {len(project.standards)}")
        self._fill_table()

    def refresh(self):
        if not self.project:
            return
        self.lbl_info.setText(f"Эталонов: {len(self.project.standards)}")
        self._fill_table()
        self._draw_plot()

    def _fill_table(self):
        self.table.setRowCount(len(self.project.standards))
        for row, s in enumerate(self.project.standards):
            vals = [
                QTableWidgetItem(s.name),
                QTableWidgetItem(f"{s.concentration_percent:g}"),
                QTableWidgetItem(f"{s.log_conc:.4f}"),
                QTableWidgetItem(f"{s.dct:.4f}"),
            ]
            for col, it in enumerate(vals):
                it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, col, it)

    def _draw_plot(self):
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        stds = self.project.standards
        if stds:
            x = [s.log_conc for s in stds]
            y = [s.dct for s in stds]
            labels = [s.name for s in stds]
            ax.scatter(x, y, c="#1f77b4", s=60, label="Эталоны", zorder=3)
            for xi, yi, lb in zip(x, y, labels):
                ax.annotate(lb, (xi, yi), textcoords="offset points", xytext=(5, 5), fontsize=8)

        cal = self.project.calibration
        if cal is not None and len(stds) >= 2:
            xmin = min(s.log_conc for s in stds) - 0.2
            xmax = max(s.log_conc for s in stds) + 0.2
            x_line = np.linspace(xmin, xmax, 100)
            y_line = cal.slope * x_line + cal.intercept
            ax.plot(x_line, y_line, "r-", linewidth=2, label="Регрессия")
            ax.set_title(f"Калибровочная кривая\n{cal.equation}", fontsize=10)
        else:
            ax.set_title("Калибровочная кривая (недостаточно данных)", fontsize=10)

        ax.set_xlabel("log₁₀(концентрация, %)")
        ax.set_ylabel("DCt")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        self.figure.tight_layout()
        self.canvas.draw()

    # ---- действия ----
    def add_standard(self):
        if not self.project:
            return
        name = self.edit_name.text().strip() or f"Standard {len(self.project.standards)+1}"
        conc = self.edit_conc.value()
        dct = self.edit_dct.value()
        self.project.standards.append(Standard(
            name=name,
            concentration_percent=conc,
            log_conc=math.log10(conc) if conc > 0 else 0.0,
            dct=dct,
        ))
        self.edit_name.clear()
        self.edit_conc.setValue(0.001)
        self.edit_dct.setValue(0.0)
        self.refresh()

    def delete_standard(self):
        if not self.project:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Удаление", "Выберите строку эталона для удаления.")
            return
        row = rows[0].row()
        del self.project.standards[row]
        self.refresh()
