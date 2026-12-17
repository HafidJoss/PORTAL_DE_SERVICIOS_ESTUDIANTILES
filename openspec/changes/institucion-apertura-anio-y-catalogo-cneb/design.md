# Design

## Context

Ver `proposal.md` (Why). Estado actual observado en el código:

- **Lectura del año, pero no creación.** `institucion` lee el año vigente con `ServicioInstitucion.obtener_anio_vigente` (`backend/app/modules/institucion/service.py`), que lanza `RecursoInstitucionNoEncontradoError` (404, tipo `no-encontrado`) si falta. `matriculas` lanza su propio `MatriculaNoEncontradaError` con el mismo texto (`matriculas/service.py`, `_anio_vigente_o_falla`). Ningún endpoint crea `anioLectivo`, `trimestre`, `asignatura`, `competencia` ni `capacidad`: solo `backend/scripts/semilla_desarrollo.py`, que se niega a ejecutarse fuera de bases locales.
- **Restricciones del esquema.** `anioLectivo.anio` es único y está acotado entre 2020 y 2100, pero nada impide dos años vigentes a la vez. `trimestre` tiene una restricción única (`anioLectivoId`, `numero`) y la columna `version`. `competencia` y `capacidad` no tienen claves únicas, así que hoy no se puede hacer upsert. `asignatura` tiene una restricción única (`nombre`, `nivel`) y no tiene estado activo.
- **Base de staging.** Solo tiene las migraciones `0001` y `0002`, sin semilla. La base local, en cambio, ya contiene un subconjunto de 3 áreas CNEB con códigos propios (`M1`, `C1`, `PS1`, `CT1`).
- **Tipos de auditoría.** Los admitidos son los de `auditoria/reglas.py` (`TIPOS_EVENTO_AUDITORIA`). Se usa `Estado` para la apertura del año, las fechas y la activación de áreas.

ADR aplicables:
- ADR-001: migraciones Code-First con `upgrade` y `downgrade`.
- ADR-004: permisos por rol con `exigir_roles`.
- ADR-005: auditoría append-only desde el service, en la misma transacción.
- ADR-008: capas estrictas y llamadas service → service sin ciclos.
- ADR-010: nombres físicos en camelCase.

## Goals / Non-Goals

**Goals:**
- Un entorno recién migrado tiene el catálogo CNEB completo, y el Administrador puede dejarlo operativo solo desde la interfaz (abrir el año y luego crear secciones).
- Un tipo de problema único (`sin-anio-lectivo`) que el frontend reconoce sin comparar textos.
- La migración de datos es idempotente sobre bases que ya tienen el subconjunto de la semilla.

**Non-Goals:**
- Cierre o archivado del año lectivo. El año anterior solo deja de ser vigente; su estado lo siguen dando sus trimestres.
- Edición del texto de competencias o capacidades desde la interfaz.
- Cambios de estado de trimestres. Las transiciones y la reapertura existentes no cambian.

## Decisions

### 1. Endpoints y esquemas (capa de presentación de `institucion`)
| Operación | Entrada | Salida |
|---|---|---|
| `POST /api/v1/institucion/anios-lectivos` | `AnioLectivoCreateIn {anio, trimestres: [{numero, fecha_inicio, fecha_fin}] × 3}` | `201` con `ListaTrimestresOut` |
| `PATCH /api/v1/institucion/trimestres/{id}/fechas` | `FechasTrimestreIn {fecha_inicio, fecha_fin, version}` | `TrimestreAdminOut` |
| `PATCH /api/v1/institucion/asignaturas/{id}/activa` | `EstadoAsignaturaIn {activa}` | `AsignaturaCatalogoOut` |

- Las tres operaciones usan `exigir_roles("administrador")`.
- Los nombres de los trimestres los fija el sistema («I Trimestre», «II Trimestre», «III Trimestre»), por coherencia con los reportes y la libreta. Las fechas del año se derivan del inicio del I y el fin del III.
- `AsignaturaCatalogoOut` suma `id` y `activa`. Es un cambio aditivo y no rompe el cliente.

**Alternativa descartada:** un endpoint genérico de CRUD de años. Abrir un año es una operación de negocio con reglas propias; un CRUD invitaría a ediciones que rompen el ciclo de trimestres.

