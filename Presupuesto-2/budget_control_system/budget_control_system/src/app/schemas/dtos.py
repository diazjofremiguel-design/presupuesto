"""Esquemas Pydantic (DTOs).

Separan el contrato de la API del modelo de base de datos. Validan y serializan
lo que entra y sale por HTTP sin exponer detalles internos del ORM.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import (
    AccountType,
    AlertSeverity,
    AlertStatus,
    Currency,
    Periodicity,
    Recurrence,
    Semaforo,
    VarianceSign,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------- Centro de costo -------------------------------- #
class CostCenterCreate(BaseModel):
    code: str = Field(..., max_length=32)
    name: str = Field(..., max_length=128)


class CostCenterOut(ORMModel):
    id: int
    code: str
    name: str
    created_at: datetime


# --------------------------- Línea presupuestaria --------------------------- #
class BudgetLineCreate(BaseModel):
    cost_center_id: int
    account_code: str = Field(..., max_length=32)
    account_name: str = Field(..., max_length=128)
    account_type: AccountType
    periodicity: Periodicity = Periodicity.MONTHLY
    period: str = Field(..., max_length=16, examples=["2026-01"])
    budget_amount: Decimal = Field(..., ge=0)


class BudgetLineOut(ORMModel):
    id: int
    cost_center_id: int
    account_code: str
    account_name: str
    account_type: AccountType
    periodicity: Periodicity
    period: str
    budget_amount: Decimal
    item_name: str
    currency: Currency
    reference_amount: Decimal
    approval_pct: Decimal
    recurrence: Recurrence


# --------------------------- Movimiento real -------------------------------- #
class ActualEntryCreate(BaseModel):
    budget_line_id: int
    entry_date: date | None = None
    amount: Decimal = Field(..., description="Importe real ejecutado en el periodo")
    description: str = Field(default="", max_length=256)
    source: str = Field(default="manual", max_length=64)


class ActualEntryOut(ORMModel):
    id: int
    budget_line_id: int
    entry_date: date
    amount: Decimal
    description: str
    source: str


# --------------------------- Alertas / desviaciones ------------------------- #
class DeviationAlertOut(ORMModel):
    id: int
    budget_line_id: int
    computed_at: datetime
    budget_amount: Decimal
    actual_amount: Decimal
    absolute_variance: Decimal
    relative_variance: Decimal
    sign: VarianceSign
    semaforo: Semaforo
    severity: AlertSeverity
    status: AlertStatus
    message: str


class ControlRunSummary(BaseModel):
    """Resumen de una ejecución del control presupuestario."""

    period: str | None
    lines_evaluated: int
    alerts_generated: int
    critical: int
    warning: int
    info: int


class ImportResultOut(BaseModel):
    cost_center_code: str
    items_imported: int
    budget_lines_upserted: int
    periods: int
    total_annual: str


class ParametersOut(BaseModel):
    entity: str
    fiscal_year: int
    base_currency: str
    exchange_rates: dict[str, Decimal]
    semaforo_over: Decimal
    semaforo_under: Decimal
    warning_threshold: Decimal
    critical_threshold: Decimal
    currencies: list[str]
    recurrence_types: list[str]
    accounts: list[dict]
    period_labels: list[str]


# --------------------------- Flujo de caja ---------------------------------- #
class ProjectedPeriodOut(BaseModel):
    label: str
    inflows: Decimal
    outflows: Decimal
    net_flow: Decimal
    ending_balance: Decimal


class CashFlowProjectionOut(BaseModel):
    opening_balance: Decimal
    burn_rate: Decimal
    runway_periods: Decimal | None
    breakpoint_label: str | None
    periods: list[ProjectedPeriodOut]
