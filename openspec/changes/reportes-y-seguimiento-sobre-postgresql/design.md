# Design

## Context

Los dos módulos de Nivel 1 del monolito modular (`reportes` y `seguimiento`) cuentan con sus tablas físicas en PostgreSQL (`libreta`, `exportacionDocumento` en `reportes/models.py`; `ultimaVisita` en `seguimiento/models.py`) creadas en la migración inicial, pero aún no tienen capas `reglas.py`, `exceptions.py`, `repository.py` ni `service.py`. Sus routers actuales responden con datos fijos en memoria, incluido el desfase transitorio que asigna el perfil demo por defecto cuando el identificador del estudiante es un UUID real distinto de `"est-demo-2"`. Además, `backend/app/core/` aún no implementa los adaptadores de almacenamiento privado (`ADR-002`), generación de PDF (`WeasyPrint`), generación de Excel (`openpyxl`, `RC06`) ni encolado de tareas asíncronas (`ADR-003`).

ADR aplicables: `ADR-002` (Cloud Storage privado y URL firmada de 15 min), `ADR-003` (Cloud Tasks e idempotencia post-commit), `ADR-005` (auditoría append-only y logs `portal.accesos`), `ADR-006` (estrategia de lectura sin caché en servidor), `ADR-007` (pool acotado frente al tope de instancias), `ADR-008` (capas estrictas y fronteras entre módulos), `ADR-009` (cierres orquestados por `evaluacion` sin ciclo hacia `reportes`) y `ADR-010` (nomenclatura física `camelCase`).

## Bloqueo Contractual Declarado (`RC06`)

Se deja constancia expresa de que **el mapeo exacto de hojas y celdas de la plantilla oficial `.xlsx` del SIAGIE (`RC06`) depende de obtener una plantilla real exportada por el SIAGIE de la I.E. Mariscal Cáceres**; este cambio aísla el formato detrás del adapter `core/excel.py` con una plantilla de desarrollo verificable sin inventar coordenadas oficiales definitivas hasta recibir el archivo real.

## Goals / Non-Goals

**Goals:**
- Implementar los adaptadores de infraestructura en `backend/app/core/` (`storage.py`, `pdf.py`, `excel.py`, `tareas.py`) y el endpoint interno `/api/v1/internal/tareas/...` protegido por OIDC en producción.
- Migrar `reportes` a PostgreSQL (`libreta`, `exportacionDocumento`) con generación asíncrona e idempotente de libretas PDF por lote de sección, reemisión tras reapertura (`RF30`), exportación por alcance de rol (`RF16`) y registro de descargas en `portal.accesos` (`RF29`).
- Migrar `seguimiento` a PostgreSQL con único repositorio sobre `ultimaVisita` y composición en tiempo real sin caché en servidor (`ADR-006`) desde los `service` de `evaluacion`, `asistencia`, `institucion`, `matriculas` y `personas`, paginación por cursor y eliminación definitiva del desfase multi-hijo UUID vs `"est-demo-2"`.
- Incorporar los endpoints institucionales de exportación (`RF16`) y avance por sección (`RF31`, `HU17`).
- Cerrar la matriz completa de contratos `import-linter` en `backend/pyproject.toml` para los 9 módulos activos de `arquitectura-inicial.md`.

**Non-Goals:**
- Integración directa por API con SIAGIE (`RC06`) o definición de coordenadas oficiales de su plantilla sin el archivo real.
- Caché en servidor con Redis / Memorystore (`ADR-006`).
- Reportes administrativos pospuestos (`RF17`) ni vistas UI de Dirección o Secretaría en el frontend.

## Decisions

### 1. Adaptadores de infraestructura en `backend/app/core/` (`ADR-002`, `ADR-003`, `RC06`)

