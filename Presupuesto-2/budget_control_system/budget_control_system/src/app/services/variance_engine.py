"""Motor de Desviaciones Presupuestarias (Budget Variance Engine).

Lógica financiera *pura*: recibe cifras, devuelve el análisis. No conoce la base
de datos, ni la API, ni Docker. Esto la hace trivial de testear y de reutilizar
desde un worker programado, un endpoint HTTP o un notebook.

Convenciones del CFO implementadas aquí:
  - Desviación absoluta      = Real - Presupuesto
  - Desviación relativa (%)  = (Real - Presupuesto) / |Presupuesto|
  - Favorabilidad: depende de la NATURALEZA de la cuenta.
        * Ingreso  (inflow):  Real > Presupuesto  -> FAVORABLE
        * Egreso   (outflow): Real > Presupuesto  -> DESFAVORABLE
  - La severidad se decide contra umbrales de tolerancia configurables.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from app.domain.enums import AccountType, AlertSeverity, Semaforo, VarianceSign

# Trabajamos con Decimal en dinero: nunca float. Evita errores de redondeo que
# en finanzas son inaceptables (y auditables).
CENTS = Decimal("0.01")
PCT = Decimal("0.0001")


@dataclass(frozen=True)
class VarianceThresholds:
    """Umbrales de tolerancia (en tanto por uno sobre la desviación relativa).

    Ej.: warning=0.05 y critical=0.15 significa que una desviación desfavorable
    de más del 5% dispara WARNING y de más del 15% dispara CRITICAL.
    """

    warning: Decimal = Decimal("0.05")
    critical: Decimal = Decimal("0.15")

    def __post_init__(self) -> None:
        if not (Decimal("0") <= self.warning <= self.critical):
            raise ValueError("Se requiere 0 <= warning <= critical")


@dataclass(frozen=True)
class SemaforoBand:
    """Banda del semáforo de ejecución (matriz: ±10%).

    Se evalúa sobre la desviación de EJECUCIÓN (Real vs Presupuesto), no sobre
    la favorabilidad: ROJO = excedido (> +over), AMARILLO = sub-ejecución
    (< under), VERDE = en rango.
    """

    over_threshold: Decimal = Decimal("0.10")
    under_threshold: Decimal = Decimal("-0.10")


@dataclass(frozen=True)
class VarianceResult:
    """Resultado inmutable del análisis de una línea presupuestaria."""

    account_type: AccountType
    budget: Decimal
    actual: Decimal
    absolute_variance: Decimal      # Real - Presupuesto (con signo contable)
    relative_variance: Decimal      # (Real - Presupuesto) / |Presupuesto|
    sign: VarianceSign              # favorable / desfavorable / en objetivo
    severity: AlertSeverity
    semaforo: Semaforo              # semáforo de ejecución (matriz ±10%)
    # Magnitud desfavorable normalizada (>=0). Es la métrica sobre la que se
    # ordenan y priorizan las alertas.
    unfavorable_magnitude: Decimal = field(default=Decimal("0"))


class VarianceEngine:
    """Calcula desviaciones línea a línea y agrega resultados."""

    def __init__(
        self,
        thresholds: VarianceThresholds | None = None,
        semaforo_band: SemaforoBand | None = None,
    ) -> None:
        self.thresholds = thresholds or VarianceThresholds()
        self.semaforo_band = semaforo_band or SemaforoBand()

    def analyze(
        self,
        *,
        account_type: AccountType,
        budget: Decimal,
        actual: Decimal,
    ) -> VarianceResult:
        budget = Decimal(budget)
        actual = Decimal(actual)

        absolute = (actual - budget).quantize(CENTS, rounding=ROUND_HALF_UP)

        # Desviación relativa: si no hay presupuesto (base 0) no se puede dividir.
        # Si además hubo ejecución real, es una desviación "infinita" -> crítica.
        if budget == 0:
            relative = Decimal("0") if actual == 0 else Decimal("1")
        else:
            relative = (absolute / abs(budget)).quantize(PCT, rounding=ROUND_HALF_UP)

        sign = self._classify_sign(account_type, absolute)
        unfav = self._unfavorable_magnitude(account_type, relative)
        severity = self._classify_severity(unfav)
        semaforo = self._classify_semaforo(budget=budget, actual=actual, relative=relative)

        return VarianceResult(
            account_type=account_type,
            budget=budget.quantize(CENTS),
            actual=actual.quantize(CENTS),
            absolute_variance=absolute,
            relative_variance=relative,
            sign=sign,
            severity=severity,
            semaforo=semaforo,
            unfavorable_magnitude=unfav,
        )

    @staticmethod
    def _classify_sign(account_type: AccountType, absolute: Decimal) -> VarianceSign:
        if absolute == 0:
            return VarianceSign.ON_TARGET
        overspent_or_overearned = absolute > 0
        if account_type == AccountType.INFLOW:
            # Ingresar más de lo previsto es bueno.
            return VarianceSign.FAVORABLE if overspent_or_overearned else VarianceSign.UNFAVORABLE
        # OUTFLOW: gastar más de lo previsto es malo.
        return VarianceSign.UNFAVORABLE if overspent_or_overearned else VarianceSign.FAVORABLE

    @staticmethod
    def _unfavorable_magnitude(account_type: AccountType, relative: Decimal) -> Decimal:
        """Devuelve la magnitud de la parte DESFAVORABLE (>=0).

        Para egresos, una desviación relativa positiva es desfavorable.
        Para ingresos, una desviación relativa negativa es desfavorable.
        """
        if account_type == AccountType.OUTFLOW:
            return max(relative, Decimal("0"))
        return max(-relative, Decimal("0"))

    def _classify_severity(self, unfavorable_magnitude: Decimal) -> AlertSeverity:
        if unfavorable_magnitude >= self.thresholds.critical:
            return AlertSeverity.CRITICAL
        if unfavorable_magnitude >= self.thresholds.warning:
            return AlertSeverity.WARNING
        return AlertSeverity.INFO

    def _classify_semaforo(self, *, budget: Decimal, actual: Decimal, relative: Decimal) -> Semaforo:
        """Semáforo de EJECUCIÓN según la matriz (banda ±10% parametrizable).

        Sin ejecución real todavía -> NO_DATA ('⬜ Sin datos' en la matriz).
        Excedido (> +over) -> RED. Sub-ejecución (< under) -> YELLOW. Resto -> GREEN.
        """
        if actual == 0 and budget != 0:
            return Semaforo.NO_DATA
        if relative > self.semaforo_band.over_threshold:
            return Semaforo.RED
        if relative < self.semaforo_band.under_threshold:
            return Semaforo.YELLOW
        return Semaforo.GREEN
