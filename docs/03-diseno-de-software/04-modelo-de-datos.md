# Modelo de Datos

> **Proyecto:** Portal de Servicios Estudiantiles · **Alcance:** esquema relacional del MVP en PostgreSQL 16+
> **Estado:** vigente · **Versión:** 1.0 · **Fuente de verdad:** `backend/app/modules/<modulo>/models.py` y `backend/migrations/versions/`

El esquema se define desde el código (Code-First) y sigue el [estándar de base de datos](../06-estandares/base-de-datos.md) en `camelCase` ([ADR-010](../01-analisis-de-sistema/07-Decisiones-arquitectonicas.md)). Tiene **32 tablas** repartidas entre los 9 módulos activos del MVP. Cada tabla tiene un único módulo propietario ([ADR-008](../01-analisis-de-sistema/07-Decisiones-arquitectonicas.md)) y su clave primaria es `id` UUID (DA02).

---

## 1. Tablas por módulo propietario

| Módulo | Tablas | Total |
|---|---|---|
| `identidad` | `usuario`, `codigoActivacion`, `avisoPrivacidad` | 3 |
| `personas` | `persona`, `estudiante`, `personal`, `vinculoApoderado` | 4 |
| `institucion` | `anioLectivo`, `trimestre`, `seccion`, `asignatura`, `competencia`, `capacidad`, `asignacionDocente`, `solicitudOperativa` | 8 |
| `matriculas` | `matricula` | 1 |
| `evaluacion` | `actividad`, `criterioSesion`, `resultadoActividad`, `calificacionCriterio`, `nivelTrimestre`, `situacionFinal`, `observacion`, `mensaje`, `respuestaMensaje`, `lecturaMensaje` | 10 |
| `asistencia` | `registroAsistencia`, `justificacionAsistencia` | 2 |
| `reportes` | `libreta`, `exportacionDocumento` | 2 |
| `seguimiento` | `ultimaVisita` | 1 |
| `auditoria` | `eventoAuditoria` | 1 |
| **Total** | | **32** |

Las FK entre módulos se declaran por nombre de tabla, porque RC04 exige integridad referencial. Aun así, el acceso a los datos de otro módulo pasa siempre por su `service`. `seguimiento` compone sus lecturas desde los services de `evaluacion`, `asistencia` e `institucion` y solo guarda la marca de última visita. No hay tabla consolidada por trimestre (ADR-006).

---

## 2. Diagramas entidad-relación

### 2.1 Núcleo: identidad, personas, institución y matrículas

```mermaid
erDiagram
    avisoPrivacidad ||--o{ usuario : "aceptado por"
    usuario ||--o{ codigoActivacion : "se activa con"
    usuario |o--o| persona : "pertenece a"
    persona ||--o| estudiante : "es"
    persona ||--o| personal : "es"
    persona ||--o{ vinculoApoderado : "apoderado"
    estudiante ||--o{ vinculoApoderado : "vinculado"
    anioLectivo ||--|{ trimestre : "tiene 3"
    anioLectivo ||--o{ seccion : "organiza"
    personal |o--o{ seccion : "tutor / auxiliar"
    asignatura |o--o{ competencia : "agrupa"
    competencia ||--o{ capacidad : "se desglosa en"
    seccion ||--o{ asignacionDocente : "recibe"
    asignatura ||--o{ asignacionDocente : "dictada en"
    personal |o--o{ asignacionDocente : "titular / suplente"
    usuario |o--o{ solicitudOperativa : "remite / atiende"
    estudiante ||--o{ matricula : "se matricula"
    anioLectivo ||--o{ matricula : "por año"
    seccion |o--o{ matricula : "asignada (pool si nulo)"
```

### 2.2 Operación: evaluación, asistencia, reportes, seguimiento y auditoría

