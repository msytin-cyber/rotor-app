"""Парсер экспорта Rotor Gene (.xls и .xlsx)."""

from __future__ import annotations

import logging
import math
import re
from pathlib import Path
from typing import List, Dict, Any, Optional

import xlrd
import openpyxl

from core.models import Well, Standard, Project

logger = logging.getLogger(__name__)


class ParserError(Exception):
    pass


# Ожидаемые ключевые столбцы для листа планшета
PLATE_REQUIRED_COLUMNS = ("Well", "Ct")
PLATE_OPTIONAL_COLUMNS = ("Reporter", "Type", "Quantity", " Name", "Name")


def _col_index(header: List[str], name: str) -> Optional[int]:
    """Найти индекс столбца по имени (без учёта регистра/пробелов)."""
    target = name.strip().lower()
    for i, h in enumerate(header):
        if h and h.strip().lower() == target:
            return i
    return None


def _to_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _validate_ct(ct: Optional[float]) -> Optional[float]:
    """Валидация Ct: должен быть в диапазоне [0, 100] и не быть nan/inf."""
    if ct is None:
        return None
    if math.isnan(ct) or math.isinf(ct):
        return None
    if ct < 0 or ct > 100:
        return None
    return ct


def _sheet_name(sheet) -> str:
    """Безопасное получение имени листа (xlrd: .name, openpyxl: .title)."""
    return getattr(sheet, "name", None) or getattr(sheet, "title", str(sheet))


def _well_number_to_position(n: int) -> str:
    """Преобразовать номер лунки 1..96 в позицию A1..H12 (Rotor Gene порядок по колонкам)."""
    col = (n - 1) // 8 + 1   # 1..12
    row = (n - 1) % 8         # 0..7 -> A..H
    letter = chr(ord("A") + row)
    return f"{letter}{col}"


def _sheet_row_values(sheet, r: int) -> List[Any]:
    """Получить значения строки независимо от библиотеки (xlrd/openpyxl)."""
    if hasattr(sheet, "row_values"):
        return sheet.row_values(r)
    # openpyxl
    return [sheet.cell(row=r + 1, column=c + 1).value for c in range(sheet.max_column)]


def _sheet_nrows(sheet) -> int:
    return sheet.nrows if hasattr(sheet, "nrows") else sheet.max_row


def parse_plate_sheet(sheet) -> List[Well]:
    """
    Прочитать лист с разметкой планшета (заголовок: Well, Reporter, Type, ..., Name).
    Возвращает пустой список, если не найдены ключевые столбцы (Well, Ct).
    """
    wells: List[Well] = []
    rows = _sheet_nrows(sheet)

    header_row = None
    header: List[str] = []
    for r in range(min(10, rows)):
        vals = _sheet_row_values(sheet, r)
        str_vals = [str(v) if v else "" for v in vals]
        if any(str(v).strip().lower() == "well" for v in vals if v):
            header_row = r
            header = str_vals
            break

    if header_row is None:
        return wells

    # Проверка ключевых столбцов — иначе это не лист планшета
    idx_well = _col_index(header, "Well")
    idx_ct = _col_index(header, "Ct")
    idx_type = _col_index(header, "Type")
    if idx_well is None or idx_ct is None:
        logger.debug("Лист '%s': не найдены Well/Ct — пропускаем как планшет", _sheet_name(sheet))
        return wells

    idx_reporter = _col_index(header, "Reporter")
    idx_quantity = _col_index(header, "Quantity")
    idx_name = _col_index(header, "Name")  # .strip() внутри _col_index, пробел не нужен

    start = header_row + 1
    for r in range(start, rows):
        vals = _sheet_row_values(sheet, r)

        wn = vals[idx_well] if idx_well < len(vals) else None
        if wn is None or wn == "":
            continue
        try:
            well_number = int(float(wn))
        except (ValueError, TypeError):
            continue

        position = _well_number_to_position(well_number)

        reporter = vals[idx_reporter] if idx_reporter is not None and idx_reporter < len(vals) else "FAM"
        sample_type = vals[idx_type] if idx_type is not None and idx_type < len(vals) else ""
        ct_raw = vals[idx_ct] if idx_ct < len(vals) else None
        ct = _validate_ct(_to_float(ct_raw))
        quantity_raw = vals[idx_quantity] if idx_quantity is not None and idx_quantity < len(vals) else None
        quantity = _to_float(quantity_raw)
        name_val = vals[idx_name] if idx_name is not None and idx_name < len(vals) else ""
        name = str(name_val).strip() if name_val else ""

        wells.append(Well(
            position=position,
            well_number=well_number,
            reporter=str(reporter),
            sample_type=str(sample_type),
            ct=ct,
            quantity=quantity,
            name=name,
        ))

    logger.info("Лист '%s': распознано %d лунок", _sheet_name(sheet), len(wells))
    return wells


def _percent_from_label(label: str) -> Optional[float]:
    """Извлечь концентрацию в процентах из строки '% 0,1%', '1%', '5%'."""
    label = label.replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", label)
    if m:
        return float(m.group(1))
    return None


