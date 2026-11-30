"""Endpoints de la bitácora inalterable de auditoría y exportación CSV (RF18, RF29, ADR-005)."""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from app.modules.identidad.dependencies import exigir_roles, ip_cliente
from app.modules.identidad.service import UsuarioAutenticado

from .dependencies import error_http, obtener_servicio_auditoria
from .exceptions import AuditoriaError
from .schemas import ListaEventosAuditoriaOut
from .service import ServicioAuditoria

router = APIRouter(prefix="/auditoria", tags=["auditoria"])

# RF18, AC04: solo Administrador y Dirección acceden a la bitácora.
_exigir_roles_bitacora = exigir_roles("administrador", "direccion")


@router.get("/eventos", response_model=ListaEventosAuditoriaOut)
def listar_eventos_bitacora(
    tipo: str = Query(default="Todos"),
    actor: UsuarioAutenticado = Depends(_exigir_roles_bitacora),
    servicio: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> ListaEventosAuditoriaOut:
    """Devuelve los eventos críticos persistidos en orden cronológico inverso."""
    try:
        return servicio.listar(actor, tipo=tipo)
    except AuditoriaError as error:
        raise error_http(error) from error


@router.get("/eventos/exportar", response_class=Response)
def exportar_eventos_bitacora_csv(
    request: Request,
    tipo: str = Query(default="Todos"),
    actor: UsuarioAutenticado = Depends(_exigir_roles_bitacora),
    servicio: ServicioAuditoria = Depends(obtener_servicio_auditoria),
) -> Response:
    """Exporta los eventos filtrados de la bitácora en CSV UTF-8 con BOM y registra el acceso."""
    try:
        contenido = servicio.exportar_csv(actor, tipo=tipo, ip=ip_cliente(request))
    except AuditoriaError as error:
        raise error_http(error) from error
    return Response(
        content=contenido,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="Bitacora_2026.csv"'},
    )
