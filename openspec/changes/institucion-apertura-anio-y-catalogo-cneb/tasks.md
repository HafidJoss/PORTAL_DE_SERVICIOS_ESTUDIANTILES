# Tasks

## 1. Datos CNEB oficiales (bloqueante)

- [x] 1.1 Crear `backend/migrations/datos/cneb_2016.py` con estructuras inmutables (tuplas):
  - áreas de `primaria` y `secundaria` en orden;
  - competencias con código `C<n>` (número oficial 1–31);
  - capacidades en orden;
  - transversales `C28` y `C29`.

  Agregar `backend/tests/core/test_unitario_datos_cneb.py`, que verifica que no haya áreas, códigos por área ni capacidades por competencia duplicados, y que toda competencia no transversal tenga área. Verificación: la prueba pasa.
- [ ] 1.2 **[Bloqueante, usuario]** El usuario revisa `cneb_2016.py` contra el documento oficial del CNEB (MINEDU) y confirma o corrige áreas, códigos, competencias y capacidades. Verificación: confirmación escrita del usuario en la conversación o en la PR. No aplicar la migración del grupo 3 en staging sin este paso.

## 2. Reglas puras de institución

- [x] 2.1 **[Rojo]** En `backend/tests/institucion/test_unitario_reglas_trimestre.py`, agregar casos de `validar_trimestres_nuevos`:
  - tres trimestres válidos;
  - cantidad distinta de 3;
  - números repetidos;
  - fin anterior o igual al inicio;
  - solapamiento I/II y II/III;
  - fecha fuera del año.

  Agregar casos de `validar_apertura_anio`: primer año, año duplicado (409), año anterior (422), vigente con trimestres sin cerrar (409) y vigente totalmente cerrado. Verificación: las pruebas fallan.
- [x] 2.2 **[Verde]** Implementar ambas funciones en `institucion/reglas.py` y las excepciones `AnioLectivoDuplicadoError` y `SinAnioLectivoVigenteError` (con la constante `TIPO_SIN_ANIO_LECTIVO` en `app/core/`) en `institucion/exceptions.py`. Refactor. Verificación: las pruebas del 2.1 pasan.
- [x] 2.3 **[Rojo]** Agregar casos de `validar_edicion_fechas` (solo `aperturado`, solapamiento con los otros dos, fuera del año) y, en `test_unitario_reglas_catalogo.py`, casos de `validar_desactivacion_area` (sin asignaciones o con asignaciones en el año vigente). Verificación: las pruebas fallan.
- [x] 2.4 **[Verde]** Implementar las dos funciones y refactor. Verificación: `pytest tests/institucion -k reglas` pasa.

## 3. Esquema y migraciones

- [x] 3.1 Agregar `activa` a `Asignatura` y las claves en `institucion/models.py`:
  - `uqCompetenciaAsignaturaIdCodigo`;
  - el índice único parcial `ixCompetenciaTransversalCodigo`;
  - `uqCapacidadCompetenciaIdNombre`;
  - el índice único parcial `ixAnioLectivoVigente`.

  Generar `0003_asignatura_activa_y_claves_catalogo` con verificación previa de duplicados y un `downgrade` completo. Verificación: `alembic upgrade head`, `alembic check` sin diferencias, `downgrade 0002` y `upgrade head` en PostgreSQL de prueba.
- [x] 3.2 **[Rojo]** `backend/tests/core/test_integracion_migracion_cneb.py`:
  - una base limpia queda con el catálogo completo y las áreas activas;
  - una base con el subconjunto de la semilla no duplica nada y conserva los `id`;
  - las claves únicas rechazan duplicados;
  - el `downgrade` conserva una competencia referenciada por una actividad.

  Verificación: las pruebas fallan.
- [x] 3.3 **[Verde]** Escribir `0004_datos_catalogo_cneb`, con upsert parametrizado desde `migrations/datos/cneb_2016.py` y emparejamiento por nombre normalizado para adoptar los códigos de la semilla. Refactor. Verificación: las pruebas del 3.2 pasan.
- [x] 3.4 Quitar `_asegurar_catalogo_cneb` y `AREAS_CNEB_DEMO` de `backend/scripts/semilla_desarrollo.py`, que pasa a buscar las áreas por nombre. Ajustar `tests/test_integracion_semilla_desarrollo.py`. Verificación: esa prueba pasa y `.\scripts\bd.ps1 sembrar` funciona en la base local.
- [x] 3.5 Actualizar `docs/03-diseno-de-software/04-modelo-de-datos.md` (`asignatura.activa`, claves únicas e índice de año vigente). Verificación: el documento menciona las cuatro claves nuevas. Normalizar a CRLF.

