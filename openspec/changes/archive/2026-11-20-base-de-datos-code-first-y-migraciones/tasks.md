# Tasks

## 1. Decisión, estándares y modelo de datos

- [x] 1.1 Registrar `ADR-010` (nomenclatura física `camelCase`) en `docs/01-analisis-de-sistema/07-Decisiones-arquitectonicas.md`, cambiar `version_sesion` → `versionSesion` en `ADR-004` y en `openspec/config.yaml`, y agregar en `config.yaml` la excepción de capacidades transversales (`base-de-datos`, `plataforma-web`) y el rango `ADR-001` a `ADR-010`.
- [x] 1.2 Crear `docs/06-estandares/base-de-datos.md` con:
  - el estándar `camelCase` en PostgreSQL 16+ (tablas en singular, columnas, PK `id` UUID, FK `<entidad>Id`, `pk/fk/uq/ck/ix`, `enum*` con valores `camelCase`, límite de 63 caracteres);
  - la regla de comillas dobles;
  - los roles `portalMigrador`/`portalApp` y los permisos append-only (`ADR-005`);
  - la guía de migraciones Code-First por rama con `bd.ps1`.
- [x] 1.3 Actualizar `docs/06-estandares/nomenclatura.md` a versión `3.0`: PostgreSQL en `camelCase`, excepción PEP 8 de atributos en `models.py` y enlaces a `base-de-datos.md` y `ADR-010`.
- [x] 1.4 Crear `docs/03-diseno-de-software/04-modelo-de-datos.md` con:
  - dos diagramas ER en Mermaid;
  - el diccionario de las 32 tablas agrupadas por módulo propietario (`ADR-008`);
  - el mapeo de enums;
  - los índices estratégicos (`ADR-006`) y la concurrencia optimista (`version`);
  - la trazabilidad `RF01–RF31` / `RC08`.

  Enlazarlo desde `arquitectura-inicial.md` y `04-modelo-c4/03-nivel3-componentes.md`.

## 2. Infraestructura Code-First (SQLAlchemy 2.0 + Alembic + PostgreSQL local)

- [x] 2.1 Actualizar `backend/pyproject.toml`:
  - dependencias: `sqlalchemy>=2.0.36`, `alembic>=1.14.0`, `psycopg[binary]>=3.2.0`, `pydantic-settings>=2.6.0`;
  - dev: `testcontainers[postgres]>=4.8.0`, `import-linter>=2.1`;
  - contrato `independence` de import-linter entre los `models.py`.

  Instalar y verificar en el entorno de `backend/`.
- [x] 2.2 Crear `docker-compose.yml` (`postgres:16-alpine`) con un script de inicialización de los roles `portalMigrador` y `portalApp`, y `.env.example` con `DATABASE_URL`, `DATABASE_URL_APP` y los parámetros de pool (`ADR-007`).
- [x] 2.3 **[TDD Rojo]** Crear `backend/tests/core/test_unitario_nomenclatura_bd.py`: el validador debe reportar tabla en plural, `snake_case`, no ASCII, PK entera y nombre de más de 63 caracteres, y aceptar una metadata válida. Verificar que falle.
- [x] 2.4 **[TDD Verde]** Implementar `backend/app/core/nomenclatura_bd.py` (validador puro), `backend/app/core/config.py` y `backend/app/core/database.py`:
  - `Base(DeclarativeBase)` con la `naming_convention` en `camelCase`;
  - los mixins `ConId` y `ConMarcasTiempo`;
  - `crear_motor()` y `obtener_sesion_bd()` (Unit of Work).

  Agregar además `backend/app/core/tipos_bd.py` con los enums compartidos.
- [x] 2.5 Configurar Alembic en `backend/alembic.ini`, `backend/migrations/env.py` y `backend/migrations/script.py.mako`, leyendo `DATABASE_URL` desde `app.core.config`, con `compare_type=True` y `compare_server_default=True`. Crear `backend/scripts/bd.ps1` (`estado`, `actualizar`, `retroceder`, `crear`, `verificar`, `unificar`).
- [x] 2.6 Ejecutar `pytest` y `lint-imports` (cierre del grupo).

## 3. Modelos SQLAlchemy 2.0 de los 9 módulos MVP (TDD: Rojo → Verde → Refactor)

- [x] 3.1 **[TDD Rojo]** Crear `backend/tests/core/test_unitario_nomenclatura_modelos.py` (con cabecera `Spec:`). Sobre `Base.metadata` debe validar:
  - el conteo de tablas por módulo (32 en total);
  - el estándar `camelCase` y las PK `id` UUID;
  - la ausencia de imports cruzados entre `models.py`;
  - la columna `version` solo en `trimestre`/`resultadoActividad`/`nivelTrimestre`;
  - los índices críticos de `ADR-006`;
  - los campos de `eventoAuditoria`.

  Verificar que falle antes de crear los modelos.
- [x] 3.2 **[TDD Verde · Núcleo]** Implementar `models.py` en `identidad` (3 tablas) y `personas` (4 tablas, con `ixVinculoApoderado`/`ixVinculoEstudiante`), más `backend/app/core/modelos_registro.py`.
- [x] 3.3 **[TDD Verde · Institución y matrículas]** Implementar `models.py` en `institucion` (8 tablas, incluida `solicitudOperativa`, con `version` en `trimestre`) y `matriculas` (1 tabla con `ixMatriculaSeccionEstado` y el índice parcial `ixMatriculaPool`).
- [x] 3.4 **[TDD Verde · Evaluación]** Implementar `evaluacion/models.py` (10 tablas con los índices de `ADR-006` y `version` en `resultadoActividad` y `nivelTrimestre`).
- [x] 3.5 **[TDD Verde · Operación y transversales]** Implementar `models.py` en:
  - `asistencia` (2 tablas);
  - `reportes` (2 tablas con `rutaStorageUuid` y `claveIdempotencia`);
  - `seguimiento` (1 tabla, `ultimaVisita`);
  - `auditoria` (1 tabla, `eventoAuditoria`, con `JSONB` e `INET`).
- [x] 3.6 **[TDD Refactor]** Revisar duplicación (mixins, enums compartidos) y ejecutar `pytest` y `lint-imports`: todas las pruebas del estándar y las `80` existentes pasan sin regresión.

## 4. Migración inicial, permisos append-only y verificación end-to-end

- [x] 4.1 **[TDD Rojo]** Crear `backend/tests/core/test_integracion_migraciones_bd.py`. Contra PostgreSQL 16 en testcontainers, valida el ciclo:
  - `upgrade head`;
  - `alembic check`;
  - `information_schema` en `camelCase`, con 32 tablas y `pgcrypto`;
  - privilegios de `portalApp` sobre `eventoAuditoria`;
  - `downgrade base` sin objetos huérfanos;
  - `upgrade head`;
  - la detección de drift.

  Verificar que falle por falta de migración.
- [x] 4.2 **[TDD Verde]** Generar la migración inicial `20261120_0001_esquema_inicial_mvp.py` con `--rev-id 0001` y revisarla a mano:
  - `pgcrypto`;
  - las 32 tablas, enums e índices;
  - el bloque de permisos append-only sobre `"eventoAuditoria"` (`ADR-005`);
  - un `downgrade()` que borre los tipos `enum*`.
- [x] 4.3 Ejecutar la validación completa:
  - `pytest -v` y `lint-imports`;
  - el ciclo `bd.ps1` contra `docker compose`;
  - `openspec validate --strict`;
  - el auditor de fase (`auditar_estado_fase.py --estricto`);
  - la revisión CRLF (`git diff --check`).
