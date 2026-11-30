# Design

## Context

Las tablas `usuario`, `codigoActivacion` y `avisoPrivacidad` (`identidad`) y `persona`, `estudiante`, `personal` y `vinculoApoderado` (`personas`) ya existen. El backend aún no las usa:
- `identidad/router.py` arma usuarios fijos por DNI sin verificar la contraseña;
- `personas/router.py` guarda las cuentas en memoria;
- cuatro routers copian la guardia `_exigir_rol_administrador`, que lee `X-Rol-Usuario` con valor por defecto `Administrador`.

El frontend ya espera:
- la cookie de sesión (`credentials: include`);
- el header `X-CSRF-Token` tomado de la cookie `csrf_token`;
- la redirección a `/ingresar` ante un `401`.

ADR aplicables: ADR-004 (sesión, argon2, JWT, CSRF, límite de intentos, `versionSesion`), ADR-005 (auditoría y logs de sesión), ADR-007 (pool), ADR-008 (capas y fronteras) y ADR-010 (nombres `camelCase`).

## Goals / Non-Goals

**Goals:**
- Autenticación, activación, cierre y cambio de contraseña reales sobre PostgreSQL, con el mismo contrato OpenAPI.
- Gestión de cuentas persistente con los permisos de RF14 y auditoría con el actor real.
- Una sola guardia de roles basada en la sesión para todos los módulos y la pertenencia DA05 desde `vinculoApoderado`.
- Infraestructura de pruebas con PostgreSQL real reutilizable por los cambios siguientes de la Fase 5.

**Non-Goals:**
- Bitácora en PostgreSQL (cambio `auditoria-sobre-postgresql`).
- Datos de sección, tutor y matrícula en la sesión (cambios de `institucion` y `matriculas`).
- Exigir sesión en los endpoints de los módulos que aún responden con datos fijos; lo hará cada cambio al migrar su módulo.

## Decisions

### 1. Capas y dependencias entre módulos (ADR-008)

| Ubicación | Contenido | Puede importar |
|---|---|---|
| `core/seguridad.py` | Funciones puras: `hashear_contrasena`, `verificar_contrasena` (argon2), `emitir_token`, `decodificar_token` (JWT HS256), `debe_renovarse`, `nueva_expiracion` | — |
| `core/roles.py` | Mapeo entre la etiqueta del contrato (`"Secretaría Académica"`) y el valor físico de `enumRol` (`secretariaAcademica`) | — |
| `core/directorio.py` | Protocolo `DirectorioPersonas` (`perfil_de_usuario`, `estudiantes_de_apoderado`), los dataclasses `PerfilPersona` e `HijoPerfil`, y `registrar_directorio`/`obtener_directorio` | — |
| `core/pertenencia.py` | `validar_pertenencia_apoderado(apoderado_id, estudiante_id)` (misma firma), ahora consultando `obtener_directorio()` | `core` |
| `identidad/` | `reglas`, `service`, `repository`, `dependencies` (`obtener_usuario_actual`, `exigir_roles`) y `router` | `core` |
| `personas/` | `reglas`, `service` (implementa `DirectorioPersonas`), `repository` y `router` | `core`, `identidad.service`, `identidad.dependencies` |
| `main.py` | `registrar_directorio(DirectorioPersonasBD())` al crear la app | todo |

- `identidad` es transversal y de nivel base: nunca importa `personas`. Necesita nombres e hijos para el perfil de sesión y los pide a `core.directorio` (inversión de dependencia).
- `personas` llama a `identidad.service` para crear, restablecer o bloquear el `usuario` de una cuenta, porque nunca toca la tabla `usuario`.
- import-linter agrega el contrato `forbidden`: `app.modules.identidad` no importa `app.modules.personas`. También agrega que `app.core` no importa `app.modules`.
- Los demás módulos usan `identidad.dependencies.exigir_roles(...)`, que es la guardia centralizada de ADR-004.

### 2. Sesión, cookie y CSRF (ADR-004)
- **Ingreso:** `POST /identidad/login` verifica la contraseña y emite un JWT con estos claims:
  - `sub` (id del usuario);
  - `ver` (`versionSesion`);
  - `ini` (inicio de la sesión);
  - `csrf` (valor aleatorio);
  - `exp` = ahora + 30 min.
- **Cookies:**
  - `__session`: httpOnly, `SameSite=Lax`, `Secure` según `COOKIE_SEGURA`, `Path=/`;
  - `csrf_token`: legible por el frontend, con el mismo valor del claim `csrf`.
- **`identidad.dependencies.obtener_usuario_actual`:**
  - sin cookie, con firma inválida o vencida, con `ver` distinto de `versionSesion` o con la cuenta no activa → `401`;
  - en POST/PUT/PATCH/DELETE, si `X-CSRF-Token` no coincide con el claim `csrf` → `403`;
  - si quedan menos de 15 min, reemite la cookie con `exp = min(ahora + 30 min, ini + 8 h)`;
  - devuelve `UsuarioActual(id, rol, documento, nombre)`.
