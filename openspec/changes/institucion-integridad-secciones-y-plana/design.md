# Design

## Context

Ver `proposal.md` (Why). Hallazgos y su causa en el código:

| Caso | Causa observada |
|---|---|
| A6, A7, B3 | `ServicioInstitucion._resolver_personal` (`backend/app/modules/institucion/service.py`) busca en todo `listar_personal_activo` sin filtrar por cargo. La interfaz filtra, pero la API no. |
| B4 | `actualizar_asignacion` no compara al titular con el suplente. |
| Homónimos | `_resolver_personal` acepta UUID o nombre, y la interfaz envía nombres porque `ListaSeccionesOut.docentes_disponibles` y `ListaAsignacionesOut.docentes_disponibles` son `list[str]`. |
| C11 | `eliminar_seccion` solo cuenta matrículas (`contar_en_seccion`). `registroAsistencia`, `actividad`, `nivelTrimestre`, `mensaje`, `libreta` y `exportacion` tienen llave foránea a `seccion` sin `ondelete`, y el `IntegrityError` llega como `500`. |
| E1 y pendientes | `PersonalActivo` (`backend/app/core/directorio.py`) no lleva el estado de la cuenta. El directorio devuelve el personal con `personal.activo`, sin mirar si la cuenta está `pendiente` o `bloqueada`. |
| C8c | Los cursos del estudiante se calculan aunque la matrícula esté `retirado`, y `grado_seccion` queda vacío. |
| C7b | `obtener_asistencia_mensual` rotula todo el mes con la sección actual del contexto escolar. |

ADR aplicables: ADR-005 (auditoría), ADR-008 (capas y llamadas solo entre services) y ADR-004 (permisos). Este cambio se aplica después de `institucion-apertura-anio-y-catalogo-cneb` y parte de su versión del requirement de asignación.

## Goals / Non-Goals

**Goals:**
- Que la API sea la autoridad sobre la coherencia de cargo y de titular/suplente, y que ningún caso de la auditoría responda `500`.
- Contrato inequívoco por identificador.

**Non-Goals:**
- Reasignación automática del personal bloqueado.
- Borrado en cascada de secciones con historial.
- Cambio de nivel o grado de una matrícula.

## Decisions

### 1. Reglas puras en `institucion/reglas.py`
- `validar_cargo(campo, cargo, permitido)`: el tutor requiere `docente`; el auxiliar requiere `auxiliar`, o vacío en `Primaria` para que quede a cargo del tutor; el titular y el suplente requieren `docente`. Si no se cumple, lanza `DatosCatalogoInvalidosError` (422) con el campo y el cargo requerido.
- `validar_titular_distinto_suplente(titular_id, suplente_id)`: si coinciden, 422.
- `calcular_alerta_asignacion` y la alerta de sección incorporan el estado `bloqueada` (`Docente bloqueado`, `Tutor(a) bloqueado`), con prioridad sobre las alertas actuales.

### 2. Resolución de personal solo por identificador
`_resolver_personal` deja de buscar por nombre y acepta solo `personal_id` (UUID) o vacío. Un identificador inexistente o bloqueado responde 422.

Los esquemas de entrada cambian a `tutor_id`, `auxiliar_id`, `titular_id` y `suplente_id`, opcionales en `PATCH`; un valor nulo explícito significa «sin asignar». Se retira `_normalizar_nombre_personal`.

**Alternativa descartada:** aceptar nombre e identificador durante una transición. No hay clientes externos y el frontend se despliega junto con el backend; mantener los nombres conservaría el error de los homónimos.

### 3. Estado de cuenta en el directorio de personal
- `PersonalActivo` suma `estado_cuenta` (`activa`, `pendiente` o `bloqueada`) y `documento`.
- `DirectorioPersonasBD.listar_personal_activo` lo obtiene con un join a la cuenta en la misma consulta, sin N+1. El método del repository de `personas` ya une `personal` con `persona`; se agrega el estado del usuario a través de la operación de identidad que `personas` ya usa (`resumen_cuentas`).
- `institucion`:
  - ofrece como disponibles al personal en `activa` y `pendiente`, como objetos `PersonalDisponibleOut {id, nombre, documento_enmascarado, estado}`;
  - excluye al personal `bloqueada`;
  - para el personal ya asignado, calcula las alertas.

