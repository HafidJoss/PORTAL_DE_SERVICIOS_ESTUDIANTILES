# Proposal

## Why

Tras migrar los módulos base y de Nivel 2/3/4 a PostgreSQL, los dos módulos de Nivel 1 (`reportes` y `seguimiento`) aún responden con datos fijos en memoria, mantienen el desfase transitorio de IDs UUID frente a `"est-demo-2"` en la vista multi-hijo de apoderados y carecen de los endpoints institucionales de exportación (`RF16`) y avance por sección (`RF31`), así como de los adaptadores reales de almacenamiento privado, PDF, Excel SIAGIE y tareas asíncronas (`ADR-002`, `ADR-003`). Este cambio cierra la migración a PostgreSQL de `reportes` y `seguimiento` con sus adaptadores de infraestructura en `core/` para completar el monolito modular de la Fase 5.

## What Changes

- **Infraestructura transversal en `backend/app/core/` (`ADR-002`, `ADR-003`):**
  - `core/storage.py`: almacenamiento privado en Cloud Storage con nombres UUID y URLs temporales firmadas por IAM (TTL de 15 minutos, `RC05`), más adaptador local verificable para desarrollo y pruebas.
  - `core/pdf.py`: renderizado de libretas de progreso y actas preliminares a PDF mediante WeasyPrint.
  - `core/excel.py`: generación de archivos `.xlsx` con `openpyxl` detrás de una interfaz aislada para la plantilla SIAGIE y actas preliminares en Excel.
  - `core/tareas.py` y endpoint interno `/api/v1/internal/tareas/...`: encolado post-commit en Cloud Tasks con verificación de token OIDC en producción y ejecutor local en desarrollo, garantizando idempotencia por `claveIdempotencia`.
- **Módulo `reportes` sobre PostgreSQL (`libreta`, `exportacionDocumento`):**
  - Generación asíncrona e idempotente por lote de sección al cierre o reapertura de trimestre (`RF15`, `RF27`, `RF30`, `ADR-009`).
  - Consulta de libretas trimestrales y situación final (`RF28`) y emisión de URL temporal firmada (15 min) únicamente cuando `libretaPublicada` es verdadero, con registro en `portal.accesos` (`RF29`, `ADR-005`).
  - Exportación de actas preliminares y plantilla Excel SIAGIE (`RF16`) diferenciando alcance: `Docente` solo sus asignaturas/secciones asignadas; `Secretaría Académica` y `Dirección` cualquier sección completa (incluidos nuevos endpoints institucionales de exportación).
- **Módulo `seguimiento` sobre PostgreSQL (`ultimaVisita` + composición sin caché en servidor, `ADR-006`):**
  - Composición directa desde los `service` de `evaluacion`, `asistencia`, `institucion`, `matriculas` y `personas`, aprovechando los índices `(estudianteId, trimestreId)` y `(seccionId, trimestreId, estado)` sin Redis ni tablas consolidadas.
  - Eliminación definitiva del desfase transitorio multi-hijo (`"est-demo-2"` vs UUID reales) en inicio, cursos y detalle de curso para apoderados (`RF01`, `DA05`).
  - Persistencia de `ultimaVisita` por `(usuarioId, estudianteId)` y paginación por cursor para novedades y flujos (`RF26`).
  - Nuevos endpoints de consulta de avance, asistencia y pendientes por sección (`RF31`, `HU17`) para `Dirección`, `Secretaría Académica` y `Docente` tutor dentro de su alcance (`AC04`).
- **Contratos arquitectónicos y cliente OpenAPI:**
  - Cierre de la matriz completa de `import-linter` en `backend/pyproject.toml` para los 9 módulos activos de `arquitectura-inicial.md`.
  - Regeneración del esquema `backend/openapi.json` y del cliente TypeScript con Orval si cambian los contratos.

## Bloqueo Contractual Declarado (`RC06`)

Se declara explícitamente como bloqueo contractual que **el mapeo exacto de hojas y celdas de la plantilla oficial `.xlsx` del SIAGIE (`RC06`) depende de obtener una plantilla real exportada por el SIAGIE de la I.E. Mariscal Cáceres**; este cambio aísla el formato detrás del adapter `core/excel.py` con una plantilla de desarrollo verificable sin inventar coordenadas oficiales definitivas hasta recibir el archivo real.

## Capabilities

### New Capabilities
<!-- Ninguna. -->

### Modified Capabilities
- `reportes`: se agregan los requisitos de generación asíncrona e idempotente de libretas PDF con almacenamiento privado firmado, reemisión tras reapertura (`RF30`), exportación institucional de actas y plantilla SIAGIE según alcance de rol (`RF16`, `RC06`) y registro de descargas en `portal.accesos` (`RF29`).
- `seguimiento`: se agregan los requisitos de composición real multi-hijo sin caché en servidor con paginación por cursor y persistencia de `ultimaVisita` (`RF01`, `RF26`, `ADR-006`), y de consulta de avance, asistencia y pendientes por sección para Dirección, Secretaría Académica y tutores (`RF31`, `HU17`).

## Impact

- **Trazabilidad:**
  - **Requisitos funcionales:** `RF01`, `RF15`, `RF16`, `RF18`, `RF26`, `RF27`, `RF28`, `RF29`, `RF30`, `RF31`.
  - **Historias de usuario:** `HU01`, `HU06`, `HU07`, `HU10`, `HU12`, `HU16`, `HU17`.
  - **Atributos de calidad y drivers:** `AC01`, `AC02`, `AC04`, `DA01`, `DA02`, `DA05`, `DA06`.
  - **Decisiones arquitectónicas:** `ADR-002`, `ADR-003`, `ADR-005`, `ADR-006`, `ADR-008`, `ADR-009`.
- **Módulos propietarios:** `reportes` y `seguimiento` (Nivel 1), más infraestructura transversal en `backend/app/core/` (`storage.py`, `pdf.py`, `excel.py`, `tareas.py`). Consumen `service` de `evaluacion`, `asistencia`, `matriculas`, `institucion`, `personas` y `auditoria` conforme a `arquitectura-inicial.md`.
- **Dependencias nuevas (backend):** `weasyprint`, `openpyxl`, `google-cloud-storage`, `google-cloud-tasks` (y librerías del sistema en el contenedor Docker para WeasyPrint cuando aplique).
- **Fuera de alcance (`RC08`):**
  - Integración directa por API con SIAGIE (`RC06`).
  - Caché en servidor con Redis / Memorystore (`ADR-006`).
  - Subida de documentos probatorios o reportes administrativos pospuestos (`RF17`: expedientes, estadísticas de vacantes y alumnos no evaluados por admisión).
  - Vistas UI de Dirección y Secretaría Académica en el frontend.