- El servidor no compara la cookie `csrf_token`: Firebase Hosting solo reenvía `__session`, y el valor a comparar viaja dentro del JWT.
- **Logout:** incrementa `versionSesion` (invalida los tokens en todos los dispositivos, ADR-004) y borra ambas cookies.
- **Cambio de contraseña:** exige la contraseña actual, incrementa `versionSesion` y reemite la cookie para la sesión en curso.
- `recordar` no cambia la duración del token: sigue siendo una preferencia de la interfaz para recordar el DNI.

### 3. Intentos fallidos, estados y respuestas
- **Tabla de respuestas del login:**
  - DNI inexistente, cuenta sin contraseña (pendiente) o contraseña incorrecta → `401` con un mensaje único, que no revela si el DNI existe. Para el DNI inexistente se verifica igual contra un hash ficticio, para igualar el tiempo de respuesta.
  - Cada contraseña incorrecta incrementa `intentosFallidos`. Al llegar a 5 se fija `bloqueadoHasta = ahora + 15 min` y el contador vuelve a 0.
  - Mientras `bloqueadoHasta` sea futuro → `429`.
  - Cuenta en estado `bloqueada` con la contraseña correcta → `403` ("acude a Secretaría").
  - Ingreso correcto → reinicia el contador y actualiza `ultimoAcceso`.
- **Persistir el intento fallido:**
  - Problema: la transacción por petición hace rollback cuando una excepción sale del endpoint (`obtener_sesion_bd`), así que el incremento de `intentosFallidos` se perdería.
  - Solución: el router de login captura los errores de dominio y devuelve la respuesta Problem Details con `core.errores.respuesta_problema`, sin propagar la excepción. Así la transacción se confirma y conserva el contador.

### 4. Activación y códigos
- El código de 6 caracteres (`personas.reglas.generar_codigo_activacion`) se guarda solo como hash argon2 en `codigoActivacion`, con `expiraEn = ahora + 72 h`. Se devuelve en claro una única vez, al crear o restablecer. Por eso el listado ya no muestra `codigo_activacion`.
- **Activar** busca el usuario por documento y verifica:
  - que la cuenta esté pendiente;
  - que el código esté vigente y sin usar;
  - que acepte el aviso.

  Luego fija la contraseña, marca el código como usado, deja la cuenta activa y guarda `avisoAceptadoId` y `avisoAceptadoEn` (RF29). Si algo falla responde `422` y cuenta el intento en el mismo límite de 5.
- **Restablecer** (solo el Administrador):
  - invalida los códigos anteriores sin usar;
  - crea uno nuevo;
  - deja la cuenta pendiente sin contraseña;
  - incrementa `versionSesion`.

### 5. Cuentas en `personas` (RF14)
- Una cuenta es una `persona` con su `usuario` (`persona.usuarioId`). El id expuesto es `persona.id` (UUID).
- **Nombres:** el formulario envía `nombre`. Se guarda en `nombres` y `apellidos`: las dos últimas palabras son los apellidos y el resto los nombres (con dos palabras, una y una). El listado los vuelve a unir.
- **Fila según el rol:**
  - roles de personal → fila en `personal` con `cargo`;
  - `Estudiante` → solo `persona`, porque la fila `estudiante` con `codigoSiagie` la crea la nómina (`matriculas`);
  - `Apoderado` → solo `persona`.
- **Al cambiar de rol:** si el rol nuevo es de personal, se crea o actualiza `personal`. Si no, `personal.activo = false`.
- **Permisos** (`personas.reglas.puede_gestionar_rol`):
  - listar, crear, editar y bloquear: Administrador, Dirección y Secretaría Académica;
  - Secretaría no gestiona cuentas de Administrador ni de Dirección, ni asigna esos roles;
  - nadie modifica cuentas de Administrador desde el formulario (se mantiene `validar_cuenta_modificable`);
  - restablecer: solo el Administrador.
- **Desbloquear:** deja la cuenta `activa` si tiene contraseña y `pendiente` si no la tiene. Bloquear incrementa `versionSesion`.
- `ultimo_acceso` sale de la función pura `formatear_ultimo_acceso` ("Hoy, 07:58", "Ayer, 18:40", "6 nov" o "—", hora de Lima).
- `extra` muestra " · N menores" para los apoderados. Para los estudiantes queda vacío hasta el cambio de `matriculas`.
- **Auditoría (RF18):** se llama a `registrar_evento_auditoria` con `usuario` y `rol` de `UsuarioActual` y la IP de `X-Forwarded-For`. Los textos de `entidad`, `antes` y `despues` son los mismos de hoy.

