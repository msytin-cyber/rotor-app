"""Базовые модели данных для приложения Rotor Gene qPCR."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Well:
    """Одна лунка планшета."""
    position: str          # например "A1", "B12"
    well_number: int       # порядковый номер 1..96
    reporter: str = "FAM"
    sample_type: str = ""  # Unknown / Standard / NTC / IPC
    ct: Optional[float] = None
    quantity: Optional[float] = None
    name: str = ""         # имя образца
    replicate_group: str = ""  # группа репликатов
    delta_ct: Optional[float] = None
    qty_mean: Optional[float] = None
    qty_std: Optional[float] = None
    percent: Optional[float] = None
    flag: str = ""         # статус/флаг качества


@dataclass
class Standard:
    """Эталонный образец для калибровочной кривой."""
    name: str
    concentration_percent: float   # известное %
    log_conc: float                # log10(concentration)
    dct: float                     # измеренное DCt
    ct: Optional[float] = None
    wells: List[Well] = field(default_factory=list)


@dataclass
class CalibrationResult:
    """Результат построения калибровочной кривой."""
    slope: float
    intercept: float
    r_value: float
    r_squared: float
    p_value: float
    std_err: float
    equation: str


@dataclass
class Project:
    """Весь проект: планшет, стандарты, результаты."""
    plate_wells: List[Well] = field(default_factory=list)
    standards: List[Standard] = field(default_factory=list)
    calibration: Optional[CalibrationResult] = None
    source_file: str = ""
    instrument: str = "Rotor Gene"
    kit_name: str = "ГМИ-квант"
