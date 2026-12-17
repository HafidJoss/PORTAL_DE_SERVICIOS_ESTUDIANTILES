# Design

## Context

Ver `proposal.md` (Why). Estado actual observado:

- **Alta de cuentas.** `ServicioPersonas.crear` (`backend/app/modules/personas/service.py`) crea el usuario (vía identidad) y la `persona`, y agrega `personal` si el rol es de personal. No crea `estudiante`.
- **Restricciones del esquema.** `estudiante` tiene `personaId` y `codigoSiagie` únicos, con el check `^[0-9]{14}$`. `matricula` tiene la restricción única (`estudianteId`, `anioLectivoId`) y el índice parcial `ixMatriculaPool` para las que no tienen sección. `vinculoApoderado` tiene el índice único `ixVinculoApoderado` (`apoderadoId`, `estudianteId`) y `esPrincipal`.
- **Lecturas que ya existen.** `matriculas` ya llama a `personas.service` (`datos_estudiantes`) y, para no crear un ciclo, entrega su contexto escolar a `personas` mediante el protocolo `core/ocupacion.py`. La sesión del apoderado arma `hijos_vinculados` con `DirectorioPersonasBD.estudiantes_de_apoderado`, y la pertenencia (`core/pertenencia.py`) usa la misma fuente, así que un vínculo nuevo se refleja sin cambiar `identidad`.
- **Permisos.** La gestión de matrículas pertenece a `administrador` y `secretariaAcademica` (`matriculas/reglas.py`); la de cuentas a `administrador`, `direccion` y `secretariaAcademica` (`personas/reglas.py`).

ADR aplicables:
- ADR-004: permisos.
- ADR-005: auditoría en el service.
- ADR-008: `matriculas` está por encima de `personas`; sin ciclos.
- ADR-010: nombres físicos.

## Goals / Non-Goals

**Goals:**
- Que una cuenta `Estudiante` creada desde el portal llegue al pool `Sin sección` con una sola operación.
- Que el vínculo apoderado-estudiante se gestione sin tocar la base a mano y se refleje de inmediato en la sesión y en la pertenencia.

**Non-Goals:**
- Carga masiva de nómina (bloqueo RC06).
- Corrección del código SIAGIE de una ficha existente.
- Borrado de fichas o matrículas.

## Decisions

### 1. Dueños y dirección de las llamadas
- `matriculas` es dueño de la operación «registrar matrícula». Su service llama a `personas.service.asegurar_ficha_estudiante(persona_id, codigo)`, que crea o verifica la ficha y devuelve su `estudiante_id`. Después crea la matrícula. Todo ocurre en la misma transacción.
- `personas` es dueño de los vínculos y no necesita llamar a `matriculas`.

**Alternativa descartada:** crear la ficha y la matrícula dentro de `personas.crear` al dar de alta la cuenta. Obligaría a `personas` a llamar a `matriculas`, un ciclo prohibido por ADR-008, y además mezclaría el alta de la cuenta con un dato escolar que cambia cada año.

### 2. Endpoints

| Endpoint | Roles | Entrada | Salida |
|---|---|---|---|
| `POST /api/v1/matriculas/matriculas` | admin, secretaría | `MatriculaCreateIn {persona_id, codigo_siagie, nivel, grado}` | `201` con `EstudianteSinSeccionOut` (el mismo esquema del pool) |
| `GET /api/v1/matriculas/sin-matricula` | admin, secretaría | — | `EstudiantesSinMatriculaOut {total, estudiantes: [{persona_id, nombre, dni, codigo_siagie?}]}` |
| `GET /api/v1/personas/cuentas/{cuenta_id}/vinculos` | admin, dirección, secretaría | — | `VinculosApoderadoOut` |
| `POST /api/v1/personas/cuentas/{cuenta_id}/vinculos` | admin, dirección, secretaría | `VinculoCreateIn {estudiante_persona_id, parentesco, es_principal}` | `201` con `VinculosApoderadoOut` |
| `DELETE /api/v1/personas/cuentas/{cuenta_id}/vinculos/{estudiante_persona_id}` | admin, dirección, secretaría | — | `VinculosApoderadoOut` |

