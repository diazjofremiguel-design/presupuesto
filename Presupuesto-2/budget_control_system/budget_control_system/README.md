# Sistema Automatizado de Control Presupuestario y Desviaciones de Flujo de Caja

Diseño y arquitectura de referencia, con implementación funcional en Python (FastAPI + SQLAlchemy) y despliegue en Docker.

Escrito con doble perspectiva:
- **Arquitectura de software**: capas desacopladas, lógica de negocio pura y testeable, infraestructura reemplazable.
- **Finanzas (CFO)**: cálculo de desviaciones correcto por naturaleza de cuenta, severidad por umbrales, y métricas de tesorería (burn rate, runway, punto de ruptura).

---

## 1. Arquitectura lógica (capas)

El sistema sigue una **arquitectura por capas / hexagonal ligera**. La regla de oro: las dependencias apuntan hacia adentro. El núcleo financiero no sabe que existe una base de datos ni una API.

```
┌──────────────────────────────────────────────────────────────┐
│  PRESENTACIÓN            api/v1/endpoints  (FastAPI, REST)     │
│  Contratos HTTP, validación de entrada/salida (Pydantic DTOs)  │
├──────────────────────────────────────────────────────────────┤
│  APLICACIÓN              services/control_service.py           │
│  Casos de uso: orquesta el control, agrega reales, persiste    │
├──────────────────────────────────────────────────────────────┤
│  DOMINIO (núcleo puro)   services/variance_engine.py           │
│                          services/cashflow_engine.py           │
│                          domain/enums.py                       │
│  Matemática financiera. Sin dependencias externas. 100% test.  │
├──────────────────────────────────────────────────────────────┤
│  INFRAESTRUCTURA         core/database.py  domain/models.py    │
│                          workers/scheduler.py  core/config.py  │
│  Persistencia (SQLAlchemy/PostgreSQL), scheduler, settings     │
└──────────────────────────────────────────────────────────────┘
```

**Por qué así:** el motor de desviaciones (`variance_engine.py`) es lógica pura sobre `Decimal`. Eso permite testearlo sin base de datos (ver `tests/test_core.py`), reutilizarlo desde el worker programado o desde un endpoint HTTP, y sustituir PostgreSQL por otra base sin tocar una sola línea de negocio.

---

## 2. Modelo de datos

```
CostCenter 1───N BudgetLine 1───N ActualEntry
                     │
                     1───N DeviationAlert
```

- **CostCenter** — unidad organizativa con presupuesto (departamento, proyecto).
- **BudgetLine** — importe *presupuestado* de una cuenta en un periodo (`2026-01`). Clave única por centro + cuenta + periodo.
- **ActualEntry** — movimiento *real* de caja imputado a una línea (origen: ERP, banco, manual).
- **DeviationAlert** — resultado *persistido* de cada control, para auditoría y seguimiento.

---

## 3. Lógica financiera (la gorra de CFO)

**Desviación** de cada línea:
- Absoluta = `Real − Presupuesto`
- Relativa = `(Real − Presupuesto) / |Presupuesto|`

**Favorabilidad según la naturaleza de la cuenta** (esto es lo que un cálculo ingenuo suele equivocar):

| Cuenta | Real > Presupuesto | Real < Presupuesto |
|--------|--------------------|--------------------|
| Ingreso (inflow) | Favorable | Desfavorable |
| Egreso (outflow) | Desfavorable | Favorable |

**Severidad** por umbrales de tolerancia (configurables por entorno):
- `< 5%` desfavorable → `INFO`
- `≥ 5%` → `WARNING`
- `≥ 15%` → `CRITICAL`

**Tesorería** (`cashflow_engine.py`):
- Flujo neto por periodo, saldo final encadenado
- **Burn rate**: consumo neto medio de los periodos que queman caja
- **Runway**: periodos de autonomía = saldo actual / burn rate
- **Punto de ruptura**: primer periodo con saldo proyectado negativo

> Se usa `Decimal` en todo el dinero, nunca `float`. En finanzas los errores de redondeo son inaceptables y auditables.

---

## 3.bis Parametrización según la matriz de presupuesto

Todo lo que en la matriz de Excel era una convención (tipos de cambio, banda del semáforo, cuentas, monedas, % aprobado) vive ahora en **`config/budget_parameters.yaml`**, no en el código. Cambiar el negocio = editar el YAML.

