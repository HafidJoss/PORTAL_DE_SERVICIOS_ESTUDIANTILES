# Spec: plataforma-web · Requirement: Endpoint de verificación de salud y contratos OpenAPI (RC03, AC06)
from tests.conftest import crear_app_prueba, crear_cliente


def test_health_responde_200_con_estado_operativo():
    client = crear_cliente(crear_app_prueba())

    resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ruta_inexistente_responde_404_en_formato_problem_details():
    client = crear_cliente(crear_app_prueba())

    resp = client.get("/api/v1/ruta-que-no-existe")

    assert resp.status_code == 404
    body = resp.json()
    assert body["status"] == 404
    assert body["title"]
    assert body["detail"]
    assert "type" in body


def test_error_de_validacion_responde_422_en_formato_problem_details():
    app = crear_app_prueba()

    @app.get("/api/v1/_test-validacion/{numero}")
    def _ruta_test(numero: int):
        return {"numero": numero}

    client = crear_cliente(app)

    resp = client.get("/api/v1/_test-validacion/no-es-entero")

    assert resp.status_code == 422
    body = resp.json()
    assert body["status"] == 422
    assert body["title"]
    assert body["detail"]
    assert "type" in body


def test_openapi_expone_las_18_rutas_base_de_estudiante_v2():
    client = crear_cliente(crear_app_prueba())

    resp = client.get("/openapi.json")

    assert resp.status_code == 200
    paths = set(resp.json()["paths"].keys())
    rutas_esperadas = {
        "/api/v1/health",
        "/api/v1/identidad/login",
        "/api/v1/identidad/activar",
        "/api/v1/identidad/logout",
        "/api/v1/identidad/sesion",
        "/api/v1/identidad/cambiar-contrasena",
        "/api/v1/identidad/aviso-privacidad",
        "/api/v1/institucion/tablero-admin",
        "/api/v1/institucion/solicitudes/{solicitud_id}/atender",
        "/api/v1/institucion/trimestres",
        "/api/v1/institucion/trimestres/{trimestre_id}/transicion",
        "/api/v1/institucion/trimestres/{trimestre_id}/publicar-libreta",
        "/api/v1/institucion/secciones",
        "/api/v1/institucion/secciones/{seccion_id}",
        "/api/v1/institucion/asignaturas",
        "/api/v1/institucion/asignaciones",
        "/api/v1/institucion/anios-lectivos",
        "/api/v1/institucion/trimestres/{trimestre_id}/fechas",
        "/api/v1/institucion/asignaturas/{asignatura_id}/activa",
        "/api/v1/matriculas/sin-seccion",
        "/api/v1/matriculas/sin-matricula",
        "/api/v1/matriculas/matriculas",
        "/api/v1/matriculas/secciones/{seccion_id}/estudiantes",
        "/api/v1/matriculas/asignar",
        "/api/v1/matriculas/estudiantes/{estudiante_id}/mover",
        "/api/v1/matriculas/estudiantes/{estudiante_id}/estado",
        "/api/v1/personas/cuentas",
        "/api/v1/personas/cuentas/{cuenta_id}",
        "/api/v1/personas/cuentas/{cuenta_id}/restablecer-codigo",
        "/api/v1/personas/cuentas/{cuenta_id}/estado",
        "/api/v1/personas/cuentas/{cuenta_id}/vinculos",
        "/api/v1/personas/cuentas/{cuenta_id}/vinculos/{estudiante_persona_id}",
        "/api/v1/auditoria/eventos",
        "/api/v1/auditoria/eventos/exportar",
        "/api/v1/seguimiento/estudiantes/{estudiante_id}/inicio",
        "/api/v1/seguimiento/estudiantes/{estudiante_id}/novedades/visto",
        "/api/v1/seguimiento/estudiantes/{estudiante_id}/cursos",
        "/api/v1/seguimiento/estudiantes/{estudiante_id}/cursos/{asignatura_id}",
        "/api/v1/seguimiento/docentes/{docente_id}/inicio",
        "/api/v1/seguimiento/docentes/{docente_id}/bandeja/{mensaje_id}/leer",
        "/api/v1/seguimiento/docentes/{docente_id}/bandeja/leer-todo",
        "/api/v1/seguimiento/docentes/{docente_id}/bandeja/{mensaje_id}/responder",
        "/api/v1/seguimiento/docentes/{docente_id}/cursos",
        "/api/v1/seguimiento/docentes/{docente_id}/secciones/{seccion_id}",
        "/api/v1/seguimiento/docentes/{docente_id}/secciones/{seccion_id}/anuncios",
        "/api/v1/seguimiento/apoderados/{apoderado_id}/hijos/{estudiante_id}/inicio",
        "/api/v1/seguimiento/apoderados/{apoderado_id}/comunicados/{comunicado_id}/confirmar-lectura",
        "/api/v1/evaluacion/estudiantes/{estudiante_id}/calificaciones",
        "/api/v1/evaluacion/estudiantes/{estudiante_id}/actividades",
        "/api/v1/evaluacion/estudiantes/{estudiante_id}/mensajes",
        "/api/v1/evaluacion/mensajes/{mensaje_id}/leer",
        "/api/v1/evaluacion/mensajes/{mensaje_id}/respuestas",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/clases",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/sesiones",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/sesiones/{sesion_id}/notas",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/actividades",
        "/api/v1/evaluacion/docentes/{docente_id}/actividades/{actividad_id}/publicar",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/cierre/confirmar",
        "/api/v1/evaluacion/docentes/{docente_id}/secciones/{seccion_id}/observaciones",
        "/api/v1/evaluacion/docentes/{docente_id}/mensajes",
        "/api/v1/evaluacion/resultados/{resultado_id}",
        "/api/v1/evaluacion/niveles/{nivel_id}",
        "/api/v1/evaluacion/trimestres/{trimestre_id}/cerrar",
        "/api/v1/evaluacion/estudiantes/{estudiante_id}/situacion-final",
        "/api/v1/asistencia/estudiantes/{estudiante_id}",
        "/api/v1/asistencia/apoderados/{apoderado_id}/hijos/{estudiante_id}/justificaciones",
        "/api/v1/asistencia/secciones/{seccion_id}/diaria",
        "/api/v1/asistencia/secciones/{seccion_id}/justificaciones",
        "/api/v1/asistencia/secciones/{seccion_id}/justificaciones/{justificacion_id}/resolver",
        "/api/v1/reportes/estudiantes/{estudiante_id}/libretas",
        "/api/v1/reportes/estudiantes/{estudiante_id}/libretas/{trimestre_id}/descarga",
        "/api/v1/reportes/docentes/{docente_id}/siagie",
        "/api/v1/reportes/docentes/{docente_id}/siagie/{seccion_id}/descarga",
        "/api/v1/reportes/institucional/siagie",
        "/api/v1/reportes/institucional/secciones/{seccion_id}/descarga",
        "/api/v1/internal/tareas/reportes/libretas-lote",
        "/api/v1/seguimiento/secciones/avance",
        "/api/v1/seguimiento/secciones/{seccion_id}/avance",
    }
    assert rutas_esperadas.issubset(paths)
    assert len(paths) == 78