| Archivo en `core/` | Responsabilidad | Modo Producción (Google Cloud) | Modo Desarrollo / Pruebas |
|---|---|---|---|
| `core/storage.py` | Protocolo `AlmacenamientoObjetos` (`guardar_bytes`, `generar_url_firmada`, `leer_bytes_local`). | `AlmacenamientoGCS` (`google-cloud-storage`): bucket privado con nombres `rutaStorageUuid` (sin exposición pública) y URL firmada v4 vía credenciales IAM con `TTL = 900` segundos (`RC05`). | `AlmacenamientoLocal`: persiste en directorio temporal/local configurado (`STORAGE_LOCAL_DIR`) y emite URL firmada HMAC local verificable en el propio servidor para pruebas sin red ni credenciales GCP. |
| `core/pdf.py` | Renderizado HTML/CSS a PDF (`renderizar_libreta_pdf`, `renderizar_acta_pdf`). | `weasyprint` generando el Informe de Progreso trimestral (`RF15`) y el Acta preliminar por sección (`RF16`) con marca aclaratoria de que el Acta Oficial se emite desde SIAGIE. | Misma librería `weasyprint` (con posibilidad de inyectar un renderizador falso en pruebas unitarias de `service`). |
| `core/excel.py` | Generación `.xlsx` aislada (`generar_excel_siagie`, `generar_acta_excel`). | `openpyxl` sobre un `PlantillaSiagieAdapter` desacoplado que lee configuración de hojas/columnas. | Plantilla de desarrollo verificable (hojas por área/competencia y filas de estudiantes por `codigoSiagie` + nivel `AD/A/B/C` + conclusión), aislada por `RC06` hasta recibir el `.xlsx` oficial. |
| `core/tareas.py` | Despacho asíncrono idempotente (`EncoladorTareas`: `encolar_lote_libretas`, `encolar_exportacion`). | `EncoladorCloudTasks` (`google-cloud-tasks`): encola HTTP `POST` hacia `/api/v1/internal/tareas/...` adjuntando token OIDC de la cuenta de servicio configurada, invocándose **siempre después del `commit`** (`ADR-003`, `ADR-009`). | `EncoladorLocal`: ejecuta en proceso o registra las tareas pendientes en memoria para pruebas deterministas, conservando el mismo contrato de payload e idempotencia por `claveIdempotencia`. |

- **Configuración (`core/config.py`):** se añaden `storage_modo` (`local` | `gcs`), `storage_bucket`, `storage_local_dir`, `tareas_modo` (`local` | `cloud_tasks`), `tareas_cola_ruta`, `tareas_url_base`, `tareas_oidc_service_account`, `tareas_oidc_audience` y `tareas_secret_local`.
- **Seguridad del worker interno (`/api/v1/internal/tareas/...`):** en `tareas_modo == "cloud_tasks"` exige y verifica el token `Authorization: Bearer <OIDC>` (audiencia e emisor Google válidos) antes de delegar al `service` de `reportes`; en desarrollo/pruebas verifica token interno o override de dependencia. Nunca queda expuesto a usuarios del portal.

### 2. Arquitectura interna de `reportes` (`ADR-002`, `ADR-003`, `ADR-005`, `ADR-009`)

```text
backend/app/modules/reportes/
├── router.py        Endpoints públicos (/reportes/...) + router interno (/internal/tareas/reportes/...)
├── schemas.py       Contratos OpenAPI existentes + esquemas de exportación institucional y payload de tareas
├── dependencies.py  Inyección de servicio, storage, pdf, excel, pertenencia y verificación OIDC interna
├── service.py       Casos de uso: procesar lote de libretas, consultar libretas, firmar descarga, exportar SIAGIE/acta
├── reglas.py        Funciones puras: claveIdempotencia, verificación de publicación, validación de cierre completo, nombres de archivo
├── exceptions.py    LibretaNoPublicadaError (409), DocumentoNoDisponibleError (404), CierreIncompletoExportacionError (409), AlcanceExportacionDenegadoError (403)
├── repository.py    Consultas y upserts idempotentes sobre libreta y exportacionDocumento
└── models.py        Tablas libreta y exportacionDocumento (existentes)
```

- **Flujo de libretas (`RF15`, `RF27`, `RF28`, `RF30`, `ADR-009`):**
  1. Cuando `evaluacion` cierra o reabre y vuelve a cerrar un trimestre, tras confirmar la transacción, encola por `core/tareas.py` la tarea de lote por `seccionId` y `trimestreId` con versión/reapertura en la `claveIdempotencia` (`libreta:{trimestreId}:{seccionId}:v{version}`).
  2. El worker interno llama a `reportes.service.procesar_lote_libretas_seccion(...)`: consulta estudiantes matriculados (`matriculas.service`), niveles y situación final (`evaluacion.service`), resumen de asistencia (`asistencia.service`) y datos del estudiante/sección (`personas.service`, `institucion.service`).
  3. Por cada estudiante verifica idempotencia por `(estudianteId, trimestreId)` y `claveIdempotencia`: si ya existe con la misma clave en estado `generado` o `publicado`, no regenera; si la clave cambió por reapertura (`RF30`), genera nuevo `rutaStorageUuid`, actualiza `generadaEn` y conserva trazabilidad sin duplicar filas.
  4. Al solicitar descarga (`GET /reportes/estudiantes/{estudiante_id}/libretas/{trimestre_id}/descarga`), valida pertenencia (`DA05`), verifica que `trimestre.libretaPublicada` sea verdadero (`409` si no está publicada; `404` si no existe libreta generada), solicita URL firmada por 900 s a `core/storage.py` y escribe un evento estructurado `descargaLibreta` en `portal.accesos` (`RF29`, `ADR-005`) con usuario, rol, IP confiable, estudiante y trimestre.
