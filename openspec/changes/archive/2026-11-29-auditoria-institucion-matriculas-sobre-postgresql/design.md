# Design

## Context

Las tablas físicas de `auditoria` (`eventoAuditoria`), `institucion` (`anioLectivo`, `trimestre`, `seccion`, `asignatura`, `competencia`, `capacidad`, `asignacionDocente`, `solicitudOperativa`) y `matriculas` (`matricula`) ya existen en PostgreSQL desde la migración `20261120_0001_esquema_inicial_mvp.py`, junto con los permisos de `portalApp` que revocan `UPDATE`, `DELETE` y `TRUNCATE` sobre `"eventoAuditoria"`.

Sin embargo, actualmente:
- `auditoria/router.py` lee de `registro_stub.py` en RAM, y `personas/service.py` sigue escribiendo sus eventos de auditoría en ese stub, rompiendo la atomicidad con la base de datos (`ADR-005`).
- `institucion/router.py` y `matriculas/router.py` leen y mutan `catalogo_stub.py` y `nomina_stub.py` en RAM e importan mutuamente sus stubs.
- `identidad/service.py` devuelve `grado_seccion`, `tutor` y `secciones_a_cargo` vacíos, y `personas/service.py` deja vacío `extra` para estudiantes.

ADR aplicables: `ADR-005` (auditoría append-only en la misma transacción y logs estructurados), `ADR-007` (pool acotado y Unit of Work por petición), `ADR-008` (capas estrictas y fronteras sin ciclos) y `ADR-010` (nombres físicos `camelCase`).

## Goals / Non-Goals

**Goals:**
- Migrar `auditoria`, `institucion` y `matriculas` a PostgreSQL respetando las capas `router → schemas → service → reglas/exceptions → repository → models`.
- Garantizar auditoría atómica dentro de la misma `Session` de SQLAlchemy tanto para `personas` como para `institucion` y `matriculas`.
- Eliminar `registro_stub.py`, `catalogo_stub.py` y `nomina_stub.py`.
- Resolver la verificación de ocupación de secciones y el enriquecimiento del perfil de sesión (`identidad`) y `extra` (`personas`) sin ciclos entre módulos (`ADR-008`).
- Aplicar bloqueo optimista en `trimestre.version`, permisos granulares para `Dirección` (`RF27`, `RF30`) y `Secretaría Académica` (`RF21`), y ampliar `semilla_desarrollo.py` y `import-linter`.

**Non-Goals:**
- Cierre de trimestre orquestado con validación de niveles y encolado de libretas (`ADR-009`, pertenece al cambio de `evaluacion`).
- Carga masiva de archivos `.xlsx` de nómina SIAGIE (`RF21` Secretaría, pertenece al portal de Secretaría / `RC06`).
- Migración a PostgreSQL de `asistencia`, `evaluacion`, `reportes` o `seguimiento`.

## Decisions

### 1. Capas estrictas y dependencias entre módulos (ADR-008)

| Ubicación | Contenido | Puede importar |
|---|---|---|
| `core/ocupacion.py` | Protocolo `OcupacionSecciones` (conteo de estudiantes matriculados por sección) y protocolo `ContextoEscolar` (`seccion_de_estudiantes`, `secciones_de_docente`), más funciones `registrar_*`/`obtener_*` | `—` |
| `core/directorio.py` | Amplía `DirectorioPersonas` con `listar_personal_activo` y `resumen_estados_cuentas` (o protocolo dedicado de resumen) para evitar cruces de Nivel 4 | `—` |
| `auditoria/` (Nivel 4) | `models.py`, `repository.py`, `exceptions.py`, `reglas.py`, `service.py` (`ServicioAuditoria`), `schemas.py`, `router.py` | `core`; `identidad.dependencies` solo en `router.py` |
| `institucion/` (Nivel 4) | `models.py`, `repository.py`, `exceptions.py`, `reglas.py`, `service.py` (`ServicioInstitucion`), `schemas.py`, `router.py` | `core` (`ocupacion`, `directorio`), `auditoria.service`; `identidad.dependencies` solo en `router.py` |
| `personas/` (Nivel 4) | `service.py` recibe `ServicioAuditoria` (en la misma `Session`) y consulta `ContextoEscolar` vía `core/` para `extra` de estudiantes | `core`, `identidad.service`, `identidad.dependencies`, `auditoria.service` |
| `identidad/` (Nivel 4) | `service.py` consulta `ContextoEscolar` vía `core/` para poblar `grado_seccion`, `tutor` y `secciones_a_cargo` | `core` |
| `matriculas/` (Nivel 3) | `models.py`, `repository.py`, `exceptions.py`, `reglas.py`, `service.py` (`ServicioMatriculas`, `OcupacionMatriculasBD`, `ContextoEscolarBD`), `schemas.py`, `router.py` | `core`, `institucion.service`, `personas.service`, `auditoria.service`; `identidad.dependencies` solo en `router.py` |
| `main.py` | Registra `DirectorioPersonasBD`, `OcupacionMatriculasBD` y `ContextoEscolarBD` al crear la app | todo |

