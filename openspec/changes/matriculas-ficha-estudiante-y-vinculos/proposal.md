# Proposal

## Why

Un estudiante creado desde «Cuentas y roles» queda solo como usuario y persona: no tiene ficha de estudiante con código SIAGIE ni matrícula del año. Por eso nunca aparece en «Sin sección» y no se le puede asignar sección (caso D2 de la auditoría del 2026-12-16).

Además, ningún endpoint vincula un apoderado con sus hijos, así que un apoderado creado desde el portal nunca ve a ningún menor. Hoy solo la semilla de desarrollo crea fichas, matrículas y vínculos.

Requiere el cambio `institucion-apertura-anio-y-catalogo-cneb`, porque la matrícula pertenece al año lectivo vigente.

## What Changes

- **Registrar la matrícula del año de un estudiante (RF21, HU13).**
  - El `Administrador` o `Secretaría Académica` elige una cuenta de rol `Estudiante` e indica su código SIAGIE (14 dígitos), nivel y grado.
  - El sistema crea la ficha del estudiante si no existe y la matrícula del año vigente sin sección, así que el estudiante aparece en «Sin sección».
  - Errores: código duplicado, grado fuera de rango para el nivel, matrícula ya existente en el año, cuenta que no es de rol `Estudiante`, y falta de año vigente (`sin-anio-lectivo`).
  - Se registra auditoría (RF18).
- **Listar estudiantes sin matrícula del año vigente,** para completar los que ya existen, como los alumnos creados en staging antes de este cambio.
- **Vincular y desvincular apoderado con estudiante (RF04, RF14).**
  - El `Administrador`, `Dirección` y `Secretaría Académica` vinculan una cuenta `Apoderado` con un estudiante que ya tiene ficha, indicando parentesco y si es el apoderado principal.
  - Se puede desvincular.
  - El apoderado ve al menor en su sesión (`hijos_vinculados`) desde su siguiente consulta.
  - Se registra auditoría.
- **Interfaz.**
  - En «Cuentas y roles», acción `Matricular` para las cuentas `Estudiante` sin matrícula y acción `Hijos vinculados` para las cuentas `Apoderado`.
  - En el panel «Sin sección», un contador con enlace a los estudiantes que aún no tienen matrícula.

## Capabilities

### New Capabilities
- Ninguna.

### Modified Capabilities
- `matriculas`:
  - nuevo requirement de registro de la matrícula del año con creación de la ficha;
  - nuevo requirement de consulta de estudiantes sin matrícula.
- `personas`:
  - nuevo requirement de vínculos apoderado-estudiante (alta, baja y consulta) con permisos y auditoría;
  - nuevo requirement de ficha del estudiante (código SIAGIE único) que consume `matriculas`.
- `plataforma-web`: nuevo requirement de contratos OpenAPI y acciones de la interfaz para matricular y vincular.

## Impact

- **Módulos:**
  - `matriculas`, propietario de la matrícula: router, schemas, service, reglas y repository;
  - `personas`, propietario de la ficha y del vínculo: service, reglas, repository, router y schemas.
  - `matriculas` llama a `personas.service`, dependencia que ya existe. No hay ciclo: `personas` sigue obteniendo el contexto escolar por `core/ocupacion.py`.
- **API (nuevos endpoints):**
  - `POST /api/v1/matriculas/matriculas`;
  - `GET /api/v1/matriculas/sin-matricula`;
  - `GET`, `POST` y `DELETE /api/v1/personas/cuentas/{cuenta_id}/vinculos`.

  Se regenera el cliente Orval.
- **Base de datos:** sin tablas nuevas. Se usan `estudiante`, `matricula` y `vinculoApoderado`, que ya existen con sus claves únicas: `codigoSiagie`, (`estudianteId`, `anioLectivoId`) e `ixVinculoApoderado`.
- **Frontend:** `frontend/src/features/personas/vistas/cuentasAdminVista.tsx` y `frontend/src/features/matriculas/componentes/panelNominaSeccionAdmin.tsx`.
- **Fuera de alcance:**
  - **Bloqueo declarado (RC06):** la carga masiva de la nómina SIAGIE en Excel se pospone hasta contar con un archivo de ejemplo anonimizado del SIAGIE; no se inventa su formato.
  - Proceso de matrícula, admisión y traslados entre instituciones (RC08).
  - Edición del código SIAGIE ya registrado y fecha de nacimiento.
  - Panel propio de `Secretaría Académica` y `Dirección`, que hoy usan el portal por defecto; queda para una propuesta posterior.