### 2. Reglas puras en `institucion/reglas.py`
- `validar_trimestres_nuevos(anio, trimestres)`: exige exactamente 3 trimestres con números 1, 2 y 3, inicio anterior al fin, orden I < II < III sin solaparse y todas las fechas dentro del año calendario. Si algo falla, lanza `DatosCatalogoInvalidosError` (422) indicando el trimestre.
- `validar_apertura_anio(anio_nuevo, anio_vigente, estados_vigente)`:
  - año igual a uno existente: `AnioLectivoDuplicadoError` (409);
  - año anterior al vigente: 422;
  - año vigente con algún trimestre que no está `cerrado`: `TransicionTrimestreInvalidaError` (409).
- `validar_edicion_fechas(trimestre, otros, anio)`: solo para trimestres `aperturado` (si no, 409) y sin solaparse con los otros (422).
- `validar_desactivacion_area(asignaciones_vigentes)`: si hay asignaciones en el año vigente, 409 con las secciones.

**Por qué funciones puras:** son el núcleo del requisito y así se prueban sin base de datos, que es la regla del proyecto.

### 3. Service y repository
- `ServicioInstitucion.abrir_anio_lectivo(actor, datos, ip)`:
  1. valida con las reglas;
  2. pone en `false` el año vigente previo;
  3. crea el año y sus 3 trimestres en `aperturado`;
  4. audita (`Estado`, `Año lectivo AAAA`, `—` → `Aperturado con 3 trimestres`).

  Todo ocurre en una transacción, con un único commit en la dependencia de sesión.
- `actualizar_fechas_trimestre` reutiliza `_resolver_version_esperada` y `actualizar_trimestre_optimista` del repositorio (ya existe para las transiciones).
- `cambiar_estado_asignatura` consulta las asignaciones del año vigente y audita.
- Repositorio, métodos nuevos: `crear_anio_lectivo`, `crear_trimestres`, `desmarcar_anio_vigente`, `listar_asignaciones_por_asignatura(anio_id, asignatura_id)` y `actualizar_asignatura`.
- `listar_asignaturas` acepta `solo_activas`:
  - la plana docente y `_resolver_asignatura` usan solo las activas;
  - el catálogo usa todas.

### 4. Tipo de problema «sin año lectivo»
- Se agrega `TIPO_SIN_ANIO_LECTIVO = ".../problemas/sin-anio-lectivo"` en `backend/app/core/` (junto a la base de tipos de problema).
- `institucion/exceptions.py` define `SinAnioLectivoVigenteError(RecursoInstitucionNoEncontradoError)` con ese tipo. Así, quien ya captura el 404 genérico sigue funcionando.
- `obtener_anio_vigente` pasa a lanzar esa excepción.
- `matriculas/exceptions.py` define `MatriculaSinAnioLectivoError` con el mismo tipo, y `_anio_vigente_o_falla` la usa.

`matriculas` no importa excepciones de `institucion`. Solo comparte la constante de `core`, lo que respeta ADR-008.

**Alternativa descartada:** devolver `200` con una lista vacía. Ocultaría la causa y obligaría a cada vista a adivinarla.

### 5. Catálogo CNEB: datos, claves y migraciones
- **Datos.** `backend/migrations/datos/cneb_2016.py` contiene estructuras inmutables (tuplas):
  - áreas por nivel, con su orden;
  - competencias con código `C<n>`, donde `n` es el número oficial de la competencia en el CNEB (1 a 31);
  - capacidades en orden;
  - las transversales `C28` y `C29`.

  Usar el número oficial como código lo vuelve estable, legible en el Excel del SIAGIE y único por área.
- **Migración `0003_asignatura_activa_y_claves_catalogo` (esquema):**
  - `asignatura.activa boolean not null default true`;
  - `uqCompetenciaAsignaturaIdCodigo` (`asignaturaId`, `codigo`);
  - índice único parcial `ixCompetenciaTransversalCodigo` (`codigo`) donde `esTransversal`;
  - `uqCapacidadCompetenciaIdNombre`;
  - índice único parcial `ixAnioLectivoVigente` sobre `vigente` donde `vigente`, para que la base garantice un solo año vigente aunque dos peticiones lleguen a la vez.

  Antes de crear las claves únicas, la migración verifica que no haya duplicados y, si los hay, falla con un mensaje claro.