- **Regla de no acceso cruzado a tablas:** `matriculas.repository` solo consulta y muta la tabla `matricula`; cuando `matriculas.service` necesita los datos de persona/apoderado/código SIAGIE de los estudiantes matriculados, llama a `personas.service`, y cuando necesita datos de sección o secciones hermanas del mismo grado, llama a `institucion.service`.
- **Resolución sin ciclo `institucion ↔ matriculas`:** `matriculas` (Nivel 3) depende de `institucion.service` (Nivel 4). En sentido inverso, `institucion` necesita conocer cuántos estudiantes tiene cada sección para el listado y para bloquear la eliminación de secciones con estudiantes (`RF03`); lo consulta a través de `core.ocupacion.obtener_ocupacion()`, cuya implementación (`OcupacionMatriculasBD`) vive en `matriculas/service.py` y se registra en `app/main.py` (análogo exacto a `core/directorio.py`).
- **Enriquecimiento del perfil de sesión y `extra` sin ciclo con `identidad`/`personas`:** `identidad` y `personas` están en Nivel 4 y no pueden importar `matriculas` (Nivel 3) ni `institucion`. Por eso `matriculas/service.py` implementa `ContextoEscolar` (vía `core/`), resolviendo desde `matricula` e `institucion.service` el `grado_seccion` y `tutor` de cada estudiante y las `secciones_a_cargo` de cada docente (titular, suplente o tutor). En pruebas unitarias sin registro previo, el fallback devuelve valores vacíos.
- **Catálogo de personal para `institucion`:** `institucion` necesita listar docentes y auxiliares activos y resolver sus nombres a `personal.id` al crear/editar secciones y asignaciones docentes. Lo hace a través de `core.directorio` sin importar `personas`.

### 2. Auditoría append-only en la misma transacción (`auditoria`, ADR-005, DA03)

- **Unit of Work compartido:** `ServicioAuditoria(RepositorioAuditoriaBD(sesion))` comparte la `Session` de `obtener_sesion_bd`. Su método `registrar(...)` hace `sesion.add(EventoAuditoria(...))` y `sesion.flush()`, sin ejecutar `commit()`.
- **Atomicidad:**
  - `personas/service.py`, `institucion/service.py` y `matriculas/service.py` invocan a `ServicioAuditoria.registrar(...)` dentro de sus casos de uso.
  - Si la petición completa con éxito, `obtener_sesion_bd()` confirma un único `commit()` con el cambio de negocio y el evento de auditoría.
  - Si ocurre cualquier error antes del `commit()`, `obtener_sesion_bd()` hace `rollback()` y ninguno de los dos queda persistido.
- **Mapeo de columnas físicas (`models.py`) ↔ contrato (`schemas.py`):**
  - `valorAnterior` y `valorNuevo` son `JSONB` (`dict | None`): se almacenan como `{"texto": valor}` (o metadatos estructurados cuando aplique) y `auditoria/reglas.py` los serializa a `str` (`antes`, `despues`) en `EventoAuditoriaOut`.
  - `ocurridoEn` (`DateTime(timezone=True)` en UTC) se formatea en zona horaria `America/Lima` (`fecha` como `"12 nov 2026"` y `hora` como `"07:58:12"`).
  - `ipOrigen` (`INET` nullable): `auditoria/reglas.py` valida que la IP sea IPv4/IPv6 válida antes de insertar (valores no IP como `"testclient"` o `"desconocida"` se normalizan a `None` y se muestran como `"—"` en lectura).
