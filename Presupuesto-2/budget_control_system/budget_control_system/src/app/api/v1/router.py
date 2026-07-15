"""Agrega los routers de la versión 1 de la API."""
from fastapi import APIRouter

from app.api.v1.endpoints import routes

api_router = APIRouter()
api_router.include_router(routes.router)