- **Flujo de exportación SIAGIE y Actas (`RF16`, `RC06`, `AC04`):**
  - **Docente:** solo accede a sus asignaturas y secciones asignadas según `institucion.service`. Rechaza con `403` cualquier sección o asignatura ajena y con `409` si las competencias de su asignatura en la sección/trimestre aún no están confirmadas.
  - **Dirección y Secretaría Académica:** nuevos endpoints institucionales bajo `/reportes/institucional/siagie` y `/reportes/institucional/secciones/{seccion_id}/descarga` para listar estado de secciones del trimestre y descargar la sección completa (todas las áreas y competencias confirmadas). Rechaza con `409` si falta alguna competencia por confirmar en la sección y con `403` para otros roles.
  - Cada exportación reutiliza el documento si coincide `claveIdempotencia` de estado de confirmaciones, o genera en `core/excel.py` / `core/pdf.py`, sube a `core/storage.py`, persiste `exportacionDocumento` y registra `exportacionSiagie` / `exportacionActa` en `portal.accesos` (`RF29`).
- **Nota de compatibilidad de contrato:** en `openspec/specs/reportes/spec.md` la spec heredada del stub docente indicaba `400` ante cierre incompleto; los nuevos endpoints y el servicio sobre PostgreSQL estandarizan `409 Conflict` (Problem Details) para estado incompatible (`cierre incompleto` o `libreta no publicada`), manteniendo `404` cuando la entidad no existe y `403` cuando está fuera de alcance.

### 3. Arquitectura interna de `seguimiento` (`ADR-006`, `ADR-008`, `RF01`, `RF26`, `RF31`)

```text
backend/app/modules/seguimiento/
├── router.py        Endpoints estudiante, apoderado, docente y nuevos endpoints institucionales de avance por sección (RF31)
├── schemas.py       Contratos actuales + soporte de cursor en novedades y esquemas de avance por sección (RF31)
├── dependencies.py  Inyección de seguimiento.service y verificación de pertenencia / tutoría
├── service.py       Orquesta y compone lecturas de evaluacion, asistencia, matriculas, institucion y personas
├── reglas.py        Funciones puras: codificación/decodificación de cursor, cálculo de pendientes, conteo desde ultimaVisita, agregación de avance por sección
├── exceptions.py    SeccionSinAlcanceError (403), CursoNoEncontradoError (404), CursorInvalidoError (422)
├── repository.py    ÚNICO repositorio del módulo: lectura y upsert atómico de tabla ultimaVisita
└── models.py        Tabla ultimaVisita (existente)
```

- **Cero caché en servidor (`ADR-006`):** `seguimiento` no crea tablas consolidadas ni usa Redis. Todas las lecturas académicas llaman exclusivamente a `service` de los módulos inferiores:
  - `evaluacion.service`: actividades publicadas, resultados por estudiante (aprovechando `ixResultadoEstudianteEstado` e `ixActividadSeccionTrimestreEstado`), niveles trimestrales (`ixNivelTrimestreEstudianteTrimestre`), observaciones (`ixObservacionEstudianteTrimestre`) y mensajes/hilos (`ixMensajeSeccionCreadoEn`).
  - `asistencia.service`: resumen mensual/trimestral y calendario diario (`ixAsistenciaEstudianteFecha`, `ixAsistenciaSeccionFecha`).
  - `institucion.service` y `matriculas.service`: año/trimestre vigente, matrícula activa del estudiante por UUID (`matricula`), secciones, asignaturas, horarios, plana docente y tutor asignado (`seccion.tutorId`).
  - `personas.service`: nombres de estudiante, docentes y verificación de vínculos apoderado–hijo.
