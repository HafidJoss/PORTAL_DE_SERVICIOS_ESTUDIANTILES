# Proposal

## Why

El frontend ya consume el backend real (proxy de Vite, cookie con `credentials: include`, header `X-CSRF-Token` y redirección a `/ingresar` ante un `401`), pero `identidad` no valida contraseñas y `/identidad/sesion` devuelve siempre el mismo estudiante de demostración. Además, `personas`, `institucion`, `matriculas` y `auditoria` se protegen con el header `X-Rol-Usuario`, que cualquiera puede enviar y que, si falta, equivale a `Administrador`. El esquema de PostgreSQL existe (cambio `base-de-datos-code-first-y-migraciones`), pero ningún módulo lo usa. Sin usuarios ni sesión reales, ningún otro módulo de la Fase 5 puede pasar a datos reales.

## What Changes

- **Autenticación real (ADR-004):**
  - la contraseña se verifica con argon2;
  - el JWT de 30 minutos va en la cookie httpOnly `__session`, se renueva con la actividad y dura como máximo 8 horas;
  - `versionSesion` invalida los tokens al salir o al cambiar la contraseña;
  - hay protección CSRF (claim del token comparado con el header `X-CSRF-Token`);
  - la cuenta se bloquea 15 minutos tras 5 intentos fallidos.
- **Activación y cambio de contraseña persistentes:**
  - el código de un solo uso se guarda como hash y vence a las 72 horas;
  - se registra la aceptación del aviso de privacidad vigente (RF29);
  - los inicios y cierres de sesión van a logs estructurados.
- **Gestión de cuentas sobre PostgreSQL** (`persona`, `usuario`, `estudiante`, `personal`, `vinculoApoderado`), alineada con RF14:
  - Administrador, Dirección y Secretaría Académica gestionan cuentas;
  - Secretaría no crea ni asciende cuentas de Administrador o Dirección;
  - solo el Administrador restablece contraseñas;
  - la auditoría recibe el usuario, el rol y la IP reales de la sesión.
- **Guardia de roles por sesión** (`core/autenticacion.py`) en lugar de `X-Rol-Usuario` en `personas`, `institucion`, `matriculas` y `auditoria`.
- **Pertenencia apoderado–estudiante (DA05) desde `vinculoApoderado`** a través del protocolo `DirectorioPersonas` de `core/`, que implementa `personas` (inversión de dependencia para no crear el ciclo `identidad` ↔ `personas`).
- **Semilla idempotente de desarrollo** (`backend/scripts/semilla_desarrollo.py`) con las cuentas de demostración actuales.

## Capabilities

### New Capabilities
<!-- Ninguna. -->

### Modified Capabilities
- `identidad`: se agregan los requirements de servidor de autenticación con contraseña verificada, sesión en cookie con renovación y vencimiento, invalidación, CSRF, bloqueo por intentos y activación persistente. Los requirements actuales de experiencia en el portal no cambian.
- `personas`: la gestión de cuentas se amplía a Dirección y Secretaría Académica según RF14, con persistencia y auditoría del usuario real; el restablecimiento queda reservado al Administrador.

## Impact

- **Trazabilidad:** RF14, RF29 (aviso y registro de sesiones), RF01/DA05 (pertenencia), RF18 (auditoría de cuentas), AC04; ADR-004, ADR-005, ADR-007, ADR-008, ADR-010.
- **Módulos propietarios:** `identidad` y `personas`, más `core/` (`seguridad.py`, `autenticacion.py`, `directorio.py`, `pertenencia.py`, `roles.py`). Cambian solo las dependencias de rol en `institucion`, `matriculas`, `auditoria` y `seguimiento`.
- **Fuera de alcance (RC08):**
  - la bitácora en PostgreSQL (cambio `auditoria-sobre-postgresql`; aquí se sigue escribiendo en `registro_stub`);
  - `grado_seccion`, `tutor`, `secciones_a_cargo` y el detalle `extra` de los estudiantes, que dependen de `institucion` y `matriculas`;
  - los datos académicos de los módulos que aún responden con datos fijos;
  - la recuperación de contraseña por correo (RF14: la restablece el Administrador).
- **Dependencias nuevas:** `argon2-cffi>=23.1.0` y `PyJWT>=2.9.0`.
- **Compatibilidad:**
  - El contrato OpenAPI conserva rutas y esquemas. Los ids pasan a ser UUID.
  - `codigo_activacion` solo se devuelve al crear o restablecer, no en el listado, porque se guarda como hash.
  - El frontend no cambia de código; sus pruebas con MSW siguen válidas.