- **Permisos y exportación CSV (`RF18`, `RF29`):**
  - `GET /api/v1/auditoria/eventos` y `GET /api/v1/auditoria/eventos/exportar` usan `exigir_roles("administrador", "direccion")`.
  - La exportación CSV mantiene BOM UTF-8, separador `;` y encabezado `Fecha;Hora;Usuario;Rol;Evento;Entidad;Antes;Después;IP`, y registra un evento estructurado `exportacionBitacora` en el logger `portal.accesos` con usuario, rol, filtro, total de filas e IP (`RF29`, `ADR-005`).
- **Inmutabilidad física (`DA03`):** El rol operativo `portalApp` carece de `UPDATE`, `DELETE` y `TRUNCATE` sobre `"eventoAuditoria"` (migración `0001`).

### 3. Persistencia de `institucion`, concurrencia optimista y permisos de Dirección

- **Bloqueo optimista en `trimestre.version` (`RF05`, `RF27`, `RF30`):**
  - `TrimestreAdminOut` expone `id: str` (UUID) y `version: int`.
  - `TransicionTrimestreIn` acepta `version: int | None = None` (y opcionalmente en `publicar-libreta` un cuerpo opcional o lectura de versión vigente) manteniendo compatibilidad con llamadas sin versión explícita.
  - `RepositorioInstitucionBD` actualiza el trimestre con `UPDATE trimestre SET ..., version = version + 1 WHERE id = :id AND version = :version_esperada`. Si `rowcount == 0` (o si la versión enviada difiere de la actual), `ServicioInstitucion` lanza `ConflictoVersionTrimestreError` → `409 Conflict` (`Problem Details`) sin registrar auditoría.
- **Permisos de `Dirección` vs `Administrador` (`RF05`, `RF27`, `RF30`, `AC04`):**
  - `POST /api/v1/institucion/trimestres/{trimestre_id}/publicar-libreta` usa `exigir_roles("administrador", "direccion")`.
  - `POST /api/v1/institucion/trimestres/{trimestre_id}/transicion` usa `exigir_roles("administrador", "direccion")`, y `reglas.validar_permiso_transicion(rol, accion)` rechaza con `403` si `Dirección` intenta ejecutar acciones distintas a `"reabrir"` (`iniciar_evaluacion`, `cierre_preliminar`, `cerrar`), que permanecen exclusivas de `Administrador` (`RF05`).
  - Todas las demás rutas de `institucion` (`tablero-admin`, `solicitudes/.../atender`, `trimestres`, `secciones`, `asignaturas`, `asignaciones`) conservan `exigir_roles("administrador")`.
- **Tablero operativo (`tablero-admin`, `RF31`):**
  - Lee el año lectivo vigente, sus trimestres, las solicitudes operativas (`atendida ASC, creadoEn DESC`), el resumen de cuentas vía `core.directorio` y las secciones vigentes.
  - **Transición documentada:** mientras `evaluacion` no migre a PostgreSQL, `avance_secciones` lista las secciones reales del año lectivo con `100%` si el trimestre actual está `Cerrado` y `0%` en los demás estados, sin fabricar calificaciones.
- **Resolución de personal en secciones y asignaciones:**
  - Los endpoints de secciones y asignaciones aceptan el nombre completo o ID del docente/auxiliar en el contrato actual y `ServicioInstitucion` los resuelve contra `personal.id` mediante `core.directorio`, almacenando las FKs `tutorId`, `auxiliarId`, `titularId` y `suplenteId`.
  - La eliminación de sección consulta `obtener_ocupacion().contar_en_seccion(sesion, seccion_id)` y ejecuta `reglas.validar_eliminacion_seccion(cantidad)`.

### 4. Persistencia de `matriculas` y permisos de Secretaría Académica (`RF21`)

