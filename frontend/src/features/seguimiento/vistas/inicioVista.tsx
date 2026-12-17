import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { UsuarioSesionOut } from "../../../api/generated/model";
import {
  getObtenerInicioEstudianteApiV1SeguimientoEstudiantesEstudianteIdInicioGetQueryKey,
  useMarcarNovedadesVistasApiV1SeguimientoEstudiantesEstudianteIdNovedadesVistoPost,
  useObtenerInicioEstudianteApiV1SeguimientoEstudiantesEstudianteIdInicioGet,
} from "../../../api/generated/seguimiento/seguimiento";
import { BannerPortada } from "../../../shared/componentes/bannerPortada";
import { Boton } from "../../../shared/componentes/boton";
import { EstadoVacio } from "../../../shared/componentes/estadoVacio";
import { leerPreferenciasAvisos } from "../../../shared/preferencias/preferenciasAvisos";
import { resolverEstudianteId } from "../../../shared/utilidades/sesion";
import { filtrarNovedadesPorPreferencias } from "../utilidades/filtrosSeguimiento";
import {
  VARIANTES_INICIO,
  guardarVarianteInicio,
  leerVarianteInicio,
  type VarianteInicio,
} from "../utilidades/preferenciasInicio";
import { VarianteAgendaSemanal } from "../componentes/varianteAgendaSemanal";
import { VarianteFeedNovedades } from "../componentes/varianteFeedNovedades";
import { VarianteResumenModulos } from "../componentes/varianteResumenModulos";

interface InicioVistaProps {
  usuario: UsuarioSesionOut;
}

