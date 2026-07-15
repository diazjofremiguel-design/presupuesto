"""Persiste una ParsedMatrix en la base de datos.

Crea (o reutiliza) el centro de costo de la organización parametrizada y explota
cada ítem en N líneas presupuestarias mensuales. Idempotente por (centro, cuenta,
periodo, ítem) mediante upsert manual: reejecutar la importación actualiza importes
en vez de duplicar.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.parameters import BudgetParameters, get_parameters
from app.domain.models import BudgetLine, CostCenter
from app.ingest.excel_loader import ParsedItem, ParsedMatrix


@dataclass
class ImportResult:
    cost_center_code: str
    items_imported: int
    budget_lines_upserted: int
    periods: int
    total_annual: str


class BudgetImportService:
    def __init__(self, db: Session, params: BudgetParameters | None = None) -> None:
        self.db = db
        self.params = params or get_parameters()

    def import_matrix(self, matrix: ParsedMatrix) -> ImportResult:
        cc = self._get_or_create_cost_center()
        upserted = 0
        for item in matrix.items:
            upserted += self._upsert_item(cc.id, item)
        self.db.commit()
        return ImportResult(
            cost_center_code=cc.code,
            items_imported=len(matrix.items),
            budget_lines_upserted=upserted,
            periods=len(self.params.period_labels),
            total_annual=str(matrix.total_annual),
        )

    # ------------------------------------------------------------------ #
    def _get_or_create_cost_center(self) -> CostCenter:
        code = "OPS-TI"
        cc = self.db.scalar(select(CostCenter).where(CostCenter.code == code))
        if cc is None:
            cc = CostCenter(code=code, name=self.params.organization.entity)
            self.db.add(cc)
            self.db.flush()
        return cc

    def _resolve_account_code(self, account_name: str) -> str:
        acc = self.params.account_by_name(account_name)
        return acc.code if acc else "OPEX-OTRO"

    def _account_type(self, account_name: str):
        acc = self.params.account_by_name(account_name)
        # La matriz es de costos; si la cuenta no está parametrizada, se asume egreso.
        from app.domain.enums import AccountType

        return acc.type if acc else AccountType.OUTFLOW

    def _upsert_item(self, cost_center_id: int, item: ParsedItem) -> int:
        account_code = self._resolve_account_code(item.account_name)
        account_type = self._account_type(item.account_name)
        count = 0
        for period, amount in zip(self.params.period_labels, item.monthly_budget):
            existing = self.db.scalar(
                select(BudgetLine).where(
                    BudgetLine.cost_center_id == cost_center_id,
                    BudgetLine.account_code == account_code,
                    BudgetLine.period == period,
                    BudgetLine.item_name == item.item_name,
                )
            )
            if existing:
                existing.budget_amount = amount
                existing.approval_pct = item.approval_pct
                existing.reference_amount = item.reference_amount
                existing.currency = item.currency
                existing.recurrence = item.recurrence
            else:
                self.db.add(
                    BudgetLine(
                        cost_center_id=cost_center_id,
                        account_code=account_code,
                        account_name=item.account_name,
                        account_type=account_type,
                        period=period,
                        budget_amount=amount,
                        item_name=item.item_name,
                        currency=item.currency,
                        reference_amount=item.reference_amount,
                        approval_pct=item.approval_pct,
                        recurrence=item.recurrence,
                    )
                )
            count += 1
        return count
