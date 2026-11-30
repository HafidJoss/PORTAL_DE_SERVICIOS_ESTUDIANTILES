"""Endpoints REST del módulo de evaluación CNEB sobre PostgreSQL 16 (RF05–RF08, RF18, RF22–RF28, ADR-008, ADR-009)."""

import uuid

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import obtener_sesion_bd
from app.core.errores import ErrorAplicacion
from app.core.pertenencia import VerificadorPertenencia, obtener_verificador_pertenencia
from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado
from app.modules.institucion.exceptions import InstitucionError

from .dependencies import (
    DocenteEnSeccion,
    error_http,
    exigir_docente_de_seccion,
    obtener_personal_docente,
    obtener_servicio_evaluacion,
    registrar_post_commit,
)
from .exceptions import EvaluacionError
from .schemas import (
    ActividadDocenteCreateIn,
    ActividadDocenteOut,
    ActualizarNivelTrimestreIn,
    ActualizarResultadoIn,
    BandejaEnviadosDocenteOut,
    CalificacionesEstudianteOut,
    CerrarTrimestreIn,
    CierreTrimestreOut,
    ConfirmacionCierreOut,
    ConfirmarCierreIn,
    LecturaConfirmadaOut,
    ListaActividadesOut,
    ListaMensajesOut,
    MensajeDocenteCreateIn,
    MensajeEnviadoDocenteOut,
    NivelTrimestreOut,
    NotasSesionPutIn,
    ObservacionDocenteCreateIn,
    ObservacionDocenteOut,
    PanelEvaluacionSeccionOut,
    RespuestaHiloOut,
    RespuestaMensajeIn,
    ResultadoActividadOut,
    SesionClaseCreateIn,
    SesionClaseOut,
    SituacionFinalManualIn,
    SituacionFinalOut,
)
from .service import ServicioEvaluacion

router = APIRouter(prefix="/evaluacion", tags=["evaluacion"])

_exigir_estudiante_o_apoderado = exigir_roles("estudiante", "apoderado")
_exigir_mensajeria = exigir_roles("estudiante", "apoderado", "docente")
_exigir_administrador = exigir_roles("administrador")
_exigir_admin_o_direccion = exigir_roles("administrador", "direccion")


def _parsear_uuid(valor: str, *, nombre: str) -> uuid.UUID:
    try:
        return uuid.UUID(valor.strip())
    except ValueError as err:
        raise ErrorAplicacion(
            title=f"{nombre} no encontrado",
            detail=f"No existe el identificador '{valor}'.",
            status_code=404,
        ) from err


def _traducir_institucion(error: InstitucionError) -> ErrorAplicacion:
    return ErrorAplicacion(
        title=error.titulo,
        detail=str(error),
        status_code=error.estado_http,
        error_type=error.tipo,
    )


# --- Vistas de Estudiante y Apoderado (RF08, RF23, RF25, DA05) ----------------------------------


