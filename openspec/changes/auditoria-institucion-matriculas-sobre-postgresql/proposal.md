# Proposal

## Why

El módulo `personas` ya persiste cuentas y vínculos en PostgreSQL (`identidad-personas-sobre-postgresql`), pero sigue registrando sus eventos críticos en `registro_stub.py` en memoria RAM, lo que rompe la atomicidad exigida por `ADR-005` (si una petición falla y revierte la transacción, el evento queda en memoria; si el proceso reinicia, la bitácora se pierde).

Al mismo tiempo, `institucion` (Nivel 4) y `matriculas` (Nivel 3) ya cuentan con reglas puras (`reglas.py`) y excepciones de dominio (`exceptions.py`), pero operan sobre `catalogo_stub.py` y `nomina_stub.py` con dependencias cruzadas entre stubs y routers. Migrar `auditoria`, `institucion` y `matriculas` juntos consolida la base relacional obligatoria de Nivel 3 y Nivel 4 antes de migrar `asistencia`, `evaluacion`, `reportes` y `seguimiento`, y habilita los datos vigentes de sección, tutor y carga docente en el perfil de sesión (`identidad`) y en el listado de cuentas (`personas`).

## What Changes

- **Bitácora append-only sobre PostgreSQL (`auditoria`, ADR-005, DA03):**
  - Implementar `repository.py`, `service.py` y `exceptions.py` sobre `eventoAuditoria` (el rol `portalApp` solo inserta y lee; sin `UPDATE` ni `DELETE`).
  - Ampliar la consulta filtrable y exportación CSV (`RF18`, `RF29`) a `Administrador` y `Dirección`, registrando en log estructurado cada exportación realizada.
  - Conectar `personas/service.py` al servicio de `auditoria` usando la misma `Session` de SQLAlchemy del Unit of Work (un solo commit atómico) y eliminar `registro_stub.py`.
- **Catálogo escolar, trimestres y solicitudes sobre PostgreSQL (`institucion`, ADR-008):**
  - Implementar `repository.py` y `service.py` sobre `anioLectivo`, `trimestre`, `seccion`, `asignatura`, `competencia`, `capacidad`, `asignacionDocente` y `solicitudOperativa`, eliminando `catalogo_stub.py`.
  - Aplicar bloqueo optimista con `trimestre.version` (`409 Conflict` ante modificaciones concurrentes).
  - Ampliar la publicación de libretas (`RF27`) y la reapertura excepcional (`RF30`) a `Dirección` junto con `Administrador`, manteniendo las transiciones regulares de trimestre (`RF05`) exclusivas de `Administrador`.
  - Evitar el ciclo `institucion ↔ matriculas` verificando secciones sin estudiantes mediante un protocolo en `core/` (`core/ocupacion.py`) implementado por `matriculas.service` y registrado en `app/main.py`.
- **Nómina vigente y pool sin sección sobre PostgreSQL (`matriculas`, RF21):**
  - Implementar `repository.py` y `service.py` sobre `matricula` (usando el índice parcial `ixMatriculaPool`), consultando secciones vía `institucion.service` y auditando en la misma `Session`.
  - Ampliar el acceso de nómina y pool a `Secretaría Académica` junto con `Administrador` (`RF21`, `AC04`), y eliminar `nomina_stub.py`.
  - Enriquecer el perfil de sesión (`grado_seccion`, `tutor`, `secciones_a_cargo`) y el campo `extra` de estudiantes en `personas` a través de protocolos en `core/` sin introducir ciclos con `identidad`.
- **Semilla de desarrollo, contratos `import-linter` y OpenAPI:**
  - Ampliar `backend/scripts/semilla_desarrollo.py` de forma idempotente con el año lectivo 2026, 3 trimestres, catálogo CNEB, secciones, asignaciones docentes, matrículas y solicitudes operativas.
  - Agregar contratos `import-linter` en `backend/pyproject.toml` y regenerar `backend/openapi.json` si cambian esquemas.

## Capabilities

### New Capabilities
<!-- Ninguna. -->

### Modified Capabilities
- `auditoria`: registro atómico append-only en PostgreSQL desde la capa de negocio y consulta/exportación CSV ampliada a `Dirección`.
- `institucion`: persistencia relacional del catálogo escolar, trimestres con bloqueo optimista y solicitudes operativas, y permisos de `Dirección` para publicar libretas y reabrir trimestres.
- `matriculas`: persistencia de la nómina vigente y pool sin sección sobre PostgreSQL, permisos de `Secretaría Académica` y enriquecimiento real del perfil de sesión con grado, sección y tutor.

## Impact

- **Trazabilidad:** `RF03`, `RF04`, `RF05`, `RF18`, `RF21`, `RF27`, `RF29`, `RF30`, `RF31`; `HU08`, `HU09`, `HU13`, `HU17`; `AC04`, `DA03`, `DA04`; `ADR-005`, `ADR-007`, `ADR-008`, `ADR-010`.
- **Módulos propietarios y afectados:** `auditoria`, `institucion`, `matriculas` (`repository.py`, `service.py`, `router.py`, `schemas.py`, `exceptions.py`; eliminación de `registro_stub.py`, `catalogo_stub.py`, `nomina_stub.py`), `core/` (`ocupacion.py`, `directorio.py`), `personas/service.py`, `identidad/service.py`, `app/main.py`, `backend/scripts/semilla_desarrollo.py`, `backend/pyproject.toml`.
- **Compatibilidad de contrato:** Los identificadores de trimestres, solicitudes, secciones y estudiantes pasan a ser UUID de PostgreSQL (`backend/export_openapi.py`).
- **Fuera de alcance (`RC08`):**
  - Cierre de trimestre orquestado con validación de niveles y encolado asíncrono de libretas (`ADR-009`, pertenece al cambio de `evaluacion`).
  - Carga masiva de archivo `.xlsx` de nómina SIAGIE (`RF21` Secretaría, corresponde al portal de Secretaría / `RC06`).
  - Matrículas nuevas, admisión, traslados administrativos externos y mesa de partes (`RC08`).
