"""Ingesta de la matriz de presupuesto en Excel.

Lee un libro con el formato de "Control_Ppto_TI_Operaciones_2026" y lo traduce
al modelo del sistema. El mapeo del layout está PARAMETRIZADO aquí para no
depender de posiciones mágicas dispersas por el código:

  Hoja: 'Presupuesto Mensual'
    Fila 6  -> cabeceras
    Filas de CATEGORÍA -> col A con texto y col B vacía (título de cuenta)
    Filas de ÍTEM      -> col A numérica (N°)
    Columnas por ítem:
       B=CUENTA  C=TIPO  D=RECURRENCIA  E=ÍTEM  F=MON.  G=MONTO REF.
       H,K,N,...=PRESUP mensual (cada 3 columnas, 12 meses)
       AW=% APROBADO

Cada ítem se "explota" en 12 líneas presupuestarias (una por mes), que es
justo lo que el modelo BudgetLine espera. Los importes PRESUP mensuales ya
vienen en CLP con el % aprobado y la indexación aplicados en el origen, así que
se cargan tal cual (no se recalculan) para no introducir discrepancias.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import openpyxl

from app.core.parameters import BudgetParameters, get_parameters
from app.domain.enums import Currency, Recurrence

SHEET_NAME = "Presupuesto Mensual"
HEADER_ROW = 6
DATA_START_ROW = 7
# Columna del primer PRESUP mensual (H = col 8) y paso entre meses (3 columnas).
FIRST_PRESUP_COL = 8
MONTH_STEP = 3
APPROVAL_COL = 49  # AW = % APROBADO

_CURRENCY_MAP = {"CLP": Currency.CLP, "USD": Currency.USD, "UF": Currency.UF}
_RECURRENCE_MAP = {"Recurrente": Recurrence.RECURRING, "Adicional": Recurrence.ADDITIONAL}


@dataclass
class ParsedItem:
    number: int
    account_name: str
    item_name: str
    currency: Currency
    reference_amount: Decimal
    approval_pct: Decimal
    recurrence: Recurrence
    monthly_budget: list[Decimal]  # 12 valores CLP, uno por periodo


@dataclass
class ParsedMatrix:
    items: list[ParsedItem] = field(default_factory=list)

    @property
    def total_annual(self) -> Decimal:
        return sum((sum(i.monthly_budget) for i in self.items), Decimal("0"))


def _dec(value) -> Decimal:
    if value in (None, ""):
        return Decimal("0")
    return Decimal(str(value))


class ExcelBudgetLoader:
    def __init__(self, params: BudgetParameters | None = None) -> None:
        self.params = params or get_parameters()

    def parse(self, path: str | Path) -> ParsedMatrix:
        wb = openpyxl.load_workbook(path, data_only=True)
        if SHEET_NAME not in wb.sheetnames:
            raise ValueError(f"El libro no contiene la hoja '{SHEET_NAME}'")
        ws = wb[SHEET_NAME]
        n_months = len(self.params.period_labels)

        matrix = ParsedMatrix()
        for row in range(DATA_START_ROW, ws.max_row + 1):
            number = ws.cell(row=row, column=1).value
            # Solo procesamos filas de ÍTEM (col A numérica). Categorías y
            # subtotales se ignoran: se derivan de los propios ítems.
            if not isinstance(number, (int, float)):
                continue

            account_name = ws.cell(row=row, column=2).value
            item_name = ws.cell(row=row, column=5).value
            if not account_name or not item_name:
                continue

            currency = _CURRENCY_MAP.get(str(ws.cell(row=row, column=6).value or "CLP").strip(), Currency.CLP)
            recurrence = _RECURRENCE_MAP.get(str(ws.cell(row=row, column=4).value or "Recurrente").strip(), Recurrence.RECURRING)
            reference_amount = _dec(ws.cell(row=row, column=7).value)
            approval_pct = _dec(ws.cell(row=row, column=APPROVAL_COL).value) or Decimal("1")

            monthly = [
                _dec(ws.cell(row=row, column=FIRST_PRESUP_COL + m * MONTH_STEP).value)
                for m in range(n_months)
            ]

            matrix.items.append(
                ParsedItem(
                    number=int(number),
                    account_name=str(account_name).strip(),
                    item_name=str(item_name).strip(),
                    currency=currency,
                    reference_amount=reference_amount,
                    approval_pct=approval_pct,
                    recurrence=recurrence,
                    monthly_budget=monthly,
                )
            )
        return matrix