```mermaid
erDiagram
    seccion ||--o{ actividad : "programa"
    trimestre ||--o{ actividad : "en"
    personal ||--o{ actividad : "crea"
    actividad ||--o{ criterioSesion : "evalúa con"
    capacidad |o--o{ criterioSesion : "mide"
    actividad ||--o{ resultadoActividad : "produce"
    estudiante ||--o{ resultadoActividad : "obtiene"
    resultadoActividad ||--o{ calificacionCriterio : "detalla"
    criterioSesion ||--o{ calificacionCriterio : "califica"
    estudiante ||--o{ nivelTrimestre : "logra"
    competencia ||--o{ nivelTrimestre : "en"
    trimestre ||--o{ nivelTrimestre : "durante"
    estudiante ||--o{ situacionFinal : "anual"
    estudiante ||--o{ observacion : "recibe"
    seccion ||--o{ mensaje : "hilo"
    mensaje ||--o{ respuestaMensaje : "responde"
    mensaje ||--o{ lecturaMensaje : "confirmada"
    estudiante ||--o{ registroAsistencia : "asiste"
    registroAsistencia ||--o{ justificacionAsistencia : "justifica"
    estudiante ||--o{ libreta : "por trimestre"
    seccion ||--o{ exportacionDocumento : "Excel SIAGIE"
    usuario ||--o{ ultimaVisita : "visita"
    estudiante ||--o{ ultimaVisita : "de"
    eventoAuditoria }o..o| usuario : "snapshot sin FK"
```

---

## 3. Diccionario de datos

Columnas comunes que no se repiten en las tablas siguientes:
- `id` UUID, con `gen_random_uuid()` en el servidor.
- `creadoEn` y `actualizadoEn`, ambos `timestamptz`. Las tablas sin `actualizadoEn` se indican en cada caso.

`?` indica columna nula.

### 3.1 `identidad`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `usuario` | `documento` (12), `hashContrasena?` (argon2), `rol` `enumRol`, `estado` `enumEstadoCuenta` = `pendiente`, `versionSesion` int = 0 (ADR-004), `intentosFallidos` int = 0, `bloqueadoHasta?`, `ultimoAcceso?`, `avisoAceptadoId?` → `avisoPrivacidad`, `avisoAceptadoEn?` | `uqUsuarioDocumento` |
| `codigoActivacion` | `usuarioId` → `usuario` (cascade), `codigoHash`, `expiraEn`, `usadoEn?`, `creadoEn` | `ixCodigoActivacionUsuarioId` |
| `avisoPrivacidad` | `numeroVersion` (20), `contenido`, `vigenteDesde`, `creadoEn` | `uqAvisoPrivacidadNumeroVersion` |

### 3.2 `personas`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `persona` | `usuarioId?` → `usuario`, `documento` (12), `nombres`, `apellidos`, `telefono?`, `correo?` | `uqPersonaUsuarioId`, `uqPersonaDocumento` |
| `estudiante` | `personaId` → `persona`, `codigoSiagie` (14 dígitos), `fechaNacimiento?` | `uqEstudianteCodigoSiagie`, `ckEstudianteCodigoSiagieFormato` |
| `personal` | `personaId` → `persona`, `cargo` `enumCargoPersonal`, `activo` = true | `uqPersonalPersonaId` |
| `vinculoApoderado` | `apoderadoId` → `persona`, `estudianteId` → `estudiante`, `parentesco?`, `esPrincipal`, `creadoEn` | `ixVinculoApoderado` (único), `ixVinculoEstudiante` (DA05) |

### 3.3 `institucion`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `anioLectivo` | `anio`, `fechaInicio`, `fechaFin`, `vigente` | `uqAnioLectivoAnio`, `ckAnioLectivoAnioRango`, `ixAnioLectivoVigente` (único parcial `WHERE "vigente"`: un solo año vigente) |
| `trimestre` | `anioLectivoId`, `numero` 1–3, `nombre`, `fechaInicio`, `fechaFin`, `estado` `enumEstadoTrimestre` = `aperturado`, `libretaPublicada`, `libretaPublicadaEn?`, `reabierto`, `motivoReapertura?`, `documentoUgel?`, **`version`** = 1 | `uqTrimestreAnioLectivoIdNumero`, `ckTrimestreNumeroRango` |
| `seccion` | `anioLectivoId`, `nivel` `enumNivelEducativo`, `grado`, `letra` A–P, `tutorId?` y `auxiliarId?` → `personal` | `uqSeccionAnioLectivoIdNivelGradoLetra`, `ckSeccionLetraValida`, `ckSeccionGradoSegunNivel` (primaria 1–6, secundaria 1–5) |
| `asignatura` | `nombre`, `nivel`, `activa` = true (un área inactiva no se ofrece en la plana docente) | `uqAsignaturaNombreNivel` |
| `competencia` | `asignaturaId?`, `codigo` (`C<n>`, número oficial del CNEB), `nombre`, `esTransversal`, `orden` | `ckCompetenciaAsignaturaSegunTipo` (las transversales no tienen asignatura), `uqCompetenciaAsignaturaIdCodigo`, `ixCompetenciaTransversalCodigo` (único parcial `WHERE "esTransversal"`) |
| `capacidad` | `competenciaId`, `nombre`, `orden` | `ixCapacidadCompetenciaId`, `uqCapacidadCompetenciaIdNombre` |
| `asignacionDocente` | `seccionId`, `asignaturaId`, `titularId?`, `suplenteId?` → `personal` | `uqAsignacionDocenteSeccionIdAsignaturaId` |
| `solicitudOperativa` | `tipo` `enumTipoSolicitud`, `remitenteId?`, `remitenteNombre`, `asunto`, `detalle`, `rutaDestino?`, `leida`, `atendida`, `atendidaEn?`, `atendidaPorId?` | `ixSolicitudAtendidaCreadoEn` (RF31) |

