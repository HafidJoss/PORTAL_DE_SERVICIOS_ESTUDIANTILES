"""Semilla idempotente de datos de desarrollo (solo bases locales).

Uso, desde backend/:
    python -m scripts.semilla_desarrollo      (o .\\scripts\\bd.ps1 sembrar)

Crea el aviso de privacidad vigente, una cuenta activa por rol con la contraseña
SEMILLA_CONTRASENA (por defecto Portal2026!), el vínculo del apoderado con dos estudiantes y una
cuenta pendiente cuyo código de activación se imprime.
"""

import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import obtener_configuracion
from app.core.roles import ROLES_PERSONAL
from app.core.seguridad import hashear_contrasena
from app.modules.asistencia.models import JustificacionAsistencia, RegistroAsistencia
from app.modules.auditoria.models import EventoAuditoria
from app.modules.evaluacion.models import (
    Actividad,
    CalificacionCriterio,
    CriterioSesion,
    Mensaje,
    NivelTrimestre,
    ResultadoActividad,
)
from app.modules.identidad.models import AvisoPrivacidad, CodigoActivacion, Usuario
from app.modules.identidad.reglas import generar_codigo_activacion
from app.modules.institucion.models import (
    AnioLectivo,
    AsignacionDocente,
    Asignatura,
    Capacidad,
    Competencia,
    Seccion,
    SolicitudOperativa,
    Trimestre,
)
from app.modules.matriculas.models import Matricula
from app.modules.personas.models import Estudiante, Persona, Personal, VinculoApoderado

_HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class CuentaDemo:
    documento: str
    rol: str
    nombres: str
    apellidos: str
    estado: str = "activa"
    codigo_siagie: str | None = None


CUENTAS_DEMO: tuple[CuentaDemo, ...] = (
    CuentaDemo("10456723", "administrador", "Marco", "Ayala Sulca"),
    CuentaDemo("09871245", "direccion", "Gloria", "Mendoza Yupanqui"),
    CuentaDemo("40128833", "secretariaAcademica", "Patricia", "Vílchez Sulca"),
    CuentaDemo("41257836", "docente", "Julio", "Gamboa Rojas"),
    CuentaDemo("20045671", "auxiliar", "Héctor", "Palomino Ayala"),
    CuentaDemo("72458193", "estudiante", "Luis Ángel", "Quispe Huamán", codigo_siagie="05123487210042"),
    CuentaDemo("78120046", "estudiante", "Sofía", "Quispe Huamán", codigo_siagie="05123487210187"),
    CuentaDemo("74123011", "estudiante", "Mateo", "Ccori Paredes", codigo_siagie="05123487210201"),
    CuentaDemo("74123022", "estudiante", "Valeria", "Rojas Tineo", codigo_siagie="05123487210202"),
    CuentaDemo("40871256", "apoderado", "Rosa", "Huamán Ccori"),
    CuentaDemo("45876102", "docente", "Lucía", "Tineo Prado", estado="pendiente"),
)
VINCULOS_DEMO: tuple[tuple[str, str], ...] = (("40871256", "72458193"), ("40871256", "78120046"))


