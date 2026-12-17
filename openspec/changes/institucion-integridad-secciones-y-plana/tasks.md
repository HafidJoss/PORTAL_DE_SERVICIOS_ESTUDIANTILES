# Tasks

## 1. Reglas puras de institución

- [x] 1.1 **[Rojo]** En `backend/tests/institucion/test_unitario_reglas_catalogo.py`, agregar casos de:
  - `validar_cargo`: tutor docente válido; tutor auxiliar o administrador inválidos (casos A6 y A7); auxiliar docente inválido; auxiliar vacío en primaria válido y en secundaria según la regla; titular y suplente auxiliar inválidos (caso B3);
  - `validar_titular_distinto_suplente` (caso B4).

  Verificación: las pruebas fallan.
- [x] 1.2 **[Verde]** Implementarlas en `institucion/reglas.py` y refactor. Verificación: las pruebas del 1.1 pasan.
- [x] 1.3 **[Rojo + Verde]** Alertas con prioridad: `Docente bloqueado`, `Tutor(a) bloqueado` y `Cargo no corresponde` en `calcular_alerta_asignacion` y en la alerta de sección. Verificación: las pruebas unitarias pasan.

## 2. Directorio de personal con estado de cuenta

- [x] 2.1 **[Rojo]** En `backend/tests/personas/test_unitario_servicio_personas.py`, verificar que `listar_personal_activo` devuelva `estado_cuenta` y `documento` para personal en `activa`, `pendiente` y `bloqueada`. Verificación: la prueba falla.
- [x] 2.2 **[Verde]** Agregar los campos a `PersonalActivo` (`backend/app/core/directorio.py`) y obtenerlos en `DirectorioPersonasBD` sin N+1. Verificación: la prueba del 2.1 pasa, y `pytest tests/personas` y `lint-imports` terminan en verde.

## 3. Service y repository de institución

- [x] 3.1 **[Rojo]** En `test_unitario_servicio_institucion.py`:
  - `crear_seccion` y `actualizar_seccion` con un `tutor_id` de auxiliar o administrador (422) y con un identificador inexistente o bloqueado (422);
  - homónimos resueltos por identificador;
  - ninguna de esas operaciones registra auditoría.

  Verificación: las pruebas fallan.
- [x] 3.2 **[Verde]** `_resolver_personal` solo por identificador y con validación de cargo; retirar `_normalizar_nombre_personal`. Verificación: las pruebas del 3.1 pasan.
- [x] 3.3 **[Rojo + Verde]** `actualizar_asignacion`: titular o suplente auxiliar (422) y titular igual a suplente (422), sin auditoría. Verificación: las pruebas pasan.
- [x] 3.4 **[Rojo + Verde]** `listar_secciones` y `listar_asignaciones` devuelven el personal disponible como objetos: activos y pendientes, sin bloqueados. También devuelven las alertas de personal bloqueado y de cargo que no corresponde. Verificación: las pruebas unitarias pasan.
- [x] 3.5 **[Rojo]** En `tests/institucion/test_integracion_repositorio.py`, con PostgreSQL: eliminar una sección sin estudiantes pero con un `registroAsistencia` lanza la excepción de historial, y la sesión sigue usable después. Verificación: la prueba falla.
- [x] 3.6 **[Verde]** Borrado dentro de un savepoint en el repositorio, traduciendo solo SQLSTATE `23503`, y `SeccionConHistorialError` (409) en el service. Verificación: la prueba del 3.5 pasa.
- [x] 3.7 Cierre del grupo: `pytest` y `lint-imports`. Verificación: ambos en verde.

## 4. Router, esquemas y contrato de institución

- [x] 4.1 **[Rojo]** En `tests/institucion/test_integracion_institucion_admin.py` y `test_integracion_catalogo_admin.py`, reproducir los casos de la auditoría como escenarios de la spec:
  - A6, A7 y B3 → 422;
  - B4 → 422;
  - C11 → 409 «La sección tiene historial», nunca 500;
  - homónimos por identificador;
  - personal bloqueado con alerta, y sin alerta tras desbloquearlo (caso E1);
  - docente pendiente disponible y marcado.

  Verificación: las pruebas fallan.
