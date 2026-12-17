import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, ChevronDown, ChevronUp } from "lucide-react";

import {
  getListarAsignaturasCnebApiV1InstitucionAsignaturasGetQueryKey,
  useCambiarEstadoAsignaturaApiV1InstitucionAsignaturasAsignaturaIdActivaPatch,
  useListarAsignaturasCnebApiV1InstitucionAsignaturasGet,
} from "../../../api/generated/institucion/institucion";
import { ProblemDetailError } from "../../../api/clienteHttp";
import type { CatalogoAsignaturasOutNivel } from "../../../api/generated/model";

const NIVELES: readonly CatalogoAsignaturasOutNivel[] = [
  "Secundaria",
  "Primaria",
  "Transversales",
];

export function PestanaAsignaturasAdmin() {
  const [nivel, setNivel] = useState<CatalogoAsignaturasOutNivel>("Secundaria");
  const [abierta, setAbierta] = useState<string | null>(null);

  const [errores, setErrores] = useState<Record<string, string>>({});
  const queryClient = useQueryClient();
  const consulta = useListarAsignaturasCnebApiV1InstitucionAsignaturasGet({ nivel });
  const estadoMutation = useCambiarEstadoAsignaturaApiV1InstitucionAsignaturasAsignaturaIdActivaPatch();

  async function cambiarEstado(asignaturaId: string, activa: boolean) {
    setErrores((actuales) => ({ ...actuales, [asignaturaId]: "" }));
    try {
      await estadoMutation.mutateAsync({ asignaturaId, data: { activa } });
      await queryClient.invalidateQueries({
        queryKey: getListarAsignaturasCnebApiV1InstitucionAsignaturasGetQueryKey({ nivel }),
      });
    } catch (err) {
      const detalle =
        err instanceof ProblemDetailError ? err.detail || err.title : "No se pudo cambiar el estado del área.";
      setErrores((actuales) => ({ ...actuales, [asignaturaId]: detalle }));
    }
  }
  const datos = consulta.data?.status === 200 ? consulta.data.data : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 1040 }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {NIVELES.map((nv) => {
          const on = nivel === nv;
          return (
            <button
              key={nv}
              type="button"
              onClick={() => {
                setNivel(nv);
                setAbierta(null);
              }}
              style={{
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
              }}
            >
              {nv}
            </button>
          );
        })}
      </div>

      {datos?.asignaturas.map((asig) => {
        const esAbierta = abierta === asig.nombre;
        const esTransversal = nivel === "Transversales";
        return (
          <section
            key={asig.nombre}
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-card)",
              borderRadius: "var(--radius-xl)",
              overflow: "hidden",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 12, paddingRight: 20 }}>
              <button
                type="button"
                onClick={() => setAbierta(esAbierta ? null : asig.nombre)}
                style={{
                  flex: 1,
                  minWidth: 0,
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                  padding: "14px 20px",
                  border: "none",
                  background: "transparent",
                  textAlign: "left",
                  cursor: "pointer",
                }}
              >
                <span
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: "50%",
                    backgroundColor: esTransversal ? "#EFF6FF" : "#FEF2F2",
                    color: esTransversal ? "#1D4ED8" : "#C81E1E",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                  }}
                >
                  <BookOpen size={18} />
                </span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: "block", fontSize: 14, fontWeight: 600 }}>
                    {asig.nombre}
                  </span>
                  <span style={{ display: "block", fontSize: 12, color: "var(--text-muted)" }}>
                    {asig.competencias.length}{" "}
                    {asig.competencias.length === 1 ? "competencia" : "competencias"} ·{" "}
                    {esTransversal ? "no pertenecen a un área" : nivel}
                  </span>
                </span>
                {esAbierta ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
              {asig.id ? (
                <label
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    fontSize: 12,
                    fontWeight: 600,
                    color: asig.activa ? "var(--color-primary)" : "var(--text-muted)",
                    cursor: "pointer",
                    flexShrink: 0,
                  }}
                >
                  <input
                    type="checkbox"
                    role="switch"
                    aria-label={`Activa: ${asig.nombre}`}
                    checked={asig.activa ?? true}
                    disabled={estadoMutation.isPending}
                    onChange={(e) => void cambiarEstado(asig.id as string, e.target.checked)}
                  />
                  {asig.activa ?? true ? "Activa" : "Inactiva"}
                </label>
              ) : null}
            </div>
            {asig.id && errores[asig.id] ? (
              <p role="alert" style={{ margin: "0 20px 12px 74px", color: "var(--status-danger-fg)", fontSize: 13 }}>
                {errores[asig.id]}
              </p>
            ) : null}
            {esAbierta ? (
              <div
                style={{
                  padding: "0 20px 14px 74px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                }}
              >
                {asig.competencias.map((c) => (
                  <div
                    key={c.codigo}
                    style={{
                      display: "flex",
                      gap: 10,
                      padding: "8px 12px",
                      borderRadius: 12,
                      backgroundColor: "var(--bg-subtle)",
                      fontSize: 13,
                    }}
                  >
                    <span style={{ fontWeight: 700, color: "var(--color-primary)" }}>
                      {c.codigo}
                    </span>
                    <span>{c.descripcion}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}
