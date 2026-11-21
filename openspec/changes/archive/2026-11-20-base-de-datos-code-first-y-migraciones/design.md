# Design

## Context

El backend FastAPI tiene 9 módulos MVP activos (`identidad`, `personas`, `institucion`, `matriculas`, `evaluacion`, `asistencia`, `reportes`, `seguimiento`, `auditoria`), respaldados hoy por almacenamiento en memoria (`catalogo_stub.py`, `nomina_stub.py`, `registro_stub.py`, estado en `router.py` de `personas` e `institucion` y fixtures en el resto). La documentación técnica requiere consolidar el modelo de datos en `docs/03-diseno-de-software/04-modelo-de-datos.md` y estandarizar las reglas de PostgreSQL 16+ en `docs/06-estandares/base-de-datos.md` antes de construir los `repository.py` y `service.py` productivos en Fase 5.

Este diseño respeta `ADR-001` (PostgreSQL 16+ en Cloud SQL), `ADR-002` (rutas UUID hacia Cloud Storage privado), `ADR-003` (idempotencia en generación de libretas y exportaciones), `ADR-004` (Argon2 y `versionSesion` en `usuario`), `ADR-005` (auditoría append-only), `ADR-006` (lecturas directas indexadas sin Redis ni tabla consolidada trimestral), `ADR-007` (pool acotado), `ADR-008` (monolito modular con fronteras estrictas), `ADR-009` (cierre orquestado por `evaluacion`) y el nuevo `ADR-010` (nomenclatura física `camelCase`). También atiende `RC04` (PostgreSQL ACID con `pgcrypto`).

## Goals / Non-Goals

**Goals:**
- Registrar `ADR-010` y alinear `ADR-004`, `openspec/config.yaml` y `docs/06-estandares/nomenclatura.md` (`v3.0`).
- Documentar el modelo relacional completo (32 tablas, diagramas ER, diccionario, enums, índices y trazabilidad `RF01–RF31`) en `docs/03-diseno-de-software/04-modelo-de-datos.md`.
- Publicar el estándar oficial de base de datos en `camelCase` físico estricto en `docs/06-estandares/base-de-datos.md`.
- Configurar SQLAlchemy 2.0 + Alembic en modo **Code-First** con `MetaData(naming_convention=...)` en `camelCase`, `docker-compose.yml` (`postgres:16-alpine`), `.env.example` y script PowerShell `backend/scripts/bd.ps1` para operar migraciones al cambiar de rama.
- Implementar los 9 `models.py` (32 tablas), la migración inicial reversible y las pruebas TDD (unitarias de metadatos sin BD + integración con PostgreSQL 16 en testcontainers).

**Non-Goals:**
- Migrar los `router.py` actuales ni reemplazar los stubs por `repository.py`/`service.py` (se hará módulo por módulo en los cambios siguientes de Fase 5).
- Cifrar columnas concretas con `pgcrypto` (cada módulo lo decidirá al construir su `repository.py`; aquí solo se habilita la extensión).
- Implementar autenticación JWT/Argon2 (`ADR-004`), generación real de PDF/Excel (`ADR-003`) ni tablas de módulos diferidos (`admision`, `documentos`).

## Decisions

### 1. `camelCase` físico estricto en PostgreSQL 16+ con `naming_convention` centralizada (`ADR-010`)
- **Decisión:** todas las tablas (singular), columnas, PK (`id`), FK (`<entidad>Id`), tipos enumerados (`enum<Nombre>`), constraints (`pk*`, `fk*`, `uq*`, `ck*`) e índices (`ix*`) usan `camelCase` en español sin tildes ni `ñ`, con un máximo de 63 caracteres (límite de identificadores de PostgreSQL).
- **Implementación:** `backend/app/core/database.py` define `Base(DeclarativeBase)` con `MetaData(naming_convention=CONVENCION_NOMBRES)`. La convención usa tokens propios (`tablaPascal`, `columnasPascal`) para producir `pkUsuario`, `fkMatriculaSeccionId`, `uqSeccionAnioLectivoIdNivelGradoLetra` y `ckTrimestreNumeroRango`. Los índices estratégicos llevan nombre explícito (`ixActividadSeccionTrimestreEstado`).
- **Validación automatizada:** `backend/app/core/nomenclatura_bd.py` expone funciones puras (`validar_metadata(metadata) -> list[Incumplimiento]`) que reportan exactamente la tabla, columna, restricción o índice que incumple. Las pruebas unitarias las ejecutan sobre `Base.metadata` y sobre metadatos falsos con errores.
- **Excepción:** la tabla técnica `alembic_version` de Alembic queda fuera de la validación.
- **Documentación:** `docs/06-estandares/nomenclatura.md` `v3.0` y regla de comillas dobles para SQL manual y `GRANT/REVOKE` en `docs/06-estandares/base-de-datos.md`.

