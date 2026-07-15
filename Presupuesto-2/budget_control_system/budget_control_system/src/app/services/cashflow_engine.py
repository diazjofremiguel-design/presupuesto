"""Motor de Flujo de Caja (Cash Flow Engine).

Toma una serie de periodos con entradas y salidas (presupuestadas o reales) y
construye la proyección de tesorería, encadenando saldos periodo a periodo.

Métricas de CFO que produce:
  - Flujo neto por periodo      = entradas - salidas
  - Saldo final acumulado       = saldo inicial + suma de flujos netos
  - Burn rate                   = consumo neto medio de caja (solo periodos con burn)
  - Runway (meses)              = saldo actual / burn rate mensual
  - Punto de ruptura (breakpoint): primer periodo con saldo proyectado < 0
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence

CENTS = Decimal("0.01")


@dataclass(frozen=True)
class PeriodFlow:
    """Entradas y salidas de un periodo. `label` p.ej. '2026-01'."""

    label: str
    inflows: Decimal
    outflows: Decimal

    @property
    def net(self) -> Decimal:
        return (Decimal(self.inflows) - Decimal(self.outflows)).quantize(CENTS)


@dataclass(frozen=True)
class ProjectedPeriod:
    label: str
    inflows: Decimal
    outflows: Decimal
    net_flow: Decimal
    ending_balance: Decimal


@dataclass(frozen=True)
class CashFlowProjection:
    opening_balance: Decimal
    periods: list[ProjectedPeriod]
    burn_rate: Decimal            # >0 = consumo medio de caja por periodo
    runway_periods: Decimal | None  # None = no hay burn (caja estable o creciente)
    breakpoint_label: str | None    # Primer periodo con saldo < 0, si existe


class CashFlowEngine:
    def project(
        self,
        *,
        opening_balance: Decimal,
        flows: Sequence[PeriodFlow],
    ) -> CashFlowProjection:
        opening_balance = Decimal(opening_balance)
        balance = opening_balance
        projected: list[ProjectedPeriod] = []
        breakpoint_label: str | None = None

        for flow in flows:
            net = flow.net
            balance = (balance + net).quantize(CENTS, rounding=ROUND_HALF_UP)
            projected.append(
                ProjectedPeriod(
                    label=flow.label,
                    inflows=Decimal(flow.inflows).quantize(CENTS),
                    outflows=Decimal(flow.outflows).quantize(CENTS),
                    net_flow=net,
                    ending_balance=balance,
                )
            )
            if balance < 0 and breakpoint_label is None:
                breakpoint_label = flow.label

        burn_rate = self._burn_rate(projected)
        runway = self._runway(opening_balance, projected, burn_rate)

        return CashFlowProjection(
            opening_balance=opening_balance.quantize(CENTS),
            periods=projected,
            burn_rate=burn_rate,
            runway_periods=runway,
            breakpoint_label=breakpoint_label,
        )

    @staticmethod
    def _burn_rate(periods: list[ProjectedPeriod]) -> Decimal:
        """Consumo neto medio considerando solo los periodos que queman caja."""
        burns = [-p.net_flow for p in periods if p.net_flow < 0]
        if not burns:
            return Decimal("0.00")
        return (sum(burns) / Decimal(len(burns))).quantize(CENTS, rounding=ROUND_HALF_UP)

    @staticmethod
    def _runway(
        opening_balance: Decimal,
        periods: list[ProjectedPeriod],
        burn_rate: Decimal,
    ) -> Decimal | None:
        if burn_rate <= 0:
            return None
        current = periods[-1].ending_balance if periods else opening_balance
        if current <= 0:
            return Decimal("0.0")
        return (current / burn_rate).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
