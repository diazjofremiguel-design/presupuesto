"""Parámetros del control presupuestario (capa de parametrización).

Carga `config/budget_parameters.yaml` en un modelo tipado y validado. Es la
única fuente de verdad para: tipos de cambio, banda del semáforo, categorías,
monedas, tratamiento del % aprobado y etiquetas de periodo.

Prioridad de resolución:
  1. Ruta explícita pasada a `load_parameters(path)`.
  2. Variable de entorno BUDGET_PARAMETERS_FILE.
  3. Valor por defecto: <raíz>/config/budget_parameters.yaml.
"""
from __future__ import annotations

import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

from app.domain.enums import AccountType


class Organization(BaseModel):
    entity: str
    responsible: str = ""
    fiscal_year: int
    base_currency: str = "CLP"


class SemaforoBand(BaseModel):
    over_threshold: Decimal = Decimal("0.10")
    under_threshold: Decimal = Decimal("-0.10")

    @field_validator("under_threshold")
    @classmethod
    def _coherent(cls, v: Decimal, info):
        over = info.data.get("over_threshold", Decimal("0.10"))
        if v >= 0 or over <= 0:
            raise ValueError("under_threshold debe ser <0 y over_threshold >0")
        return v


class SeverityThresholds(BaseModel):
    warning: Decimal = Decimal("0.10")
    critical: Decimal = Decimal("0.20")


class AccountDef(BaseModel):
    code: str
    name: str
    type: AccountType


class ApprovalPolicy(BaseModel):
    excluded_when_zero: bool = True
    allow_expansion_over_100: bool = True


class BudgetParameters(BaseModel):
    organization: Organization
    exchange_rates: dict[str, Decimal]
    semaforo: SemaforoBand = Field(default_factory=SemaforoBand)
    severity_thresholds: SeverityThresholds = Field(default_factory=SeverityThresholds)
    accounts: list[AccountDef]
    currencies: list[str]
    recurrence_types: list[str]
    approval: ApprovalPolicy = Field(default_factory=ApprovalPolicy)
    period_labels: list[str]

    # --- Accesos de conveniencia --------------------------------------- #
    def rate(self, currency: str) -> Decimal:
        try:
            return self.exchange_rates[currency.upper()]
        except KeyError as exc:  # pragma: no cover - defensivo
            raise ValueError(f"Moneda sin tipo de cambio configurado: {currency}") from exc

    def account_by_name(self, name: str) -> AccountDef | None:
        return next((a for a in self.accounts if a.name.strip().lower() == name.strip().lower()), None)


def _default_path() -> Path:
    env = os.getenv("BUDGET_PARAMETERS_FILE")
    if env:
        return Path(env)
    # <raíz del proyecto>/config/budget_parameters.yaml
    return Path(__file__).resolve().parents[3] / "config" / "budget_parameters.yaml"


def load_parameters(path: str | Path | None = None) -> BudgetParameters:
    resolved = Path(path) if path else _default_path()
    with open(resolved, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return BudgetParameters.model_validate(raw)


@lru_cache
def get_parameters() -> BudgetParameters:
    """Singleton cacheado de los parámetros activos."""
    return load_parameters()