### 2. Nombres en Python y enums
- **Atributos Python en `camelCase` idénticos a la columna** (`estudianteId: Mapped[uuid.UUID]`). Es una excepción a PEP 8 limitada a `models.py`: evita repetir `name=` en cada columna y elimina el riesgo de desfase entre atributo y columna. Los `repository.py` futuros traducirán a los esquemas Pydantic en `snake_case`. Las clases siguen en `PascalCase` (`NivelTrimestre`).
- **Enums nativos de PostgreSQL** con nombre `enum<Nombre>` y valores en `camelCase` ASCII (`aperturado`, `enEvaluacion`, `cierrePreliminar`, `cerrado`; `secretariaAcademica`). La etiqueta visible ("En Evaluación") se resuelve en `schemas.py`/`repository.py`; el mapeo etiqueta ↔ valor queda en `04-modelo-de-datos.md`.
- Los enums compartidos por más de un módulo (`enumNivelEducativo`) se definen una sola vez en `backend/app/core/tipos_bd.py`, para no duplicar el tipo en la metadata.

### 3. Claves primarias `UUID` uniformes y distribución de las 32 tablas (`ADR-008`)
- Todas las tablas usan el mixin `ConId`: `id: Mapped[uuid.UUID]` con `server_default=text("gen_random_uuid()")` y valor por defecto Python `uuid.uuid4`. Las tablas editables usan además `ConMarcasTiempo` (`creadoEn`, `actualizadoEn` con `timestamptz`).
- Distribución por módulo propietario (3 + 4 + 8 + 1 + 10 + 2 + 2 + 1 + 1 = **32**):
  - `identidad/models.py` (3): `usuario`, `codigoActivacion`, `avisoPrivacidad`.
  - `personas/models.py` (4): `persona`, `estudiante`, `personal`, `vinculoApoderado`.
  - `institucion/models.py` (8): `anioLectivo`, `trimestre`, `seccion`, `asignatura`, `competencia`, `capacidad`, `asignacionDocente`, `solicitudOperativa`.
  - `matriculas/models.py` (1): `matricula`.
  - `evaluacion/models.py` (10): `actividad`, `criterioSesion`, `resultadoActividad`, `calificacionCriterio`, `nivelTrimestre`, `situacionFinal`, `observacion`, `mensaje`, `respuestaMensaje`, `lecturaMensaje`.
  - `asistencia/models.py` (2): `registroAsistencia`, `justificacionAsistencia`.
  - `reportes/models.py` (2): `libreta`, `exportacionDocumento`.
  - `seguimiento/models.py` (1): `ultimaVisita`.
  - `auditoria/models.py` (1): `eventoAuditoria`.
- **Fronteras modulares (`ADR-008`):** ningún `models.py` importa el `models.py` de otro módulo (se verifica con un contrato `independence` de import-linter y con una prueba AST). Las claves foráneas entre módulos se declaran por nombre de tabla (`ForeignKey("estudiante.id")`). Es una concesión explícita a la regla "nunca sus tablas", justificada por la integridad referencial que exige `RC04`; el acceso a datos sigue pasando por el `service` del módulo dueño. `eventoAuditoria.usuarioId` no lleva FK: la bitácora conserva un snapshot (`usuarioNombre`, `rol`) y debe sobrevivir al usuario.
- Solo `backend/app/core/modelos_registro.py` importa los 9 `models.py` para registrar `Base.metadata` ante Alembic y las pruebas de esquema.

### 4. Índices (`ADR-006`), concurrencia (`version` + `ADR-007`) y auditoría (`ADR-005`)
- **Índices estratégicos sin Redis:**
  - `evaluacion`: `ixActividadSeccionTrimestreEstado`, `ixResultadoEstudianteEstado`, `ixNivelTrimestreEstudianteTrimestre`, `ixObservacionEstudianteTrimestre`, `ixMensajeSeccionCreadoEn`.
  - `asistencia`: `ixAsistenciaEstudianteFecha` (único: un registro diario por estudiante, `RF19`) e `ixAsistenciaSeccionFecha`.
  - `matriculas`: `ixMatriculaSeccionEstado` e `ixMatriculaPool` (parcial `WHERE "seccionId" IS NULL`).
  - `personas`: `ixVinculoApoderado` (único por apoderado y estudiante) e `ixVinculoEstudiante` (guardia `DA05`).
  - `auditoria`: `ixAuditoriaOcurridoEnDesc`, `ixAuditoriaTipoOcurridoEn`, `ixAuditoriaEntidadId`.