- **Eliminación del desfase multi-hijo (`RF01`, `DA05`):** se eliminan `_APODERADO_HIJOS_DEMO`, `"est-demo-2"` y todo dato fijo en memoria del router. Cada petición resuelve por UUID real del `estudiante_id` autenticado o vinculado al apoderado (validado por `core.pertenencia`), devolviendo el grado, sección, asignaturas, docentes, niveles, asistencia y pendientes reales de cada hijo.
- **Paginación por cursor y `ultimaVisita` (`RF26`):**
  - El historial de novedades de inicio acepta parámetros opcionales `cursor` (codificado opaco `(fechaPublicacion, id)`) y `limite` (por defecto 20, máximo 50), devolviendo `siguiente_cursor` sin duplicar ni omitir elementos entre páginas.
  - `ultimaVisita` se consulta y actualiza mediante `INSERT ... ON CONFLICT ("usuarioId", "estudianteId") DO UPDATE SET "visitadoEn" = now()` en `seguimiento/repository.py`, contando `novedades_sin_ver` únicamente sobre eventos publicados con fecha posterior a `visitadoEn`.
- **Avance, asistencia y pendientes por sección (`RF31`, `HU17`, `AC04`):**
  - Nuevos endpoints:
    - `GET /api/v1/seguimiento/secciones/avance` (lista secciones dentro del alcance del rol).
    - `GET /api/v1/seguimiento/secciones/{seccion_id}/avance` (detalle de avance de calificaciones, competencias confirmadas, resumen de asistencia y pendientes de la sección).
  - Control de acceso en `seguimiento.service`: `Dirección` y `Secretaría Académica` acceden a todas las secciones del año lectivo vigente; `Docente` accede **únicamente** a secciones donde figure como `tutorId`; cualquier otra sección o rol (`Docente` no tutor, `Auxiliar`, `Estudiante`, `Apoderado`) recibe `403` Problem Details.

### 4. Matriz completa de contratos `import-linter` (`ADR-008`, `arquitectura-inicial.md`)

Se completa `backend/pyproject.toml` para verificar automáticamente todas las reglas de `arquitectura-inicial.md` sobre los 9 módulos activos:
1. **Aislamiento de `core/`:** `app.core` no importa `app.modules` (solo excepción existente `app.core.modelos_registro -> app.modules.**`).
2. **Aislamiento de capas internas en todos los módulos:**
   - Ningún `router.py` importa `*.models` ni `*.repository`.
   - Ningún `service.py`, `reglas.py` ni `exceptions.py` de los 9 módulos importa `fastapi`.
3. **Jerarquía estricta de niveles (prohibición de ciclos e importaciones hacia arriba):**
   - Nivel 4 (`institucion`, `personas`, `identidad`, `auditoria`) no importa Niveles 1, 2 ni 3; `identidad` no importa `personas`.
   - Nivel 3 (`matriculas`) no importa Niveles 1 ni 2 (`seguimiento`, `reportes`, `evaluacion`, `asistencia`).
   - Nivel 2 (`evaluacion`, `asistencia`) no importa Nivel 1 (`seguimiento`, `reportes`), ni se importan entre sí (`evaluacion` ↔ `asistencia`).
   - Nivel 1 (`seguimiento`, `reportes`) no se importa entre sí (`seguimiento` ↔ `reportes`).
4. **Frontera de `repository` y `models` entre módulos:** ningún módulo puede importar `repository` o `models` de otro módulo (solo su `service`, `schemas` o `exceptions`).

### 5. Datos, índices y concurrencia (`ADR-007`, `ADR-010`)

- **Esquema y migraciones:** las tablas `libreta`, `exportacionDocumento` y `ultimaVisita` y los índices `(estudianteId, trimestreId)` y `(seccionId, trimestreId, estado)` ya existen desde la migración inicial; se verifica con `alembic check` si algún índice adicional de lectura para cursor o lote requiere migración incremental (en principio `ixLibretaSeccionId`, `uqLibretaEstudianteIdTrimestreId`, `uqLibretaClaveIdempotencia`, `uqExportacionDocumentoClaveIdempotencia` y `uqUltimaVisitaUsuarioIdEstudianteId` ya cubren las consultas).
- **Concurrencia e idempotencia:** las tareas de `reportes` usan `claveIdempotencia` única para tolerar reintentos de Cloud Tasks (`ADR-003`) y `ON CONFLICT DO NOTHING` / actualización atómica. `ultimaVisita` usa upsert atómico sobre `(usuarioId, estudianteId)`.
- **Pool de conexiones (`ADR-007`):** tanto el servicio API como el servicio de tareas comparten la configuración de `core/database.py` (`db_pool_size = 5`, `db_max_overflow = 5`, `pool_pre_ping = True`), manteniendo `instancias × 10` dentro del límite de Cloud SQL.

