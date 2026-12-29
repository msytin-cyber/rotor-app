"""Вкладка «Планшет»: таблица лунок с вводом Ct и имён образцов."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QLineEdit, QComboBox, QMessageBox,
    QHeaderView, QGroupBox, QFormLayout
)
from PyQt6.QtCore import Qt, QRegularExpression
from PyQt6.QtGui import QDoubleValidator, QRegularExpressionValidator

from core.models import Project, Well


class PlateTab(QWidget):
    def __init__(self):
        super().__init__()
        self.project: Optional[Project] = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Инфопанель
        info = QHBoxLayout()
        self.lbl_info = QLabel("Лунок: 0")
        self.lbl_info.setStyleSheet("font-weight: bold;")
        info.addWidget(self.lbl_info)
        info.addStretch()
        layout.addLayout(info)

        # Таблица лунок
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Лунка", "Позиция", "Reporter", "Тип", "Ct", "Количество",
            "Имя образца", "Репликат", "ΔCt"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table, stretch=1)

        # Панель редактирования выделенной строки
        edit_box = QGroupBox("Редактирование выделенной лунки")
        form = QFormLayout(edit_box)

        self.edit_well = QLineEdit(); self.edit_well.setReadOnly(True)

        # Ct — QLineEdit с валидатором (пустое значение = None)
        self.edit_ct = QLineEdit()
        self.edit_ct.setValidator(QDoubleValidator(0.0, 100.0, 2))
        self.edit_ct.setPlaceholderText("пусто = нет значения")

        self.edit_qty = QLineEdit()
        self.edit_qty.setValidator(QDoubleValidator(0.0, 1e9, 4))
        self.edit_qty.setPlaceholderText("пусто = нет значения")

        self.edit_name = QLineEdit()
        self.edit_repl = QLineEdit()
        self.edit_type = QComboBox(); self.edit_type.addItems(["", "Unknown", "Standard", "NTC", "IPC"])

        form.addRow("Лунка:", self.edit_well)
        form.addRow("Ct:", self.edit_ct)
        form.addRow("Количество:", self.edit_qty)
        form.addRow("Имя:", self.edit_name)
        form.addRow("Репликат:", self.edit_repl)
        form.addRow("Тип:", self.edit_type)

        btns = QHBoxLayout()
        btn_save = QPushButton("Сохранить")
        btn_save.clicked.connect(self.save_selected)
        btn_clear = QPushButton("Очистить Ct")
        btn_clear.clicked.connect(self.clear_selected_ct)
        btns.addWidget(btn_save)
        btns.addWidget(btn_clear)
        btns.addStretch()
        form.addRow(btns)

        layout.addWidget(edit_box)

        self.table.itemSelectionChanged.connect(self._on_selection_changed)

    # ---- загрузка данных ----
    def load_project(self, project: Project):
        self.project = project
        wells = project.plate_wells
        self.lbl_info.setText(f"Лунок: {len(wells)}")

        self.table.setRowCount(len(wells))

        for row, well in enumerate(wells):
            self._fill_row(row, well)

        self.table.resizeRowsToContents()

    def _fill_row(self, row: int, well: Well):
        """Заполнить одну строку данными лунки (без полной пересоздания таблицы)."""
        items = [
            QTableWidgetItem(str(well.well_number)),
            QTableWidgetItem(well.position),
            QTableWidgetItem(well.reporter),
            QTableWidgetItem(well.sample_type),
            QTableWidgetItem("" if well.ct is None else f"{well.ct:.2f}"),
            QTableWidgetItem("" if well.quantity is None else f"{well.quantity:.4f}"),
            QTableWidgetItem(well.name),
            QTableWidgetItem(well.replicate_group),
            QTableWidgetItem("" if well.delta_ct is None else f"{well.delta_ct:.2f}"),
        ]
        for col, it in enumerate(items):
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, col, it)

    def refresh(self):
        if not self.project:
            return
        self.lbl_info.setText(f"Лунок: {len(self.project.plate_wells)}")
        for row, well in enumerate(self.project.plate_wells):
            if row < self.table.rowCount():
                self._fill_row(row, well)
        # Если строк стало меньше — удаляем лишние
        while self.table.rowCount() > len(self.project.plate_wells):
            self.table.removeRow(self.table.rowCount() - 1)

    # ---- события ----
    def _on_selection_changed(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self._clear_edit()
            return
        row = rows[0].row()
        if row >= (self.table.rowCount() or 0):
            self._clear_edit()
            return

        well_number_text = self.item_text(row, 0)
        if not well_number_text:
            self._clear_edit()
            return
        well_number = int(well_number_text)

        well = next((w for w in (self.project.plate_wells if self.project else []) if w.well_number == well_number), None)
        if not well:
            return

        self.edit_well.setText(str(well.well_number))
        if well.ct is None:
            self.edit_ct.clear()
        else:
            self.edit_ct.setText(f"{well.ct:.2f}")
        if well.quantity is None:
            self.edit_qty.clear()
        else:
            self.edit_qty.setText(f"{well.quantity:.4f}")
        self.edit_name.setText(well.name)
        self.edit_repl.setText(well.replicate_group)
        idx = self.edit_type.findText(well.sample_type)
        self.edit_type.setCurrentIndex(idx if idx >= 0 else 0)

    def _clear_edit(self):
        self.edit_well.clear()
        self.edit_ct.clear()
        self.edit_qty.clear()
        self.edit_name.clear()
        self.edit_repl.clear()
        self.edit_type.setCurrentIndex(0)

    def save_selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or not self.project:
            return
        row = rows[0].row()
        if row >= self.table.rowCount():
            return

        well_number_text = self.item_text(row, 0)
        if not well_number_text:
            return
        well_number = int(well_number_text)

        well = next((w for w in self.project.plate_wells if w.well_number == well_number), None)
        if not well:
            return

        ct_text = self.edit_ct.text().strip()
        well.ct = float(ct_text) if ct_text else None

        qty_text = self.edit_qty.text().strip()
        well.quantity = float(qty_text) if qty_text else None

        well.name = self.edit_name.text().strip()
        well.replicate_group = self.edit_repl.text().strip()
        well.sample_type = self.edit_type.currentText()

        self.refresh()
        self._on_selection_changed()

    def clear_selected_ct(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or not self.project:
            return
        row = rows[0].row()
        if row >= self.table.rowCount():
            return

        well_number_text = self.item_text(row, 0)
        if not well_number_text:
            return
        well_number = int(well_number_text)

        well = next((w for w in self.project.plate_wells if w.well_number == well_number), None)
        if well:
            well.ct = None
            self.refresh()

    def item_text(self, row: int, col: int) -> str:
        """Безопасное получение текста ячейки с проверкой границ."""
        if row < 0 or row >= self.table.rowCount() or col < 0 or col >= self.table.columnCount():
            return ""
        it = self.table.item(row, col)
        return it.text() if it else ""
