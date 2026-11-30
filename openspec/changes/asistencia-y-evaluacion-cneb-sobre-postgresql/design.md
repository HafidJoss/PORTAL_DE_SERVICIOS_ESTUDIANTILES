# Diseño técnico: Asistencia y evaluación CNEB sobre PostgreSQL

## Context

Los módulos `asistencia` y `evaluacion` (Nivel 2 en [arquitectura-inicial.md](../../../docs/02-arquitectura-software/arquitectura-inicial.md)) operan actualmente con datos en memoria en sus respectivos `router.py`, aunque sus tablas físicas ya existen en la migración inicial de PostgreSQL 16 (`registroAsistencia`, `justificacionAsistencia`, `actividad`, `criterioSesion`, `resultadoActividad`, `calificacionCriterio`, `nivelTrimestre`, `situacionFinal`, `observacion`, `mensaje`, `respuestaMensaje` y `lecturaMensaje`). Este diseño reemplaza los stubs por persistencia real sobre SQLAlchemy y PostgreSQL 16 respetando la arquitectura en capas estricta (`ADR-008`), los patrones de diseño definidos en [02-patrones-de-diseno.md](../../../docs/03-diseno-de-software/02-patrones-de-diseno.md), el control optimista de concurrencia (`version`), la bitácora transaccional (`ADR-005`), la orquestación del cierre trimestral/anual (`ADR-009`) y el encolado post-commit (`ADR-003`).

## Goals / Non-Goals

**Goals:**
- Migrar completamente `asistencia` y `evaluacion` a PostgreSQL 16 conservando compatibilidad de contratos OpenAPI para estudiante, apoderado y docente, e incorporando los nuevos endpoints del rol **Auxiliar** (`RF19`) y cierre trimestral/anual (`RF05`, `RF28`).
- Implementar en `evaluacion/reglas.py` el motor CNEB puro bajo patrón **Strategy** por nivel educativo (`Primaria`, `Secundaria`) y grado (`RF07`, `RF22`, `RF28`), sin promedios numéricos ni escala vigesimal.
- Garantizar concurrencia segura mediante **Optimistic Lock** (`version`) en `resultadoActividad` y `nivelTrimestre` con respuesta `409 Conflict`, y auditoría atómica append-only en `eventoAuditoria` ante correcciones publicadas, resoluciones de justificación, cierres y decisiones manuales (`RF18`, `ADR-005`).
- Implementar la orquestación del cierre de trimestre y año desde `evaluacion.service` (`ADR-009`) con encolado post-commit desacoplado vía `core/cola_tareas.py` (`ADR-003`, `ADR-008`).
- Verificar pertenencia de **Auxiliar** y **Docente** por sección en dependencias dedicadas consultando `institucion.service` (`RF04`, `ADR-004`).

**Non-Goals:**
- Construir pantallas React del rol Auxiliar o actualizar la UI del frontend (corresponde a un cambio separado de frontend).
- Implementar la generación real de archivos PDF (WeasyPrint) o Excel SIAGIE (openpyxl) ni la vista agregada `seguimiento` (cubierto en `reportes-y-seguimiento-sobre-postgresql`).
- Habilitar subida de archivos adjuntos, promedios numéricos o chat en tiempo real (`RC08`).

## Decisions

### 1. Arquitectura de capas, dependencias entre módulos y `import-linter` (`ADR-008`)

Cada módulo implementa la estructura estricta: `router.py`, `schemas.py`, `dependencies.py` (Presentación) → `service.py`, `reglas.py`, `exceptions.py` (Negocio) → `repository.py`, `models.py` (Acceso a datos).

| Módulo | Depende de (`service` / `core`) | Regla respetada |
|---|---|---|
| `asistencia` | `institucion.service` (sección asignada al auxiliar y año vigente), `matriculas.service` (nómina activa de sección), `auditoria.service` (resolución de justificaciones), `identidad.dependencies`, `core.pertenencia`, `core.database` | Nivel 2 → Nivel 3/4; nunca importa `repository` ni `models` de otros módulos. |
| `evaluacion` | `institucion.service` (estado de trimestre, transición a `Cerrado`, catálogo asignatura/competencia/capacidad, pertenencia docente), `matriculas.service` (nómina activa), `auditoria.service` (correcciones publicadas, cierres, situación final), `core.cola_tareas` (puerto post-commit), `identidad.dependencies`, `core.pertenencia`, `core.database` | Nivel 2 → Nivel 3/4 y `core/`; **no importa `reportes`** (`ADR-009`). |
| `core` | No importa `app.modules.*` | Se añade el contrato `import-linter` para prohibir que `evaluacion` importe `reportes`, que los `service.py`/`reglas.py` importen `fastapi`, y que un módulo acceda al `repository.py` de otro. |