@dataclass(frozen=True)
class AreaCnebDemo:
    nombre: str
    nivel: str
    competencias: tuple[tuple[str, str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class CompetenciaTransversalDemo:
    codigo: str
    nombre: str
    capacidades: tuple[str, ...]


@dataclass(frozen=True)
class SeccionDemo:
    nivel: str
    grado: int
    letra: str
    doc_tutor: str | None = None
    doc_auxiliar: str | None = None


@dataclass(frozen=True)
class MatriculaDemo:
    documento_estudiante: str
    nivel: str
    grado: int
    seccion: tuple[str, int, str] | None
    observacion: str | None = None


@dataclass(frozen=True)
class SolicitudDemo:
    tipo: str
    doc_remitente: str
    remitente_nombre: str
    asunto: str
    detalle: str
    ruta_destino: str | None = None


@dataclass(frozen=True)
class EventoAuditoriaDemo:
    tipo: str
    entidad: str
    usuario_nombre: str
    rol: str
    valor_anterior: str
    valor_nuevo: str


AREAS_CNEB_DEMO: tuple[AreaCnebDemo, ...] = (
    AreaCnebDemo(
        nombre="Matemática",
        nivel="secundaria",
        competencias=(
            (
                "M1",
                "Resuelve problemas de cantidad",
                ("Traduce cantidades a expresiones numéricas", "Usa estrategias de estimación y cálculo"),
            ),
            (
                "M2",
                "Resuelve problemas de regularidad, equivalencia y cambio",
                ("Modela datos con funciones algebraicas",),
            ),
        ),
    ),
    AreaCnebDemo(
        nombre="Comunicación",
        nivel="secundaria",
        competencias=(
            ("C1", "Se comunica oralmente en su lengua materna", ("Infiere e interpreta información del texto oral",)),
            (
                "C2",
                "Lee diversos tipos de textos escritos en su lengua materna",
                ("Obtiene información del texto escrito",),
            ),
        ),
    ),
    AreaCnebDemo(
        nombre="Personal Social",
        nivel="primaria",
        competencias=(("PS1", "Construye su identidad", ("Se valora a sí mismo", "Autorregula sus emociones")),),
    ),
)

COMPETENCIAS_TRANSVERSALES_DEMO: tuple[CompetenciaTransversalDemo, ...] = (
    CompetenciaTransversalDemo(
        codigo="CT1",
        nombre="Se desenvuelve en entornos virtuales generados por las TIC",
        capacidades=("Gestiona información del entorno virtual",),
    ),
    CompetenciaTransversalDemo(
        codigo="CT2",
        nombre="Gestiona su aprendizaje de manera autónoma",
        capacidades=("Define metas de aprendizaje",),
    ),
)

SECCIONES_DEMO: tuple[SeccionDemo, ...] = (
    SeccionDemo("secundaria", 3, "B", doc_tutor="41257836", doc_auxiliar="20045671"),
    SeccionDemo("secundaria", 1, "A", doc_tutor="41257836", doc_auxiliar="20045671"),
    SeccionDemo("primaria", 1, "P", doc_tutor="41257836", doc_auxiliar=None),
)

MATRICULAS_DEMO: tuple[MatriculaDemo, ...] = (
    MatriculaDemo("72458193", "secundaria", 3, ("secundaria", 3, "B")),
    MatriculaDemo("78120046", "secundaria", 1, ("secundaria", 1, "A")),
    MatriculaDemo("74123011", "secundaria", 3, None, observacion="Pendiente de sección (nómina SIAGIE)"),
    MatriculaDemo("74123022", "primaria", 1, None, observacion="Pendiente de sección (nómina SIAGIE)"),
)

SOLICITUDES_DEMO: tuple[SolicitudDemo, ...] = (
    SolicitudDemo(
        tipo="asignacion",
        doc_remitente="41257836",
        remitente_nombre="Julio Gamboa Rojas",
        asunto="Confirmar carga horaria de 3.° B en Matemática",
        detalle="Verificar titularidad asignada para el III Trimestre 2026.",
        ruta_destino="/admin/catalogo",
    ),
    SolicitudDemo(
        tipo="cuenta",
        doc_remitente="40128833",
        remitente_nombre="Patricia Vílchez Sulca",
        asunto="Activación pendiente para docente Lucía Tineo",
        detalle="Reenviar o confirmar recepción de código de un solo uso.",
        ruta_destino="/admin/cuentas",
    ),
)

EVENTOS_AUDITORIA_DEMO: tuple[EventoAuditoriaDemo, ...] = (
    EventoAuditoriaDemo(
        tipo="Cuenta",
        entidad="Año lectivo 2026",
        usuario_nombre="Marco Ayala Sulca",
        rol="Administrador",
        valor_anterior="—",
        valor_nuevo="Año lectivo 2026 aperturado",
    ),
    EventoAuditoriaDemo(
        tipo="Libreta",
        entidad="II Trimestre 2026",
        usuario_nombre="Gloria Mendoza Yupanqui",
        rol="Dirección",
        valor_anterior="En evaluación",
        valor_nuevo="Cerrado y libreta publicada",
    ),
)


@dataclass
class ResumenSemilla:
    creadas: int = 0
    codigos_pendientes: dict[str, str] = field(default_factory=dict)


def es_url_local(url: str) -> bool:
    return make_url(url).host in _HOSTS_LOCALES


def _asegurar_aviso(sesion: Session) -> None:
    if sesion.scalar(select(AvisoPrivacidad).where(AvisoPrivacidad.numeroVersion == "2026.1")) is None:
        sesion.add(
            AvisoPrivacidad(
                numeroVersion="2026.1",
                vigenteDesde=date(2026, 3, 1),
                contenido=(
                    "La I.E. Emblemática Mariscal Cáceres trata los datos personales y académicos de "
                    "estudiantes y apoderados conforme a la Ley N.º 29733 y el D. S. N.º 016-2024-JUS "
                    "exclusivamente para fines educativos y de seguimiento escolar."
                ),
            )
        )
        sesion.flush()


def _crear_cuenta(sesion: Session, cuenta: CuentaDemo, hash_contrasena: str, resumen: ResumenSemilla) -> None:
    activa = cuenta.estado == "activa"
    usuario = Usuario(
        documento=cuenta.documento,
        rol=cuenta.rol,
        estado=cuenta.estado,
        hashContrasena=hash_contrasena if activa else None,
    )
    sesion.add(usuario)
    sesion.flush()
    persona = Persona(
        usuarioId=usuario.id, documento=cuenta.documento, nombres=cuenta.nombres, apellidos=cuenta.apellidos
    )
    sesion.add(persona)
    sesion.flush()
    if cuenta.rol == "estudiante":
        sesion.add(Estudiante(personaId=persona.id, codigoSiagie=cuenta.codigo_siagie))
    elif cuenta.rol in ROLES_PERSONAL:
        sesion.add(Personal(personaId=persona.id, cargo=cuenta.rol))
    if not activa:
        codigo = generar_codigo_activacion()
        sesion.add(
            CodigoActivacion(
                usuarioId=usuario.id,
                codigoHash=hashear_contrasena(codigo),
                expiraEn=datetime.now(UTC) + timedelta(hours=obtener_configuracion().horas_vigencia_codigo),
            )
        )
        resumen.codigos_pendientes[cuenta.documento] = codigo
    sesion.flush()
    resumen.creadas += 1


def _asegurar_vinculos(sesion: Session) -> None:
    for documento_apoderado, documento_estudiante in VINCULOS_DEMO:
        apoderado = sesion.scalar(select(Persona).where(Persona.documento == documento_apoderado))
        estudiante = sesion.scalar(
            select(Estudiante)
            .join(Persona, Persona.id == Estudiante.personaId)
            .where(Persona.documento == documento_estudiante)
        )
        existe = sesion.scalar(
            select(VinculoApoderado).where(
                VinculoApoderado.apoderadoId == apoderado.id, VinculoApoderado.estudianteId == estudiante.id
            )
        )
        if existe is None:
            sesion.add(VinculoApoderado(apoderadoId=apoderado.id, estudianteId=estudiante.id, esPrincipal=True))
    sesion.flush()


def _asegurar_anio_y_trimestres(sesion: Session) -> AnioLectivo:
    anio = sesion.scalar(select(AnioLectivo).where(AnioLectivo.anio == 2026))
    if anio is None:
        anio = AnioLectivo(
            anio=2026,
            fechaInicio=date(2026, 3, 2),
            fechaFin=date(2026, 12, 18),
            vigente=True,
        )
        sesion.add(anio)
        sesion.flush()

    existentes = {t.numero: t for t in sesion.scalars(select(Trimestre).where(Trimestre.anioLectivoId == anio.id))}
    definiciones = (
        (
            1,
            "I Trimestre",
            date(2026, 3, 2),
            date(2026, 5, 29),
            "cerrado",
            True,
            datetime(2026, 6, 5, 13, 0, tzinfo=UTC),
        ),
        (
            2,
            "II Trimestre",
            date(2026, 6, 8),
            date(2026, 9, 11),
            "cerrado",
            True,
            datetime(2026, 9, 18, 13, 0, tzinfo=UTC),
        ),
        (3, "III Trimestre", date(2026, 9, 21), date(2026, 12, 18), "enEvaluacion", False, None),
    )
    for numero, nombre, inicio, fin, estado, publicada, publicada_en in definiciones:
        if numero not in existentes:
            sesion.add(
                Trimestre(
                    anioLectivoId=anio.id,
                    numero=numero,
                    nombre=nombre,
                    fechaInicio=inicio,
                    fechaFin=fin,
                    estado=estado,
                    libretaPublicada=publicada,
                    libretaPublicadaEn=publicada_en,
                )
            )
    sesion.flush()
    return anio


def _asegurar_capacidades(sesion: Session, competencia_id, capacidades: tuple[str, ...]) -> None:
    existentes = {
        c.nombre for c in sesion.scalars(select(Capacidad).where(Capacidad.competenciaId == competencia_id))
    }
    for orden, nombre in enumerate(capacidades, start=1):
        if nombre not in existentes:
            sesion.add(Capacidad(competenciaId=competencia_id, nombre=nombre, orden=orden))


def _asegurar_catalogo_cneb(sesion: Session) -> dict[tuple[str, str], Asignatura]:
    asignaturas: dict[tuple[str, str], Asignatura] = {}
    for area_def in AREAS_CNEB_DEMO:
        asignatura = sesion.scalar(
            select(Asignatura).where(Asignatura.nombre == area_def.nombre, Asignatura.nivel == area_def.nivel)
        )
        if asignatura is None:
            asignatura = Asignatura(nombre=area_def.nombre, nivel=area_def.nivel)
            sesion.add(asignatura)
            sesion.flush()
        asignaturas[(area_def.nivel, area_def.nombre)] = asignatura

        comp_existentes = {
            c.codigo: c for c in sesion.scalars(select(Competencia).where(Competencia.asignaturaId == asignatura.id))
        }
        for orden, (codigo, nombre, capacidades) in enumerate(area_def.competencias, start=1):
            comp = comp_existentes.get(codigo)
            if comp is None:
                comp = Competencia(
                    asignaturaId=asignatura.id,
                    codigo=codigo,
                    nombre=nombre,
                    esTransversal=False,
                    orden=orden,
                )
                sesion.add(comp)
                sesion.flush()
            _asegurar_capacidades(sesion, comp.id, capacidades)

    transversales_existentes = {
        c.codigo: c for c in sesion.scalars(select(Competencia).where(Competencia.esTransversal.is_(True)))
    }
    for orden, comp_t in enumerate(COMPETENCIAS_TRANSVERSALES_DEMO, start=1):
        comp = transversales_existentes.get(comp_t.codigo)
        if comp is None:
            comp = Competencia(
                asignaturaId=None,
                codigo=comp_t.codigo,
                nombre=comp_t.nombre,
                esTransversal=True,
                orden=orden,
            )
            sesion.add(comp)
            sesion.flush()
        _asegurar_capacidades(sesion, comp.id, comp_t.capacidades)

    sesion.flush()
    return asignaturas


def _personal_por_documento(sesion: Session) -> dict[str, Personal]:
    filas = sesion.execute(
        select(Persona.documento, Personal).join(Personal, Personal.personaId == Persona.id)
    ).all()
    return {documento: personal for documento, personal in filas}


def _asegurar_secciones(sesion: Session, anio_id) -> dict[tuple[str, int, str], Seccion]:
    personal = _personal_por_documento(sesion)
    secciones: dict[tuple[str, int, str], Seccion] = {
        (s.nivel, s.grado, s.letra): s
        for s in sesion.scalars(select(Seccion).where(Seccion.anioLectivoId == anio_id))
    }
    for sec_def in SECCIONES_DEMO:
        clave = (sec_def.nivel, sec_def.grado, sec_def.letra)
        if clave in secciones:
            continue
        tutor = personal.get(sec_def.doc_tutor) if sec_def.doc_tutor else None
        auxiliar = personal.get(sec_def.doc_auxiliar) if sec_def.doc_auxiliar else None
        seccion = Seccion(
            anioLectivoId=anio_id,
            nivel=sec_def.nivel,
            grado=sec_def.grado,
            letra=sec_def.letra,
            tutorId=tutor.id if tutor else None,
            auxiliarId=auxiliar.id if auxiliar else None,
        )
        sesion.add(seccion)
        sesion.flush()
        secciones[clave] = seccion
    return secciones


def _asegurar_asignaciones(
    sesion: Session,
    secciones: dict[tuple[str, int, str], Seccion],
    asignaturas: dict[tuple[str, str], Asignatura],
) -> None:
    docente = _personal_por_documento(sesion).get("41257836")
    if docente is None:
        return
    pares = (
        (("secundaria", 3, "B"), ("secundaria", "Matemática")),
        (("secundaria", 3, "B"), ("secundaria", "Comunicación")),
        (("secundaria", 1, "A"), ("secundaria", "Matemática")),
        (("primaria", 1, "P"), ("primaria", "Personal Social")),
    )
    for clave_sec, clave_asig in pares:
        seccion = secciones.get(clave_sec)
        asignatura = asignaturas.get(clave_asig)
        if seccion is None or asignatura is None:
            continue
        existe = sesion.scalar(
            select(AsignacionDocente).where(
                AsignacionDocente.seccionId == seccion.id,
                AsignacionDocente.asignaturaId == asignatura.id,
            )
        )
        if existe is None:
            sesion.add(
                AsignacionDocente(
                    seccionId=seccion.id,
                    asignaturaId=asignatura.id,
                    titularId=docente.id,
                )
            )
    sesion.flush()


def _asegurar_matriculas(sesion: Session, anio_id, secciones: dict[tuple[str, int, str], Seccion]) -> None:
    estudiantes = dict(
        sesion.execute(
            select(Persona.documento, Estudiante).join(Estudiante, Estudiante.personaId == Persona.id)
        ).all()
    )
    existentes = set(
        sesion.scalars(select(Matricula.estudianteId).where(Matricula.anioLectivoId == anio_id))
    )
    for mat_def in MATRICULAS_DEMO:
        estudiante = estudiantes.get(mat_def.documento_estudiante)
        if estudiante is None or estudiante.id in existentes:
            continue
        seccion = secciones.get(mat_def.seccion) if mat_def.seccion else None
        sesion.add(
            Matricula(
                estudianteId=estudiante.id,
                anioLectivoId=anio_id,
                seccionId=seccion.id if seccion else None,
                nivel=mat_def.nivel,
                grado=mat_def.grado,
                estado="activo",
                observacion=mat_def.observacion,
            )
        )
    sesion.flush()


def _asegurar_solicitudes(sesion: Session) -> None:
    usuarios = {u.documento: u for u in sesion.scalars(select(Usuario))}
    asuntos_existentes = set(sesion.scalars(select(SolicitudOperativa.asunto)))
    for sol_def in SOLICITUDES_DEMO:
        if sol_def.asunto in asuntos_existentes:
            continue
        remitente = usuarios.get(sol_def.doc_remitente)
        sesion.add(
            SolicitudOperativa(
                tipo=sol_def.tipo,
                remitenteId=remitente.id if remitente else None,
                remitenteNombre=sol_def.remitente_nombre,
                asunto=sol_def.asunto,
                detalle=sol_def.detalle,
                rutaDestino=sol_def.ruta_destino,
            )
        )
    sesion.flush()


def _asegurar_auditoria_inicial(sesion: Session) -> None:
    if (sesion.scalar(select(func.count()).select_from(EventoAuditoria)) or 0) > 0:
        return
    admin = sesion.scalar(select(Usuario).where(Usuario.documento == "10456723"))
    for ev_def in EVENTOS_AUDITORIA_DEMO:
        sesion.add(
            EventoAuditoria(
                usuarioId=admin.id if admin else None,
                usuarioNombre=ev_def.usuario_nombre,
                rol=ev_def.rol,
                tipo=ev_def.tipo,
                entidad=ev_def.entidad,
                valorAnterior={"texto": ev_def.valor_anterior},
                valorNuevo={"texto": ev_def.valor_nuevo},
                ipOrigen="127.0.0.1",
            )
        )
    sesion.flush()


def sembrar(sesion: Session, *, contrasena: str) -> ResumenSemilla:
    """Crea lo que falte; las entidades existentes no se sobrescriben ni duplican."""
    resumen = ResumenSemilla()
    _asegurar_aviso(sesion)
    hash_contrasena = hashear_contrasena(contrasena)
    existentes = set(sesion.scalars(select(Usuario.documento)))
    for cuenta in CUENTAS_DEMO:
        if cuenta.documento not in existentes:
            _crear_cuenta(sesion, cuenta, hash_contrasena, resumen)
    _asegurar_vinculos(sesion)
    anio = _asegurar_anio_y_trimestres(sesion)
    asignaturas = _asegurar_catalogo_cneb(sesion)
    secciones = _asegurar_secciones(sesion, anio.id)
    _asegurar_asignaciones(sesion, secciones, asignaturas)
    _asegurar_matriculas(sesion, anio.id, secciones)
    _asegurar_solicitudes(sesion)
    _asegurar_auditoria_inicial(sesion)
    _asegurar_asistencia_demo(sesion, secciones)
    _asegurar_evaluacion_demo(sesion, anio.id, secciones, asignaturas)
    return resumen


def _asegurar_asistencia_demo(sesion: Session, secciones: dict[tuple[str, int, str], Seccion]) -> None:
    if (sesion.scalar(select(func.count()).select_from(RegistroAsistencia)) or 0) > 0:
        return
    sec_3b = secciones.get(("secundaria", 3, "B"))
    aux = _personal_por_documento(sesion).get("20045671")
    apo = sesion.scalar(select(Usuario).where(Usuario.documento == "40871256"))
    est = sesion.scalar(
        select(Estudiante).join(Persona, Persona.id == Estudiante.personaId).where(Persona.documento == "72458193")
    )
    if sec_3b is None or aux is None or est is None:
        return

    sesion.add(
        RegistroAsistencia(
            estudianteId=est.id,
            seccionId=sec_3b.id,
            fecha=date(2026, 11, 2),
            codigo="p",
            registradoPorId=aux.id,
        )
    )
    reg_t = RegistroAsistencia(
        estudianteId=est.id,
        seccionId=sec_3b.id,
        fecha=date(2026, 11, 4),
        codigo="t",
        registradoPorId=aux.id,
        observacion="Ingreso 08:09.",
    )
    sesion.add(reg_t)
    sesion.flush()
    if apo is not None:
        sesion.add(
            JustificacionAsistencia(
                registroAsistenciaId=reg_t.id,
                estudianteId=est.id,
                solicitanteId=apo.id,
                motivo="Transporte: congestión vehicular comunicada oportunamente.",
                estado="enRevision",
            )
        )
    sesion.flush()


def _asegurar_evaluacion_demo(
    sesion: Session,
    anio_id,
    secciones: dict[tuple[str, int, str], Seccion],
    asignaturas: dict[tuple[str, str], Asignatura],
) -> None:
    if (sesion.scalar(select(func.count()).select_from(Actividad)) or 0) > 0:
        return
    sec_3b = secciones.get(("secundaria", 3, "B"))
    mat = asignaturas.get(("secundaria", "Matemática"))
    doc = _personal_por_documento(sesion).get("41257836")
    doc_usr = sesion.scalar(select(Usuario).where(Usuario.documento == "41257836"))
    est = sesion.scalar(
        select(Estudiante).join(Persona, Persona.id == Estudiante.personaId).where(Persona.documento == "72458193")
    )
    trimestres = {t.numero: t for t in sesion.scalars(select(Trimestre).where(Trimestre.anioLectivoId == anio_id))}
    if sec_3b is None or mat is None or doc is None or est is None or 3 not in trimestres:
        return
    comp = sesion.scalar(
        select(Competencia).where(Competencia.asignaturaId == mat.id).order_by(Competencia.orden.asc())
    )
    if comp is None:
        return

    ahora = datetime(2026, 11, 12, 13, 0, tzinfo=UTC)
    trabajo = Actividad(
        seccionId=sec_3b.id,
        asignaturaId=mat.id,
        trimestreId=trimestres[3].id,
        docenteId=doc.id,
        competenciaId=comp.id,
        tipo="trabajo",
        titulo="Ficha: funciones lineales",
        descripcion="Resolver ejercicios 1 al 12 en el cuaderno.",
        fechaActividad=date(2026, 11, 11),
        fechaEntrega=date(2026, 11, 18),
        estado="publicada",
        publicadaEn=ahora,
    )
    sesion_clase = Actividad(
        seccionId=sec_3b.id,
        asignaturaId=mat.id,
        trimestreId=trimestres[3].id,
        docenteId=doc.id,
        competenciaId=comp.id,
        tipo="sesionClase",
        titulo="Sesión 16: método de igualación",
        descripcion="Práctica guiada en aula.",
        fechaActividad=date(2026, 11, 12),
        estado="publicada",
        publicadaEn=ahora,
    )
    sesion.add_all([trabajo, sesion_clase])
    sesion.flush()

    criterios = [
        CriterioSesion(actividadId=sesion_clase.id, descripcion=f"Criterio K{i}", orden=i) for i in range(1, 5)
    ]
    sesion.add_all(criterios)
    sesion.flush()

    res = ResultadoActividad(
        actividadId=sesion_clase.id,
        estudianteId=est.id,
        estado="calificado",
        nivel="a",
        comentario="Buena participación en clase.",
        calificadoEn=ahora,
    )
    sesion.add(res)
    sesion.flush()
    sesion.add_all(
        [CalificacionCriterio(resultadoActividadId=res.id, criterioSesionId=c.id, nivel="a") for c in criterios]
    )

    for num_t in (1, 2):
        if num_t in trimestres:
            sesion.add(
                NivelTrimestre(
                    estudianteId=est.id,
                    competenciaId=comp.id,
                    trimestreId=trimestres[num_t].id,
                    seccionId=sec_3b.id,
                    nivelSugerido="a",
                    nivel="a",
                    conclusionDescriptiva="Logro esperado sostenido durante el trimestre.",
                    estado="publicada",
                    confirmadoPorId=doc.id,
                    confirmadoEn=ahora,
                )
            )
    if doc_usr is not None:
        sesion.add(
            Mensaje(
                seccionId=sec_3b.id,
                autorId=doc_usr.id,
                estudianteId=est.id,
                tipo="tarea",
                asunto="Recordatorio de práctica semanal",
                cuerpo="Revisar la ficha de funciones lineales antes del miércoles.",
                estado="publicada",
                publicadoEn=ahora,
            )
        )
    sesion.flush()


def main() -> int:
    configuracion = obtener_configuracion()
    if not es_url_local(configuracion.database_url):
        print(
            "La semilla de desarrollo solo se ejecuta contra una base local (localhost o 127.0.0.1).", file=sys.stderr
        )
        return 1

    from app.core.database import crear_motor

    motor = crear_motor(configuracion.database_url)
    with Session(motor) as sesion:
        resumen = sembrar(sesion, contrasena=configuracion.semilla_contrasena)
        sesion.commit()
    motor.dispose()

    print(f"Cuentas nuevas: {resumen.creadas}. Contraseña de las cuentas activas: SEMILLA_CONTRASENA.")
    for cuenta in CUENTAS_DEMO:
        print(f"  {cuenta.documento}  {cuenta.rol:<20} {cuenta.nombres} {cuenta.apellidos} ({cuenta.estado})")
    for documento, codigo in resumen.codigos_pendientes.items():
        print(f"Código de activación de {documento}: {codigo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
