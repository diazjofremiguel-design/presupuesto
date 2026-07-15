"""Tests del núcleo financiero. Ejecutar: `pytest -q` desde /src."""
from decimal import Decimal

from app.domain.enums import AccountType, AlertSeverity, Semaforo, VarianceSign
from app.services.variance_engine import (
    SemaforoBand,
    VarianceEngine,
    VarianceThresholds,
)
from app.services.cashflow_engine import CashFlowEngine, PeriodFlow


# --------------------------- Motor de desviaciones --------------------------- #

def test_egreso_sobregasto_es_desfavorable_y_critico():
    eng = VarianceEngine(VarianceThresholds(warning=Decimal("0.05"), critical=Decimal("0.15")))
    r = eng.analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("1200"))
    assert r.absolute_variance == Decimal("200.00")
    assert r.relative_variance == Decimal("0.2000")
    assert r.sign is VarianceSign.UNFAVORABLE
    assert r.severity is AlertSeverity.CRITICAL


def test_egreso_ahorro_es_favorable():
    eng = VarianceEngine()
    r = eng.analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("900"))
    assert r.sign is VarianceSign.FAVORABLE
    assert r.severity is AlertSeverity.INFO


def test_ingreso_por_debajo_es_desfavorable():
    eng = VarianceEngine()
    r = eng.analyze(account_type=AccountType.INFLOW, budget=Decimal("5000"), actual=Decimal("4000"))
    assert r.sign is VarianceSign.UNFAVORABLE
    assert r.relative_variance == Decimal("-0.2000")
    assert r.unfavorable_magnitude == Decimal("0.2000")
    assert r.severity is AlertSeverity.CRITICAL


def test_ingreso_por_encima_es_favorable():
    eng = VarianceEngine()
    r = eng.analyze(account_type=AccountType.INFLOW, budget=Decimal("5000"), actual=Decimal("6000"))
    assert r.sign is VarianceSign.FAVORABLE
    assert r.severity is AlertSeverity.INFO


def test_presupuesto_cero_con_ejecucion_es_critico():
    eng = VarianceEngine()
    r = eng.analyze(account_type=AccountType.OUTFLOW, budget=Decimal("0"), actual=Decimal("500"))
    assert r.relative_variance == Decimal("1")
    assert r.severity is AlertSeverity.CRITICAL


def test_en_objetivo():
    eng = VarianceEngine()
    r = eng.analyze(account_type=AccountType.OUTFLOW, budget=Decimal("100"), actual=Decimal("100"))
    assert r.sign is VarianceSign.ON_TARGET
    assert r.severity is AlertSeverity.INFO


# --------------------------- Motor de flujo de caja -------------------------- #

def test_proyeccion_encadena_saldos():
    eng = CashFlowEngine()
    flows = [
        PeriodFlow("2026-01", Decimal("10000"), Decimal("8000")),
        PeriodFlow("2026-02", Decimal("9000"), Decimal("12000")),
        PeriodFlow("2026-03", Decimal("9000"), Decimal("11000")),
    ]
    proj = eng.project(opening_balance=Decimal("5000"), flows=flows)
    assert proj.periods[0].ending_balance == Decimal("7000.00")   # 5000 +2000
    assert proj.periods[1].ending_balance == Decimal("4000.00")   # 7000 -3000
    assert proj.periods[2].ending_balance == Decimal("2000.00")   # 4000 -2000
    # Burn medio de los periodos que queman: (3000 + 2000)/2 = 2500
    assert proj.burn_rate == Decimal("2500.00")
    assert proj.runway_periods == Decimal("0.8")                  # 2000/2500


def test_breakpoint_detecta_caja_negativa():
    eng = CashFlowEngine()
    flows = [
        PeriodFlow("2026-01", Decimal("1000"), Decimal("3000")),
        PeriodFlow("2026-02", Decimal("1000"), Decimal("3000")),
    ]
    proj = eng.project(opening_balance=Decimal("2500"), flows=flows)
    assert proj.breakpoint_label == "2026-02"
    assert proj.periods[1].ending_balance < 0


def test_sin_burn_no_hay_runway():
    eng = CashFlowEngine()
    flows = [PeriodFlow("2026-01", Decimal("5000"), Decimal("3000"))]
    proj = eng.project(opening_balance=Decimal("1000"), flows=flows)
    assert proj.runway_periods is None
    assert proj.burn_rate == Decimal("0.00")


# --------------------------- Semáforo (matriz ±10%) ------------------------- #
def _band_engine():
    return VarianceEngine(
        thresholds=VarianceThresholds(warning=Decimal("0.10"), critical=Decimal("0.20")),
        semaforo_band=SemaforoBand(over_threshold=Decimal("0.10"), under_threshold=Decimal("-0.10")),
    )


def test_semaforo_rojo_por_exceso():
    r = _band_engine().analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("1250"))
    assert r.semaforo is Semaforo.RED       # +25% > +10%


def test_semaforo_verde_en_rango():
    r = _band_engine().analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("1020"))
    assert r.semaforo is Semaforo.GREEN     # +2% dentro de ±10%


def test_semaforo_amarillo_subejecucion():
    r = _band_engine().analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("800"))
    assert r.semaforo is Semaforo.YELLOW    # -20% < -10%


def test_semaforo_sin_datos():
    r = _band_engine().analyze(account_type=AccountType.OUTFLOW, budget=Decimal("1000"), actual=Decimal("0"))
    assert r.semaforo is Semaforo.NO_DATA   # sin ejecución real
