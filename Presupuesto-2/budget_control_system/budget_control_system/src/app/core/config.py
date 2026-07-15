"""Configuración de la aplicación.

Todo se lee de variables de entorno (12-factor app). Con Docker, docker-compose
inyecta estos valores; en local se leen de un archivo .env.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Sistema de Control Presupuestario y Desviaciones"
    environment: str = Field(default="development")
    api_v1_prefix: str = "/api/v1"

    # Base de datos. En Docker apunta al servicio 'db' (PostgreSQL).
    # En local, si no se define, cae a SQLite para poder arrancar sin dependencias.
    database_url: str = Field(default="sqlite:///./budget_control.db")

    # Los umbrales de tolerancia, tipos de cambio, semáforo y cuentas viven en
    # config/budget_parameters.yaml (ver app.core.parameters), no aquí, para tener
    # una única fuente de verdad de los parámetros del negocio.

    # Programación del control automático (cron-like) para el worker.
    control_cron_hour: int = 6   # cada día a las 06:00
    control_cron_minute: int = 0


@lru_cache
def get_settings() -> Settings:
    """Singleton cacheado para no releer el entorno en cada petición."""
    return Settings()