- **Consultas e índices (`matricula`):**
  - `listar_pool`: filtra `anioLectivoId = :anio_vigente` y `seccionId IS NULL`, aprovechando el índice parcial `ixMatriculaPool`.
  - `listar_por_seccion`: filtra `seccionId = :seccion_id`, aprovechando `ixMatriculaSeccionEstado`.
  - `contar_por_secciones`: agrupa por `seccionId` (`WHERE seccionId IN (...)`) para evitar consultas N+1 al listar secciones.
- **Operaciones mutadoras:**
  - `asignar_desde_pool`: valida que la matrícula esté en el pool (`seccionId IS NULL`), consulta la sección en `institucion.service`, aplica `reglas.validar_asignacion_desde_pool`, actualiza `seccionId` y `estado = "activo"`, y registra auditoría `Asignación` (`"Sin sección"` → `"<grado>.° <letra>"`).
  - `mover_estudiante`: si `seccion_destino_id == "__pool"`, limpia `seccionId = None` y guarda nota descriptiva en `observacion`, registrando `Asignación` (`"<origen>"` → `"Sin sección"`); si es otra sección, valida con `reglas.validar_movimiento_seccion`, actualiza `seccionId` y audita (`"<origen>"` → `"<destino>"`).
  - `cambiar_estado`: mapea `"Activo" | "Retirado" | "Trasladado"` a `enumEstadoMatricula` (`"activo" | "retirado" | "trasladado"`), actualiza `matricula.estado` y audita (`"<anterior>"` → `"<nuevo>"`).
- **Permisos:** los 5 endpoints de `/api/v1/matriculas/*` usan `exigir_roles("administrador", "secretariaAcademica")`.
- **Transición en ficha resumida (`ResumenEstudianteSeccionOut`):** `codigo_siagie`, `dni` y `apoderado` vienen reales desde `personas.service`, y `tutor` viene real desde `institucion.service`; `asistencia_pct`, `pendientes`, `observaciones` y `areas` devuelven valores neutros base (`100`, `0`, `0`, `[]`) hasta que migren `asistencia` y `evaluacion`.

### 5. Migración, pool, semilla e `import-linter`

- **Esquema y migraciones:** no se requieren nuevas tablas ni columnas; todas las tablas e índices (`ixAuditoriaOcurridoEnDesc`, `ixMatriculaPool`, `ixMatriculaSeccionEstado`, `ixSolicitudAtendidaCreadoEn`, etc.) ya existen en la migración `0001`.
- **Pool de conexiones (`ADR-007`):** todas las rutas usan `Depends(obtener_sesion_bd)` de `core/database.py` con el pool acotado y un único `commit()` por petición.
- **Semilla idempotente (`backend/scripts/semilla_desarrollo.py`):**
  - Mantiene las cuentas actuales y añade el personal docente/auxiliar y estudiantes de prueba necesarios para poblar de forma idempotente: año lectivo `2026` (`vigente=True`), 3 trimestres (`I` y `II` en `cerrado` con libreta publicada, `III` en `enEvaluacion`), áreas y competencias CNEB (`Primaria`, `Secundaria`, `Transversales`), secciones (`Primaria` y `Secundaria`) con tutores y auxiliares, `asignacionDocente`, `matricula` (incluyendo a `72458193` en `3.° B`, `78120046` en `1.° A` y registros en el pool `seccionId IS NULL`), `solicitudOperativa` y eventos iniciales en `eventoAuditoria` cuando la tabla está vacía.
- **Contratos `import-linter` en `backend/pyproject.toml`:**
  - `auditoria` no importa ningún otro módulo de dominio (solo `core` y, desde `router.py`, `identidad.dependencies`).
  - `institucion` no importa `matriculas`, `personas`, `evaluacion`, `asistencia`, `reportes` ni `seguimiento`.
  - `matriculas` no importa `evaluacion`, `asistencia`, `reportes`, `seguimiento` ni `repository`/`models` de `institucion`, `personas`, `auditoria` o `identidad`.
  - `service.py` y `reglas.py` de `auditoria`, `institucion` y `matriculas` no importan `fastapi` ni `router.py`.

## Plan de pruebas por capa

