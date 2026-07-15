"""Punto de entrada de la aplicación FastAPI."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import init_db
from app.workers.scheduler import build_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: crear esquema (dev) y arrancar el control automático.
    init_db()
    scheduler = build_scheduler()
    scheduler.start()
    app.state.scheduler = scheduler
    logging.getLogger("budget").info("Aplicación iniciada; scheduler activo.")
    yield
    # Shutdown ordenado del scheduler.
    scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Sistema Automatizado de Control Presupuestario y Desviaciones de Flujo de Caja. "
        "Gestiona presupuesto por centro de costo, ingesta de ejecución real, cálculo "
        "de desviaciones con clasificación de severidad y proyección de tesorería."
    ),
    lifespan=lifespan,
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["Infra"])
def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}
