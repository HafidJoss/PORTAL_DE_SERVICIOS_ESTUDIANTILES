# Tasks

## 1. Reglas puras

- [x] 1.1 **[Rojo]** En `backend/tests/matriculas/test_unitario_reglas_matriculas.py`, agregar casos de:
  - `validar_codigo_siagie`: 14 dígitos válido; 13 dígitos, letras y vacío inválidos;
  - `validar_grado_para_nivel`: primaria 1–6, secundaria 1–5, y 0, 6 de secundaria y 7 de primaria inválidos;
  - `validar_matricula_nueva`.

  Verificación: las pruebas fallan.
- [x] 1.2 **[Verde]** Implementarlas en `matriculas/reglas.py` con sus excepciones en `matriculas/exceptions.py`. Refactor. Verificación: las pruebas del 1.1 pasan.
- [x] 1.3 **[Rojo]** En `backend/tests/personas/test_unitario_reglas_personas.py`, agregar casos de:
  - `validar_ficha`: sin ficha, ficha con el mismo código, ficha con otro código (409), código de otra persona (409);
  - `validar_vinculo`: roles correctos, apoderado que no es `Apoderado` (422), estudiante sin ficha (409), vínculo duplicado (409).

  Verificación: las pruebas fallan.
- [x] 1.4 **[Verde]** Implementarlas en `personas/reglas.py` y refactor. Verificación: `pytest tests/personas tests/matriculas -k reglas` pasa.

## 2. Ficha y vínculos en `personas` (service y repository)

- [x] 2.1 **[Rojo]** En `test_unitario_servicio_personas.py`, con repository falso:
  - `asegurar_ficha_estudiante` crea la ficha si falta y la reutiliza si existe con el mismo código;
  - `listar_estudiantes_basicos` incluye a los estudiantes con y sin ficha.

  Verificación: las pruebas fallan.
- [x] 2.2 **[Verde]** Implementar ambos métodos y en el repositorio `crear_estudiante`, `estudiante_por_persona`, `estudiante_por_codigo` y `listar_personas_estudiante`, traduciendo `IntegrityError` a 409. Verificación: las pruebas del 2.1 pasan.
- [x] 2.3 **[Rojo]** Agregar casos de `vincular`, `desvincular` y `listar_vinculos`:
  - alta con auditoría `Cuenta` (actor, IP, valores);
  - un nuevo principal desmarca a los demás;
  - baja con auditoría;
  - duplicado, sin ficha y rol incorrecto;
  - permisos para admin, dirección y secretaría, y 403 para el resto.

  Verificación: las pruebas fallan.
- [x] 2.4 **[Verde]** Implementar los métodos de service y en el repositorio `crear_vinculo`, `eliminar_vinculo`, `desmarcar_principales` y `listar_vinculos_de_apoderado`. Refactor. Verificación: las pruebas del 2.3 pasan.
- [x] 2.5 **[Rojo + Verde]** En `tests/personas/test_integracion_repositorio.py`, con PostgreSQL: código SIAGIE duplicado rechazado por la base, vínculo duplicado rechazado por `ixVinculoApoderado`, y `estudiantes_de_apoderado` refleja el alta y la baja. Verificación: las pruebas pasan.

## 3. Matrícula del año en `matriculas` (service y repository)

- [x] 3.1 **[Rojo]** En `test_unitario_servicio_matriculas.py`, con repository y `personas` falsos, agregar casos de `registrar_matricula`:
  - crea la ficha y la matrícula sin sección en `activo`;
  - reutiliza la ficha existente;
  - registra auditoría `Asignación` con los valores de la spec;
  - matrícula repetida (409);
  - cuenta de otro rol (422);
  - sin año vigente (`sin-anio-lectivo`);
  - permisos (dirección 403).

  Verificación: las pruebas fallan.
- [x] 3.2 **[Verde]** Implementar `registrar_matricula` en `matriculas/service.py` (llama a `personas.service.asegurar_ficha_estudiante`) y `crear_matricula` en el repositorio. Verificación: las pruebas del 3.1 pasan.
- [x] 3.3 **[Rojo + Verde]** `listar_sin_matricula`: cruce con las matrículas del año vigente en una sola consulta y orden alfabético, con sus pruebas unitarias. Verificación: las pruebas pasan.
- [x] 3.4 **[Rojo + Verde]** En `tests/matriculas/test_integracion_repositorio.py`, con PostgreSQL: matrícula duplicada por (`estudianteId`, `anioLectivoId`) rechazada, y la nueva matrícula aparece en `listar_pool`. Verificación: las pruebas pasan.
- [x] 3.5 Cierre del grupo: `pytest` y `lint-imports`, sin ciclos (`personas` no importa `matriculas`). Verificación: ambos en verde.

## 4. Routers, esquemas y contrato

