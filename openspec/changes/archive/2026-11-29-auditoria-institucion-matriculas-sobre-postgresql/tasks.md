# Tasks

## 1. Contratos transversales en `core/` e `import-linter`

- [x] 1.1 Agregar los contratos `import-linter` en `backend/pyproject.toml` para `auditoria`, `institucion`, `matriculas` y sus capas internas (`service.py`/`reglas.py` sin `fastapi` ni `router.py`), y verificar la sintaxis con `lint-imports`.
- [x] 1.2 **[Rojo]** Crear `tests/core/test_unitario_ocupacion_y_contexto.py` probando registro, fallback seguro y contratos de `OcupacionSecciones` y `ContextoEscolar`, y la ampliación de `DirectorioPersonas`.
- [x] 1.3 **[Verde + Refactor]** Implementar `app/core/ocupacion.py` y ampliar `app/core/directorio.py` con consulta de personal activo y resumen de cuentas, verificando en verde `tests/core/test_unitario_ocupacion_y_contexto.py`.

## 2. Módulo `auditoria` sobre PostgreSQL y conexión atómica desde `personas`

- [x] 2.1 **[Rojo]** Crear `tests/auditoria/test_unitario_reglas_auditoria.py` cubriendo validación de filtro por tipo, normalización de IP (`INET`), formateo fecha/hora en `America/Lima`, conversión `JSONB` ↔ texto y escapado CSV.
- [x] 2.2 **[Verde]** Implementar `app/modules/auditoria/reglas.py` y `app/modules/auditoria/exceptions.py` haciendo pasar las pruebas unitarias de reglas.
- [x] 2.3 **[Rojo]** Crear `tests/auditoria/test_unitario_servicio_auditoria.py` (con repositorio falso) probando registro de eventos, listado cronológico inverso con filtro y exportación CSV con log estructurado `portal.accesos`.
- [x] 2.4 **[Verde]** Implementar `app/modules/auditoria/service.py` (`ServicioAuditoria`) haciendo pasar las pruebas unitarias de servicio.
- [x] 2.5 **[Rojo + Verde]** Implementar `app/modules/auditoria/repository.py` (`RepositorioAuditoriaBD`) junto con `tests/auditoria/test_integracion_repositorio.py` (inserción, orden inverso, filtro y verificación con rol `portalApp` de rechazo ante `UPDATE`/`DELETE` en `"eventoAuditoria"`).
- [x] 2.6 **[Rojo + Verde]** Reescribir `tests/auditoria/test_integracion_auditoria_admin.py` sobre PostgreSQL (acceso `200` a `Administrador` y `Dirección`, `403` a otros roles, visibilidad en vivo de mutaciones de `personas`, rollback conjunto ante fallo y log de exportación CSV) y actualizar `app/modules/auditoria/router.py` y `schemas.py`.
- [x] 2.7 **[Rojo + Verde + Refactor]** Actualizar `tests/personas/test_unitario_servicio_personas.py` y `tests/personas/test_integracion_personas_admin.py` para verificar persistencia atómica en `eventoAuditoria`, y conectar `app/modules/personas/service.py` y `router.py` a `ServicioAuditoria` en la misma `Session`.
- [x] 2.8 Ejecutar `pytest` y `lint-imports` para validar el cierre del grupo `auditoria` y `personas`.

## 3. Módulo `institucion` sobre PostgreSQL

- [x] 3.1 **[Rojo]** Ampliar `tests/institucion/test_unitario_reglas_trimestre.py` y `tests/institucion/test_unitario_reglas_catalogo.py` con permisos de transición por rol (`Dirección` solo `reabrir`; `Administrador` todas), secciones `A–P` y alertas de licencia sin suplente.
- [x] 3.2 **[Verde]** Actualizar `app/modules/institucion/reglas.py` y `app/modules/institucion/exceptions.py` (`ConflictoVersionTrimestreError`, `RecursoInstitucionNoEncontradoError`, `PermisoInstitucionDenegadoError`).
- [x] 3.3 **[Rojo]** Crear `tests/institucion/test_unitario_servicio_institucion.py` (con repositorio, directorio, ocupación y auditoría falsos) cubriendo tablero, atención de solicitudes, conflicto `409` por `version`, permisos de `Dirección` (`publicar-libreta` y `reabrir` vs `403` en avance regular), bloqueo de eliminación con ocupación > 0, asignaciones docentes y auditoría emitida.
- [x] 3.4 **[Verde]** Implementar `app/modules/institucion/service.py` (`ServicioInstitucion`) haciendo pasar las pruebas unitarias de servicio.
- [x] 3.5 **[Rojo + Verde]** Implementar `app/modules/institucion/repository.py` (`RepositorioInstitucionBD`) y los métodos de personal activo/resumen en `personas/`, junto con `tests/institucion/test_integracion_repositorio.py` (incluido `UPDATE` atómico con `trimestre.version`).
- [x] 3.6 **[Rojo + Verde + Refactor]** Reescribir `tests/institucion/test_integracion_institucion_admin.py` y `tests/institucion/test_integracion_catalogo_admin.py` sobre PostgreSQL (tablero, solicitudes, ciclo de trimestres con `version` y `409`, permisos `Dirección`, catálogo CNEB, secciones `A–P`, asignaciones docentes y auditoría en cada endpoint mutador `RF18`) y actualizar `app/modules/institucion/schemas.py` (UUIDs y `version`) y `router.py`.
- [x] 3.7 Ejecutar `pytest` y `lint-imports` para validar el cierre del grupo `institucion`.

