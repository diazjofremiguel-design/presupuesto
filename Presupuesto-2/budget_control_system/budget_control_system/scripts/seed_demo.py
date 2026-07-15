"""Carga datos de demostración para probar el sistema de extremo a extremo.

Uso:  PYTHONPATH=src python scripts/seed_demo.py
"""
from __future__ import annotations

from decimal import Decimal

from app.core.database import SessionLocal, init_db
from app.domain.enums import AccountType, Periodicity
from app.domain.models import ActualEntry, BudgetLine, CostCenter


def run() -> None:
    init_db()
    db = SessionLocal()
    try:
        cc = CostCenter(code="OPS", name="Operaciones")
        db.add(cc)
        db.flush()

        # Presupuesto enero 2026
        ventas = BudgetLine(
            cost_center_id=cc.id, account_code="4000", account_name="Ventas",
            account_type=AccountType.INFLOW, periodicity=Periodicity.MONTHLY,
            period="2026-01", budget_amount=Decimal("50000"),
        )
        nomina = BudgetLine(
            cost_center_id=cc.id, account_code="6400", account_name="Nómina",
            account_type=AccountType.OUTFLOW, periodicity=Periodicity.MONTHLY,
            period="2026-01", budget_amount=Decimal("30000"),
        )
        proveedores = BudgetLine(
            cost_center_id=cc.id, account_code="6000", account_name="Proveedores",
            account_type=AccountType.OUTFLOW, periodicity=Periodicity.MONTHLY,
            period="2026-01", budget_amount=Decimal("10000"),
        )
        db.add_all([ventas, nomina, proveedores])
        db.flush()

        # Ejecución real: ventas por debajo, nómina en línea, proveedores disparados.
        db.add_all([
            ActualEntry(budget_line_id=ventas.id, amount=Decimal("42000"), description="Ventas ene"),
            ActualEntry(budget_line_id=nomina.id, amount=Decimal("30500"), description="Nómina ene"),
            ActualEntry(budget_line_id=proveedores.id, amount=Decimal("14000"), description="Compras extra"),
        ])
        db.commit()
        print("Datos de demostración cargados. Ejecuta el control en /api/v1/control/run")
    finally:
        db.close()


if __name__ == "__main__":
    run()
