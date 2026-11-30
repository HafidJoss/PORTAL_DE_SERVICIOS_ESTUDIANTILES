# personas Specification

## Purpose
Definir los comportamientos observables del módulo `personas` para la administración de cuentas y roles del portal por documento de identidad (DNI): consulta filtrable por estado, rol y búsqueda, alta con código de activación de un solo uso, edición, restablecimiento de contraseña y bloqueo/desbloqueo con trazabilidad en auditoría.

## Requirements

### Requirement: Consulta filtrable y gestión de alta/edición de cuentas por DNI (RF04, RF14, RF18, AC04)
El sistema SHALL permitir al `Administrador`, a `Dirección` y a `Secretaría Académica` listar cuentas filtradas por estado, rol y búsqueda, crear cuentas por DNI único con código de 6 caracteres y editar cuentas no administradoras, registrando auditoría real. `Secretaría Académica` MUST NOT gestionar cuentas de `Administrador` o `Dirección`, y nadie crea cuentas `Administrador` aquí.

#### Scenario: Alta exitosa de cuenta con generación de código de activación y auditoría (RF04, RF14, RF18)
- **GIVEN** un usuario autenticado con rol `Administrador`, `Dirección` o `Secretaría Académica` en la gestión de cuentas y roles
- **WHEN** registra una nueva cuenta con nombres y apellidos completos, un DNI de 8 dígitos no registrado y rol `Apoderado`
- **THEN** el sistema persiste la cuenta en estado `Pendiente de activación` y devuelve un código de activación de 6 caracteres
- **AND** el listado posterior incluye la cuenta sin mostrar el código
- **AND** se registra un evento de tipo `Cuenta` (`—` → `Creada`) con el nombre y el rol del usuario autenticado y su IP

#### Scenario: Rechazo por DNI duplicado, formato inválido o intento de editar cuenta Administrador (RF04, AC04)
- **GIVEN** una petición con DNI ya existente, DNI distinto de 8 dígitos, nombre con menos de dos palabras o sobre una cuenta de rol `Administrador`
- **WHEN** el sistema valida la solicitud
- **THEN** responde en formato Problem Details:
  - `409` por DNI duplicado;
  - `422` por formato o rol inválido;
  - `403` al intentar modificar una cuenta `Administrador`.

#### Scenario: Secretaría Académica no gestiona cuentas de Administrador ni de Dirección (RF14)
- **GIVEN** un usuario autenticado con rol `Secretaría Académica`
- **WHEN** intenta crear una cuenta de rol `Dirección`, editar una cuenta de `Dirección` o cambiar una cuenta `Docente` a rol `Dirección`
- **THEN** el sistema responde `403` en formato Problem Details sin modificar ninguna cuenta ni registrar auditoría

### Requirement: Restablecimiento de contraseña y bloqueo o desbloqueo de cuentas (RF14, RF18, AC04)
El sistema SHALL permitir exclusivamente al `Administrador` restablecer cuentas no administradoras generando un nuevo código en estado `Pendiente de activación` e invalidando sesiones. `Administrador`, `Dirección` y `Secretaría Académica` (según los roles permitidos) SHALL poder bloquear cuentas (cerrando sesiones) o desbloquearlas según tengan o no contraseña, con auditoría real.

#### Scenario: Restablecimiento de contraseña y desbloqueo con registro en auditoría (RF14, RF18)
- **GIVEN** una cuenta de apoderado con contraseña se encuentra `Bloqueada` o `Activa`
- **WHEN** el Administrador ejecuta `Desbloquear` o `Restablecer contraseña`
- **THEN** el sistema actualiza el estado de la cuenta, generando un nuevo código de 6 caracteres al restablecer
- **AND** registra el evento en auditoría con los valores antes y después, el usuario y el rol del Administrador

#### Scenario: El bloqueo cierra las sesiones abiertas de la cuenta
- **GIVEN** un apoderado con sesión activa
- **WHEN** el Administrador bloquea su cuenta
- **THEN** la siguiente consulta de sesión del apoderado responde `401`

#### Scenario: Rechazo de operaciones de cuentas para roles no autorizados (RF14, AC04)
- **GIVEN** un usuario autenticado con rol `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`, o un usuario de `Dirección` o `Secretaría Académica` que intenta restablecer una contraseña
- **WHEN** intenta la operación no permitida para su rol
- **THEN** el sistema deniega la operación con estado HTTP `403` en formato Problem Details sin alterar ninguna cuenta

#### Scenario: Petición sin sesión aunque envíe un header de rol
- **GIVEN** una petición sin cookie de sesión que envía el header `X-Rol-Usuario: Administrador`
- **WHEN** consulta `GET /api/v1/personas/cuentas`
- **THEN** el sistema responde `401` en formato Problem Details