El catálogo CNEB oficial (áreas, competencias y capacidades) es un dato de referencia que carga la migración `0004_datos_catalogo_cneb` desde `backend/migrations/datos/cneb_2016.py`, de forma idempotente y sin cambiar los `id` existentes. El Administrador no lo edita; solo activa o desactiva áreas (RF03).

### 3.4 `matriculas`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `matricula` | `estudianteId`, `anioLectivoId`, `seccionId?` (nulo = pool), `nivel`, `grado`, `estado` `enumEstadoMatricula` = `activo`, `observacion?` | `uqMatriculaEstudianteIdAnioLectivoId`, `ixMatriculaSeccionEstado`, `ixMatriculaPool` (parcial `WHERE "seccionId" IS NULL`) |

### 3.5 `evaluacion`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `actividad` | `seccionId`, `asignaturaId`, `trimestreId`, `docenteId`, `competenciaId?`, `tipo` `enumTipoActividad`, `titulo`, `descripcion?`, `fechaActividad`, `fechaEntrega?`, `estado` `enumEstadoPublicacion`, `publicadaEn?` | `ixActividadSeccionTrimestreEstado` |
| `criterioSesion` | `actividadId` (cascade), `capacidadId?`, `descripcion`, `orden` (sin marcas de tiempo) | `ixCriterioSesionActividadId` |
| `resultadoActividad` | `actividadId`, `estudianteId`, `estado` `enumEstadoResultado`, `nivel?` `enumNivelLogro`, `comentario?`, `calificadoEn?`, **`version`** = 1 | `uqResultadoActividadActividadIdEstudianteId`, `ixResultadoEstudianteEstado` |
| `calificacionCriterio` | `resultadoActividadId` (cascade), `criterioSesionId`, `nivel` | `uqCalificacionCriterioResultadoActividadIdCriterioSesionId` |
| `nivelTrimestre` | `estudianteId`, `competenciaId`, `trimestreId`, `seccionId`, `nivelSugerido?` (mediana de capacidades), `nivel?` (confirmado), `conclusionDescriptiva?`, `estado`, `confirmadoPorId?`, `confirmadoEn?`, **`version`** = 1 | `uqNivelTrimestreEstudianteIdCompetenciaIdTrimestreId`, `ixNivelTrimestreEstudianteTrimestre` |
| `situacionFinal` | `estudianteId`, `anioLectivoId`, `codigo` `enumSituacionFinal`, `observacion?`, `calculadaEn` | `uqSituacionFinalEstudianteIdAnioLectivoId` |
| `observacion` | `estudianteId`, `seccionId`, `trimestreId`, `docenteId`, `tipo` `enumTipoObservacion`, `descripcion`, `estado`, `publicadaEn?` | `ixObservacionEstudianteTrimestre` |
| `mensaje` | `seccionId`, `autorId` → `usuario`, `estudianteId?`, `tipo` `enumTipoMensaje`, `asunto`, `cuerpo`, `estado`, `publicadoEn?` | `ixMensajeSeccionCreadoEn`, `ixMensajeEstudianteId` |
| `respuestaMensaje` | `mensajeId` (cascade), `autorId`, `cuerpo`, `creadoEn` | `ixRespuestaMensajeMensajeId` |
| `lecturaMensaje` | `mensajeId` (cascade), `usuarioId`, `leidoEn` | `uqLecturaMensajeMensajeIdUsuarioId` |

### 3.6 `asistencia`, `reportes`, `seguimiento` y `auditoria`

