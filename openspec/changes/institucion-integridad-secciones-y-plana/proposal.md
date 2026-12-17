# Proposal

## Why

La auditoría local del 2026-12-16 (41 casos y 6 fallas, sobre la API real con datos de la semilla) mostró que la gestión de secciones y de la plana docente acepta datos incoherentes y puede responder `500`:

- la API acepta un auxiliar o el Administrador como tutor (casos A6 y A7) y un auxiliar como docente titular (caso B3);
- permite que el mismo docente sea titular y suplente del mismo curso (caso B4);
- asigna al personal por nombre, de modo que con dos personas del mismo nombre toma la primera sin avisar;
- eliminar una sección vacía que tuvo asistencia responde `500` por una llave foránea (caso C11);
- un docente bloqueado sigue como tutor o titular sin ninguna alerta (caso E1).

La interfaz ya filtra por cargo, pero la API no, y estos datos corruptos se propagan a la asistencia, las notas y la exportación al SIAGIE.

Debe aplicarse después de `institucion-apertura-anio-y-catalogo-cneb`, cuya versión del requirement de asignación docente modifica.

## What Changes

- **Validación de cargo en la API.** El tutor debe ser personal con cargo `Docente`. El auxiliar debe tener cargo `Auxiliar` (en primaria puede quedar a cargo del tutor). El titular y el suplente deben tener cargo `Docente`. Otro caso responde `422`.
- **Titular distinto del suplente** en el mismo curso de la sección; si coinciden, `422`.
- **BREAKING (contrato de la API):** tutor, auxiliar, titular y suplente se envían por identificador de personal (`*_id`) y no por nombre. Las listas de personal disponible devuelven `{id, nombre, estado}`. El frontend se actualiza en el mismo cambio y se regenera Orval.
- **Personal no disponible.**
  - Los docentes pendientes de activación se ofrecen marcados `Pendiente de activación`, porque la estructura se arma antes de que el personal active su cuenta.
  - El personal bloqueado no se ofrece.
  - Si personal bloqueado ya está asignado, la sección y la plana muestran la alerta `Docente bloqueado` o `Auxiliar bloqueado`.
- **Eliminar una sección con historial** (asistencia, actividades, niveles, reportes o matrículas pasadas) responde `409 La sección tiene historial` en lugar de `500`, sin cambios.
- **Estudiante retirado o trasladado (seguimiento).** Conserva acceso de solo lectura a lo registrado en su sección, con el estado visible, y no recibe pendientes nuevos.
- **Asistencia tras un traslado.** Cada registro se rotula con la sección donde se tomó, no con la sección actual.

## Capabilities

### New Capabilities
- Ninguna.

### Modified Capabilities
- `institucion`:
  - el requirement de gestión de secciones agrega la validación de cargo, la referencia por identificador y el `409` por historial;
  - el requirement de asignación docente agrega la validación de cargo y de titular distinto del suplente, y la referencia por identificador;
  - nuevo requirement de alertas de personal no disponible.
- `seguimiento`: nuevo requirement de acceso del estudiante retirado o trasladado.
- `asistencia`: nuevo requirement de rotulación de registros por su sección de origen.
- `plataforma-web`: nuevo requirement del contrato por identificador de personal y su uso en el catálogo.

## Impact

- **Backend:**
  - `institucion`: `reglas.py`, `service.py` (`_resolver_personal`, `crear_seccion`, `actualizar_seccion`, `eliminar_seccion`, `listar_secciones`, `listar_asignaciones` y `actualizar_asignacion`), `schemas.py` y `repository.py`;
  - `personas`: el directorio de personal expone el estado de la cuenta;
  - `seguimiento`: cursos e inicio del estudiante;
  - `asistencia`: consulta mensual.
- **API (BREAKING):** los esquemas `SeccionCreateIn`, `SeccionUpdateIn` y `AsignacionDocenteUpdateIn` pasan a recibir `*_id`; `ListaSeccionesOut` y `ListaAsignacionesOut` devuelven el personal como objetos. No hay clientes externos; el frontend se despliega con el backend.
- **Frontend:** `pestanaSeccionesAdmin.tsx` y `pestanaAsignacionesAdmin.tsx`, y las vistas del estudiante en cursos y asistencia.
- **Base de datos:** sin migraciones.
- **Fuera de alcance:**
  - corrección de nivel o grado de una matrícula;
  - panel de `Secretaría Académica`, `Dirección` y `Auxiliar`;
  - traslados entre instituciones (RC08).