Ejes parametrizados, extraídos de `Control_Ppto_TI_Operaciones_2026`:

| Parámetro | Origen en la matriz | Dónde se configura |
|-----------|---------------------|--------------------|
| Moneda base (CLP) | Cabecera "Moneda base: CLP" | `organization.base_currency` |
| Tipos de cambio USD→CLP, UF→CLP | Cabecera (941,63 y 38.500) | `exchange_rates` |
| Banda del semáforo ±10% | Hoja "Instrucciones" | `semaforo.over/under_threshold` |
| Cuentas contables | Categorías de la matriz | `accounts` |
| Monedas admitidas | Columna MON. (CLP/USD/UF) | `currencies` |
| Recurrencia | Columna RECURRENCIA | `recurrence_types` |
| % Aprobado (palanca) | Columna % APROBADO | `approval` + `CurrencyConverter` |
| Periodos del año | Meses ENE…DIC 2026 | `period_labels` |

**Conversión de moneda** (`services/currency.py`): `presupuesto = monto_ref × tipo_cambio × %aprobado`, con las reglas de la matriz (0% excluye el ítem, >100% amplía presupuesto).

**Ingesta directa del Excel** (`ingest/excel_loader.py` + `ingest/import_service.py`): lee la hoja `Presupuesto Mensual`, ignora filas de categoría y subtotales, y explota cada ítem en 12 líneas mensuales. Validado contra la matriz real: **49 ítems → 588 líneas, total 695.018.337 CLP** (coincide con el Resumen Ejecutivo). Vía API:

```bash
curl -F "file=@Control_Ppto_TI_Operaciones_2026.xlsx" \
     http://localhost:8000/api/v1/ingest/excel
```

**Semáforo de ejecución** (complementa el signo favorable/desfavorable):
🔴 Excedido (> +10%) · 🟢 En rango (±10%) · 🟡 Sub-ejecución (< −10%) · ⬜ Sin datos.

---

## 4. Automatización

El "Sistema *Automatizado*" ejecuta el control sin intervención: `workers/scheduler.py` usa **APScheduler** con un trigger cron (por defecto 06:00 UTC) que recorre todas las líneas, calcula desviaciones y genera alertas. También puede dispararse bajo demanda vía `POST /api/v1/control/run`.

---

## 5. Puesta en marcha

### Con Docker (recomendado, PostgreSQL incluido)
```bash
cp .env.example .env
docker compose up --build
# API:   http://localhost:8000
# Docs:  http://localhost:8000/docs
```

### Local (sin Docker, usa SQLite)
```bash
pip install -r requirements.txt
export PYTHONPATH=src
python scripts/seed_demo.py          # datos de ejemplo
uvicorn app.main:app --reload --app-dir src
```

### Tests
```bash
PYTHONPATH=src pytest -q
```

---

## 6. Endpoints principales

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | `/api/v1/cost-centers` | Crear centro de costo |
| POST | `/api/v1/budget-lines` | Crear línea presupuestaria |
| POST | `/api/v1/actuals` | Registrar ejecución real |
| POST | `/api/v1/control/run` | Ejecutar control de desviaciones |
| GET  | `/api/v1/alerts?severity=critical` | Consultar alertas (con semáforo) |
| GET  | `/api/v1/cashflow/projection` | Proyección de tesorería |
| GET  | `/api/v1/parameters` | Parámetros activos (FX, semáforo, cuentas) |
| POST | `/api/v1/ingest/excel` | Importar la matriz de presupuesto (.xlsx) |
| GET  | `/health` | Healthcheck |

---

## 7. Camino a producción

Este repositorio es un esqueleto funcional. Para producción, los siguientes pasos son los recomendados y quedan intencionadamente fuera del alcance del scaffold:

- **Migraciones**: sustituir `init_db()` por **Alembic** (versionado de esquema).
- **Autenticación/autorización**: OAuth2/JWT y control de acceso por centro de costo.
- **Ingesta**: conectores a ERP/bancos (idempotencia y conciliación).
- **Worker dedicado**: mover el scheduler a Celery/RQ + Redis para escalar.
- **Observabilidad**: logs estructurados, métricas (Prometheus) y trazas.
- **Rolling forecast** y análisis de tendencia sobre el histórico de alertas.
```
```