| Tabla | Columnas | Restricciones e índices |
|---|---|---|
| `registroAsistencia` | `estudianteId`, `seccionId`, `fecha`, `codigo` `enumCodigoAsistencia`, `registradoPorId` → `personal`, `observacion?` | `ixAsistenciaEstudianteFecha` (único: un registro diario, RF19), `ixAsistenciaSeccionFecha` |
| `justificacionAsistencia` | `registroAsistenciaId`, `estudianteId`, `solicitanteId` → `usuario`, `motivo` (solo texto, RF20), `estado` `enumEstadoJustificacion`, `respuesta?`, `resueltaPorId?`, `resueltaEn?` | `ixJustificacionAsistenciaRegistroAsistenciaId` |
| `libreta` | `estudianteId`, `trimestreId`, `seccionId`, `estado` `enumEstadoDocumento`, `rutaStorageUuid?` (ADR-002), `claveIdempotencia` (ADR-003), `generadaEn?`, `publicadaEn?` | `uqLibretaEstudianteIdTrimestreId`, `uqLibretaClaveIdempotencia` |
| `exportacionDocumento` | `seccionId`, `trimestreId`, `solicitadoPorId`, `formato` `enumFormatoExportacion`, `estado`, `rutaStorageUuid?`, `claveIdempotencia`, `generadoEn?` | `uqExportacionDocumentoClaveIdempotencia` |
| `ultimaVisita` | `usuarioId`, `estudianteId`, `visitadoEn` | `uqUltimaVisitaUsuarioIdEstudianteId` |
| `eventoAuditoria` | `ocurridoEn`, `usuarioId?` (sin FK), `usuarioNombre`, `rol`, `tipo`, `entidad`, `entidadId?`, `valorAnterior?` JSONB, `valorNuevo?` JSONB, `ipOrigen?` INET; sin `creadoEn` ni `actualizadoEn` | `ixAuditoriaOcurridoEnDesc`, `ixAuditoriaTipoOcurridoEn`, `ixAuditoriaEntidadId`. `portalApp` no tiene `UPDATE` ni `DELETE` (ADR-005) |

---

## 4. Tipos enumerados

Los valores físicos van en `camelCase` ASCII. La etiqueta visible la resuelven `schemas.py`/`repository.py`.

| Tipo | Valores físicos → etiqueta |
|---|---|
| `enumRol` | `administrador` → Administrador, `direccion` → Dirección, `secretariaAcademica` → Secretaría Académica, `docente`, `auxiliar`, `apoderado`, `estudiante` |
| `enumEstadoCuenta` | `pendiente`, `activa`, `bloqueada` |
| `enumCargoPersonal` | `administrador`, `direccion`, `secretariaAcademica`, `docente`, `auxiliar` |
| `enumNivelEducativo` (compartido, `core/tipos_bd.py`) | `primaria` → Primaria, `secundaria` → Secundaria |
| `enumEstadoTrimestre` | `aperturado` → Aperturado, `enEvaluacion` → En Evaluación, `cierrePreliminar` → Cierre Preliminar, `cerrado` → Cerrado |
| `enumTipoSolicitud` | `cuenta` → Cuenta, `asignacion` → Asignación, `reapertura` → Reapertura, `catalogo` → Catálogo |
| `enumEstadoMatricula` | `activo` → Activo, `retirado` → Retirado, `trasladado` → Trasladado |
| `enumNivelLogro` | `ad` → AD, `a` → A, `b` → B, `c` → C |
| `enumEstadoPublicacion` | `borrador`, `publicada` |
| `enumTipoActividad` | `trabajo` → trabajo, `sesionClase` → sesion_clase |
| `enumEstadoResultado` | `pendiente`, `entregado`, `calificado` (el estado `vencido` se deriva de `fechaEntrega`) |
| `enumSituacionFinal` | `pro` → PRO, `per` → PER, `rr` → RR |
| `enumTipoObservacion` | `positiva` → Positiva, `porMejorar` → Por mejorar |
| `enumTipoMensaje` | `tarea`, `recordatorio`, `observacionPositiva`, `observacionPorMejorar`, `aviso` |
| `enumCodigoAsistencia` | `p` → P, `t` → T, `f` → F, `fj` → FJ, `tj` → TJ, `fe` → FE |
| `enumEstadoJustificacion` | `enRevision` → en_revision, `aprobada`, `rechazada` |
| `enumEstadoDocumento` | `pendiente`, `generado`, `publicado`, `fallido` |
| `enumFormatoExportacion` | `excelSiagie` → excel_siagie, `actaPreliminar` → acta_preliminar |

