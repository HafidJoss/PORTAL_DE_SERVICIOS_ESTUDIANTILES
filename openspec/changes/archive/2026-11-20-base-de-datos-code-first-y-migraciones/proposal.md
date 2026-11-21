# Proposal

## Why

Tras completar las Fases 1 a 4, el portal cuenta con 9 módulos activos en FastAPI y 59 rutas conectadas al frontend, pero toda la persistencia sigue viviendo en memoria RAM (`*_stub.py` y estado en `router.py`). Para iniciar la Fase 5 (backend productivo sobre PostgreSQL 16+, `ADR-001`) sin deuda técnica ni desalineación entre ramas Git, necesitamos fijar primero el modelo relacional oficial del MVP, el estándar de nomenclatura de base de datos en `camelCase` estricto (`ADR-010`) y el flujo **Code-First** de migraciones reproducibles con SQLAlchemy 2.0 y Alembic.

## What Changes

- Se registra **`ADR-010`** (nomenclatura física `camelCase` en PostgreSQL) en `docs/01-analisis-de-sistema/07-Decisiones-arquitectonicas.md` y se alinea `ADR-004` (`versionSesion`) y `openspec/config.yaml`.
- Se formaliza el estándar de base de datos en `camelCase` físico estricto en PostgreSQL 16+ (`docs/06-estandares/base-de-datos.md`) y se actualiza `docs/06-estandares/nomenclatura.md` a versión `3.0` para evitar contradicciones (incluida la excepción PEP 8 de atributos en `models.py`).
- Se documenta el modelo relacional oficial del MVP (`docs/03-diseno-de-software/04-modelo-de-datos.md`) con **32 tablas** distribuidas por módulo propietario (`ADR-008`), claves primarias `UUID`, enums con valores `camelCase` ASCII, diagramas ER en Mermaid, índices estratégicos sin caché en servidor (`ADR-006`) y control de concurrencia optimista (`version`).
- Se incorpora la infraestructura **Code-First** en el backend: `backend/app/core/config.py`, `backend/app/core/database.py` (con `MetaData(naming_convention=...)` en `camelCase` y patrón Unit of Work), `backend/app/core/modelos_registro.py`, configuración de Alembic (`backend/alembic.ini`, `backend/migrations/env.py`, `script.py.mako`), entorno local `docker-compose.yml` (`postgres:16-alpine` con los roles `portalMigrador` y `portalApp`) + `.env.example` y script operativo por rama `backend/scripts/bd.ps1`.
- Se crean los archivos `models.py` con las 32 tablas en los 9 módulos MVP (`identidad`, `personas`, `institucion`, `matriculas`, `evaluacion`, `asistencia`, `reportes`, `seguimiento`, `auditoria`), incluida la tabla `solicitudOperativa` en `institucion`.
- Se genera la migración inicial de Alembic (`backend/migrations/versions/20261120_0001_esquema_inicial_mvp.py`) con la extensión `pgcrypto` (`RC04`), permisos append-only sobre `eventoAuditoria` para el rol `portalApp` (`ADR-005`) y soporte completo de `upgrade` y `downgrade` para cambiar de rama limpiamente, acompañada de pruebas TDD unitarias (validación automática del estándar `camelCase` sin BD) y de integración contra PostgreSQL 16 en testcontainers (`upgrade` → `check` → `downgrade` → `upgrade`).

## Capabilities

### New Capabilities
- `base-de-datos`: Estándar de nomenclatura física `camelCase` en PostgreSQL 16+, modelo relacional Code-First de los 9 módulos MVP (`ADR-008`), auditoría append-only (`ADR-005`), índices de lectura sin Redis (`ADR-006`) y ciclo de vida de migraciones Alembic reproducibles entre ramas Git. Es una capacidad transversal de `core` (excepción documentada en `openspec/config.yaml`, como `plataforma-web`).

### Modified Capabilities
<!-- Ninguna spec funcional existente cambia de comportamiento observable; los 59 endpoints actuales conservan su contrato y pruebas en verde durante la transición. -->

## Impact

- **Trazabilidad:** habilita la persistencia real para `RF01`, `RF03–RF08`, `RF14–RF16`, `RF18–RF31`; atiende `AC01` (índices por estudiante y trimestre), `AC02` (Cloud SQL PostgreSQL 16+), `RC04` (PostgreSQL ACID con `pgcrypto`), `DA02` (UUIDs no enumerables bajo Ley N.º 29733), `DA03` (bitácora append-only), `DA04` (fronteras estrictas por módulo) y `ADR-001` a `ADR-010`.
- **Módulo propietario:** infraestructura transversal en `backend/app/core/` + `models.py` de los 9 módulos activos del MVP.
- **Fuera de alcance (`RC08`):** no se migran aún los `router.py`/`service.py`/`repository.py` de los stubs actuales (eso se hará módulo por módulo en cambios posteriores de Fase 5); no se cifran todavía columnas concretas con `pgcrypto`; no se incluyen tablas de módulos diferidos (`admision`, `documentos`), ni adjuntos de archivos, ni pagos, ni integración API con SIAGIE.
- **Dependencias nuevas en `backend/pyproject.toml`:** `sqlalchemy>=2.0.36`, `alembic>=1.14.0`, `psycopg[binary]>=3.2.0`, `pydantic-settings>=2.6.0`; en `dev`: `testcontainers[postgres]>=4.8.0` e `import-linter>=2.1`.
- **Compatibilidad:** no introduce cambios rompientes sobre `backend/openapi.json` ni sobre el frontend (`80` pruebas backend + `145` pruebas frontend siguen pasando).
