"""Расчётный движок: калибровочная кривая, ΔCt, количество, проценты.
Зависимости: только numpy (scipy не требуется).
"""

from __future__ import annotations

import logging
import math
from typing import List, Optional

import numpy as np

from core.models import Well, Standard, CalibrationResult, Project

logger = logging.getLogger(__name__)


class CalculationError(Exception):
    pass


# ---------------------------------------------------------------------------
# Вспомогательные статистические функции (без scipy)
# ---------------------------------------------------------------------------

def _betacf(a: float, b: float, x: float) -> float:
    """Продолженная дробь для неполной бета-функции (Numerical Recipes)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Регуляризованная неполная бета-функция I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    else:
        return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _student_t_pvalue(t: float, df: int) -> Optional[float]:
    """Двусторонний p-value для t-статистики Стьюдента."""
    if df <= 0:
        return None
    if t == 0.0:
        return 1.0
    x = df / (df + t * t)
    p = _betainc(x, df / 2.0, 0.5)
    # двусторонний: p = 2 * (1 - CDF(|t|))
    p_two = 2.0 * (1.0 - p)
    # числовая защита
    p_two = max(0.0, min(1.0, p_two))
    return p_two


# ---------------------------------------------------------------------------
# Регрессия
# ---------------------------------------------------------------------------

def linear_regression(x: List[float], y: List[float]) -> CalibrationResult:
    """
    Линейная регрессия y = slope * x + intercept через numpy.polyfit.
    Возвращает CalibrationResult с r², r_value, p_value, std_err.
    """
    if len(x) < 2:
        raise CalculationError("Для регрессии нужно минимум 2 точки")

    x_arr = np.array(x, dtype=float)
    y_arr = np.array(y, dtype=float)

    slope, intercept = np.polyfit(x_arr, y_arr, 1)

    y_pred = slope * x_arr + intercept
    y_mean = float(np.mean(y_arr))

    ss_res = float(np.sum((y_arr - y_pred) ** 2))
    ss_tot = float(np.sum((y_arr - y_mean) ** 2))

    n = len(x_arr)
    df = n - 2

    if ss_tot == 0:
        r_squared = 1.0 if ss_res == 0 else 0.0
        r_value = 1.0 if r_squared == 1.0 else 0.0
        # знак направления связи
        if slope < 0:
            r_value = -abs(r_value)
    else:
        r_squared = 1.0 - ss_res / ss_tot
        r_squared = max(0.0, min(1.0, r_squared))
        r_value = math.sqrt(r_squared)
        if slope < 0:
            r_value = -r_value

    # p-value через t-распределение: t = r * sqrt(df / (1 - r^2))
    p_value: Optional[float] = None
    if df > 0 and r_squared < 1.0:
        t_stat = r_value * math.sqrt(df / (1.0 - r_squared))
        p_value = _student_t_pvalue(abs(t_stat), df)

    # стандартная ошибка наклона
    if df > 0 and ss_res > 0:
        sxx = float(np.sum((x_arr - np.mean(x_arr)) ** 2))
        if sxx > 0:
            std_err = math.sqrt(ss_res / df / sxx)
        else:
            std_err = None
    else:
        std_err = None

    equation = (
        f"DCt = {slope:.4f} × log₁₀(%) + {intercept:.4f}   "
        f"(r² = {r_squared:.6f})"
    )

    return CalibrationResult(
        slope=float(slope),
        intercept=float(intercept),
        r_value=float(r_value),
        r_squared=float(r_squared),
        p_value=p_value,
        std_err=std_err,
        equation=equation,
    )


def build_calibration(standards: List[Standard]) -> CalibrationResult:
    """
    Построить линейную калибровочную кривую:
        x = log10(концентрация в %),  y = DCt
    """
    if len(standards) < 2:
        raise CalculationError("Для калибровки нужно минимум 2 эталона")

    x = [s.log_conc for s in standards]
    y = [s.dct for s in standards]

    return linear_regression(x, y)


# ---------------------------------------------------------------------------
# Обратный расчёт
# ---------------------------------------------------------------------------

def quantity_from_dct(dct: float, cal: CalibrationResult) -> float:
    """
    Обратный расчёт концентрации (%) по измеренному DCt через калибровку.
        log₁₀(%) = (DCt - intercept) / slope
        % = 10 ** log₁₀(%)
    Защита от переполнения и экстраполяции.
    """
    if abs(cal.slope) < 1e-9:
        raise CalculationError("Наклон калибровочной кривой близок к нулю")

    log_conc = (dct - cal.intercept) / cal.slope

    # Разумный диапазон: 1e-6 % … 1e6 %  (log10 от -6 до 6)
    if not (-6.0 <= log_conc <= 6.0):
        raise CalculationError(
            f"Экстраполяция за пределы диапазона калибровки: log₁₀={log_conc:.2f}"
        )

    try:
        return 10.0 ** log_conc
    except OverflowError as exc:
        raise CalculationError(
            f"Переполнение при расчёте концентрации (log₁₀={log_conc:.2f})"
        ) from exc


# ---------------------------------------------------------------------------
# Основной расчёт проекта
# ---------------------------------------------------------------------------

def compute_delta_ct(well: Well, reference_dct: float) -> Optional[float]:
    """ΔCt = Ct_образца − reference (опорное значение)."""
    if well.ct is None:
        return None
    return well.ct - reference_dct


def compute_results(project: Project,
                    reference_dct: Optional[float] = None) -> None:
    """
    Полный расчёт для проекта:
      1. Построить калибровку по эталонам (если есть).
      2. Для каждой лунки с Ct — рассчитать ΔCt, количество, %.
      3. По репликатным группам — среднее и СКО.
    """
    # --- валидация репликатов: не смешивать разные типы образцов ---
    groups_tmp: dict[str, set[str]] = {}
    for well in project.plate_wells:
        if well.replicate_group:
            groups_tmp.setdefault(well.replicate_group, set()).add(well.sample_type)
    for group_name, types in groups_tmp.items():
        if len(types) > 1:
            logger.warning(
                "Репликатная группа '%s' объединяет разные типы образцов: %s",
                group_name, ", ".join(sorted(types)),
            )

    # --- калибровка ---
    if project.standards:
        project.calibration = build_calibration(project.standards)
        logger.info(
            "Калибровка построена: %s, r²=%.6f, p=%s",
            project.calibration.equation,
            project.calibration.r_squared,
            project.calibration.p_value,
        )

    cal = project.calibration

    # --- опорное значение для ΔCt ---
    if reference_dct is None:
        if project.standards:
            reference_dct = float(np.mean([s.dct for s in project.standards]))
        else:
            raise CalculationError(
                "Не задан reference DCt и нет эталонов — расчёт ΔCt невозможен. "
                "Укажите reference_dct или загрузите эталоны."
            )

    # --- по лункам ---
    for well in project.plate_wells:
        if well.ct is None:
            continue

        well.delta_ct = compute_delta_ct(well, reference_dct)

        # количество по калибровке
        if cal is not None:
            try:
                well.quantity = quantity_from_dct(well.delta_ct, cal)
                # percent остаётся индивидуальным (не затираем средним)
                well.percent = well.quantity
            except CalculationError as exc:
                logger.warning("Лунка %s: %s", well.position, exc)
                well.quantity = None
                well.percent = None
                well.flag = "Вне диапазона калибровки"
        else:
            well.quantity = None
            well.percent = None

        # флаг качества по Ct
        if well.ct > 40:
            well.flag = "Высокий Ct"
        elif well.ct is not None and well.ct < 15:
            well.flag = "Очень низкий Ct"
        elif well.flag in ("", None):
            well.flag = "OK"

    # --- репликаты: среднее и СКО ---
    groups: dict[str, List[Well]] = {}
    for well in project.plate_wells:
        if well.replicate_group:
            groups.setdefault(well.replicate_group, []).append(well)

    for group_name, wells in groups.items():
        qty_vals = [w.quantity for w in wells if w.quantity is not None]
        if not qty_vals:
            continue
        mean_q = float(np.mean(qty_vals))
        if len(qty_vals) > 1:
            std_q = float(np.std(qty_vals, ddof=1))
        else:
            std_q = None  # одно значение — СКО не определена
        for w in wells:
            w.qty_mean = mean_q
            w.qty_std = std_q
            # percent НЕ затираем средним — оставляем индивидуальное значение

    logger.info(
        "Расчёт завершён: %d лунок, %d репликатных групп",
        len(project.plate_wells), len(groups),
    )