## 4. Service y repository de institución

- [x] 4.1 **[Rojo]** En `test_unitario_servicio_institucion.py`, con repository falso, agregar casos de `abrir_anio_lectivo`:
  - crea el año y 3 trimestres `aperturado`;
  - desmarca el vigente anterior;
  - registra un evento de auditoría `Estado` con el actor, la IP y los valores;
  - propaga 409 o 422 desde las reglas sin auditar.

  Verificación: las pruebas fallan.
- [x] 4.2 **[Verde]** Implementar `ServicioInstitucion.abrir_anio_lectivo` y los métodos de repositorio `crear_anio_lectivo`, `crear_trimestres` y `desmarcar_anio_vigente`, traduciendo `IntegrityError` a 409. Verificación: las pruebas del 4.1 pasan.
- [x] 4.3 **[Rojo]** Agregar casos de `actualizar_fechas_trimestre` (correcto con auditoría, conflicto de versión 409, trimestre no aperturado 409) y de `cambiar_estado_asignatura` (desactivar o activar con auditoría, 409 con asignaciones). Verificar que `obtener_anio_vigente` lanza `SinAnioLectivoVigenteError`. Verificación: las pruebas fallan.
- [x] 4.4 **[Verde]** Implementar ambos métodos reutilizando `_resolver_version_esperada` y `actualizar_trimestre_optimista`, más `listar_asignaturas(solo_activas=...)`. La plana docente y `_resolver_asignatura` usan solo las activas. Refactor. Verificación: las pruebas del 4.3 pasan.
- [x] 4.5 **[Rojo + Verde]** En `test_integracion_repositorio.py`, con PostgreSQL: dos aperturas concurrentes, donde la segunda falla por `ixAnioLectivoVigente`; edición optimista de fechas; y filtro `solo_activas`. Verificación: las pruebas pasan.
- [x] 4.6 **[Rojo + Verde]** En `matriculas`, `MatriculaSinAnioLectivoError` con `TIPO_SIN_ANIO_LECTIVO` en `_anio_vigente_o_falla`. Agregar un caso a `tests/matriculas/test_unitario_servicio_matriculas.py`. Verificación: la prueba pasa.
- [x] 4.7 Cierre del grupo: `pytest` y `lint-imports`, sin ciclos nuevos. Verificación: ambos terminan en verde.

## 5. Router, esquemas y contrato

- [x] 5.1 **[Rojo]** En `tests/institucion/test_integracion_institucion_admin.py`, escenarios de apertura de la spec:
  - `201` con el primer año;
  - año nuevo con el vigente cerrado;
  - `409` con trimestres sin cerrar;
  - `409` por duplicado y `422` por año anterior;
  - `422` por fechas inválidas;
  - `403` para los otros roles.

  Verificación: las pruebas fallan.
- [x] 5.2 **[Rojo]** Prueba de auditoría de `POST /anios-lectivos`: evento `Estado` con fecha, hora, usuario, rol, IP y valores. Verificación: la prueba falla.
- [x] 5.3 **[Verde]** Agregar `AnioLectivoCreateIn` en `schemas.py` y `POST /api/v1/institucion/anios-lectivos` en `router.py`. Verificación: las pruebas del 5.1 y el 5.2 pasan.
- [x] 5.4 **[Rojo]** Escenarios de `PATCH /trimestres/{id}/fechas` (correcto, no aperturado 409, solapamiento 422, versión 409, 403) y su prueba de auditoría. Verificación: las pruebas fallan.
- [x] 5.5 **[Verde]** `FechasTrimestreIn` y el endpoint. Verificación: las pruebas del 5.4 pasan.
- [x] 5.6 **[Rojo]** En `test_integracion_catalogo_admin.py`:
  - escenarios de `PATCH /asignaturas/{id}/activa` (desactivar, 409 con asignaciones, reactivar, 403) y su prueba de auditoría;
  - el catálogo expone `id` y `activa`;
  - la plana omite las áreas inactivas y la asignación en un área inactiva da 422;
  - una base solo migrada devuelve el catálogo oficial.

  Verificación: las pruebas fallan.
