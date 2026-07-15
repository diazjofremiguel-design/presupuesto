"""Tests de la capa de parametrización (parámetros + conversión de moneda)."""
from decimal import Decimal

from app.core.parameters import load_parameters
from app.domain.enums import AccountType
from app.services.currency import CurrencyConverter

PARAMS_PATH = "config/budget_parameters.yaml"


def test_carga_parametros_desde_yaml():
    p = load_parameters(PARAMS_PATH)
    assert p.organization.fiscal_year == 2026
    assert p.organization.base_currency == "CLP"
    assert p.rate("USD") == Decimal("941.63")
    assert p.rate("UF") == Decimal("38500.0")
    assert len(p.period_labels) == 12
    # Semáforo ±10% según la matriz
    assert p.semaforo.over_threshold == Decimal("0.10")
    assert p.semaforo.under_threshold == Decimal("-0.10")


def test_cuenta_por_nombre():
    p = load_parameters(PARAMS_PATH)
    acc = p.account_by_name("Servicios externos críticos operacional")
    assert acc is not None
    assert acc.type is AccountType.OUTFLOW


def test_conversion_a_base():
    conv = CurrencyConverter(load_parameters(PARAMS_PATH))
    assert conv.to_base(Decimal("100"), "USD") == Decimal("94163.00")
    assert conv.to_base(Decimal("1"), "UF") == Decimal("38500.00")
    assert conv.to_base(Decimal("500"), "CLP") == Decimal("500.00")


def test_presupuesto_aprobado_con_ampliacion():
    # Capacitación AWS: 2340 USD con 140% aprobado (ampliación) -> ~3.084.780 CLP
    conv = CurrencyConverter(load_parameters(PARAMS_PATH))
    val = conv.approved_budget(reference_amount=Decimal("2340"), currency="USD", approval_pct=Decimal("1.4"))
    assert val == Decimal("3084779.88")


def test_item_excluido_con_cero_aprobado():
    conv = CurrencyConverter(load_parameters(PARAMS_PATH))
    val = conv.approved_budget(reference_amount=Decimal("1668"), currency="USD", approval_pct=Decimal("0"))
    assert val == Decimal("0.00")
