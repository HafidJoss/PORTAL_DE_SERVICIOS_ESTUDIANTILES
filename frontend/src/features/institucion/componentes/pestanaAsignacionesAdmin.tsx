import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";

import {
  getListarAsignacionesDocentesApiV1InstitucionAsignacionesGetQueryKey,
  useActualizarAsignacionDocenteApiV1InstitucionAsignacionesPatch,
  useListarAsignacionesDocentesApiV1InstitucionAsignacionesGet,
  useListarSeccionesAdminApiV1InstitucionSeccionesGet,
} from "../../../api/generated/institucion/institucion";
import type { SeccionAdminOutNivel } from "../../../api/generated/model";
import { ProblemDetailError } from "../../../api/clienteHttp";
import { contarHomonimos, formatearOpcionPersonal } from "../utilidades/formatoPersonal";
import { EstadoSinAnioLectivo, esErrorSinAnioLectivo } from "./estadoSinAnioLectivo";

const NIVELES: SeccionAdminOutNivel[] = ["Primaria", "Secundaria"];

function estiloPildora(on: boolean) {
  return {
    height: 34,
    padding: "0 14px",
    borderRadius: "var(--radius-pill)",
    border: `1px solid ${on ? "var(--color-primary)" : "var(--border-subtle)"}`,
    backgroundColor: on ? "var(--color-primary-light)" : "var(--bg-surface)",
    color: on ? "var(--color-primary)" : "var(--text-secondary)",
    fontFamily: "var(--font-button)",
    fontWeight: 600,
    fontSize: 13,
    cursor: "pointer",
  } as const;
}