- **Migración `0004_datos_catalogo_cneb` (datos):** upsert con SQL parametrizado sobre `op.get_bind()`:
  - las áreas se emparejan por (`nombre`, `nivel`);
  - las competencias, por (`asignaturaId`, `codigo`); si no hay coincidencia, por nombre normalizado dentro del área, actualizando el código (así se adopta el subconjunto de la semilla sin duplicarlo ni cambiar sus `id`);
  - las capacidades, por (`competenciaId`, nombre normalizado).

  El `downgrade` borra solo los elementos de esos códigos y nombres que no estén referenciados por `asignacionDocente`, `actividad`, `nivelTrimestre` ni `criterioSesion`/`capacidad` en uso.
- **Semilla.** `semilla_desarrollo.py` deja de sembrar el CNEB (se retira `_asegurar_catalogo_cneb` y `AREAS_CNEB_DEMO`) y solo busca las áreas por nombre. Las áreas que usa (`Matemática`, `Comunicación` y `Personal Social`) existen en el catálogo oficial.

**Por qué migración y no un script aparte:** el job `migrar` de Cloud Run ya corre en cada despliegue. Un script aparte sería un paso manual más, fácil de olvidar.

### 6. Frontend (`frontend/src/features/institucion/`)
- `componentes/estadoSinAnioLectivo.tsx` detecta `error.type` terminado en `/sin-anio-lectivo` en los errores de TanStack Query y muestra el aviso con enlace a `/trimestres`.
- `vistas/trimestresAdminVista.tsx`: el formulario de apertura sugiere el año calendario actual y fechas por defecto editables; también ofrece la acción `Editar fechas` solo en trimestres `Aperturado`.
- `componentes/pestanaAsignaturasAdmin.tsx`: un interruptor `Activa` por área, que muestra el `409` en línea.
- El cliente Orval se regenera desde `backend/openapi.json` con `export_openapi.py` y no se edita a mano.

### 7. Dependencias entre módulos
- `matriculas` → `institucion.service` ya existe.
- `seguimiento` → `institucion.service` ya existe.
- No se agregan dependencias ni ciclos. `core` gana una constante, sin lógica. Se verifica con import-linter.

### 8. Documentación en el mismo cambio
- RF03 en `docs/01-analisis-de-sistema/03-Requisitos-funcionales.md`: el catálogo es oficial, se carga por el sistema y el Administrador lo consulta y activa áreas.
- El rol del Administrador en `01-Actores.md`.
- La línea «Catálogo» de `openspec/config.yaml`.
- `asignatura.activa` y las claves nuevas en `docs/03-diseno-de-software/04-modelo-de-datos.md`.
- El pendiente de `docs/08-pendientes/README.md` se marca **Completado** al archivar.

## Risks / Trade-offs

- **[Datos CNEB incorrectos o incompletos]** → El archivo de datos va separado y la tarea de verificación por el usuario contra el documento oficial del MINEDU es bloqueante: la migración `0004` no se aplica en staging hasta esa verificación. Una corrección posterior entra con una migración nueva, porque el upsert es idempotente.
- **[Duplicados en bases existentes impiden crear las claves únicas]** → `0003` detecta y reporta los duplicados antes de crearlas. En staging no hay datos de catálogo y en local la semilla no genera duplicados.
- **[Dos administradores abren el año a la vez]** → El índice único parcial `ixAnioLectivoVigente` y la restricción única de `anio` hacen que la segunda petición falle. El service traduce `IntegrityError` a 409.
- **[Un año abierto con fechas erróneas]** → Se pueden corregir mientras el trimestre esté `Aperturado`. Después, cambiarlas requiere el flujo de estados existente; no se agrega un borrado de años.
- **[Desactivar un área con historial de años anteriores]** → Solo se bloquea si hay asignaciones en el año vigente. El historial no se toca porque desactivar no borra nada.

## Migration Plan

1. Aplicar el cambio con TDD en `dev` y verificar en la base local, sobre la semilla existente, que `0003` y `0004` no duplican y que `downgrade`/`upgrade` funcionan.
2. Probar en una base local vacía (equivalente a staging): migrar, abrir el año desde la interfaz, crear una sección y asignar un titular.
3. **Despliegue.** Al llegar a `main`, el job `migrar` aplica `0003` y `0004` antes del nuevo `portal-api`. Luego el Administrador de staging abre el año 2026 desde «Año y trimestres».
4. **Rollback.**
   - `alembic downgrade 0002` revierte la carga (conserva lo referenciado) y quita la columna y las claves.
   - La versión anterior de la API sigue funcionando, porque los campos nuevos son aditivos.

## Open Questions

- Fechas sugeridas por defecto en el formulario de apertura: se proponen las del calendario escolar MINEDU del año. El Administrador siempre puede editarlas, así que no afecta las specs.
