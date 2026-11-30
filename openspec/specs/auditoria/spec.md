# auditoria Specification

## Purpose
Definir los comportamientos observables del módulo `auditoria` para la consulta de la bitácora inalterable de eventos críticos y su exportación en formato CSV conforme a trazabilidad institucional y protección de datos personales.

## Requirements

### Requirement: Consulta filtrable de la bitácora inalterable y exportación CSV (RF18, RF29, AC04, ADR-005)
El sistema SHALL permitir al `Administrador` y a `Dirección` consultar en orden cronológico inverso la bitácora persistida (fecha, hora, usuario, rol, evento, entidad, antes, después e IP), filtrar por tipo de evento (`Todos`, `Calificativo`, `Nivel`, `Estado`, `Libreta`, `Reapertura`, `Cuenta`, `Asignación`, `Seguridad`, `Sesión`) y exportar la vista filtrada en CSV UTF-8.

#### Scenario: Consulta de eventos y visibilidad en vivo de mutaciones administrativas (RF18, ADR-005)
- **GIVEN** un usuario autenticado con rol `Administrador` o `Dirección` tras ejecutarse cambios en trimestres, catálogo, matrículas o cuentas de `personas` dentro de una transacción confirmada
- **WHEN** consulta la bitácora de auditoría sin filtro o filtrando por tipo (`Cuenta`, `Estado`, `Asignación`)
- **THEN** visualiza primero los eventos persistidos más recientes con fecha, hora, usuario, rol, entidad, cambio `Antes → Después` e IP de origen

#### Scenario: Exportación CSV de la bitácora filtrada (RF18, RF29)
- **GIVEN** un usuario autenticado con rol `Administrador` o `Dirección` solicita exportar la bitácora con un filtro de tipo activo o en `Todos`
- **WHEN** invoca la descarga CSV
- **THEN** la API responde con `Content-Type: text/csv; charset=utf-8`, encabezado institucional (`Fecha;Hora;Usuario;Rol;Evento;Entidad;Antes;Después;IP`), las filas coincidentes con el filtro y registra la exportación en el log estructurado `portal.accesos`

#### Scenario: Rechazo de acceso a la bitácora para roles no autorizados (AC04)
- **GIVEN** un usuario autenticado con rol `Secretaría Académica`, `Docente`, `Auxiliar`, `Apoderado` o `Estudiante`
- **WHEN** intenta consultar o exportar la bitácora de auditoría
- **THEN** el sistema rechaza la petición con estado HTTP `403` en formato Problem Details sin exponer registros

### Requirement: Registro atómico append-only de auditoría desde la capa de negocio (RF18, ADR-005, DA03)
El servicio de auditoría SHALL registrar cada evento crítico dentro de la misma transacción del caso de uso que lo origina, garantizando su confirmación o reversión conjunta. La bitácora MUST ser estrictamente append-only: el rol operativo de base de datos no podrá actualizar ni eliminar registros existentes.

#### Scenario: Confirmación atómica del evento junto con la mutación de negocio (RF18, ADR-005)
- **GIVEN** un gestor autorizado ejecuta una operación auditada válida (como crear una cuenta, cambiar un trimestre o asignar un estudiante)
- **WHEN** la transacción de la petición finaliza correctamente
- **THEN** el cambio de negocio y el evento en la bitácora se confirman juntos en la base de datos y permanecen visibles tras reiniciar la aplicación

#### Scenario: Reversión conjunta cuando la petición falla después de registrar auditoría (ADR-005)
- **GIVEN** una operación de negocio registra un evento en la bitácora dentro de la transacción en curso y ocurre un fallo antes de confirmar
- **WHEN** se revierte la transacción de la petición
- **THEN** ni el cambio de negocio ni el evento de auditoría quedan persistidos en la bitácora

#### Scenario: Bitácora protegida contra modificación o borrado desde la aplicación (ADR-005, DA03)
- **GIVEN** existen eventos registrados en la bitácora de auditoría y la conexión usa el rol operativo de la aplicación
- **WHEN** se intenta ejecutar una actualización (`UPDATE`) o eliminación (`DELETE`) sobre la tabla de auditoría
- **THEN** el motor de base de datos deniega la operación por falta de privilegios y los registros permanecen intactos
