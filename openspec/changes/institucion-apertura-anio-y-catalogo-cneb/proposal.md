# Proposal

## Why

En una base sin semilla, como staging o producción, el Administrador solo puede gestionar cuentas y ver la bitácora. Todo lo demás responde `404 No existe un año lectivo vigente configurado`: tablero, trimestres, secciones, estudiantes sin sección y el inicio de docentes y estudiantes.

La causa es que ni la API ni las migraciones crean el año lectivo, sus trimestres ni el catálogo CNEB; solo los crea la semilla de desarrollo. Esto ya figura como pendiente en `docs/08-pendientes/README.md` («Datos institucionales iniciales»).

Sin este cambio, la institución no puede empezar a usar el portal.

## What Changes

- **Apertura del año lectivo desde el portal (RF05, HU09).**
  - El `Administrador` abre un año lectivo indicando el año y las fechas de sus tres trimestres. Los trimestres nacen en `Aperturado` y el año queda como vigente.
  - Solo puede haber un año vigente. Para abrir el siguiente, todos los trimestres del año vigente deben estar `Cerrado`.
  - Las fechas de un trimestre `Aperturado` se pueden corregir, con bloqueo optimista.
  - Cada operación se registra en auditoría (RF18).
- **Estado «sin año lectivo» explícito.** Cuando no hay año vigente, las consultas de institución y matrículas responden con un Problem Details de tipo propio (`sin-anio-lectivo`). Con eso la interfaz muestra «Abrir año lectivo» en lugar de un error genérico.
- **Catálogo CNEB como dato oficial (cambia RF03).**
  - Las áreas curriculares por nivel, sus competencias con código, sus capacidades y las competencias transversales se cargan con una **migración de datos idempotente**, y quedan iguales en todos los entornos.
  - El `Administrador` ya no escribe el catálogo: lo consulta y puede **activar o desactivar áreas** que la institución no dicta. Un área inactiva no aparece en la plana docente.
  - **Bloqueo declarado:** los datos CNEB los prepara el desarrollador y **deben verificarse contra el documento oficial del MINEDU** antes de aplicar la migración.
- **Interfaz del Administrador.**
  - «Año y trimestres» muestra un formulario para abrir el año cuando no hay uno vigente y permite editar las fechas.
  - «Asignaturas y competencias» permite activar o desactivar áreas.
  - Inicio y Secciones muestran un aviso con enlace cuando falta el año.
- **Documentación.** Se ajustan RF03, el rol del Administrador en `01-Actores.md`, la línea «Catálogo» de `openspec/config.yaml` y el modelo de datos. El pendiente de `docs/08-pendientes/` se marca como completado al archivar.
- La semilla de desarrollo deja de crear el catálogo CNEB, que pasa a venir de la migración, y conserva el año 2026 de demostración.

## Capabilities

### New Capabilities
- Ninguna. Los comportamientos pertenecen a capacidades existentes.

### Modified Capabilities
- `institucion`:
  - nuevo requirement de apertura del año lectivo y edición de fechas de trimestres;
  - nuevo requirement de respuesta explícita sin año vigente;
  - el requirement del catálogo CNEB pasa a ser oficial, de solo lectura y con activación de áreas;
  - el requirement de asignación docente excluye las áreas inactivas.
- `base-de-datos`: nuevo requirement para cargar datos de referencia oficiales (CNEB) con una migración idempotente y claves únicas que lo permitan.
- `plataforma-web`: nuevo requirement de contratos OpenAPI y vistas del Administrador para abrir el año, editar fechas, activar áreas y mostrar el estado vacío.

## Impact

- **Módulo propietario:** `institucion` (router, schemas, service, reglas, repository y models).
  - `matriculas` y `seguimiento` solo propagan el nuevo tipo de error cuando falta el año; no cambian sus reglas.
- **Base de datos:**
  - columna `asignatura.activa`;
  - claves únicas para el upsert del catálogo: competencia por asignatura y código, transversal por código, y capacidad por competencia y nombre;
  - una migración de datos con el CNEB.
- **API:**
  - nuevos endpoints `POST /api/v1/institucion/anios-lectivos`, `PATCH /api/v1/institucion/trimestres/{id}/fechas` y `PATCH /api/v1/institucion/asignaturas/{id}/activa`;
  - nuevo tipo de error `sin-anio-lectivo`;
  - se regenera el cliente Orval.
- **Frontend:** `trimestresAdminVista.tsx`, `pestanaAsignaturasAdmin.tsx`, `pestanaAsignacionesAdmin.tsx`, `inicioAdminVista.tsx` y `pestanaSeccionesAdmin.tsx`.
- **Scripts:** `backend/scripts/semilla_desarrollo.py`, que deja de sembrar el CNEB.
- **Fuera de alcance:**
  - ficha y matrícula del estudiante, y vínculo apoderado-hijo (cambio `matriculas-ficha-estudiante-y-vinculos`);
  - correcciones de integridad de secciones y plana docente (cambio `institucion-integridad-secciones-y-plana`);
  - carga masiva de la nómina SIAGIE (RC06);
  - matrícula, admisión y traslados (RC08);
  - alta o edición manual de asignaturas y competencias.