### 2. Dependencias de autorización por sección (`ADR-004`, `RF04`, `RF19`)

- **`asistencia/dependencies.py` → `exigir_auxiliar_de_seccion`:** combina `exigir_roles("auxiliar")` con la consulta a `institucion.service.auxiliar_asignado_a_seccion(personal_id, seccion_id)`. Si el usuario no tiene rol `auxiliar` o no es el auxiliar asignado a la sección, lanza `AccesoDenegadoError` traducido a `403 Problem Details` (`RFC 9457`).
- **`evaluacion/dependencies.py` → `exigir_docente_de_seccion`:** combina `exigir_roles("docente")` con `institucion.service.docente_asignado_a_seccion(personal_id, seccion_id)` verificando titular, suplente o tutor de la sección. En consultas de estudiante/apoderado se reutiliza `core.pertenencia.obtener_verificador_pertenencia` (`DA05`).

### 3. Motor CNEB bajo patrón Strategy en `evaluacion/reglas.py` (`RF07`, `RF08`, `RF22`, `RF28`, `AC06`)

Las reglas normativas del MINEDU (RVM 094-2020 y RVM 048-2024) se modelan como **funciones puras e intercambiables** sin dependencias de BD ni HTTP:

1. **Mediana cualitativa (`RF07`):** orden estricto `C (0) < B (1) < A (2) < AD (3)`. Para una lista no vacía de niveles ordenados de longitud `n`, si `n` es impar toma el elemento central `n // 2`; si `n` es par, toma el criterio conservador/central inferior o superior parametrizado (se fija explícitamente el índice central `(n - 1) // 2` en `reglas.py` y se aplica de forma uniforme para nota del día sobre criterios `K1..K4` y nivel sugerido de competencia sobre capacidades con calificativos publicados). Nunca calcula promedios numéricos ni escala vigesimal.
2. **Validación de etapa del trimestre (`RF05`, `RF08`):** tabla de permisos por estado (`En Evaluación` permite seguimiento diario + cierre preliminar de niveles; `Cierre Preliminar` bloquea nueva creación/calificación de actividades diarias y solo permite ajustar niveles y conclusiones; `Aperturado` y `Cerrado` rechazan mutaciones con `PeriodoCerradoError` → `409 Conflict`).
3. **Strategy de conclusiones descriptivas (`RF22`):** diccionario/protocolo `EstrategiaNivelEducativo` seleccionado por `nivel_educativo`:
   - `Primaria`: niveles obligatorios `{"B", "C"}`.
   - `Secundaria`: niveles obligatorios `{"C"}`.
   - Regla transversal de recurrencia: si el nivel en el trimestre actual es `"C"` y el trimestre inmediatamente anterior también tuvo `"C"`, exige explicación explícita de falta de avance (`>= 10` caracteres diferenciando la causa de no avance). Incumplir cualquiera de estas reglas lanza `ValidacionCnebError` → `422 Problem Details`.
4. **Strategy de situación final anual (`RF28`):** `EstrategiaPromocion` indexada por `(nivel, grado)` que recibe únicamente las competencias curriculares asociadas a asignaturas (**excluye `esTransversal = True`**) usando el último nivel confirmado registrado por competencia en el año lectivo:
   - **Primaria 1.° a 6.° y Secundaria 1.° a 5.°:** implementan umbrales oficiales de promoción (`PRO`), permanencia (`PER`) y recuperación pedagógica (`RR`) de la RVM 094-2020 / RVM 048-2024 por ciclo/grado (1.° Primaria promoción automática guiada / ciclos III, IV, V y VI-VII de Secundaria).
   - **Decisión manual excepcional:** habilitada para casos especiales con `sustento` obligatorio (`>= 10` caracteres); el rechazo por sustento insuficiente responde `422` y la grabación marca `esManual = True` + auditoría obligatoria.