- [x] 4.2 **[Verde]** Esquemas `SeccionCreateIn`, `SeccionUpdateIn` y `AsignacionDocenteUpdateIn` con `*_id`, y `PersonalDisponibleOut` en las salidas, actualizando el router. Verificación: las pruebas del 4.1 pasan.
- [x] 4.3 **[Rojo + Verde]** Prueba de auditoría: crear y actualizar una sección y la plana con identificadores registra los nombres resueltos en los valores antes y después. Verificación: la prueba pasa.
- [x] 4.4 Regenerar `backend/openapi.json` y el cliente Orval. La prueba de contrato verifica que no haya campos de nombre en las entradas. Verificación: `npm run build` compila.

## 5. Seguimiento del estudiante retirado o trasladado

- [x] 5.1 **[Rojo]** En `backend/tests/matriculas/test_unitario_servicio_matriculas.py`, verificar que `contexto_estudiantes` incluya las matrículas `retirado` y `trasladado` con su sección y `estado_matricula`. Verificación: la prueba falla.
- [x] 5.2 **[Verde]** Ampliar `ContextoEstudiante` (`core/ocupacion.py`) y la consulta de `matriculas`. Verificación: la prueba del 5.1 pasa.
- [x] 5.3 **[Rojo]** En `tests/seguimiento/`, escenarios de la spec:
  - el retirado ve `3.° C`, su `estado_escolar` y sus calificaciones publicadas, sin pendientes;
  - una actividad publicada después del retiro no le aparece a él ni a su apoderado;
  - un estudiante sin sección no ve cursos.

  Verificación: las pruebas fallan.
- [x] 5.4 **[Verde]** Implementar en `seguimiento/service.py` el corte por `matricula.actualizadoEn`. Verificación: las pruebas del 5.3 pasan, y `pytest` y `lint-imports` terminan en verde.

## 6. Asistencia por sección de origen

- [x] 6.1 **[Rojo]** En `tests/asistencia/`, un registro tomado en `3.° C` y luego un traslado a `3.° B`: el encabezado muestra `3.° B`, el día indica `3.° C` y los indicadores cuentan el registro. Agregar el caso sin traslado. Verificación: las pruebas fallan.
- [x] 6.2 **[Verde]** Agregar `seccion` por día en `obtener_asistencia_mensual`, resolviendo los nombres con una sola llamada a `institucion`, y en el esquema de salida. Verificación: las pruebas del 6.1 pasan.

## 7. Frontend

- [x] 7.1 **[Rojo]** `frontend/src/features/institucion/pruebas/testIntegracionCatalogoAdminVista.test.tsx`:
  - los `select` envían el `id`;
  - los homónimos se distinguen por el DNI enmascarado;
  - la insignia `Pendiente de activación`;
  - las alertas de personal bloqueado;
  - el `409` por historial se muestra y la sección sigue en la lista.

  Verificación: las pruebas fallan.
- [x] 7.2 **[Verde]** Adaptar `pestanaSeccionesAdmin.tsx` y `pestanaAsignacionesAdmin.tsx`. Verificación: las pruebas del 7.1 pasan.
- [x] 7.3 **[Rojo + Verde]** Insignia `Retirado`/`Trasladado` en cursos e inicio del estudiante y del apoderado, y la sección del día en la asistencia cuando difiere de la vigente, con pruebas en `features/seguimiento/pruebas/` y `features/asistencia/pruebas/`. Verificación: las pruebas pasan.
- [x] 7.4 Cierre del grupo: `npx vitest run`, `npm run lint` y `npm run build`. Verificación: todo en verde.

## 8. Verificación integrada

- [x] 8.1 Repetir en la base local el script de auditoría del 2026-12-16 (`auditoria_flujo.py`, adaptado a identificadores). Verificación: los casos A6, A7, B3, B4, C11 y E1 dan el resultado esperado y no hay ninguna respuesta `500`.
- [x] 8.2 Ejecutar las suites completas (`pytest` y `npx vitest run`) y `git diff --cached --check`. Verificación: todo en verde.

## Workflow follow-up

- Archivar con `/opsx:archive` después de los cambios `institucion-apertura-anio-y-catalogo-cneb` y `matriculas-ficha-estudiante-y-vinculos`, en ese orden, porque este cambio modifica el requirement de asignación en la versión que deja el primero.
- Siguiente propuesta: panel propio de `Secretaría Académica`, `Dirección` y `Auxiliar`.
