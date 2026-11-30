# Propuesta: Asistencia y evaluación CNEB sobre PostgreSQL

## Why

Los módulos `asistencia` y `evaluacion` (Nivel 2) actualmente responden con datos en memoria (`router.py` stub), sin persistencia real en PostgreSQL 16, sin los endpoints del rol **Auxiliar** para la toma diaria y resolución de justificaciones (`RF19`), sin el motor CNEB en servidor ni el cierre de trimestre y año orquestado por `evaluacion` (`ADR-009`). Migrar ambos módulos a PostgreSQL con arquitectura en capas estricta (`ADR-008`), patrón Strategy, bloqueo optimista (`version`) y auditoría transaccional (`ADR-005`) habilita la persistencia real y consistente del seguimiento académico y la asistencia diaria antes de conectar la vista agregada de `seguimiento` y la generación documental en `reportes`.

## What Changes

- **Persistencia en PostgreSQL 16 para `asistencia` (`repository.py`, `service.py`, `dependencies.py`, `exceptions.py`):** reemplazo del stub en memoria de consulta mensual (`RF20`) y envío de justificaciones escritas del apoderado (`RC08`), conservando compatibilidad de contrato para estudiante y apoderado con verificación de pertenencia (`DA05`).
- **Flujo backend del rol Auxiliar (`RF19`, `HU11`, `AC04`, `AC07`):** nuevos endpoints y casos de uso para consultar nómina diaria de secciones asignadas al Auxiliar, registrar asistencia masiva diaria (`P`, `T`, `F`, `FJ`, `TJ`, `FE`) de forma idempotente (1 registro por estudiante y fecha) y aprobar o rechazar justificaciones escritas con actualización de código (`F`→`FJ`, `T`→`TJ`) y registro en auditoría (`RF18`).
- **Persistencia en PostgreSQL 16 para `evaluacion`:** migración completa de actividades (`trabajo` y `sesion_clase`), criterios `K1..K4`, calificaciones por criterio, resultados, niveles trimestrales, conclusiones descriptivas, situación final anual, observaciones y mensajes por hilos (confirmación de lectura y respuestas acotadas sin adjuntos).
- **Motor CNEB bajo patrón Strategy en `evaluacion/reglas.py` (`RF07`, `RF08`, `RF22`, `RF28`, `AC06`):** cálculo en servidor de nota del día y nivel sugerido por mediana cualitativa (`AD`, `A`, `B`, `C`, sin promedios numéricos ni escala vigesimal), validación de conclusiones descriptivas obligatorias (`B`/`C` en Primaria, `C` en Secundaria, explicación obligatoria ante `C` en dos trimestres consecutivos), verificación de estado del trimestre y cálculo de situación final (`PRO`, `PER`, `RR`) por nivel y grado excluyendo competencias transversales, además de decisión manual con sustento auditado.
- **Concurrencia optimista y auditoría transaccional (`RF18`, `ADR-005`):** control de columna `version` en `resultadoActividad` y `nivelTrimestre` con rechazo `409 Conflict`, y registro atómico en `eventoAuditoria` (valores anterior y nuevo, usuario e IP) ante correcciones de resultados o niveles ya publicados.
- **Pertenencia docente y auxiliar por sección (`RF04`, `AC04`):** dependencias `exigir_auxiliar_de_seccion` y `exigir_docente_de_seccion` consultando al `service` de `institucion`.
- **Orquestación del cierre trimestral y anual (`RF05`, `RF28`, `ADR-009`, `ADR-003`):** `evaluacion` valida niveles de competencias desarrolladas, solicita a `institucion.service` el cambio de estado a `Cerrado`, calcula `situacionFinal` en el cierre del tercer trimestre, audita en la misma transacción y, tras el commit, encola por sección el lote de generación mediante el puerto `core/cola_tareas.py` sin importar `reportes`.
- **Semilla de desarrollo y contrato OpenAPI:** ampliación idempotente de `semilla_desarrollo.py` con catálogo/matrículas/asistencia/evaluación de ejemplo y regeneración de `openapi.json`.
- **Fuera de alcance (`RC08`):** vistas de interfaz de usuario del Auxiliar (van en un cambio posterior de frontend), generación real de PDF y Excel (`reportes`, cubierto en `reportes-y-seguimiento-sobre-postgresql`), subida de archivos adjuntos, promedios numéricos o escala vigesimal, integración API con SIAGIE y mensajería libre o chat en tiempo real.

## Capabilities

### New Capabilities
- Ninguna (las capacidades pertenecen a los módulos existentes `asistencia` y `evaluacion`).

### Modified Capabilities
- `asistencia`: persiste sobre PostgreSQL 16 la consulta mensual y las justificaciones escritas de apoderados, e incorpora el registro masivo diario de asistencia y la revisión/resolución de justificaciones por parte del Auxiliar en sus secciones asignadas (`RF19`, `RF20`, `RF18`).
- `evaluacion`: persiste sobre PostgreSQL 16 el seguimiento diario, hilos de mensajes, niveles trimestrales y situación final; incorpora motor CNEB Strategy en servidor, bloqueo optimista (`version`), auditoría de correcciones publicadas, pertenencia docente por sección y orquestación del cierre de trimestre y año (`RF05`, `RF06`, `RF07`, `RF08`, `RF18`, `RF22`, `RF23`, `RF24`, `RF25`, `RF28`, `RF30`).

## Impact

- **Requisitos y drivers atendidos:** `RF04`, `RF05`, `RF06`, `RF07`, `RF08`, `RF18`, `RF19`, `RF20`, `RF22`, `RF23`, `RF24`, `RF25`, `RF28`, `RF30`; `HU02`, `HU09`, `HU10`, `HU11`, `HU12`, `HU14`, `HU15`; `AC01`, `AC04`, `AC05`, `AC06`, `AC07`; `DA05`, `RC08`.
- **Decisiones arquitectónicas:** `ADR-003` (encolado post-commit de tareas idempotentes), `ADR-004` (RBAC y pertenencia), `ADR-005` (auditoría transaccional append-only con IP), `ADR-006` (lectura directa indexada sin caché en servidor), `ADR-008` (monolito modular en capas estrictas verificado por `import-linter`), `ADR-009` (orquestación de cierre desde `evaluacion`), `ADR-010` (nomenclatura física `camelCase`).
- **Módulos y archivos afectados en backend:**
  - `backend/app/core/cola_tareas.py` (nuevo puerto/adaptador de encolado post-commit para tareas de libretas sin acoplar `evaluacion` con `reportes`).
  - `backend/app/modules/asistencia/`: `router.py`, `schemas.py`, `dependencies.py`, `service.py`, `reglas.py`, `exceptions.py`, `repository.py`, `models.py`.
  - `backend/app/modules/evaluacion/`: `router.py`, `schemas.py`, `dependencies.py`, `service.py`, `reglas.py`, `exceptions.py`, `repository.py`, `models.py` (y migración Alembic si se agregan campos de origen/sustento en `situacionFinal`).
  - `backend/app/modules/institucion/service.py` y `matriculas/service.py`: exposición de consultas de pertenencia docente/auxiliar, nómina activa por sección y transición de cierre invocada por `evaluacion`.
  - `backend/scripts/semilla_desarrollo.py`, `backend/openapi.json`, `backend/pyproject.toml` (reglas `import-linter` para `asistencia`, `evaluacion` y `core`).
- **Pruebas:** nuevas pruebas unitarias puras (`reglas.py`), pruebas unitarias de `service.py` con repositorios falsos y pruebas de integración (`repository.py` y API) contra PostgreSQL 16 real (`testcontainers`).