@router.get("/estudiantes/{estudiante_id}/calificaciones", response_model=CalificacionesEstudianteOut)
def obtener_calificaciones_estudiante(
    estudiante_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> CalificacionesEstudianteOut:
    """Devuelve niveles por competencia, conclusiones y calificativos publicados (RF08, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.obtener_calificaciones_estudiante(est_uuid)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/estudiantes/{estudiante_id}/actividades", response_model=ListaActividadesOut)
def listar_actividades_estudiante(
    estudiante_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    _: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ListaActividadesOut:
    """Lista trabajos y sesiones de clase (nota del día) del estudiante (RF23, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.listar_actividades_estudiante(est_uuid)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/estudiantes/{estudiante_id}/mensajes", response_model=ListaMensajesOut)
def listar_mensajes_estudiante(
    estudiante_id: str,
    apoderado_id: str | None = None,
    verificar_pertenencia: VerificadorPertenencia = Depends(obtener_verificador_pertenencia),
    actor: UsuarioAutenticado = Depends(_exigir_estudiante_o_apoderado),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ListaMensajesOut:
    """Devuelve la bandeja de mensajes e hilos del estudiante o apoderado (RF25, DA05)."""
    verificar_pertenencia(apoderado_id, estudiante_id)
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.listar_mensajes_estudiante(actor, estudiante_id=est_uuid)
    except EvaluacionError as error:
        raise error_http(error) from error


@router.post("/mensajes/{mensaje_id}/leer", response_model=LecturaConfirmadaOut)
def confirmar_lectura_mensaje(
    mensaje_id: str,
    actor: UsuarioAutenticado = Depends(_exigir_mensajeria),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> LecturaConfirmadaOut:
    """Registra confirmación de lectura idempotente de un mensaje (RF25)."""
    msg_uuid = _parsear_uuid(mensaje_id, nombre="Mensaje")
    try:
        return servicio.confirmar_lectura_mensaje(actor, mensaje_id=msg_uuid)
    except EvaluacionError as error:
        raise error_http(error) from error


@router.post("/mensajes/{mensaje_id}/respuestas", response_model=RespuestaHiloOut)
def responder_mensaje(
    mensaje_id: str,
    datos: RespuestaMensajeIn,
    actor: UsuarioAutenticado = Depends(_exigir_mensajeria),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> RespuestaHiloOut:
    """Registra una respuesta dentro del hilo de un mensaje sin archivos adjuntos (RF25, RC08)."""
    msg_uuid = _parsear_uuid(mensaje_id, nombre="Mensaje")
    try:
        return servicio.responder_mensaje(actor, mensaje_id=msg_uuid, datos=datos)
    except EvaluacionError as error:
        raise error_http(error) from error


# --- Flujo Docente (RF04, RF06, RF07, RF08, RF22, RF23, RF24, RF25) -----------------------------


@router.get("/docentes/{docente_id}/secciones/{seccion_id}/clases", response_model=PanelEvaluacionSeccionOut)
def obtener_panel_evaluacion_seccion(
    docente_id: str,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> PanelEvaluacionSeccionOut:
    """Devuelve el panel de evaluación continua, actividades, cierres y observaciones (RF04, RF06)."""
    try:
        return servicio.obtener_panel_docente(personal_id=contexto.personal_id, seccion_id=contexto.seccion_id)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post(
    "/docentes/{docente_id}/secciones/{seccion_id}/sesiones",
    response_model=SesionClaseOut,
    status_code=status.HTTP_201_CREATED,
)
def crear_sesion_clase(
    docente_id: str,
    datos: SesionClaseCreateIn,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> SesionClaseOut:
    """Crea una sesión de clase con cuatro criterios K1..K4 en borrador (RF06, RF07)."""
    try:
        return servicio.crear_sesion_clase(
            personal_id=contexto.personal_id, seccion_id=contexto.seccion_id, datos=datos
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.put("/docentes/{docente_id}/secciones/{seccion_id}/sesiones/{sesion_id}/notas", response_model=SesionClaseOut)
def guardar_notas_sesion(
    docente_id: str,
    sesion_id: str,
    datos: NotasSesionPutIn,
    request: Request,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> SesionClaseOut:
    """Guarda o publica los criterios K1..K4 calculando la nota del día por mediana (RF07, RF18)."""
    sesion_uuid = _parsear_uuid(sesion_id, nombre="Sesión")
    try:
        return servicio.guardar_notas_sesion(
            contexto.actor,
            personal_id=contexto.personal_id,
            seccion_id=contexto.seccion_id,
            sesion_id=sesion_uuid,
            datos=datos,
            ip=ip_cliente(request),
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post(
    "/docentes/{docente_id}/secciones/{seccion_id}/actividades",
    response_model=ActividadDocenteOut,
    status_code=status.HTTP_201_CREATED,
)
def crear_actividad_docente(
    docente_id: str,
    datos: ActividadDocenteCreateIn,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ActividadDocenteOut:
    """Crea una actividad académica sin archivos adjuntos (RF23, RC08)."""
    try:
        return servicio.crear_actividad(
            personal_id=contexto.personal_id, seccion_id=contexto.seccion_id, datos=datos
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post("/docentes/{docente_id}/actividades/{actividad_id}/publicar", response_model=ActividadDocenteOut)
def publicar_actividad_docente(
    docente_id: str,
    actividad_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ActividadDocenteOut:
    """Publica una actividad en borrador para que sea visible al estudiante y apoderado (RF23)."""
    act_uuid = _parsear_uuid(actividad_id, nombre="Actividad")
    _, personal_id = docente
    try:
        return servicio.publicar_actividad(personal_id=personal_id, actividad_id=act_uuid)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post("/docentes/{docente_id}/secciones/{seccion_id}/cierre/confirmar", response_model=ConfirmacionCierreOut)
def confirmar_cierre_competencia(
    docente_id: str,
    datos: ConfirmarCierreIn,
    request: Request,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ConfirmacionCierreOut:
    """Confirma niveles trimestrales y conclusiones descriptivas aplicando Strategy CNEB (RF08, RF22, RF18)."""
    try:
        return servicio.confirmar_cierre_competencia(
            contexto.actor,
            personal_id=contexto.personal_id,
            seccion_id=contexto.seccion_id,
            datos=datos,
            ip=ip_cliente(request),
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post(
    "/docentes/{docente_id}/secciones/{seccion_id}/observaciones",
    response_model=ObservacionDocenteOut,
    status_code=status.HTTP_201_CREATED,
)
def registrar_observacion_docente(
    docente_id: str,
    datos: ObservacionDocenteCreateIn,
    contexto: DocenteEnSeccion = Depends(exigir_docente_de_seccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ObservacionDocenteOut:
    """Publica una observación pedagógica sobre un estudiante de la sección (RF24)."""
    try:
        return servicio.registrar_observacion(
            personal_id=contexto.personal_id, seccion_id=contexto.seccion_id, datos=datos
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.get("/docentes/{docente_id}/mensajes", response_model=BandejaEnviadosDocenteOut)
def listar_mensajes_docente(
    docente_id: str,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> BandejaEnviadosDocenteOut:
    """Devuelve secciones destinatarias y mensajes enviados por el docente (RF25)."""
    actor, personal_id = docente
    try:
        return servicio.listar_mensajes_docente(actor, personal_id=personal_id)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post(
    "/docentes/{docente_id}/mensajes",
    response_model=MensajeEnviadoDocenteOut,
    status_code=status.HTTP_201_CREATED,
)
def enviar_mensaje_docente(
    docente_id: str,
    datos: MensajeDocenteCreateIn,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> MensajeEnviadoDocenteOut:
    """Envía un mensaje o recordatorio sin archivos adjuntos a una sección o estudiante (RF25, RC08)."""
    actor, personal_id = docente
    try:
        return servicio.enviar_mensaje_docente(actor, personal_id=personal_id, datos=datos)
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


# --- Bloqueo optimista, cierre trimestral/anual y situación final (RF05, RF18, RF28, ADR-009) ---


@router.patch("/resultados/{resultado_id}", response_model=ResultadoActividadOut)
def actualizar_resultado_actividad(
    resultado_id: str,
    datos: ActualizarResultadoIn,
    request: Request,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> ResultadoActividadOut:
    """Actualiza un resultado de actividad con bloqueo optimista (`version`) y auditoría si está publicado."""
    res_uuid = _parsear_uuid(resultado_id, nombre="Resultado")
    actor, _ = docente
    try:
        return servicio.actualizar_resultado_optimista(
            actor, resultado_id=res_uuid, datos=datos, ip=ip_cliente(request)
        )
    except EvaluacionError as error:
        raise error_http(error) from error


@router.patch("/niveles/{nivel_id}", response_model=NivelTrimestreOut)
def actualizar_nivel_trimestre(
    nivel_id: str,
    datos: ActualizarNivelTrimestreIn,
    request: Request,
    docente: tuple[UsuarioAutenticado, uuid.UUID] = Depends(obtener_personal_docente),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> NivelTrimestreOut:
    """Actualiza un nivel trimestral con bloqueo optimista (`version`), Strategy RF22 y auditoría."""
    niv_uuid = _parsear_uuid(nivel_id, nombre="Nivel trimestral")
    actor, personal_id = docente
    try:
        return servicio.actualizar_nivel_optimista(
            actor, personal_id=personal_id, nivel_id=niv_uuid, datos=datos, ip=ip_cliente(request)
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.post("/trimestres/{trimestre_id}/cerrar", response_model=CierreTrimestreOut)
def cerrar_trimestre_orquestado(
    trimestre_id: str,
    request: Request,
    datos: CerrarTrimestreIn | None = Body(default=None),
    actor: UsuarioAutenticado = Depends(_exigir_administrador),
    sesion: Session = Depends(obtener_sesion_bd),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> CierreTrimestreOut:
    """Orquesta el cierre trimestral/anual, auditoría y encolado post-commit de libretas (ADR-009)."""
    payload = datos or CerrarTrimestreIn()
    post_commit = registrar_post_commit(sesion) if isinstance(sesion, Session) else None
    try:
        return servicio.cerrar_trimestre(
            actor,
            trimestre_identificador=trimestre_id,
            datos=payload,
            ip=ip_cliente(request),
            registrar_post_commit=post_commit,
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error


@router.put("/estudiantes/{estudiante_id}/situacion-final", response_model=SituacionFinalOut)
def registrar_situacion_final_manual(
    estudiante_id: str,
    datos: SituacionFinalManualIn,
    request: Request,
    actor: UsuarioAutenticado = Depends(_exigir_admin_o_direccion),
    servicio: ServicioEvaluacion = Depends(obtener_servicio_evaluacion),
) -> SituacionFinalOut:
    """Registra una decisión manual excepcional de situación final con sustento auditado (RF28, RF18)."""
    est_uuid = _parsear_uuid(estudiante_id, nombre="Estudiante")
    try:
        return servicio.registrar_situacion_final_manual(
            actor, estudiante_id=est_uuid, datos=datos, ip=ip_cliente(request)
        )
    except EvaluacionError as error:
        raise error_http(error) from error
    except InstitucionError as error:
        raise _traducir_institucion(error) from error
