"""Servicio de conversión de moneda a la moneda base (CLP).

Parametrizado por los tipos de cambio de config/budget_parameters.yaml. Permite:
  - Convertir un monto de referencia (UF/USD/CLP) a CLP.
  - Calcular el presupuesto aprobado aplicando el % Aprobado:
        presupuesto = monto_ref * tipo_cambio * pct_aprobado

Reglas de la matriz respetadas:
  - % Aprobado = 0  -> ítem excluido (presupuesto 0).
  - % Aprobado > 1  -> ampliación de presupuesto (permitida si la política lo habilita).
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.core.parameters import BudgetParameters, get_parameters

CENTS = Decimal("0.01")


class CurrencyConverter:
    def __init__(self, params: BudgetParameters | None = None) -> None:
        self.params = params or get_parameters()

    def to_base(self, amount: Decimal, currency: str) -> Decimal:
        """Convierte `amount` en `currency` a la moneda base (CLP)."""
        rate = self.params.rate(currency)
        return (Decimal(amount) * rate).quantize(CENTS, rounding=ROUND_HALF_UP)

    def approved_budget(
        self,
        *,
        reference_amount: Decimal,
        currency: str,
        approval_pct: Decimal,
    ) -> Decimal:
        """Presupuesto aprobado en CLP a partir del monto solicitado y el % aprobado."""
        approval_pct = Decimal(approval_pct)
        if approval_pct < 0:
            raise ValueError("El % aprobado no puede ser negativo")
        if approval_pct == 0 and self.params.approval.excluded_when_zero:
            return Decimal("0.00")
        if approval_pct > 1 and not self.params.approval.allow_expansion_over_100:
            raise ValueError("Ampliación de presupuesto (>100%) no permitida por política")
        base = self.to_base(reference_amount, currency)
        return (base * approval_pct).quantize(CENTS, rounding=ROUND_HALF_UP)
