"""Ingiere la matriz de presupuesto en Excel desde la línea de comandos.

Uso:
    PYTHONPATH=src python scripts/ingest_matrix.py ruta/al/archivo.xlsx
"""
from __future__ import annotations

import sys

from app.core.database import SessionLocal, init_db
from app.ingest.excel_loader import ExcelBudgetLoader
from app.ingest.import_service import BudgetImportService


def run(path: str) -> None:
    init_db()
    matrix = ExcelBudgetLoader().parse(path)
    db = SessionLocal()
    try:
        result = BudgetImportService(db).import_matrix(matrix)
        print("Importación completada:")
        print(f"  Centro de costo : {result.cost_center_code}")
        print(f"  Ítems           : {result.items_imported}")
        print(f"  Líneas (upsert) : {result.budget_lines_upserted}")
        print(f"  Periodos        : {result.periods}")
        print(f"  Total anual     : {int(float(result.total_annual)):,} CLP")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python scripts/ingest_matrix.py <archivo.xlsx>")
        sys.exit(1)
    run(sys.argv[1])