### 4. Bloqueo optimista (`Optimistic Lock`) y auditoría atómica (`RF18`, `ADR-005`)

- **Control de concurrencia:** `resultadoActividad` y `nivelTrimestre` ya disponen de `version INTEGER DEFAULT 1`. Toda actualización desde `evaluacion/repository.py` ejecuta:
  `UPDATE "resultadoActividad" SET ..., "version" = "version" + 1 WHERE "id" = :id AND "version" = :version_esperada` (y análogo en `nivelTrimestre`).
  Si `rowcount == 0` y el registro existe, `repository` lanza `ConflictoVersionError`, traducido globalmente a `409 Conflict` (`RFC 9457`).
- **Auditoría en la misma transacción (`Unit of Work`):**
  - En `asistencia`: al aprobar o rechazar una justificación, `asistencia.service` invoca `auditoria.service.registrar(...)` con `entidad="justificacionAsistencia"` y `registroAsistencia`, usuario, rol, IP (vía `ip_cliente`) y JSON `valorAnterior` / `valorNuevo`.
  - En `evaluacion`: cuando se modifica un `resultadoActividad` cuya `actividad.estado == "publicada"` o un `nivelTrimestre` ya confirmado (`estado == "publicada"`), así como al cerrar trimestre (`RF05`) o registrar/corregir `situacionFinal` (`RF28`), `evaluacion.service` registra el evento en `eventoAuditoria` dentro de la misma sesión SQLAlchemy antes del `commit()` único de `obtener_sesion_bd`.

### 5. Orquestación de cierre trimestral y anual (`ADR-009`, `ADR-003`)

```text
Router (Admin) -> evaluacion.service.cerrar_trimestre(trimestre_id, usuario, ip)
  1. Consulta a institucion.service el trimestre actual (debe estar en Cierre Preliminar).
  2. Valida en evaluacion.repository que todas las competencias desarrolladas por sección
     tengan NivelTrimestre confirmado y conclusiones válidas (Strategy RF22).
  3. Si trimestre.numero == 3:
     calcula y persiste SituacionFinal (PRO/PER/RR) por cada matrícula activa
     excluyendo competencias transversales (Strategy RF28).
  4. Solicita a institucion.service.marcar_trimestre_cerrado(trimestre_id, version, usuario, ip)
     dentro de la misma sesión SQLAlchemy.
  5. Registra evento de auditoría del cierre (y de situación final si aplica).
  6. Al completar el commit de la petición, invoca core/cola_tareas.py para encolar
     de forma idempotente (clave: f"libreta-lote:{trimestre_id}:{seccion_id}") la tarea
     de generación de libretas por cada sección activa.
```

- **Puerto `backend/app/core/cola_tareas.py`:** define el protocolo `ColaTareas` (`encolar_generacion_libretas(trimestre_id, seccion_id, clave_idempotencia)`), un adaptador en memoria/no-op para entorno local y pruebas unitarias/integración, y la preparación para Cloud Tasks en producción (`ADR-003`). `evaluacion` solo conoce este puerto en `core/` y nunca importa `reportes`.
- **Disparo post-commit:** el encolado ocurre después del `commit` exitoso en un callback post-commit o tras el bloque transaccional, evitando tareas huérfanas si la transacción hace `rollback`.

### 6. Modelo de datos, migración, índices y pool (`ADR-007`, `ADR-010`)

