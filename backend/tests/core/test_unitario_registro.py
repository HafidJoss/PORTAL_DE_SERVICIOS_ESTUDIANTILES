# Spec: auditoria · Requirement: Bitácora append-only en PostgreSQL y lectura filtrada por Dirección (RF18, RF29, ADR-005)  # noqa: E501
"""El log estructurado de accesos (RF29) debe llegar a stdout, que Cloud Logging recoge como jsonPayload."""

import json
import logging

from app.core.registro import configurar_registro


def test_log_de_accesos_se_emite_en_stdout_como_json(capsys):
    configurar_registro()

    logging.getLogger("portal.accesos").info(json.dumps({"evento": "inicioSesion", "ip": "38.250.155.77"}))

    salida = capsys.readouterr().out.strip().splitlines()
    assert json.loads(salida[-1]) == {"evento": "inicioSesion", "ip": "38.250.155.77"}


def test_configurar_registro_es_idempotente(capsys):
    configurar_registro()
    configurar_registro()

    logging.getLogger("portal.tareas").info("una sola vez")

    assert capsys.readouterr().out.count("una sola vez") == 1