- **Concurrencia:** la columna `version: Mapped[int]` (default `1`) existe solo en `trimestre`, `resultadoActividad` y `nivelTrimestre`. Para no confundirla, la versión del aviso de privacidad se llama `numeroVersion`. El pool de conexiones se parametriza en `core/config.py` (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`, `pool_pre_ping=True`) para no agotar las conexiones de Cloud SQL (`ADR-007`).
- **Auditoría append-only con dos roles:**
  - `portalMigrador` ejecuta Alembic y es dueño de las tablas.
  - `portalApp` es el rol con el que corre la API.
  - Si `portalApp` existe, la migración inicial le otorga `SELECT, INSERT, UPDATE, DELETE` sobre el esquema y le revoca `UPDATE, DELETE, TRUNCATE` sobre `"eventoAuditoria"`, además de todo permiso sobre `alembic_version`.
  - `eventoAuditoria` usa `JSONB` para `valorAnterior`/`valorNuevo`, `INET` para `ipOrigen` y `timestamptz` para `ocurridoEn`, y no tiene `actualizadoEn`.
- **`pgcrypto` (`RC04`):** la migración ejecuta `CREATE EXTENSION IF NOT EXISTS pgcrypto`. `gen_random_uuid()` es nativa desde PostgreSQL 13.

### 5. Flujo Code-First de Alembic y cambio de rama
- `backend/alembic.ini` usa `file_template = %%(year)d%%(month).2d%%(day).2d_%%(rev)s_%%(slug)s`. La migración inicial se crea con `--rev-id 0001` (`20261120_0001_esquema_inicial_mvp.py`).
- `backend/migrations/env.py` toma la URL de `sqlalchemy.url` cuando la inyectan las pruebas y, si no, de `DATABASE_URL` (`app.core.config`), con `compare_type=True` y `compare_server_default=True`.
- La migración autogenerada se revisa a mano. Hay que agregar:
  - la extensión `pgcrypto`;
  - el bloque de permisos;
  - en `downgrade()`, el borrado de los tipos `enum*` para no dejar objetos huérfanos.
- `backend/scripts/bd.ps1` encapsula los comandos por rama:
  - `estado` (`alembic current` + `alembic heads`)
  - `actualizar` (`alembic upgrade head`)
  - `retroceder <rev>` (`alembic downgrade <rev>`)
  - `crear "<slug>" [revId]` (`alembic revision --autogenerate`)
  - `verificar` (`alembic check`)
  - `unificar` (`alembic merge heads`)

### 6. Plan de pruebas por capa (TDD)
- **Unitarias sin BD.**
  - `backend/tests/core/test_unitario_nomenclatura_bd.py` prueba el validador con metadatos falsos: plural, `snake_case`, no ASCII, PK entera y nombre de más de 63 caracteres.
  - `backend/tests/core/test_unitario_nomenclatura_modelos.py` valida sobre `Base.metadata`, por módulo:
    - las 32 tablas;
    - el estándar `camelCase`;
    - las PK `UUID`;
    - los prefijos `pk/fk/uq/ck/ix`;
    - la ausencia de importaciones cruzadas entre `models.py`;
    - la columna `version`;
    - los índices de `ADR-006`;
    - los campos de `eventoAuditoria`.
- **Integración con PostgreSQL 16** (`backend/tests/core/test_integracion_migraciones_bd.py`, testcontainers `postgres:16-alpine`, o `DATABASE_URL_PRUEBAS` si existe):
  - `upgrade head`;
  - `alembic check` sin diferencias;
  - `information_schema` con las 32 tablas en `camelCase` exacto;
  - privilegios de `portalApp` sobre `eventoAuditoria`;
  - `downgrade base` sin tablas ni tipos huérfanos;
  - `upgrade head`;
  - detección de drift con una columna agregada a una copia de la metadata.

  Si Docker no está disponible, la prueba se marca como omitida (`skip`) con el motivo.
- **Regresión existente:** `pytest` mantiene en verde las `80` pruebas actuales junto con las nuevas. `lint-imports` no reporta violaciones.

## Risks / Trade-offs

- **Comillas dobles en SQL manual (`camelCase` en PostgreSQL):** cualquier consulta ad hoc en `psql`/DBeaver sin comillas fallará por el plegado a minúsculas. *Mitigación:* regla explícita con ejemplos en `docs/06-estandares/base-de-datos.md`, `ADR-010`, y manejo 100 % automatizado en SQLAlchemy/Alembic.
- **Excepción PEP 8 en `models.py`:** ruff (cuando se configure) marcará `N815`. *Mitigación:* ignorar esa regla solo para `app/modules/*/models.py`.
- **Migraciones divergentes entre ramas:** dos ramas pueden crear revisiones paralelas y generar múltiples `heads`. *Mitigación:* flujo documentado de `bd.ps1 retroceder` antes de cambiar de rama hacia atrás y `bd.ps1 unificar` antes de integrar en `dev`.
- **Disponibilidad local de Docker:** sin Docker, las pruebas unitarias de metadatos siguen blindando el estándar y la prueba de integración se omite con un motivo explícito. Se ejecuta en cuanto Docker o `DATABASE_URL_PRUEBAS` estén disponibles.
- **Python 3.14 en el entorno local:** las ruedas de `psycopg[binary]` deben existir para esa versión. *Mitigación:* si faltan, usar `psycopg` puro con `libpq` del sistema y dejarlo anotado.
