# Tasks

## 1. Seguridad en `core/`

- [x] 1.1 Agregar `argon2-cffi` y `PyJWT` a `backend/pyproject.toml`, los parámetros de sesión, institución y semilla a `app/core/config.py` y `.env.example`, y los contratos de import-linter (`identidad` no importa `personas`; `core` no importa `modules`).
- [x] 1.2 **[Rojo]** `tests/core/test_unitario_seguridad.py` y `tests/core/test_unitario_roles.py`: hash y verificación, emisión y decodificación del token, token alterado o vencido, renovación con tope de 8 h, mapeo de roles.
- [x] 1.3 **[Verde]** Implementar `app/core/seguridad.py`, `app/core/roles.py`, `app/core/directorio.py` y `core.errores.respuesta_problema`.

## 2. Infraestructura de pruebas con PostgreSQL

- [x] 2.1 Agregar a `tests/conftest.py`:
  - la fixture de sesión con PostgreSQL 16 (testcontainers o `DATABASE_URL_PRUEBAS`) y `alembic upgrade head`;
  - la fixture `sesion_bd`, transaccional con savepoints;
  - `app_bd`, con override de `obtener_sesion_bd`.

  Crear `tests/fabricas.py` (cuentas por rol). Reutilizar la fixture en `tests/core/test_integracion_migraciones_bd.py`.

## 3. Módulo `identidad`: reglas → service → repository

- [x] 3.1 **[Rojo]** `tests/identidad/test_unitario_reglas_identidad.py`: puede ingresar según estado y bloqueo, registro de intento fallido y bloqueo al quinto, código vigente, usado o vencido.
- [x] 3.2 **[Verde]** `identidad/reglas.py` y `identidad/exceptions.py`.
- [x] 3.3 **[Rojo]** `tests/identidad/test_unitario_servicio_identidad.py`, con repository y directorio falsos: login (correcto, 401, 403, 429), logout y `versionSesion`, cambio de contraseña, activación, perfil por rol.
- [x] 3.4 **[Verde]** `identidad/service.py` con el logger `portal.accesos`.
- [x] 3.5 **[Rojo + Verde]** `identidad/repository.py` con `tests/identidad/test_integracion_repositorio.py` (incremento atómico de intentos, código vigente, aviso vigente).

## 4. Módulo `personas`: reglas → service → repository

- [x] 4.1 **[Rojo]** Ampliar `tests/personas/test_unitario_reglas_personas.py`: `puede_gestionar_rol`, `separar_nombre_completo`, `formatear_ultimo_acceso`.
- [x] 4.2 **[Verde]** Las tres funciones en `personas/reglas.py`.
- [x] 4.3 **[Rojo]** `tests/personas/test_unitario_servicio_personas.py`, con repository y servicio de identidad falsos: listar con contadores, crear según rol (personal y persona), editar con cambio de rol, permisos RF14, restablecer, bloquear y desbloquear, eventos de auditoría con el actor.
- [x] 4.4 **[Verde]** `personas/service.py`, incluido `DirectorioPersonasBD`.
- [x] 4.5 **[Rojo + Verde]** `personas/repository.py` con `tests/personas/test_integracion_repositorio.py` (filtros, vínculos, estudiantes de un apoderado).
- [x] 4.6 Ejecutar `pytest` y `lint-imports` (cierre de grupo).

## 5. Dependencias, pertenencia y routers

- [x] 5.1 **[Rojo + Verde]** `identidad/dependencies.py` (`obtener_usuario_actual`, renovación, CSRF y `exigir_roles`) y `core/pertenencia.py` sobre `DirectorioPersonas`. Registrar `DirectorioPersonasBD` en `app/main.py`.
- [x] 5.2 **[Rojo + Verde]** Reescribir `tests/identidad/test_integracion_contrato_identidad.py` cubriendo los escenarios de la spec `identidad` (cookie, 401, 403, 429, renovación, logout, CSRF, activación, cambio de contraseña, log de accesos) y reescribir `identidad/router.py`.
- [x] 5.3 **[Rojo + Verde]** Reescribir `tests/personas/test_integracion_personas_admin.py` cubriendo los escenarios de la spec `personas` (persistencia, permisos RF14, auditoría con el actor, bloqueo que cierra sesión, 401 con `X-Rol-Usuario`) y reescribir `personas/router.py` sin estado en memoria.
- [x] 5.4 Reemplazar `_exigir_rol_administrador` en `institucion`, `matriculas` y `auditoria` por `exigir_roles("administrador")`, y el validador privado de `seguimiento` por `core.pertenencia`. Adaptar sus pruebas con `dependency_overrides`.
- [x] 5.5 Ejecutar `pytest` y `lint-imports` (cierre de grupo).

## 6. Semilla, contrato y verificación

- [x] 6.1 `backend/scripts/semilla_desarrollo.py` (idempotente, solo con URL local) con su prueba de integración, la acción `sembrar` en `bd.ps1` y la documentación en `docs/06-estandares/base-de-datos.md`.
- [x] 6.2 Regenerar `backend/openapi.json` y, si cambió, el cliente Orval. Ejecutar `npm test`, `npm run lint` y `npm run build` en `frontend/`.
- [x] 6.3 Verificación final:
  - `pytest`, `lint-imports` y `openspec validate --strict`;
  - el auditor de fase;
  - `git diff --check`;
  - el recorrido manual de los 4 roles semilla en el navegador.