- **Tablas existentes reutilizadas:** `registroAsistencia` (`ixAsistenciaEstudianteFecha` único, `ixAsistenciaSeccionFecha`), `justificacionAsistencia`, `actividad` (`ixActividadSeccionTrimestreEstado`), `criterioSesion`, `resultadoActividad` (`uqResultadoActividadActividadIdEstudianteId`, `ixResultadoEstudianteEstado`, `version`), `calificacionCriterio`, `nivelTrimestre` (`uqNivelTrimestreEstudianteIdCompetenciaIdTrimestreId`, `ixNivelTrimestreEstudianteTrimestre`, `version`), `situacionFinal` (`uqSituacionFinalEstudianteIdAnioLectivoId`), `observacion` (`ixObservacionEstudianteTrimestre`), `mensaje` (`ixMensajeSeccionCreadoEn`, `ixMensajeEstudianteId`), `respuestaMensaje`, `lecturaMensaje`.
- **Ajuste incremental en `evaluacion/models.py` + migración Alembic:** añadir a `situacionFinal` las columnas `esManual` (`Boolean`, `server_default=text("false")`) y `decididaPorId` (`UUID`, FK `usuario.id`, nullable) en `camelCase` (`ADR-010`) para distinguir cálculo automático de decisión manual auditada (`RF28`).
- **Pool de conexiones (`ADR-007`):** las consultas de lectura diaria/mensual aprovechan los índices compuestos existentes sin cachés en servidor (`ADR-006`) y operan bajo el pool acotado existente (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=5`) y una única transacción por petición (`obtener_sesion_bd`).

### 7. Plan de pruebas por capa (TDD)

1. **Pruebas unitarias puras (`backend/tests/evaluacion/test_unitario_reglas_cneb.py`, `backend/tests/asistencia/test_unitario_reglas_asistencia.py`):**
   - Mediana cualitativa (`AD/A/B/C`) para conjuntos pares e impares en criterios y capacidades.
   - Strategy de conclusiones (`Primaria` `B`/`C`, `Secundaria` `C`, doble `C` consecutiva) y bloqueo por estado del trimestre.
   - Strategy de situación final anual (`PRO`, `PER`, `RR`) por nivel y grado excluyendo transversales, y validación de sustento manual.
   - Validación de códigos de asistencia (`P`, `T`, `F`, `FJ`, `TJ`, `FE`), transición `F`→`FJ` / `T`→`TJ` y respuesta obligatoria al rechazar.
2. **Pruebas unitarias de `service.py` sin BD (`test_unitario_servicio_*.py` con repositorios falsos en memoria):**
   - Idempotencia de toma diaria por sección/fecha y bloqueo de doble resolución de justificaciones (`409`).
   - Cálculo de nivel sugerido en servicio, detección de edición sobre publicado para emitir evento de auditoría, orquestación de cierre trimestral/anual (`ADR-009`) y disparo post-commit de `ColaTareas` solo si no hubo excepción.
3. **Pruebas de integración de `repository.py` y API con PostgreSQL 16 real (`testcontainers`):**
   - Unicidad diaria (`ixAsistenciaEstudianteFecha`), consulta mensual de asistencia y flujo completo apoderado ↔ auxiliar.
   - Persistencia completa de sesiones `K1..K4`, actividades, resultados, niveles trimestrales, observaciones, mensajes, lecturas y respuestas en hilo.
   - **Concurrencia optimista real:** dos actualizaciones sobre el mismo `resultadoActividad` o `nivelTrimestre` con la misma `version` verificando que la segunda falla con `409 Problem Details`.
   - **Auditoría transaccional real:** verificación en `eventoAuditoria` de usuario, rol, IP, `valorAnterior` y `valorNuevo` al corregir resultado/nivel publicado, aprobar/rechazar justificación, cerrar trimestre y registrar situación final manual.
   - **Pertenencia (`403`):** docente ajeno a sección, auxiliar ajeno a sección y apoderado ajeno a estudiante (`DA05`).

## Risks / Trade-offs

- **Transición de endpoints existentes de contrato (stub → BD):** las pruebas contractuales actuales (`test_integracion_contrato_asistencia.py`, `test_integracion_contrato_evaluacion.py`) usan identificadores demo (`est-demo-1`, `3B`, `doc-demo-1`). *Mitigación:* actualizar la semilla (`semilla_desarrollo.py`) y adaptar/migrar las pruebas de integración de `asistencia` y `evaluacion` para sembrar datos reales en PostgreSQL 16 (conservando el formato de esquemas Pydantic de respuesta esperado por el frontend).
- **Reglas exactas de promoción por grado RVM 094-2020 / RVM 048-2024:** algunos umbrales de áreas con `B`/`C` varían según ciclo y grado. *Mitigación:* encapsular cada tabla de umbrales en el diccionario Strategy de `evaluacion/reglas.py` bien documentado y cubierto por casos parametrizados para facilitar ajustes anuales (`RF28`).
- **Acoplamiento accidental con `reportes` en cierre trimestral:** *Mitigación:* `core/cola_tareas.py` actúa como puerto neutro y `import-linter` valida en CI que `evaluacion` jamás importe `reportes`.