export function PestanaAsignacionesAdmin() {
  const queryClient = useQueryClient();
  const [nivel, setNivel] = useState<SeccionAdminOutNivel>("Secundaria");
  const [grado, setGrado] = useState<number>(1);
  const [seccionElegida, setSeccionElegida] = useState<string | null>(null);
  const [errorUi, setErrorUi] = useState("");

  const consultaSecciones = useListarSeccionesAdminApiV1InstitucionSeccionesGet({ nivel, grado });
  const secciones =
    consultaSecciones.data?.status === 200 ? consultaSecciones.data.data.secciones : [];
  const seccionId =
    secciones.find((s) => s.id === seccionElegida)?.id ?? secciones[0]?.id ?? "";

  const consulta = useListarAsignacionesDocentesApiV1InstitucionAsignacionesGet(
    { seccion_id: seccionId },
    { query: { enabled: seccionId !== "" } },
  );
  const actualizarMutation =
    useActualizarAsignacionDocenteApiV1InstitucionAsignacionesPatch();

  const datos =
    seccionId !== "" && consulta.data?.status === 200 ? consulta.data.data : null;
  const maxGrados = nivel === "Primaria" ? 6 : 5;
  const conteoDocentes = contarHomonimos(datos?.docentes_disponibles ?? []);

  async function manejarCambio(
    asignatura: string,
    campo: "titular" | "suplente",
    valorId: string,
  ) {
    setErrorUi("");
    try {
      await actualizarMutation.mutateAsync({
        data: {
          seccion_id: seccionId,
          asignatura,
          ...(campo === "titular"
            ? { titular_id: valorId || null }
            : { suplente_id: valorId || null }),
        },
      });
      await queryClient.invalidateQueries({
        queryKey: getListarAsignacionesDocentesApiV1InstitucionAsignacionesGetQueryKey({
          seccion_id: seccionId,
        }),
      });
    } catch (err) {
      setErrorUi(
        err instanceof ProblemDetailError
          ? err.detail || err.title
          : "No se pudo actualizar la asignación docente.",
      );
    }
  }

  if (esErrorSinAnioLectivo(consultaSecciones.error)) {
    return <EstadoSinAnioLectivo error={consultaSecciones.error} />;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {NIVELES.map((nv) => (
          <button
            key={nv}
            type="button"
            onClick={() => {
              setNivel(nv);
              setGrado(1);
              setSeccionElegida(null);
            }}
            style={estiloPildora(nivel === nv)}
          >
            {nv}
          </button>
        ))}
      </div>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {Array.from({ length: maxGrados }, (_, i) => i + 1).map((g) => (
          <button
            key={g}
            type="button"
            onClick={() => {
              setGrado(g);
              setSeccionElegida(null);
            }}
            style={estiloPildora(grado === g)}
          >
            {g}.° grado
          </button>
        ))}
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {secciones.map((sec) => (
            <button
              key={sec.id}
              type="button"
              onClick={() => setSeccionElegida(sec.id)}
              style={estiloPildora(seccionId === sec.id)}
            >
              {sec.nombre}
            </button>
          ))}
          {consultaSecciones.isSuccess && secciones.length === 0 ? (
            <div role="status" style={{ fontSize: 13, color: "var(--text-muted)" }}>
              No hay secciones en {grado}.° grado de {nivel}. Créalas en la pestaña Secciones.
            </div>
          ) : null}
        </div>
        {datos ? (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
            <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
              Tutor(a): <strong>{datos.tutor}</strong> · Auxiliar: <strong>{datos.auxiliar}</strong>
            </div>
            {datos.alerta_seccion ? (
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  fontSize: 12,
                  fontWeight: 600,
                  color: "#B45309",
                }}
              >
                <AlertTriangle size={13} />
                {datos.alerta_seccion}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      {errorUi ? (
        <div
          role="alert"
          style={{
            padding: "10px 14px",
            borderRadius: 12,
            backgroundColor: "#FEF2F2",
            color: "#991B1B",
            fontSize: 13,
          }}
        >
          {errorUi}
        </div>
      ) : null}

      {datos ? (
        <section
          style={{
            backgroundColor: "var(--bg-surface)",
            border: "1px solid var(--border-card)",
            borderRadius: "var(--radius-xl)",
            overflowX: "auto",
          }}
        >
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13, minWidth: 640 }}>
            <thead>
              <tr style={{ backgroundColor: "var(--bg-subtle)", textAlign: "left" }}>
                <th style={{ padding: "10px 14px", fontSize: 11 }}>Asignatura</th>
                <th style={{ padding: "10px 14px", fontSize: 11 }}>Docente titular</th>
                <th style={{ padding: "10px 14px", fontSize: 11 }}>Suplente</th>
              </tr>
            </thead>
            <tbody>
              {datos.asignaciones.map((fila) => (
                <tr key={fila.asignatura} style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                  <td style={{ padding: "10px 14px" }}>
                    <div style={{ fontWeight: 500 }}>{fila.asignatura}</div>
                    {fila.alerta ? (
                      <div
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 6,
                          fontSize: 12,
                          color: "#B45309",
                          marginTop: 2,
                        }}
                      >
                        <AlertTriangle size={13} />
                        {fila.alerta}
                      </div>
                    ) : null}
                  </td>
                  <td style={{ padding: "10px 14px" }}>
                    <select
                      aria-label={`Titular de ${fila.asignatura}`}
                      value={fila.titular_id ?? ""}
                      onChange={(e) =>
                        void manejarCambio(fila.asignatura, "titular", e.target.value)
                      }
                      style={{
                        height: 36,
                        width: "100%",
                        minWidth: 200,
                        border: "1px solid var(--border-input)",
                        borderRadius: 10,
                        padding: "0 10px",
                      }}
                    >
                      <option value="">Sin asignar</option>
                      {fila.titular_id &&
                      !datos.docentes_disponibles.some((d) => d.id === fila.titular_id) ? (
                        <option value={fila.titular_id} disabled>
                          {fila.titular} (no disponible)
                        </option>
                      ) : null}
                      {datos.docentes_disponibles.map((d) => (
                        <option key={d.id} value={d.id}>
                          {formatearOpcionPersonal(d, conteoDocentes)}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td style={{ padding: "10px 14px" }}>
                    <select
                      aria-label={`Suplente de ${fila.asignatura}`}
                      value={fila.suplente_id ?? ""}
                      onChange={(e) =>
                        void manejarCambio(fila.asignatura, "suplente", e.target.value)
                      }
                      style={{
                        height: 36,
                        width: "100%",
                        minWidth: 200,
                        border: "1px solid var(--border-input)",
                        borderRadius: 10,
                        padding: "0 10px",
                      }}
                    >
                      <option value="">Sin suplente</option>
                      {fila.suplente_id &&
                      !datos.docentes_disponibles.some((d) => d.id === fila.suplente_id) ? (
                        <option value={fila.suplente_id} disabled>
                          {fila.suplente} (no disponible)
                        </option>
                      ) : null}
                      {datos.docentes_disponibles.map((d) => (
                        <option key={d.id} value={d.id}>
                          {formatearOpcionPersonal(d, conteoDocentes)}
                        </option>
                      ))}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
        Los cambios se guardan al instante y quedan registrados en la bitácora. Estudiantes y
        apoderados ven la plana docente actualizada.
      </div>
    </div>
  );
}
