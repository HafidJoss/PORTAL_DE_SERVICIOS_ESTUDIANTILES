"""Punto de entrada de la API del Portal de Servicios Estudiantiles."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, FastAPI, Request, Response
from pydantic import BaseModel

from app.core.directorio import registrar_directorio
from app.core.errores import ProblemDetail, registrar_manejadores_error
from app.core.ocupacion import registrar_contexto_escolar, registrar_ocupacion
from app.core.registro import configurar_registro
from app.modules.asistencia.router import router as asistencia_router
from app.modules.auditoria.dependencies import obtener_servicio_auditoria
from app.modules.auditoria.router import router as auditoria_router
from app.modules.evaluacion.router import router as evaluacion_router
from app.modules.identidad.dependencies import obtener_servicio_identidad
from app.modules.identidad.router import router as identidad_router
from app.modules.institucion.dependencies import obtener_servicio_institucion
from app.modules.institucion.router import router as institucion_router
from app.modules.matriculas.router import router as matriculas_router
from app.modules.matriculas.service import ContextoEscolarBD, OcupacionMatriculasBD
from app.modules.personas.router import router as personas_router
from app.modules.personas.service import DirectorioPersonasBD
from app.modules.reportes.router import router as reportes_router
from app.modules.reportes.router import router_interno as reportes_router_interno
from app.modules.seguimiento.router import router as seguimiento_router


class SaludOut(BaseModel):
    """Respuesta del endpoint de verificación de salud."""

    status: str


def crear_app() -> FastAPI:
    """Construye y configura la instancia principal de FastAPI."""
    configurar_registro()
    app = FastAPI(
        title="Portal de Servicios Estudiantiles API",
        version="0.1.0",
        description="API REST del Portal de Servicios Estudiantiles (I.E. Mariscal Cáceres)",
        responses={
            401: {"model": ProblemDetail, "description": "No autenticado"},
            403: {"model": ProblemDetail, "description": "Acceso denegado"},
            404: {"model": ProblemDetail, "description": "Recurso no encontrado"},
            422: {"model": ProblemDetail, "description": "Error de validación"},
        },
    )
    registrar_manejadores_error(app)
    # Inversión de dependencias entre módulos (ADR-008): personas y matrículas proveen adaptadores vía core/.
    registrar_directorio(DirectorioPersonasBD(obtener_servicio_identidad))
    registrar_ocupacion(OcupacionMatriculasBD())
    registrar_contexto_escolar(
        ContextoEscolarBD(lambda sesion: obtener_servicio_institucion(sesion, obtener_servicio_auditoria(sesion)))
    )

    @app.middleware("http")
    async def asegurar_cache_control_api(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Evita que proxies o navegadores almacenen respuestas de la API (ADR-006)."""
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers.setdefault("Cache-Control", "private, no-store")
        return response

    api_v1 = APIRouter(prefix="/api/v1")

    @api_v1.get("/health", response_model=SaludOut, tags=["core"])
    def verificar_salud() -> SaludOut:
        """Verifica que la API está operativa."""
        return SaludOut(status="ok")

    api_v1.include_router(identidad_router)
    api_v1.include_router(institucion_router)
    api_v1.include_router(matriculas_router)
    api_v1.include_router(personas_router)
    api_v1.include_router(auditoria_router)
    api_v1.include_router(seguimiento_router)
    api_v1.include_router(evaluacion_router)
    api_v1.include_router(asistencia_router)
    api_v1.include_router(reportes_router)
    api_v1.include_router(reportes_router_interno)
    app.include_router(api_v1)
    return app


app = crear_app()