- [x] 5.7 **[Verde]** `EstadoAsignaturaIn`, el endpoint y los campos nuevos en `AsignaturaCatalogoOut`. Verificación: las pruebas del 5.6 pasan.
- [x] 5.8 **[Rojo + Verde]** Escenarios sin año vigente: el tablero, los trimestres, las secciones y `sin-seccion` devuelven `404` con el tipo `sin-anio-lectivo`, y una sección inexistente con año vigente devuelve `no-encontrado`. Verificación: las pruebas pasan.
- [x] 5.9 Regenerar `backend/openapi.json` con `export_openapi.py` y el cliente Orval del frontend. Agregar la prueba de contrato que verifica las tres rutas nuevas en el esquema. Verificación: `npm run build` compila y la prueba de contrato pasa.
- [x] 5.10 Cierre del grupo: `pytest`, `ruff check` y `lint-imports`. Verificación: todo en verde.

## 6. Frontend del Administrador

- [x] 6.1 **[Rojo]** `frontend/src/features/institucion/pruebas/testComponenteEstadoSinAnioLectivo.test.tsx`: con un error de tipo `sin-anio-lectivo` muestra el aviso y el enlace a `/trimestres`, y con otros errores no se muestra. Verificación: la prueba falla.
- [x] 6.2 **[Verde]** Crear `componentes/estadoSinAnioLectivo.tsx` y usarlo en `inicioAdminVista.tsx` y `pestanaSeccionesAdmin.tsx`. Verificación: la prueba del 6.1 pasa.
- [x] 6.3 **[Rojo]** `pruebas/testIntegracionAperturaAnioVista.test.tsx`:
  - sin año, `/trimestres` muestra el formulario;
  - al confirmar muestra 3 trimestres `Aperturado`;
  - un `422` se muestra junto al trimestre y conserva los datos.

  Verificación: la prueba falla.
- [x] 6.4 **[Verde]** Formulario «Abrir año lectivo» en `trimestresAdminVista.tsx`. Verificación: la prueba del 6.3 pasa.
- [x] 6.5 **[Rojo + Verde]** `Editar fechas` solo en trimestres `Aperturado`, con su prueba en `testIntegracionTrimestresAdminVista.test.tsx`. Verificación: la prueba pasa.
- [x] 6.6 **[Rojo + Verde]** Interruptor `Activa` en `pestanaAsignaturasAdmin.tsx`, que muestra el `409` en línea, con su prueba en `testIntegracionCatalogoAdminVista.test.tsx`. Verificación: la prueba pasa.
- [x] 6.7 Cierre del grupo: `npx vitest run`, `npm run lint` y `npm run build`. Verificación: todo en verde.

## 7. Documentación de reglas

- [x] 7.1 Ajustar:
  - RF03 en `docs/01-analisis-de-sistema/03-Requisitos-funcionales.md`: catálogo oficial cargado por el sistema; el Administrador lo consulta y activa o desactiva áreas;
  - el rol del Administrador en `01-Actores.md`;
  - la línea «Catálogo» de `openspec/config.yaml`.

  Verificación: los tres textos dicen lo mismo y `openspec validate institucion-apertura-anio-y-catalogo-cneb --strict` pasa. Normalizar los `.md` a CRLF.

## 8. Verificación integrada

- [x] 8.1 En una base local vacía (solo migraciones), crear el primer administrador con `scripts.crear_primer_admin`. Desde la interfaz:
  1. ver el aviso de año faltante;
  2. abrir 2026;
  3. desactivar un área;
  4. crear la sección 1.° A con tutor y auxiliar;
  5. asignar un titular de Matemática.

  Verificación: cada paso responde sin errores y la bitácora muestra los eventos `Estado` y `Asignación`.
- [x] 8.2 Ejecutar las suites completas, backend (`pytest`) y frontend (`npx vitest run`), y `git diff --cached --check` sin problemas de espacios ni CRLF. Verificación: todo en verde.

## Workflow follow-up

- Archivar con `/opsx:archive` después de la revisión y marcar como **Completado** «Datos institucionales iniciales» en `docs/08-pendientes/README.md`.
- Tras desplegar a staging (job `migrar`), el Administrador abre el año 2026 desde «Año y trimestres».
- Siguiente cambio: `matriculas-ficha-estudiante-y-vinculos`.