def test_respuestas_api_incluyen_cache_control_no_store():
    client = crear_cliente(crear_app_prueba())

    salud = client.get("/api/v1/health")
    inexistente = client.get("/api/v1/ruta-que-no-existe")

    assert salud.status_code == 200
    assert salud.headers.get("cache-control") == "private, no-store"
    assert inexistente.status_code == 404
    assert inexistente.headers.get("cache-control") == "private, no-store"



def test_openapi_expone_apertura_del_anio_fechas_y_estado_de_areas():
    client = crear_cliente(crear_app_prueba())

    esquema = client.get("/openapi.json").json()

    rutas = esquema["paths"]
    assert "post" in rutas["/api/v1/institucion/anios-lectivos"]
    assert "patch" in rutas["/api/v1/institucion/trimestres/{trimestre_id}/fechas"]
    assert "patch" in rutas["/api/v1/institucion/asignaturas/{asignatura_id}/activa"]
    componentes = esquema["components"]["schemas"]
    assert {"id", "activa"} <= set(componentes["AsignaturaCatalogoOut"]["properties"])

    # Contrato por identificador en secciones y plana docente (sin campos de nombre en entradas)
    assert {"tutor_id", "auxiliar_id"} <= set(componentes["SeccionCreateIn"]["properties"])
    assert not ({"tutor", "auxiliar"} & set(componentes["SeccionCreateIn"]["properties"]))
    assert {"tutor_id", "auxiliar_id"} <= set(componentes["SeccionUpdateIn"]["properties"])
    assert not ({"tutor", "auxiliar"} & set(componentes["SeccionUpdateIn"]["properties"]))
    assert {"titular_id", "suplente_id"} <= set(componentes["AsignacionDocenteUpdateIn"]["properties"])
    assert not ({"titular", "suplente"} & set(componentes["AsignacionDocenteUpdateIn"]["properties"]))
    assert {"id", "nombre", "documento_enmascarado", "estado"} <= set(
        componentes["PersonalDisponibleOut"]["properties"]
    )
    assert {"fecha_inicio", "fecha_fin"} <= set(componentes["TrimestreAdminOut"]["properties"])
    assert {"anio", "trimestres"} <= set(componentes["AnioLectivoCreateIn"]["properties"])


def test_openapi_expone_matricula_del_anio_y_vinculos_de_apoderado():
    client = crear_cliente(crear_app_prueba())

    esquema = client.get("/openapi.json").json()

    rutas = esquema["paths"]
    operaciones = [
        rutas["/api/v1/matriculas/matriculas"]["post"],
        rutas["/api/v1/matriculas/sin-matricula"]["get"],
        rutas["/api/v1/personas/cuentas/{cuenta_id}/vinculos"]["get"],
        rutas["/api/v1/personas/cuentas/{cuenta_id}/vinculos"]["post"],
        rutas["/api/v1/personas/cuentas/{cuenta_id}/vinculos/{estudiante_persona_id}"]["delete"],
    ]
    for op in operaciones:
        for codigo in ("403", "404", "409", "422"):
            assert codigo in op["responses"]
    componentes = esquema["components"]["schemas"]
    assert {"persona_id", "codigo_siagie", "nivel", "grado"} <= set(componentes["MatriculaCreateIn"]["properties"])
    assert {"total", "estudiantes"} <= set(componentes["EstudiantesSinMatriculaOut"]["properties"])
    assert {"estudiante_persona_id", "parentesco", "es_principal"} <= set(componentes["VinculoCreateIn"]["properties"])
    assert {"apoderado_persona_id", "vinculos"} <= set(componentes["VinculosApoderadoOut"]["properties"])