def parse_calibration_sheet(sheet) -> List[Standard]:
    """
    Прочитать лист с эталонами. Пытается определить столбцы по заголовкам;
    если заголовки отсутствуют — использует эвристику по строкам с '%'.
    """
    standards: List[Standard] = []
    rows = _sheet_nrows(sheet)

    # Сначала пробуем найти заголовки (Concentration / DCt / log10 / Sample)
    header_row = None
    header: List[str] = []
    for r in range(min(10, rows)):
        vals = _sheet_row_values(sheet, r)
        str_vals = [str(v) if v else "" for v in vals]
        joined = " ".join(str_vals).lower()
        if ("концентрат" in joined or "concentration" in joined or "%" in joined) and ("dct" in joined or "dc t" in joined):
            header_row = r
            header = str_vals
            break

    if header_row is not None:
        idx_name = _col_index(header, "Name") or _col_index(header, "Образец") or _col_index(header, "Sample")
        idx_conc = _col_index(header, "Concentration") or _col_index(header, "Концентрация") or _col_index(header, "%")
        idx_log = _col_index(header, "Log") or _col_index(header, "log10") or _col_index(header, "LOG")
        idx_dct = _col_index(header, "DCt") or _col_index(header, "DC T") or _col_index(header, "Dct")

        start = header_row + 1
        for r in range(start, rows):
            vals = _sheet_row_values(sheet, r)

            # имя
            name_val = ""
            if idx_name is not None and idx_name < len(vals):
                name_val = str(vals[idx_name]).strip() if vals[idx_name] else f"Standard {len(standards)+1}"
            else:
                name_val = f"Standard {len(standards)+1}"

            # концентрация
            conc = None
            if idx_conc is not None and idx_conc < len(vals):
                conc = _percent_from_label(str(vals[idx_conc])) if vals[idx_conc] else None
                if conc is None:
                    conc = _to_float(vals[idx_conc])
            if conc is None:
                # пробуем извлечь % из любой ячейки строки
                for v in vals:
                    if isinstance(v, str):
                        c = _percent_from_label(v)
                        if c is not None:
                            conc = c
                            break
            if conc is None:
                continue

            # log10
            log_conc = math.log10(conc) if conc > 0 else None
            if idx_log is not None and idx_log < len(vals):
                v = _to_float(vals[idx_log])
                if v is not None:
                    log_conc = v

            # DCt
            dct = None
            if idx_dct is not None and idx_dct < len(vals):
                dct = _to_float(vals[idx_dct])
            if dct is None:
                # эвристика: взять второе значимое число в строке
                numbers = [n for v in vals if (n := _to_float(v)) is not None]
                if len(numbers) >= 2:
                    dct = numbers[1]
            if dct is None:
                continue

            standards.append(Standard(
                name=name_val,
                concentration_percent=conc,
                log_conc=log_conc if log_conc is not None else math.log10(conc),
                dct=dct,
            ))

        logger.info("Лист '%s': распознано %d эталонов (по заголовкам)", _sheet_name(sheet), len(standards))
        return standards

    # ---- Эвристика (заголовки не найдены) ----
    for r in range(rows):
        vals = _sheet_row_values(sheet, r)

        label = ""
        for v in vals[:4]:
            if v and isinstance(v, str) and ("%" in v or "0,1" in v or "0.1" in v):
                label = v.strip()
                break

        if not label:
            continue

        conc = _percent_from_label(label)
        if conc is None:
            continue

        numbers = [n for v in vals if (n := _to_float(v)) is not None]
        if len(numbers) < 2:
            continue

        log_conc = math.log10(conc) if conc > 0 else numbers[0]
        dct = numbers[2] if len(numbers) >= 3 else numbers[1]

        standards.append(Standard(
            name=label,
            concentration_percent=conc,
            log_conc=log_conc,
            dct=dct,
        ))

    logger.info("Лист '%s': распознано %d эталонов (эвристика)", _sheet_name(sheet), len(standards))
    return standards


def parse_file(path: str) -> Project:
    """
    Открыть .xls или .xlsx файл экспорта Rotor Gene и вернуть Project.
    """
    p = Path(path)
    if not p.exists():
        raise ParserError(f"Файл не найден: {path}")

    project = Project()
    project.source_file = str(p)
    project.kit_name = "ГМИ-квант"

    suffix = p.suffix.lower()

    if suffix == ".xls":
        wb = xlrd.open_workbook(path)
        for sh in wb.sheets():
            name = sh.name.lower()
            wells = parse_plate_sheet(sh)
            if wells:
                if project.plate_wells:
                    logger.warning("Дублирование листа планшета: '%s'", sh.name)
                project.plate_wells = wells
            else:
                stds = parse_calibration_sheet(sh)
                if stds:
                    if project.standards:
                        logger.warning("Дублирование листа эталонов: '%s'", sh.name)
                    project.standards = stds
    elif suffix == ".xlsx":
        wb = openpyxl.load_workbook(path, data_only=True)
        for sh in wb.worksheets:
            wells = parse_plate_sheet(sh)
            if wells:
                if project.plate_wells:
                    logger.warning("Дублирование листа планшета: '%s'", sh.title)
                project.plate_wells = wells
            else:
                stds = parse_calibration_sheet(sh)
                if stds:
                    if project.standards:
                        logger.warning("Дублирование листа эталонов: '%s'", sh.title)
                    project.standards = stds
    else:
        raise ParserError(f"Неподдерживаемое расширение: {suffix}")

    if not project.plate_wells and not project.standards:
        raise ParserError("Не удалось распознать данные Rotor Gene в файле")

    logger.info(
        "Файл '%s' распознан: %d лунок, %d эталонов",
        path, len(project.plate_wells), len(project.standards),
    )
    return project
