"""Automatización del control (el corazón del "Sistema *Automatizado*").

Un scheduler en proceso (APScheduler) dispara el control presupuestario de forma
periódica sin intervención manual. En producción con alto volumen esto se movería
a un worker dedicado (Celery/RQ) o a un cron externo llamando al endpoint, pero
el patrón lógico es el mismo.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.control_service import BudgetControlService

logger = logging.getLogger("budget.scheduler")


def scheduled_control_job() -> None:
    """Job que corre el control sobre TODOS los periodos con datos."""
    settings = get_settings()
    db = SessionLocal()
    try:
        summary = BudgetControlService(db).run_control(period=None)
        logger.info(
            "Control automático OK | líneas=%s alertas=%s críticas=%s",
            summary.lines_evaluated,
            summary.alerts_generated,
            summary.critical,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Fallo en el control automático")
    finally:
        db.close()


def build_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        scheduled_control_job,
        trigger=CronTrigger(hour=settings.control_cron_hour, minute=settings.control_cron_minute),
        id="daily_budget_control",
        replace_existing=True,
    )
    return scheduler
