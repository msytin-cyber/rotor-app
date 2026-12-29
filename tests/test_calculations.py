"""Тесты расчётного ядра (core/calculations.py)."""

import math

from core.models import Project, Well, Standard, CalibrationResult
from core.calculations import (
    linear_regression,
    build_calibration,
    quantity_from_dct,
    compute_results,
    CalculationError,
    _student_t_pvalue,
)


def _make_calibration():
    """Создаёт калибровку с 3 эталонами (как в шаблоне ГМИ-квант)."""
    standards = [
        Standard(name="0.1%", concentration_percent=0.1, log_conc=-1.0, dct=11.83),
        Standard(name="1%", concentration_percent=1.0, log_conc=0.0, dct=8.63),
        Standard(name="5%", concentration_percent=5.0, log_conc=math.log10(5), dct=5.35),
    ]
    return build_calibration(standards)


def test_linear_regression_perfect():
    """y = 2x + 1 — идеальная линейная зависимость."""
    x = [0.0, 1.0, 2.0, 3.0]
    y = [1.0, 3.0, 5.0, 7.0]
    res = linear_regression(x, y)
    assert abs(res.slope - 2.0) < 1e-9
    assert abs(res.intercept - 1.0) < 1e-9
    assert abs(res.r_squared - 1.0) < 1e-9
    assert abs(res.r_value - 1.0) < 1e-9


def test_linear_regression_negative_slope():
    """Отрицательный наклон должен давать отрицательный r_value."""
    x = [0.0, 1.0, 2.0]
    y = [10.0, 5.0, 0.0]
    res = linear_regression(x, y)
    assert res.slope < 0
    assert res.r_value < 0
    assert abs(res.r_squared - 1.0) < 1e-9


def test_quantity_from_dct_roundtrip():
    """Круговое преобразование: concentration → DCt → concentration."""
    cal = _make_calibration()

    for conc, dct in [(0.1, 11.83), (1.0, 8.63), (5.0, 5.35)]:
        qty = quantity_from_dct(dct, cal)
        assert qty is not None
        # r² не идеально (0.988), допускаем отклонение до 25%
        rel_err = abs(qty - conc) / conc
        assert rel_err < 0.25, f"conc={conc}: ожидалось ~{conc}, got {qty} (отклонение {rel_err:.1%})"


def test_quantity_from_dct_zero_slope():
    """Нулевой наклон должен вызывать CalculationError."""
    cal = CalibrationResult(
        slope=0.0, intercept=10.0, r_value=0.0, r_squared=0.0,
        p_value=None, std_err=None, equation="DCt = 0 × log₁₀(%) + 10"
    )
    try:
        quantity_from_dct(5.0, cal)
        assert False, "Должно быть исключение"
    except CalculationError:
        pass


def test_compute_results_no_standards_raises():
    """Без эталонов и без reference_dct должно вызываться исключение."""
    project = Project()
    project.plate_wells = [Well(position="A1", well_number=1, reporter="FAM", ct=20.0)]
    try:
        compute_results(project)
        assert False, "Должно быть исключение"
    except CalculationError as exc:
        assert "reference DCt" in str(exc) or "эталоны" in str(exc)


def test_compute_results_with_reference():
    """Расчёт с заданным reference_dct без эталонов."""
    project = Project()
    project.plate_wells = [Well(position="A1", well_number=1, reporter="FAM", ct=20.0)]
    compute_results(project, reference_dct=18.0)
    assert project.plate_wells[0].delta_ct == 2.0


def test_replication_stats():
    """Среднее и СКО по репликатам (с калибровкой для расчёта quantity)."""
    project = Project()
    cal = _make_calibration()
    project.calibration = cal

    # Создаём лунки с одинаковым delta_ct → одинаковое quantity
    dct_vals = [2.0, 2.2, 1.8]  # примерно одинаковые
    for i, dct in enumerate(dct_vals):
        ct = 18.0 + dct
        qty = quantity_from_dct(dct, cal)
        project.plate_wells.append(
            Well(position=f"A{i+1}", well_number=i+1, reporter="FAM", ct=ct,
                 replicate_group="grp1", quantity=qty)
        )

    compute_results(project, reference_dct=18.0)

    for w in project.plate_wells:
        assert w.qty_mean is not None, f"qty_mean is None for {w.position}"
        assert w.qty_std is not None, f"qty_std is None for {w.position}"


def test_replication_single_value_std_none():
    """Для одного значения в группе репликатов СКО = None."""
    project = Project()
    cal = _make_calibration()
    project.calibration = cal

    dct = 2.0
    qty = quantity_from_dct(dct, cal)
    project.plate_wells.append(
        Well(position="A1", well_number=1, reporter="FAM", ct=18.0 + dct,
             replicate_group="grp1", quantity=qty)
    )

    compute_results(project, reference_dct=18.0)

    assert project.plate_wells[0].qty_mean is not None
    assert project.plate_wells[0].qty_std is None


def test_student_t_pvalue():
    """p-value для t=0 должен быть 1.0."""
    p = _student_t_pvalue(0.0, 10)
    assert p is not None
    assert abs(p - 1.0) < 1e-9