- [x] 4.1 **[Rojo]** En `tests/matriculas/test_integracion_matriculas_admin.py`, escenarios de `POST /matriculas/matriculas`:
  - estudiante nuevo, que aparece en `sin-seccion` y se puede asignar a una sección;
  - ficha existente;
  - código ajeno o distinto (409);
  - formato inválido (422);
  - matrícula repetida (409);
  - grado fuera de rango o rol distinto (422);
  - sin año (`sin-anio-lectivo`);
  - 403 para dirección, docente, auxiliar, apoderado y estudiante.

  Verificación: las pruebas fallan.
- [x] 4.2 **[Rojo]** Prueba de auditoría de `POST /matriculas/matriculas` con fecha, hora, usuario, rol `Secretaría Académica`, IP y valores. Verificación: la prueba falla.
- [x] 4.3 **[Verde]** `MatriculaCreateIn` y el endpoint en `matriculas/router.py`. Verificación: las pruebas del 4.1 y el 4.2 pasan.
- [x] 4.4 **[Rojo + Verde]** `GET /matriculas/sin-matricula`: listado correcto, 403 y `sin-anio-lectivo`. Verificación: las pruebas pasan.
- [x] 4.5 **[Rojo]** En `tests/personas/test_integracion_personas_admin.py`, escenarios de vínculos:
  - alta visible en `hijos_vinculados` de la sesión del apoderado;
  - cambio de principal;
  - baja, tras la cual el apoderado recibe 403 al consultar los cursos del menor;
  - duplicado o sin ficha (409);
  - rol incorrecto (422);
  - 403 para docente, auxiliar, apoderado y estudiante.

  Verificación: las pruebas fallan.
- [x] 4.6 **[Rojo]** Pruebas de auditoría de `POST` y `DELETE` de vínculos. Verificación: las pruebas fallan.
- [x] 4.7 **[Verde]** `VinculoCreateIn`, `VinculosApoderadoOut` y las tres rutas en `personas/router.py`. Verificación: las pruebas del 4.5 y el 4.6 pasan.
- [x] 4.8 **[Rojo + Verde]** El listado de cuentas muestra el código SIAGIE y `Sin sección · <grado> de <Nivel>` para un estudiante matriculado sin sección (escenario de la spec `personas`). Verificación: la prueba pasa.
- [x] 4.9 Regenerar `backend/openapi.json` y el cliente Orval. Agregar la prueba de contrato que verifica las cinco rutas nuevas. Verificación: `npm run build` compila y la prueba pasa.
- [x] 4.10 Cierre del grupo: `pytest`, `ruff check` y `lint-imports`. Verificación: todo en verde.

## 5. Frontend

- [x] 5.1 **[Rojo]** `frontend/src/features/personas/pruebas/testIntegracionMatricularCuentaVista.test.tsx`:
  - la insignia `Sin matrícula 2026`;
  - el diálogo `Matricular` con datos válidos quita la insignia;
  - un `409` del código se muestra junto al campo.

  Verificación: la prueba falla.
- [x] 5.2 **[Verde]** Insignia y diálogo `Matricular` en `cuentasAdminVista.tsx`. Verificación: la prueba del 5.1 pasa.
- [x] 5.3 **[Rojo]** `pruebas/testIntegracionHijosVinculadosVista.test.tsx`: agregar y quitar un hijo actualiza la lista, y los estudiantes sin ficha aparecen deshabilitados con `Primero registra su matrícula`. Verificación: la prueba falla.
- [x] 5.4 **[Verde]** Diálogo `Hijos vinculados` con confirmación al quitar. Verificación: la prueba del 5.3 pasa.
- [x] 5.5 **[Rojo + Verde]** Contador `N estudiantes sin matrícula` con enlace en `panelNominaSeccionAdmin.tsx`, con su prueba en `frontend/src/features/matriculas/pruebas/`. Verificación: la prueba pasa.
- [x] 5.6 Cierre del grupo: `npx vitest run`, `npm run lint` y `npm run build`. Verificación: todo en verde.

## 6. Verificación integrada

- [x] 6.1 En una base local vacía, con el cambio 1 aplicado y el año 2026 abierto:
  1. crear desde `Cuentas` un estudiante y un apoderado;
  2. matricular al estudiante;
  3. asignarlo a una sección desde `Sin sección`;
  4. vincular al apoderado.

  Verificación: el estudiante ve su sección y sus cursos, el apoderado lo ve en su selector de hijos, y la bitácora muestra los eventos `Asignación` y `Cuenta`.
- [x] 6.2 Ejecutar las suites completas (`pytest` y `npx vitest run`) y `git diff --cached --check`. Verificación: todo en verde.

## Workflow follow-up

- Archivar con `/opsx:archive` después de la revisión.
- En staging, completar desde `Cuentas → Sin matrícula` los alumnos creados antes de este cambio y vincular a sus apoderados.
- Pendiente aparte: la carga masiva de la nómina SIAGIE (RC06), cuando haya un archivo de ejemplo anonimizado.