### 6. Perfil de sesión
`identidad.service.obtener_perfil` combina el `usuario` con `obtener_directorio().perfil_de_usuario(...)`:
- `estudiante_id` y `codigo_estudiante` cuando existe la fila `estudiante`;
- `docente_id` (`personal.id`) para el docente;
- `apoderado_id` (`persona.id`) y `hijos_vinculados` para el apoderado;
- `institucion` y `alcance` desde la configuración (`NOMBRE_INSTITUCION`, `ALCANCE_INSTITUCION`).

Los campos que dependen de otros módulos se devuelven vacíos: `grado_seccion`, `tutor` y `secciones_a_cargo` como `null`, y en `hijos_vinculados` los textos `grado_seccion` y `tutor` como `""`.

### 7. Logs de sesión (RF29, ADR-005)
El logger `portal.accesos` emite una línea JSON por evento (`inicioSesion`, `inicioFallido`, `cierreSesion`, `cambioContrasena`, `activacion`) con usuario, documento parcialmente enmascarado, IP y fecha. No va a `eventoAuditoria`, que es solo para cambios críticos.

### 8. Concurrencia y pool
- `intentosFallidos` se incrementa con `UPDATE ... SET "intentosFallidos" = "intentosFallidos" + 1` para no perder incrementos simultáneos.
- El pool y la sesión por petición son los de `core/database.py` (ADR-007).

### 9. Transición en los módulos con datos fijos
- `seguimiento/router.py` reemplaza su validador privado por `core.pertenencia`.
- `institucion`, `matriculas` y `auditoria` usan `exigir_roles("administrador")`, con valores físicos de `enumRol`. Su lógica no cambia.
- **Limitación conocida:** esos módulos varían sus datos fijos comparando con `"est-demo-2"`. Con ids UUID reales, todos los hijos ven el primer perfil de demostración hasta que migre cada módulo.
- Los endpoints de estudiante siguen aceptando `apoderado_id` como parámetro sin exigir sesión. Exigirla es parte de la migración de cada módulo.

### 10. Semilla de desarrollo
`backend/scripts/semilla_desarrollo.py` (`bd.ps1 sembrar`) es idempotente por documento y crea:
- el aviso `2026.1`;
- Administrador `10456723`, Dirección `09871245`, Secretaría `40128833`, Docente `41257836`, Auxiliar `20045671`;
- los estudiantes `72458193` y `78120046`, con `codigoSiagie`;
- el Apoderado `40871256`, vinculado a ambos estudiantes;
- la cuenta pendiente `45876102`, cuyo código imprime.

La contraseña de desarrollo de las cuentas activas viene de `SEMILLA_CONTRASENA` (por defecto `Portal2026!`). El script se niega a ejecutarse si `DATABASE_URL` no apunta a `localhost` o `127.0.0.1`.

## Plan de pruebas por capa
- **Unitarias sin BD:**
  - `tests/core/test_unitario_seguridad.py`: hash, token, renovación y tope de 8 h;
  - `tests/core/test_unitario_roles.py`;
  - `tests/identidad/test_unitario_reglas_identidad.py`: puede ingresar, bloqueo por intentos, código vigente;
  - `tests/personas/test_unitario_reglas_personas.py`, ampliado: `puede_gestionar_rol`, partición del nombre, `formatear_ultimo_acceso`.
- **Unitarias de service con repository falso:** `tests/identidad/test_unitario_servicio_identidad.py` y `tests/personas/test_unitario_servicio_personas.py`.
- **Integración con PostgreSQL (testcontainers, fixtures en `tests/conftest.py`):**
  - repositorios: `tests/identidad/test_integracion_repositorio.py` y `tests/personas/test_integracion_repositorio.py`;
  - API: `tests/identidad/test_integracion_contrato_identidad.py` (reescrita) y `tests/personas/test_integracion_personas_admin.py` (reescrita).
  - Cada prueba corre en una transacción con savepoints que se revierte al final.
- **Regresión:** `institucion`, `matriculas` y `auditoria` sustituyen `X-Rol-Usuario` por `app.dependency_overrides[obtener_usuario_actual]`.

## Risks / Trade-offs
- **Firebase Hosting puede descartar el `Set-Cookie` de `csrf_token`.** *Mitigación:* el valor también está en el claim; si en staging se pierde la cookie, se expondrá en el cuerpo de `SesionOut` en un cambio aparte.
- **Las pruebas de integración necesitan Docker.** Sin Docker se omiten con un motivo explícito; las unitarias siguen cubriendo reglas y services.
- **El código de activación ya no se muestra en el listado.** Es intencional (solo se guarda el hash). Se documenta para el Administrador: el código se entrega al crear o restablecer la cuenta.