/** Tablero Inicio (/inicio) del estudiante con soporte para las variantes A, B y C. */
export function InicioVista({ usuario }: InicioVistaProps) {
  const estudianteId = resolverEstudianteId(usuario);
  const queryClient = useQueryClient();
  const [variante, setVariante] = useState<VarianteInicio>(() => leerVarianteInicio());
  const [errorVisto, setErrorVisto] = useState<string | null>(null);

  const consulta = useObtenerInicioEstudianteApiV1SeguimientoEstudiantesEstudianteIdInicioGet(
    estudianteId,
    undefined,
    {
      query: {
        enabled: Boolean(estudianteId),
      },
    },
  );

  const marcarVisto =
    useMarcarNovedadesVistasApiV1SeguimientoEstudiantesEstudianteIdNovedadesVistoPost();

  if (!estudianteId) {
    return (
      <EstadoVacio
        titulo="Vista disponible solo para estudiantes"
        descripcion="Tu cuenta actual no tiene un perfil de estudiante asociado para ver el tablero de inicio."
      />
    );
  }

  const datos = consulta.data?.status === 200 ? consulta.data.data : undefined;
  const primerNombre = usuario.nombres.trim().split(/\s+/)[0] || usuario.nombres;
  const preferencias = leerPreferenciasAvisos();
  const novedadesVisibles = datos
    ? filtrarNovedadesPorPreferencias(datos.novedades, preferencias)
    : [];

  function seleccionarVariante(nueva: VarianteInicio) {
    setVariante(nueva);
    guardarVarianteInicio(nueva);
  }

  async function manejarMarcarVisto() {
    setErrorVisto(null);
    try {
      const resp = await marcarVisto.mutateAsync({ estudianteId });
      if (resp.status !== 200) {
        setErrorVisto("No se pudo marcar las novedades como vistas. Inténtalo nuevamente.");
        return;
      }
      const queryKey =
        getObtenerInicioEstudianteApiV1SeguimientoEstudiantesEstudianteIdInicioGetQueryKey(
          estudianteId,
        );
      queryClient.setQueryData(queryKey, (actual: typeof consulta.data) => {
        if (!actual || actual.status !== 200) return actual;
        return {
          ...actual,
          data: {
            ...actual.data,
            novedades_sin_ver: 0,
            ultima_visita: resp.data.ultima_visita,
          },
        };
      });
      await queryClient.invalidateQueries({ queryKey });
    } catch {
      setErrorVisto("No se pudo marcar las novedades como vistas. Inténtalo nuevamente.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      <BannerPortada
        titulo={`¡Hola, ${primerNombre}!`}
        subtitulo={
          datos
            ? `${datos.grado_seccion ? `${datos.grado_seccion} · ` : ""}Última visita: ${datos.ultima_visita} · ${datos.novedades_sin_ver} novedades sin ver`
            : "Resumen de tu seguimiento diario"
        }
        acciones={
          datos ? (
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              {datos.estado_escolar && datos.estado_escolar !== "Activo" ? (
                <span
                  role="status"
                  style={{
                    padding: "4px 12px",
                    borderRadius: "var(--radius-pill)",
                    backgroundColor: "rgba(251, 191, 36, 0.22)",
                    color: "#FEF3C7",
                    border: "1px solid rgba(251, 191, 36, 0.45)",
                    fontFamily: "var(--font-button)",
                    fontWeight: 600,
                    fontSize: 12,
                  }}
                >
                  {datos.estado_escolar}
                </span>
              ) : null}
              <Boton
                variant="secondary"
                disabled={marcarVisto.isPending || datos.novedades_sin_ver === 0}
                onClick={() => void manejarMarcarVisto()}
              >
                {marcarVisto.isPending ? "Marcando..." : "Marcar todo como visto"}
              </Boton>
            </div>
          ) : null
        }
      />

      {errorVisto ? (
        <div
          role="alert"
          style={{
            padding: "12px 16px",
            borderRadius: "var(--radius-md)",
            backgroundColor: "var(--status-danger-bg)",
            color: "var(--status-danger)",
            fontSize: 13,
            fontWeight: 500,
          }}
        >
          {errorVisto}
        </div>
      ) : null}

      <div
        role="tablist"
        aria-label="Variantes del tablero de inicio"
        style={{
          display: "flex",
          gap: 8,
          flexWrap: "wrap",
          borderBottom: "1px solid var(--border-card)",
          paddingBottom: 12,
        }}
      >
        {VARIANTES_INICIO.map((opcion) => {
          const activa = variante === opcion.clave;
          return (
            <button
              key={opcion.clave}
              type="button"
              role="tab"
              aria-selected={activa}
              onClick={() => seleccionarVariante(opcion.clave)}
              style={{
                height: 36,
                padding: "0 14px",
                borderRadius: "var(--radius-pill)",
                border: activa ? "none" : "1px solid var(--border-input)",
                backgroundColor: activa ? "var(--color-primary)" : "var(--bg-surface)",
                color: activa ? "#FFFFFF" : "var(--text-main)",
                fontFamily: "var(--font-button)",
                fontWeight: 600,
                fontSize: 13,
                cursor: "pointer",
              }}
            >
              {opcion.etiqueta}
            </button>
          );
        })}
      </div>

      {consulta.isLoading ? (
        <EstadoVacio
          titulo="Cargando tu inicio..."
          descripcion="Estamos preparando tus novedades, entregas y agenda semanal."
        />
      ) : consulta.isError || !datos ? (
        <EstadoVacio
          titulo="No pudimos cargar tu inicio"
          descripcion="Ocurrió un problema al consultar tu resumen de seguimiento."
          accion={
            <Boton variant="primary" onClick={() => void consulta.refetch()}>
              Reintentar
            </Boton>
          }
        />
      ) : variante === "A" ? (
        <VarianteFeedNovedades
          novedades={novedadesVisibles}
          proximasEntregas={datos.proximas_entregas}
        />
      ) : variante === "B" ? (
        <VarianteResumenModulos
          kpis={datos.kpis}
          proximasEntregas={datos.proximas_entregas}
          novedades={novedadesVisibles}
          distribucionNiveles={datos.distribucion_niveles}
        />
      ) : (
        <VarianteAgendaSemanal
          agendaSemanal={datos.agenda_semanal}
          novedades={novedadesVisibles}
        />
      )}
    </div>
  );
}
