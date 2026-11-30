# Spec: identidad · Requirement: Registro de accesos con IP confiable (ADR-005, RF29)
from types import SimpleNamespace
from typing import Any

from starlette.requests import Request

from app.modules.identidad import dependencies
from app.modules.identidad.dependencies import ip_cliente


def _crear_request(forwarded_for: str | None = None, client_host: str | None = "127.0.0.1") -> Request:
    """Construye un Request ASGI mínimo para evaluar la extracción de IP."""
    headers: list[tuple[bytes, bytes]] = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode("latin-1")))
    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/identidad/login",
        "headers": headers,
        "client": (client_host, 50000) if client_host is not None else None,
    }
    return Request(scope)


def test_ip_cliente_descarta_ip_falsificada_con_un_proxy_confiable():
    request = _crear_request(forwarded_for="9.9.9.9, 190.40.1.5", client_host="10.0.0.1")

    assert ip_cliente(request, proxies_confiables=1) == "190.40.1.5"


def test_ip_cliente_retrocede_segun_cantidad_de_proxies_confiables():
    request = _crear_request(forwarded_for="1.1.1.1, 190.40.1.5, 10.0.0.2", client_host="10.0.0.3")

    assert ip_cliente(request, proxies_confiables=2) == "190.40.1.5"


def test_ip_cliente_ignora_forwarded_for_cuando_proxies_confiables_es_cero():
    request = _crear_request(forwarded_for="9.9.9.9", client_host="190.40.1.5")

    assert ip_cliente(request, proxies_confiables=0) == "190.40.1.5"


def test_ip_cliente_sin_forwarded_for_usa_client_host_o_desconocida():
    request_con_cliente = _crear_request(forwarded_for=None, client_host="190.40.1.8")
    request_sin_cliente = _crear_request(forwarded_for=None, client_host=None)

    assert ip_cliente(request_con_cliente, proxies_confiables=1) == "190.40.1.8"
    assert ip_cliente(request_sin_cliente, proxies_confiables=1) == "desconocida"


def test_ip_cliente_con_menos_saltos_que_proxies_confiables_devuelve_primer_salto():
    request = _crear_request(forwarded_for="190.40.1.5, 10.0.0.2", client_host="10.0.0.3")

    assert ip_cliente(request, proxies_confiables=3) == "190.40.1.5"


def test_ip_cliente_limpia_espacios_y_entradas_vacias_en_forwarded_for():
    request = _crear_request(forwarded_for=" , 190.40.1.5 , ", client_host="10.0.0.1")
    request_vacio = _crear_request(forwarded_for=" ,  , ", client_host="190.40.1.9")

    assert ip_cliente(request, proxies_confiables=1) == "190.40.1.5"
    assert ip_cliente(request_vacio, proxies_confiables=1) == "190.40.1.9"


def test_ip_cliente_usa_configuracion_por_defecto_cuando_no_se_pasa_parametro(monkeypatch):
    monkeypatch.setattr(dependencies, "obtener_configuracion", lambda: SimpleNamespace(proxies_confiables=2))
    request = _crear_request(forwarded_for="1.1.1.1, 190.40.1.5, 10.0.0.2", client_host="10.0.0.3")

    assert ip_cliente(request) == "190.40.1.5"
