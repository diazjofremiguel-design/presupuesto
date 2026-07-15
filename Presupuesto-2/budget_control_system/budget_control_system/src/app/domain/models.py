"""Modelo de datos (SQLAlchemy ORM).

Diseño relacional pensado para control presupuestario:

    CostCenter 1---N BudgetLine 1---N ActualEntry
                         |
                         1---N DeviationAlert

  - CostCenter: unidad organizativa que tiene presupuesto (departamento, proyecto).
  - BudgetLine: importe PRESUPUESTADO para una cuenta, en un periodo concreto.
  - ActualEntry: movimiento REAL de caja imputado a una línea/periodo.
  - DeviationAlert: resultado persistido del control (para trazabilidad/auditoría).
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    DECIMAL,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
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

MONEY = DECIMAL(18, 2)


class CostCenter(Base):
    __tablename__ = "cost_centers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    budget_lines: Mapped[list["BudgetLine"]] = relationship(
        back_populates="cost_center", cascade="all, delete-orphan"
    )


class BudgetLine(Base):
    __tablename__ = "budget_lines"
    __table_args__ = (
        # Una única línea por centro + cuenta + periodo + ítem. La matriz tiene
        # muchos ítems bajo la misma cuenta y periodo, así que el ítem forma parte
        # de la clave natural.
        UniqueConstraint(
            "cost_center_id", "account_code", "period", "item_name", name="uq_budget_line"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cost_center_id: Mapped[int] = mapped_column(ForeignKey("cost_centers.id"), index=True)
    account_code: Mapped[str] = mapped_column(String(32), index=True)
    account_name: Mapped[str] = mapped_column(String(128))
    account_type: Mapped[AccountType] = mapped_column(SAEnum(AccountType))
    periodicity: Mapped[Periodicity] = mapped_column(SAEnum(Periodicity), default=Periodicity.MONTHLY)
    period: Mapped[str] = mapped_column(String(16), index=True)  # p.ej. '2026-01'
    budget_amount: Mapped[Decimal] = mapped_column(MONEY)

    # --- Parámetros tomados de la matriz de presupuesto -------------------- #
    item_name: Mapped[str] = mapped_column(String(256), default="")       # ÍTEM / DESCRIPCIÓN
    currency: Mapped[Currency] = mapped_column(SAEnum(Currency), default=Currency.CLP)
    reference_amount: Mapped[Decimal] = mapped_column(MONEY, default=0)    # MONTO REF. (en su moneda)
    approval_pct: Mapped[Decimal] = mapped_column(DECIMAL(6, 4), default=1)  # % APROBADO
    recurrence: Mapped[Recurrence] = mapped_column(SAEnum(Recurrence), default=Recurrence.RECURRING)

    cost_center: Mapped[CostCenter] = relationship(back_populates="budget_lines")
    actual_entries: Mapped[list["ActualEntry"]] = relationship(
        back_populates="budget_line", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["DeviationAlert"]] = relationship(
        back_populates="budget_line", cascade="all, delete-orphan"
    )


class ActualEntry(Base):
    __tablename__ = "actual_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    budget_line_id: Mapped[int] = mapped_column(ForeignKey("budget_lines.id"), index=True)
    entry_date: Mapped[date] = mapped_column(Date, default=date.today)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    description: Mapped[str] = mapped_column(String(256), default="")
    source: Mapped[str] = mapped_column(String(64), default="manual")  # erp, banco, manual...

    budget_line: Mapped[BudgetLine] = relationship(back_populates="actual_entries")


class DeviationAlert(Base):
    __tablename__ = "deviation_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    budget_line_id: Mapped[int] = mapped_column(ForeignKey("budget_lines.id"), index=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    budget_amount: Mapped[Decimal] = mapped_column(MONEY)
    actual_amount: Mapped[Decimal] = mapped_column(MONEY)
    absolute_variance: Mapped[Decimal] = mapped_column(MONEY)
    relative_variance: Mapped[Decimal] = mapped_column(DECIMAL(9, 4))
    sign: Mapped[VarianceSign] = mapped_column(SAEnum(VarianceSign))
    semaforo: Mapped[Semaforo] = mapped_column(SAEnum(Semaforo), default=Semaforo.NO_DATA, index=True)
    severity: Mapped[AlertSeverity] = mapped_column(SAEnum(AlertSeverity), index=True)
    status: Mapped[AlertStatus] = mapped_column(SAEnum(AlertStatus), default=AlertStatus.OPEN)
    message: Mapped[str] = mapped_column(String(512), default="")

    budget_line: Mapped[BudgetLine] = relationship(back_populates="alerts")