---

## 5. Índices, concurrencia y auditoría

- **Lecturas sin caché (ADR-006, AC01).** Las consultas por estudiante y trimestre del endpoint agregado de `seguimiento` usan:
  - `ixNivelTrimestreEstudianteTrimestre`, `ixObservacionEstudianteTrimestre` e `ixResultadoEstudianteEstado`;
  - el calendario de asistencia: `ixAsistenciaEstudianteFecha`;
  - la cuadrícula del auxiliar: `ixAsistenciaSeccionFecha`;
  - las listas del docente: `ixActividadSeccionTrimestreEstado` e `ixMensajeSeccionCreadoEn`;
  - la nómina: `ixMatriculaSeccionEstado` y el índice parcial `ixMatriculaPool`.
- **Bloqueo optimista.** La columna `version` existe en `trimestre`, `resultadoActividad` y `nivelTrimestre`. El `repository` actualiza con `WHERE "version" = :leida` y la incrementa; si la versión no coincide, devuelve un conflicto (409).
- **Pool acotado (ADR-007).** `DB_POOL_SIZE=5` y `DB_MAX_OVERFLOW=5` por instancia, con `pool_pre_ping`. El tope de instancias de Cloud Run × 10 conexiones debe quedar bajo el límite de Cloud SQL.
- **Bitácora (ADR-005, RF18).** `eventoAuditoria` es append-only por permisos (`portalApp` solo tiene `INSERT` y `SELECT`) y guarda un snapshot del usuario. La migración inicial habilita `pgcrypto` (RC04); el cifrado de columnas concretas se decide al construir cada `repository.py`.

---

## 6. Trazabilidad

| Requisito | Tablas |
|---|---|
| RF01 (vista familiar multi-hijo, DA05) | `vinculoApoderado` |
| RF03 (catálogo escolar) | `seccion`, `asignatura`, `competencia`, `capacidad` |
| RF04 (titulares, suplentes y tutor) | `asignacionDocente`, `seccion` (`tutorId`, `auxiliarId`) |
| RF05 (año lectivo en tres trimestres y estados) | `anioLectivo`, `trimestre` |
| RF06, RF23 (cuadrícula docente, actividades y sesiones) | `actividad`, `criterioSesion`, `resultadoActividad`, `calificacionCriterio` |
| RF07 (nivel sugerido por mediana) | `nivelTrimestre` (`nivelSugerido`), `calificacionCriterio`, `capacidad` |
| RF08 (validación y modificaciones concurrentes) | restricciones `ck*`/`uq*` y columna `version` |
| RF14 (autenticación y 7 roles) | `usuario`, `codigoActivacion`, `persona`, `personal` |
| RF15, RF27 (libreta PDF y su publicación) | `libreta`, `trimestre` (`libretaPublicada`) |
| RF16 (Excel para el SIAGIE) | `exportacionDocumento` |
| RF18 (bitácora de auditoría) | `eventoAuditoria` |
| RF19, RF20 (asistencia diaria, consulta y justificaciones) | `registroAsistencia`, `justificacionAsistencia` |
| RF21 (nómina del SIAGIE) | `estudiante`, `matricula` |
| RF22 (conclusión descriptiva) | `nivelTrimestre` (`conclusionDescriptiva`) |
| RF24 (observaciones) | `observacion` |
| RF25 (mensajes, respuestas y lectura) | `mensaje`, `respuestaMensaje`, `lecturaMensaje` |
| RF26 (novedades desde la última visita) | `ultimaVisita` |
| RF28 (situación final) | `situacionFinal` |
| RF29 (aviso de privacidad) | `avisoPrivacidad`, `usuario` (`avisoAceptadoId`) |
| RF30 (reapertura con motivo y UGEL) | `trimestre` (`reabierto`, `motivoReapertura`, `documentoUgel`) |
| RF31 (consulta por sección y bandeja del Administrador) | `seccion`, `solicitudOperativa` |

**Fuera de alcance (RC08):** no hay tablas de admisión, traslados, documentos adjuntos, pagos ni integración API con SIAGIE. Los módulos diferidos `admision` y `documentos` crearán las suyas en versiones posteriores.