## Plan de pruebas por capa (TDD)

1. **Unitarias sin BD (`core/` y `reglas.py`):**
   - `tests/core/test_unitario_storage_y_documentos.py`: firma/verificación local en `storage.py` (TTL 900 s), generación de PDF válido con `core/pdf.py` (cabecera `%PDF`), generación de `.xlsx` verificable en memoria con `core/excel.py` (`RC06`), e idempotencia/verificación OIDC de `core/tareas.py`.
   - `tests/reportes/test_unitario_reglas_reportes.py`: construcción de `claveIdempotencia`, regla de publicación para descarga, validación de competencias completas, y nombres de archivo.
   - `tests/seguimiento/test_unitario_reglas_seguimiento.py`: codificación/decodificación de cursor, cálculo de pendientes desde actividades sin entregar, conteo de novedades posteriores a `ultimaVisita` y agregación de métricas `RF31`.
2. **Unitarias de `service.py` con dobles falsos (sin BD):**
   - `tests/reportes/test_unitario_servicio_reportes.py`: con `repository` y adapters (`storage`, `pdf`, `excel`, `tareas`) falsos y services dobles: idempotencia de lote por sección, reemisión tras reapertura (`RF30`), rechazo `409`/`404` si no publicada, exportación `Docente` vs `Dirección`/`Secretaría`, registro de eventos en logger `portal.accesos`.
   - `tests/seguimiento/test_unitario_servicio_seguimiento.py`: con `repository` falso y services dobles: composición multi-hijo para dos UUID distintos, paginación por cursor, actualización de `ultimaVisita`, y control de acceso `RF31` (`Dirección`, `Secretaría`, `Docente` tutor vs `403` fuera de alcance).
3. **Integración con PostgreSQL 16 (testcontainers) + almacenamiento local temporal:**
   - `tests/reportes/test_integracion_repositorio_reportes.py`: persistencia idempotente en `libreta` y `exportacionDocumento`, unicidad por `claveIdempotencia`, actualización tras reapertura.
   - `tests/seguimiento/test_integracion_repositorio_seguimiento.py`: upsert atómico de `ultimaVisita` por `(usuarioId, estudianteId)`.
   - `tests/reportes/test_integracion_contrato_reportes.py`: flujo HTTP end-to-end (worker interno `/api/v1/internal/tareas/...`, consulta/descarga de libreta con URL firmada y bloqueo `409`/`403`, exportación docente e institucional, captura y aserción de logs en `portal.accesos` con `caplog`).
   - `tests/seguimiento/test_integracion_contrato_seguimiento.py`: consulta multi-hijo real con dos UUID distintos, paginación por cursor, `POST .../novedades/visto` persistente, y endpoints `RF31` para `Dirección`, `Secretaría Académica`, `Docente` tutor y rechazo `403`.
4. **Verificación arquitectónica y de contrato:**
   - `lint-imports` sobre la matriz completa de 9 módulos.
   - Regeneración de `backend/openapi.json` y verificación del cliente Orval / `ruff` / `pytest`.

## Risks / Trade-offs

- **Bloqueo `RC06` (plantilla SIAGIE oficial pendiente):** el adapter `core/excel.py` genera un `.xlsx` funcional de desarrollo, pero requerirá ajustar el mapeo de hoja/celdas cuando la I.E. Mariscal Cáceres entregue un archivo real del SIAGIE. *Mitigación:* el formato queda completamente encapsulado en `core/excel.py` sin acoplar `reportes/service.py` ni el modelo de datos a coordenadas específicas.
- **Dependencias nativas de WeasyPrint en Windows / Docker:** WeasyPrint requiere librerías de sistema (Pango/Cairo) en la imagen Linux de Cloud Run y en entornos locales. *Mitigación:* inyectar el protocolo de renderizado PDF en `reportes/service.py` para pruebas unitarias rápidas y documentar las librerías de sistema requeridas en el `Dockerfile` del backend.
- **Latencia de composición en tiempo real sin Redis (`ADR-006`):** `seguimiento` ejecuta consultas compuestas sobre varios módulos por petición. *Mitigación:* consultas filtradas por índices `(estudianteId, trimestreId)` y `(seccionId, trimestreId, estado)`, paginación por cursor en novedades y validación posterior con la prueba de carga de `AC01`.
