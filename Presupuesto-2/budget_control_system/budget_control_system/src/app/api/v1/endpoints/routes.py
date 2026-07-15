"""Endpoints REST del sistema de control presupuestario."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.parameters import get_parameters
from app.domain.models import ActualEntry, BudgetLine, CostCenter, DeviationAlert
from app.ingest.excel_loader import ExcelBudgetLoader
from app.ingest.import_service import BudgetImportService
from app.schemas.dtos import (
    ActualEntryCreate,
    ActualEntryOut,
    BudgetLineCreate,
    BudgetLineOut,
    CashFlowProjectionOut,
    ControlRunSummary,
    CostCenterCreate,
    CostCenterOut,
    DeviationAlertOut,
    ImportResultOut,
    ParametersOut,
    ProjectedPeriodOut,
)
from app.services.cashflow_engine import CashFlowEngine, PeriodFlow
from app.services.control_service import BudgetControlService

router = APIRouter()


# ------------------------------ Centros de costo ---------------------------- #
@router.post("/cost-centers", response_model=CostCenterOut, status_code=201, tags=["Centros de costo"])
def create_cost_center(payload: CostCenterCreate, db: Session = Depends(get_db)):
    cc = CostCenter(**payload.model_dump())
    db.add(cc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "El código de centro ya existe")
    db.refresh(cc)
    return cc


@router.get("/cost-centers", response_model=list[CostCenterOut], tags=["Centros de costo"])
def list_cost_centers(db: Session = Depends(get_db)):
    return list(db.scalars(select(CostCenter)).all())


# --------------------------- Líneas presupuestarias ------------------------- #
@router.post("/budget-lines", response_model=BudgetLineOut, status_code=201, tags=["Presupuesto"])
def create_budget_line(payload: BudgetLineCreate, db: Session = Depends(get_db)):
    if not db.get(CostCenter, payload.cost_center_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Centro de costo inexistente")
    line = BudgetLine(**payload.model_dump())
    db.add(line)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe línea para ese centro/cuenta/periodo")
    db.refresh(line)
    return line


@router.get("/budget-lines", response_model=list[BudgetLineOut], tags=["Presupuesto"])
def list_budget_lines(
    period: str | None = Query(default=None, examples=["2026-01"]),
    db: Session = Depends(get_db),
):
    stmt = select(BudgetLine)
    if period:
        stmt = stmt.where(BudgetLine.period == period)
    return list(db.scalars(stmt).all())


# ------------------------------ Movimientos reales -------------------------- #
@router.post("/actuals", response_model=ActualEntryOut, status_code=201, tags=["Ejecución real"])
def create_actual(payload: ActualEntryCreate, db: Session = Depends(get_db)):
    if not db.get(BudgetLine, payload.budget_line_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Línea presupuestaria inexistente")
    data = payload.model_dump()
    data["entry_date"] = data.get("entry_date") or date.today()
    entry = ActualEntry(**data)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


# -------------------------- Control presupuestario -------------------------- #
@router.post("/control/run", response_model=ControlRunSummary, tags=["Control"])
def run_control(
    period: str | None = Query(default=None, examples=["2026-01"]),
    db: Session = Depends(get_db),
):
    """Ejecuta el control de desviaciones (bajo demanda). El worker lo llama en batch."""
    return BudgetControlService(db).run_control(period=period)


@router.get("/alerts", response_model=list[DeviationAlertOut], tags=["Control"])
def list_alerts(
    severity: str | None = Query(default=None, examples=["critical"]),
    db: Session = Depends(get_db),
):
    stmt = select(DeviationAlert).order_by(DeviationAlert.computed_at.desc())
    if severity:
        stmt = stmt.where(DeviationAlert.severity == severity)
    return list(db.scalars(stmt).all())


# ------------------------------ Flujo de caja ------------------------------- #
@router.get("/cashflow/projection", response_model=CashFlowProjectionOut, tags=["Tesorería"])
def cashflow_projection(
    opening_balance: Decimal = Query(..., description="Saldo inicial de caja"),
    periods: int = Query(default=6, ge=1, le=36),
    db: Session = Depends(get_db),
):
    """Proyecta la tesorería agregando presupuesto de inflows/outflows por periodo.

    Toma las líneas presupuestarias, las agrupa por periodo separando entradas y
    salidas, y encadena los saldos para obtener burn rate, runway y punto de ruptura.
    """
    lines = list(db.scalars(select(BudgetLine).order_by(BudgetLine.period)).all())

    buckets: dict[str, dict[str, Decimal]] = {}
    for ln in lines:
        b = buckets.setdefault(ln.period, {"in": Decimal("0"), "out": Decimal("0")})
        key = "in" if ln.account_type.value == "inflow" else "out"
        b[key] += ln.budget_amount

    ordered = sorted(buckets.items())[:periods]
    flows = [PeriodFlow(label=p, inflows=v["in"], outflows=v["out"]) for p, v in ordered]

    proj = CashFlowEngine().project(opening_balance=opening_balance, flows=flows)
    return CashFlowProjectionOut(
        opening_balance=proj.opening_balance,
        burn_rate=proj.burn_rate,
        runway_periods=proj.runway_periods,
        breakpoint_label=proj.breakpoint_label,
        periods=[ProjectedPeriodOut(**vars(p)) for p in proj.periods],
    )


# ------------------------------ Parametrización ----------------------------- #
@router.get("/parameters", response_model=ParametersOut, tags=["Parametrización"])
def get_active_parameters():
    """Devuelve los parámetros activos (tipos de cambio, banda de semáforo, cuentas...)."""
    p = get_parameters()
    return ParametersOut(
        entity=p.organization.entity,
        fiscal_year=p.organization.fiscal_year,
        base_currency=p.organization.base_currency,
        exchange_rates=p.exchange_rates,
        semaforo_over=p.semaforo.over_threshold,
        semaforo_under=p.semaforo.under_threshold,
        warning_threshold=p.severity_thresholds.warning,
        critical_threshold=p.severity_thresholds.critical,
        currencies=p.currencies,
        recurrence_types=p.recurrence_types,
        accounts=[a.model_dump() for a in p.accounts],
        period_labels=p.period_labels,
    )


# ------------------------------ Ingesta de matriz --------------------------- #
@router.post("/ingest/excel", response_model=ImportResultOut, tags=["Parametrización"])
async def ingest_excel(
    file: UploadFile = File(..., description="Matriz de presupuesto (.xlsx)"),
    db: Session = Depends(get_db),
):
    """Importa la matriz de presupuesto en formato Excel y la carga en el sistema.

    Explota cada ítem en líneas presupuestarias mensuales según los parámetros
    activos (12 periodos del año fiscal). Idempotente: reimportar actualiza importes.
    """
    if not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Se espera un archivo .xlsx/.xlsm")
    tmp = f"/tmp/{file.filename}"
    with open(tmp, "wb") as fh:
        fh.write(await file.read())
    try:
        matrix = ExcelBudgetLoader().parse(tmp)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    result = BudgetImportService(db).import_matrix(matrix)
    return ImportResultOut(**vars(result))