El documento enmascarado (por ejemplo `****8836`) es lo que distingue a los homónimos en la interfaz sin exponer el DNI completo.

### 4. Eliminación de secciones con historial
`RepositorioInstitucionBD.eliminar_seccion` ejecuta el borrado de asignaciones y de la sección dentro de `sesion.begin_nested()` (savepoint) y captura `IntegrityError` de llave foránea. El service lo traduce a `SeccionConHistorialError` (409, tipo `conflicto-estado`) y no audita.

**Por qué no consultar las tablas de otros módulos:** `institucion` no puede leer las tablas de `asistencia`, `evaluacion` ni `reportes` (ADR-008). Pedir a cada service un «tiene registros en la sección» agregaría tres dependencias hacia arriba, que serían ciclos. La llave foránea ya es la fuente de verdad y el savepoint deja la transacción usable.

### 5. Estudiante retirado o trasladado (`seguimiento`)
- El contexto escolar (`core/ocupacion.ContextoEstudiante`) ya trae la sección y la matrícula. Se agrega `estado_matricula` y se conserva la sección aunque el estado no sea `activo`. Hoy `matriculas` solo devuelve contexto para matrículas activas, y esa consulta se amplía a cualquier estado con sección.
- `seguimiento` expone `estado_escolar` en el inicio y en los cursos.
- Si el estado no es `activo`, filtra las actividades publicadas después de la fecha del cambio de estado. Esa fecha se toma de `matricula.actualizadoEn`; si no es confiable, se usa la del evento de auditoría.

**Decisión:** la fecha de corte es `matricula.actualizadoEn` del cambio de estado. Es suficiente porque la matrícula no se vuelve a editar después del retiro. Si se reactiva, el corte desaparece.

### 6. Asistencia por sección de origen
`obtener_asistencia_mensual` ya lee los registros con `seccionId`. Cada día del calendario suma `seccion` con el nombre de su sección, resuelto con `institucion.obtener_info_secciones_por_ids` en una sola llamada. El encabezado sigue mostrando la sección vigente y los indicadores no cambian.

### 7. Frontend
- `pestanaSeccionesAdmin.tsx` y `pestanaAsignacionesAdmin.tsx`: los `select` usan `id` como valor y muestran `nombre`, más el DNI enmascarado si hay homónimos y la insignia `Pendiente de activación`. Muestran las alertas nuevas y el `409` por historial.
- Las vistas del estudiante en cursos e inicio muestran la insignia `Retirado` o `Trasladado`.
- La asistencia muestra la sección del día cuando difiere de la vigente.
- Se regenera Orval.

### 8. Dependencias
No hay dependencias nuevas entre módulos:
- `asistencia` → `institucion.service` ya existe;
- `seguimiento` lee de `core/ocupacion`;
- `personas` → `identidad` ya existe.

Se verifica con import-linter.

## Risks / Trade-offs

- **[Datos ya incoherentes en bases existentes, como un auxiliar de tutor]** → La validación aplica solo al crear o modificar. Las consultas muestran una alerta `Cargo no corresponde` cuando el personal asignado no tiene el cargo requerido, para que el Administrador lo corrija. En staging no hay datos de catálogo todavía.
- **[El savepoint oculta otros errores de integridad]** → Solo se traducen las violaciones de llave foránea (SQLSTATE `23503`). El resto se relanza.
- **[Cambio de contrato rompe una pestaña abierta con el frontend anterior]** → Backend y frontend se despliegan juntos. Una pestaña desactualizada recibe `422` y la recarga lo resuelve; se acepta.

## Migration Plan

- Sin migraciones.
- Desplegar junto con el frontend regenerado, después de los cambios 1 y 2.
- **Rollback:** revertir ambas versiones a la vez.