## 4. Módulo `matriculas`, perfil de sesión y `extra` de cuentas sobre PostgreSQL

- [x] 4.1 **[Rojo]** Ampliar `tests/matriculas/test_unitario_reglas_matriculas.py` cubriendo asignación desde pool, movimiento entre secciones/retiro a `__pool` y mapeo de estados (`Activo`, `Retirado`, `Trasladado`).
- [x] 4.2 **[Verde]** Actualizar `app/modules/matriculas/reglas.py` y `app/modules/matriculas/exceptions.py` haciendo pasar las pruebas unitarias de reglas.
- [x] 4.3 **[Rojo]** Crear `tests/matriculas/test_unitario_servicio_matriculas.py` (con repositorio, `institucion.service`, `personas.service` y auditoría falsos) probando pool, nómina de sección, asignar desde pool (`422` por grado), mover a otra sección o `__pool`, cambiar estado, `OcupacionMatriculasBD`, `ContextoEscolarBD` y auditoría emitida.
- [x] 4.4 **[Verde]** Implementar `app/modules/matriculas/service.py` (`ServicioMatriculas`, `OcupacionMatriculasBD`, `ContextoEscolarBD`) y el método de resumen de estudiantes/apoderados en `app/modules/personas/service.py`.
- [x] 4.5 **[Rojo + Verde]** Implementar `app/modules/matriculas/repository.py` (`RepositorioMatriculasBD`) junto con `tests/matriculas/test_integracion_repositorio.py` (consultas sobre `ixMatriculaPool`, `ixMatriculaSeccionEstado` y conteo agrupado por secciones).
- [x] 4.6 **[Rojo + Verde]** Reescribir `tests/matriculas/test_integracion_matriculas_admin.py` sobre PostgreSQL (permisos `Secretaría Académica` y `Administrador` vs `403` otros roles, flujo completo pool → sección → mover → `__pool` → estado con auditoría persistida `RF18`, y bloqueo real de eliminación de sección en `institucion` con estudiantes matriculados) y actualizar `app/modules/matriculas/router.py` y `schemas.py`.
- [x] 4.7 **[Rojo + Verde + Refactor]** Ampliar `tests/identidad/test_unitario_servicio_identidad.py`, `tests/identidad/test_integracion_contrato_identidad.py` y `tests/personas/test_integracion_personas_admin.py` verificando `grado_seccion`, `tutor`, `secciones_a_cargo` y `extra` reales; integrar `ContextoEscolar` en `app/modules/identidad/service.py` y `app/modules/personas/service.py`, y registrar `OcupacionMatriculasBD` y `ContextoEscolarBD` en `app/main.py`.
- [x] 4.8 Ejecutar `pytest` y `lint-imports` para validar el cierre del grupo `matriculas` y enriquecimiento de sesión.

## 5. Semilla, eliminación de stubs y verificación integral

- [x] 5.1 Eliminar `app/modules/auditoria/registro_stub.py`, `app/modules/institucion/catalogo_stub.py` y `app/modules/matriculas/nomina_stub.py`, verificando que no existan referencias residuales en `backend/`.
- [x] 5.2 **[Rojo + Verde]** Ampliar `tests/core/test_integracion_semilla.py` (o prueba equivalente) y `backend/scripts/semilla_desarrollo.py` de forma idempotente con año lectivo `2026`, 3 trimestres, catálogo CNEB, secciones, asignaciones docentes, matrículas (en sección y en pool), solicitudes operativas y bitácora inicial.
- [x] 5.3 Regenerar `backend/openapi.json` con `python export_openapi.py` desde `backend/` y verificar que el contrato refleje los esquemas vigentes.
- [x] 5.4 Ejecutar `pytest`, `lint-imports`, `ruff check .` y `openspec validate "auditoria-institucion-matriculas-sobre-postgresql" --strict` verificando que todas las comprobaciones cierren en verde.