- En la interfaz y la API los estudiantes se identifican por `persona_id`, que es lo que ya expone `Cuentas`. El `estudiante.id` queda interno.
- `cuenta_id` es el `persona_id` del apoderado, como en el resto de rutas de `cuentas`.

### 3. Reglas puras
- `matriculas/reglas.py`:
  - `validar_codigo_siagie(codigo)`: exactamente 14 dígitos, o 422;
  - `validar_grado_para_nivel(nivel, grado)`: primaria de 1 a 6 y secundaria de 1 a 5, o 422;
  - `validar_matricula_nueva(existente)`: si ya hay matrícula, 409.
- `personas/reglas.py`:
  - `validar_ficha(ficha_existente, codigo, codigo_ocupado_por_otro)`: si ya existe ficha con otro código, 409; si el código lo tiene otra persona, 409;
  - `validar_vinculo(rol_apoderado, rol_estudiante, tiene_ficha, ya_vinculado)`: rol incorrecto 422; sin ficha o duplicado 409.
- El cambio de principal se resuelve en el service: al marcar uno como principal, se desmarcan los demás vínculos del mismo estudiante.

### 4. Listado sin matrícula
`personas.service.listar_estudiantes_basicos()` devuelve, para todas las personas con rol `estudiante`: `persona_id`, nombre, DNI, `estudiante_id` y código, si tienen ficha. `matriculas` cruza ese listado con las matrículas del año vigente (una consulta con `IN`, sin N+1) y deja las que no tienen.

Para el tamaño de una I.E. (unos 1,000 estudiantes) basta con una consulta por lado. No se pagina en este cambio.

### 5. Concurrencia e integridad
Dos registros simultáneos de la misma matrícula o del mismo código chocan con las restricciones únicas que ya existen (`uq` de matrícula y de `codigoSiagie`). El repository traduce `IntegrityError` a la excepción de conflicto (409).

No hace falta bloqueo optimista porque no hay edición, solo altas y bajas.

### 6. Auditoría
- **Matrícula:** tipo `Asignación`, que es lo que ya usa `matriculas`. Entidad: el nombre del estudiante. Cambio: `Sin matrícula` → `Matriculada en <grado>.° de <Nivel> <año>`.
- **Vínculo:** tipo `Cuenta`. Entidad: `Vínculo <apoderado> – <estudiante>`. Cambio: `—` → `Vinculado (<parentesco>[, principal])` o `Vinculado` → `Desvinculado`.

### 7. Frontend
- `features/personas/vistas/cuentasAdminVista.tsx`:
  - insignia `Sin matrícula <año>` en las cuentas de estudiante sin matrícula, a partir de `GET /sin-matricula`;
  - diálogo `Matricular` con código, nivel y grado; los errores se muestran por campo desde el Problem Details;
  - diálogo `Hijos vinculados` con buscador de estudiantes (el listado de cuentas filtrado por rol), parentesco y principal.
- `features/matriculas/componentes/panelNominaSeccionAdmin.tsx`: contador con enlace a `/cuentas?filtro=sin-matricula`.
- El cliente Orval se regenera.

## Risks / Trade-offs

- **[Código SIAGIE mal digitado queda fijo]** → La corrección de fichas queda fuera de este cambio. Mitigación: el formulario pide confirmar el código mostrándolo dos veces. Se registra como mejora siguiente.
- **[Alumnos creados con el nivel o grado equivocado]** → La matrícula existente no se edita aquí. Si no tiene sección y no tiene actividad, el siguiente cambio de integridad puede permitir corregirla. Por ahora: mover de sección no aplica y se documenta.
- **[Desvincular por error corta el acceso de la familia]** → La interfaz pide confirmación y la operación queda en la bitácora con el actor, así que se puede volver a vincular.

## Migration Plan

- Sin migraciones de esquema.
- **Despliegue:** después del cambio 1. En staging, los alumnos ya creados aparecen en `Sin matrícula` y se completan uno por uno desde `Cuentas`.
- **Rollback:** revertir la versión de la API. Los datos creados (fichas, matrículas y vínculos) son válidos para la versión anterior y no hay que borrarlos.

## Open Questions

- Lista de parentescos sugeridos en la interfaz (Padre, Madre, Abuelo/a, Tío/a, Otro). Es un detalle de presentación; la API acepta texto libre de hasta 40 caracteres.
