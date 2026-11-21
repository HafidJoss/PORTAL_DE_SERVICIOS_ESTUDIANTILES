# Spec: auditoria · Requirement: Consulta filtrable de la bitácora inalterable y exportación CSV (RF18, RF29, ADR-005)
"""Pruebas de integración de la bitácora de auditoría y exportación CSV (RF18, RF29, ADR-005)."""

import pytest

from app.modules.auditoria.registro_stub import reiniciar_eventos_auditoria
from tests.conftest import crear_app_prueba, crear_cliente, iniciar_sesion
from tests.fabricas import CONTRASENA_PRUEBA, crear_cuenta


@pytest.mark.integracion
def test_bitacora_lista_filtra_muestra_mutacion_en_vivo_y_exporta_csv(app_bd, sesion_bd):
    reiniciar_eventos_auditoria()
    crear_cuenta(sesion_bd, rol="administrador", documento="10456723", nombres="Marco", apellidos="Ayala Sulca")
    client = crear_cliente(app_bd)
    assert iniciar_sesion(client, "10456723", CONTRASENA_PRUEBA).status_code == 200

    # Crear cuenta genera evento de auditoría en vivo
    r_new = client.post(
        "/api/v1/personas/cuentas",
        json={"nombre": "Elena Prado Soto", "dni": "47778899", "rol": "Auxiliar"},
    )
    assert r_new.status_code == 201

    r_list = client.get("/api/v1/auditoria/eventos", params={"tipo": "Cuenta"})
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["total"] >= 2
    assert "Elena Prado Soto" in body["eventos"][0]["entidad"]
    assert body["eventos"][0]["despues"] == "Creada"

    # Exportar CSV filtrado
    r_csv = client.get("/api/v1/auditoria/eventos/exportar", params={"tipo": "Cuenta"})
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    texto = r_csv.text
    assert texto.startswith("\ufeff")
    assert '"Fecha";"Hora";"Usuario";"Rol";"Evento";"Entidad";"Antes";"Después";"IP"' in texto
    assert "Elena Prado Soto" in texto


def test_auditoria_rechaza_403_para_roles_no_administradores():
    client = crear_cliente(crear_app_prueba(rol="docente"))
    headers: dict[str, str] = {}

    assert client.get("/api/v1/auditoria/eventos", headers=headers).status_code == 403
    assert client.get("/api/v1/auditoria/eventos/exportar", headers=headers).status_code == 403