- **Unitarias sin BD (`reglas.py`):**
  - `tests/auditoria/test_unitario_reglas_auditoria.py`: filtro de tipo, formateo fecha/hora Lima, serialización `antes`/`despues` desde `JSONB`, validación IP para `INET`, generación de fila CSV.
  - `tests/institucion/test_unitario_reglas_trimestre.py`: permisos de transición por rol (`administrador` vs `direccion`), avance, publicación y reapertura.
  - `tests/institucion/test_unitario_reglas_catalogo.py`: secciones `A–P`, grado por nivel, eliminación con estudiantes, alertas de licencia sin suplente.
  - `tests/matriculas/test_unitario_reglas_matriculas.py`: asignación desde pool, movimiento y cambio de estado.
- **Unitarias sin BD (`service.py` con repositorios y colaboradores falsos):**
  - `tests/auditoria/test_unitario_servicio_auditoria.py`: registro, listado en orden inverso con filtro y exportación CSV con log `portal.accesos`.
  - `tests/institucion/test_unitario_servicio_institucion.py`: tablero, atender solicitud, bloqueo optimista `409` en `trimestre.version`, permisos de `Dirección` (`200` publicar/reabrir, `403` avance regular), secciones con `OcupacionSecciones` falso y asignaciones docentes con auditoría.
  - `tests/matriculas/test_unitario_servicio_matriculas.py`: pool, nómina de sección, asignar (`422` por grado), mover, retirar a `__pool`, cambio de estado, `ContextoEscolarBD` y eventos de auditoría.
  - `tests/personas/test_unitario_servicio_personas.py` y `tests/identidad/test_unitario_servicio_identidad.py`: verificar integración con `ServicioAuditoria` (en lugar del stub) y enriquecimiento de `grado_seccion`, `tutor`, `secciones_a_cargo` y `extra`.
- **Integración con PostgreSQL 16 (testcontainers + `sesion_bd`/`app_bd` en `tests/conftest.py`):**
  - `tests/auditoria/test_integracion_repositorio.py`: append-only, orden cronológico inverso, filtro y verificación con rol `portalApp` de rechazo a `UPDATE`/`DELETE` sobre `"eventoAuditoria"`.
  - `tests/auditoria/test_integracion_auditoria_admin.py`: acceso `200` (`Administrador` y `Dirección`) vs `403` (otros roles), visibilidad de mutaciones de `personas`, rollback conjunto ante error de transacción y exportación CSV con log.
  - `tests/institucion/test_integracion_repositorio.py`: `trimestre` con incremento atómico de `version`, catálogo CNEB, secciones, asignaciones y solicitudes.
  - `tests/institucion/test_integracion_institucion_admin.py` y `tests/institucion/test_integracion_catalogo_admin.py`: flujo completo de trimestres, `409` por versión obsoleta, permisos `Dirección`, bloqueo real de eliminación de sección con matrículas vía `OcupacionMatriculasBD`, asignaciones y auditoría persistida.
  - `tests/matriculas/test_integracion_repositorio.py`: consulta de pool usando `ixMatriculaPool`, nómina por sección y conteos agrupados.
  - `tests/matriculas/test_integracion_matriculas_admin.py`: permisos `Secretaría Académica` y `Administrador` (`200`) vs otros roles (`403`), ciclo completo pool → sección → mover → `__pool` → estado con auditoría persistida, y enriquecimiento real en `GET /identidad/sesion` y `GET /personas/cuentas`.
  - `tests/core/test_integracion_semilla.py`: idempotencia de `semilla_desarrollo.py` con datos completos de 2026.

## Risks / Trade-offs

- **Cambio de IDs a UUID en respuestas y rutas (`trimestre_id`, `solicitud_id`, `seccion_id`, `estudiante_id`):** *Mitigación:* actualizar `backend/openapi.json` con `backend/export_openapi.py` y verificar la compatibilidad del cliente Orval en frontend.
- **Indicadores aún pendientes de `evaluacion` y `asistencia` en `tablero-admin` y `ResumenEstudianteSeccionOut`:** *Mitigación:* exponer valores neutros/derivados del estado del trimestre sin fabricar calificaciones hasta la migración de `asistencia` y `evaluacion`.
- **Eliminación de los módulos `*_stub.py`:** *Mitigación:* verificar con búsqueda en todo `backend/` que ninguna prueba o módulo residual importe `registro_stub`, `catalogo_stub` o `nomina_stub` antes de borrarlos.
