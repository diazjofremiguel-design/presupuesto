"""Enumeraciones del dominio financiero.

Centralizar los tipos evita "strings mágicos" repartidos por el código y hace
que la lógica de favorabilidad de una desviación sea explícita y auditable.
"""
from __future__ import annotations

from enum import Enum


class AccountType(str, Enum):
    """Naturaleza de la cuenta presupuestaria.

    Es la pieza clave para interpretar una desviación: gastar de más es
    *desfavorable* en un egreso, pero ingresar de más es *favorable*.
    """

    INFLOW = "inflow"    # Ingreso / entrada de caja (ventas, cobros, financiación)
    OUTFLOW = "outflow"  # Egreso / salida de caja (nómina, proveedores, impuestos)


class Periodicity(str, Enum):
    """Granularidad temporal del presupuesto y del control."""

    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class VarianceSign(str, Enum):
    """Interpretación de negocio de una desviación, ya normalizada."""

    FAVORABLE = "favorable"
    UNFAVORABLE = "unfavorable"
    ON_TARGET = "on_target"


class AlertSeverity(str, Enum):
    """Severidad de una alerta de control presupuestario."""

    INFO = "info"          # Desviación dentro de tolerancia
    WARNING = "warning"    # Desviación relevante, requiere seguimiento
    CRITICAL = "critical"  # Desviación grave, requiere acción inmediata


class AlertStatus(str, Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class Currency(str, Enum):
    """Monedas admitidas. La conversión a la base (CLP) usa los tipos de cambio
    parametrizados en config/budget_parameters.yaml."""

    CLP = "CLP"
    USD = "USD"
    UF = "UF"   # Unidad de Fomento (unidad reajustable chilena)


class Recurrence(str, Enum):
    """Naturaleza temporal del gasto, tal como aparece en la matriz."""

    RECURRING = "Recurrente"
    ADDITIONAL = "Adicional"


class Semaforo(str, Enum):
    """Semáforo de 3 estados de la matriz (banda ±10% parametrizable).

      🟢 GREEN  -> en rango
      🔴 RED    -> excedido (sobre-ejecución, > +banda)
      🟡 YELLOW -> sub-ejecución (< -banda)
      ⬜ NO_DATA -> sin ejecución real todavía
    """

    GREEN = "green"
    RED = "red"
    YELLOW = "yellow"
    NO_DATA = "no_data"
