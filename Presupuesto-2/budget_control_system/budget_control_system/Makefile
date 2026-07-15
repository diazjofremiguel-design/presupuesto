.PHONY: up down test seed run logs

up:            ## Levantar el stack completo en Docker
	docker compose up --build

down:          ## Parar y limpiar contenedores
	docker compose down

test:          ## Ejecutar la batería de tests
	PYTHONPATH=src pytest -q

seed:          ## Cargar datos de demostración (SQLite local)
	PYTHONPATH=src python scripts/seed_demo.py

run:           ## Arrancar la API en local con recarga (SQLite)
	uvicorn app.main:app --reload --app-dir src

logs:          ## Ver logs de la API en Docker
	docker compose logs -f api
