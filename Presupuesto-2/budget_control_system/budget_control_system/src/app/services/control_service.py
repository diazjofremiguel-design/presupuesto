"""Servicio de Control Presupuestario (caso de uso / capa de aplicación).

Orquesta el flujo completo del control:
  1. Recupera las líneas presupuestarias (opcionalmente filtradas por periodo).
  2. Agrega los movimientos reales imputados a cada línea.
  3. Invoca el VarianceEngine (lógica pura) para clasificar cada desviación.
  4. Persiste una DeviationAlert por cada línea evaluada (trazabilidad completa).
  5. Devuelve un resumen ejecutivo de la corrida.

Esta capa SÍ conoce la base de datos, pero delega toda la matemática financiera
en el motor puro. Es el patrón "servicio de aplicación" de la arquitectura por capas.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.parameters import get_parameters
from app.domain.enums import AlertSeverity
from app.domain.models import ActualEntry, BudgetLine, DeviationAlert
from app.schemas.dtos import ControlRunSummary
from app.services.variance_engine import SemaforoBand, VarianceEngine, VarianceThresholds


class BudgetControlService:
    def __init__(self, db: Session, engine: VarianceEngine | None = None) -> None:
        self.db = db
        params = get_parameters()
        self.engine = engine or VarianceEngine(
            thresholds=VarianceThresholds(
                warning=params.severity_thresholds.warning,
                critical=params.severity_thresholds.critical,
            ),
            semaforo_band=SemaforoBand(
                over_threshold=params.semaforo.over_threshold,
                under_threshold=params.semaforo.under_threshold,
            ),
        )

    def run_control(self, period: str | None = None) -> ControlRunSummary:
        lines = self._fetch_lines(period)

        counts = {AlertSeverity.CRITICAL: 0, AlertSeverity.WARNING: 0, AlertSeverity.INFO: 0}
        alerts_generated = 0

        for line in lines:
            actual = self._sum_actuals(line.id)
            result = self.engine.analyze(
                account_type=line.account_type,
                budget=line.budget_amount,
                actual=actual,
            )
            alert = DeviationAlert(
                budget_line_id=line.id,
                budget_amount=result.budget,
                actual_amount=result.actual,
                absolute_variance=result.absolute_variance,
                relative_variance=result.relative_variance,
                sign=result.sign,
                semaforo=result.semaforo,
                severity=result.severity,
                message=self._build_message(line, result),
            )
            self.db.add(alert)
            counts[result.severity] += 1
            alerts_generated += 1

        self.db.commit()

        return ControlRunSummary(
            period=period,
            lines_evaluated=len(lines),
            alerts_generated=alerts_generated,
            critical=counts[AlertSeverity.CRITICAL],
            warning=counts[AlertSeverity.WARNING],
            info=counts[AlertSeverity.INFO],
        )

    # ------------------------------ helpers -------------------------------- #
    def _fetch_lines(self, period: str | None) -> list[BudgetLine]:
        stmt = select(BudgetLine)
        if period:
            stmt = stmt.where(BudgetLine.period == period)
        return list(self.db.scalars(stmt).all())

    def _sum_actuals(self, budget_line_id: int) -> Decimal:
        total = self.db.scalar(
            select(func.coalesce(func.sum(ActualEntry.amount), 0)).where(
                ActualEntry.budget_line_id == budget_line_id
            )
        )
        return Decimal(str(total or 0))

    @staticmethod
    def _build_message(line: BudgetLine, result) -> str:
        pct = result.relative_variance * 100
        semaforo_icon = {"green": "🟢", "red": "🔴", "yellow": "🟡", "no_data": "⬜"}.get(
            result.semaforo.value, "⬜"
        )
        return (
            f"[{line.period}] {line.item_name or line.account_name} ({line.account_type.value}): "
            f"presupuesto {result.budget}, real {result.actual}, "
            f"desviación {result.absolute_variance} ({pct:.2f}%) -> "
            f"{semaforo_icon} {result.sign.value.upper()} / {result.severity.value.upper()}"
        )
