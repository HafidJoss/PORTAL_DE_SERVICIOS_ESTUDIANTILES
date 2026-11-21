"""Esquema inicial del MVP: 32 tablas de los 9 módulos (ADR-008, ADR-010).

Revisada a mano sobre la autogeneración:
- crea la extensión pgcrypto (RC04) y los tipos enum* una sola vez (hay tipos compartidos entre tablas);
- otorga permisos al rol portalApp sin UPDATE/DELETE sobre "eventoAuditoria" (ADR-005);
- downgrade() elimina tablas, tipos y extensión sin dejar objetos huérfanos.

Revisión: 0001
Anterior: ninguna
Creada: 2026-11-20 20:25:13.540615
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0001'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROL_APLICACION = 'portalApp'

ENUMS: dict[str, tuple[str, ...]] = {
    'enumNivelEducativo': ('primaria', 'secundaria'),
    'enumEstadoTrimestre': ('aperturado', 'enEvaluacion', 'cierrePreliminar', 'cerrado'),
    'enumRol': ('administrador', 'direccion', 'secretariaAcademica', 'docente', 'auxiliar', 'apoderado', 'estudiante'),
    'enumEstadoCuenta': ('pendiente', 'activa', 'bloqueada'),
    'enumTipoSolicitud': ('cuenta', 'asignacion', 'reapertura', 'catalogo'),
    'enumCargoPersonal': ('administrador', 'direccion', 'secretariaAcademica', 'docente', 'auxiliar'),
    'enumSituacionFinal': ('pro', 'per', 'rr'),
    'enumTipoActividad': ('trabajo', 'sesionClase'),
    'enumEstadoPublicacion': ('borrador', 'publicada'),
    'enumFormatoExportacion': ('excelSiagie', 'actaPreliminar'),
    'enumEstadoDocumento': ('pendiente', 'generado', 'publicado', 'fallido'),
    'enumEstadoMatricula': ('activo', 'retirado', 'trasladado'),
    'enumTipoMensaje': ('tarea', 'recordatorio', 'observacionPositiva', 'observacionPorMejorar', 'aviso'),
    'enumNivelLogro': ('ad', 'a', 'b', 'c'),
    'enumTipoObservacion': ('positiva', 'porMejorar'),
    'enumCodigoAsistencia': ('p', 't', 'f', 'fj', 'tj', 'fe'),
    'enumEstadoJustificacion': ('enRevision', 'aprobada', 'rechazada'),
    'enumEstadoResultado': ('pendiente', 'entregado', 'calificado'),
}


def _enum(nombre: str) -> postgresql.ENUM:
    return postgresql.ENUM(*ENUMS[nombre], name=nombre, create_type=False)


PERMISOS_APLICACION = f"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROL_APLICACION}') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{ROL_APLICACION}";
        REVOKE UPDATE, DELETE, TRUNCATE ON "eventoAuditoria" FROM "{ROL_APLICACION}";
        REVOKE ALL ON alembic_version FROM "{ROL_APLICACION}";
    END IF;
END $$;
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    for nombre, valores in ENUMS.items():
        postgresql.ENUM(*valores, name=nombre).create(op.get_bind(), checkfirst=True)

    op.create_table('anioLectivo',
    sa.Column('anio', sa.SmallInteger(), nullable=False),
    sa.Column('fechaInicio', sa.Date(), nullable=False),
    sa.Column('fechaFin', sa.Date(), nullable=False),
    sa.Column('vigente', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('"anio" BETWEEN 2020 AND 2100', name=op.f('ckAnioLectivoAnioRango')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkAnioLectivo')),
    sa.UniqueConstraint('anio', name=op.f('uqAnioLectivoAnio'))
    )
    op.create_table('asignatura',
    sa.Column('nombre', sa.String(length=80), nullable=False),
    sa.Column('nivel', _enum('enumNivelEducativo'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pkAsignatura')),
    sa.UniqueConstraint('nombre', 'nivel', name=op.f('uqAsignaturaNombreNivel'))
    )
    op.create_table('avisoPrivacidad',
    sa.Column('numeroVersion', sa.String(length=20), nullable=False),
    sa.Column('contenido', sa.Text(), nullable=False),
    sa.Column('vigenteDesde', sa.Date(), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pkAvisoPrivacidad')),
    sa.UniqueConstraint('numeroVersion', name=op.f('uqAvisoPrivacidadNumeroVersion'))
    )
    op.create_table('eventoAuditoria',
    sa.Column('ocurridoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('usuarioId', sa.Uuid(), nullable=True),
    sa.Column('usuarioNombre', sa.String(length=160), nullable=False),
    sa.Column('rol', sa.String(length=40), nullable=False),
    sa.Column('tipo', sa.String(length=40), nullable=False),
    sa.Column('entidad', sa.String(length=80), nullable=False),
    sa.Column('entidadId', sa.Uuid(), nullable=True),
    sa.Column('valorAnterior', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('valorNuevo', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ipOrigen', postgresql.INET(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pkEventoAuditoria'))
    )
    op.create_index('ixAuditoriaEntidadId', 'eventoAuditoria', ['entidad', 'entidadId'], unique=False)
    op.create_index('ixAuditoriaOcurridoEnDesc', 'eventoAuditoria', [sa.literal_column('"ocurridoEn" DESC')], unique=False)
    op.create_index('ixAuditoriaTipoOcurridoEn', 'eventoAuditoria', ['tipo', 'ocurridoEn'], unique=False)
    op.create_table('competencia',
    sa.Column('asignaturaId', sa.Uuid(), nullable=True),
    sa.Column('codigo', sa.String(length=10), nullable=False),
    sa.Column('nombre', sa.String(length=255), nullable=False),
    sa.Column('esTransversal', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('orden', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('("esTransversal" AND "asignaturaId" IS NULL) OR (NOT "esTransversal" AND "asignaturaId" IS NOT NULL)', name=op.f('ckCompetenciaAsignaturaSegunTipo')),
    sa.ForeignKeyConstraint(['asignaturaId'], ['asignatura.id'], name=op.f('fkCompetenciaAsignaturaId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkCompetencia'))
    )
    op.create_index(op.f('ixCompetenciaAsignaturaId'), 'competencia', ['asignaturaId'], unique=False)
    op.create_table('trimestre',
    sa.Column('anioLectivoId', sa.Uuid(), nullable=False),
    sa.Column('numero', sa.SmallInteger(), nullable=False),
    sa.Column('nombre', sa.String(length=40), nullable=False),
    sa.Column('fechaInicio', sa.Date(), nullable=False),
    sa.Column('fechaFin', sa.Date(), nullable=False),
    sa.Column('estado', _enum('enumEstadoTrimestre'), server_default=sa.text("'aperturado'"), nullable=False),
    sa.Column('libretaPublicada', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('libretaPublicadaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reabierto', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('motivoReapertura', sa.Text(), nullable=True),
    sa.Column('documentoUgel', sa.String(length=60), nullable=True),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('"numero" BETWEEN 1 AND 3', name=op.f('ckTrimestreNumeroRango')),
    sa.ForeignKeyConstraint(['anioLectivoId'], ['anioLectivo.id'], name=op.f('fkTrimestreAnioLectivoId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkTrimestre')),
    sa.UniqueConstraint('anioLectivoId', 'numero', name=op.f('uqTrimestreAnioLectivoIdNumero'))
    )
    op.create_table('usuario',
    sa.Column('documento', sa.String(length=12), nullable=False),
    sa.Column('hashContrasena', sa.String(length=255), nullable=True),
    sa.Column('rol', _enum('enumRol'), nullable=False),
    sa.Column('estado', _enum('enumEstadoCuenta'), server_default=sa.text("'pendiente'"), nullable=False),
    sa.Column('versionSesion', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('intentosFallidos', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('bloqueadoHasta', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ultimoAcceso', sa.DateTime(timezone=True), nullable=True),
    sa.Column('avisoAceptadoId', sa.Uuid(), nullable=True),
    sa.Column('avisoAceptadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['avisoAceptadoId'], ['avisoPrivacidad.id'], name=op.f('fkUsuarioAvisoAceptadoId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkUsuario')),
    sa.UniqueConstraint('documento', name=op.f('uqUsuarioDocumento'))
    )
    op.create_table('capacidad',
    sa.Column('competenciaId', sa.Uuid(), nullable=False),
    sa.Column('nombre', sa.String(length=255), nullable=False),
    sa.Column('orden', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['competenciaId'], ['competencia.id'], name=op.f('fkCapacidadCompetenciaId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkCapacidad'))
    )
    op.create_index(op.f('ixCapacidadCompetenciaId'), 'capacidad', ['competenciaId'], unique=False)
    op.create_table('codigoActivacion',
    sa.Column('usuarioId', sa.Uuid(), nullable=False),
    sa.Column('codigoHash', sa.String(length=255), nullable=False),
    sa.Column('expiraEn', sa.DateTime(timezone=True), nullable=False),
    sa.Column('usadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['usuarioId'], ['usuario.id'], name=op.f('fkCodigoActivacionUsuarioId'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pkCodigoActivacion'))
    )
    op.create_index(op.f('ixCodigoActivacionUsuarioId'), 'codigoActivacion', ['usuarioId'], unique=False)
    op.create_table('persona',
    sa.Column('usuarioId', sa.Uuid(), nullable=True),
    sa.Column('documento', sa.String(length=12), nullable=False),
    sa.Column('nombres', sa.String(length=120), nullable=False),
    sa.Column('apellidos', sa.String(length=120), nullable=False),
    sa.Column('telefono', sa.String(length=20), nullable=True),
    sa.Column('correo', sa.String(length=160), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['usuarioId'], ['usuario.id'], name=op.f('fkPersonaUsuarioId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkPersona')),
    sa.UniqueConstraint('documento', name=op.f('uqPersonaDocumento')),
    sa.UniqueConstraint('usuarioId', name=op.f('uqPersonaUsuarioId'))
    )
    op.create_table('solicitudOperativa',
    sa.Column('tipo', _enum('enumTipoSolicitud'), nullable=False),
    sa.Column('remitenteId', sa.Uuid(), nullable=True),
    sa.Column('remitenteNombre', sa.String(length=160), nullable=False),
    sa.Column('asunto', sa.String(length=200), nullable=False),
    sa.Column('detalle', sa.Text(), nullable=False),
    sa.Column('rutaDestino', sa.String(length=200), nullable=True),
    sa.Column('leida', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('atendida', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('atendidaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('atendidaPorId', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['atendidaPorId'], ['usuario.id'], name=op.f('fkSolicitudOperativaAtendidaPorId')),
    sa.ForeignKeyConstraint(['remitenteId'], ['usuario.id'], name=op.f('fkSolicitudOperativaRemitenteId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkSolicitudOperativa'))
    )
    op.create_index('ixSolicitudAtendidaCreadoEn', 'solicitudOperativa', ['atendida', 'creadoEn'], unique=False)
    op.create_table('estudiante',
    sa.Column('personaId', sa.Uuid(), nullable=False),
    sa.Column('codigoSiagie', sa.String(length=14), nullable=False),
    sa.Column('fechaNacimiento', sa.Date(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('"codigoSiagie" ~ \'^[0-9]{14}$\'', name=op.f('ckEstudianteCodigoSiagieFormato')),
    sa.ForeignKeyConstraint(['personaId'], ['persona.id'], name=op.f('fkEstudiantePersonaId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkEstudiante')),
    sa.UniqueConstraint('codigoSiagie', name=op.f('uqEstudianteCodigoSiagie')),
    sa.UniqueConstraint('personaId', name=op.f('uqEstudiantePersonaId'))
    )
    op.create_table('personal',
    sa.Column('personaId', sa.Uuid(), nullable=False),
    sa.Column('cargo', _enum('enumCargoPersonal'), nullable=False),
    sa.Column('activo', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['personaId'], ['persona.id'], name=op.f('fkPersonalPersonaId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkPersonal')),
    sa.UniqueConstraint('personaId', name=op.f('uqPersonalPersonaId'))
    )
    op.create_table('seccion',
    sa.Column('anioLectivoId', sa.Uuid(), nullable=False),
    sa.Column('nivel', _enum('enumNivelEducativo'), nullable=False),
    sa.Column('grado', sa.SmallInteger(), nullable=False),
    sa.Column('letra', sa.String(length=1), nullable=False),
    sa.Column('tutorId', sa.Uuid(), nullable=True),
    sa.Column('auxiliarId', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('"letra" ~ \'^[A-P]$\'', name=op.f('ckSeccionLetraValida')),
    sa.CheckConstraint('("nivel" = \'primaria\' AND "grado" BETWEEN 1 AND 6) OR ("nivel" = \'secundaria\' AND "grado" BETWEEN 1 AND 5)', name=op.f('ckSeccionGradoSegunNivel')),
    sa.ForeignKeyConstraint(['anioLectivoId'], ['anioLectivo.id'], name=op.f('fkSeccionAnioLectivoId')),
    sa.ForeignKeyConstraint(['auxiliarId'], ['personal.id'], name=op.f('fkSeccionAuxiliarId')),
    sa.ForeignKeyConstraint(['tutorId'], ['personal.id'], name=op.f('fkSeccionTutorId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkSeccion')),
    sa.UniqueConstraint('anioLectivoId', 'nivel', 'grado', 'letra', name=op.f('uqSeccionAnioLectivoIdNivelGradoLetra'))
    )
    op.create_table('situacionFinal',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('anioLectivoId', sa.Uuid(), nullable=False),
    sa.Column('codigo', _enum('enumSituacionFinal'), nullable=False),
    sa.Column('observacion', sa.Text(), nullable=True),
    sa.Column('calculadaEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['anioLectivoId'], ['anioLectivo.id'], name=op.f('fkSituacionFinalAnioLectivoId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkSituacionFinalEstudianteId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkSituacionFinal')),
    sa.UniqueConstraint('estudianteId', 'anioLectivoId', name=op.f('uqSituacionFinalEstudianteIdAnioLectivoId'))
    )
    op.create_table('ultimaVisita',
    sa.Column('usuarioId', sa.Uuid(), nullable=False),
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('visitadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkUltimaVisitaEstudianteId')),
    sa.ForeignKeyConstraint(['usuarioId'], ['usuario.id'], name=op.f('fkUltimaVisitaUsuarioId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkUltimaVisita')),
    sa.UniqueConstraint('usuarioId', 'estudianteId', name=op.f('uqUltimaVisitaUsuarioIdEstudianteId'))
    )
    op.create_table('vinculoApoderado',
    sa.Column('apoderadoId', sa.Uuid(), nullable=False),
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('parentesco', sa.String(length=40), nullable=True),
    sa.Column('esPrincipal', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['apoderadoId'], ['persona.id'], name=op.f('fkVinculoApoderadoApoderadoId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkVinculoApoderadoEstudianteId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkVinculoApoderado'))
    )
    op.create_index('ixVinculoApoderado', 'vinculoApoderado', ['apoderadoId', 'estudianteId'], unique=True)
    op.create_index('ixVinculoEstudiante', 'vinculoApoderado', ['estudianteId'], unique=False)
    op.create_table('actividad',
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('asignaturaId', sa.Uuid(), nullable=False),
    sa.Column('trimestreId', sa.Uuid(), nullable=False),
    sa.Column('docenteId', sa.Uuid(), nullable=False),
    sa.Column('competenciaId', sa.Uuid(), nullable=True),
    sa.Column('tipo', _enum('enumTipoActividad'), nullable=False),
    sa.Column('titulo', sa.String(length=200), nullable=False),
    sa.Column('descripcion', sa.Text(), nullable=True),
    sa.Column('fechaActividad', sa.Date(), nullable=False),
    sa.Column('fechaEntrega', sa.Date(), nullable=True),
    sa.Column('estado', _enum('enumEstadoPublicacion'), server_default=sa.text("'borrador'"), nullable=False),
    sa.Column('publicadaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['asignaturaId'], ['asignatura.id'], name=op.f('fkActividadAsignaturaId')),
    sa.ForeignKeyConstraint(['competenciaId'], ['competencia.id'], name=op.f('fkActividadCompetenciaId')),
    sa.ForeignKeyConstraint(['docenteId'], ['personal.id'], name=op.f('fkActividadDocenteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkActividadSeccionId')),
    sa.ForeignKeyConstraint(['trimestreId'], ['trimestre.id'], name=op.f('fkActividadTrimestreId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkActividad'))
    )
    op.create_index(op.f('ixActividadDocenteId'), 'actividad', ['docenteId'], unique=False)
    op.create_index('ixActividadSeccionTrimestreEstado', 'actividad', ['seccionId', 'trimestreId', 'estado'], unique=False)
    op.create_table('asignacionDocente',
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('asignaturaId', sa.Uuid(), nullable=False),
    sa.Column('titularId', sa.Uuid(), nullable=True),
    sa.Column('suplenteId', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['asignaturaId'], ['asignatura.id'], name=op.f('fkAsignacionDocenteAsignaturaId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkAsignacionDocenteSeccionId')),
    sa.ForeignKeyConstraint(['suplenteId'], ['personal.id'], name=op.f('fkAsignacionDocenteSuplenteId')),
    sa.ForeignKeyConstraint(['titularId'], ['personal.id'], name=op.f('fkAsignacionDocenteTitularId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkAsignacionDocente')),
    sa.UniqueConstraint('seccionId', 'asignaturaId', name=op.f('uqAsignacionDocenteSeccionIdAsignaturaId'))
    )
    op.create_index(op.f('ixAsignacionDocenteTitularId'), 'asignacionDocente', ['titularId'], unique=False)
    op.create_table('exportacionDocumento',
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('trimestreId', sa.Uuid(), nullable=False),
    sa.Column('solicitadoPorId', sa.Uuid(), nullable=False),
    sa.Column('formato', _enum('enumFormatoExportacion'), nullable=False),
    sa.Column('estado', _enum('enumEstadoDocumento'), server_default=sa.text("'pendiente'"), nullable=False),
    sa.Column('rutaStorageUuid', sa.Uuid(), nullable=True),
    sa.Column('claveIdempotencia', sa.String(length=120), nullable=False),
    sa.Column('generadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkExportacionDocumentoSeccionId')),
    sa.ForeignKeyConstraint(['solicitadoPorId'], ['usuario.id'], name=op.f('fkExportacionDocumentoSolicitadoPorId')),
    sa.ForeignKeyConstraint(['trimestreId'], ['trimestre.id'], name=op.f('fkExportacionDocumentoTrimestreId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkExportacionDocumento')),
    sa.UniqueConstraint('claveIdempotencia', name=op.f('uqExportacionDocumentoClaveIdempotencia')),
    sa.UniqueConstraint('rutaStorageUuid', name=op.f('uqExportacionDocumentoRutaStorageUuid'))
    )
    op.create_index(op.f('ixExportacionDocumentoSeccionId'), 'exportacionDocumento', ['seccionId'], unique=False)
    op.create_table('libreta',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('trimestreId', sa.Uuid(), nullable=False),
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('estado', _enum('enumEstadoDocumento'), server_default=sa.text("'pendiente'"), nullable=False),
    sa.Column('rutaStorageUuid', sa.Uuid(), nullable=True),
    sa.Column('claveIdempotencia', sa.String(length=120), nullable=False),
    sa.Column('generadaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('publicadaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkLibretaEstudianteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkLibretaSeccionId')),
    sa.ForeignKeyConstraint(['trimestreId'], ['trimestre.id'], name=op.f('fkLibretaTrimestreId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkLibreta')),
    sa.UniqueConstraint('claveIdempotencia', name=op.f('uqLibretaClaveIdempotencia')),
    sa.UniqueConstraint('estudianteId', 'trimestreId', name=op.f('uqLibretaEstudianteIdTrimestreId')),
    sa.UniqueConstraint('rutaStorageUuid', name=op.f('uqLibretaRutaStorageUuid'))
    )
    op.create_index(op.f('ixLibretaSeccionId'), 'libreta', ['seccionId'], unique=False)
    op.create_table('matricula',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('anioLectivoId', sa.Uuid(), nullable=False),
    sa.Column('seccionId', sa.Uuid(), nullable=True),
    sa.Column('nivel', _enum('enumNivelEducativo'), nullable=False),
    sa.Column('grado', sa.SmallInteger(), nullable=False),
    sa.Column('estado', _enum('enumEstadoMatricula'), server_default=sa.text("'activo'"), nullable=False),
    sa.Column('observacion', sa.String(length=200), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['anioLectivoId'], ['anioLectivo.id'], name=op.f('fkMatriculaAnioLectivoId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkMatriculaEstudianteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkMatriculaSeccionId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkMatricula')),
    sa.UniqueConstraint('estudianteId', 'anioLectivoId', name=op.f('uqMatriculaEstudianteIdAnioLectivoId'))
    )
    op.create_index('ixMatriculaPool', 'matricula', ['anioLectivoId', 'nivel', 'grado'], unique=False, postgresql_where=sa.text('"seccionId" IS NULL'))
    op.create_index('ixMatriculaSeccionEstado', 'matricula', ['seccionId', 'estado'], unique=False)
    op.create_table('mensaje',
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('autorId', sa.Uuid(), nullable=False),
    sa.Column('estudianteId', sa.Uuid(), nullable=True),
    sa.Column('tipo', _enum('enumTipoMensaje'), nullable=False),
    sa.Column('asunto', sa.String(length=200), nullable=False),
    sa.Column('cuerpo', sa.Text(), nullable=False),
    sa.Column('estado', _enum('enumEstadoPublicacion'), server_default=sa.text("'borrador'"), nullable=False),
    sa.Column('publicadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['autorId'], ['usuario.id'], name=op.f('fkMensajeAutorId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkMensajeEstudianteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkMensajeSeccionId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkMensaje'))
    )
    op.create_index(op.f('ixMensajeEstudianteId'), 'mensaje', ['estudianteId'], unique=False)
    op.create_index('ixMensajeSeccionCreadoEn', 'mensaje', ['seccionId', 'creadoEn'], unique=False)
    op.create_table('nivelTrimestre',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('competenciaId', sa.Uuid(), nullable=False),
    sa.Column('trimestreId', sa.Uuid(), nullable=False),
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('nivelSugerido', _enum('enumNivelLogro'), nullable=True),
    sa.Column('nivel', _enum('enumNivelLogro'), nullable=True),
    sa.Column('conclusionDescriptiva', sa.Text(), nullable=True),
    sa.Column('estado', _enum('enumEstadoPublicacion'), server_default=sa.text("'borrador'"), nullable=False),
    sa.Column('confirmadoPorId', sa.Uuid(), nullable=True),
    sa.Column('confirmadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['competenciaId'], ['competencia.id'], name=op.f('fkNivelTrimestreCompetenciaId')),
    sa.ForeignKeyConstraint(['confirmadoPorId'], ['personal.id'], name=op.f('fkNivelTrimestreConfirmadoPorId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkNivelTrimestreEstudianteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkNivelTrimestreSeccionId')),
    sa.ForeignKeyConstraint(['trimestreId'], ['trimestre.id'], name=op.f('fkNivelTrimestreTrimestreId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkNivelTrimestre')),
    sa.UniqueConstraint('estudianteId', 'competenciaId', 'trimestreId', name=op.f('uqNivelTrimestreEstudianteIdCompetenciaIdTrimestreId'))
    )
    op.create_index('ixNivelTrimestreEstudianteTrimestre', 'nivelTrimestre', ['estudianteId', 'trimestreId'], unique=False)
    op.create_index(op.f('ixNivelTrimestreSeccionId'), 'nivelTrimestre', ['seccionId'], unique=False)
    op.create_table('observacion',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('trimestreId', sa.Uuid(), nullable=False),
    sa.Column('docenteId', sa.Uuid(), nullable=False),
    sa.Column('tipo', _enum('enumTipoObservacion'), nullable=False),
    sa.Column('descripcion', sa.Text(), nullable=False),
    sa.Column('estado', _enum('enumEstadoPublicacion'), server_default=sa.text("'borrador'"), nullable=False),
    sa.Column('publicadaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['docenteId'], ['personal.id'], name=op.f('fkObservacionDocenteId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkObservacionEstudianteId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkObservacionSeccionId')),
    sa.ForeignKeyConstraint(['trimestreId'], ['trimestre.id'], name=op.f('fkObservacionTrimestreId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkObservacion'))
    )
    op.create_index('ixObservacionEstudianteTrimestre', 'observacion', ['estudianteId', 'trimestreId'], unique=False)
    op.create_table('registroAsistencia',
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('seccionId', sa.Uuid(), nullable=False),
    sa.Column('fecha', sa.Date(), nullable=False),
    sa.Column('codigo', _enum('enumCodigoAsistencia'), nullable=False),
    sa.Column('registradoPorId', sa.Uuid(), nullable=False),
    sa.Column('observacion', sa.String(length=200), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkRegistroAsistenciaEstudianteId')),
    sa.ForeignKeyConstraint(['registradoPorId'], ['personal.id'], name=op.f('fkRegistroAsistenciaRegistradoPorId')),
    sa.ForeignKeyConstraint(['seccionId'], ['seccion.id'], name=op.f('fkRegistroAsistenciaSeccionId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkRegistroAsistencia'))
    )
    op.create_index('ixAsistenciaEstudianteFecha', 'registroAsistencia', ['estudianteId', 'fecha'], unique=True)
    op.create_index('ixAsistenciaSeccionFecha', 'registroAsistencia', ['seccionId', 'fecha'], unique=False)
    op.create_table('criterioSesion',
    sa.Column('actividadId', sa.Uuid(), nullable=False),
    sa.Column('capacidadId', sa.Uuid(), nullable=True),
    sa.Column('descripcion', sa.String(length=255), nullable=False),
    sa.Column('orden', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['actividadId'], ['actividad.id'], name=op.f('fkCriterioSesionActividadId'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['capacidadId'], ['capacidad.id'], name=op.f('fkCriterioSesionCapacidadId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkCriterioSesion'))
    )
    op.create_index(op.f('ixCriterioSesionActividadId'), 'criterioSesion', ['actividadId'], unique=False)
    op.create_table('justificacionAsistencia',
    sa.Column('registroAsistenciaId', sa.Uuid(), nullable=False),
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('solicitanteId', sa.Uuid(), nullable=False),
    sa.Column('motivo', sa.Text(), nullable=False),
    sa.Column('estado', _enum('enumEstadoJustificacion'), server_default=sa.text("'enRevision'"), nullable=False),
    sa.Column('respuesta', sa.Text(), nullable=True),
    sa.Column('resueltaPorId', sa.Uuid(), nullable=True),
    sa.Column('resueltaEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkJustificacionAsistenciaEstudianteId')),
    sa.ForeignKeyConstraint(['registroAsistenciaId'], ['registroAsistencia.id'], name=op.f('fkJustificacionAsistenciaRegistroAsistenciaId')),
    sa.ForeignKeyConstraint(['resueltaPorId'], ['usuario.id'], name=op.f('fkJustificacionAsistenciaResueltaPorId')),
    sa.ForeignKeyConstraint(['solicitanteId'], ['usuario.id'], name=op.f('fkJustificacionAsistenciaSolicitanteId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkJustificacionAsistencia'))
    )
    op.create_index(op.f('ixJustificacionAsistenciaEstudianteId'), 'justificacionAsistencia', ['estudianteId'], unique=False)
    op.create_index(op.f('ixJustificacionAsistenciaRegistroAsistenciaId'), 'justificacionAsistencia', ['registroAsistenciaId'], unique=False)
    op.create_table('lecturaMensaje',
    sa.Column('mensajeId', sa.Uuid(), nullable=False),
    sa.Column('usuarioId', sa.Uuid(), nullable=False),
    sa.Column('leidoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['mensajeId'], ['mensaje.id'], name=op.f('fkLecturaMensajeMensajeId'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['usuarioId'], ['usuario.id'], name=op.f('fkLecturaMensajeUsuarioId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkLecturaMensaje')),
    sa.UniqueConstraint('mensajeId', 'usuarioId', name=op.f('uqLecturaMensajeMensajeIdUsuarioId'))
    )
    op.create_table('respuestaMensaje',
    sa.Column('mensajeId', sa.Uuid(), nullable=False),
    sa.Column('autorId', sa.Uuid(), nullable=False),
    sa.Column('cuerpo', sa.Text(), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.ForeignKeyConstraint(['autorId'], ['usuario.id'], name=op.f('fkRespuestaMensajeAutorId')),
    sa.ForeignKeyConstraint(['mensajeId'], ['mensaje.id'], name=op.f('fkRespuestaMensajeMensajeId'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pkRespuestaMensaje'))
    )
    op.create_index(op.f('ixRespuestaMensajeMensajeId'), 'respuestaMensaje', ['mensajeId'], unique=False)
    op.create_table('resultadoActividad',
    sa.Column('actividadId', sa.Uuid(), nullable=False),
    sa.Column('estudianteId', sa.Uuid(), nullable=False),
    sa.Column('estado', _enum('enumEstadoResultado'), server_default=sa.text("'pendiente'"), nullable=False),
    sa.Column('nivel', _enum('enumNivelLogro'), nullable=True),
    sa.Column('comentario', sa.Text(), nullable=True),
    sa.Column('calificadoEn', sa.DateTime(timezone=True), nullable=True),
    sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['actividadId'], ['actividad.id'], name=op.f('fkResultadoActividadActividadId')),
    sa.ForeignKeyConstraint(['estudianteId'], ['estudiante.id'], name=op.f('fkResultadoActividadEstudianteId')),
    sa.PrimaryKeyConstraint('id', name=op.f('pkResultadoActividad')),
    sa.UniqueConstraint('actividadId', 'estudianteId', name=op.f('uqResultadoActividadActividadIdEstudianteId'))
    )
    op.create_index('ixResultadoEstudianteEstado', 'resultadoActividad', ['estudianteId', 'estado'], unique=False)
    op.create_table('calificacionCriterio',
    sa.Column('resultadoActividadId', sa.Uuid(), nullable=False),
    sa.Column('criterioSesionId', sa.Uuid(), nullable=False),
    sa.Column('nivel', _enum('enumNivelLogro'), nullable=False),
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('creadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('actualizadoEn', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['criterioSesionId'], ['criterioSesion.id'], name=op.f('fkCalificacionCriterioCriterioSesionId')),
    sa.ForeignKeyConstraint(['resultadoActividadId'], ['resultadoActividad.id'], name=op.f('fkCalificacionCriterioResultadoActividadId'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pkCalificacionCriterio')),
    sa.UniqueConstraint('resultadoActividadId', 'criterioSesionId', name=op.f('uqCalificacionCriterioResultadoActividadIdCriterioSesionId'))
    )

    op.execute(PERMISOS_APLICACION)


def downgrade() -> None:
    op.drop_table('calificacionCriterio')
    op.drop_index('ixResultadoEstudianteEstado', table_name='resultadoActividad')
    op.drop_table('resultadoActividad')
    op.drop_index(op.f('ixRespuestaMensajeMensajeId'), table_name='respuestaMensaje')
    op.drop_table('respuestaMensaje')
    op.drop_table('lecturaMensaje')
    op.drop_index(op.f('ixJustificacionAsistenciaRegistroAsistenciaId'), table_name='justificacionAsistencia')
    op.drop_index(op.f('ixJustificacionAsistenciaEstudianteId'), table_name='justificacionAsistencia')
    op.drop_table('justificacionAsistencia')
    op.drop_index(op.f('ixCriterioSesionActividadId'), table_name='criterioSesion')
    op.drop_table('criterioSesion')
    op.drop_index('ixAsistenciaSeccionFecha', table_name='registroAsistencia')
    op.drop_index('ixAsistenciaEstudianteFecha', table_name='registroAsistencia')
    op.drop_table('registroAsistencia')
    op.drop_index('ixObservacionEstudianteTrimestre', table_name='observacion')
    op.drop_table('observacion')
    op.drop_index(op.f('ixNivelTrimestreSeccionId'), table_name='nivelTrimestre')
    op.drop_index('ixNivelTrimestreEstudianteTrimestre', table_name='nivelTrimestre')
    op.drop_table('nivelTrimestre')
    op.drop_index('ixMensajeSeccionCreadoEn', table_name='mensaje')
    op.drop_index(op.f('ixMensajeEstudianteId'), table_name='mensaje')
    op.drop_table('mensaje')
    op.drop_index('ixMatriculaSeccionEstado', table_name='matricula')
    op.drop_index('ixMatriculaPool', table_name='matricula', postgresql_where=sa.text('"seccionId" IS NULL'))
    op.drop_table('matricula')
    op.drop_index(op.f('ixLibretaSeccionId'), table_name='libreta')
    op.drop_table('libreta')
    op.drop_index(op.f('ixExportacionDocumentoSeccionId'), table_name='exportacionDocumento')
    op.drop_table('exportacionDocumento')
    op.drop_index(op.f('ixAsignacionDocenteTitularId'), table_name='asignacionDocente')
    op.drop_table('asignacionDocente')
    op.drop_index('ixActividadSeccionTrimestreEstado', table_name='actividad')
    op.drop_index(op.f('ixActividadDocenteId'), table_name='actividad')
    op.drop_table('actividad')
    op.drop_index('ixVinculoEstudiante', table_name='vinculoApoderado')
    op.drop_index('ixVinculoApoderado', table_name='vinculoApoderado')
    op.drop_table('vinculoApoderado')
    op.drop_table('ultimaVisita')
    op.drop_table('situacionFinal')
    op.drop_table('seccion')
    op.drop_table('personal')
    op.drop_table('estudiante')
    op.drop_index('ixSolicitudAtendidaCreadoEn', table_name='solicitudOperativa')
    op.drop_table('solicitudOperativa')
    op.drop_table('persona')
    op.drop_index(op.f('ixCodigoActivacionUsuarioId'), table_name='codigoActivacion')
    op.drop_table('codigoActivacion')
    op.drop_index(op.f('ixCapacidadCompetenciaId'), table_name='capacidad')
    op.drop_table('capacidad')
    op.drop_table('usuario')
    op.drop_table('trimestre')
    op.drop_index(op.f('ixCompetenciaAsignaturaId'), table_name='competencia')
    op.drop_table('competencia')
    op.drop_index('ixAuditoriaTipoOcurridoEn', table_name='eventoAuditoria')
    op.drop_index('ixAuditoriaOcurridoEnDesc', table_name='eventoAuditoria')
    op.drop_index('ixAuditoriaEntidadId', table_name='eventoAuditoria')
    op.drop_table('eventoAuditoria')
    op.drop_table('avisoPrivacidad')
    op.drop_table('asignatura')
    op.drop_table('anioLectivo')

    for nombre, valores in reversed(ENUMS.items()):
        postgresql.ENUM(*valores, name=nombre).drop(op.get_bind(), checkfirst=True)
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
