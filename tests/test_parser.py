"""Тесты парсера (core/parser.py)."""

import os
import tempfile

import openpyxl

from core.parser import parse_file, ParserError, _validate_ct, _to_float


def test_validate_ct():
    assert _validate_ct(20.0) == 20.0
    assert _validate_ct(0.0) == 0.0
    assert _validate_ct(100.0) == 100.0
    assert _validate_ct(None) is None
    assert _validate_ct(float("nan")) is None
    assert _validate_ct(float("inf")) is None
    assert _validate_ct(-1.0) is None
    assert _validate_ct(101.0) is None


def test_to_float():
    assert _to_float("20.5") == 20.5
    assert _to_float(20.5) == 20.5
    assert _to_float("") is None
    assert _to_float(None) is None
    assert _to_float("abc") is None


def test_parse_xlsx_plate_and_standards():
    """Создаём временный .xlsx с планшетом и эталонами, проверяем парсинг."""
    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    try:
        wb = openpyxl.Workbook()

        # Лист планшета
        ws1 = wb.active
        ws1.title = "Планшет"
        ws1.append(["Well", "Reporter", "Type", "Ct", "Quantity", "Name"])
        for i in range(1, 5):
            ws1.append([i, "FAM", "Unknown", 20.0 + i * 0.5, None, f"Образец {i}"])

        # Лист эталонов
        ws2 = wb.create_sheet("Калибровка")
        ws2.append(["Образец", "Концентрация %", "log10", "DCt"])
        ws2.append(["0.1%", 0.1, -1.0, 11.83])
        ws2.append(["1%", 1.0, 0.0, 8.63])
        ws2.append(["5%", 5.0, 0.6990, 5.35])

        wb.save(tmp.name)
        wb.close()

        project = parse_file(tmp.name)
        assert len(project.plate_wells) == 4
        assert len(project.standards) == 3

        w = project.plate_wells[0]
        assert w.well_number == 1
        assert w.position == "A1"
        assert abs(w.ct - 20.5) < 1e-9  # 20.0 + 1*0.5

        s = project.standards[0]
        assert s.concentration_percent == 0.1
        assert abs(s.dct - 11.83) < 1e-9
    finally:
        os.unlink(tmp.name)


def test_parse_file_not_found():
    try:
        parse_file("несуществующий_файл.xls")
        assert False, "Должно быть исключение"
    except ParserError:
        pass


def test_parse_unsupported_extension():
    tmp = tempfile.NamedTemporaryFile(suffix=".txt", delete=False)
    tmp.write(b"hello")
    tmp.close()
    try:
        try:
            parse_file(tmp.name)
            assert False, "Должно быть исключение"
        except ParserError:
            pass
    finally:
        os.unlink(tmp.name)
